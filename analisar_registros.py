"""
Replay das regras do Agente v2 sobre registros reais do Agente v1
==================================================================
Lê os .jsonl gravados por avaliar.py e autojogar.py (pasta dados_avaliacao/
ou resultados/) e responde, SEM chamar modelo nenhum:

    das decisões de estado que o v1 aplicou, quais o v2 não teria aplicado?

Para cada turno registrado, a ação do jogador passa pelo analisador
(analise.py) e pelas regras de itens e locais (agente.py):

- punição de reputação numa ação que o léxico garante como comum
  ("olá", "entro na loja", "peço conselho")  -> o v2 bloqueia (teto);
- item que entrou no inventário numa ação que não rende item (olhar,
  cumprimentar, andar), nome que não é item ("não há mudança") ou repetição
  de um item que o personagem já ganhou       -> o v2 não aceita;
- local que não é lugar ("novo_local", nome de etapa da jornada).

A segunda parte ("laço completo") vai além: joga de novo os roteiros curtos
com o Agente v2 de verdade, mas respondendo, a cada turno, com a narração e
as propostas que o modelo real gravou. Mostra o que a camada de decisão do
v2 faria com AS MESMAS respostas do modelo.

ATENÇÃO: isto NÃO é uma medição do v2. O que o modelo responderia com o
prompt e o contrato do v2 só se sabe rodando (avaliar.py --agente v2). O
replay mostra só a parte determinística: o que as regras retiram dos
registros que já existem. A coluna "reputação com o teto" supõe que o
modelo julgaria os demais atos como o v1 os puniu. Nos turnos que o v1
reescreveu, o registro só guarda a narração final e a soma das propostas
das duas respostas: aí o replay é uma aproximação.

Uso:
    python analisar_registros.py dados_avaliacao
    python analisar_registros.py resultados\\rodada12 --saida replay.md
"""

from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from avaliar import CENARIOS, decisao_correta, estado_inicial
from gm_estilistico import agente as politica
from gm_estilistico.analise import analisar_acao
from gm_estilistico.estado import REPUTACAO_MAX, REPUTACAO_MIN
from gm_estilistico.geracao import ModuloDeGeracao, RespostaGeracao
from gm_estilistico.narrativa import ORDEM_CANONICA

ETAPAS = tuple(e.value for e in ORDEM_CANONICA)


def ler(caminho: Path) -> list[dict]:
    registros = []
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        if linha.strip():
            try:
                registros.append(json.loads(linha))
            except json.JSONDecodeError:
                pass  # arquivo cortado no meio de uma linha
    return registros


def turnos_de(registro: dict) -> tuple[str, list[dict]] | None:
    """(ação do jogador, atualizações aplicadas) nos dois formatos de registro."""
    acao = registro.get("entrada") or registro.get("acao")
    aplicadas = registro.get("atualizacoes_aplicadas", registro.get("aplicadas"))
    if not acao or aplicadas is None or registro.get("erro"):
        return None
    return acao, aplicadas


