"""
Desenhos da interface (visual de RPG), feitos com formas simples.
=================================================================
Tudo é desenhado por código (retângulos, linhas, polígonos), sem imagens
externas: não há arquivos a empacotar no .exe nem direitos autorais de
terceiros. O mesmo código desenha num Canvas do Tkinter (o jogo) ou numa
imagem PIL (pré-visualização em PNG, usada para conferir o layout).

- desenhar_ficha: a ficha do personagem (barras de Vida e Sanidade,
  atributos em pontos, reputação, local e inventário).
- desenhar_cabecalho: faixa decorativa das telas de preparação (lua,
  colinas, farol distante e o título).
"""

from __future__ import annotations

import math

# mesma paleta da interface
BG = "#181310"
BG_PAINEL = "#221b17"
PERGAMINHO = "#e9dcc3"
TEXTO_FRACO = "#9c8f78"
OURO = "#a8864f"
SANGUE = "#8c3b34"
SANGUE_VIVO = "#b0463c"
COSMICO = "#4f6a5c"
COSMICO_VIVO = "#6f9a82"
TRILHO = "#3a302a"


class PincelTk:
    """Desenha num tkinter.Canvas."""

    def __init__(self, canvas) -> None:
        self.c = canvas

    def limpar(self) -> None:
        self.c.delete("all")

    def retangulo(self, x0, y0, x1, y1, cor=None, borda=None, largura=1) -> None:
        self.c.create_rectangle(x0, y0, x1, y1, fill=cor or "", outline=borda or "", width=largura)

    def oval(self, x0, y0, x1, y1, cor=None, borda=None, largura=1) -> None:
        self.c.create_oval(x0, y0, x1, y1, fill=cor or "", outline=borda or "", width=largura)

    def poligono(self, pontos, cor=None, borda=None, largura=1) -> None:
        self.c.create_polygon(*[v for p in pontos for v in p], fill=cor or "", outline=borda or "", width=largura)

    def linha(self, pontos, cor, largura=1) -> None:
        self.c.create_line(*[v for p in pontos for v in p], fill=cor, width=largura, smooth=len(pontos) > 2)

    def texto(self, x, y, texto, cor, tamanho=10, negrito=False, serif=False, ancora="nw") -> None:
        familia = "Georgia" if serif else "Consolas"
        self.c.create_text(x, y, text=texto, fill=cor, anchor=ancora,
                           font=(familia, tamanho, "bold" if negrito else "normal"))


class PincelPIL:
    """Desenha numa imagem PIL (pré-visualização)."""

    def __init__(self, imagem) -> None:
        from PIL import ImageDraw

        self.img = imagem
        self.d = ImageDraw.Draw(imagem)
        self._fontes: dict = {}

    def _fonte(self, tamanho, negrito, serif):
        from PIL import ImageFont

        chave = (tamanho, negrito, serif)
        if chave not in self._fontes:
            nome = ("DejaVuSerif" if serif else "DejaVuSansMono") + ("-Bold" if negrito else "")
            try:
                self._fontes[chave] = ImageFont.truetype(f"{nome}.ttf", round(tamanho * 1.33))
            except OSError:
                self._fontes[chave] = ImageFont.load_default()
        return self._fontes[chave]

    def limpar(self) -> None:
        self.d.rectangle([0, 0, *self.img.size], fill=BG)

    def retangulo(self, x0, y0, x1, y1, cor=None, borda=None, largura=1) -> None:
        self.d.rectangle([x0, y0, x1, y1], fill=cor, outline=borda, width=largura)

    def oval(self, x0, y0, x1, y1, cor=None, borda=None, largura=1) -> None:
        self.d.ellipse([x0, y0, x1, y1], fill=cor, outline=borda, width=largura)

    def poligono(self, pontos, cor=None, borda=None, largura=1) -> None:
        self.d.polygon([tuple(p) for p in pontos], fill=cor, outline=borda, width=largura)

    def linha(self, pontos, cor, largura=1) -> None:
        self.d.line([tuple(p) for p in pontos], fill=cor, width=largura, joint="curve")

    def texto(self, x, y, texto, cor, tamanho=10, negrito=False, serif=False, ancora="nw") -> None:
        mapa = {"nw": "la", "n": "ma", "center": "mm", "w": "lm", "ne": "ra"}
        self.d.text((x, y), texto, fill=cor, font=self._fonte(tamanho, negrito, serif), anchor=mapa.get(ancora, "la"))


