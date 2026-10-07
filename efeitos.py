"""
Efeitos visuais da interface: a animação do dado e a tela de espera
====================================================================
- AnimacaoDado: o dado do sistema de regras do estilo (d100, d20 ou d10) girando cada vez mais devagar até
  o valor que o sistema rolou, com SUCESSO ou FALHA no fim.
- Carregando: o Mestre folheando o livro enquanto o modelo escreve, com frases que se alternam.

Os sons ficam em sons.py (efeitos, a "voz" do Mestre e o som ambiente). Tudo isto é desligado pelo Modo leve.
"""

from __future__ import annotations

import math
import random

import tema as temas
from sons import Som  # noqa: F401  (compatibilidade: efeitos.Som continua existindo)

# ------------------------------------------------------ animação do dado ---

class AnimacaoDado:
    """
    Dado desenhado num tk.Canvas pequeno (sobreposto ao log): números
    girando cada vez mais devagar até o valor rolado pelo sistema; depois
    mostra a conta e SUCESSO/FALHA. `teste` é o dict de sistemas.Teste.
    """

    TAMANHO = 190

    def __init__(self, canvas, teste: dict, som: Som | None = None, ao_terminar=None) -> None:
        self.canvas, self.teste, self.som, self.ao_terminar = canvas, teste, som, ao_terminar
        self.rng = random.Random()
        self.passo, self.angulo = 0, 0.0
        self.esperas = [40 + int(9 * i * i) for i in range(14)]  # desacelera
        if som:
            som.tocar("dado")
        self._quadro()

    def _vivo(self) -> bool:
        try:
            return bool(self.canvas.winfo_exists())
        except Exception:
            return False

    def _forma(self, cx: float, cy: float, r: float, lados: int) -> list[float]:
        pts = []
        for k in range(lados):
            a = self.angulo + 2 * math.pi * k / lados - math.pi / 2
            pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
        return pts

    def _pipa(self, cx: float, cy: float, r: float) -> list[float]:
        """Face de um dado de dez lados vista de frente (um losango alongado), girando com o dado."""
        pts = []
        for dx, dy in ((0, -r), (0.72 * r, -0.12 * r), (0, r), (-0.72 * r, -0.12 * r)):
            a = self.angulo
            pts += [cx + dx * math.cos(a) - dy * math.sin(a), cy + dx * math.sin(a) + dy * math.cos(a)]
        return pts

    def _desenhar(self, valor: int, final: bool) -> None:
        cv, t, tm = self.canvas, self.teste, temas.ativo()
        serif, mono = temas.familia_dos_titulos(tm), temas.familia("mono")
        cv.delete("all")
        s = self.TAMANHO
        cv.create_rectangle(0, 0, s, s, fill=tm.painel, outline=tm.ouro, width=2)
        cor = tm.texto
        if final:
            cor = tm.ouro if t["sucesso"] else tm.erro
        cx, cy, r = s / 2, s / 2 - 14, 52
        if t["dado"] == "d20":
            cv.create_polygon(self._forma(cx, cy, r, 6), fill=tm.painel_alto, outline=cor, width=2)
            tri = self._forma(cx, cy, r * 0.62, 3)
            cv.create_polygon(tri, fill=tm.borda, outline=cor, width=1)
            for i in range(0, 6, 2):  # arestas do icosaedro visto de frente
                hx, hy = self._forma(cx, cy, r, 6)[2 * i: 2 * i + 2]
                tx, ty = tri[(i // 2) * 2: (i // 2) * 2 + 2]
                cv.create_line(hx, hy, tx, ty, fill=cor)
        elif t["dado"] == "d10":  # um dado de dez lados
            pipa = self._pipa(cx, cy, r)
            cv.create_polygon(pipa, fill=tm.painel_alto, outline=cor, width=2)
            cv.create_line(pipa[2], pipa[3], pipa[6], pipa[7], fill=cor)  # a aresta do meio
        else:  # d100: dois dados de dez faces — dezenas à esquerda, unidades à direita
            dezenas, unidades = (valor // 10) % 10, valor % 10
            for dx, face in ((-32, f"{dezenas}0"), (32, str(unidades))):
                cv.create_polygon(self._forma(cx + dx, cy, 30, 5), fill=tm.painel_alto, outline=cor, width=2)
                cv.create_text(cx + dx, cy + 3, text=face, fill=cor, font=(serif, 15, "bold"))
        if t["dado"] in ("d20", "d10"):
            cv.create_text(cx, cy + (2 if t["dado"] == "d20" else 12), text=str(valor), fill=cor, font=(serif, 22, "bold"))
        if final:
            rotulo = "SUCESSO" if t["sucesso"] else "FALHA"
            if t.get("grau"):
                rotulo = t["grau"].upper()
            cv.create_text(cx, s - 44, text=rotulo, fill=cor, font=(mono, 12, "bold"))
            if t["dado"] in ("d20", "d10"):
                conta = f"{t['rolagem']} {'+' if t['bonus'] >= 0 else '-'} {abs(t['bonus'])} = {t['total']}  vs {t['alvo']}"
            else:
                conta = f"{t['rolagem']}  vs {t['alvo']}%"
            cv.create_text(cx, s - 24, text=f"{t['rotulo']}: {conta}", fill=tm.fraco, font=(mono, 9))
        else:
            cv.create_text(cx, s - 30, text=f"rolando {t['dado']}…", fill=tm.fraco, font=(mono, 10))

    def _quadro(self) -> None:
        if not self._vivo():
            return
        maximo = {"d20": 20, "d10": 10}.get(self.teste["dado"], 100)
        if self.passo < len(self.esperas):
            self.angulo += 0.6 / (1 + self.passo * 0.3)
            self._desenhar(self.rng.randint(1, maximo), final=False)
            espera = self.esperas[self.passo]
            self.passo += 1
            self.canvas.after(espera, self._quadro)
            return
        self.angulo = 0.0
        self._desenhar(self.teste["rolagem"], final=True)
        if self.som:
            grau = self.teste.get("grau")
            if self.teste["sucesso"]:
                self.som.tocar("critico" if grau in ("crítico", "extremo") else "sucesso")
            else:
                self.som.tocar("desastre" if grau == "desastre" else "falha")
        if self.ao_terminar:
            self.ao_terminar()


# ---------------------------------------------------- tela de carregamento ---

DICAS = [
    "O Mestre consulta seus tomos empoeirados…",
    "Os dados do destino ainda giram…",
    "Velas são acesas ao redor da mesa…",
    "Mapas antigos são desenrolados…",
    "Em algum lugar, uma porta range…",
    "O Mestre ajeita o escudo e pigarreia…",
]
DICAS_DO_ESTILO = {
    "cyberpunk": [
        "O Mestre recarrega a memória do terminal…",
        "Em algum lugar, um letreiro de néon pisca…",
        "Os dados do destino ainda giram…",
        "A chuva bate no vidro da cobertura…",
        "Um drone passa devagar, anotando rostos…",
        "O Mestre pigarreia e ajusta o visor…",
    ],
}


class Carregando:
    """
    Indicador de espera desenhado num tk.Canvas: o Mestre folheando o livro e
    frases que se alternam. É leve: o Mestre é desenhado uma vez e, a cada
    quadro, só a página que vira (1 retângulo) é trocada. No Modo leve fica
    parado. Chame .parar() ao terminar.
    """

    INTERVALO_MS = 110
    # página virando da direita para a esquerda: (coluna, linha do topo) na grade do sprite; None = pausa
    PAUSA = 3  # quadros parados entre uma virada e outra

    def __init__(self, canvas, titulo: str, animar: bool = True, cor: str = "#c9a13a") -> None:
        self.canvas, self.titulo, self.animar, self.cor = canvas, titulo, animar, cor
        self.quadro, self.ativo = 0, True
        self.dicas = DICAS_DO_ESTILO.get(temas.ativo().chave, DICAS)
        self._dica = random.Random().randrange(len(self.dicas))
        self._origem, self._escala, self._item_dica = (0, 0), 3, None
        # o canvas ainda não tem tamanho quando é criado: redesenha quando o tamanho real chega
        canvas.bind("<Configure>", lambda _e: self._desenhar(), add="+")
        self._desenhar()
        if animar:
            canvas.after(self.INTERVALO_MS, self._passo)

    def parar(self) -> None:
        self.ativo = False

    def _vivo(self) -> bool:
        try:
            return bool(self.ativo and self.canvas.winfo_exists())
        except Exception:
            return False

    def _desenhar(self) -> bool:
        """Desenho completo (só na criação e quando o tamanho muda)."""
        if not self._vivo():
            return False
        import pixelart  # import local: efeitos.py também é usado sem a janela

        cv = self.canvas
        cv.delete("all")
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 10:  # ainda sem tamanho real: usa o pedido na criação
            w, h = cv.winfo_reqwidth(), cv.winfo_reqheight()
        linhas = pixelart.NARRADOR[:-1]
        e = self._escala = 3 if h >= 150 else 2
        x0, y0 = int(w / 2 - len(linhas[0]) * e / 2), 6
        self._origem = (x0, y0)
        for x, y, larg, alt, cor in pixelart.retangulos_do_sprite(linhas, pixelart.PALETA_NARRADOR):
            cv.create_rectangle(x0 + x * e, y0 + y * e, x0 + (x + larg) * e, y0 + (y + alt) * e, fill=cor, width=0)
        base = y0 + len(linhas) * e
        tm = temas.ativo()
        cv.create_text(w / 2, base + 14, text=self.titulo, fill=tm.texto, font=(temas.familia_dos_titulos(tm), 12, "bold"),
                       width=max(120, w - 24), justify="center")
        self._item_dica = cv.create_text(w / 2, base + 36, text=self.dicas[self._dica], fill=tm.fraco,
                                         font=(temas.familia_da_narracao(tm), 10, "italic"), width=max(120, w - 24),
                                         justify="center")
        return True

    def _passo(self) -> None:
        if not (self._vivo() and self.animar):
            return
        cv, e, (x0, y0) = self.canvas, self._escala, self._origem
        cv.delete("pagina")
        import pixelart

        passo = self.quadro % (len(pixelart.LIVRO_COLUNAS) + self.PAUSA)
        if passo < len(pixelart.LIVRO_COLUNAS):
            col, topo = pixelart.LIVRO_COLUNAS[passo], pixelart.LIVRO_TOPOS[passo]
            cv.create_rectangle(x0 + col * e, y0 + topo * e, x0 + (col + 2) * e, y0 + pixelart.LIVRO_BASE * e,
                                fill="#fff6d8", outline="#9c7a4a", tags="pagina")
        self.quadro += 1
        if self.quadro % 40 == 0 and self._item_dica:  # troca a frase a cada ~4,5 s
            self._dica = (self._dica + 1) % len(self.dicas)
            cv.itemconfigure(self._item_dica, text=self.dicas[self._dica])
        cv.after(self.INTERVALO_MS, self._passo)
