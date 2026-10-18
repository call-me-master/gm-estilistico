"""
Rodada 16 — o que o TCC ainda não mediu com um modelo de verdade
================================================================
Uma execução só, que coleta tudo o que o TCC declara como não medido e que dá para medir sem pessoas:

1. o estilo Cyberpunk (o terceiro estilo), com o agente do jogo (v4) e com o Agente v1 como linha de base, nos
   mesmos cinco roteiros curtos das Rodadas 12 a 15 (no vocabulário do gênero) e em partidas longas;
2. a mesa com dois jogadores (autojogar_mesa.py), nos três estilos;
3. o modelo maior (Llama 3, 8B) na versão final: a Rodada 15 inteira (rodada15.py), porque as Rodadas 13 a 15
   mediram só o Llama 3.2 (3B).

O que fica de fora, por não dar para automatizar: o teste com leitores humanos e partidas com jogadores reais.

    python rodada16.py                       tudo (estimativa: 1 h 30 no modelo de 3B e 4 a 5 h no de 8B, que
                                             foi cerca de 4,5 vezes mais lento por turno na Rodada 12)
    python rodada16.py --sem-grande          sem o Llama 3 (8B): cerca de 1 h 30
    python rodada16.py --so-grande           só o Llama 3 (8B): 4 a 5 h
    python rodada16.py --rapida              menos repetições, uma primeira leitura: cerca de metade do tempo
    python rodada16.py --continuar resultados/rodada16_AAAAMMDD_HHMM
                                             retoma uma execução interrompida: pula o que terminou
    python rodada16.py --mock --rapida       teste do script, sem modelo nenhum

No fim, a pasta inteira vira um .zip (o caminho aparece na tela): é esse arquivo que deve ser enviado.
"""

from __future__ import annotations

import argparse
import shutil
import time
from datetime import datetime
from pathlib import Path

from rodada13 import CURTOS, TEMPERATURA, _alvo, _rodar
from rodada15 import separar_incompleta, terminou

AQUI = Path(__file__).resolve().parent
DADOS = AQUI / "dados_avaliacao"
ESTILO = "cyberpunk"
AGENTES_DO_ESTILO = ("v4", "v1")  # o agente do jogo e a linha de base (o modelo propõe, a regra só valida)
LONGAS_DO_ESTILO = (2, 1)  # partidas longas por agente: (completa, rápida)
MESA_ESTILOS = ("terror", "fantasia", "cyberpunk")
MESA_REPETICOES = (2, 1)
MODELO_PEQUENO, MODELO_GRANDE = "llama3.2:3b", "llama3:latest"


def plano(pasta: Path, modelo: str, tipo: str, coluna: int, sem_v1: bool, sem_cyberpunk: bool, sem_mesa: bool):
    """As partes no modelo pequeno, na ordem: (comando, pasta de destino, título)."""
    alvo_av, alvo_aj = _alvo(modelo, tipo, "", "avaliar"), _alvo(modelo, tipo, "", "autojogar")
    partes = []
    if not sem_cyberpunk:
        agentes = [a for a in AGENTES_DO_ESTILO if not (sem_v1 and a == "v1")]
        for agente in agentes:
            for roteiro, *reps in CURTOS:
                destino = pasta / "cyberpunk" / f"{roteiro}_{agente}"
                partes.append((["avaliar.py", "--agente", agente, "--estilo", ESTILO, "--cenario", roteiro,
                                "--repeticoes", str(reps[coluna - 1]), "--temperatura", TEMPERATURA,
                                "--saida", str(destino), *alvo_av], destino, f"{modelo} · cyberpunk · {roteiro} · agente {agente}"))
        for agente in agentes:
            destino = pasta / "cyberpunk" / f"longa_{ESTILO}_{agente}"
            partes.append((["autojogar.py", "--agente", agente, "--estilo", ESTILO,
                            "--repeticoes", str(LONGAS_DO_ESTILO[coluna - 1]), "--temperatura", TEMPERATURA,
                            "--saida", str(destino), *alvo_aj], destino, f"{modelo} · cyberpunk · partida longa · agente {agente}"))
    if not sem_mesa:
        for estilo in MESA_ESTILOS:
            destino = pasta / "mesa" / f"mesa_{estilo}"
            partes.append((["autojogar_mesa.py", "--estilo", estilo, "--repeticoes", str(MESA_REPETICOES[coluna - 1]),
                            "--temperatura", TEMPERATURA, "--saida", str(destino), *alvo_aj], destino,
                           f"{modelo} · mesa com dois jogadores · {estilo}"))
    return partes