# ------------------------------------------------------------- ícones ---


def _coracao(p, x, y, t, cor) -> None:
    p.oval(x, y, x + t * 0.55, y + t * 0.55, cor)
    p.oval(x + t * 0.45, y, x + t, y + t * 0.55, cor)
    p.poligono([(x + t * 0.03, y + t * 0.38), (x + t * 0.97, y + t * 0.38), (x + t * 0.5, y + t)], cor)


def _olho(p, x, y, t, cor) -> None:
    p.poligono([(x, y + t / 2), (x + t / 2, y + t * 0.15), (x + t, y + t / 2), (x + t / 2, y + t * 0.85)], None, cor, 2)
    p.oval(x + t * 0.33, y + t * 0.33, x + t * 0.67, y + t * 0.67, cor)


def _bussola(p, x, y, t, cor) -> None:
    p.oval(x, y, x + t, y + t, None, cor, 1)
    c = t / 2
    p.poligono([(x + c, y + 2), (x + c + 3, y + c), (x + c, y + t - 2), (x + c - 3, y + c)], cor)


def _losango(p, x, y, t, cor) -> None:
    p.poligono([(x + t / 2, y), (x + t, y + t / 2), (x + t / 2, y + t), (x, y + t / 2)], cor)


def _moldura(p, x0, y0, x1, y1) -> None:
    p.retangulo(x0, y0, x1, y1, BG_PAINEL, OURO, 1)
    p.retangulo(x0 + 4, y0 + 4, x1 - 4, y1 - 4, None, TRILHO, 1)
    for cx, cy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
        _losango(p, cx - 5, cy - 5, 10, OURO)


