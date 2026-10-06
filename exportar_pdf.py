"""
Exporta a partida como um livro em PDF
=======================================
Capa (título do cenário, personagem, estilo, data), um capítulo por etapa da
Jornada do Herói e, dentro de cada capítulo, as ações do jogador em itálico
seguidas da narração do Mestre. Usa o reportlab (pip install reportlab).
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from gm_estilistico.estado import EstadoDoMundo
from gm_estilistico.sistemas import NOMES_SISTEMAS

ROMANOS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
FINAIS = {
    "morto": "Aqui termina a história, com a morte de {nome}.",
    "enlouquecido": "Aqui termina a história: a mente de {nome} não resistiu.",
    "concluida": "Fim.",
}


def _seguro(texto: str) -> str:
    """As fontes padrão do PDF cobrem o Latin-1/cp1252: troca o que ficaria em branco."""
    trocas = {"→": "->", "←": "<-", "≤": "<=", "≥": ">="}
    texto = "".join(trocas.get(c, c) for c in texto)
    return texto.encode("cp1252", "replace").decode("cp1252")


def exportar_historia(estado: EstadoDoMundo, caminho: str | Path) -> Path:
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
    from reportlab.lib.pagesizes import A5
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    estilos = {
        "titulo": ParagraphStyle("t", fontName="Times-Bold", fontSize=24, leading=30, alignment=TA_CENTER),
        "sub": ParagraphStyle("s", fontName="Times-Italic", fontSize=12, leading=16, alignment=TA_CENTER),
        "capitulo": ParagraphStyle("c", fontName="Times-Bold", fontSize=15, leading=20, alignment=TA_CENTER,
                                   spaceBefore=6, spaceAfter=14),
        "acao": ParagraphStyle("a", fontName="Times-Italic", fontSize=10.5, leading=14, textColor="#6b3f24",
                               leftIndent=12, spaceBefore=8, spaceAfter=4),
        "texto": ParagraphStyle("x", fontName="Times-Roman", fontSize=11.5, leading=16, alignment=TA_JUSTIFY,
                                firstLineIndent=14, spaceAfter=6),
        "fim": ParagraphStyle("f", fontName="Times-Italic", fontSize=13, leading=18, alignment=TA_CENTER, spaceBefore=24),
    }

    def p(texto: str, estilo: str) -> Paragraph:
        return Paragraph(escape(_seguro(texto)), estilos[estilo])

    f = estado.ficha
    titulo = estado.cenario.titulo if estado.cenario else "Uma história"
    quem = f.nome + (f", {f.nome_da_classe}" if f.nome_da_classe else "") + (f" ({f.conceito})" if f.conceito else "")
    elementos = [Spacer(1, 4 * cm), p(titulo, "titulo"), Spacer(1, 0.6 * cm),
                 p(f"Uma aventura de {NOMES_SISTEMAS.get(f.sistema, f.sistema)}", "sub"), Spacer(1, 0.3 * cm),
                 p(f"com {quem}", "sub"), Spacer(1, 3 * cm),
                 p(f"narrada por Call Me Master em {datetime.now():%d/%m/%Y}", "sub")]
    if f.historia:
        elementos += [Spacer(1, 1 * cm), p(f.historia, "sub")]
    elementos.append(PageBreak())

    capitulo_atual, n_cap = None, 0
    for t in estado.historico_turnos:
        etapa = t.get("etapa") or "Prólogo"
        if etapa != capitulo_atual:
            capitulo_atual = etapa
            if n_cap:
                elementos.append(Spacer(1, 0.8 * cm))
            elementos.append(p(f"Capítulo {ROMANOS[n_cap] if n_cap < len(ROMANOS) else n_cap + 1} — {etapa}", "capitulo"))
            n_cap += 1
        if t["entrada"] != "(abertura)":
            elementos.append(p(f"» {t['entrada']}", "acao"))
        for paragrafo in [x for x in t["narrativa"].split("\n") if x.strip()]:
            elementos.append(p(paragrafo, "texto"))
    fim = estado.fim_de_jogo
    if fim:
        elementos.append(p(FINAIS.get(fim, "Fim.").format(nome=f.nome), "fim"))

    def rodape(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Times-Italic", 8)
        canvas.drawCentredString(A5[0] / 2, 1.0 * cm, _seguro(f"{titulo} — {doc.page}"))
        canvas.restoreState()

    doc = SimpleDocTemplate(str(caminho), pagesize=A5, leftMargin=1.8 * cm, rightMargin=1.8 * cm,
                            topMargin=1.8 * cm, bottomMargin=1.8 * cm, title=_seguro(titulo), author="Call Me Master")
    doc.build(elementos, onLaterPages=rodape)
    return caminho
