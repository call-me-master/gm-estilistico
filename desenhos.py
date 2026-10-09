"""
Desenhos da interface (visual de RPG), feitos com formas simples.
=================================================================
Tudo é desenhado por código (retângulos, linhas, polígonos), sem imagens
externas: não há arquivos a empacotar no .exe nem direitos autorais de
terceiros. O mesmo código desenha num Canvas do Tkinter (o jogo) ou numa
imagem PIL (pré-visualização em PNG, usada para conferir o layout).

- desenhar_ficha: a ficha do personagem (barras de Vida e Sanidade,
  atributos no formato do estilo, como as pessoas veem o personagem, local,
  companheiros e inventário).
- desenhar_trilha: as dez etapas da Jornada do Herói, com a atual em destaque.
- desenhar_resumo: a ficha numa linha só, para janelas estreitas.

As cores vêm do tema ativo (tema.py): cada estilo de história tem a sua paleta.
"""

from __future__ import annotations

import tema as temas

LARGURA_FICHA = 280


class PincelTk:
    """Desenha num tkinter.Canvas. Com `tag`, tudo o que ele desenha leva essa marca (para apagar só aquilo)."""

    def __init__(self, canvas, tag: str | None = None) -> None:
        self.c = canvas
        self._tags = {"tags": tag} if tag else {}

    def limpar(self) -> None:
        self.c.delete(self._tags.get("tags", "all"))

    def retangulo(self, x0, y0, x1, y1, cor=None, borda=None, largura=1) -> None:
        self.c.create_rectangle(x0, y0, x1, y1, fill=cor or "", outline=borda or "", width=largura, **self._tags)

    def oval(self, x0, y0, x1, y1, cor=None, borda=None, largura=1) -> None:
        self.c.create_oval(x0, y0, x1, y1, fill=cor or "", outline=borda or "", width=largura, **self._tags)

    def poligono(self, pontos, cor=None, borda=None, largura=1) -> None:
        self.c.create_polygon(*[v for p in pontos for v in p], fill=cor or "", outline=borda or "", width=largura,
                              **self._tags)

    def linha(self, pontos, cor, largura=1) -> None:
        self.c.create_line(*[v for p in pontos for v in p], fill=cor, width=largura, smooth=len(pontos) > 2,
                           **self._tags)

    def texto(self, x, y, texto, cor, tamanho=10, negrito=False, serif=False, ancora="nw", familia=None) -> None:
        familia = familia or temas.familia("serif" if serif else "mono")
        self.c.create_text(x, y, text=texto, fill=cor, anchor=ancora,
                           font=(familia, tamanho, "bold" if negrito else "normal"), **self._tags)

    def texto_contornado(self, x, y, texto, cor, contorno, tamanho=10, negrito=False, ancora="nw", familia=None) -> None:
        """Texto legível sobre uma cena: a mesma frase em volta, na cor do contorno, e por cima na cor certa."""
        for dx, dy in ((1, 1), (-1, 0), (1, 0), (0, -1), (0, 1), (2, 2)):
            self.texto(x + dx, y + dy, texto, contorno, tamanho, negrito, ancora=ancora, familia=familia)
        self.texto(x, y, texto, cor, tamanho, negrito, ancora=ancora, familia=familia)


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
        self.d.rectangle([0, 0, *self.img.size], fill=temas.ativo().fundo)

    def retangulo(self, x0, y0, x1, y1, cor=None, borda=None, largura=1) -> None:
        self.d.rectangle([x0, y0, x1, y1], fill=cor, outline=borda, width=largura)

    def oval(self, x0, y0, x1, y1, cor=None, borda=None, largura=1) -> None:
        self.d.ellipse([x0, y0, x1, y1], fill=cor, outline=borda, width=largura)

    def poligono(self, pontos, cor=None, borda=None, largura=1) -> None:
        self.d.polygon([tuple(p) for p in pontos], fill=cor, outline=borda, width=largura)

    def linha(self, pontos, cor, largura=1) -> None:
        self.d.line([tuple(p) for p in pontos], fill=cor, width=largura, joint="curve")

    def texto(self, x, y, texto, cor, tamanho=10, negrito=False, serif=False, ancora="nw", familia=None) -> None:
        mapa = {"nw": "la", "n": "ma", "center": "mm", "w": "lm", "ne": "ra", "e": "rm"}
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