def comparar(pasta: Path, modelo_grande: str, com_grande: bool) -> list[str]:
    """As tabelas da rodada (refeitas a cada execução): devolve os arquivos escritos."""
    feitos = []
    cyber = pasta / "cyberpunk"
    if cyber.exists() and any(cyber.rglob("*.jsonl")):
        series = [f"{cyber}:{a}={a}-cyberpunk" for a in AGENTES_DO_ESTILO if (cyber / f"decisoes_{a}").exists()
                  or (cyber / f"longa_{ESTILO}_{a}").exists()]
        saida = pasta / "comparacao_cyberpunk.md"
        if series and _rodar(["comparar_agentes.py", "--estilo", ESTILO, "--series", *series, "--saida", str(saida)],
                             "comparação no estilo Cyberpunk (v4 × v1)"):
            feitos.append(saida.name)
    mesa = pasta / "mesa"
    if mesa.exists():
        import autojogar_mesa

        texto = autojogar_mesa.resumo_da_pasta(mesa)
        if texto:
            (pasta / "comparacao_mesa.md").write_text(f"# Rodada 16 — mesa com dois jogadores\n\n{texto}", encoding="utf-8")
            feitos.append("comparacao_mesa.md")
    grande = pasta / "llama3_8b"
    if com_grande and grande.exists() and any(grande.rglob("*.jsonl")) and (DADOS / "rodada15").exists():
        saida = pasta / "comparacao_8b_x_3b.md"
        series = [f"{DADOS / 'rodada15'}:v4=v4-R15-3B", f"{grande}:v4=v4-R16-8B",
                  f"{DADOS / 'rodada15'}:v2=v2-R15-3B", f"{grande}:v2=v2-R16-8B"]
        if _rodar(["comparar_agentes.py", "--series", *series, "--saida", str(saida)],
                  f"comparação da versão final: {modelo_grande} × {MODELO_PEQUENO}"):
            feitos.append(saida.name)
    return feitos


def compactar(pasta: Path) -> Path:
    """A pasta inteira num .zip ao lado dela (o arquivo para enviar)."""
    arquivo = shutil.make_archive(str(pasta), "zip", root_dir=pasta.parent, base_dir=pasta.name)
    return Path(arquivo)


