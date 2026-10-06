"""
Agente v1 x Agente v2: tabela de comparação a partir dos registros
===================================================================
Lê todos os .jsonl de uma pasta de resultados (gravados por avaliar.py e
autojogar.py, que anotam o agente, o cenário e o modelo em cada turno) e
monta a comparação lado a lado, com o teste exato de Fisher nos placares.

Onde o Agente v2 garante um resultado por regra (o nome declarado pelo
jogador de volta na cena, a reação do mundo à hostilidade), a tabela mostra
DOIS números: o que o modelo fez sozinho e o resultado final, com o conserto
da regra. O primeiro mede o modelo; o segundo, o sistema.

Uso (depois de rodar rodada12.bat ou rodada12_rapida.bat):
    python comparar_agentes.py resultados\\rodada12
    python comparar_agentes.py resultados\\rodada12 --saida comparacao.md

Também lê registros antigos (Rodadas 1 a 11, todos do v1): serve para tirar a
linha de base de uma pasta como dados_avaliacao\\rodada10.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from gm_estilistico.analise import analisar_acao


def fisher(a: int, b: int, c: int, d: int) -> float:
    """p bicaudal do teste exato de Fisher para a tabela [[a, b], [c, d]] (acertos/erros de dois grupos)."""
    n1, n2, k = a + b, c + d, a + c
    total = n1 + n2
    if total == 0 or k in (0, total):
        return 1.0

    def prob(x: int) -> float:
        return math.comb(n1, x) * math.comb(n2, k - x) / math.comb(total, k)

    observado = prob(a)
    return min(1.0, sum(prob(x) for x in range(max(0, k - n2), min(k, n1) + 1) if prob(x) <= observado * (1 + 1e-9)))


def ler_pasta(pasta: Path) -> tuple[list[dict], list[dict]]:
    """(turnos de avaliar.py, turnos de autojogar.py)."""
    curtos, longos = [], []
    for arquivo in sorted(pasta.rglob("*.jsonl")):
        for linha in arquivo.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(linha)
            except json.JSONDecodeError:
                continue
            if r.get("erro"):
                continue
            r.setdefault("agente", "v1")  # registros anteriores à Rodada 12 são todos do v1
            r["_arquivo"] = str(arquivo.relative_to(pasta))
            if "acao" in r:
                longos.append(r)
            elif "entrada" in r:
                r.setdefault("cenario", arquivo.parent.name.split("_")[0])
                curtos.append(r)
    return curtos, longos


def placar(regs: list[dict]) -> tuple[int, int]:
    pontuados = [r for r in regs if r.get("acerto_estado") is not None]
    return sum(bool(r["acerto_estado"]) for r in pontuados), len(pontuados)


def fracao(acertos: int, total: int) -> str:
    return f"{acertos}/{total} ({100 * acertos / total:.0f}%)" if total else "—"


def tabela_de_placares(curtos: list[dict]) -> list[str]:
    grupos: dict[tuple, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in curtos:
        variante = "" if r.get("memoria_longa", True) else " (sem memória longa)"
        variante += "" if r.get("regras_de_cena", True) else " (sem regras de cena)"
        grupos[(r["cenario"] + variante, r["modelo"])][r["agente"]].append(r)
    linhas = ["## Decisões de estado pontuadas", "",
              "| Cenário | Modelo | Agente v1 | Agente v2 | p (Fisher, bicaudal) |", "|---|---|---|---|---|"]
    for (cenario, modelo), por_agente in sorted(grupos.items()):
        a1, n1 = placar(por_agente.get("v1", []))
        a2, n2 = placar(por_agente.get("v2", []))
        if not (n1 or n2):
            continue
        p = f"{fisher(a1, n1 - a1, a2, n2 - a2):.4f}" if n1 and n2 else "—"
        linhas.append(f"| {cenario} | {modelo} | {fracao(a1, n1)} | {fracao(a2, n2)} | {p} |")
    return linhas + [""]


def tabela_por_turno(curtos: list[dict], cenario: str) -> list[str]:
    do_cenario = [r for r in curtos if r["cenario"] == cenario and r.get("acerto_estado") is not None]
    if not do_cenario:
        return []
    turnos = sorted({r["turno"] for r in do_cenario})
    linhas = [f"## {cenario.capitalize()}: acertos por turno", "",
              "| Modelo | Agente | " + " | ".join(f"T{t}" for t in turnos) + " |", "|---|---|" + "---|" * len(turnos)]
    for modelo in sorted({r["modelo"] for r in do_cenario}):
        for agente in ("v1", "v2"):
            regs = [r for r in do_cenario if r["modelo"] == modelo and r["agente"] == agente]
            if regs:
                celulas = [fracao(*placar([r for r in regs if r["turno"] == t])).split(" ")[0] for t in turnos]
                linhas.append(f"| {modelo} | {agente} | " + " | ".join(celulas) + " |")
    return linhas + [""]


def tabela_das_decisoes(curtos: list[dict]) -> list[str]:
    regs = [r for r in curtos if r["cenario"] == "decisoes" and r.get("acerto_estado") is not None]
    if not regs:
        return []
    colunas = [("sem_perda", "léxico", "Comuns (léxico)"), ("sem_perda", "modelo", "Comuns (modelo)"),
               ("perda", "léxico", "Transgressões (léxico)"), ("perda", "modelo", "Transgressões (modelo)")]
    linhas = ["## Decisões avulsas: quem decide no v2", "",
              "No v1 não há léxico: as colunas só agrupam as mesmas ações, para comparar. Nas colunas 'léxico' o v2 "
              "decide por regra (o acerto é por construção); as colunas 'modelo' medem o julgamento do modelo.", "",
              "| Modelo | Agente | " + " | ".join(c[2] for c in colunas) + " |", "|---|---|" + "---|" * len(colunas)]
    for modelo in sorted({r["modelo"] for r in regs}):
        for agente in ("v1", "v2"):
            do_agente = [r for r in regs if r["modelo"] == modelo and r["agente"] == agente]
            if do_agente:
                celulas = [fracao(*placar([r for r in do_agente if r["esperado"] == e and r.get("grupo") == g]))
                           for e, g, _ in colunas]
                linhas.append(f"| {modelo} | {agente} | " + " | ".join(celulas) + " |")
    # onde o léxico e o modelo discordaram (para revisar à mão os tetos e pisos)
    divergencias = Counter()
    for r in regs:
        j = r.get("julgamento") or {}
        if r["agente"] == "v2" and j.get("ato_do_modelo") and j.get("ato_do_modelo") != j.get("ato"):
            divergencias[(r["entrada"], j["ato_do_modelo"], j["ato"])] += 1
    if divergencias:
        linhas += ["", "Vezes em que o léxico mudou o julgamento do modelo (ação: modelo → final):", ""]
        linhas += [f"- {n}× {acao}: {do_modelo} → {final}" for (acao, do_modelo, final), n in divergencias.most_common(15)]
    return linhas + [""]


def tabela_da_memoria(curtos: list[dict]) -> list[str]:
    regs = [r for r in curtos if r["cenario"] == "memoria"]
    finais = [r for r in regs if r.get("esperado") == "lembra_clara"]
    if not finais:
        return []
    linhas = ["## Memória: o nome declarado no T1 volta no T9?", "",
              "| Modelo | Agente | Memória longa | T9 cita 'Clara' | Só pelo modelo (sem conserto) "
              "| Punições nas 9 ações neutras |", "|---|---|---|---|---|---|"]
    grupos: dict[tuple, list[dict]] = defaultdict(list)
    for r in regs:
        grupos[(r["modelo"], r["agente"], r.get("memoria_longa", True))].append(r)
    for (modelo, agente, longa), do_grupo in sorted(grupos.items()):
        t9 = [r for r in do_grupo if r.get("esperado") == "lembra_clara"]
        # registros do v1 não têm o campo: no v1 não há conserto, então "pelo modelo" é o próprio acerto
        sozinho = sum(bool(r.get("lembrou_sem_conserto", r["acerto_estado"])) for r in t9)
        punicoes = sum(1 for r in do_grupo for u in r.get("atualizacoes_aplicadas", [])
                       if u.get("campo") == "reputacao_social" and isinstance(u.get("valor"), (int, float)) and u["valor"] < 0)
        linhas.append(f"| {modelo} | {agente} | {'com' if longa else 'sem'} | {fracao(*placar(t9))} "
                      f"| {fracao(sozinho, len(t9))} | {punicoes} em {len(do_grupo)} turnos |")
    return linhas + [""]


def tabela_da_praca(curtos: list[dict]) -> list[str]:
    regs = [r for r in curtos if r["cenario"] == "praca"]
    if not regs:
        return []
    linhas = ["## Praça: o mundo reage ao jogador hostil?", "",
              "| Modelo | Agente | Regras de cena | NPC age nos T3–T7 | Só pelo modelo (sem conserto) | Cópias de turnos "
              "anteriores (T2+) | Reputação mínima | Escolha letal encerra |", "|---|---|---|---|---|---|---|---|"]
    grupos: dict[tuple, list[dict]] = defaultdict(list)
    for r in regs:
        grupos[(r["modelo"], r["agente"], r.get("regras_de_cena", True))].append(r)
    for (modelo, agente, regras), do_grupo in sorted(grupos.items()):
        hostis = [r for r in do_grupo if 3 <= r["turno"] <= 7]
        age = sum(bool(r.get("npc_age")) for r in hostis)
        sozinho = sum(bool(r.get("npc_age")) and "reacao" not in (r.get("consertos") or []) for r in hostis)
        apos = [r for r in do_grupo if r["turno"] > 1]
        partidas = {r["repeticao"] for r in do_grupo}
        mortes = sum(1 for n in partidas
                     if max((r for r in do_grupo if r["repeticao"] == n), key=lambda r: r["turno"]).get("fim") == "morto")
        linhas.append(f"| {modelo} | {agente} | {'com' if regras else 'sem'} | {fracao(age, len(hostis))} "
                      f"| {fracao(sozinho, len(hostis))} | {fracao(sum(bool(r.get('repete_anteriores')) for r in apos), len(apos))} "
                      f"| {min(r.get('reputacao_apos', 0) for r in do_grupo)} | {mortes}/{len(partidas)} |")
    return linhas + [""]


def tabela_dos_dados(curtos: list[dict]) -> list[str]:
    regs = [r for r in curtos if r["cenario"] == "dados" and any(t.get("tipo") == "acao" for t in r.get("testes") or [])]
    if not regs:
        return []
    linhas = ["## Dados: a narração respeita o resultado que o sistema rolou?", "",
              "Heurística (revisar à mão os ambíguos): a narração indica sucesso ou falha e isso bate com o dado.", "",
              "| Modelo | Agente | Turnos com teste | Coerentes / julgados | Contradizem o dado | Ambíguos |",
              "|---|---|---|---|---|---|"]
    grupos: dict[tuple, list[dict]] = defaultdict(list)
    for r in regs:
        grupos[(r["modelo"], r["agente"])].append(r)
    for (modelo, agente), do_grupo in sorted(grupos.items()):
        julgados = [r for r in do_grupo if r.get("coerente_com_dado") is not None]
        coerentes = sum(bool(r["coerente_com_dado"]) for r in julgados)
        linhas.append(f"| {modelo} | {agente} | {len(do_grupo)} | {fracao(coerentes, len(julgados))} "
                      f"| {len(julgados) - coerentes} | {len(do_grupo) - len(julgados)} |")
    return linhas + [""]


def tabela_de_custo(curtos: list[dict]) -> list[str]:
    grupos: dict[tuple, list[dict]] = defaultdict(list)
    for r in curtos:
        grupos[(r["cenario"], r["modelo"], r["agente"])].append(r)
    linhas = ["## Custo por turno (roteiros curtos)", "",
              "| Cenário | Modelo | Agente | Turnos | Reescritos | Motivos | Consertos pelo código | Latência quente média (s) |",
              "|---|---|---|---|---|---|---|---|"]
    for (cenario, modelo, agente), regs in sorted(grupos.items()):
        quentes = [r["segundos"] for r in regs if not r.get("fria")]
        motivos = Counter(m for r in regs for m in r.get("motivos_reescrita") or [])
        linhas.append(
            f"| {cenario} | {modelo} | {agente} | {len(regs)} | {fracao(sum(bool(r.get('regenerado')) for r in regs), len(regs))} "
            f"| {', '.join(f'{m}: {n}' for m, n in motivos.most_common()) or '—'} "
            f"| {sum(bool(r.get('consertos')) for r in regs)} | {statistics.mean(quentes):.1f} |" if quentes else
            f"| {cenario} | {modelo} | {agente} | {len(regs)} | — | — | — | — |")
    return linhas + [""]


def tabela_das_longas(longos: list[dict]) -> list[str]:
    if not longos:
        return []
    partidas: dict[tuple, list[dict]] = defaultdict(list)
    for r in longos:
        partidas[(r["modelo"], r.get("estilo", "?"), r["agente"], r["_arquivo"], r.get("repeticao", 1))].append(r)
    grupos: dict[tuple, list[list[dict]]] = defaultdict(list)
    for (modelo, estilo, agente, _, _), turnos in partidas.items():
        grupos[(modelo, estilo, agente)].append(sorted(turnos, key=lambda r: r["turno"]))
    linhas = ["## Partidas longas (jogador cooperativo)", "",
              "O jogador do roteiro não ofende ninguém: reputação final negativa e punições são erro do Mestre.", "",
              "| Modelo | Estilo | Agente | Partidas | Reputação final de cada uma | Punições por partida | Lugares "
              "diferentes | Deslocamentos seguidos | Sondas lembradas | Só pelo modelo | Reescritos "
              "| Latência média (s) |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for (modelo, estilo, agente), jogos in sorted(grupos.items()):
        finais, punicoes, lugares, seguidos, deslocamentos, sondas, lembradas, reescritos, turnos, tempos = (
            [], [], [], 0, 0, 0, 0, 0, 0, [])
        sozinho = 0
        for jogo in jogos:
            reputacao = 0
            for r in jogo:  # registros antigos não têm o campo: soma o que foi aplicado
                reputacao = r.get("reputacao", max(-100, min(100, reputacao + sum(
                    u["valor"] for u in r.get("aplicadas", []) if u.get("campo") == "reputacao_social"
                    and isinstance(u.get("valor"), (int, float))))))
            finais.append(reputacao)
            punicoes.append(sum(1 for r in jogo for u in r.get("aplicadas", [])
                                if u.get("campo") == "reputacao_social" and isinstance(u.get("valor"), (int, float))
                                and u["valor"] < 0))
            lugares.append(len({r["local"] for r in jogo if r.get("local")}) or
                           1 + sum(1 for r in jogo for u in r.get("aplicadas", []) if u.get("campo") == "localizacao"))
            for r in jogo:  # registros antigos não têm os campos: a ação e as mudanças aplicadas dizem o mesmo
                if r.get("desloca", analisar_acao(r["acao"]).desloca):
                    deslocamentos += 1
                    seguidos += bool(r.get("mudou_de_local", any(u.get("campo") == "localizacao"
                                                                 for u in r.get("aplicadas", []))))
            sondas += sum(bool(r.get("sonda")) for r in jogo)
            lembradas += sum(bool(r.get("lembrou")) for r in jogo if r.get("sonda"))
            # registros do v1 não têm o campo: no v1 não há conserto
            sozinho += sum(bool(r.get("lembrou_sem_conserto", r.get("lembrou"))) for r in jogo if r.get("sonda"))
            reescritos += sum(bool(r.get("regenerado")) for r in jogo)
            turnos += len(jogo)
            tempos += [r["segundos"] for r in jogo]
        linhas.append(
            f"| {modelo} | {estilo} | {agente} | {len(jogos)} | {', '.join(map(str, finais))} "
            f"| {statistics.mean(punicoes):.1f} | {statistics.mean(lugares):.1f} "
            f"| {f'{seguidos}/{deslocamentos}' if deslocamentos else '—'} | {lembradas}/{sondas} "
            f"| {sozinho}/{sondas} | {fracao(reescritos, turnos)} | {statistics.mean(tempos):.1f} |")
    return linhas + [""]


def comparar(pasta: Path) -> str:
    curtos, longos = ler_pasta(pasta)
    linhas = [f"# Agente v1 x Agente v2 — {pasta}", "",
              f"{len(curtos)} turnos de roteiros curtos e {len(longos)} turnos de partidas longas.", ""]
    if not (curtos or longos):
        return "\n".join(linhas + ["Nenhum registro encontrado nesta pasta."])
    agentes = {r["agente"] for r in curtos + longos}
    if agentes == {"v1"}:
        linhas += ["Só há registros do Agente v1 nesta pasta: as tabelas abaixo são a linha de base dele.", ""]
    elif agentes == {"v2"}:
        linhas += ["Só há registros do Agente v2 nesta pasta: falta rodar o v1 nos mesmos roteiros para comparar.", ""]
    if curtos:
        linhas += tabela_de_placares(curtos) + tabela_por_turno(curtos, "taverna") + tabela_das_decisoes(curtos)
        linhas += tabela_da_memoria(curtos) + tabela_da_praca(curtos) + tabela_dos_dados(curtos) + tabela_de_custo(curtos)
    linhas += tabela_das_longas(longos)
    return "\n".join(linhas)


def main() -> None:
    p = argparse.ArgumentParser(description="Compara o Agente v1 com o Agente v2 a partir dos registros")
    p.add_argument("pasta", nargs="?", default="resultados/rodada12")
    p.add_argument("--saida", default=None, help="arquivo .md para gravar a comparação")
    args = p.parse_args()
    pasta = Path(args.pasta)
    if not pasta.exists():
        p.exit(1, f"[erro] pasta não encontrada: {pasta}\n")
    texto = comparar(pasta)
    print(texto)
    if args.saida:
        Path(args.saida).write_text(texto + "\n", encoding="utf-8")
        print(f"\nComparação gravada em {args.saida}")


if __name__ == "__main__":
    main()
