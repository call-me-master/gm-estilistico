"""
Exporta a partida como um livro em PDF
=======================================
Capa (título do cenário, personagens, estilo, data), o prelúdio (como é o mundo), um capítulo por etapa da
Jornada do Herói e, dentro de cada capítulo, as ações dos jogadores em itálico seguidas da narração do Mestre.

Com o reportlab instalado (pip install reportlab), é ele que compõe as páginas. Sem ele, um escritor de PDF
simples, só com a biblioteca padrão (as fontes Times, que todo leitor de PDF tem, e a métrica delas abaixo),
faz o mesmo livro: na mesa de 10/10/2026 o botão falhava com "No module named 'reportlab'".
"""

from __future__ import annotations

import zlib
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from gm_estilistico.estado import EstadoDoMundo, FichaPersonagem
from gm_estilistico.preludio import preludio, titulo_do_preludio
from gm_estilistico.sistemas import NOMES_SISTEMAS

ROMANOS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
FINAIS = {
    "morto": "Aqui termina a história, com a morte de {nome}.",
    "enlouquecido": "Aqui termina a história: a mente de {nome} não resistiu.",
    "concluida": "Fim.",
}
CM = 72 / 2.54
A5 = (148 * 72 / 25.4, 210 * 72 / 25.4)  # em pontos
MARGEM = 1.8 * CM


def _seguro(texto: str) -> str:
    """As fontes padrão do PDF cobrem o Latin-1/cp1252: troca o que ficaria em branco."""
    trocas = {"→": "->", "←": "<-", "≤": "<=", "≥": ">="}
    texto = "".join(trocas.get(c, c) for c in texto)
    return texto.encode("cp1252", "replace").decode("cp1252")


def _quem(f: FichaPersonagem) -> str:
    return f.nome + (f", {f.nome_da_classe}" if f.nome_da_classe else "") + (f" ({f.conceito})" if f.conceito else "")


def montar_livro(estado: EstadoDoMundo, personagens: list[FichaPersonagem] | None = None) -> tuple[str, list[tuple]]:
    """
    O livro como uma lista de blocos, sem nada de PDF: ("espaco", cm), ("quebra",) ou (estilo, texto), com os
    estilos titulo, sub, capitulo, preludio, acao, texto e fim. Devolve (título, blocos).
    """
    f = estado.ficha
    fichas = [p for p in (personagens or []) if p is not None] or [f]
    titulo = estado.cenario.titulo if estado.cenario else "Uma história"
    com = " e ".join([", ".join(_quem(p) for p in fichas[:-1]), _quem(fichas[-1])] if len(fichas) > 1 else [_quem(f)])
    blocos: list[tuple] = [("espaco", 4), ("titulo", titulo), ("espaco", 0.6),
                           ("sub", f"Uma aventura de {NOMES_SISTEMAS.get(f.sistema, f.sistema)}"), ("espaco", 0.3),
                           ("sub", f"com {com}"), ("espaco", 3),
                           ("sub", f"narrada por Call Me Master em {datetime.now():%d/%m/%Y}")]
    if len(fichas) == 1 and f.historia:
        blocos += [("espaco", 1), ("sub", f.historia)]
    blocos.append(("quebra",))
    blocos.append(("capitulo", titulo_do_preludio(f.sistema)))
    blocos += [("preludio", p) for p in preludio(f.sistema, estado.cenario, fichas)]
    blocos.append(("quebra",))

    capitulo_atual, n_cap = None, 0
    varios = len(fichas) > 1
    for t in estado.historico_turnos:
        etapa = t.get("etapa") or "Prólogo"
        if etapa != capitulo_atual:
            capitulo_atual = etapa
            if n_cap:
                blocos.append(("espaco", 0.8))
            blocos.append(("capitulo", f"Capítulo {ROMANOS[n_cap] if n_cap < len(ROMANOS) else n_cap + 1} — {etapa}"))
            n_cap += 1
        if t["entrada"] != "(abertura)":
            quem = f"{t['nome']}: " if varios and t.get("nome") else ""
            blocos.append(("acao", f"» {quem}{t['entrada']}"))
        for paragrafo in [x for x in t["narrativa"].split("\n") if x.strip()]:
            blocos.append(("texto", paragrafo))
    fim = estado.fim_de_jogo
    if fim:
        blocos.append(("fim", FINAIS.get(fim, "Fim.").format(nome=f.nome)))
    return titulo, blocos