def _barra(p, x, y, largura, valor, maximo, cor, cor_viva, altura: int = 12) -> None:
    p.retangulo(x, y, x + largura, y + altura, TRILHO, OURO, 1)
    frac = 0 if maximo <= 0 else max(0.0, min(1.0, valor / maximo))
    if frac > 0:
        p.retangulo(x + 2, y + 2, x + 2 + (largura - 4) * frac, y + altura - 2, cor)
        p.retangulo(x + 2, y + 2, x + 2 + (largura - 4) * frac, y + max(3, altura // 2 - 1), cor_viva)


def _encurtar(texto: str, limite: int) -> str:
    return texto if len(texto) <= limite else texto[: limite - 1] + "…"


def _quebrar(texto: str, limite: int, max_linhas: int) -> list[str]:
    """Quebra por palavras em até max_linhas linhas de `limite` caracteres; a última é encurtada."""
    linhas, atual = [], ""
    for palavra in texto.split():
        if atual and len(atual) + 1 + len(palavra) > limite:
            linhas.append(atual)
            atual = palavra
        else:
            atual = f"{atual} {palavra}".strip()
    if atual:
        linhas.append(atual)
    if len(linhas) > max_linhas:
        linhas = linhas[:max_linhas - 1] + [_encurtar(" ".join(linhas[max_linhas - 1:]), limite)]
    return [_encurtar(l, limite) for l in linhas]


# ---------------------------------------------------------- ficha ---

LARGURA_FICHA = 280


def desenhar_ficha(p, largura: int, altura: int, dados: dict | None) -> None:
    """
    dados: nome, conceito, vida, vida_max, sanidade, sanidade_max, forca,
    agilidade, intelecto, reputacao, julgado, local, inventario (lista).
    Espada e Feitiçaria: sistema="fantasia", classe e atributos [(sigla, valor)];
    sem Sanidade, e a Vida aparece como PV.
    None = nenhuma partida em andamento.
    """
    p.limpar()
    _moldura(p, 6, 6, largura - 6, altura - 6)
    x, y, util = 22, 22, largura - 44
    if not dados:
        p.texto(largura / 2, altura / 2, "nenhuma partida\nem andamento", TEXTO_FRACO, 10, ancora="center")
        return

    p.texto(largura / 2, y, _encurtar(dados["nome"].upper(), 22), PERGAMINHO, 13, True, True, "n")
    y += 24
    fantasia = dados.get("sistema") == "fantasia"
    subtitulo = " · ".join(t for t in (dados.get("classe") if fantasia else "", dados.get("conceito")) if t)
    for linha in _quebrar(subtitulo, 32, 2):  # classe · conceito, em até duas linhas
        p.texto(largura / 2, y, linha, TEXTO_FRACO, 10, serif=True, ancora="n")
        y += 17
    if subtitulo:
        y += 3
    p.linha([(x + 20, y + 4), (largura / 2 - 8, y + 4)], OURO)
    _losango(p, largura / 2 - 4, y, 8, OURO)
    p.linha([(largura / 2 + 8, y + 4), (x + util - 20, y + 4)], OURO)
    y += 18

    recursos = [(_coracao, "PV" if fantasia else "Vida", dados["vida"], dados["vida_max"], SANGUE, SANGUE_VIVO)]
    if not fantasia:
        recursos.append((_olho, "Sanidade", dados["sanidade"], dados["sanidade_max"], COSMICO, COSMICO_VIVO))
    for icone, rotulo, valor, maximo, cor, viva in recursos:
        icone(p, x, y, 16, viva)
        p.texto(x + 24, y + 1, rotulo, PERGAMINHO, 10, True)
        p.texto(x + util, y + 1, f"{valor}/{maximo}", PERGAMINHO, 10, True, ancora="ne")
        _barra(p, x, y + 20, util, valor, maximo, cor, viva)
        y += 44

    y += 4
    if fantasia:  # seis atributos em duas colunas: sigla, valor e modificador
        for i, (sigla, valor) in enumerate(dados.get("atributos", [])):
            cx = x + (i % 2) * (util / 2 + 6)
            cy = y + (i // 2) * 20
            p.texto(cx, cy, sigla, PERGAMINHO, 10, True)
            p.texto(cx + util / 2 - 10, cy, f"{valor} ({(valor - 10) // 2:+d})", OURO, 10, ancora="ne")
        y += 20 * ((len(dados.get("atributos", [])) + 1) // 2)
    for chave, rotulo in (() if fantasia else (("forca", "Força"), ("agilidade", "Agilidade"), ("intelecto", "Intelecto"))):
        p.texto(x, y, rotulo, PERGAMINHO, 10)
        for i in range(5):
            cx = x + util - 5 * 16 + i * 16
            cor = OURO if i < dados[chave] else None
            p.oval(cx, y + 2, cx + 11, y + 13, cor, OURO, 1)
        y += 20

    y += 8
    rep = dados["reputacao"]
    p.texto(x, y, "Reputação", PERGAMINHO, 10)
    p.texto(x + util, y, f"{rep:+d}" if rep else "0", SANGUE_VIVO if rep < 0 else PERGAMINHO, 10, True, ancora="ne")
    y += 20
    if dados.get("julgado"):
        p.retangulo(x, y, x + util, y + 20, None, SANGUE_VIVO, 1)
        p.texto(x + util / 2, y + 3, "J U L G A D O", SANGUE_VIVO, 10, True, ancora="n")
        y += 28

    y += 6
    _bussola(p, x, y, 14, OURO)
    p.texto(x + 22, y, "LOCAL", OURO, 9, True)
    y += 18
    for linha in _quebrar(dados["local"] or "—", 30, 2):
        p.texto(x, y, linha, PERGAMINHO, 10, serif=True)
        y += 17
    y += 9

    if dados.get("crew"):
        p.texto(x, y, "CREW", OURO, 9, True)
        y += 18
        for c in dados["crew"]:
            p.texto(x, y, _encurtar(f"{c['nome']} · {c['classe']}", 24), PERGAMINHO, 10, True)
            pv = f"{c['vida']}/{c['vida_max']}"
            if c.get("sanidade_max"):
                pv += f"  San {c['sanidade']}/{c['sanidade_max']}"
            p.texto(x + util, y, pv, PERGAMINHO, 9, ancora="ne")
            _barra(p, x, y + 17, util, c["vida"], c["vida_max"], SANGUE, SANGUE_VIVO, altura=5)
            pares = [" ".join(par) for par in zip(*[iter(c["atributos"].split())] * 2)]
            linhas_attr = ["   ".join(pares[i:i + 3]) for i in range(0, len(pares), 3)] or [""]
            for i, linha in enumerate(linhas_attr):
                p.texto(x, y + 25 + 13 * i, linha, TEXTO_FRACO, 8)
            y += 32 + 13 * len(linhas_attr)
        y += 4
    p.texto(x, y, "INVENTÁRIO", OURO, 9, True)
    y += 18
    itens = dados["inventario"] or ["(vazio)"]
    for item in itens:
        if y > altura - 30:
            p.texto(x, y, f"… e mais {len(itens) - itens.index(item)}", TEXTO_FRACO, 9)
            break
        _losango(p, x, y + 4, 7, TEXTO_FRACO)
        p.texto(x + 14, y, _encurtar(item, 30), PERGAMINHO, 10)
        y += 18


# ------------------------------------------------------ cabeçalho ---

ALTURA_CABECALHO = 96


def desenhar_cabecalho(p, largura: int, altura: int, titulo: str, subtitulo: str = "") -> None:
    p.limpar()
    p.retangulo(0, 0, largura, altura, BG)
    # estrelas (posições fixas, para o desenho não "piscar" a cada redesenho)
    for i in range(38):
        sx = (i * 137) % max(largura, 1)
        sy = (i * 53) % max(altura - 30, 1)
        t = 1 if i % 3 else 2
        if abs(sx - largura / 2) < 240 and 14 < sy < 76:
            continue  # sem estrelas atrás do título e do subtítulo
        p.oval(sx, sy, sx + t, sy + t, TEXTO_FRACO)
    # lua crescente
    lx = largura - 120
    p.oval(lx, 14, lx + 40, 54, PERGAMINHO)
    p.oval(lx + 11, 9, lx + 51, 49, BG)
    # colinas (duas camadas) e farol distante com o facho de luz
    for deslocamento, amplitude, cor in ((30, 9, "#2a211b"), (18, 6, "#1f1814")):
        pontos = [(0, altura)]
        for i in range(0, largura + 40, 30):
            pontos.append((i, altura - deslocamento - amplitude * math.sin(i / (70 + deslocamento))))
        pontos.append((largura, altura))
        p.poligono(pontos, cor)
    fx, base = 84, altura - 30
    p.poligono([(fx - 12, base - 38), (fx - 150, base - 58), (fx - 150, base - 22)], "#3b3124")  # facho
    p.poligono([(fx - 8, base), (fx + 8, base), (fx + 5, base - 36), (fx - 5, base - 36)], "#4a3c30")
    for faixa in (8, 20):
        p.retangulo(fx - 7 + faixa / 12, base - faixa - 4, fx + 7 - faixa / 12, base - faixa, SANGUE)
    p.retangulo(fx - 6, base - 44, fx + 6, base - 36, OURO)
    p.poligono([(fx - 8, base - 44), (fx + 8, base - 44), (fx, base - 52)], "#4a3c30")
    # título
    p.texto(largura / 2, 22, titulo, PERGAMINHO, 20, True, True, "n")
    if subtitulo:
        p.texto(largura / 2, 56, subtitulo, OURO, 10, ancora="n")
    p.linha([(0, altura - 1), (largura, altura - 1)], OURO)