def main() -> None:
    p = argparse.ArgumentParser(description="Rodada 16: o que o TCC ainda não mediu com um modelo de verdade")
    p.add_argument("--modelo", default=MODELO_PEQUENO, help=f"modelo das partes 1 e 2 (padrão: {MODELO_PEQUENO})")
    p.add_argument("--modelo-grande", default=MODELO_GRANDE, help=f"modelo da parte 3 (padrão: {MODELO_GRANDE})")
    p.add_argument("--sem-grande", action="store_true", help="pula a parte 3 (a Rodada 15 inteira no modelo grande)")
    p.add_argument("--so-grande", action="store_true", help="faz só a parte 3")
    p.add_argument("--sem-cyberpunk", action="store_true", help="pula a parte 1")
    p.add_argument("--sem-mesa", action="store_true", help="pula a parte 2")
    p.add_argument("--sem-v1", action="store_true", help="no Cyberpunk, só o agente do jogo (sem a linha de base v1)")
    p.add_argument("--rapida", action="store_true", help="menos repetições: primeira leitura")
    p.add_argument("--saida", default=None, help="pasta de resultados (padrão: resultados/rodada16_<data>_<hora>)")
    p.add_argument("--continuar", default=None, metavar="PASTA", help="retoma uma execução interrompida nessa pasta")
    p.add_argument("--sem-zip", action="store_true", help="não compacta a pasta no fim")
    p.add_argument("--mock", action="store_true", help="teste do script, sem modelo nenhum")
    args = p.parse_args()
    if args.so_grande and args.sem_grande:
        p.exit(1, "[erro] --so-grande e --sem-grande juntos não deixam nada para rodar.\n")
    if args.continuar:
        pasta = Path(args.continuar)
        if not pasta.is_dir():
            p.exit(1, f"[erro] a pasta {pasta} não existe.\n")
    else:
        pasta = Path(args.saida) if args.saida else AQUI / "resultados" / f"rodada16_{datetime.now():%Y%m%d_%H%M}"
    pasta.mkdir(parents=True, exist_ok=True)
    tipo = "mock" if args.mock else "ollama"
    modelo, grande = ("mock", "mock") if args.mock else (args.modelo, args.modelo_grande)
    coluna = 2 if args.rapida else 1
    com_grande = not args.sem_grande
    print(f"Rodada 16 -> {pasta}\n"
          f"  1. Cyberpunk ({modelo}): {'pulado' if args.sem_cyberpunk or args.so_grande else 'roteiros curtos e partidas longas, ' + ('só v4' if args.sem_v1 else 'v4 e v1')}\n"
          f"  2. Mesa com dois jogadores ({modelo}): {'pulada' if args.sem_mesa or args.so_grande else ', '.join(MESA_ESTILOS)}\n"
          f"  3. Rodada 15 inteira no modelo grande ({grande}): {'sim' if com_grande else 'pulada'}\n"
          f"  {'RÁPIDA (menos repetições)' if args.rapida else 'completa'}"
          f"{' · retomando o que parou' if args.continuar else ''}", flush=True)
    inicio = time.perf_counter()
    falhas: list[str] = []
    if not (args.continuar and (pasta / "garantias.md").exists()) and not _rodar(
            ["garantias.py", "--saida", str(pasta / "garantias.md")], "garantias com modelos simulados (segundos, sem GPU)"):
        falhas.append("garantias")

    partes = [] if args.so_grande else plano(pasta, modelo, tipo, coluna, args.sem_v1, args.sem_cyberpunk, args.sem_mesa)
    rodou = 0
    for comando, destino, titulo in partes:
        if terminou(destino):
            print(f"--- {titulo}: já terminou nesta pasta, pulando", flush=True)
            rodou += 1
            continue
        for arq in separar_incompleta(destino):
            print(f"[aviso] {titulo}: parou no meio; os turnos gravados foram para {arq.name}", flush=True)
        if _rodar(comando, titulo):
            rodou += 1
        elif rodou == 0:
            falhas.append(f"{modelo}: o modelo não respondeu (confira com 'ollama list')")
            print(f"[aviso] {modelo} não respondeu. Se for do Ollama, confira com 'ollama list' e baixe com "
                  f"'ollama pull {modelo}'.", flush=True)
            break
        else:
            falhas.append(titulo)  # (uma queda no meio não derruba as partes seguintes)

    if com_grande:
        destino = pasta / "llama3_8b"
        if destino.exists():  # (a Rodada 15 sabe pular o que já terminou e refazer o que parou no meio)
            comando = ["rodada15.py", "--continuar", str(destino)]
        else:
            comando = ["rodada15.py", "--saida", str(destino)]
        comando += (["--mock"] if args.mock else ["--modelos", grande]) + ["--interno"]
        if args.rapida:
            comando.append("--rapida")
        if not _rodar(comando, f"Rodada 15 inteira em {grande}"):
            falhas.append(f"Rodada 15 em {grande}")

    feitos = comparar(pasta, grande, com_grande)
    minutos = (time.perf_counter() - inicio) / 60
    print(f"\nTERMINOU em {minutos:.0f} min. Tabelas: {', '.join(feitos) if feitos else 'nenhuma'} (em {pasta}).")
    if falhas:
        print("Partes que falharam: " + "; ".join(falhas))
        print(f"Para refazer só o que falta, mantendo o que já rodou:\n    rodada16.bat --continuar \"{pasta}\"")
    if not args.sem_zip:
        arquivo = compactar(pasta)
        print(f"\nEnvie este arquivo: {arquivo}")
    if falhas:
        raise SystemExit(1)


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