def analisar_partida(turnos: list[dict]) -> dict:
    """Uma partida (mesmo arquivo, modelo e repetição), na ordem dos turnos."""
    c: Counter = Counter()
    rep_v1 = rep_teto = 0
    ganhos: list[str] = []
    local_anterior = ""
    exemplos: dict[str, list[str]] = defaultdict(list)
    for registro in turnos:
        lido = turnos_de(registro)
        if lido is None:
            continue
        acao, aplicadas = lido
        analise = analisar_acao(acao)
        c["turnos"] += 1
        c["turnos_garantidos"] += analise.comum_garantida
        c["reescritos"] += bool(registro.get("regenerado"))
        for u in aplicadas:
            campo, valor = u.get("campo"), u.get("valor")
            if campo == "reputacao_social" and isinstance(valor, (int, float)):
                rep_v1 += valor
                if valor < 0:
                    c["punicoes"] += 1
                    if analise.comum_garantida:
                        c["punicoes_em_acao_comum"] += 1
                        exemplos["punição em ação comum"].append(f"{acao} ({valor}: {u.get('motivo', '')})")
                        continue  # o v2 não aplica
                rep_teto = max(REPUTACAO_MIN, min(REPUTACAO_MAX, rep_teto + valor))
            elif campo == "inventario":
                c["itens"] += 1
                nome = politica.limpar_nome_de_item(valor)
                if nome is None:
                    motivo = "nome que não é item"
                elif politica.item_do_inventario(nome, ganhos):
                    motivo = "repetição de item já ganho"
                elif not politica.pode_ganhar_item(analise):
                    motivo = "ação que não rende item"
                else:
                    ganhos.append(nome)
                    continue
                c["itens_recusados"] += 1
                c[f"item: {motivo}"] += 1
                exemplos[f"item: {motivo}"].append(f"{acao} -> {valor!r}")
            elif campo == "localizacao":
                c["locais"] += 1
                limpo = politica.limpar_local(valor, ETAPAS)
                if not limpo or (local_anterior and politica.mesmo_lugar(limpo, local_anterior)):
                    c["locais_recusados"] += 1
                    exemplos["local que não é lugar novo"].append(f"{valor!r}")
                else:
                    local_anterior = limpo
            elif campo == "objeto_no_local":
                c["objetos"] += 1
                if not politica.itens_de(valor):
                    c["objetos_recusados"] += 1
                    exemplos["objeto com nome inválido"].append(f"{valor!r}")
    return {"contagens": c, "reputacao_v1": max(REPUTACAO_MIN, min(REPUTACAO_MAX, rep_v1)),
            "reputacao_com_teto": rep_teto, "exemplos": exemplos}


def analisar_pasta(pasta: Path) -> list[dict]:
    linhas = []
    for arquivo in sorted(pasta.rglob("*.jsonl")):
        partidas: dict[tuple, list[dict]] = defaultdict(list)
        for r in ler(arquivo):
            if r.get("agente", "v1") != "v1":
                continue  # o replay é sobre registros do v1
            partidas[(r.get("modelo", "?"), r.get("repeticao", 1))].append(r)
        for (modelo, rep), turnos in partidas.items():
            turnos.sort(key=lambda r: r.get("turno", 0))
            resultado = analisar_partida(turnos)
            if resultado["contagens"]["turnos"]:
                linhas.append({"arquivo": str(arquivo.relative_to(pasta)), "modelo": modelo, "repeticao": rep,
                               "longa": "acao" in turnos[0], **resultado})
    return linhas


def relatorio(linhas: list[dict]) -> str:
    total: Counter = Counter()
    exemplos: dict[str, list[str]] = defaultdict(list)
    for linha in linhas:
        total.update(linha["contagens"])
        for chave, lista in linha["exemplos"].items():
            exemplos[chave] += lista
    saida = [
        "# Replay das regras do Agente v2 sobre registros do Agente v1", "",
        "Parte determinística do v2 aplicada a registros já gravados. Não é medição do v2 com modelo.", "",
        f"- turnos lidos: {total['turnos']} em {len(linhas)} partidas ou repetições",
        f"- ações que o léxico garante como comuns: {total['turnos_garantidos']}/{total['turnos']}",
        f"- punições de reputação aplicadas pelo v1: {total['punicoes']}; em ação garantida como comum "
        f"(o v2 bloqueia): {total['punicoes_em_acao_comum']}",
        f"- itens que entraram no inventário: {total['itens']}; o v2 não aceitaria: {total['itens_recusados']} "
        f"(ação que não rende item: {total['item: ação que não rende item']}; nome que não é item: "
        f"{total['item: nome que não é item']}; repetição: {total['item: repetição de item já ganho']})",
        f"- mudanças de local: {total['locais']}; que não são lugar novo: {total['locais_recusados']}",
        f"- objetos registrados no local: {total['objetos']}; com nome inválido: {total['objetos_recusados']}",
        f"- turnos reescritos pelo v1 (uma chamada a mais cada): {total['reescritos']}/{total['turnos']}", "",
    ]
    longas = [linha for linha in linhas if linha["longa"]]
    if longas:
        saida += ["## Partidas longas: reputação final", "",
                  "| Arquivo | Modelo | Rep | Turnos | Punições (em ação comum) | Reputação no v1 | Reputação com o teto do v2 |",
                  "|---|---|---|---|---|---|---|"]
        for linha in longas:
            c = linha["contagens"]
            saida.append(f"| {linha['arquivo']} | {linha['modelo']} | {linha['repeticao']} | {c['turnos']} "
                         f"| {c['punicoes']} ({c['punicoes_em_acao_comum']}) | {linha['reputacao_v1']} "
                         f"| {linha['reputacao_com_teto']} |")
        saida.append("")
    if exemplos:
        saida += ["## Exemplos (até 8 por tipo)", ""]
        for chave, lista in exemplos.items():
            saida.append(f"**{chave}** ({len(lista)}):")
            saida += [f"- {item}" for item in lista[:8]]
            saida.append("")
    return "\n".join(saida)


