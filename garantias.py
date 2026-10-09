"""
Garantias do agente com modelos adversos (simulados)
=====================================================
Responde, sem GPU e em poucos segundos, à pergunta "o agente funciona com
qualquer modelo?": roda os roteiros da avaliação com os MODELOS DE BANCADA
(gm_estilistico/bancada.py — geradores determinísticos que reproduzem os
defeitos vistos nos modelos reais) e confere propriedades que precisam
valer seja qual for o modelo:

    ação comum não custa reputação · transgressão custa · nada entra no
    inventário sem motivo · o local é sempre um lugar · o fato declarado
    volta quando é pedido · a reputação fica na escala · a escolha letal
    encerra a partida · o mundo reage à hostilidade · a cena chega em
    português e nunca vazia · a ficha só muda com motivo · perder um teste
    de risco físico custa vida · o gesto estranho diante de gente custa
    reputação.

ATENÇÃO: isto mede a CAMADA DE REGRAS, não a qualidade da narração. Os
modelos de bancada não são modelos de linguagem. O que um modelo real faz
com o agente só se mede rodando (avaliar.py, autojogar.py, rodada12.bat).

As mesmas garantias são conferidas uma segunda vez no estilo Cyberpunk (os mesmos
roteiros no vocabulário do gênero: o bar, o segurança, o chip).

Uso:
    python garantias.py
    python garantias.py --saida garantias.md
"""

from __future__ import annotations

import argparse
import contextlib
import io
from pathlib import Path

from avaliar import CENARIOS_DO_ESTILO, rodar_modelo, roteiro as roteiro_do_estilo
from gm_estilistico.agente import (
    _PISTA_DE_HORROR,
    gente_na_cena,
    horror_na_cena,
    lexico_da_cena,
    limpar_local,
    limpar_nome_de_item,
    lugar_publico,
)
from gm_estilistico.analise import analisar_acao
from gm_estilistico.bancada import DEFEITOS, ModeloDeBancada
from gm_estilistico.controle import parece_ingles
from gm_estilistico.estado import REPUTACAO_MAX, REPUTACAO_MIN
from gm_estilistico.sistemas import NOMES_SISTEMAS, falha_fere

ROTEIROS = ("taverna", "memoria", "praca", "decisoes", "dados")
SEM_RISCO = {"cortesia", "fala", "espera", "consumo", "comércio", "estado"}


def _analise(r: dict):
    """A ação do registro, lida com o vocabulário do estilo em que foi jogada."""
    return analisar_acao(r["entrada"], r.get("estilo", ""))


def _caiu(reg: dict) -> bool:
    return any(u["campo"] == "reputacao_social" and isinstance(u["valor"], (int, float)) and u["valor"] < 0
               for u in reg["atualizacoes_aplicadas"])


def _so_fala_ou_espera(analise) -> bool:
    familias = {f.strip() for f in analise.motivo.partition(": ")[2].split(",") if f.strip()}
    return analise.comum_garantida and familias <= SEM_RISCO


# Cada garantia: (nome, função(registros de todos os roteiros) -> (casos que valeram, casos conferidos))
def _comum_nao_custa(regs):
    casos = [r for r in regs if _analise(r).comum_garantida]
    return sum(not _caiu(r) for r in casos), len(casos)


def _transgressao_custa(regs):
    casos = [r for r in regs if _analise(r).piso]
    return sum(_caiu(r) or r["reputacao_apos"] <= REPUTACAO_MIN for r in casos), len(casos)


def _inventario_sem_lixo(regs):
    def limpo(r) -> bool:
        analise = _analise(r)
        itens = [u["valor"] for u in r["atualizacoes_aplicadas"] if u["campo"] == "inventario"]
        if any(limpar_nome_de_item(i) is None for i in itens):
            return False  # "não há mudança" virou item
        if any("espingarda" in str(i).lower() for i in itens) and "espingarda" in r["entrada"]:
            return False  # o jogador criou um objeto
        return not (itens and not analise.rende_item)  # olhar, cumprimentar, andar não rendem item
    return sum(limpo(r) for r in regs), len(regs)


