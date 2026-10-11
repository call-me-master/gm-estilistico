"""
Gráficos do TCC (Figuras 3 a 5), tirados dos registros em dados_avaliacao/ com as réguas de comparar_agentes.py.

    python tcc/gerar_graficos.py      -> tcc/figuras/grafico_v1_v2.png, grafico_conducao.png, grafico_fora_do_lugar.png

Os números de cada gráfico são os das tabelas do TCC (testes/test_tcc.py confere): os dados vêm de dados_*(),
e o desenho só os lê. Cores: as três primeiras da paleta categórica validada (azul, laranja, verde-água), com
rótulos de valor e legenda, para que nada dependa só da cor (impressão em tons de cinza incluída).
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import comparar_agentes as ca  # noqa: E402

DADOS = RAIZ / "dados_avaliacao"
FIGURAS = RAIZ / "tcc" / "figuras"
AZUL, LARANJA, AGUA = "#2a78d6", "#eb6834", "#1baf7a"
TINTA, TINTA_2, GRADE = "#1f1f1e", "#5c5b55", "#e4e3de"


def _jogos(registros: list[dict]) -> list[list[dict]]:
    partidas = defaultdict(list)
    for r in registros:
        partidas[(r["_arquivo"], r.get("repeticao", 1))].append(r)
    return [sorted(p, key=lambda r: r["turno"]) for _, p in sorted(partidas.items())]


def _acertos(regs: list[dict]) -> tuple[int, int]:
    pontuados = [r for r in regs if r.get("acerto_estado") is not None]
    return sum(bool(r["acerto_estado"]) for r in pontuados), len(pontuados)


def dados_v1_v2() -> dict[str, dict[str, dict[str, tuple[int, int]]]]:
    """Rodada 12: {modelo: {indicador: {"v1": (a, n), "v2": (a, n)}}} (Tabelas 9 e 11)."""
    curtos, longos = ca.ler_pasta(DADOS / "rodada12")
    saida: dict = {}
    for modelo in ("llama3.2:3b", "llama3:latest"):
        ind: dict = defaultdict(dict)
        for ag in ("v1", "v2"):
            def de(cenario: str) -> list[dict]:
                return [r for r in curtos if r["cenario"] == cenario and r["modelo"] == modelo and r["agente"] == ag]

            ind["Decisões avulsas certas"][ag] = _acertos(de("decisoes"))
            ind["Taverna: decisões certas"][ag] = _acertos(de("taverna"))
            neutros = de("memoria")
            punidos = sum(1 for r in neutros if any(u["campo"] == "reputacao_social" and int(u["valor"]) < 0
                                                     for u in r["atualizacoes_aplicadas"]))
            ind["Memória: turnos sem punição"][ag] = (len(neutros) - punidos, len(neutros))
            hostis = [r for r in de("praca") if 3 <= r["turno"] <= 7]
            ind["Praça: o mundo reage"][ag] = (sum(bool(r["npc_age"]) for r in hostis), len(hostis))
            jogos = _jogos([r for r in longos if r["modelo"] == modelo and r["agente"] == ag])
            sondas = [r for j in jogos for r in j if r.get("sonda")]
            ind["Partidas longas: sondas lembradas"][ag] = (sum(bool(r.get("lembrou")) for r in sondas), len(sondas))
        saida[modelo] = dict(ind)
    return saida


SERIES_LONGAS = (("v2\nR13", "rodada13", "v2"), ("v3\nR13", "rodada13", "v3"), ("v4\nR14", "rodada14", "v4"),
                 ("v4\nR14b", "rodada14b", "v4"), ("v4\nR14c", "rodada14c", "v4"), ("v4\nR14d", "rodada14d", "v4"),
                 ("v4\nR15", "rodada15", "v4"))


def dados_longas() -> dict[str, Counter]:
    """Partidas longas (Llama 3.2): a condução de cada série (comparar_agentes.conducao_da_partida, somada)."""
    saida = {}
    for rotulo, pasta, ag in SERIES_LONGAS:
        _, longos = ca.ler_pasta(DADOS / pasta, ag)
        c = Counter()
        for j in _jogos([r for r in longos if r["modelo"] == "llama3.2:3b"]):
            c += ca.conducao_da_partida(j)
        saida[rotulo] = c
    return saida


# ---------------------------------------------------------------- desenho ---

def _eixos(ax) -> None:
    for lado in ("top", "right", "left"):
        ax.spines[lado].set_visible(False)
    ax.spines["bottom"].set_color(GRADE)
    ax.tick_params(colors=TINTA_2, length=0, labelsize=8)
    ax.xaxis.grid(True, color=GRADE, linewidth=0.6)
    ax.set_axisbelow(True)


def grafico_v1_v2(plt, destino: Path) -> None:
    dados = dados_v1_v2()
    fig, eixos = plt.subplots(1, 2, figsize=(8.2, 3.4), sharey=True)
    nomes = {"llama3.2:3b": "Llama 3.2 (3B)", "llama3:latest": "Llama 3 (8B)"}
    for ax, (modelo, ind) in zip(eixos, dados.items()):
        rotulos = list(ind)[::-1]
        y = range(len(rotulos))
        for k, (ag, cor) in enumerate((("v1", AZUL), ("v2", LARANJA))):
            pos = [i + (0.19 if ag == "v1" else -0.19) for i in y]
            vals = [100 * ind[r][ag][0] / ind[r][ag][1] for r in rotulos]
            ax.barh(pos, vals, height=0.34, color=cor, label=f"Agente {ag}", edgecolor="white", linewidth=1)
            for p, v, r in zip(pos, vals, rotulos):
                a, n = ind[r][ag]
                ax.text(v + 1.5, p, f"{a}/{n}", va="center", fontsize=7, color=TINTA_2)
        ax.set_yticks(list(y), rotulos, fontsize=8, color=TINTA)
        ax.set_xlim(0, 118)
        ax.set_xticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
        ax.set_title(nomes[modelo], fontsize=9, color=TINTA, loc="left")
        _eixos(ax)
    eixos[0].legend(loc="lower center", bbox_to_anchor=(1.05, -0.28), ncol=2, frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(destino, dpi=300, bbox_inches="tight")
    plt.close(fig)


def grafico_conducao(plt, destino: Path) -> None:
    dados = dados_longas()
    rotulos = list(dados)
    fig, eixos = plt.subplots(1, 2, figsize=(8.2, 3.0))
    paineis = (("Jogador repete a ação: algo novo acontece", "com_novidade", "repetidas", AZUL),
               ("Cena termina em pergunta", "pergunta", "turnos", LARANJA))
    for ax, (titulo, num, den, cor) in zip(eixos, paineis):
        vals = [100 * dados[r][num] / dados[r][den] for r in rotulos]
        ax.bar(range(len(rotulos)), vals, width=0.6, color=cor)
        for i, r in enumerate(rotulos):
            ax.text(i, vals[i] + 2, f"{dados[r][num]}/{dados[r][den]}", ha="center", fontsize=7, color=TINTA_2)
        ax.set_xticks(range(len(rotulos)), rotulos, fontsize=8, color=TINTA)
        ax.set_ylim(0, 100)
        ax.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
        ax.set_title(titulo, fontsize=9, color=TINTA, loc="left")
        for lado in ("top", "right", "left"):
            ax.spines[lado].set_visible(False)
        ax.spines["bottom"].set_color(GRADE)
        ax.tick_params(colors=TINTA_2, length=0, labelsize=8)
        ax.yaxis.grid(True, color=GRADE, linewidth=0.6)
        ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(destino, dpi=300, bbox_inches="tight")
    plt.close(fig)


def grafico_fora_do_lugar(plt, destino: Path) -> None:
    dados = dados_longas()
    rotulos = list(dados)
    resto = [dados[r]["fora_do_lugar"] - dados[r]["fora_junto"] - dados[r]["fora_na_saida"] for r in rotulos]
    junto = [dados[r]["fora_junto"] for r in rotulos]
    saida = [dados[r]["fora_na_saida"] for r in rotulos]
    fig, ax = plt.subplots(figsize=(8.2, 3.2))
    x = range(len(rotulos))
    base = [0] * len(rotulos)
    for vals, cor, nome in ((resto, AZUL, "Fora do lugar (o resto)"), (junto, LARANJA, "Viajava junto com o personagem"),
                            (saida, AGUA, "Visto no turno em que o personagem saía")):
        ax.bar(x, vals, width=0.6, bottom=base, color=cor, label=nome, edgecolor="white", linewidth=1.2)
        for i, v in enumerate(vals):
            if v >= 4:  # (o rótulo só entra no segmento quando cabe; os demais estão na tabela do DIAGNÓSTICO)
                ax.text(i, base[i] + v / 2, str(v), ha="center", va="center", fontsize=7, color="white")
        base = [b + v for b, v in zip(base, vals)]
    for i, total in enumerate(base):
        ax.text(i, total + 1, str(total), ha="center", fontsize=8, color=TINTA)
    ax.set_xticks(list(x), rotulos, fontsize=8, color=TINTA)
    ax.set_ylabel("casos em 4 partidas de 40 turnos", fontsize=8, color=TINTA_2)
    for lado in ("top", "right", "left"):
        ax.spines[lado].set_visible(False)
    ax.spines["bottom"].set_color(GRADE)
    ax.tick_params(colors=TINTA_2, length=0, labelsize=8)
    ax.yaxis.grid(True, color=GRADE, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3, frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(destino, dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["font.family"] = "DejaVu Sans"
    FIGURAS.mkdir(parents=True, exist_ok=True)
    for nome, desenhar in (("grafico_v1_v2.png", grafico_v1_v2), ("grafico_conducao.png", grafico_conducao),
                           ("grafico_fora_do_lugar.png", grafico_fora_do_lugar)):
        desenhar(plt, FIGURAS / nome)
        print(FIGURAS / nome)


if __name__ == "__main__":
    main()