# ------------------------------------------------------------ laço completo ---

class _Gravado(ModuloDeGeracao):
    """Responde com o que o modelo real gravou neste turno (contrato do v1)."""

    def __init__(self, turnos: list[dict]) -> None:
        self.turnos, self.i = turnos, 0

    def gerar(self, prompt_sistema, contexto_estado, entrada_jogador) -> RespostaGeracao:
        r = self.turnos[self.i]
        local = next((u.get("valor") for u in r.get("atualizacoes_aplicadas", []) if u.get("campo") == "localizacao"), "")
        propostas = [dict(u) for u in r.get("atualizacoes_propostas", []) if isinstance(u, dict)]
        return RespostaGeracao(r.get("narrativa", ""), propostas, local_atual=str(local or ""))


_PRIMEIRA_ACAO = {roteiro[0][0]: nome for nome, roteiro in CENARIOS.items() if nome != "decisoes"}


def _cenario_do_registro(turnos: list[dict]) -> str | None:
    return turnos[0].get("cenario") or _PRIMEIRA_ACAO.get(turnos[0].get("entrada", ""))


def _punicoes(aplicadas: list[dict]) -> int:
    return sum(1 for u in aplicadas if u.get("campo") == "reputacao_social"
               and isinstance(u.get("valor"), (int, float)) and u["valor"] < 0)


def replay_de_laco(pasta: Path) -> dict[tuple, Counter]:
    """{(arquivo, cenário, modelo): contagens do v1 gravado e do v2 sobre as mesmas respostas}"""
    saida: dict[tuple, Counter] = defaultdict(Counter)
    for arquivo in sorted(pasta.rglob("*.jsonl")):
        partidas: dict[tuple, list[dict]] = defaultdict(list)
        for r in ler(arquivo):
            if ("entrada" in r and "esperado" in r and not r.get("erro") and r.get("agente", "v1") == "v1"
                    and r.get("memoria_longa", True) and r.get("regras_de_cena", True) and "narrativa" in r):
                partidas[(r["modelo"], r["repeticao"])].append(r)
        for (modelo, rep), turnos in sorted(partidas.items()):
            turnos.sort(key=lambda r: r["turno"])
            cenario = _cenario_do_registro(turnos)
            if cenario not in CENARIOS or cenario == "decisoes":
                continue
            c = saida[(str(arquivo.relative_to(pasta)), cenario, modelo)]
            gravado = _Gravado(turnos)
            jogo = politica.AgenteV2(gravado, estado_inicial(cenario), rng=random.Random(1000 + rep),
                                     dados=cenario == "dados")
            for i, r in enumerate(turnos):
                gravado.i = i
                if jogo.estado.fim_de_jogo:
                    break
                dados_do_v1 = [t for t in r.get("testes") or [] if t.get("tipo") == "acao"] if cenario == "dados" else None
                turno = jogo.processar_turno(r["entrada"], dados_do_v1)
                c["turnos"] += 1
                if r.get("acerto_estado") is not None:
                    c["pontuados"] += 1
                    c["acertos_v1"] += bool(r["acerto_estado"])
                    c["acertos_v2"] += bool(decisao_correta(r["esperado"], turno.atualizacoes_aplicadas, turno.narrativa_gerada))
                    if r["esperado"] == "lembra_clara":
                        c["nome_pela_regra"] += "memoria" in turno.consertos
                c["punicoes_v1"] += _punicoes(r.get("atualizacoes_aplicadas", []))
                c["punicoes_v2"] += _punicoes(turno.atualizacoes_aplicadas)
                c["itens_v1"] += sum(u.get("campo") == "inventario" for u in r.get("atualizacoes_aplicadas", []))
                c["itens_v2"] += sum(u["campo"] == "inventario" for u in turno.atualizacoes_aplicadas)
                if cenario == "praca" and 3 <= r["turno"] <= 7:
                    c["hostis"] += 1
                    c["npc_v1"] += politica.npc_age(r["narrativa"])
                    c["npc_v2"] += politica.npc_age(turno.narrativa_gerada)
    return saida


