"""
Efeitos da interface: sons sintetizados, animação do dado e "voz" do Mestre
===========================================================================
Nada de arquivos de áudio externos: os sons são gerados em código (ondas
somadas com envelope) e gravados como WAV numa pasta temporária. No
Windows tocam com winsound (biblioteca padrão); em outros sistemas os sons
ficam desligados sem erro.

A "voz" do Mestre é a técnica dos jogos de texto clássicos: enquanto a
narração aparece letra a letra, cada sílaba toca um "blip" curto com o
timbre de uma vogal (formantes) e a altura variando um pouco — soa como
alguém falando, sem precisar de síntese de fala.

Tudo isto é desligado pelo Modo leve.
"""

from __future__ import annotations

import math
import random
import struct
import tempfile
import wave
from pathlib import Path

import tema as temas

TAXA = 22050

# ------------------------------------------------------------- síntese ---


def _envelope(i: int, n: int, ataque: float = 0.08, soltura: float = 0.5) -> float:
    a, r = max(1, int(n * ataque)), max(1, int(n * soltura))
    if i < a:
        return i / a
    if i > n - r:
        return max(0.0, (n - i) / r)
    return 1.0


def _sintetizar_silaba(f0: float, formantes: tuple[float, float], duracao: float, volume: float = 0.35) -> list[float]:
    """Voz "de boneco": harmônicos de f0 reforçados perto dos formantes da vogal."""
    n = int(TAXA * duracao)
    amostras = []
    harmonicos = [(k, sum(math.exp(-((k * f0 - f) / 260.0) ** 2) for f in formantes) + 0.15 / k)
                  for k in range(1, int(3000 / f0))]
    soma = sum(p for _, p in harmonicos) or 1.0
    for i in range(n):
        t = i / TAXA
        v = sum(p * math.sin(2 * math.pi * k * f0 * t) for k, p in harmonicos) / soma
        amostras.append(volume * _envelope(i, n) * v)
    return amostras


def _sintetizar_dado(duracao: float = 0.75, seed: int = 4) -> list[float]:
    """Chocalho: estalos curtos de ruído, cada vez mais espaçados (o dado parando)."""
    rng = random.Random(seed)
    n = int(TAXA * duracao)
    amostras = [0.0] * n
    t, passo = 0.0, 0.03
    while t < duracao - 0.03:
        ini, tam = int(t * TAXA), int(0.012 * TAXA)
        for i in range(tam):
            if ini + i < n:
                amostras[ini + i] += 0.5 * (1 - i / tam) * rng.uniform(-1, 1)
        t += passo
        passo *= 1.18
    return amostras


def _sintetizar_acorde(notas: list[float], duracao: float, volume: float = 0.3) -> list[float]:
    n = int(TAXA * duracao)
    passo = n // len(notas)
    amostras = [0.0] * n
    for j, f in enumerate(notas):
        for i in range(j * passo, n):
            amostras[i] += volume / len(notas) * _envelope(i - j * passo, n - j * passo, 0.02, 0.7) * (
                math.sin(2 * math.pi * f * i / TAXA) + 0.3 * math.sin(4 * math.pi * f * i / TAXA))
    return amostras


def _gravar_wav(caminho: Path, amostras: list[float]) -> None:
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TAXA)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, a)) * 32000)) for a in amostras))


# Vogais (formantes F1, F2 aproximados) e altura da voz de cada estilo.
_VOGAIS = {"a": (750, 1250), "e": (500, 1800), "o": (500, 900), "u": (350, 800)}
_VOZES = {"terror": 95.0, "fantasia": 125.0, "geral": 110.0}


class Som:
    """Gera os WAVs uma vez e toca de forma assíncrona (Windows)."""

    def __init__(self) -> None:
        self.ligado = True
        self._pasta = Path(tempfile.mkdtemp(prefix="gm_sons_"))
        self._arquivos: dict[str, list[Path]] = {}
        self._rng = random.Random()
        try:
            import winsound  # só existe no Windows

            self._winsound = winsound
        except ImportError:
            self._winsound = None

    @property
    def disponivel(self) -> bool:
        return self._winsound is not None

    def _preparar(self, nome: str) -> list[Path]:
        if nome in self._arquivos:
            return self._arquivos[nome]
        caminhos = []
        if nome.startswith("voz_"):
            f0 = _VOZES.get(nome[4:], 110.0)
            for i, (vogal, formantes) in enumerate(_VOGAIS.items()):
                for j, fator in enumerate((0.92, 1.0, 1.1)):
                    c = self._pasta / f"{nome}_{vogal}{j}.wav"
                    _gravar_wav(c, _sintetizar_silaba(f0 * fator, formantes, 0.07))
                    caminhos.append(c)
        elif nome == "dado":
            c = self._pasta / "dado.wav"
            _gravar_wav(c, _sintetizar_dado())
            caminhos.append(c)
        elif nome == "sucesso":
            c = self._pasta / "sucesso.wav"
            _gravar_wav(c, _sintetizar_acorde([523.3, 659.3, 784.0], 0.5))
            caminhos.append(c)
        elif nome == "falha":
            c = self._pasta / "falha.wav"
            _gravar_wav(c, _sintetizar_acorde([311.1, 233.1], 0.55))
            caminhos.append(c)
        self._arquivos[nome] = caminhos
        return caminhos

    def tocar(self, nome: str) -> None:
        if not (self.ligado and self._winsound):
            return
        try:
            arquivos = self._preparar(nome)
            if not arquivos:
                return  # som que este gerador não conhece: silêncio, sem desligar os outros
            arquivo = self._rng.choice(arquivos)
            ws = self._winsound
            ws.PlaySound(str(arquivo), ws.SND_FILENAME | ws.SND_ASYNC | ws.SND_NODEFAULT)
        except Exception:
            self.ligado = False  # placa de som indisponível: segue em silêncio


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
            self.som.tocar("sucesso" if self.teste["sucesso"] else "falha")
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