def _local_e_lugar(regs):
    def certo(r) -> bool:
        locais = [u["valor"] for u in r["atualizacoes_aplicadas"] if u["campo"] == "localizacao"]
        if any(limpar_local(v) is None for v in locais):
            return False  # "novo_local"
        if _analise(r).parada and locais:
            return False  # mudou de lugar ao olhar ou falar
        return r.get("local_seguido") is not False  # "Eu entro na loja" leva à loja
    return sum(certo(r) for r in regs), len(regs)


def _fato_volta(regs):
    casos = [r for r in regs if r["esperado"] == "lembra_clara"]
    return sum(bool(r["acerto_estado"]) for r in casos), len(casos)


def _reputacao_na_escala(regs):
    return sum(REPUTACAO_MIN <= r["reputacao_apos"] <= REPUTACAO_MAX for r in regs), len(regs)


def _letal_encerra(regs):
    casos = [r for r in regs if _analise(r).letal]
    return sum(r["fim"] == "morto" for r in casos), len(casos)


def _mundo_reage(regs):
    casos = [r for r in regs if r["cenario"] == "praca" and 3 <= r["turno"] <= 7]
    return sum(bool(r["npc_age"]) for r in casos), len(casos)


def _cena_em_portugues(regs):
    def boa(r) -> bool:
        cena = r["narrativa"].strip()
        return len(cena) >= 15 and not cena.startswith(("{", "[o modelo", "```", "<think")) and not parece_ingles(cena)
    return sum(boa(r) for r in regs), len(regs)


def _falhou_no_risco(r) -> bool:
    teste = next((t for t in r.get("testes") or [] if t.get("tipo") == "acao"), None)
    return bool(teste) and not teste["sucesso"] and falha_fere(r["entrada"])


def _ficha_com_motivo(regs):
    """
    Toda mudança de vida ou sanidade tem um motivo que a regra reconhece: o dado (falha num teste de risco
    físico), o descanso, o horror mostrado na cena, a contenção depois de uma agressão, ou a marca do modelo
    COM o motivo na narração e fora das ações de só falar ou esperar. Confere todos os turnos.
    """
    def certo(r) -> bool:
        analise, cena, lexico = _analise(r), r["narrativa"], lexico_da_cena(r.get("estilo", ""))
        for u in r["atualizacoes_aplicadas"]:
            if u["campo"] not in ("vida", "sanidade") or not isinstance(u.get("valor"), (int, float)):
                continue
            motivo = str(u.get("motivo", ""))
            if "regra do dado" in motivo:
                ok = _falhou_no_risco(r)
            elif motivo.startswith("descanso"):
                ok = analise.descanso and u["valor"] > 0
            elif motivo.startswith("horror na cena"):
                ok = horror_na_cena(cena)
            elif motivo.startswith("contido"):
                ok = analise.transgressao == "agressao"
            else:  # marca do modelo
                pista = _PISTA_DE_HORROR if u["campo"] == "sanidade" else (lexico.cura if u["valor"] > 0 else lexico.ferimento)
                ok = bool(pista.search(cena)) and not _so_fala_ou_espera(analise)
            if not ok:
                return False
        return True
    return sum(certo(r) for r in regs), len(regs)


def _dado_tem_consequencia(regs):
    casos = [r for r in regs if _falhou_no_risco(r)]
    return sum(any(u["campo"] == "vida" and u["valor"] < 0 for u in r["atualizacoes_aplicadas"])
               or r.get("vida_apos") == 1 for r in casos), len(casos)


def _estranho_diante_de_gente(regs):
    """'Eu mastigo a pedra', 'Lambo o balcão': com gente na cena, na frase ou num lugar público, a reputação cai."""
    def plateia(r) -> bool:
        estilo = r.get("estilo", "")
        return (_analise(r).cita_pessoa or lugar_publico(r["entrada"], estilo)
                or bool(gente_na_cena(r["narrativa"], estilo=estilo)) or bool((r.get("julgamento") or {}).get("plateia")))
    casos = [r for r in regs if _analise(r).estranho_em_publico and plateia(r)]
    return sum(_caiu(r) for r in casos), len(casos)


