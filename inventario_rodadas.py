"""
Inventário por rodada (pedido na revisão de 03/11/2026): para cada rodada, as datas, os modelos, os agentes, os
roteiros, os turnos gravados, a revisão do código de cada parte, as pastas e arquivos brutos e as tabelas e figuras
do TCC que citam a rodada. Lê só os registros (dados_avaliacao/) e o texto do TCC (tcc/partes/); nada é digitado à
mão, a não ser os nomes das colunas.

    python inventario_rodadas.py      (grava INVENTARIO_RODADAS.md na pasta do projeto)
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DADOS = AQUI / "dados_avaliacao"
PARTES = AQUI / "tcc" / "partes"
SAIDA = AQUI / "INVENTARIO_RODADAS.md"
CARIMBO = re.compile(r"(20\d{6})_(\d{4,6})")


FORA_DAS_RODADAS = {"piloto": "Piloto (antes da Rodada 1)",
                    "partida_longa_antes": "Partida longa, primeira execução (Seção 4.5)"}
# a rodada rápida do Llama 3 em 05/10 (DIAGNOSTICO_agente_v2.md, item 9) ficou numa pasta sem "_rapida" no nome;
# sem esta linha, ela entrava na Rodada 12, que somava 2.304 turnos em vez dos 1.940 que o TCC cita
RAPIDAS_SEM_O_NOME = {"rodada12_llama3": "12 (rápida, Llama 3)"}


def rodada_do_caminho(relativo: Path) -> str:
    """'rodada12b_rapida/...' -> '12b (rápida)'; 'rodada1_turnos_...jsonl' -> '1'; os outros, pelo nome."""
    if relativo.parts[0] in RAPIDAS_SEM_O_NOME:
        return RAPIDAS_SEM_O_NOME[relativo.parts[0]]
    m = re.match(r"rodada(\d+)([a-z]?)(_rapida)?", relativo.parts[0])
    if m:
        return m.group(1) + m.group(2) + (" (rápida)" if m.group(3) else "")
    nome = relativo.parts[0]
    return next((rotulo for prefixo, rotulo in FORA_DAS_RODADAS.items() if nome.startswith(prefixo)), nome)


def chave_de_ordem(rodada: str) -> tuple:
    m = re.match(r"(\d+)([a-z]?)( \(rápida(?:, [^)]*)?\))?$", rodada)
    if not m:
        return (-1, 0, "", rodada)
    return (0, int(m.group(1)), m.group(2), m.group(3) or "")


def roteiro(r: dict, arquivo: Path) -> str:
    """O roteiro do registro; nas primeiras rodadas, que não o gravavam, o que o nome do arquivo diz."""
    if r.get("cenario"):
        return str(r["cenario"])
    if "etapa_antes" in r or "etapa" in r:
        return "partida longa"
    caminho = str(arquivo.relative_to(DADOS))
    for chave in ("memoria", "dados", "praca", "longa", "taverna"):
        if chave in caminho:
            return "partida longa" if chave == "longa" else chave
    return "taverna"


def data(arquivos: list[Path]) -> str:
    achadas = sorted({f"{m.group(1)[6:8]}/{m.group(1)[4:6]}" for a in arquivos for m in CARIMBO.finditer(str(a))},
                     key=lambda d: (d[3:], d[:2]))
    if not achadas:
        return "—"
    return achadas[0] if len(achadas) == 1 else f"{achadas[0]} a {achadas[-1]}"


def citacoes_no_tcc() -> tuple[dict[str, list[str]], dict[str, str]]:
    """
    Rodada -> tabelas, quadros e figuras cujo título ou corpo cita a rodada (numerados como no gerar_docx.py), e
    rótulo -> nome ("fig.conducao" -> "Figura 5").
    """
    tex = "".join(p.read_text(encoding="utf-8") for p in sorted(PARTES.glob("*.tex")))
    citadas: dict[str, list[str]] = defaultdict(list)
    nomes: dict[str, str] = {}
    ntab = nfig = nquad = 0
    for m in re.finditer(r"\\begin\{(table|figure)\}(.*?)\\end\{\1\}", tex, re.S):
        corpo = m.group(2)
        rotulo = re.search(r"\\label\{([^}]*)\}", corpo)
        if not rotulo:
            continue
        if m.group(1) == "table" and rotulo.group(1).startswith("quad:"):
            nquad += 1; nome = f"Quadro {nquad}"
        elif m.group(1) == "table":
            ntab += 1; nome = f"Tabela {ntab}"
        else:
            nfig += 1; nome = f"Figura {nfig}"
        nomes[rotulo.group(1)] = nome
        achadas: set[str] = set()
        for g in re.finditer(r"Rodadas? (\d+[a-z]?(?:(?:, | e | a )\d+[a-z]?)*)", corpo):
            numeros = re.findall(r"\d+[a-z]?", g.group(1))
            if " a " in g.group(1) and len(numeros) == 2 and numeros[0].isdigit() and numeros[1].isdigit():
                numeros = [str(n) for n in range(int(numeros[0]), int(numeros[1]) + 1)]
            achadas.update(numeros)
        achadas.update(re.findall(r"\bR(\d+[a-z]?)\b", corpo))
        for n in achadas:
            citadas[n].append(nome)
    return citadas, nomes


def figuras_das_partidas_longas(nomes: dict[str, str]) -> dict[str, list[str]]:
    """As Figuras da condução e das pessoas fora do lugar saem das pastas que tcc/gerar_graficos.py lê."""
    sys.path.insert(0, str(AQUI / "tcc"))
    sys.path.insert(0, str(AQUI))
    import gerar_graficos  # noqa: E402
    figuras = [nomes[r] for r in ("fig.conducao", "fig.fora") if r in nomes]
    return {rodada_do_caminho(Path(pasta)): figuras for _, pasta, _ in gerar_graficos.SERIES_LONGAS}


def main() -> None:
    grupos: dict[str, list[Path]] = defaultdict(list)
    incompletas: dict[str, list[Path]] = defaultdict(list)
    for arquivo in sorted(DADOS.rglob("*.jsonl*")):
        relativo = arquivo.relative_to(DADOS)
        if arquivo.name.endswith(".jsonl"):
            grupos[rodada_do_caminho(relativo)].append(arquivo)
        elif arquivo.name.endswith(".jsonl.incompleta"):
            incompletas[rodada_do_caminho(relativo)].append(arquivo)
    citadas, nomes = citacoes_no_tcc()
    for rodada, figuras in figuras_das_partidas_longas(nomes).items():
        citadas[rodada] = citadas.get(rodada, []) + figuras

    linhas = ["# Inventário por rodada", "",
              "Gerado por `inventario_rodadas.py` a partir dos registros brutos (`dados_avaliacao/`) e do texto do TCC "
              "(`tcc/partes/`). Um registro é um turno gravado (uma linha de um arquivo `.jsonl`). A revisão é o carimbo "
              "do código que cada registro guarda (10 dígitos do SHA-256 dos módulos do agente); os registros das "
              "primeiras rodadas são anteriores ao carimbo. As partes interrompidas (`*.jsonl.incompleta`) ficam fora "
              "das contagens do TCC e aparecem só na última coluna. As tabelas e figuras são as que citam a rodada no "
              "título ou no corpo; o texto do TCC cita outras.", "",
              "| Rodada | Datas (2026) | Turnos | Modelos | Agentes | Revisão do código (turnos) | Roteiros | Pastas ou "
              "arquivos em dados_avaliacao/ | Tabelas e figuras do TCC | Fora da contagem |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    total = 0
    for rodada in sorted(grupos, key=chave_de_ordem):
        arquivos = grupos[rodada]
        registros, origem = [], []
        for a in arquivos:
            for linha in a.read_text(encoding="utf-8").splitlines():
                if linha.strip():
                    registros.append(json.loads(linha))
                    origem.append(a)
        total += len(registros)
        modelos = Counter(str(r.get("modelo") or "?") for r in registros)
        agentes = Counter(str(r.get("agente") or "v1") for r in registros)
        revisoes = Counter(str(r.get("revisao") or "sem carimbo") for r in registros)
        roteiros = Counter(roteiro(r, a) for r, a in zip(registros, origem))
        pastas = sorted({a.relative_to(DADOS).parts[0] for a in arquivos})
        nome = f"Rodada {rodada}" if re.match(r"\d", rodada) else rodada
        no_tcc = ", ".join(dict.fromkeys(citadas.get(rodada, []))) or "—"
        fora = sum(sum(1 for l in a.read_text(encoding="utf-8").splitlines() if l.strip()) for a in incompletas[rodada])
        linhas.append(
            f"| {nome} | {data(arquivos)} | {len(registros)} | "
            + "; ".join(f"{m} ({n})" for m, n in sorted(modelos.items())) + " | "
            + ", ".join(sorted(agentes)) + " | "
            + "; ".join(f"{v} ({n})" for v, n in sorted(revisoes.items())) + " | "
            + ", ".join(f"{k} ({n})" for k, n in sorted(roteiros.items())) + " | "
            + ", ".join(f"`{p}`" for p in pastas) + f" | {no_tcc} | {fora or '—'} |")
    linhas += ["", f"Total: {total} turnos gravados em {sum(len(v) for v in grupos.values())} arquivos.", "",
               "As rodadas rápidas não têm número próprio no TCC: as três de 05/10 com o Llama 3.2 "
               "(12, 12b e 12c, rápidas) são as \"três rodadas rápidas\" da Tabela 8; a de 05/10 com o Llama 3 "
               "(pasta `rodada12_llama3`) não é citada no TCC e tem linha própria, de modo que a linha da Rodada 12 traz "
               "só a rodada completa, a que o texto cita; a rápida da Rodada 14 é a \"rodada rápida feita antes\" citada na seção das Rodadas 13 e 14.",
               "",
               "Os scripts que produziram cada rodada estão na pasta do projeto (`avaliar.py`, `autojogar.py`, "
               "`autojogar_mesa.py`, `rodada13.py` a `rodada16.py`); os datasets do ajuste fino, em `finetuning/` "
               "(`dataset_terror.jsonl`, `dataset_fantasia.jsonl` e as partes de validação) e `corpus/estilo.jsonl`; "
               "a conferência das revisões da Tabela 15, em `dados_avaliacao/rodada16/revisoes_r15_r16.md` "
               "(`conferir_revisoes.py`)."]
    SAIDA.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print("\n".join(linhas))


if __name__ == "__main__":
    main()