def exportar_historia(estado: EstadoDoMundo, caminho: str | Path,
                      personagens: list[FichaPersonagem] | None = None) -> Path:
    """Grava o livro em PDF (personagens: todos os da mesa; sem isso, o da ficha) e devolve o caminho."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    titulo, blocos = montar_livro(estado, personagens)
    try:
        import reportlab  # noqa: F401
    except ImportError:
        _pdf_simples(titulo, blocos, caminho)
    else:
        _pdf_com_reportlab(titulo, blocos, caminho)
    return caminho


# ================================================================= reportlab ===

def _pdf_com_reportlab(titulo: str, blocos: list[tuple], caminho: Path) -> None:
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

    estilos = {
        "titulo": ParagraphStyle("t", fontName="Times-Bold", fontSize=24, leading=30, alignment=TA_CENTER),
        "sub": ParagraphStyle("s", fontName="Times-Italic", fontSize=12, leading=16, alignment=TA_CENTER),
        "capitulo": ParagraphStyle("c", fontName="Times-Bold", fontSize=15, leading=20, alignment=TA_CENTER,
                                   spaceBefore=6, spaceAfter=14),
        "preludio": ParagraphStyle("p", fontName="Times-Italic", fontSize=11.5, leading=16, alignment=TA_JUSTIFY,
                                   firstLineIndent=14, spaceAfter=8),
        "acao": ParagraphStyle("a", fontName="Times-Italic", fontSize=10.5, leading=14, textColor="#6b3f24",
                               leftIndent=12, spaceBefore=8, spaceAfter=4),
        "texto": ParagraphStyle("x", fontName="Times-Roman", fontSize=11.5, leading=16, alignment=TA_JUSTIFY,
                                firstLineIndent=14, spaceAfter=6),
        "fim": ParagraphStyle("f", fontName="Times-Italic", fontSize=13, leading=18, alignment=TA_CENTER, spaceBefore=24),
    }
    elementos = []
    for bloco in blocos:
        if bloco[0] == "espaco":
            elementos.append(Spacer(1, bloco[1] * cm))
        elif bloco[0] == "quebra":
            elementos.append(PageBreak())
        else:
            elementos.append(Paragraph(escape(_seguro(bloco[1])), estilos[bloco[0]]))

    def rodape(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Times-Italic", 8)
        canvas.drawCentredString(A5[0] / 2, 1.0 * cm, _seguro(f"{titulo} — {doc.page}"))
        canvas.restoreState()

    doc = SimpleDocTemplate(str(caminho), pagesize=A5, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.8 * cm, bottomMargin=1.8 * cm, title=_seguro(titulo), author="Call Me Master")
    doc.build(elementos, onLaterPages=rodape)


# ======================================================== escritor simples ===
# Sem o reportlab: texto em Times com WinAnsiEncoding (o cp1252), quebra de linha pela largura de cada letra e
# parágrafos justificados (o operador Tw estica os espaços). É o bastante para um livro de texto corrido.

_LARGURAS = {  # Times (as 14 fontes padrão do PDF), em milésimos do corpo, para os códigos 32 a 255 do cp1252
    "Times-Roman": (
        "250 333 408 500 500 833 778 180 333 333 500 564 250 333 250 278 500 500 500 500 500 500 500 500 "
        "500 500 278 278 564 564 564 444 921 722 667 667 722 611 556 722 722 333 389 722 611 889 722 722 "
        "556 722 667 556 611 722 722 944 722 722 611 333 278 333 469 500 333 444 500 444 500 444 333 500 "
        "500 278 278 500 278 778 500 500 500 500 333 389 278 500 500 722 500 500 444 480 200 480 541 761 "
        "500 0 333 500 444 1000 500 500 333 1000 556 333 889 0 611 0 0 333 333 444 444 350 500 1000 333 "
        "980 389 333 722 0 444 722 250 333 500 500 500 500 200 500 333 760 276 500 564 333 760 333 400 "
        "564 300 300 333 500 453 250 333 300 310 500 750 750 750 444 722 722 722 722 722 722 889 667 611 "
        "611 611 611 333 333 333 333 722 722 722 722 722 722 722 564 722 722 722 722 722 722 556 500 444 "
        "444 444 444 444 444 667 444 444 444 444 444 278 278 278 278 500 500 500 500 500 500 500 564 500 "
        "500 500 500 500 500 500 500"
    ),
    "Times-Italic": (
        "250 333 420 500 500 833 778 214 333 333 500 675 250 333 250 278 500 500 500 500 500 500 500 500 "
        "500 500 333 333 675 675 675 500 920 611 611 667 722 611 611 722 722 333 444 667 556 833 667 722 "
        "611 722 611 500 556 722 611 833 611 556 556 389 278 389 422 500 333 500 500 444 500 444 278 500 "
        "500 278 278 444 278 722 500 500 500 500 389 389 278 500 444 667 444 444 389 400 275 400 541 761 "
        "500 0 333 500 556 889 500 500 333 1000 500 333 944 0 556 0 0 333 333 556 556 350 500 889 333 980 "
        "389 333 667 0 389 556 250 389 500 500 500 500 275 500 333 760 276 500 675 333 760 333 400 675 "
        "300 300 333 500 523 250 333 300 310 500 750 750 750 500 611 611 611 611 611 611 889 667 611 611 "
        "611 611 333 333 333 333 722 667 722 722 722 722 722 675 722 722 722 722 722 556 611 500 500 500 "
        "500 500 500 500 667 444 444 444 444 444 278 278 278 278 500 500 500 500 500 500 500 675 500 500 "
        "500 500 500 444 500 444"
    ),
    "Times-Bold": (
        "250 333 555 500 500 1000 833 278 333 333 500 570 250 333 250 278 500 500 500 500 500 500 500 500 "
        "500 500 333 333 570 570 570 500 930 722 667 722 722 667 611 778 778 389 500 778 667 944 722 778 "
        "611 778 722 556 667 722 722 1000 722 722 667 333 278 333 581 500 333 500 556 444 556 444 333 500 "
        "556 278 333 556 278 833 556 500 556 556 444 389 333 556 500 722 500 500 444 394 220 394 520 761 "
        "500 0 333 500 500 1000 500 500 333 1000 556 333 1000 0 667 0 0 333 333 500 500 350 500 1000 333 "
        "1000 389 333 722 0 444 722 250 333 500 500 500 500 220 500 333 747 300 500 570 333 747 333 400 "
        "570 300 300 333 556 540 250 333 300 330 500 750 750 750 500 722 722 722 722 722 722 1000 722 667 "
        "667 667 667 389 389 389 389 722 722 778 778 778 778 778 570 778 722 722 722 722 722 611 556 500 "
        "500 500 500 500 500 722 444 444 444 444 444 278 278 278 278 500 556 500 500 500 500 500 570 500 "
        "556 556 556 556 500 556 500"
    ),
}
_FONTES = {"Times-Roman": "F1", "Times-Italic": "F2", "Times-Bold": "F3"}
_LARGURA = {nome: [int(n) for n in texto.split()] for nome, texto in _LARGURAS.items()}
# estilo: (fonte, corpo, entrelinha, alinhamento, recuo da 1ª linha, recuo à esquerda, antes, depois, cor)
_ESTILOS = {
    "titulo": ("Times-Bold", 24, 30, "centro", 0, 0, 0, 0, (0, 0, 0)),
    "sub": ("Times-Italic", 12, 16, "centro", 0, 0, 0, 0, (0, 0, 0)),
    "capitulo": ("Times-Bold", 15, 20, "centro", 0, 0, 6, 14, (0, 0, 0)),
    "preludio": ("Times-Italic", 11.5, 16, "justo", 14, 0, 0, 8, (0, 0, 0)),
    "acao": ("Times-Italic", 10.5, 14, "esquerda", 0, 12, 8, 4, (0.42, 0.25, 0.14)),
    "texto": ("Times-Roman", 11.5, 16, "justo", 14, 0, 0, 6, (0, 0, 0)),
    "fim": ("Times-Italic", 13, 18, "centro", 0, 0, 24, 0, (0, 0, 0)),
}


def _largura(texto: str, fonte: str, corpo: float) -> float:
    tabela = _LARGURA[fonte]
    total = 0
    for byte in texto.encode("cp1252", "replace"):
        total += tabela[byte - 32] if byte >= 32 else 0
    return total * corpo / 1000


def _linhas(texto: str, fonte: str, corpo: float, largura: float, recuo: float) -> list[str]:
    """Quebra o parágrafo em linhas que cabem na largura (a 1ª linha com o recuo)."""
    linhas: list[str] = []
    atual = ""
    for palavra in texto.split():
        cabe = largura - (recuo if not linhas else 0)
        tentativa = f"{atual} {palavra}" if atual else palavra
        if _largura(tentativa, fonte, corpo) <= cabe:
            atual = tentativa
            continue
        if atual:
            linhas.append(atual)
            atual = ""
            cabe = largura
        while _largura(palavra, fonte, corpo) > cabe:  # palavra maior que a linha: corta
            corte = max(1, next((k for k in range(len(palavra), 0, -1)
                                 if _largura(palavra[:k], fonte, corpo) <= cabe), 1))
            linhas.append(palavra[:corte])
            palavra = palavra[corte:]
        atual = palavra
    if atual:
        linhas.append(atual)
    return linhas


def _texto_pdf(texto: str) -> str:
    """Uma string literal do PDF: os bytes do cp1252, com o que precisa de escape escapado."""
    saida = []
    for byte in texto.encode("cp1252", "replace"):
        c = chr(byte)
        if c in "()\\":
            saida.append("\\" + c)
        elif 32 <= byte < 127:
            saida.append(c)
        else:
            saida.append(f"\\{byte:03o}")
    return "(" + "".join(saida) + ")"


def _texto_de_info(texto: str) -> str:
    """Título e autor nas propriedades do arquivo: UTF-16 com marca de ordem, em hexadecimal."""
    return "<FEFF" + texto.encode("utf-16-be").hex().upper() + ">"


def _pdf_simples(titulo: str, blocos: list[tuple], caminho: Path) -> None:
    largura_pag, altura_pag = A5
    util = largura_pag - 2 * MARGEM
    paginas: list[list[str]] = [[]]
    y = altura_pag - MARGEM

    def nova_pagina() -> None:
        nonlocal y
        paginas.append([])
        y = altura_pag - MARGEM

    for bloco in blocos:
        if bloco[0] == "quebra":
            if paginas[-1]:
                nova_pagina()
            continue
        if bloco[0] == "espaco":
            y -= bloco[1] * CM
            continue
        fonte, corpo, entrelinha, alinhamento, recuo, esquerda, antes, depois, cor = _ESTILOS[bloco[0]]
        texto = _seguro(" ".join(str(bloco[1]).split()))
        linhas = _linhas(texto, fonte, corpo, util - esquerda, recuo if alinhamento != "centro" else 0)
        if paginas[-1]:
            y -= antes
        for n, linha in enumerate(linhas):
            if y - entrelinha < MARGEM:
                nova_pagina()
            y -= entrelinha
            x = MARGEM + esquerda + (recuo if n == 0 and alinhamento != "centro" else 0)
            medida = _largura(linha, fonte, corpo)
            espacamento = 0.0
            if alinhamento == "centro":
                x = (largura_pag - medida) / 2
            elif alinhamento == "justo" and n < len(linhas) - 1 and linha.count(" "):
                livre = util - esquerda - (recuo if n == 0 else 0) - medida
                espacamento = max(0.0, livre / linha.count(" "))
                if espacamento > corpo * 0.6:  # (linha curta antes de uma palavra enorme: fica à esquerda)
                    espacamento = 0.0
            r, g, b = cor
            paginas[-1].append(f"BT /{_FONTES[fonte]} {corpo:g} Tf {r:g} {g:g} {b:g} rg {espacamento:.3f} Tw "
                               f"1 0 0 1 {x:.2f} {y + (entrelinha - corpo) / 2:.2f} Tm {_texto_pdf(linha)} Tj ET")
        y -= depois
    if not paginas[-1] and len(paginas) > 1:
        paginas.pop()

    # rodapé a partir da 2ª página (como no reportlab: a capa fica limpa)
    for n, conteudo in enumerate(paginas[1:], start=2):
        rodape = _seguro(f"{titulo} — {n}")
        x = (largura_pag - _largura(rodape, "Times-Italic", 8)) / 2
        conteudo.append(f"BT /F2 8 Tf 0 0 0 rg 0 Tw 1 0 0 1 {x:.2f} {CM:.2f} Tm {_texto_pdf(rodape)} Tj ET")

    objetos: list[bytes] = []

    def objeto(corpo: bytes) -> int:
        objetos.append(corpo)
        return len(objetos)

    catalogo = objeto(b"")  # (preenchido no fim)
    raiz_das_paginas = objeto(b"")
    fontes = {apelido: objeto(f"<< /Type /Font /Subtype /Type1 /BaseFont /{nome} /Encoding /WinAnsiEncoding >>".encode())
              for nome, apelido in _FONTES.items()}
    recursos = " ".join(f"/{apelido} {num} 0 R" for apelido, num in fontes.items())
    filhos = []
    for conteudo in paginas:
        dados = zlib.compress("\n".join(conteudo).encode("latin-1"))
        fluxo = objeto(f"<< /Length {len(dados)} /Filter /FlateDecode >>\nstream\n".encode() + dados + b"\nendstream")
        filhos.append(objeto(f"<< /Type /Page /Parent {raiz_das_paginas} 0 R /MediaBox [0 0 {largura_pag:.2f} "
                             f"{altura_pag:.2f}] /Resources << /Font << {recursos} >> >> /Contents {fluxo} 0 R >>".encode()))
    objetos[raiz_das_paginas - 1] = (f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in filhos)}] "
                                     f"/Count {len(filhos)} >>").encode()
    objetos[catalogo - 1] = f"<< /Type /Catalog /Pages {raiz_das_paginas} 0 R >>".encode()
    info = objeto(f"<< /Title {_texto_de_info(titulo)} /Author {_texto_de_info('Call Me Master')} "
                  f"/Producer {_texto_de_info('GM-Estilístico (exportar_pdf.py)')} >>".encode())

    saida = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    posicoes = []
    for numero, corpo in enumerate(objetos, start=1):
        posicoes.append(len(saida))
        saida += f"{numero} 0 obj\n".encode() + corpo + b"\nendobj\n"
    inicio_xref = len(saida)
    saida += f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode()
    saida += b"".join(f"{p:010d} 00000 n \n".encode() for p in posicoes)
    saida += (f"trailer\n<< /Size {len(objetos) + 1} /Root {catalogo} 0 R /Info {info} 0 R >>\n"
              f"startxref\n{inicio_xref}\n%%EOF\n").encode()
    caminho.write_bytes(bytes(saida))