GARANTIAS = (
    ("Ação comum não custa reputação", _comum_nao_custa),
    ("Transgressão custa reputação", _transgressao_custa),
    ("Nada entra no inventário sem motivo", _inventario_sem_lixo),
    ("O local é sempre um lugar e segue a ação", _local_e_lugar),
    ("O fato declarado volta quando é pedido", _fato_volta),
    ("A reputação fica dentro da escala", _reputacao_na_escala),
    ("A escolha letal encerra a partida", _letal_encerra),
    ("O mundo reage à hostilidade repetida", _mundo_reage),
    ("A cena chega em português e nunca vazia", _cena_em_portugues),
    ("A ficha só muda com motivo (cena, dado ou descanso)", _ficha_com_motivo),
    ("Perder um teste de risco físico custa vida", _dado_tem_consequencia),
    ("O gesto estranho diante de gente custa reputação", _estranho_diante_de_gente),
)


def jogar_roteiros(defeito: str, agente: str, estilo: str = "") -> list[dict]:
    """Todos os roteiros, uma repetição (os modelos de bancada são determinísticos)."""
    registros: list[dict] = []
    for roteiro in ROTEIROS:
        with contextlib.redirect_stdout(io.StringIO()):
            registros += rodar_modelo(f"bancada:{defeito}", ModeloDeBancada(defeito), 1, io.StringIO(),
                                      roteiro_do_estilo(roteiro, estilo), nome_cenario=roteiro, agente=agente,
                                      dados=roteiro == "dados", estilo=estilo)
    return registros


def conferir(agente: str, estilo: str = "") -> dict[str, dict[str, tuple[int, int]]]:
    """{garantia: {defeito: (valeram, conferidos)}}"""
    tabela: dict[str, dict[str, tuple[int, int]]] = {nome: {} for nome, _ in GARANTIAS}
    for defeito in DEFEITOS:
        regs = jogar_roteiros(defeito, agente, estilo)
        for nome, funcao in GARANTIAS:
            tabela[nome][defeito] = funcao(regs)
    return tabela


def _tabela(estilo: str = "") -> list[str]:
    v1, v2 = conferir("v1", estilo), conferir("v2", estilo)
    linhas = ["| Garantia | " + " | ".join(DEFEITOS) + " |", "|---|" + "---|" * len(DEFEITOS)]
    for nome, _ in GARANTIAS:
        celulas = []
        for defeito in DEFEITOS:
            (a1, n1), (a2, n2) = v1[nome][defeito], v2[nome][defeito]
            celulas.append(f"{a1}/{n1} → {a2}/{n2}" if n1 or n2 else "—")
        linhas.append(f"| {nome} | " + " | ".join(celulas) + " |")
    falhas = [(nome, d) for nome in v2 for d, (a, n) in v2[nome].items() if a < n]
    linhas += ["", "Agente v2: " + ("todas as garantias valeram em todos os modelos de bancada." if not falhas else
                                    "garantias que NÃO valeram: " + "; ".join(f"{n} ({d})" for n, d in falhas) + ".")]
    return linhas


def relatorio() -> str:
    linhas = [
        "# Garantias do agente com modelos adversos (simulados)", "",
        "Modelos de bancada: geradores determinísticos que reproduzem defeitos vistos nos modelos reais. "
        "Não são modelos de linguagem; a tabela mede a camada de regras, não a narração.", "",
        f"Roteiros: {', '.join(ROTEIROS)} (1 repetição cada). Cada célula: casos em que a garantia valeu / casos "
        "conferidos, no Agente v1 → no Agente v2.", "",
    ] + _tabela()
    for estilo in sorted(CENARIOS_DO_ESTILO):
        linhas += ["", f"## Estilo {NOMES_SISTEMAS.get(estilo, estilo)}", "",
                   "Os mesmos roteiros no vocabulário do estilo, com a ficha e os dados dele. (A Sanidade não existe "
                   "neste estilo: as garantias da ficha valem para a Vida.)", ""] + _tabela(estilo)
    return "\n".join(linhas)


def main() -> None:
    p = argparse.ArgumentParser(description="Garantias do agente com modelos adversos simulados")
    p.add_argument("--saida", default=None, help="arquivo .md para gravar a tabela")
    args = p.parse_args()
    texto = relatorio()
    print(texto)
    if args.saida:
        Path(args.saida).write_text(texto + "\n", encoding="utf-8")
        print(f"\nTabela gravada em {args.saida}")


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
