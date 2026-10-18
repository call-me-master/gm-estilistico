"""
Rodada 15 — a versão entregue com o TCC, medida com um modelo de verdade
========================================================================
Roda o Agente v4 da versão final nos MESMOS roteiros e repetições das Rodadas 12 a 14 (temperatura 0,5) e no
roteiro novo do confronto (avaliar.py, CENARIO_CONFRONTO: perguntas, tiros, revista e recarga), que também é jogado
pelo Agente v2 como linha de base. Compara com o v2 da Rodada 13, o v4 da Rodada 14 e o v4 das Rodadas 14c e 14d
(a revisão anterior a "quem vai junto", juntas numa série).

    python rodada15.py                                   llama3.2:3b (~1 h 10 min num modelo de 3B)
    python rodada15.py --rapida                          menos repetições (~30 min), para uma primeira leitura
    python rodada15.py --com-v2                          roda também o v2 em todos os roteiros curtos
    python rodada15.py --modelos llama3:latest           outro modelo (as Rodadas 13 e 14 só têm o llama3.2:3b)
    python rodada15.py --mock                            teste do script, sem modelo nenhum
    python rodada15.py --continuar resultados/rodada15_AAAAMMDD_HHMM
                                                         retoma uma execução interrompida: pula o que terminou e
                                                         refaz o que parou no meio (os turnos já gravados dessa
                                                         parte vão para *.jsonl.incompleta, fora da comparação)

O que a Rodada 15 responde:
  - a versão final mantém as regras do v2 com um modelo de verdade? (placares dos roteiros curtos, garantias)
  - o confronto: a ficha responde as perguntas sobre balas? a pergunta deixa de ser julgada? os tiros gastam as balas
    certas e a narração chega ao tiro? com a arma vazia, o clique aparece? a revista rende itens? (e o v2, sem essas
    regras, no mesmo roteiro)
  - nas partidas longas: quem viaja junto com o personagem (coluna "fora do lugar", entre parênteses) e a regra de
    "Pego o que vim buscar." (punições do jogador cooperativo)

Cada execução grava numa pasta nova (resultados/rodada15_AAAAMMDD_HHMM). Compacte a pasta inteira e envie.
"""

from __future__ import annotations

import argparse
import time
from datetime import datetime
from pathlib import Path

from rodada13 import CURTOS, LONGAS, TEMPERATURA, _alvo, _rodar

AQUI = Path(__file__).resolve().parent
DADOS = AQUI / "dados_avaliacao"
CONFRONTO = ("confronto", 10, 5)  # (roteiro, repetições, repetições na rápida)


def terminou(destino: Path) -> bool:
    """avaliar.py e autojogar.py só escrevem o resumo (.md) quando a parte termina."""
    return destino.is_dir() and any(destino.glob("*.md"))


def separar_incompleta(destino: Path) -> list[Path]:
    """Os turnos de uma parte que parou no meio saem da comparação (que lê *.jsonl), sem apagar nada."""
    movidos = []
    for arq in sorted(destino.glob("*.jsonl")) if destino.is_dir() else []:
        novo = arq.with_name(arq.name + ".incompleta")
        arq.rename(novo)
        movidos.append(novo)
    return movidos


def comparar(pasta: Path) -> None:
    series = []
    if (DADOS / "rodada13").exists():
        series.append(f"{DADOS / 'rodada13'}:v2=v2-R13")
    if (DADOS / "rodada14").exists():
        series.append(f"{DADOS / 'rodada14'}:v4=v4-R14")
    series += [f"{DADOS / r}:v4=v4-R14cd" for r in ("rodada14c", "rodada14d") if (DADOS / r).exists()]
    # (nesta ordem, a tabela compara v4-R14cd × v4-R15, o que mudou depois das Rodadas 14c e 14d, e v4-R15 × v2-R15,
    # o confronto com e sem as regras da mesa de 10/10)
    series += [f"{pasta}:v4=v4-R15", f"{pasta}:v2=v2-R15"]
    _rodar(["comparar_agentes.py", "--series", *series, "--saida", str(pasta / "comparacao.md")],
           "comparação com as Rodadas 13 e 14")


