"""
Rodada 14 — o Agente v4 (Mestre de mesa) com um modelo de verdade
==================================================================
Roda o Agente v4 nos MESMOS roteiros e repetições das Rodadas 12 e 13 (temperatura 0,5) e compara com o v2 e o
v3 da Rodada 13 (dados_avaliacao/rodada13, llama3.2:3b). O v2 não mudou desde a Rodada 13 (a trava de
equivalência garante): os números dele continuam valendo para o código de agora. O v3 mudou só na leitura de
quem fala (memoria.py; DIAGNÓSTICO, seção 13): a série v3-R13 é a da revisão d35e7cb689.

    python rodada14.py                                   llama3.2:3b, só o v4 (~1 h num modelo de 3B)
    python rodada14.py --rapida                          menos repetições (~25 min), para uma primeira leitura
    python rodada14.py --com-v2                          roda também o v2, na mesma sessão e nas mesmas condições
    python rodada14.py --modelos llama3:latest --com-v2  outro modelo (a Rodada 13 só tem o llama3.2:3b)
    python rodada14.py --mock                            teste do script, sem modelo nenhum

O que a Rodada 14 responde:
  - o v4 mantém as regras do v2 com um modelo de verdade? (placares dos roteiros curtos, garantias)
  - a tabela "a condução" (comparar_agentes.py): o Mestre fala pelo personagem? chama-o pelo nome? quem ficou
    para trás reaparece onde ele chega? as frases se repetem de longe? quando o jogador repete a ação, algo
    novo acontece? (e o custo: reescritas e latência)

Cada execução grava numa pasta nova (resultados/rodada14_AAAAMMDD_HHMM). Compacte a pasta inteira e envie.
"""

from __future__ import annotations

import argparse
import time
from datetime import datetime
from pathlib import Path

from rodada13 import CURTOS, LONGAS, TEMPERATURA, _alvo, _rodar

AQUI = Path(__file__).resolve().parent
BASE_R13 = AQUI / "dados_avaliacao" / "rodada13"


def comparar(pasta: Path, com_v2: bool) -> None:
    series = []
    if BASE_R13.exists():
        series += [f"{BASE_R13}:v2=v2-R13", f"{BASE_R13}:v3=v3-R13"]
    if com_v2:
        series.append(f"{pasta}:v2=v2-R14")
    series.append(f"{pasta}:v4=v4-R14")
    _rodar(["comparar_agentes.py", "--series", *series, "--saida", str(pasta / "comparacao.md")],
           "comparação com a Rodada 13")


def main() -> None:
    p = argparse.ArgumentParser(description="Rodada 14: o Agente v4 (Mestre de mesa) comparado com v2 e v3 da Rodada 13")
    p.add_argument("--modelos", nargs="*", default=None, help="modelos do Ollama (padrão: llama3.2:3b)")
    p.add_argument("--api", nargs="*", default=[], metavar="MODELO", help="modelos num servidor compatível com a OpenAI")
    p.add_argument("--url-api", default="http://localhost:1234/v1", help="endereço /v1 do servidor de --api")
    p.add_argument("--com-v2", action="store_true", help="roda também o Agente v2 na mesma sessão")
    p.add_argument("--rapida", action="store_true", help="menos repetições: primeira leitura")
    p.add_argument("--sem-longas", action="store_true", help="pula as partidas longas (a parte mais demorada)")
    p.add_argument("--saida", default=None, help="pasta de resultados (padrão: resultados/rodada14_<data>_<hora>)")
    p.add_argument("--mock", action="store_true", help="teste do script, sem modelo nenhum")
    args = p.parse_args()

    if args.mock:
        alvos = [("mock", "mock")]
    else:
        if args.modelos is None and not args.api:
            args.modelos = ["llama3.2:3b"]
        alvos = [(m, "ollama") for m in args.modelos or []] + [(m, "api") for m in args.api]
    agentes = (["v2"] if args.com_v2 else []) + ["v4"]
    coluna = 2 if args.rapida else 1
    pasta = Path(args.saida) if args.saida else AQUI / "resultados" / f"rodada14_{datetime.now():%Y%m%d_%H%M}"
    pasta.mkdir(parents=True, exist_ok=True)
    print(f"Rodada 14 -> {pasta}\nModelos: {', '.join(m for m, _ in alvos)} · agentes: {', '.join(agentes)} · "
          f"{'RÁPIDA' if args.rapida else 'completa (repetições das Rodadas 12 e 13)'}", flush=True)
    inicio = time.perf_counter()
    falhas = []
    if not _rodar(["garantias.py", "--saida", str(pasta / "garantias.md")], "garantias com modelos simulados (segundos, sem GPU)"):
        falhas.append("garantias")
    ausentes = []
    for modelo, tipo in alvos:
        print(f"\n############ MODELO {modelo} ############", flush=True)
        ok = True
        for agente in agentes:
            for roteiro, *reps in CURTOS:
                ok = _rodar(["avaliar.py", "--agente", agente, "--cenario", roteiro, "--repeticoes", str(reps[coluna - 1]),
                             "--temperatura", TEMPERATURA, "--saida", str(pasta / f"{roteiro}_{agente}"),
                             *_alvo(modelo, tipo, args.url_api, "avaliar")], f"{modelo} · {roteiro} · agente {agente}")
                if not ok:
                    break  # modelo ausente ou servidor fora do ar
            if not ok:
                break
        if not ok:
            ausentes.append(modelo)
            print(f"[aviso] {modelo} não respondeu. Se for do Ollama, confira com 'ollama list' e baixe com "
                  f"'ollama pull {modelo}'.", flush=True)
            continue
        if not args.sem_longas:
            for agente in agentes:
                for estilo, *reps in LONGAS:
                    _rodar(["autojogar.py", "--agente", agente, "--estilo", estilo, "--repeticoes", str(reps[coluna - 1]),
                            "--temperatura", TEMPERATURA, "--saida", str(pasta / f"longa_{estilo}_{agente}"),
                            *_alvo(modelo, tipo, args.url_api, "autojogar")],
                           f"{modelo} · partida longa de {estilo} · agente {agente}")
        comparar(pasta, args.com_v2)  # refeita a cada modelo: dá para parar no meio
    print(f"\nTERMINOU em {(time.perf_counter() - inicio) / 60:.0f} min. A tabela está em {pasta / 'comparacao.md'}.")
    if ausentes:
        print("Modelos que não rodaram: " + ", ".join(ausentes))
    print(f"Compacte a pasta {pasta} inteira e envie.")
    if ausentes or falhas:
        raise SystemExit(1)


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
