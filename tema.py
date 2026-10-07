"""
Temas visuais da interface (um por estilo de história) e escolha das fontes
===========================================================================
Cada estilo tem a sua paleta: o Terror Cósmico é madeira queimada e sangue
seco; a Espada e Feitiçaria, o roxo e o laranja do pôr do sol; o Cyberpunk,
asfalto molhado com néon rosa e ciano. A tela muda de cor quando o jogador
escolhe o estilo, e a ficha, o dado e a faixa da cena usam as mesmas cores.

Só dados e funções puras (nada de Tk aqui): os módulos que desenham
(desenhos.py, efeitos.py, pixelart.py) leem o tema ativo na hora de desenhar,
e os testes conferem as paletas sem abrir janela.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Tema:
    chave: str
    fundo: str  # fundo da janela
    painel: str  # barras, cartões e campos de texto
    painel_alto: str  # cartão sob o cursor ou selecionado
    borda: str  # linhas discretas
    texto: str
    fraco: str  # texto secundário
    destaque: str  # a cor do estilo, como FUNDO: botão principal, cartão escolhido
    sobre_destaque: str  # texto escrito em cima da cor de destaque
    acento: str  # a cor do estilo, como TEXTO sobre o fundo (a fala do jogador, os títulos): mais clara
    frio: str  # segunda cor: avisos do sistema, estado
    ouro: str  # molduras, títulos da ficha, dados
    erro: str
    vida: tuple[str, str]  # (base, brilho) da barra de Vida
    segundo: tuple[str, str]  # (base, brilho) da barra de Sanidade
    ceu: str  # fundo das telas com cena
    narracao: str = "serif"  # família da narração: "serif" (terror, fantasia) ou "sans" (cyberpunk)
    titulos: str = "serif"  # família dos títulos: "serif" ou "mono"


TEMAS: dict[str, Tema] = {
    "terror": Tema(
        "terror", fundo="#181310", painel="#221b17", painel_alto="#2e241e", borda="#3a302a", texto="#e9dcc3",
        fraco="#9c8f78", destaque="#8c3b34", sobre_destaque="#f6ead4", acento="#d07a6c", frio="#6f9a82", ouro="#a8864f",
        erro="#c96b5a", vida=("#8c3b34", "#b0463c"), segundo=("#4f6a5c", "#6f9a82"), ceu="#07080f"),
    "fantasia": Tema(
        "fantasia", fundo="#1a1522", painel="#251d30", painel_alto="#322742", borda="#43365a", texto="#f1e4c8",
        fraco="#a99bb3", destaque="#c8782e", sobre_destaque="#1d1206", acento="#e89a4a", frio="#8fb26a", ouro="#d9a93a",
        erro="#e0705a", vida=("#a8382e", "#d9584a"), segundo=("#4f6a5c", "#6f9a82"), ceu="#1f1636"),
    "cyberpunk": Tema(
        "cyberpunk", fundo="#0a0b14", painel="#131627", painel_alto="#1d2242", borda="#2a3158", texto="#d9e4f5",
        fraco="#7f8ab0", destaque="#ff3ea5", sobre_destaque="#16040d", acento="#ff5fb4", frio="#3ef0ff", ouro="#3ef0ff",
        erro="#ff6b6b", vida=("#b0235a", "#ff3ea5"), segundo=("#1c7f8c", "#3ef0ff"), ceu="#07060f",
        narracao="sans", titulos="mono"),
}
# antes de escolher o estilo: a paleta do Terror (a de sempre), com o roxo e o dourado do narrador
TEMAS["geral"] = Tema(
    "geral", fundo="#16131c", painel="#201b29", painel_alto="#2c2538", borda="#3b3348", texto="#e9dcc3",
    fraco="#9a8fa3", destaque="#6a4fb0", sobre_destaque="#f3ecff", acento="#a892ec", frio="#6f9a82", ouro="#d9a93a",
    erro="#c96b5a", vida=("#8c3b34", "#b0463c"), segundo=("#4f6a5c", "#6f9a82"), ceu="#0b0a12")

_ativo = TEMAS["geral"]


def tema_de(estilo: str | None) -> Tema:
    return TEMAS.get(estilo or "geral", TEMAS["geral"])


def ativo() -> Tema:
    """O tema em uso (quem desenha num Canvas lê isto na hora de desenhar)."""
    return _ativo


def ativar(estilo: str | None) -> Tema:
    global _ativo
    _ativo = tema_de(estilo)
    return _ativo


# ------------------------------------------------------------------ fontes ---
# O jogo não traz arquivos de fonte: usa a primeira família da lista que o sistema tiver.
CANDIDATAS = {
    "serif": ("Georgia", "Cambria", "Palatino Linotype", "DejaVu Serif", "Liberation Serif", "Times New Roman", "times"),
    "sans": ("Segoe UI", "Verdana", "Tahoma", "DejaVu Sans", "Liberation Sans", "Helvetica", "Arial", "helvetica"),
    "mono": ("Consolas", "Cascadia Mono", "Lucida Console", "DejaVu Sans Mono", "Liberation Mono", "Courier New", "courier"),
}
_familias = {"serif": "Georgia", "sans": "Segoe UI", "mono": "Consolas"}


def escolher_familias(disponiveis) -> dict[str, str]:
    """
    Decide as três famílias a partir das que o sistema oferece (tkinter.font.families()).
    GM_FONTE força uma família só para tudo (usada nas capturas de tela de teste, num servidor sem fontes).
    """
    forcada = os.environ.get("GM_FONTE", "").strip()
    nomes = {str(f).casefold(): str(f) for f in disponiveis}
    for papel, candidatas in CANDIDATAS.items():
        if forcada:
            _familias[papel] = forcada
            continue
        _familias[papel] = next((nomes[c.casefold()] for c in candidatas if c.casefold() in nomes), candidatas[-1])
    return dict(_familias)


def familia(papel: str) -> str:
    """Família em uso para "serif", "sans" ou "mono"."""
    return _familias.get(papel, _familias["sans"])


def familia_da_narracao(tema: Tema | None = None) -> str:
    return familia((tema or _ativo).narracao)


def familia_dos_titulos(tema: Tema | None = None) -> str:
    return familia((tema or _ativo).titulos)


# ---------------------------------------------------------------- contraste ---

def _luminancia(cor: str) -> float:
    r, g, b = (int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5))

    def canal(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b)


def contraste(a: str, b: str) -> float:
    """Razão de contraste da WCAG entre duas cores (1 = iguais; 21 = preto no branco)."""
    la, lb = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def misturar(a: str, b: str, quanto: float) -> str:
    """Cor entre `a` e `b` (quanto = 0 dá `a`; 1 dá `b`)."""
    ca, cb = (int(a[i:i + 2], 16) for i in (1, 3, 5)), (int(b[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(x + (y - x) * quanto):02x}" for x, y in zip(ca, cb))