def main() -> None:
    p = argparse.ArgumentParser(description="Rodada 15: a versão final (Agente v4) com um modelo de verdade")
    p.add_argument("--modelos", nargs="*", default=None, help="modelos do Ollama (padrão: llama3.2:3b)")
    p.add_argument("--api", nargs="*", default=[], metavar="MODELO", help="modelos num servidor compatível com a OpenAI")
    p.add_argument("--url-api", default="http://localhost:1234/v1", help="endereço /v1 do servidor de --api")
    p.add_argument("--com-v2", action="store_true", help="roda também o Agente v2 em todos os roteiros curtos")
    p.add_argument("--rapida", action="store_true", help="menos repetições: primeira leitura")
    p.add_argument("--sem-longas", action="store_true", help="pula as partidas longas (a parte mais demorada)")
    p.add_argument("--saida", default=None, help="pasta de resultados (padrão: resultados/rodada15_<data>_<hora>)")
    p.add_argument("--continuar", default=None, metavar="PASTA",
                   help="retoma uma execução interrompida nessa pasta: pula as partes que terminaram")
    p.add_argument("--mock", action="store_true", help="teste do script, sem modelo nenhum")
    p.add_argument("--interno", action="store_true", help=argparse.SUPPRESS)  # (chamada pela rodada16.py)
    args = p.parse_args()

    if args.mock:
        alvos = [("mock", "mock")]
    else:
        if args.modelos is None and not args.api:
            args.modelos = ["llama3.2:3b"]
        alvos = [(m, "ollama") for m in args.modelos or []] + [(m, "api") for m in args.api]
    coluna = 2 if args.rapida else 1
    if args.continuar:
        pasta = Path(args.continuar)
        if not pasta.is_dir():
            p.exit(1, f"[erro] a pasta {pasta} não existe.\n")
    else:
        pasta = Path(args.saida) if args.saida else AQUI / "resultados" / f"rodada15_{datetime.now():%Y%m%d_%H%M}"
    pasta.mkdir(parents=True, exist_ok=True)
    print(f"Rodada 15 -> {pasta}\nModelos: {', '.join(m for m, _ in alvos)} · "
          f"{'RÁPIDA' if args.rapida else 'completa (repetições das Rodadas 12 a 14)'}", flush=True)
    inicio = time.perf_counter()
    falhas = []
    if not (args.continuar and (pasta / "garantias.md").exists()) and not _rodar(
            ["garantias.py", "--saida", str(pasta / "garantias.md")], "garantias com modelos simulados (segundos, sem GPU)"):
        falhas.append("garantias")
    # (roteiro, agente, repetições): o v4 em tudo; o v2 no confronto (a linha de base) ou, com --com-v2, em tudo
    plano = [(r, "v4", reps) for r, *reps in CURTOS] + [(CONFRONTO[0], "v4", CONFRONTO[1:]), (CONFRONTO[0], "v2", CONFRONTO[1:])]
    if args.com_v2:
        plano += [(r, "v2", reps) for r, *reps in CURTOS]
    ausentes = []
    for modelo, tipo in alvos:
        print(f"\n############ MODELO {modelo} ############", flush=True)
        # (com vários modelos, cada um grava nas mesmas pastas: --continuar só serve para um modelo por execução)
        partes = [(["avaliar.py", "--agente", agente, "--cenario", roteiro, "--repeticoes", str(reps[coluna - 1]),
                    "--temperatura", TEMPERATURA, "--saida", str(pasta / f"{roteiro}_{agente}"),
                    *_alvo(modelo, tipo, args.url_api, "avaliar")], pasta / f"{roteiro}_{agente}",
                   f"{modelo} · {roteiro} · agente {agente}") for roteiro, agente, reps in plano]
        if not args.sem_longas:
            partes += [(["autojogar.py", "--agente", "v4", "--estilo", estilo, "--repeticoes", str(reps[coluna - 1]),
                         "--temperatura", TEMPERATURA, "--saida", str(pasta / f"longa_{estilo}_v4"),
                         *_alvo(modelo, tipo, args.url_api, "autojogar")], pasta / f"longa_{estilo}_v4",
                        f"{modelo} · partida longa de {estilo} · agente v4") for estilo, *reps in LONGAS]
        rodou = 0
        for comando, destino, titulo in partes:
            if args.continuar:
                if terminou(destino):
                    print(f"--- {titulo}: já terminou nesta pasta, pulando", flush=True)
                    rodou += 1
                    continue
                for arq in separar_incompleta(destino):
                    print(f"[aviso] {titulo}: parou no meio; os turnos gravados foram para {arq.name}", flush=True)
            if _rodar(comando, titulo):
                rodou += 1
            elif rodou == 0:
                break  # a primeira parte já falhou: modelo ausente ou servidor fora do ar
            else:
                falhas.append(titulo)  # (uma queda no meio não derruba as partes seguintes)
        if rodou == 0:
            ausentes.append(modelo)
            print(f"[aviso] {modelo} não respondeu. Se for do Ollama, confira com 'ollama list' e baixe com "
                  f"'ollama pull {modelo}'.", flush=True)
            continue
        comparar(pasta)  # refeita a cada modelo: dá para parar no meio
    print(f"\nTERMINOU em {(time.perf_counter() - inicio) / 60:.0f} min. A tabela está em {pasta / 'comparacao.md'}.")
    if ausentes:
        print("Modelos que não rodaram: " + ", ".join(ausentes))
    if falhas:
        print("Partes que falharam: " + "; ".join(falhas))
        if not args.interno:
            print(f"Para refazer só o que falta, mantendo o que já rodou:\n    rodada15.bat --continuar \"{pasta}\"")
    if not args.interno:  # (dentro da Rodada 16, quem compacta e diz o que enviar é ela)
        print(f"Compacte a pasta {pasta} inteira e envie.")
    if ausentes or falhas:
        raise SystemExit(1)


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
