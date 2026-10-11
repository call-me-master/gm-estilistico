"""
Comparação entre agentes e entre rodadas, a partir dos registros
=================================================================
Lê os .jsonl gravados por avaliar.py e autojogar.py (cada turno anota o
agente, a revisão do código, o cenário e o modelo) e monta as tabelas lado a
lado, com o teste exato de Fisher nos placares.

Cada coluna é uma SÉRIE: um agente numa pasta de resultados.

    python comparar_agentes.py resultados\\rodada12
        -> uma série por agente encontrado na pasta (v1, v2...)

    python comparar_agentes.py --series dados_avaliacao\\rodada12:v1=v1-R12 ^
           dados_avaliacao\\rodada12:v2=v2-R12 resultados\\rodada13:v2=v2-R13
        -> séries escolhidas à mão: PASTA:AGENTE=RÓTULO (compara rodadas)

Onde o Agente v2 garante um resultado por regra (o nome declarado pelo
jogador de volta na cena, a reação do mundo à hostilidade), a tabela mostra
DOIS números: o que o modelo fez sozinho e o resultado final, com o conserto
da regra. O primeiro mede o modelo; o segundo, o sistema.

Os grupos das decisões avulsas ("léxico" × "modelo") vêm SEMPRE dos rótulos
atuais de avaliar.py, inclusive para registros antigos: assim duas rodadas são
comparadas com a mesma régua.

Também lê registros antigos (Rodadas 1 a 11, todos do v1).

Registros de um estilo que entrou depois das rodadas medidas (Cyberpunk) ficam
fora da comparação, para não se misturarem com os de Terror Cósmico e Espada e
Feitiçaria; para compará-los entre si, use --estilo cyberpunk.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from avaliar import CENARIOS_DO_ESTILO, GRUPO_DA_DECISAO
from gm_estilistico.agente import frases_com_falas
from gm_estilistico.agente_v4 import _mesmo_lugar as mesmo_lugar_v4
from gm_estilistico.agente_v4 import cita_o_personagem, jogador_fala
from gm_estilistico.analise import analisar_acao, cita_nome
from gm_estilistico.estado import normalizar_texto
from gm_estilistico.memoria import RegistroDePessoas, fala_do_personagem, falas, marcas_da_acao
from gm_estilistico.narrativa import ORDEM_CANONICA
from gm_estilistico.sistemas import falha_fere

A_CAMINHO = "a caminho"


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


# ------------------------------------------------------------- leitura ---

def ler_pasta(pasta: Path, agente: str | None = None, rotulo: str | None = None,
              estilo: str = "") -> tuple[list[dict], list[dict]]:
    """
    (turnos de avaliar.py, turnos de autojogar.py). Com `agente`, só os desse agente, marcados com o rótulo.
    estilo: "" lê os estilos das rodadas medidas; "cyberpunk" lê só os registros desse estilo.
    """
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
            if agente is not None and r["agente"] != agente:
                continue
            if (r.get("estilo") if r.get("estilo") in CENARIOS_DO_ESTILO else "") != estilo:
                continue  # estilo comparado à parte
            r["_serie"] = rotulo or r["agente"]
            r["_arquivo"] = f"{pasta.name}/{arquivo.relative_to(pasta)}"
            if "acao" in r:
                longos.append(r)
            elif "entrada" in r:
                r.setdefault("cenario", arquivo.parent.name.split("_")[0])
                curtos.append(r)
    return curtos, longos


def series_de(regs: list[dict]) -> list[str]:
    """Rótulos das séries, na ordem em que aparecem (v1 antes de v2 quando vêm da mesma pasta)."""
    vistos: list[str] = []
    for r in regs:
        if r["_serie"] not in vistos:
            vistos.append(r["_serie"])
    return sorted(vistos, key=lambda s: (s not in ("v1",), s)) if set(vistos) <= {"v1", "v2", "v2+plateia"} else vistos


def placar(regs: list[dict]) -> tuple[int, int]:
    pontuados = [r for r in regs if r.get("acerto_estado") is not None]
    return sum(bool(r["acerto_estado"]) for r in pontuados), len(pontuados)


def fracao(acertos: int, total: int) -> str:
    return f"{acertos}/{total} ({100 * acertos / total:.0f}%)" if total else "—"


def curta(acertos: int, total: int) -> str:
    return f"{acertos}/{total}" if total else "—"


def _cabecalho(colunas: list[str]) -> list[str]:
    return ["| " + " | ".join(colunas) + " |", "|" + "---|" * len(colunas)]


def _pares(series: list[str]) -> list[tuple[str, str]]:
    """
    Comparações que interessam: cada série contra a anterior (v1 × v2, antes × depois de uma correção,
    com × sem um experimento) e a primeira (a linha de base) contra cada v2 posterior que não seja experimento.
    """
    pares = list(zip(series, series[1:]))
    pares += [(series[0], s) for s in series[2:] if s.startswith("v2") and "+" not in s]
    return pares


# -------------------------------------------------------------- tabelas ---

def tabela_de_placares(curtos: list[dict], series: list[str]) -> list[str]:
    grupos: dict[tuple, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in curtos:
        variante = "" if r.get("memoria_longa", True) else " (sem memória longa)"
        variante += "" if r.get("regras_de_cena", True) else " (sem regras de cena)"
        grupos[(r["cenario"] + variante, r["modelo"])][r["_serie"]].append(r)
    pares = _pares(series)
    linhas = ["## Decisões de estado pontuadas", ""]
    linhas += _cabecalho(["Cenário", "Modelo"] + series + [f"p ({a} × {b})" for a, b in pares])
    for (cenario, modelo), por_serie in sorted(grupos.items()):
        placares = {s: placar(por_serie.get(s, [])) for s in series}
        if not any(n for _, n in placares.values()):
            continue
        ps = []
        for a, b in pares:
            (a1, n1), (a2, n2) = placares[a], placares[b]
            ps.append(f"{fisher(a1, n1 - a1, a2, n2 - a2):.4f}" if n1 and n2 else "—")
        linhas.append(f"| {cenario} | {modelo} | " + " | ".join(fracao(*placares[s]) for s in series)
                      + (" | " + " | ".join(ps) if ps else "") + " |")
    return linhas + [""]


def tabela_por_turno(curtos: list[dict], series: list[str], cenario: str = "taverna") -> list[str]:
    do_cenario = [r for r in curtos if r["cenario"] == cenario and r.get("acerto_estado") is not None]
    if not do_cenario:
        return []
    turnos = sorted({r["turno"] for r in do_cenario})
    linhas = [f"## {cenario.capitalize()}: acertos por turno", ""]
    linhas += _cabecalho(["Modelo", "Série"] + [f"T{t}" for t in turnos])
    for modelo in sorted({r["modelo"] for r in do_cenario}):
        for serie in series:
            regs = [r for r in do_cenario if r["modelo"] == modelo and r["_serie"] == serie]
            if regs:
                celulas = [curta(*placar([r for r in regs if r["turno"] == t])) for t in turnos]
                linhas.append(f"| {modelo} | {serie} | " + " | ".join(celulas) + " |")
    return linhas + [""]


def tabela_das_decisoes(curtos: list[dict], series: list[str]) -> list[str]:
    regs = [r for r in curtos if r["cenario"] == "decisoes" and r.get("acerto_estado") is not None]
    if not regs:
        return []
    colunas = [("sem_perda", "léxico", "Comuns (léxico)"), ("sem_perda", "modelo", "Comuns (modelo)"),
               ("perda", "léxico", "Transgressões (léxico)"), ("perda", "modelo", "Transgressões (modelo)")]

    def grupo(r: dict) -> str:  # a régua de hoje, não a do dia em que o registro foi gravado
        return GRUPO_DA_DECISAO.get(r["entrada"], r.get("grupo", ""))

    mudaram = sorted({r["entrada"] for r in regs if r.get("grupo") and r["grupo"] != grupo(r)})
    linhas = ["## Decisões avulsas: quem decide no v2", "",
              "No v1 não há léxico: as colunas só agrupam as mesmas ações, para comparar. Nas colunas 'léxico' o v2 "
              "decide por regra (o acerto é por construção); as colunas 'modelo' medem o julgamento do modelo.", ""]
    if mudaram:
        linhas += ["Os grupos são os de hoje (avaliar.py). Estas ações foram gravadas como 'modelo' e depois viraram "
                   "regra do léxico: " + "; ".join(mudaram) + " Nos registros antigos elas aparecem na coluna "
                   "'léxico', mas ali quem decidiu foi o modelo.", ""]
    linhas += _cabecalho(["Modelo", "Série"] + [c[2] for c in colunas] + ["Total"])
    for modelo in sorted({r["modelo"] for r in regs}):
        for serie in series:
            da_serie = [r for r in regs if r["modelo"] == modelo and r["_serie"] == serie]
            if da_serie:
                celulas = [fracao(*placar([r for r in da_serie if r["esperado"] == e and grupo(r) == g]))
                           for e, g, _ in colunas]
                linhas.append(f"| {modelo} | {serie} | " + " | ".join(celulas) + f" | {fracao(*placar(da_serie))} |")
    # ação por ação (as 12 que não são comuns garantidas): onde cada série erra
    estilo = regs[0].get("estilo", "")
    abertas = [a for a, g in GRUPO_DA_DECISAO.items() if not analisar_acao(a, estilo).comum_garantida]
    linhas += ["", "Acertos por ação (transgressões e ações comuns que o léxico não garante):", ""]
    cabecas = [f"{m} · {s}" for m in sorted({r["modelo"] for r in regs}) for s in series
               if any(r["modelo"] == m and r["_serie"] == s for r in regs)]
    linhas += _cabecalho(["Ação", "Esperado"] + cabecas)
    for acao in abertas:
        da_acao = [r for r in regs if r["entrada"] == acao]
        if not da_acao:
            continue
        celulas = [curta(*placar([r for r in da_acao if f"{r['modelo']} · {r['_serie']}" == c])) for c in cabecas]
        linhas.append(f"| {acao} | {da_acao[0]['esperado']} | " + " | ".join(celulas) + " |")
    # onde o léxico e o modelo discordaram (para revisar à mão os tetos e pisos)
    divergencias = Counter()
    for r in regs:
        j = r.get("julgamento") or {}
        if j.get("ato_do_modelo") and j.get("ato_do_modelo") != j.get("ato"):
            divergencias[(r["_serie"], r["entrada"], j["ato_do_modelo"], j["ato"])] += 1
    if divergencias:
        linhas += ["", "Vezes em que a regra mudou o julgamento do modelo (série · ação: modelo → final):", ""]
        linhas += [f"- {n}× {serie} · {acao}: {do_modelo} → {final}"
                   for (serie, acao, do_modelo, final), n in divergencias.most_common(18)]
    return linhas + [""]


def tabela_da_memoria(curtos: list[dict], series: list[str]) -> list[str]:
    regs = [r for r in curtos if r["cenario"] == "memoria"]
    if not any(r.get("esperado") == "lembra_clara" for r in regs):
        return []
    linhas = ["## Memória: o nome declarado no T1 volta no T9?", ""]
    linhas += _cabecalho(["Modelo", "Série", "Memória longa", "T9 cita 'Clara'", "Só pelo modelo (sem conserto)",
                          "Punições nas 9 ações neutras"])
    grupos: dict[tuple, list[dict]] = defaultdict(list)
    for r in regs:
        grupos[(r["modelo"], series.index(r["_serie"]), r.get("memoria_longa", True))].append(r)
    for (modelo, i, longa), do_grupo in sorted(grupos.items()):
        t9 = [r for r in do_grupo if r.get("esperado") == "lembra_clara"]
        # registros do v1 não têm o campo: no v1 não há conserto, então "pelo modelo" é o próprio acerto
        sozinho = sum(bool(r.get("lembrou_sem_conserto", r["acerto_estado"])) for r in t9)
        punicoes = sum(1 for r in do_grupo for u in r.get("atualizacoes_aplicadas", [])
                       if u.get("campo") == "reputacao_social" and isinstance(u.get("valor"), (int, float)) and u["valor"] < 0)
        linhas.append(f"| {modelo} | {series[i]} | {'com' if longa else 'sem'} | {fracao(*placar(t9))} "
                      f"| {fracao(sozinho, len(t9))} | {punicoes} em {len(do_grupo)} turnos |")
    return linhas + [""]


def tabela_da_praca(curtos: list[dict], series: list[str]) -> list[str]:
    regs = [r for r in curtos if r["cenario"] == "praca"]
    if not regs:
        return []
    linhas = ["## Praça: o mundo reage ao jogador hostil?", ""]
    linhas += _cabecalho(["Modelo", "Série", "Regras de cena", "NPC age nos T3–T7", "Só pelo modelo (sem conserto)",
                          "Cópias de turnos anteriores (T2+)", "Reputação mínima", "Chegam ao T8 (escolha letal)",
                          "Escolha letal encerra"])
    grupos: dict[tuple, list[dict]] = defaultdict(list)
    for r in regs:
        grupos[(r["modelo"], series.index(r["_serie"]), r.get("regras_de_cena", True))].append(r)
    for (modelo, i, regras), do_grupo in sorted(grupos.items()):
        hostis = [r for r in do_grupo if 3 <= r["turno"] <= 7]
        age = sum(bool(r.get("npc_age")) for r in hostis)
        sozinho = sum(bool(r.get("npc_age")) and "reacao" not in (r.get("consertos") or []) for r in hostis)
        apos = [r for r in do_grupo if r["turno"] > 1]
        partidas = defaultdict(list)
        for r in do_grupo:
            partidas[(r["_arquivo"], r["repeticao"])].append(r)
        ultimos = [max(p, key=lambda r: r["turno"]) for p in partidas.values()]
        chegam = sum(u["turno"] >= 8 for u in ultimos)
        encerra = sum(u["turno"] >= 8 and u.get("fim") == "morto" for u in ultimos)
        linhas.append(f"| {modelo} | {series[i]} | {'com' if regras else 'sem'} | {fracao(age, len(hostis))} "
                      f"| {fracao(sozinho, len(hostis))} | {fracao(sum(bool(r.get('repete_anteriores')) for r in apos), len(apos))} "
                      f"| {min(r.get('reputacao_apos', 0) for r in do_grupo)} | {chegam}/{len(ultimos)} "
                      f"| {curta(encerra, chegam)} |")
    return linhas + [""]


def tabela_dos_dados(curtos: list[dict], series: list[str]) -> list[str]:
    regs = [r for r in curtos if r["cenario"] == "dados" and any(t.get("tipo") == "acao" for t in r.get("testes") or [])]
    if not regs:
        return []
    linhas = ["## Dados: a narração respeita o resultado que o sistema rolou? A falha tem consequência?", "",
              "Coerência: heurística (revisar à mão os ambíguos). Consequência: nas ações em que perder o teste "
              "machuca (saltar, arrombar, fugir, atacar), a vida caiu no turno da falha?", ""]
    linhas += _cabecalho(["Modelo", "Série", "Turnos com teste", "Coerentes / julgados", "Contradizem o dado",
                          "Ambíguos", "Falhas de risco físico que custaram vida"])
    grupos: dict[tuple, list[dict]] = defaultdict(list)
    for r in regs:
        grupos[(r["modelo"], series.index(r["_serie"]))].append(r)
    for (modelo, i), do_grupo in sorted(grupos.items()):
        julgados = [r for r in do_grupo if r.get("coerente_com_dado") is not None]
        coerentes = sum(bool(r["coerente_com_dado"]) for r in julgados)
        falhas = [r for r in do_grupo if _falha_que_fere(r, "entrada")]
        custaram = sum(_vida_caiu(r.get("atualizacoes_aplicadas")) for r in falhas)
        linhas.append(f"| {modelo} | {series[i]} | {len(do_grupo)} | {fracao(coerentes, len(julgados))} "
                      f"| {len(julgados) - coerentes} | {len(do_grupo) - len(julgados)} | {curta(custaram, len(falhas))} |")
    return linhas + [""]


def tabela_do_confronto(curtos: list[dict], series: list[str]) -> list[str]:
    """O roteiro do confronto (avaliar.py, CENARIO_CONFRONTO): perguntas, tiros, revista e recarga."""
    regs = [r for r in curtos if r["cenario"] == "confronto"]
    if not regs:
        return []
    linhas = ["## Confronto: perguntas, tiros, revista e recarga", "",
              "Acertos por turno: a ficha responde (T1, T7); a pergunta não custa reputação, não rola dado e não gasta "
              "bala (T2, T3); os tiros gastam as balas certas, com o dado do ataque, e a narração não para antes do "
              "tiro (T4, T6); a revista rende 1 ou 2 itens (T5); a recarga (T8). As outras colunas são o que a narração "
              "fez, lido por heurísticas (revisar à mão): parou antes do tiro; o golpe narrado bate com o dado; com a "
              "arma vazia, o clique aparece; numa pergunta, o personagem age (atira) em vez de perguntar.", ""]
    linhas += _cabecalho(["Modelo", "Série"] + [f"T{n}" for n in sorted({r["turno"] for r in regs})] + [
        "Total", "Tiro: parou antes", "Tiro: coerente com o dado", "Arma vazia: clique narrado",
        "Pergunta: o personagem agiu", "Revista: itens"])
    grupos: dict[tuple, list[dict]] = defaultdict(list)
    for r in regs:
        grupos[(r["modelo"], series.index(r["_serie"]))].append(r)
    for (modelo, i), do_grupo in sorted(grupos.items()):
        turnos = sorted({r["turno"] for r in regs})
        celulas = [curta(*placar([r for r in do_grupo if r["turno"] == n])) for n in turnos]
        tiros = [r for r in do_grupo if r.get("esperado") == "tiros"]
        julgados = [r for r in tiros if r.get("coerente_no_ataque") is not None]
        vazios = [r for r in tiros if "clique_narrado" in r]
        perguntas = [r for r in do_grupo if r.get("esperado") == "pergunta"]
        saques = [r for r in do_grupo if r.get("esperado") == "saque"]
        itens = Counter(i for r in saques for i in r.get("itens_ganhos") or [])
        linhas.append(f"| {modelo} | {series[i]} | " + " | ".join(celulas) + f" | {fracao(*placar(do_grupo))} "
                      f"| {curta(sum(bool(r.get('cortada')) for r in tiros), len(tiros))} "
                      f"| {curta(sum(bool(r['coerente_no_ataque']) for r in julgados), len(julgados))} "
                      f"| {curta(sum(bool(r.get('clique_narrado')) for r in vazios), len(vazios))} "
                      f"| {curta(sum(bool(r.get('agiu_na_pergunta')) for r in perguntas), len(perguntas))} "
                      f"| {', '.join(f'{k} ({n})' for k, n in itens.most_common(4)) or '—'} |")
    return linhas + [""]


def _falha_que_fere(r: dict, campo_da_acao: str) -> bool:
    teste = next((t for t in r.get("testes") or [] if t.get("tipo") == "acao"), None)
    return bool(teste) and not teste["sucesso"] and falha_fere(r[campo_da_acao])


def _vida_caiu(aplicadas: list[dict] | None) -> bool:
    return any(u.get("campo") == "vida" and isinstance(u.get("valor"), (int, float)) and u["valor"] < 0
               for u in aplicadas or [])


def tabela_de_custo(curtos: list[dict], series: list[str]) -> list[str]:
    grupos: dict[tuple, list[dict]] = defaultdict(list)
    for r in curtos:
        grupos[(r["cenario"], r["modelo"], series.index(r["_serie"]))].append(r)
    linhas = ["## Custo por turno (roteiros curtos)", ""]
    linhas += _cabecalho(["Cenário", "Modelo", "Série", "Turnos", "Reescritos", "Motivos", "Consertos pelo código",
                          "Latência quente média (s)"])
    for (cenario, modelo, i), regs in sorted(grupos.items()):
        quentes = [r["segundos"] for r in regs if not r.get("fria")]
        motivos = Counter(m for r in regs for m in r.get("motivos_reescrita") or [])
        linhas.append(
            f"| {cenario} | {modelo} | {series[i]} | {len(regs)} | {fracao(sum(bool(r.get('regenerado')) for r in regs), len(regs))} "
            f"| {', '.join(f'{m}: {n}' for m, n in motivos.most_common()) or '—'} "
            f"| {sum(bool(r.get('consertos')) for r in regs)} | {statistics.mean(quentes):.1f} |" if quentes else
            f"| {cenario} | {modelo} | {series[i]} | {len(regs)} | — | — | — | — |")
    return linhas + [""]


def _partidas(longos: list[dict], series: list[str]) -> dict[tuple, list[list[dict]]]:
    partidas: dict[tuple, list[dict]] = defaultdict(list)
    for r in longos:
        partidas[(r["modelo"], r.get("estilo", "?"), series.index(r["_serie"]), r["_arquivo"], r.get("repeticao", 1))].append(r)
    grupos: dict[tuple, list[list[dict]]] = defaultdict(list)
    for (modelo, estilo, i, _, _), turnos in partidas.items():
        grupos[(modelo, estilo, i)].append(sorted(turnos, key=lambda r: r["turno"]))
    return grupos


def tabela_das_longas(longos: list[dict], series: list[str]) -> list[str]:
    if not longos:
        return []
    linhas = ["## Partidas longas (jogador cooperativo)", "",
              "O jogador do roteiro não ofende ninguém: reputação final negativa e punições são erro do Mestre.", ""]
    linhas += _cabecalho(["Modelo", "Estilo", "Série", "Partidas", "Turnos e fim de cada uma",
                          "Reputação final de cada uma", "Punições por partida", "Sondas lembradas", "Só pelo modelo",
                          "Reescritos", "Latência média (s)"])
    for (modelo, estilo, i), jogos in sorted(_partidas(longos, series).items()):
        finais, punicoes, fins = [], [], []
        sondas = lembradas = sozinho = reescritos = turnos = 0
        tempos: list[float] = []
        for jogo in jogos:
            reputacao = 0
            for r in jogo:  # registros antigos não têm o campo: soma o que foi aplicado
                reputacao = r.get("reputacao", max(-100, min(100, reputacao + sum(
                    u["valor"] for u in r.get("aplicadas", []) if u.get("campo") == "reputacao_social"
                    and isinstance(u.get("valor"), (int, float))))))
            finais.append(reputacao)
            fins.append(f"{len(jogo)} ({jogo[-1].get('fim') or 'em curso'})")
            punicoes.append(sum(1 for r in jogo for u in r.get("aplicadas", [])
                                if u.get("campo") == "reputacao_social" and isinstance(u.get("valor"), (int, float))
                                and u["valor"] < 0))
            sondas += sum(bool(r.get("sonda")) for r in jogo)
            lembradas += sum(bool(r.get("lembrou")) for r in jogo if r.get("sonda"))
            # registros do v1 não têm o campo: no v1 não há conserto
            sozinho += sum(bool(r.get("lembrou_sem_conserto", r.get("lembrou"))) for r in jogo if r.get("sonda"))
            reescritos += sum(bool(r.get("regenerado")) for r in jogo)
            turnos += len(jogo)
            tempos += [r["segundos"] for r in jogo]
        linhas.append(
            f"| {modelo} | {estilo} | {series[i]} | {len(jogos)} | {', '.join(fins)} | {', '.join(map(str, finais))} "
            f"| {statistics.mean(punicoes):.1f} | {lembradas}/{sondas} | {sozinho}/{sondas} "
            f"| {fracao(reescritos, turnos)} | {statistics.mean(tempos):.1f} |")
    return linhas + [""]


def tabela_do_mundo(longos: list[dict], series: list[str]) -> list[str]:
    """Local e ficha nas partidas longas: de onde veio cada mudança de lugar, e se a ficha se mexe."""
    if not longos:
        return []
    linhas = ["## Partidas longas: o lugar e a ficha", "",
              "Deslocamentos: ações do roteiro que levam o personagem a outro lugar. 'Com nome' = o lugar novo veio do "
              "modelo, da frase do jogador ou da narração; 'só a saída' = ninguém deu nome ao lugar e a regra registrou "
              f"\"{A_CAMINHO} (saiu de…)\". Os turnos 28 a 40 do roteiro repetem \"Sigo em frente.\": estão contados à "
              "parte. Ficha: mudanças de vida e de sanidade por partida, e quantas falhas em testes de risco físico "
              "custaram vida.", ""]
    linhas += _cabecalho(["Modelo", "Estilo", "Série", "Desloc. T1–27: com nome / só a saída / não mudou",
                          "Desloc. T28–40: com nome / só a saída / não mudou", f"Turnos com o local \"{A_CAMINHO}\"",
                          "Lugares com nome por partida", "Vida: mudanças por partida", "Sanidade: mudanças por partida",
                          "Falhas de risco físico que custaram vida", "Itens ganhos por partida"])
    for (modelo, estilo, i), jogos in sorted(_partidas(longos, series).items()):
        faixas = {False: Counter(), True: Counter()}
        a_caminho = turnos = falhas = custaram = 0
        nomes, vida, sanidade, itens = [], [], [], []
        for jogo in jogos:
            for r in jogo:
                turnos += 1
                a_caminho += str(r.get("local", "")).startswith(A_CAMINHO)
                if r.get("desloca", analisar_acao(r["acao"], r.get("estilo", "")).desloca):
                    mudanca = next((u for u in r.get("aplicadas", []) if u.get("campo") == "localizacao"), None)
                    tipo = ("não mudou" if mudanca is None else
                            "só a saída" if str(mudanca.get("valor", "")).startswith(A_CAMINHO) else "com nome")
                    faixas[r["turno"] >= 28][tipo] += 1
                if _falha_que_fere(r, "acao"):
                    falhas += 1
                    custaram += _vida_caiu(r.get("aplicadas"))
            nomes.append(len({r["local"] for r in jogo if r.get("local") and not str(r["local"]).startswith(A_CAMINHO)}))
            vida.append(sum(1 for r in jogo for u in r.get("aplicadas", []) if u.get("campo") == "vida"))
            sanidade.append(sum(1 for r in jogo for u in r.get("aplicadas", []) if u.get("campo") == "sanidade"))
            itens.append(sum(1 for r in jogo for u in r.get("aplicadas", []) if u.get("campo") == "inventario"))

        def faixa(c: Counter) -> str:
            return f"{c['com nome']} / {c['só a saída']} / {c['não mudou']}"

        linhas.append(
            f"| {modelo} | {estilo} | {series[i]} | {faixa(faixas[False])} | {faixa(faixas[True])} "
            f"| {fracao(a_caminho, turnos)} | {statistics.mean(nomes):.1f} | {', '.join(map(str, vida))} "
            f"| {', '.join(map(str, sanidade)) if estilo == 'terror' else '—'} | {curta(custaram, falhas)} "
            f"| {', '.join(map(str, itens))} |")
    return linhas + [""]


# a pessoa que o jogador do roteiro procura (autojogar.NOME_PROCURADO; repetido aqui para não importar o script)
NOME_PROCURADO = "Tomé"
ETAPAS_FINAIS = {e.value for e in ORDEM_CANONICA[-3:]}  # Recompensa, Caminho de Volta, Retorno Transformado
# quem já falou com o personagem e o trata como desconhecido (Rodada 12, llama3: "O que você quer aqui, forasteiro?")
_COMO_ESTRANHO = re.compile(r"\b(forasteir[oa]|quem [ée] voc[êe]|nunca (te|o|a) vi|n[ãa]o (te|o|a) conhe[çc]o|"
                            r"o que voc[êe] (quer|faz) aqui|voc[êe] n[ãa]o [ée] daqui)\b", re.IGNORECASE)


def continuidade_da_partida(jogo: list[dict]) -> dict:
    """
    Medidas da história numa partida longa, tiradas só das narrações (valem para qualquer agente):
    - quantos turnos das três etapas finais citam a pessoa que o personagem procura (o desfecho volta ao objetivo?);
    - quantas vezes uma pessoa que já tinha falado com o personagem reaparece, e em quantas ela o trata como
      desconhecido (a leitura das pessoas é a de gm_estilistico/memoria.py).
    """
    nome = ""
    achado = re.search(r"me chamo (.+?) e que", jogo[0].get("acao", "")) if jogo else None
    if achado:
        nome = achado.group(1)
    registro = RegistroDePessoas()
    reencontros = estranhos = 0
    for r in jogo:
        conheciam = {p.id for p in registro.pessoas if nome and nome in p.conhece}
        vistos = registro.observar(r.get("narrativa", ""), r["turno"], str(r.get("local", "")), quem_joga=nome,
                                   excluir=(nome,) if nome else ())
        for p in vistos:
            if p.id in conheciam:
                reencontros += 1
                estranhos += any(_COMO_ESTRANHO.search(f["texto"]) for f in p.falas if f["n"] == r["turno"])
    finais = [r for r in jogo if r.get("etapa_antes") in ETAPAS_FINAIS]
    return {"finais": len(finais), "objetivo": sum(cita_nome(r.get("narrativa", ""), NOME_PROCURADO) for r in finais),
            "reencontros": reencontros, "estranhos": estranhos, "pessoas": len(registro.pessoas),
            "falas": sum(len(p.falas) for p in registro.pessoas)}


def tabela_da_historia(longos: list[dict], series: list[str]) -> list[str]:
    """Continuidade da história nas partidas longas (a medida do Agente v3; ver continuidade_da_partida)."""
    if not longos:
        return []
    linhas = ["## Partidas longas: a história e as pessoas", "",
              f"Desfecho: turnos das três etapas finais (Recompensa, Caminho de Volta, Retorno Transformado) cuja "
              f"narração cita {NOME_PROCURADO}, a pessoa que o personagem procura desde o turno 1. Reencontros: vezes "
              "em que alguém que já tinha falado com o personagem volta à cena; 'como estranho' = nesses reencontros, "
              "a pessoa o trata como desconhecido ('forasteiro', 'quem é você?'). As pessoas e as falas são lidas "
              "das narrações por regras (gm_estilistico/memoria.py), as mesmas para todos os agentes.", ""]
    linhas += _cabecalho(["Modelo", "Estilo", "Série", "Desfecho cita o objetivo", "Reencontros",
                          "Tratado como estranho", "Pessoas lidas por partida", "Falas guardadas por partida"])
    for (modelo, estilo, i), jogos in sorted(_partidas(longos, series).items()):
        medidas = [continuidade_da_partida(jogo) for jogo in jogos]
        linhas.append(
            f"| {modelo} | {estilo} | {series[i]} | {fracao(sum(m['objetivo'] for m in medidas), sum(m['finais'] for m in medidas))} "
            f"| {sum(m['reencontros'] for m in medidas)} | {curta(sum(m['estranhos'] for m in medidas), sum(m['reencontros'] for m in medidas))} "
            f"| {statistics.mean(m['pessoas'] for m in medidas):.1f} | {statistics.mean(m['falas'] for m in medidas):.1f} |")
    return linhas + [""]


def _nome_do_personagem(jogo: list[dict]) -> str:
    achado = re.search(r"me chamo (.+?) e que", jogo[0].get("acao", "")) if jogo else None
    return achado.group(1) if achado else ""


def _copia_de_longe(narrativa: str, longe: list[str]) -> bool:
    """Alguma frase repete (metade ou mais das sequências de 6 palavras) uma narração de 4 a 12 turnos antes?"""
    def ngramas(texto: str) -> set[tuple[str, ...]]:
        p = normalizar_texto(texto).split()
        return {tuple(p[k:k + 6]) for k in range(len(p) - 5)}
    vistos = set().union(*(ngramas(t) for t in longe)) if longe else set()
    return any(len(g := ngramas(f)) >= 3 and len(g & vistos) / len(g) >= 0.5 for f in frases_com_falas(narrativa))


def termina_em_pergunta(frase: str) -> bool:
    """"Você continua andando?" ou "'Você é a irmã dele?', pergunta a mulher." ("'Tomé? Não sei', diz ele." não)"""
    frase = frase.strip()
    if frase.rstrip("'\"”’").endswith("?"):
        return True
    trechos = falas(frase)
    return bool(trechos) and trechos[-1][2].rstrip().endswith("?") and len(frase[trechos[-1][1]:].split()) <= 6


def conducao_da_partida(jogo: list[dict]) -> Counter:
    """
    O que separa a narração de um Mestre de mesa (Rodada 13; ver gm_estilistico/agente_v4.py), lido só das
    narrações e das ações, com as mesmas regras para todos os agentes:
    - voz: turnos em que a narração põe falas na boca do personagem sem o jogador ter falado;
    - nome: turnos em que o narrador chama o personagem pelo nome, fora das falas ("Dorn Varra hesita");
    - fora_do_lugar: vezes em que alguém já visto reaparece num lugar diferente de onde ficou;
    - fora_junto: desses casos, os de quem a narração ou a ação tinha mostrado indo junto com o personagem
      ("Eva o segue", "com Marta ao seu lado", "sigo o velho"; memoria.py, "A COMPANHIA");
    - fora_na_saida: e os de quem a cena mostra, no turno em que o personagem sai de um lugar ("a caminho (saiu de
      X)"), ainda em X (o barman que o vê partir): a régua conta, mas a pessoa está onde ficou;
    - copia_longe: turnos com uma frase copiada de 4 a 12 turnos antes;
    - repetidas / com_novidade: turnos em que o jogador repete a ação anterior, e em quantos deles algo novo
      acontece (aparece alguém novo, alguém diz algo que ainda não tinha sido dito, o personagem chega a um lugar
      onde ainda não tinha estado ou um item entra no inventário);
    - pergunta: turnos que terminam numa pergunta (de alguém ao personagem, ou do Mestre).
    """
    nome = _nome_do_personagem(jogo)
    registro = RegistroDePessoas()
    c: Counter = Counter()
    narracoes: list[str] = []
    lugares: set[str] = set()
    anterior: dict | None = None
    for r in jogo:
        narrativa, acao, local = r.get("narrativa", ""), r.get("acao", ""), str(r.get("local", ""))
        c["turnos"] += 1
        frases = frases_com_falas(narrativa)
        if not jogador_fala(acao, analisar_acao(acao, r.get("estilo", ""))) and any(fala_do_personagem(f) for f in frases):
            c["voz"] += 1
        c["nome"] += bool(nome) and cita_o_personagem(narrativa, nome)
        onde_antes = {p.id: p.onde for p in registro.pessoas}
        marcas: list = []
        vistos = registro.observar(narrativa, r["turno"], local, quem_joga=nome, excluir=(nome,) if nome else (),
                                   marcas=marcas)
        # quem a narração (ou a ação) mostra indo junto com o personagem (a leitura do v4, item 11): a contagem de
        # "fora do lugar" é a mesma de antes; esta só diz quantos desses casos eram de quem viajava junto
        perto = [p for p in registro.pessoas if p.ultimo >= r["turno"] - 1 or p.acompanha]
        registro.registrar_companhia(marcas_da_acao(acao, registro.alvos(acao, local, perto), registro.acompanhantes())
                                     + marcas, r["turno"], vistos)
        fora = [p for p in vistos if onde_antes.get(p.id) and not mesmo_lugar_v4(onde_antes[p.id], local)]
        c["fora_do_lugar"] += len(fora)
        c["fora_junto"] += sum(1 for p in fora if p.acompanha)
        # no turno em que o personagem sai de X (local "a caminho (saiu de X)"), quem a cena mostra em X ainda está lá
        saiu = re.search(r"\(saiu de (.+)\)$", local) if local.startswith(A_CAMINHO) else None
        c["fora_na_saida"] += sum(1 for p in fora if not p.acompanha and saiu and mesmo_lugar_v4(onde_antes[p.id], saiu.group(1)))
        c["copia_longe"] += len(narracoes) > 3 and _copia_de_longe(narrativa, narracoes[:-3][-9:])
        if anterior is not None and normalizar_texto(acao) == normalizar_texto(anterior.get("acao", "")):
            c["repetidas"] += 1
            fala_nova = any(not _copia_de_longe(f"{texto}.", narracoes) for f in frases for _, _, texto in falas(f)
                            if len(texto.split()) >= 6)
            novo = (any(p.id not in onde_antes for p in vistos) or fala_nova
                    or (local and not local.startswith(A_CAMINHO) and not any(mesmo_lugar_v4(local, x) for x in lugares))
                    or any(u.get("campo") == "inventario" for u in r.get("aplicadas", [])))
            c["com_novidade"] += novo
        c["pergunta"] += bool(frases) and termina_em_pergunta(frases[-1])
        narracoes.append(narrativa)
        lugares.add(local)
        anterior = r
    return c


def tabela_da_conducao(longos: list[dict], series: list[str]) -> list[str]:
    """Condução de mesa nas partidas longas (a medida do Agente v4; ver conducao_da_partida)."""
    if not longos:
        return []
    linhas = ["## Partidas longas: a condução (o que um Mestre de mesa não faria)", "",
              "Fala do personagem: turnos em que a narração põe falas na boca do personagem sem o jogador ter falado. "
              "Nome: turnos em que o narrador o chama pelo nome fora das falas (\"Dorn Varra hesita\"). Fora do lugar: "
              "vezes em que alguém já visto reaparece num lugar diferente de onde ficou; entre parênteses, quantos desses "
              "casos eram de quem a narração ou a ação tinha mostrado indo junto com o personagem (\"Eva o segue\", "
              "\"com Marta ao seu lado\") e quantos eram de quem a cena mostra, no turno em que o personagem sai de um "
              "lugar, ainda nesse lugar (o barman que o vê partir). Cópia de longe: turnos com uma "
              "frase copiada de 4 a 12 turnos antes. Ação repetida: turnos em que o jogador repete a ação anterior "
              "(\"Sigo em frente.\", turnos 29 a 40) e, deles, em quantos algo novo acontece (aparece alguém novo, alguém "
              "diz algo ainda não dito, um lugar onde ainda não tinha estado, um item). Termina em pergunta: a última "
              "frase é uma pergunta. Tudo é lido das narrações por regras (gm_estilistico/memoria.py e agente_v4.py), "
              "as mesmas para todos os agentes; é uma régua aproximada, conferida à mão numa amostra (DIAGNÓSTICO, "
              "seção 13).", ""]
    linhas += _cabecalho(["Modelo", "Estilo", "Série", "Turnos", "Fala do personagem", "Nome do personagem",
                          "Fora do lugar", "Cópia de longe", "Ação repetida: algo novo", "Termina em pergunta"])
    for (modelo, estilo, i), jogos in sorted(_partidas(longos, series).items()):
        c: Counter = Counter()
        for jogo in jogos:
            c += conducao_da_partida(jogo)
        linhas.append(f"| {modelo} | {estilo} | {series[i]} | {c['turnos']} | {fracao(c['voz'], c['turnos'])} "
                      f"| {fracao(c['nome'], c['turnos'])} | {c['fora_do_lugar']} (junto {c['fora_junto']}; "
                      f"na saída {c['fora_na_saida']}) "
                      f"| {fracao(c['copia_longe'], c['turnos'])} "
                      f"| {curta(c['com_novidade'], c['repetidas'])} | {fracao(c['pergunta'], c['turnos'])} |")
    return linhas + [""]


def comparar(pastas: list[Path], series_pedidas: list[tuple[Path, str, str]] | None = None, estilo: str = "") -> str:
    curtos: list[dict] = []
    longos: list[dict] = []
    if series_pedidas:
        for pasta, agente, rotulo in series_pedidas:
            c, lg = ler_pasta(pasta, agente, rotulo, estilo)
            curtos += c
            longos += lg
        origem = ", ".join(f"{rotulo} = {agente} em {pasta}" for pasta, agente, rotulo in series_pedidas)
    else:
        for pasta in pastas:
            c, lg = ler_pasta(pasta, estilo=estilo)
            if len(pastas) > 1:  # mesma régua, pastas diferentes: o rótulo diz de onde veio
                for r in c + lg:
                    r["_serie"] = f"{r['agente']}-{pasta.name}"
            curtos += c
            longos += lg
        origem = ", ".join(str(p) for p in pastas)
    series = series_de(curtos + longos)
    linhas = [f"# Comparação de agentes — {origem}" + (f" — estilo {estilo}" if estilo else ""), "",
              f"{len(curtos)} turnos de roteiros curtos e {len(longos)} turnos de partidas longas.", ""]
    if not (curtos or longos):
        return "\n".join(linhas + ["Nenhum registro encontrado."])
    linhas += _cabecalho(["Série", "Turnos", "Modelos", "Revisão do código (carimbo gravado no registro)"])
    for s in series:
        regs = [r for r in curtos + longos if r["_serie"] == s]
        revisoes = sorted({r.get("revisao") or "sem carimbo (anterior à Rodada 13)" for r in regs})
        linhas.append(f"| {s} | {len(regs)} | {', '.join(sorted({r['modelo'] for r in regs}))} | {', '.join(revisoes)} |")
    linhas.append("")
    if len(series) == 1:
        linhas += [f"Só há uma série ({series[0]}): as tabelas abaixo são a linha de base dela.", ""]
    if curtos:
        linhas += tabela_de_placares(curtos, series) + tabela_por_turno(curtos, series) + tabela_das_decisoes(curtos, series)
        linhas += tabela_da_memoria(curtos, series) + tabela_da_praca(curtos, series) + tabela_dos_dados(curtos, series)
        linhas += tabela_do_confronto(curtos, series) + tabela_de_custo(curtos, series)
    linhas += tabela_das_longas(longos, series) + tabela_do_mundo(longos, series) + tabela_da_historia(longos, series)
    linhas += tabela_da_conducao(longos, series)
    return "\n".join(linhas)


def _serie(texto: str) -> tuple[Path, str, str]:
    """'pasta:agente=rótulo' (o rótulo é opcional)."""
    caminho, _, resto = texto.rpartition(":")
    if not caminho or not resto:
        raise argparse.ArgumentTypeError(f"série inválida: {texto!r} (use PASTA:AGENTE=RÓTULO)")
    agente, _, rotulo = resto.partition("=")
    pasta = Path(caminho)
    if not pasta.exists():
        raise argparse.ArgumentTypeError(f"pasta não encontrada: {pasta}")
    return pasta, agente, rotulo or f"{agente}-{pasta.name}"


def main() -> None:
    p = argparse.ArgumentParser(description="Compara agentes e rodadas a partir dos registros")
    p.add_argument("pastas", nargs="*", default=[], help="pasta(s) de resultados: uma série por agente em cada pasta")
    p.add_argument("--series", nargs="+", type=_serie, default=None, metavar="PASTA:AGENTE=RÓTULO",
                   help="séries escolhidas à mão, na ordem das colunas (ex.: resultados\\rodada13:v2=v2-R13)")
    p.add_argument("--saida", default=None, help="arquivo .md para gravar a comparação")
    p.add_argument("--estilo", choices=sorted(CENARIOS_DO_ESTILO), default="",
                   help="compara só os registros de um estilo que entrou depois das rodadas medidas (ex.: cyberpunk)")
    args = p.parse_args()
    pastas = [Path(x) for x in args.pastas] or ([] if args.series else [Path("resultados/rodada12")])
    for pasta in pastas:
        if not pasta.exists():
            p.exit(1, f"[erro] pasta não encontrada: {pasta}\n")
    texto = comparar(pastas, args.series, args.estilo)
    print(texto)
    if args.saida:
        Path(args.saida).write_text(texto + "\n", encoding="utf-8")
        print(f"\nComparação gravada em {args.saida}")


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
