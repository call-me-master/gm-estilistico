"""
Avaliação de estilo (Fase 4 — eixo subjetivo, com apoio quantitativo)
======================================================================
Compara as narrações de dois ou mais modelos (ex.: llama3.2:3b × gm-terror-3b)
a partir dos arquivos gerados por avaliar.py ou autojogar.py.

1. Métricas estilométricas automáticas, por modelo:
   - taxa de léxico do estilo: fração das palavras da narração que pertencem
     ao "léxico do terror cósmico", extraído do próprio corpus: palavras muito
     mais frequentes nos trechos de Lovecraft do que nas suas versões neutras
     (os pares TST têm o MESMO conteúdo, então a diferença é só de estilo);
   - comprimento médio das frases e diversidade lexical (TTR nas 100 primeiras
     palavras).
2. Teste cego para avaliadores humanos: pares de narrações (mesma ação do
   jogador, modelos diferentes) em ordem sorteada, num CSV; o gabarito fica
   num arquivo separado.

Uso:
    python avaliar_estilo.py resultados/turnos_A.jsonl resultados/turnos_B.jsonl --modelos llama3.2:3b gm-terror-3b
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import statistics
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
PALAVRA = re.compile(r"[a-záàâãéêíóôõúç]+", re.IGNORECASE)
TAMANHO_LEXICO = 300


def palavras(texto: str) -> list[str]:
    return [p.lower() for p in PALAVRA.findall(texto)]


def lexico_do_estilo() -> set[str]:
    """Palavras sobre-representadas no estilo (log-odds com suavização) — só termos de 4+ letras."""
    originais = {}
    for l in (RAIZ / "corpus" / "estilo.jsonl").read_text(encoding="utf-8").splitlines():
        if l.strip():
            o = json.loads(l)
            originais[o["_origem"]] = o["text"]
    estilo, neutro = Counter(), Counter()
    for l in (RAIZ / "finetuning" / "dados_brutos" / "tst_neutro.jsonl").read_text(encoding="utf-8").splitlines():
        if l.strip():
            n = json.loads(l)
            if n["_origem"] in originais:
                estilo.update(p for p in palavras(originais[n["_origem"]]) if len(p) >= 4)
                neutro.update(p for p in palavras(n["neutro"]) if len(p) >= 4)
    te, tn = sum(estilo.values()), sum(neutro.values())
    pontos = {p: math.log((estilo[p] + 0.5) / te) - math.log((neutro[p] + 0.5) / tn) for p in estilo if estilo[p] >= 2}
    return {p for p, _ in sorted(pontos.items(), key=lambda x: -x[1])[:TAMANHO_LEXICO]}


def metricas(narracoes: list[str], lexico: set[str]) -> dict:
    taxas, frases, ttrs = [], [], []
    for n in narracoes:
        ps = palavras(n)
        if not ps:
            continue
        taxas.append(sum(p in lexico for p in ps) / len(ps))
        sentencas = [s for s in re.split(r"[.!?]+", n) if s.strip()]
        frases.append(len(ps) / max(1, len(sentencas)))
        amostra = ps[:100]
        ttrs.append(len(set(amostra)) / len(amostra))
    return {"n": len(taxas), "lexico_%": 100 * statistics.mean(taxas) if taxas else 0,
            "palavras_por_frase": statistics.mean(frases) if frases else 0, "ttr": statistics.mean(ttrs) if ttrs else 0}


def ler(arquivos: list[str]) -> list[dict]:
    regs = []
    for a in arquivos:
        for l in Path(a).read_text(encoding="utf-8").splitlines():
            if l.strip():
                r = json.loads(l)
                if r.get("narrativa"):
                    r["_entrada"] = r.get("entrada") or r.get("acao") or ""
                    regs.append(r)
    return regs


def main() -> None:
    p = argparse.ArgumentParser(description="Avaliação de estilo (estilometria + teste cego)")
    p.add_argument("arquivos", nargs="+")
    p.add_argument("--modelos", nargs="*", help="modelos a comparar (padrão: todos dos arquivos)")
    p.add_argument("--pares", type=int, default=20, help="pares no teste cego")
    p.add_argument("--saida", default="resultados")
    args = p.parse_args()
    regs = ler(args.arquivos)
    modelos = args.modelos or sorted({r["modelo"] for r in regs})
    lexico = lexico_do_estilo()
    linhas = ["| Modelo | Narrações | Léxico do terror cósmico (% das palavras) | Palavras por frase | TTR (100 palavras) |",
              "|---|---|---|---|---|"]
    corpus = [json.loads(l)["text"] for l in (RAIZ / "corpus" / "estilo.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    ref = metricas(corpus, lexico)
    linhas.append(f"| (referência: corpus Lovecraft) | {ref['n']} | {ref['lexico_%']:.1f} | {ref['palavras_por_frase']:.1f} | {ref['ttr']:.2f} |")
    for m in modelos:
        mt = metricas([r["narrativa"] for r in regs if r["modelo"] == m], lexico)
        linhas.append(f"| {m} | {mt['n']} | {mt['lexico_%']:.1f} | {mt['palavras_por_frase']:.1f} | {mt['ttr']:.2f} |")
    print("\n".join(linhas))

    pasta = Path(args.saida)
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "estilometria.md").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    if len(modelos) >= 2:
        a, b = modelos[:2]
        por_entrada: dict[str, dict[str, list[str]]] = {}
        for r in regs:
            if r["modelo"] in (a, b):
                por_entrada.setdefault(r["_entrada"], {}).setdefault(r["modelo"], []).append(r["narrativa"])
        rng = random.Random(7)
        candidatos = [(e, rng.choice(d[a]), rng.choice(d[b])) for e, d in por_entrada.items() if a in d and b in d]
        rng.shuffle(candidatos)
        with (pasta / "teste_cego.csv").open("w", encoding="utf-8-sig", newline="") as f, \
                (pasta / "teste_cego_gabarito.csv").open("w", encoding="utf-8-sig", newline="") as g:
            w, wg = csv.writer(f, delimiter=";"), csv.writer(g, delimiter=";")
            w.writerow(["par", "ação do jogador", "texto 1", "texto 2", "qual soa mais como o gênero? (1 ou 2)",
                        "qual é mais coerente com a ação? (1 ou 2)"])
            wg.writerow(["par", "texto 1", "texto 2"])
            for i, (e, na, nb) in enumerate(candidatos[: args.pares], start=1):
                primeiro_a = rng.random() < 0.5
                w.writerow([i, e, na if primeiro_a else nb, nb if primeiro_a else na, "", ""])
                wg.writerow([i, a if primeiro_a else b, b if primeiro_a else a])
        print(f"\nTeste cego: {pasta / 'teste_cego.csv'} ({min(len(candidatos), args.pares)} pares); "
              f"gabarito separado em {pasta / 'teste_cego_gabarito.csv'}")


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
