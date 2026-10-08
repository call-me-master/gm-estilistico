"""
Pixel art da tela inicial (desenhada em código, sem imagens externas)
=====================================================================
Quatro temas: "geral" (o narrador com o livro, antes de escolher o estilo),
"terror" (investigador com lanterna), "fantasia" (guerreiro) e "cyberpunk"
(invasora de redes de capuz e visor, com um braço mecânico). Cada tema
tem um personagem e um cenário em camadas que rolam em velocidades
diferentes (parallax), para dar movimento.

Tudo é descrito como retângulos numa grade de "pixels grandes" (células),
então o mesmo desenho serve para a janela Tkinter (desenhos.PincelTk) e
para gerar imagens de pré-visualização (PIL).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

LARGURA_TILE = 240  # células; a camada se repete a cada LARGURA_TILE
ALTURA_CENA = 100

# ------------------------------------------------------------ sprites ---
# '.' = transparente. Cada letra é uma cor da paleta do sprite.

NARRADOR = [
    "...........HH...........",
    "..........HAAH..........",
    ".........HAAAaH.........",
    "........HAAAAaaH........",
    ".......HAAyAAAaaH.......",
    "......HAAyyyAAAaaH......",
    ".....HAAAAyAAAAAaaH.....",
    ".....HYYYYYYYYYYYYH.....",
    "..HHHAAAAAAAAAAAAaaHHH..",
    ".HAAAAAAAAAAAAAAAAAaaaH.",
    "..HHHsSSSSSSSSSSSSsHHH..",
    ".....HSbbSSSSSSbbSH.....",
    ".....HSeeSSSSSSeeSH.....",
    ".....HSSSSSnnSSSSSH.....",
    ".....HWWWSSnnSSWWWH.....",
    ".....HWWWWWmmWWWWWH.....",
    "....HRWWWWWWWWWWWWRH....",
    "...HRRRWWWWWWWWWWRRRH...",
    "..HRRRRRWWWWWWWWRRRRRH..",
    "..HRRRRRRwWWWWwRRRRRRH..",
    "..HRRSSBBBBBBBBBBSSRRH..",
    "..HRRSBPPPPggPPPPBSRRH..",
    "..HRRRBPllPggPllPBRRRH..",
    "..HRRRBPPPPggPPPPBRRRH..",
    "..HRRRBPllPggPllPBRRRH..",
    "..HRRRBBBBBBBBBBBBRRRH..",
    "..HrRRRRRRRRRRRRRRRRrH..",
    "..HrRRRRRRRGGRRRRRRRrH..",
    "..HrRRRRRRRRRRRRRRRRrH..",
    "..HGGGGGGGGGGGGGGGGGGH..",
    "...HHHHHHHHHHHHHHHHHH...",
    ".....dddd......dddd.....",
]
# posição do livro no sprite (usada pela animação de espera, em efeitos.py)
LIVRO_COLUNAS = (15, 13, 11, 9, 7)   # coluna da página que vira, da direita para a esquerda
LIVRO_TOPOS = (20, 19, 18, 19, 20)   # linha do topo da página em cada posição
LIVRO_BASE = 25                      # linha logo abaixo das páginas
PALETA_NARRADOR = {
    "H": "#1c1420", "A": "#4a3590", "a": "#33246a", "Y": "#d9a93a", "y": "#ffe28a",
    "S": "#e0ac80", "s": "#c08a62", "b": "#8a8f98", "e": "#1c1420", "n": "#c08a62", "m": "#b98a7a",
    "W": "#f2ede2", "w": "#cfc8bb", "R": "#8a332d", "r": "#5f201d", "G": "#d9a93a",
    "B": "#4a2a17", "P": "#f6e9c0", "g": "#d9a93a", "l": "#a88a55", "d": "#1c1420",
}

INVESTIGADOR = [
    "......KKKKKKKKKK........",
    "......KKKKKKKKKK........",
    "......KbbbbbbbbK........",
    "...KKKKKKKKKKKKKKKK.....",
    "......SSSSSSSSSS........",
    "......SSeeSSeeSS........",
    "......SSSSnnSSSS........",
    "......SSSmmmmSSS........",
    ".......SSSSSSSS.........",
    ".....CCCcSSSScCCC.......",
    "....CCCCCcttcCCCCC......",
    "...CCCCCCCttCCCCCCC.....",
    "...CCCCCCCttCCCCCCC.....",
    "..CCCCCCCCttCCCCCCCC....",
    "..CCCCCCCCCCCCCCCCCC....",
    "..CCCCCCCCCCCCCCCCCCS...",
    "..CCCCCCCkkCCCCCCCC.a...",
    "..CCCCCCCCCCCCCCCCC.a...",
    "..SCCCCCCCCCCCCCCCC.a...",
    "...CCCCCCCCCCCCCCC.aaa..",
    "...CCCCCCCCCCCCCCC.aYa..",
    "...CCCCCCCCCCCCCCCaYYYa.",
    "...CCCCCCC.CCCCCCCaYYYa.",
    "...CCCCCCC.CCCCCCC.aYa..",
    "...CCCCCC...CCCCCC.aaa..",
    "....pppp.....pppp.......",
    "....pppp.....pppp.......",
    "...dddddd...dddddd......",
]
PALETA_INVESTIGADOR = {
    "K": "#1c1a1f", "b": "#5a1f1f", "S": "#cfa07a", "e": "#1c1a1f", "n": "#a97a58",
    "m": "#3b2a20", "C": "#6b5a43", "c": "#4d4030", "t": "#7a1f2a", "k": "#3e3326",
    "a": "#3a3a3a", "Y": "#ffd56a", "p": "#2f2a26", "d": "#151313",
}

GUERREIRO = [
    "..........II..........",
    "........IIIIII........",
    ".......IiiiiiiI.......",
    ".......IiiiiiiI.......",
    ".......ISSSSSSI.......",
    ".......SSeSSeSS.......",
    ".......SSSnnSSS.......",
    ".......SrrrrrrS.......",
    "........SrrrrS........",
    ".....FFFFFFFFFFFF.....",
    "....FFFLLLLLLLLFFF....",
    "...OOOOLLLLLLLLLLL..x.",
    "..OOooOOLLLLLLLLLL..x.",
    "..OoyyoOLLLLLLLLLS..x.",
    "..OoyyoOLLLLLLLLLS..x.",
    "..OOooOOLLLLLLLLLS..x.",
    "...OOOOLLLLLLLLLLSggg.",
    "......LLLLLLLLLLLL.g..",
    "......LLLLzzzzLLLL.g..",
    "......LLLLLLLLLLLL....",
    "......TTTTTTTTTTTT....",
    "......TTTTT..TTTTT....",
    "......SSSS....SSSS....",
    "......SSSS....SSSS....",
    "......bbbb....bbbb....",
    ".....bbbbb....bbbbb...",
]
PALETA_GUERREIRO = {
    "I": "#8a8f98", "i": "#b9c0c9", "S": "#c98d5f", "e": "#1c1a1f", "n": "#a06a44",
    "r": "#7a3b1d", "F": "#8b6a45", "L": "#5c3a22", "O": "#3d2a1a", "o": "#7a5a2a",
    "y": "#c9a13a", "x": "#d7dde4", "g": "#c9a13a", "z": "#c9a13a", "T": "#3b2a1c", "b": "#2a1c12",
}

INVASORA = [
    "........HHHHHHHH........",
    ".......HhhhhhhhhH.......",
    "......HhhhhhhhhhhH......",
    "......HhSSSSSSSShH......",
    "......HhVVVVVVVVhH......",
    "......HhVvVVVVvVhH......",
    "......HhSSSnnSSShH......",
    "......HhSSSmmSSShH......",
    ".......HhSSSSSShH.......",
    ".....JJJJjSSSSjJJJJ.....",
    "....JJJJJJjPPjJJJJJJ....",
    "...JJJJJJJJPPJJJJJJJJ...",
    "..MMJJJJJJJPPJJJJJJJJJ..",
    "..MMJJJJJJJJJJJJJJJJJJ..",
    "..MmJJJJJJcccJJJJJJJJJ..",
    "..MMJJJJJJJJJJJJJJJJJS..",
    "..MpJJJJJJJJJJJJJJJJJS..",
    "..MMJJJJJJJJJJJJJJJJ.D..",
    "..Mm.JJJJJJJJJJJJJJ.DDD.",
    "..SS.JJJJJJJJJJJJJJ.DcD.",
    ".....BBBBBBbbBBBBBB.DDD.",
    ".....TTTTTT..TTTTTT.....",
    ".....TTTTTT..TTTTTT.....",
    ".....TtTTTT..TTTTtT.....",
    ".....TTTTT....TTTTT.....",
    ".....TTTTT....TTTTT.....",
    ".....KKKKK....KKKKK.....",
    "....KKKKKK....KKKKKK....",
    "....pppppp....pppppp....",
]
PALETA_INVASORA = {
    "H": "#2a3150", "h": "#3d4770", "S": "#c9966e", "V": "#3ef0ff", "v": "#c8fbff", "n": "#a0714e", "m": "#7a3848",
    "J": "#34406a", "j": "#4a5990", "P": "#ff3ea5", "M": "#aab3c6", "c": "#3ef0ff", "p": "#ff3ea5",
    "D": "#4a5578", "B": "#151a2c", "b": "#ffd56a", "T": "#272e4c", "t": "#3d4770", "K": "#12162a",
}

SPRITES = {
    "geral": (NARRADOR, PALETA_NARRADOR),
    "terror": (INVESTIGADOR, PALETA_INVESTIGADOR),
    "fantasia": (GUERREIRO, PALETA_GUERREIRO),
    "cyberpunk": (INVASORA, PALETA_INVASORA),
}


def retangulos_do_sprite(linhas: list[str], paleta: dict) -> list[tuple[int, int, int, int, str]]:
    """(x, y, largura, altura, cor) em células, agrupando pixels iguais vizinhos de cada linha."""
    rects = []
    for y, linha in enumerate(linhas):
        x = 0
        while x < len(linha):
            c = linha[x]
            if c == ".":
                x += 1
                continue
            fim = x
            while fim < len(linha) and linha[fim] == c:
                fim += 1
            rects.append((x, y, fim - x, 1, paleta[c]))
            x = fim
    return rects


def celulas_do_icone(n: int = 32) -> list[tuple[int, int, str]]:
    """Ícone do jogo numa grade n x n: o Mestre com o livro, sob um céu noturno com lua e moldura dourada."""
    ceu, moldura, estrela, lua = "#141a2e", "#c9a13a", "#f3e3b5", "#ece6da"
    celulas = {(x, y): ceu for x in range(n) for y in range(n)}
    for i in range(n):  # moldura
        for x, y in ((i, 0), (i, n - 1), (0, i), (n - 1, i)):
            celulas[(x, y)] = moldura
    for x, y in ((3, 3), (6, 7), (27, 11), (22, 3), (4, 11), (9, 2)):
        celulas[(x, y)] = estrela
    for x, y in ((26, 3), (27, 3), (25, 4), (26, 4), (25, 5), (26, 5), (26, 6), (27, 6)):  # lua crescente
        celulas[(x, y)] = lua
    busto = NARRADOR[:26]  # do chapéu ao livro: no ícone, o Mestre aparece de perto
    dx, dy = (n - len(busto[0])) // 2, n - 1 - len(busto)
    for x, y, largura, _, cor in retangulos_do_sprite(busto, PALETA_NARRADOR):
        for i in range(largura):
            celulas[(x + i + dx, y + dy)] = cor
    return [(x, y, cor) for (x, y), cor in celulas.items()]


def icone_tk(tk_modulo, escala: int = 2, master=None):
    """PhotoImage do ícone para a janela (desenhado em código: funciona também dentro do .exe)."""
    n = 32
    img = tk_modulo.PhotoImage(master=master, width=n * escala, height=n * escala)
    for x, y, cor in celulas_do_icone(n):
        img.put(cor, to=(x * escala, y * escala, (x + 1) * escala, (y + 1) * escala))
    return img


# ------------------------------------------------------------- cenas ---

@dataclass
class Camada:
    velocidade: float  # células por quadro (0 = parada)
    rects: list[tuple[int, int, int, int, str]] = field(default_factory=list)
    # o céu (estrelas, lua, sol): numa faixa estreita e larga, só a primeira cópia é desenhada, para a lua e o
    # sol não se repetirem a cada 240 células
    uma_vez_na_faixa: bool = False


@dataclass
class Cena:
    ceu: list[str]  # faixas de cor do céu, de cima para baixo
    camadas: list[Camada]
    chao_y: int  # linha onde o personagem pisa


def _ondas(x: int, base: float, termos: list[tuple[float, int, float]]) -> int:
    """Altura periódica em LARGURA_TILE (k inteiro), para a camada emendar sem costura."""
    return int(base + sum(a * math.sin(2 * math.pi * k * x / LARGURA_TILE + f) for a, k, f in termos))


def _serra(cor: str, base: float, termos, velocidade: float) -> Camada:
    camada = Camada(velocidade)
    x = 0
    while x < LARGURA_TILE:  # colunas vizinhas de mesma altura viram um retângulo só
        topo = _ondas(x, base, termos)
        fim = x + 1
        while fim < LARGURA_TILE and _ondas(fim, base, termos) == topo:
            fim += 1
        camada.rects.append((x, topo, fim - x, ALTURA_CENA - topo, cor))
        x = fim
    return camada


def _estrelas(rng: random.Random, n: int, altura: int, cores: list[str]) -> Camada:
    return Camada(0.0, [(rng.randrange(LARGURA_TILE), rng.randrange(altura), 1, 1, rng.choice(cores)) for _ in range(n)],
                  uma_vez_na_faixa=True)


def _nuvens(rng: random.Random, n: int, cor: str, faixa: tuple[int, int], velocidade: float) -> Camada:
    camada = Camada(velocidade)
    for _ in range(n):
        x, y, w = rng.randrange(LARGURA_TILE), rng.randrange(*faixa), rng.randrange(10, 22)
        camada.rects += [(x, y, w, 2, cor), (x + 3, y - 1, w - 7, 1, cor), (x + 2, y + 2, w - 4, 1, cor)]
    return Camada(velocidade, [r for r in camada.rects if r[0] + r[2] <= LARGURA_TILE])


def _lua(x: int, y: int, r: int, cor: str, ceu: str | None = None) -> list[tuple[int, int, int, int, str]]:
    rects = []
    for dy in range(-r, r + 1):
        meia = int(math.sqrt(r * r - dy * dy))
        rects.append((x - meia, y + dy, 2 * meia + 1, 1, cor))
        if ceu:  # crescente: um disco da cor do céu deslocado
            meia2 = int(math.sqrt(max(0, r * r - dy * dy)))
            rects.append((x - meia2 + r // 2 + 1, y + dy - 1, 2 * meia2, 1, ceu))
    return rects


def cena(tema: str) -> Cena:
    """Cena do tema, sem retângulos vazios."""
    c = _montar_cena(tema)
    for camada in c.camadas:
        camada.rects = [r for r in camada.rects if r[2] > 0 and r[3] > 0]
    return c


def _montar_cena(tema: str) -> Cena:
    rng = random.Random({"geral": 7, "terror": 13, "fantasia": 21, "cyberpunk": 34}.get(tema, 1))
    if tema == "cyberpunk":
        return _cena_cyberpunk(rng)
    if tema == "terror":
        ceu = ["#07080f", "#0b0d18", "#101327", "#161a33", "#1d2240"]
        estrelas = _estrelas(rng, 60, 45, ["#7e86a8", "#c9cde0"])
        estrelas.rects += _lua(190, 10, 7, "#d9dde8", "#07080f")
        longe = _serra("#0e1020", 58, [(5, 2, 0.3), (3, 5, 1.1)], 0.15)
        fx = 160
        fb = _ondas(fx, 58, [(5, 2, 0.3), (3, 5, 1.1)])  # o farol fica sobre a serra
        farol = [(fx, fb - 22, 4, 22, "#2a2d3e"), (fx, fb - 18, 4, 2, "#5a1f2a"), (fx, fb - 12, 4, 2, "#5a1f2a"),
                 (fx - 1, fb - 25, 6, 3, "#ffd56a"), (fx, fb - 27, 4, 2, "#2a2d3e")]
        farol += [(fx - 30 + i, fb - 24 + (30 - i) // 8, 1, 1 + (30 - i) // 10, "#3b3a2a") for i in range(29)]  # facho
        longe.rects += farol
        nevoa = _nuvens(rng, 10, "#2a2f4a", (40, 60), 0.6)
        mar = Camada(0.9)
        for y in range(60, ALTURA_CENA):
            mar.rects.append((0, y, LARGURA_TILE, 1, "#0c1a2a" if y % 7 else "#10243a"))
        for _ in range(70):
            x, y = rng.randrange(LARGURA_TILE - 6), rng.randrange(62, ALTURA_CENA)
            mar.rects.append((x, y, rng.randrange(2, 6), 1, "#2e5070"))
        rochas = _serra("#0a0a10", 84, [(4, 3, 0.0), (2, 7, 2.0)], 0.0)  # o personagem fica sobre as rochas
        return Cena(ceu, [estrelas, longe, nevoa, mar, rochas], chao_y=82)
    if tema == "fantasia":
        # pôr do sol: céu em sete faixas, sol baixo, castelo com torres, floresta e campo com trilha
        ceu = ["#1f1636", "#33204a", "#55294f", "#86384c", "#b84f42", "#dd7a3c", "#f2a64a"]
        estrelas = _estrelas(rng, 22, 22, ["#f3d9a8", "#c9b0d0"])
        estrelas.rects += _lua(118, 50, 11, "#ffd98a")          # sol se pondo atrás das serras
        estrelas.rects += _lua(118, 50, 8, "#fff0c0")
        nuvens = _nuvens(rng, 8, "#d8765a", (12, 38), 0.2)
        nuvens.rects += [(x, y + 2, w, 1, "#8f4350") for x, y, w, h, _ in nuvens.rects if h == 2]  # sombra embaixo
        termos_longe = [(6, 2, 0.5), (4, 3, 1.7)]
        longe = _serra("#4a2a55", 56, termos_longe, 0.12)
        muro, pedra, telhado, luz = "#2c1a38", "#3a2448", "#7a2f3a", "#ffd56a"
        # o castelo fica no ponto mais alto da serra, sobre um morro da mesma cor (antes parecia flutuar)
        pico = min(range(20, LARGURA_TILE - 40), key=lambda x: _ondas(x, 56, termos_longe))
        x0 = max(130, min(pico - 15, LARGURA_TILE - 45))
        base = min(_ondas(x, 56, termos_longe) for x in range(x0 - 6, x0 + 36)) - 2
        morro = [(x0 - 8 - 2 * i, base + i, 46 + 4 * i, 1, "#4a2a55") for i in range(ALTURA_CENA - base)]
        morro = [(max(0, x), y, min(x + w, LARGURA_TILE) - max(0, x), h, c) for x, y, w, h, c in morro]
        castelo = morro + [(x0, base - 16, 30, 16, muro)]                                # muralha
        castelo += [(x0 + i, base - 18, 2, 2, muro) for i in range(0, 30, 4)]            # ameias
        for tx, alt, larg in ((x0 - 4, 27, 7), (x0 + 27, 24, 7), (x0 + 11, 36, 8)):      # três torres
            castelo += [(tx, base - alt, larg, alt, pedra)]
            castelo += [(tx - 1 + i, base - alt - 1 - i, larg + 2 - 2 * i, 1, telhado) for i in range(larg // 2 + 1)]
            castelo += [(tx + larg // 2 - 1, base - alt + 5, 2, 3, luz)]                 # janela acesa
        castelo += [(x0 + 15, base - 36 - 10, 1, 6, "#1c1024"), (x0 + 16, base - 46, 4, 2, "#c9a13a")]  # bandeira
        castelo += [(x0 + 12, base - 7, 6, 7, "#170d1e"), (x0 + 13, base - 8, 4, 1, "#170d1e")]         # portão
        castelo += [(x0 + 4, base - 11, 1, 2, luz), (x0 + 24, base - 11, 1, 2, luz)]
        longe.rects += castelo
        aves = Camada(0.9, [r for _ in range(5) for r in (
            lambda x, y: [(x, y, 1, 1, "#2a1830"), (x + 1, y + 1, 1, 1, "#2a1830"), (x + 2, y, 1, 1, "#2a1830")]
        )(rng.randrange(LARGURA_TILE - 3), rng.randrange(14, 34))])
        colinas = _serra("#35203f", 68, [(5, 3, 1.0), (3, 6, 0.2)], 0.3)
        floresta = Camada(0.5)                                   # pinheiros em silhueta
        for x in range(0, LARGURA_TILE, 8):
            h = rng.randrange(9, 17)
            for i in range(h):
                meia = (i * 3) // h + 1
                floresta.rects.append((x + 4 - meia, 80 - h + i, 2 * meia, 1, "#22142c"))
        floresta.rects.append((0, 80, LARGURA_TILE, ALTURA_CENA - 80, "#22142c"))
        chao = _serra("#1a2416", 84, [(2, 4, 0.0)], 0.0)         # campo: grama escura
        for x in range(0, LARGURA_TILE, 3):                      # tufos de grama e flores
            topo = _ondas(x, 84, [(2, 4, 0.0)])
            chao.rects.append((x, topo - 1, 1, 1, "#2f4424"))
            if x % 21 == 0:
                chao.rects.append((x + 1, topo - 2, 1, 1, "#e0b85a"))
        for i in range(0, 60, 2):                                # trilha de terra rumo ao castelo
            chao.rects.append((70 + i * 2, 90 + i // 12, 5, 2, "#3d2f22"))
        return Cena(ceu, [estrelas, nuvens, longe, aves, colinas, floresta, chao], chao_y=82)
    # geral: noite na floresta, montanhas e vaga-lumes
    ceu = ["#0b0a12", "#12101c", "#1a1626", "#221c30", "#2b2238"]
    estrelas = _estrelas(rng, 70, 50, ["#8a84a0", "#d8d2e6"])
    estrelas.rects += _lua(200, 10, 8, "#efe6cf", "#0b0a12")
    longe = _serra("#1d1828", 50, [(7, 2, 0.2), (4, 5, 1.3)], 0.15)
    pinheiros = Camada(0.45)
    for x in range(0, LARGURA_TILE, 9):
        h = rng.randrange(14, 26)
        base = 76
        for i in range(h):
            meia = (i * 4) // h + 1
            pinheiros.rects.append((x + 4 - meia, base - h + i, 2 * meia, 1, "#141220"))
    pinheiros.rects.append((0, 76, LARGURA_TILE, ALTURA_CENA - 76, "#141220"))
    vagalumes = Camada(0.8, [(rng.randrange(LARGURA_TILE), rng.randrange(55, 80), 1, 1, "#e8d77a") for _ in range(25)])
    chao = _serra("#0d0c14", 84, [(2, 3, 0.4)], 0.0)
    return Cena(ceu, [estrelas, longe, pinheiros, vagalumes, chao], chao_y=82)


def _predios(rng: random.Random, base: int, alturas: tuple[int, int], larguras: tuple[int, int], cor: str,
             janelas: list[str], densidade: float, velocidade: float, letreiros: list[str]) -> Camada:
    """Fileira de prédios em silhueta, com janelas acesas e alguns letreiros de néon (emenda sem costura)."""
    camada = Camada(velocidade)
    x = 0
    while x < LARGURA_TILE:
        larg = min(rng.randrange(*larguras), LARGURA_TILE - x)
        alt = rng.randrange(*alturas)
        topo = base - alt
        camada.rects.append((x, topo, larg, ALTURA_CENA - topo, cor))
        if larg >= 6 and rng.random() < 0.35:  # antena ou caixa-d'água no topo
            camada.rects.append((x + larg // 2, topo - rng.randrange(3, 8), 1, 8, cor))
        for jy in range(topo + 2, base - 2, 3):  # janelas: uma grade, algumas acesas
            for jx in range(x + 1, x + larg - 1, 2):
                if rng.random() < densidade:
                    camada.rects.append((jx, jy, 1, 1, rng.choice(janelas)))
        if letreiros and larg >= 9 and rng.random() < 0.5:  # letreiro: uma barra de néon e o reflexo dela
            ly, cor_neon = topo + rng.randrange(4, max(5, alt - 8)), rng.choice(letreiros)
            camada.rects += [(x + 2, ly, larg - 4, 2, cor_neon), (x + 3, ly + 2, larg - 6, 1, "#2a1f3a")]
        x += larg + rng.randrange(0, 3)
    return camada


def _cena_cyberpunk(rng: random.Random) -> Cena:
    """Megacidade à noite: névoa de néon no horizonte, duas fileiras de torres, carros voadores e rua molhada."""
    ceu = ["#07060f", "#100b20", "#1f1035", "#3a1650", "#5a1f58"]
    estrelas = _estrelas(rng, 18, 20, ["#5a5f80", "#8a8fb0"])
    longe = _predios(rng, 72, (14, 34), (7, 15), "#120f22", ["#ffd56a", "#3ef0ff", "#ff9bd0"], 0.16, 0.12,
                     ["#ff3ea5", "#3ef0ff"])
    torre_x = 150  # a torre da corporação: mais alta que tudo, com uma luz vermelha no topo
    longe.rects += [(torre_x, 30, 9, ALTURA_CENA - 30, "#0e0b1c"), (torre_x + 4, 22, 1, 8, "#0e0b1c"),
                    (torre_x + 4, 21, 1, 1, "#ff4040"), (torre_x + 1, 36, 7, 1, "#3ef0ff"),
                    (torre_x + 1, 44, 7, 1, "#3ef0ff"), (torre_x + 1, 52, 7, 1, "#ff3ea5")]
    carros = Camada(1.1)
    for _ in range(6):
        x, y = rng.randrange(4, LARGURA_TILE - 8), rng.randrange(26, 60)
        carros.rects += [(x, y, 5, 1, "#aab2c8"), (x + 1, y - 1, 3, 1, "#7a8298"), (x - 1, y, 1, 1, "#ff3ea5"),
                         (x + 5, y, 1, 1, "#fff2b0")]
    perto = _predios(rng, 84, (16, 30), (12, 22), "#0a0915", ["#3ef0ff", "#ffd56a"], 0.07, 0.4, ["#3ef0ff", "#ff3ea5", "#ffd56a"])
    rua = Camada(0.0, [(0, 84, LARGURA_TILE, ALTURA_CENA - 84, "#0b0c16"), (0, 84, LARGURA_TILE, 1, "#2a2d44")])
    for _ in range(46):  # poças: reflexos curtos do néon no asfalto molhado
        x, y = rng.randrange(LARGURA_TILE - 8), rng.randrange(87, ALTURA_CENA)
        rua.rects.append((x, y, rng.randrange(3, 8), 1, rng.choice(["#3a1840", "#12303a", "#1c1f33", "#40203a"])))
    return Cena(ceu, [estrelas, longe, carros, perto, rua], chao_y=84)


# ------------------------------------------------- pré-visualização PIL ---

def renderizar_quadro(tema: str, quadro: int, escala: int = 4, largura_celulas: int = LARGURA_TILE):
    """Um quadro da animação como imagem PIL (para conferir o desenho sem a janela)."""
    from PIL import Image, ImageDraw

    c = cena(tema)
    img = Image.new("RGB", (largura_celulas * escala, ALTURA_CENA * escala), c.ceu[0])
    d = ImageDraw.Draw(img)
    faixa = ALTURA_CENA // len(c.ceu)
    for i, cor in enumerate(c.ceu):
        d.rectangle([0, i * faixa * escala, img.width, (i + 1) * faixa * escala], fill=cor)
    for camada in c.camadas:
        desloc = (camada.velocidade * quadro) % LARGURA_TILE
        for copia in range(-1, largura_celulas // LARGURA_TILE + 2):
            for x, y, w, h, cor in camada.rects:
                x0 = (x - desloc + copia * LARGURA_TILE) * escala
                if x0 > img.width or x0 + w * escala < 0:
                    continue
                d.rectangle([x0, y * escala, x0 + w * escala - 1, (y + h) * escala - 1], fill=cor)
    linhas, paleta = SPRITES[tema]
    esc_sprite = escala * 2
    sx = 30 * escala
    sy = c.chao_y * escala - len(linhas) * esc_sprite + (escala if (quadro // 12) % 2 else 0)
    for x, y, w, h, cor in retangulos_do_sprite(linhas, paleta):
        d.rectangle([sx + x * esc_sprite, sy + y * esc_sprite, sx + (x + w) * esc_sprite - 1,
                     sy + (y + h) * esc_sprite - 1], fill=cor)
    return img


# ------------------------------------------------------ animação Tk ---

class AnimacaoTk:
    """
    Desenha a cena num tk.Canvas e a anima: cada camada é um "tag" movido com
    canvas.move (barato), e volta uma largura de tile quando completa a volta.
    Para sozinha quando o canvas é destruído (troca de tela).

    recorte=(linha inicial, número de linhas): mostra só uma faixa da cena (a faixa do topo das telas e a
    janela da cena durante o jogo), com o personagem menor. ao_desenhar(canvas, largura, altura) é chamada
    depois de cada desenho completo, para quem quiser escrever por cima da cena.
    """

    INTERVALO_MS = 50

    def __init__(self, canvas, tema: str = "geral", titulo: str = "", subtitulo: str = "",
                 fonte_titulo=None, fonte_sub=None, animar: bool = True, recorte: tuple[int, int] | None = None,
                 ao_desenhar=None, intervalo_ms: int | None = None, margem_do_personagem: int | None = None) -> None:
        self.canvas, self.tema = canvas, tema
        self._animar = animar
        self.titulo, self.subtitulo = titulo, subtitulo
        self.fonte_titulo, self.fonte_sub = fonte_titulo, fonte_sub
        self.recorte, self.ao_desenhar = recorte, ao_desenhar
        self.intervalo = intervalo_ms or self.INTERVALO_MS
        self.margem_do_personagem = margem_do_personagem
        self.escala, self.offsets, self.quadro = 4, {}, 0
        self._cena = cena(tema)
        self._pendente = None  # redesenho agendado (um só por rajada de <Configure>)
        self._tamanho = (0, 0)
        canvas.bind("<Configure>", self._ao_redimensionar)
        canvas.after(self.intervalo, self._passo)

    def _ao_redimensionar(self, evento) -> None:
        if (evento.width, evento.height) == self._tamanho:
            return
        if self._pendente is not None:
            try:
                self.canvas.after_cancel(self._pendente)
            except Exception:
                pass
        self._pendente = self.canvas.after(40, self.desenhar)

    @property
    def animar(self) -> bool:
        return self._animar

    @animar.setter
    def animar(self, valor: bool) -> None:
        """False = Modo leve: a cena fica parada (desenhada uma vez)."""
        retomar = valor and not self._animar
        self._animar = valor
        if retomar:
            self.canvas.after(self.intervalo, self._passo)

    def trocar(self, tema: str, subtitulo: str | None = None) -> None:
        self.tema, self._cena = tema, cena(tema)
        if subtitulo is not None:
            self.subtitulo = subtitulo
        self.desenhar()

    def desenhar(self) -> None:
        cv = self.canvas
        self._pendente = None
        try:
            if not cv.winfo_exists():
                return
        except Exception:
            return
        largura, altura = max(cv.winfo_width(), 40), max(cv.winfo_height(), 20)
        self._tamanho = (cv.winfo_width(), cv.winfo_height())
        c = self._cena
        if self.recorte:
            linha0, n_linhas = self.recorte
            self.escala = e = max(1, round(altura / n_linhas))
            topo = altura - (linha0 + n_linhas) * e  # a base da faixa encosta na base do canvas
            visivel = (linha0 - (altura // e - n_linhas) - 1, linha0 + n_linhas)
        else:
            self.escala = e = max(2, altura // ALTURA_CENA)
            topo = altura - ALTURA_CENA * e  # sobra em cima: preenchida com a cor do céu
            visivel = (0, ALTURA_CENA)
        cv.delete("all")
        cv.create_rectangle(0, 0, largura, max(0, topo) + 1, fill=c.ceu[0], width=0)
        faixa = ALTURA_CENA // len(c.ceu)
        for i, cor in enumerate(c.ceu):
            y0, y1 = topo + i * faixa * e, topo + (i + 1) * faixa * e
            if y1 > 0 and y0 < altura:
                cv.create_rectangle(0, y0, largura, y1, fill=cor, width=0)
        copias = largura // (LARGURA_TILE * e) + 2
        self.offsets = {}
        for n, camada in enumerate(c.camadas):
            tag = f"camada{n}"
            for k in range(copias):
                if k and self.recorte and camada.uma_vez_na_faixa:
                    break
                for x, y, w, h, cor in camada.rects:
                    if y + h <= visivel[0] or y >= visivel[1]:
                        continue  # fora da faixa mostrada
                    x0 = (x + k * LARGURA_TILE) * e
                    cv.create_rectangle(x0, topo + y * e, x0 + w * e, topo + (y + h) * e, fill=cor, width=0, tags=tag)
            if camada.velocidade:
                self.offsets[tag] = (camada.velocidade, 0.0)
        linhas, paleta = SPRITES[self.tema]
        es = e if self.recorte else e * 2
        if self.margem_do_personagem is not None:
            sx = self.margem_do_personagem
        else:
            sx = max(16 * e, int(largura * 0.12))
        sy = topo + c.chao_y * e - len(linhas) * es
        for x, y, w, h, cor in retangulos_do_sprite(linhas, paleta):
            cv.create_rectangle(sx + x * es, sy + y * es, sx + (x + w) * es, sy + (y + h) * es,
                                fill=cor, width=0, tags="sprite")
        if self.titulo and not self.recorte:
            cx = largura * 0.5
            try:  # a distância entre o título e o subtítulo acompanha o tamanho da fonte, não o da cena
                alto = self.fonte_titulo.metrics("linespace")
            except Exception:
                alto = 46
            ty = max(alto // 2 + 6, min(topo + 20 * e, altura - alto - 30))
            sy_ = ty + alto // 2 + 12
            cv.create_text(cx + 3, ty + 3, text=self.titulo, fill="#000000", font=self.fonte_titulo)
            cv.create_text(cx, ty, text=self.titulo, fill="#efe2c4", font=self.fonte_titulo)
            if self.subtitulo:
                for dx, dy in ((2, 2), (-1, 0), (1, 0), (0, -1)):  # contorno escuro: legível sobre qualquer fundo
                    cv.create_text(cx + dx, sy_ + dy, text=self.subtitulo, fill="#120a16", font=self.fonte_sub)
                cv.create_text(cx, sy_, text=self.subtitulo, fill="#ffd98a", font=self.fonte_sub)
        if self.ao_desenhar:
            self.ao_desenhar(cv, largura, altura)

    def _passo(self) -> None:
        cv = self.canvas
        try:
            if not cv.winfo_exists():
                return
        except Exception:
            return
        if not self._animar:
            return  # Modo leve: para; o setter retoma
        self.quadro += 1
        for tag, (vel, desloc) in list(self.offsets.items()):
            desloc += vel
            dx = -vel * self.escala
            if desloc >= LARGURA_TILE:
                desloc -= LARGURA_TILE
                dx += LARGURA_TILE * self.escala
            cv.move(tag, dx, 0)
            self.offsets[tag] = (vel, desloc)
        if self.quadro % 12 == 0:  # o personagem "respira": sobe e desce um pixel
            cv.move("sprite", 0, self.escala if (self.quadro // 12) % 2 else -self.escala)
        cv.after(self.intervalo, self._passo)
