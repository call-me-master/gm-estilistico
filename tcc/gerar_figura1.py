"""Figura 1 do TCC: ciclo de um turno no Agente v2 (PNG em tons de cinza, 300 dpi)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

plt.rcParams["font.family"] = "Liberation Sans"
fig, ax = plt.subplots(figsize=(7.4, 4.3), dpi=300)
ax.set_xlim(0, 100); ax.set_ylim(0, 60); ax.axis("off")
PRETO = "#222222"


def caixa(x, y, w, h, titulo, linhas=(), cor="#ffffff", tam=7.4):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3,rounding_size=1.2", fc=cor, ec=PRETO, lw=0.9))
    n = len(linhas)
    topo = y + h / 2 + 1.45 * n
    ax.text(x + w / 2, topo, titulo, ha="center", va="center", fontsize=tam, fontweight="bold")
    for i, linha in enumerate(linhas):
        ax.text(x + w / 2, topo - 2.9 * (i + 1), linha, ha="center", va="center", fontsize=tam - 1.1)


def seta(a, b, texto="", dx=0.0, dy=1.6, estilo="-|>"):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=estilo, mutation_scale=9, lw=0.9, color=PRETO, shrinkA=0, shrinkB=0))
    if texto:
        ax.text((a[0] + b[0]) / 2 + dx, (a[1] + b[1]) / 2 + dy, texto, ha="center", va="center", fontsize=6.4, style="italic")


# moldura do Módulo de Controle
ax.add_patch(FancyBboxPatch((20.5, 21), 50, 37, boxstyle="round,pad=0.3,rounding_size=1.5", fc="#f0f0f0", ec="#666666", lw=0.8, ls="--"))
ax.text(45.5, 55.6, "MÓDULO DE CONTROLE (camada simbólica)", ha="center", va="center", fontsize=7.4, fontweight="bold", color="#333333")

caixa(0.5, 24, 13.5, 28, "Jogador", ("escreve a ação", "e lê a cena"))
caixa(22.5, 40, 21, 12.5, "Léxico", ("lê a ação sem chamar o modelo:", "comum? transgressão?", "vai a outro lugar? pega algo?"), tam=7.0)
caixa(47.5, 40, 21, 12.5, "Regras antes de gerar", ("rolam o dado, montam o", "contexto e as instruções", "deste turno"), tam=7.0)
caixa(47.5, 24, 21, 12.5, "Regras depois de gerar", ("julgam o ato, conferem itens,", "local e ficha, consertam", "o texto ou pedem reescrita"), tam=7.0)
caixa(22.5, 24, 21, 12.5, "Estado aprovado", ("só o que passou pelas", "regras altera o mundo"), tam=7.0)
caixa(80, 24, 19.5, 28.5, "Módulo de Geração", ("modelo de linguagem", "local (ou online)", "", "preenche o formulário", "e escreve a cena"), cor="#dcdcdc")
caixa(22.5, 3, 21, 12.5, "Módulo de Memória", ("estado do mundo, turnos,", "fatos declarados e", "lembranças antigas"), tam=7.0)
caixa(47.5, 3, 21, 12.5, "Módulo de Estrutura", ("Jornada do Herói:", "etapa, objetivo e", "ritmo da história"), tam=7.0)

seta((14.4, 46.2), (22.1, 46.2), "ação", dx=-1.0, dy=1.5)
seta((43.9, 46.2), (47.1, 46.2))
seta((68.9, 46.2), (79.6, 46.2), "prompt", dx=1.2, dy=1.5)
seta((79.6, 30.2), (68.9, 30.2), "resposta", dx=1.2, dy=1.5)
seta((47.1, 30.2), (43.9, 30.2))
seta((22.1, 30.2), (14.4, 30.2), "cena", dx=-1.0, dy=1.5)
seta((33, 23.6), (33, 15.9), "lê e grava", dx=-6.2, dy=0, estilo="<|-|>")
seta((58, 23.6), (58, 15.9), "etapa e avanço", dx=8.2, dy=0, estilo="<|-|>")
fig.savefig("fig/arquitetura-1.png", bbox_inches="tight", pad_inches=0.05, facecolor="white")
print("ok")
