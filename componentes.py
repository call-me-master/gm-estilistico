"""
Peças reutilizáveis da interface (Tkinter)
==========================================
- AreaRolavel: quadro com rolagem vertical e coluna central de largura limitada. É o que faz as
  telas de preparação caberem numa janela pequena (o conteúdo rola) e não se espalharem numa grande.
- Marcador: a marca de "escolhido" (losango ou caixa), desenhada num Canvas: não depende de a fonte
  do sistema ter os símbolos.
- EntradaComHistorico: o campo da ação do jogador, com as últimas ações nas setas para cima/baixo.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk


class AreaRolavel(tk.Frame):
    """
    `interior` é o quadro onde a tela põe os seus widgets. A barra de rolagem só aparece quando o conteúdo
    não cabe. Rótulos registrados com registrar_quebra() quebram a linha na largura disponível.
    """

    def __init__(self, pai, cor: str, largura_max: int = 1120, margem: int = 24) -> None:
        super().__init__(pai, bg=cor)
        self.largura_max, self.margem = largura_max, margem
        self.largura_util = largura_max
        self._quebras: list[tuple[tk.Widget, int]] = []
        self._ao_mudar_largura: list = []
        self._barra_visivel = False
        self.barra = ttk.Scrollbar(self, orient="vertical", style="Escura.Vertical.TScrollbar")
        self.canvas = tk.Canvas(self, bg=cor, highlightthickness=0, yscrollcommand=self.barra.set)
        self.barra.configure(command=self.canvas.yview)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.interior = tk.Frame(self.canvas, bg=cor)
        self._janela = self.canvas.create_window(0, 0, window=self.interior, anchor="nw")
        self.interior.bind("<Configure>", self._ajustar)
        self.canvas.bind("<Configure>", self._ajustar)
        # a roda do mouse rola esta área enquanto ela existir (só há uma tela de preparação por vez)
        self.canvas.bind_all("<MouseWheel>", self._roda, add="+")
        self.canvas.bind_all("<Button-4>", self._roda, add="+")
        self.canvas.bind_all("<Button-5>", self._roda, add="+")
        self.bind("<Destroy>", self._ao_destruir)

    def registrar_quebra(self, rotulo: tk.Widget, desconto: int = 0) -> None:
        """O rótulo passa a quebrar a linha em (largura útil - desconto) pixels."""
        if len(self._quebras) > 60:  # (telas que se redesenham, como a da mesa: os rótulos antigos saem da lista)
            self._quebras = [(r, d) for r, d in self._quebras if self._existe(r)]
        self._quebras.append((rotulo, desconto))
        rotulo.configure(wraplength=max(120, self.largura_util - desconto))

    @staticmethod
    def _existe(widget: tk.Widget) -> bool:
        try:
            return bool(widget.winfo_exists())
        except tk.TclError:
            return False

    def ao_mudar_largura(self, funcao) -> None:
        """funcao(largura_util) é chamada quando a largura da coluna muda (para reorganizar a tela)."""
        self._ao_mudar_largura.append(funcao)
        funcao(self.largura_util)

    def _ajustar(self, _evento=None) -> None:
        try:
            largura, altura = self.canvas.winfo_width(), self.canvas.winfo_height()
        except tk.TclError:
            return
        if largura < 20:
            return
        util = max(200, min(self.largura_max, largura - 2 * self.margem))
        self.canvas.itemconfigure(self._janela, width=util)
        self.canvas.coords(self._janela, max(self.margem, (largura - util) // 2), 0)
        conteudo = self.interior.winfo_reqheight()
        self.canvas.configure(scrollregion=(0, 0, largura, max(conteudo, altura)))
        precisa = conteudo > altura + 2
        if precisa != self._barra_visivel:
            self._barra_visivel = precisa
            if precisa:
                self.barra.pack(side="right", fill="y", before=self.canvas)
            else:
                self.barra.pack_forget()
                self.canvas.yview_moveto(0)
        if util != self.largura_util:
            self.largura_util = util
            for rotulo, desconto in self._quebras:
                try:
                    rotulo.configure(wraplength=max(120, util - desconto))
                except tk.TclError:
                    pass
            for funcao in self._ao_mudar_largura:
                try:
                    funcao(util)
                except tk.TclError:
                    pass

    def _roda(self, evento) -> None:
        if not self._barra_visivel:
            return
        try:
            if evento.num == 4 or getattr(evento, "delta", 0) > 0:
                self.canvas.yview_scroll(-3, "units")
            elif evento.num == 5 or getattr(evento, "delta", 0) < 0:
                self.canvas.yview_scroll(3, "units")
        except tk.TclError:
            pass

    def _ao_destruir(self, evento) -> None:
        if evento.widget is not self:
            return
        for sequencia in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            try:
                self.canvas.unbind_all(sequencia)
            except tk.TclError:
                pass


class Marcador(tk.Canvas):
    """Marca de seleção: 'losango' (uma escolha entre várias) ou 'caixa' (liga e desliga)."""

    TAMANHO = 16

    def __init__(self, pai, forma: str = "losango", **kw) -> None:
        super().__init__(pai, width=self.TAMANHO, height=self.TAMANHO, highlightthickness=0, bg=pai.cget("bg"), **kw)
        self.forma = forma

    def desenhar(self, marcado: bool, cor: str, cor_vazia: str) -> None:
        self.delete("all")
        t = self.TAMANHO
        if self.forma == "caixa":
            self.create_rectangle(2, 2, t - 2, t - 2, outline=cor if marcado else cor_vazia, width=1)
            if marcado:
                self.create_line(4, 8, 7, 11, 12, 4, fill=cor, width=2)
        else:
            self.create_polygon(t / 2, 1, t - 1, t / 2, t / 2, t - 1, 1, t / 2, outline=cor if marcado else cor_vazia,
                                fill="", width=1)
            if marcado:
                self.create_polygon(t / 2, 4, t - 4, t / 2, t / 2, t - 4, 4, t / 2, fill=cor, outline="")


class EntradaComHistorico(tk.Entry):
    """Campo de uma linha que lembra o que já foi enviado (setas para cima e para baixo)."""

    MAXIMO = 50

    def __init__(self, pai, **kw) -> None:
        super().__init__(pai, **kw)
        self.historico: list[str] = []
        self._posicao = 0
        self._rascunho = ""
        self.bind("<Up>", self._anterior)
        self.bind("<Down>", self._seguinte)

    def lembrar(self, texto: str) -> None:
        if texto and (not self.historico or self.historico[-1] != texto):
            self.historico.append(texto)
            del self.historico[:-self.MAXIMO]
        self._posicao = len(self.historico)

    def _mostrar(self, texto: str) -> None:
        self.delete(0, "end")
        self.insert(0, texto)
        self.icursor("end")

    def _anterior(self, _evento=None) -> str:
        if self.historico and self._posicao > 0:
            if self._posicao == len(self.historico):
                self._rascunho = self.get()
            self._posicao -= 1
            self._mostrar(self.historico[self._posicao])
        return "break"

    def _seguinte(self, _evento=None) -> str:
        if self._posicao < len(self.historico):
            self._posicao += 1
            self._mostrar(self.historico[self._posicao] if self._posicao < len(self.historico) else self._rascunho)
        return "break"
