"""
Saída de texto dos scripts em UTF-8
===================================
No Windows, quando a saída de um script vai para um arquivo ou para outro programa (um "pipe"), o Python
escreve na página de código do sistema (cp1252), que não tem caracteres como "→". O print levanta
UnicodeEncodeError e o script morre. No terminal isso não acontece (lá o Python escreve em Unicode), por
isso o defeito só aparece quando a saída é capturada.

Caso real (08/10/2026, Windows, Python 3.12): no teste da Rodada 13 com o modelo de teste, o avaliar.py
morreu no primeiro roteiro ao imprimir "→", e a rodada contou o modelo como ausente. Cada script chama
saida_em_utf8() ao começar; quem lê a saída capturada a lê em UTF-8.
"""

from __future__ import annotations

import sys


def saida_em_utf8() -> None:
    """Põe a saída e os erros em UTF-8 (o que não couber vira '?'). No terminal, não muda nada visível."""
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass  # sem console (pythonw) ou um fluxo trocado por outro: fica como está