def _losango(p, x, y, t, cor, borda=None) -> None:
    p.poligono([(x + t / 2, y), (x + t, y + t / 2), (x + t / 2, y + t), (x, y + t / 2)], cor, borda)


def _moldura(p, x0, y0, x1, y1, t) -> None:
    p.retangulo(x0, y0, x1, y1, t.painel, t.ouro if t.chave != "cyberpunk" else t.borda, 1)
    if t.chave == "cyberpunk":  # cantoneiras de néon, como a moldura de um visor
        c = 14
        for (cx, cy, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            p.linha([(cx, cy + dy * c), (cx, cy), (cx + dx * c, cy)], t.destaque, 2)
        return
    p.retangulo(x0 + 4, y0 + 4, x1 - 4, y1 - 4, None, t.borda, 1)
    for cx, cy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
        _losango(p, cx - 5, cy - 5, 10, t.ouro)


def _barra(p, x, y, largura, valor, maximo, cores, t, altura: int = 12) -> None:
    cor, cor_viva = cores
    p.retangulo(x, y, x + largura, y + altura, t.borda, t.ouro if t.chave != "cyberpunk" else t.borda, 1)
    frac = 0 if maximo <= 0 else max(0.0, min(1.0, valor / maximo))
    if frac > 0:
        p.retangulo(x + 2, y + 2, x + 2 + (largura - 4) * frac, y + altura - 2, cor)
        p.retangulo(x + 2, y + 2, x + 2 + (largura - 4) * frac, y + max(3, altura // 2 - 1), cor_viva)


def _segmentos(p, x, y, largura, valor, maximo, t, altura: int = 8) -> None:
    """Barra de atributo em segmentos (Cyberpunk: 2 a 8)."""
    passo = largura / maximo
    for i in range(maximo):
        x0 = x + i * passo
        p.retangulo(x0, y, x0 + passo - 2, y + altura, t.frio if i < valor else None, t.frio if i < valor else t.borda, 1)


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

def desenhar_ficha(p, largura: int, altura: int, dados: dict | None, t=None) -> None:
    """
    dados: nome, conceito, classe, vida, vida_max, sanidade, sanidade_max (0 = o estilo não tem Sanidade),
    atributos [(rótulo, valor)], formato ("pontos": bolinhas de 1 a 5; "grade": seis valores com modificador;
    "barras": segmentos de 2 a 8), reputacao, atitude (como as pessoas veem o personagem), julgado, local,
    inventario (lista) e crew (lista de dicts). None = nenhuma partida em andamento.
    """
    t = t or temas.ativo()
    p.limpar()
    _moldura(p, 6, 6, largura - 6, altura - 6, t)
    x, y, util = 22, 22, largura - 44
    if not dados:
        p.texto(largura / 2, altura / 2, "nenhuma partida\nem andamento", t.fraco, 10, ancora="center")
        return

    p.texto(largura / 2, y, _encurtar(dados["nome"].upper(), 22), t.texto, 13, True, True, "n",
            familia=temas.familia_dos_titulos(t))
    y += 24
    subtitulo = " · ".join(s for s in (dados.get("classe"), dados.get("conceito")) if s)
    for linha in _quebrar(subtitulo, 32, 2):  # classe · conceito, em até duas linhas
        p.texto(largura / 2, y, linha, t.fraco, 10, serif=True, ancora="n", familia=temas.familia_da_narracao(t))
        y += 17
    if subtitulo:
        y += 3
    p.linha([(x + 20, y + 4), (largura / 2 - 8, y + 4)], t.ouro)
    _losango(p, largura / 2 - 4, y, 8, t.ouro)
    p.linha([(largura / 2 + 8, y + 4), (x + util - 20, y + 4)], t.ouro)
    y += 18

    grade = dados.get("formato") == "grade"
    recursos = [(_coracao, "PV" if grade else "Vida", dados["vida"], dados["vida_max"], t.vida)]
    if dados.get("sanidade_max"):
        recursos.append((_olho, "Sanidade", dados["sanidade"], dados["sanidade_max"], t.segundo))
    for icone, rotulo, valor, maximo, cores in recursos:
        icone(p, x, y, 16, cores[1])
        p.texto(x + 24, y + 1, rotulo, t.texto, 10, True)
        p.texto(x + util, y + 1, f"{valor}/{maximo}", t.texto, 10, True, ancora="ne")
        _barra(p, x, y + 20, util, valor, maximo, cores, t)
        y += 44

    y += 4
    atributos = dados.get("atributos", [])
    if grade:  # seis atributos em duas colunas: sigla, valor e modificador
        for i, (sigla, valor) in enumerate(atributos):
            cx = x + (i % 2) * (util / 2 + 6)
            cy = y + (i // 2) * 20
            p.texto(cx, cy, sigla, t.texto, 10, True)
            p.texto(cx + util / 2 - 10, cy, f"{valor} ({(valor - 10) // 2:+d})", t.ouro, 10, ancora="ne")
        y += 20 * ((len(atributos) + 1) // 2)
    elif dados.get("formato") == "barras":  # quatro atributos de 2 a 8, em segmentos
        for rotulo, valor in atributos:
            p.texto(x, y, rotulo, t.texto, 10)
            p.texto(x + 86, y, str(valor), t.ouro, 10, True, ancora="ne")
            _segmentos(p, x + 96, y + 3, util - 96, valor, 8, t)
            y += 20
        for implante in dados.get("implantes", []):  # o implante do papel
            p.texto(x, y + 2, "IMPLANTE", t.ouro, 8, True)
            p.texto(x + 66, y, _encurtar(implante, 24), t.texto, 10)
            y += 20
    else:  # bolinhas de 1 a 5
        for rotulo, valor in atributos:
            p.texto(x, y, rotulo, t.texto, 10)
            for i in range(5):
                cx = x + util - 5 * 16 + i * 16
                p.oval(cx, y + 2, cx + 11, y + 13, t.ouro if i < valor else None, t.ouro, 1)
            y += 20

    y += 8
    rep = dados["reputacao"]
    cor_rep = t.erro if rep < 0 else (t.frio if rep > 0 else t.texto)
    p.texto(x, y, "Reputação", t.texto, 10)
    p.texto(x + util, y, f"{rep:+d}" if rep else "0", cor_rep, 10, True, ancora="ne")
    y += 19
    # régua de -100 a +100, com o zero no meio
    meio = x + util / 2
    p.retangulo(x, y + 2, x + util, y + 6, t.borda)
    if rep:
        fim = meio + (util / 2) * max(-1.0, min(1.0, rep / 100))
        p.retangulo(min(meio, fim), y + 2, max(meio, fim), y + 6, cor_rep)
    p.linha([(meio, y - 1), (meio, y + 9)], t.fraco)
    y += 14
    if dados.get("atitude"):
        p.texto(x, y, _encurtar(f"você é {dados['atitude']}", 34), t.fraco, 9)
        y += 16
    if dados.get("julgado"):
        p.retangulo(x, y + 2, x + util, y + 22, None, t.erro, 1)
        p.texto(x + util / 2, y + 5, "J U L G A D O", t.erro, 10, True, ancora="n")
        y += 28

    y += 6
    _bussola(p, x, y, 14, t.ouro)
    p.texto(x + 22, y, "LOCAL", t.ouro, 9, True)
    y += 18
    for linha in _quebrar(dados["local"] or "—", 30, 2):
        p.texto(x, y, linha, t.texto, 10, serif=True, familia=temas.familia_da_narracao(t))
        y += 17
    y += 9

    if dados.get("crew"):
        p.texto(x, y, dados.get("titulo_do_grupo", "GRUPO"), t.ouro, 9, True)
        y += 18
        for c in dados["crew"]:
            # (numa mesa: quem está na vez em destaque; quem saiu da história, apagado)
            cor_nome = t.fraco if c.get("fim") else (t.acento if c.get("da_vez") else t.texto)
            pv = f"{c['vida']}/{c['vida_max']}"
            if c.get("sanidade_max"):
                pv += f"  San {c['sanidade']}/{c['sanidade_max']}"
            # o nome divide a linha com os números: cabe o que sobra deles (cerca de 33 caracteres na ficha)
            p.texto(x, y, _encurtar(f"{c['nome']} · {c['classe']}" if c.get("classe") else c["nome"], max(10, 31 - len(pv))),
                    cor_nome, 10, True)
            p.texto(x + util, y, pv, t.texto, 9, ancora="ne")
            _barra(p, x, y + 17, util, c["vida"], c["vida_max"], t.vida, t, altura=5)
            pares = [" ".join(par) for par in zip(*[iter(c["atributos"].split())] * 2)]
            linhas_attr = ["   ".join(pares[i:i + 3]) for i in range(0, len(pares), 3)] or [""]
            if c.get("nota") is not None:  # (numa mesa: quem joga o personagem, no lugar dos atributos)
                linhas_attr = [_encurtar(c["nota"], 34)]
            for i, linha in enumerate(linhas_attr):
                p.texto(x, y + 25 + 13 * i, linha, t.fraco, 8)
            y += 32 + 13 * len(linhas_attr)
        y += 4
    p.texto(x, y, "INVENTÁRIO", t.ouro, 9, True)
    y += 18
    itens = dados["inventario"] or ["(vazio)"]
    for n, item in enumerate(itens):
        if y > altura - 30:
            p.texto(x, y, f"… e mais {len(itens) - n}", t.fraco, 9)
            break
        _losango(p, x, y + 4, 7, t.fraco)
        p.texto(x + 14, y, _encurtar(item, 30), t.texto, 10)
        y += 18


def resumo_da_ficha(dados: dict | None) -> str:
    """A ficha numa linha (janelas estreitas, em que o painel lateral não cabe)."""
    if not dados:
        return ""
    partes = [f"{'PV' if dados.get('formato') == 'grade' else 'Vida'} {dados['vida']}/{dados['vida_max']}"]
    if dados.get("sanidade_max"):
        partes.append(f"Sanidade {dados['sanidade']}/{dados['sanidade_max']}")
    rep = dados["reputacao"]
    partes.append(f"Reputação {rep:+d}" if rep else "Reputação 0")
    partes.append(f"Local: {_encurtar(dados['local'] or '—', 28)}")
    partes.append(f"{len(dados['inventario'])} item(ns)")
    return "  ·  ".join(partes)


# ------------------------------------------------------- jornada ---

def desenhar_trilha(p, x: float, y: float, largura: float, atual: int, total: int, nome: str, t=None,
                    concluida: bool = False, compacta: bool = False) -> None:
    """
    As etapas da Jornada do Herói como uma trilha de marcos: os concluídos cheios, o atual em destaque, os
    próximos vazados. `atual` começa em 0. É o Módulo de Estrutura à vista do jogador.
    """
    t = t or temas.ativo()
    if concluida:
        atual = total
    if not compacta:
        passo = largura / max(1, total - 1)
        cy = y + 9
        p.linha([(x, cy), (x + largura, cy)], t.borda, 2)
        if atual > 0:
            p.linha([(x, cy), (x + passo * min(atual, total - 1), cy)], t.ouro, 2)
        for i in range(total):
            cx = x + i * passo
            if i < atual:
                _losango(p, cx - 5, cy - 5, 10, t.ouro)
            elif i == atual:
                _losango(p, cx - 8, cy - 8, 16, t.fundo, t.acento)
                _losango(p, cx - 4, cy - 4, 8, t.acento)
            else:
                _losango(p, cx - 5, cy - 5, 10, t.fundo, t.fraco)
        y += 24
    legenda = "história concluída" if concluida else f"etapa {min(atual + 1, total)} de {total} · {nome}"
    p.texto(x + largura, y, legenda, t.ouro if concluida else t.texto, 9, ancora="ne")