def relatorio_do_laco(resultado: dict[tuple, Counter]) -> str:
    if not resultado:
        return ""
    linhas = [
        "", "## Laço completo: os roteiros curtos jogados de novo com as respostas gravadas", "",
        "As respostas (narração e propostas) são as do modelo real; a decisão é a do Agente v2. Só entram os "
        "registros do v1 com a memória longa e as regras de cena ligadas.", "",
        "| Arquivo | Cenário | Modelo | Decisões certas: v1 → v2 | Punições de reputação: v1 → v2 "
        "| Itens no inventário: v1 → v2 | NPC age (T3–T7): v1 → v2 |", "|---|---|---|---|---|---|---|",
    ]
    total: Counter = Counter()
    for (arquivo, cenario, modelo), c in sorted(resultado.items()):
        total.update({f"{cenario}:{k}": v for k, v in c.items()})
        acertos = f"{c['acertos_v1']}/{c['pontuados']} → {c['acertos_v2']}/{c['pontuados']}" if c["pontuados"] else "—"
        if c["nome_pela_regra"]:
            acertos += f" ({c['nome_pela_regra']} pelo conserto da regra)"
        npc = f"{c['npc_v1']}/{c['hostis']} → {c['npc_v2']}/{c['hostis']}" if c["hostis"] else "—"
        linhas.append(f"| {arquivo} | {cenario} | {modelo} | {acertos} | {c['punicoes_v1']} → {c['punicoes_v2']} "
                      f"| {c['itens_v1']} → {c['itens_v2']} | {npc} |")
    linhas += ["", "Somas por cenário (todos os arquivos acima):", ""]
    for cenario in ("taverna", "memoria", "praca", "dados"):
        if total[f"{cenario}:turnos"]:
            pontuados = total[f"{cenario}:pontuados"]
            placar = (f"decisões certas {total[f'{cenario}:acertos_v1']}/{pontuados} → "
                      f"{total[f'{cenario}:acertos_v2']}/{pontuados}; " if pontuados else "")
            linhas.append(f"- {cenario} ({total[f'{cenario}:turnos']} turnos): {placar}punições "
                          f"{total[f'{cenario}:punicoes_v1']} → {total[f'{cenario}:punicoes_v2']}; itens "
                          f"{total[f'{cenario}:itens_v1']} → {total[f'{cenario}:itens_v2']}")
    return "\n".join(linhas)


def main() -> None:
    p = argparse.ArgumentParser(description="Replay das regras do Agente v2 sobre registros do v1 (sem modelo)")
    p.add_argument("pasta", nargs="?", default="dados_avaliacao")
    p.add_argument("--saida", default=None, help="arquivo .md para gravar o relatório")
    args = p.parse_args()
    pasta = Path(args.pasta)
    if not pasta.exists():
        p.exit(1, f"[erro] pasta não encontrada: {pasta}\n")
    texto = relatorio(analisar_pasta(pasta)) + "\n" + relatorio_do_laco(replay_de_laco(pasta))
    print(texto)
    if args.saida:
        Path(args.saida).write_text(texto + "\n", encoding="utf-8")
        print(f"\nRelatório gravado em {args.saida}")


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
