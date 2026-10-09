"""
Rodada 13 — confirma, com modelos de verdade, as correções feitas depois da Rodada 12 completa
===============================================================================================
Roda os MESMOS roteiros da Rodada 12 (mesmas repetições, temperatura 0,5) com o Agente v2 de
agora e monta a comparação com os registros da Rodada 12 que vêm no projeto
(dados_avaliacao/rodada12). O Agente v1 não mudou desde então: por padrão ele não é rodado de
novo. Para um modelo NOVO (que não estava na Rodada 12), use --com-v1.

    python rodada13.py                                  llama3.2:3b e llama3:latest, só o v2 (~4 h 30)
    python rodada13.py --modelos llama3.2:3b            um modelo só (~45 min)
    python rodada13.py --modelos gemma3:4b --com-v1     modelo novo: v1 e v2 nele
    python rodada13.py --rapida --modelos llama3.2:3b   menos repetições (~20 min), para uma primeira leitura
    python rodada13.py --api NOME --url-api https://.../v1    modelo online compatível com a API da OpenAI
                                                        (a chave vai na variável de ambiente GM_API_KEY)

    python rodada13.py --estilo cyberpunk --com-v1 --modelos llama3.2:3b
                                                        o estilo que entrou depois (não há Rodada 12 dele para
                                                        comparar: mede v1 e v2 nos mesmos roteiros, no vocabulário
                                                        do gênero, e a partida longa; ~1 h 30 num modelo de 3B)

Cada execução grava numa pasta nova (resultados/rodada13_AAAAMMDD_HHMM): nada se mistura com
rodadas anteriores. Um modelo termina inteiro antes de o próximo começar e a comparação é
refeita a cada modelo: pode parar quando quiser e mandar o que já saiu.

O que é medido além da Rodada 12:
  - a falha num teste de risco físico custa vida? (dados e partidas longas)
  - a ficha se mexe nas partidas longas? o lugar novo tem nome?
  - o exemplo central (mastigar a pedra na taverna) vale com o modelo pequeno?
  - EXPERIMENTO A/B "plateia": avisar o modelo de quem está na cena melhora o julgamento das
    ações que só ele julga, sem voltar a punir ações comuns? (decisões avulsas e taverna)
  - com --com-v3, o AGENTE V3 (v2 + memória do mundo: as pessoas, o que disseram, a crônica e o objetivo
    do personagem) nos roteiros em que a memória pesa: o de memória e as partidas longas. A tabela
    "a história e as pessoas" compara v2 e v3 (o desfecho volta ao que o personagem busca? quem já
    falou com ele o trata como estranho?).

    python rodada13.py --com-v3 --sem-plateia --modelos llama3.2:3b     v2 e v3 lado a lado (~1 h 30)
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE_R12 = AQUI / "dados_avaliacao" / "rodada12"
# (roteiro, repetições na rodada completa, repetições na rápida) — as da completa são as da Rodada 12
CURTOS = (("decisoes", 5, 2), ("taverna", 10, 5), ("memoria", 10, 5), ("praca", 5, 3), ("dados", 5, 3))
# o Agente v3 tem as regras do v2: só os roteiros em que a memória do mundo pesa
CURTOS_DO_V3 = ("memoria",)
PLATEIA = (("decisoes", 5, 2), ("taverna", 10, 5))
LONGAS = (("terror", 2, 1), ("fantasia", 2, 1))
TEMPERATURA = "0.5"


def _rodar(comando: list[str], titulo: str) -> bool:
    print(f"\n=== {titulo} ===", flush=True)
    inicio = time.perf_counter()
    codigo = subprocess.call([sys.executable] + comando, cwd=AQUI)
    print(f"--- {titulo}: {'ok' if codigo == 0 else 'FALHOU (código %d)' % codigo} em "
          f"{(time.perf_counter() - inicio) / 60:.1f} min", flush=True)
    return codigo == 0


def _alvo(modelo: str, tipo: str, url_api: str, script: str) -> list[str]:
    """Argumentos que escolhem o modelo em avaliar.py e em autojogar.py."""
    if tipo == "mock":
        return ["--mock"]
    if tipo == "api":
        return ["--openai", modelo, "--url-api", url_api] + (["--modelos"] if script == "avaliar" else [])
    if tipo == "claude":
        return ["--claude", modelo] + (["--modelos"] if script == "avaliar" else [])
    return ["--modelos", modelo] if script == "avaliar" else ["--modelo", modelo]


def comparar(pasta: Path, agentes: list[str], com_plateia: bool, estilo: str = "") -> None:
    if estilo:  # estilo sem rodada anterior: as séries são os agentes medidos agora
        _rodar(["comparar_agentes.py", str(pasta), "--estilo", estilo, "--saida", str(pasta / "comparacao.md")],
               f"comparação entre os agentes no estilo {estilo}")
        return
    series = []
    if BASE_R12.exists():
        series += [f"{BASE_R12}:v1=v1-R12", f"{BASE_R12}:v2=v2-R12"]
    if "v1" in agentes:
        series.append(f"{pasta}:v1=v1-R13")
    series.append(f"{pasta}:v2=v2-R13")
    if "v3" in agentes:
        series.append(f"{pasta}:v3=v3-R13")
    if com_plateia:
        series.append(f"{pasta}:v2+plateia=v2+plateia-R13")
    _rodar(["comparar_agentes.py", "--series", *series, "--saida", str(pasta / "comparacao.md")],
           "comparação com a Rodada 12")


def main() -> None:
    p = argparse.ArgumentParser(description="Rodada 13: mede o Agente v2 atual e compara com a Rodada 12")
    p.add_argument("--modelos", nargs="*", default=None, help="modelos do Ollama (padrão: llama3.2:3b llama3:latest)")
    p.add_argument("--api", nargs="*", default=[], metavar="MODELO", help="modelos num servidor compatível com a OpenAI")
    p.add_argument("--url-api", default="http://localhost:1234/v1", help="endereço /v1 do servidor de --api")
    p.add_argument("--claude", nargs="*", default=[], metavar="MODELO", help="modelos da Anthropic (ANTHROPIC_API_KEY)")
    p.add_argument("--com-v1", action="store_true", help="roda também o Agente v1 (para modelos que não estavam na Rodada 12)")
    p.add_argument("--com-v3", action="store_true",
                   help="roda também o Agente v3 (v2 + memória do mundo) no roteiro de memória e nas partidas longas")
    p.add_argument("--rapida", action="store_true", help="menos repetições: primeira leitura em cerca de 20 min por modelo de 3B")
    p.add_argument("--sem-plateia", action="store_true", help="pula o experimento A/B da plateia")
    p.add_argument("--sem-longas", action="store_true", help="pula as partidas longas (a parte mais demorada)")
    p.add_argument("--saida", default=None, help="pasta de resultados (padrão: resultados/rodada13_<data>_<hora>)")
    p.add_argument("--mock", action="store_true", help="teste do script, sem modelo nenhum")
    p.add_argument("--estilo", choices=["cyberpunk"], default="",
                   help="mede um estilo que entrou depois das Rodadas 12 e 13, nos mesmos roteiros (use com --com-v1)")
    args = p.parse_args()
    if args.estilo:
        args.sem_plateia = True  # o experimento A/B é sobre os estilos já medidos

    alvos: list[tuple[str, str]] = [("mock", "mock")] if args.mock else []
    if not args.mock:
        if args.modelos is None and not (args.api or args.claude):
            args.modelos = ["llama3.2:3b", "llama3:latest"]
        alvos += [(m, "ollama") for m in args.modelos or []]
        alvos += [(m, "api") for m in args.api] + [(m, "claude") for m in args.claude]
    agentes = (["v1"] if args.com_v1 else []) + ["v2"] + (["v3"] if args.com_v3 else [])
    coluna = 2 if args.rapida else 1
    prefixo = args.estilo or "rodada13"
    pasta = Path(args.saida) if args.saida else AQUI / "resultados" / f"{prefixo}_{datetime.now():%Y%m%d_%H%M}"
    do_estilo = ["--estilo", args.estilo] if args.estilo else []
    longas = ((args.estilo, 2, 1),) if args.estilo else LONGAS
    pasta.mkdir(parents=True, exist_ok=True)
    print(f"{'Medição do estilo ' + args.estilo if args.estilo else 'Rodada 13'} -> {pasta}\nModelos: {', '.join(m for m, _ in alvos)} · agentes: {', '.join(agentes)} · "
          f"{'RÁPIDA' if args.rapida else 'completa (repetições da Rodada 12)'}", flush=True)
    inicio = time.perf_counter()
    falhas = []  # o que não rodou: a rodada termina com código de erro (quem chamou fica sabendo)
    if not _rodar(["garantias.py", "--saida", str(pasta / "garantias.md")], "garantias com modelos simulados (segundos, sem GPU)"):
        falhas.append("garantias")

    ausentes = []
    for modelo, tipo in alvos:
        print(f"\n############ MODELO {modelo} ############", flush=True)
        ok = True
        for agente in agentes:
            for roteiro, *reps in CURTOS:
                if agente == "v3" and roteiro not in CURTOS_DO_V3:
                    continue
                ok = _rodar(["avaliar.py", "--agente", agente, "--cenario", roteiro, "--repeticoes", str(reps[coluna - 1]),
                             "--temperatura", TEMPERATURA, "--saida", str(pasta / f"{roteiro}_{agente}"), *do_estilo,
                             *_alvo(modelo, tipo, args.url_api, "avaliar")], f"{modelo} · {roteiro} · agente {agente}")
                if not ok:
                    break  # modelo ausente ou servidor fora do ar: não adianta insistir nos outros roteiros
            if not ok:
                break
        if not ok:
            ausentes.append(modelo)
            print(f"[aviso] {modelo} não respondeu. Se for do Ollama, confira com 'ollama list' e baixe com "
                  f"'ollama pull {modelo}'. Seguindo para o próximo modelo.", flush=True)
            continue
        if not args.sem_plateia:
            for roteiro, *reps in PLATEIA:
                _rodar(["avaliar.py", "--agente", "v2", "--plateia", "--cenario", roteiro, "--repeticoes",
                        str(reps[coluna - 1]), "--temperatura", TEMPERATURA, "--saida", str(pasta / f"{roteiro}_v2p"),
                        *_alvo(modelo, tipo, args.url_api, "avaliar")], f"{modelo} · {roteiro} · v2 + plateia (experimento)")
        if not args.sem_longas:
            for agente in agentes:
                for estilo, *reps in longas:
                    _rodar(["autojogar.py", "--agente", agente, "--estilo", estilo, "--repeticoes", str(reps[coluna - 1]),
                            "--temperatura", TEMPERATURA, "--saida", str(pasta / f"longa_{estilo}_{agente}"),
                            *_alvo(modelo, tipo, args.url_api, "autojogar")],
                           f"{modelo} · partida longa de {estilo} · agente {agente}")
        comparar(pasta, agentes, not args.sem_plateia, args.estilo)  # refeita a cada modelo: dá para parar no meio

    minutos = (time.perf_counter() - inicio) / 60
    print(f"\nTERMINOU em {minutos:.0f} min. A tabela está em {pasta / 'comparacao.md'}.")
    if ausentes:
        print("Modelos que não rodaram: " + ", ".join(ausentes))
    print(f"Compacte a pasta {pasta} inteira e envie.")
    if ausentes or falhas:
        raise SystemExit(1)


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
