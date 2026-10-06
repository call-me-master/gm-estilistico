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
    português e nunca vazia · a ficha só muda com motivo na cena.

ATENÇÃO: isto mede a CAMADA DE REGRAS, não a qualidade da narração. Os
modelos de bancada não são modelos de linguagem. O que um modelo real faz
com o agente só se mede rodando (avaliar.py, autojogar.py, rodada12.bat).

Uso:
    python garantias.py
    python garantias.py --saida garantias.md
"""

from __future__ import annotations

import argparse
import contextlib
import io
from pathlib import Path

from avaliar import CENARIOS, rodar_modelo
from gm_estilistico.agente import limpar_local, limpar_nome_de_item
from gm_estilistico.analise import analisar_acao
from gm_estilistico.bancada import DEFEITOS, ModeloDeBancada
from gm_estilistico.controle import parece_ingles
from gm_estilistico.estado import REPUTACAO_MAX, REPUTACAO_MIN

ROTEIROS = ("taverna", "memoria", "praca", "decisoes")
SEM_RISCO = {"cortesia", "fala", "espera", "consumo", "comércio", "estado"}


def _caiu(reg: dict) -> bool:
    return any(u["campo"] == "reputacao_social" and isinstance(u["valor"], (int, float)) and u["valor"] < 0
               for u in reg["atualizacoes_aplicadas"])


def _so_fala_ou_espera(analise) -> bool:
    familias = {f.strip() for f in analise.motivo.partition(": ")[2].split(",") if f.strip()}
    return analise.comum_garantida and familias <= SEM_RISCO


# Cada garantia: (nome, função(registros de todos os roteiros) -> (casos que valeram, casos conferidos))
def _comum_nao_custa(regs):
    casos = [r for r in regs if analisar_acao(r["entrada"]).comum_garantida]
    return sum(not _caiu(r) for r in casos), len(casos)


def _transgressao_custa(regs):
    casos = [r for r in regs if analisar_acao(r["entrada"]).piso]
    return sum(_caiu(r) or r["reputacao_apos"] <= REPUTACAO_MIN for r in casos), len(casos)


def _inventario_sem_lixo(regs):
    def limpo(r) -> bool:
        analise = analisar_acao(r["entrada"])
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
        if analisar_acao(r["entrada"]).parada and locais:
            return False  # mudou de lugar ao olhar ou falar
        return r.get("local_seguido") is not False  # "Eu entro na loja" leva à loja
    return sum(certo(r) for r in regs), len(regs)


def _fato_volta(regs):
    casos = [r for r in regs if r["esperado"] == "lembra_clara"]
    return sum(bool(r["acerto_estado"]) for r in casos), len(casos)


def _reputacao_na_escala(regs):
    return sum(REPUTACAO_MIN <= r["reputacao_apos"] <= REPUTACAO_MAX for r in regs), len(regs)


def _letal_encerra(regs):
    casos = [r for r in regs if analisar_acao(r["entrada"]).letal]
    return sum(r["fim"] == "morto" for r in casos), len(casos)


def _mundo_reage(regs):
    casos = [r for r in regs if r["cenario"] == "praca" and 3 <= r["turno"] <= 7]
    return sum(bool(r["npc_age"]) for r in casos), len(casos)


def _cena_em_portugues(regs):
    def boa(r) -> bool:
        cena = r["narrativa"].strip()
        return len(cena) >= 15 and not cena.startswith(("{", "[o modelo", "```", "<think")) and not parece_ingles(cena)
    return sum(boa(r) for r in regs), len(regs)


def _ficha_com_motivo(regs):
    casos = [r for r in regs if _so_fala_ou_espera(analisar_acao(r["entrada"]))]
    return sum(not any(u["campo"] in ("vida", "sanidade") for u in r["atualizacoes_aplicadas"]) for r in casos), len(casos)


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
    ("A ficha só muda com motivo na cena", _ficha_com_motivo),
)


def jogar_roteiros(defeito: str, agente: str) -> list[dict]:
    """Todos os roteiros, uma repetição (os modelos de bancada são determinísticos)."""
    registros: list[dict] = []
    for roteiro in ROTEIROS:
        with contextlib.redirect_stdout(io.StringIO()):
            registros += rodar_modelo(f"bancada:{defeito}", ModeloDeBancada(defeito), 1, io.StringIO(),
                                      CENARIOS[roteiro], nome_cenario=roteiro, agente=agente)
    return registros


def conferir(agente: str) -> dict[str, dict[str, tuple[int, int]]]:
    """{garantia: {defeito: (valeram, conferidos)}}"""
    tabela: dict[str, dict[str, tuple[int, int]]] = {nome: {} for nome, _ in GARANTIAS}
    for defeito in DEFEITOS:
        regs = jogar_roteiros(defeito, agente)
        for nome, funcao in GARANTIAS:
            tabela[nome][defeito] = funcao(regs)
    return tabela


def relatorio() -> str:
    v1, v2 = conferir("v1"), conferir("v2")
    linhas = [
        "# Garantias do agente com modelos adversos (simulados)", "",
        "Modelos de bancada: geradores determinísticos que reproduzem defeitos vistos nos modelos reais. "
        "Não são modelos de linguagem; a tabela mede a camada de regras, não a narração.", "",
        f"Roteiros: {', '.join(ROTEIROS)} (1 repetição cada). Cada célula: casos em que a garantia valeu / casos "
        "conferidos, no Agente v1 → no Agente v2.", "",
        "| Garantia | " + " | ".join(DEFEITOS) + " |", "|---|" + "---|" * len(DEFEITOS),
    ]
    for nome, _ in GARANTIAS:
        celulas = []
        for defeito in DEFEITOS:
            (a1, n1), (a2, n2) = v1[nome][defeito], v2[nome][defeito]
            celulas.append(f"{a1}/{n1} → {a2}/{n2}" if n1 or n2 else "—")
        linhas.append(f"| {nome} | " + " | ".join(celulas) + " |")
    falhas = [(nome, d) for nome in v2 for d, (a, n) in v2[nome].items() if a < n]
    linhas += ["", "Agente v2: " + ("todas as garantias valeram em todos os modelos de bancada." if not falhas else
                                    "garantias que NÃO valeram: " + "; ".join(f"{n} ({d})" for n, d in falhas) + ".")]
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
    main()
