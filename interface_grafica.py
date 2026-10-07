"""
Interface gráfica do protótipo GM-Estilístico (Tkinter).
==========================================================
Uma única janela, com telas que se substituem (sem janelas modais —
elas impediam a janela de voltar depois de minimizada):

    Configuração da IA -> Modelo -> Estilo -> Personagem -> Cenário -> Jogo

- Configuração da IA: detecta a máquina (GPU/RAM), classifica em
  Baixo/Médio/Alto/Muito alto, instala o Ollama se faltar e baixa o
  modelo indicado, com barra de progresso. Aparece sozinha quando não há
  Ollama ou modelo; também em Opções ou com --configurar.
- Modelo: escolha entre os modelos baixados, com dados da avaliação.
- Estilo: Terror Cósmico, Espada e Feitiçaria ou Cyberpunk. A janela
  inteira muda de cor com o estilo (tema.py).
- Personagem: criação livre (nome, classe ou papel, atributos, itens).
- Cenário: 3 opções geradas pelo modelo, até 2 novas rolagens.
- Jogo: a faixa da cena (lugar e etapa da Jornada do Herói), a narrativa
  e a ficha.

A janela se adapta ao tamanho: as telas de preparação rolam quando não
cabem; no jogo, a ficha vira um resumo de uma linha em janelas estreitas
e a faixa da cena some em janelas baixas.

Uso:
    python interface_grafica.py                               # fluxo completo
    python interface_grafica.py --configurar                   # abre direto a configuração da IA
    python interface_grafica.py --modelo-ollama llama3:latest    # pula a escolha de modelo
    python interface_grafica.py --servidor-ia http://192.168.0.10:11434   # usa a IA de outro PC
    python interface_grafica.py --partida-rapida --estilo cyberpunk       # personagem aleatório
    python interface_grafica.py --backend mock                 # offline, sem LLM

Chamadas lentas (modelo, instalação) rodam em threads; o Tkinter não é
thread-safe, então as threads só postam funções numa fila que a janela
executa a cada 50 ms.
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk

import desenhos
import efeitos
import pixelart
import sons
import tema as temas
from apresentacao import (
    MENSAGENS_FIM,
    dados_da_ficha,
    linhas_do_sistema,
    mudancas_do_turno,
    situacao_da_jornada,
)
from componentes import AreaRolavel, EntradaComHistorico, Marcador
from gm_estilistico import instalador
from gm_estilistico import personagem as pers
from gm_estilistico import selecao_modelo as sel
from gm_estilistico.agente import AGENTE_PADRAO, AGENTES, criar_agente
from gm_estilistico.cenarios import EscolhaDeCenario
from gm_estilistico.controle import LoopDeJogo
from gm_estilistico.estado import (
    TAMANHO_MAX_HISTORIA,
    Cenario,
    EstadoDoMundo,
    FichaPersonagem,
)
from gm_estilistico.geracao import (
    MODELOS_ONLINE,
    BackendClaude,
    BackendComCota,
    BackendMock,
    BackendOllama,
    BackendOpenAI,
    ErroDeBackend,
)
from gm_estilistico.narrativa import GrafoDaJornada
from gm_estilistico.sistemas import DESCRICOES_SISTEMAS, NOMES_SISTEMAS, TERROR, Teste

# Abaixo do padrão do Ollama (0,8): texto mais previsível, com menos erros de conjugação.
TEMPERATURA_DO_JOGO = 0.5
# Sessão online (PCs sem GPU): cota estimada por sessão e descanso do Mestre.
COTA_ONLINE_TOKENS = 60_000
HORAS_DE_DESCANSO = 6

NOME_DO_JOGO = "Call Me Master"  # nome de exibição; no TCC, o protótipo é o GM-Estilístico
# a pasta continua "GM-Estilistico" para não perder as partidas já salvas
PASTA_PARTIDAS = Path.home() / "GM-Estilistico" / "partidas"
ARQUIVO_CONFIG = Path.home() / "GM-Estilistico" / "config.json"  # preferências (Modo leve, som, texto)

TAMANHOS_DE_FONTE = {"serif": 12, "serif_negrito": 12, "titulo": 16, "capa": 34, "mono": 10, "mono_negrito": 10,
                     "pequena": 9}
ESCALAS_DE_TEXTO = (0.85, 1.0, 1.15, 1.3, 1.5)


def ler_config() -> dict:
    try:
        return json.loads(ARQUIVO_CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def gravar_config(config: dict) -> None:
    try:
        ARQUIVO_CONFIG.parent.mkdir(parents=True, exist_ok=True)
        ARQUIVO_CONFIG.write_text(json.dumps(config, indent=2), encoding="utf-8")
    except OSError:
        pass  # sem permissão de escrita: a preferência vale só nesta sessão


class AppGM:
    LARGURA_MIN_DA_FICHA = 980  # janela mais estreita que isto: a ficha vira um resumo de uma linha
    ALTURA_MIN_DA_FAIXA = 620  # janela mais baixa que isto: a faixa da cena some
    ALTURA_DA_FAIXA = 112
    LARGURA_DE_LEITURA = 980  # em telas largas, o texto fica numa coluna central (linhas legíveis)
    VELOCIDADE_DIGITACAO = 3  # caracteres a cada 22 ms (~135 por segundo)

    def __init__(self, root: tk.Tk, args: argparse.Namespace) -> None:
        self.root = root
        self.args = args
        self.fila: queue.Queue = queue.Queue()
        self.pendentes = 0

        self.servidor = args.servidor_ia or instalador.HOST_PADRAO
        self.remoto = bool(args.servidor_ia)
        self.gpu = None
        self.nivel = sel.classificar_maquina(None)
        self.gerador = None
        self.nome_backend = "—"
        self.divisao_gpu = ""
        self.loop: LoopDeJogo | None = None
        self.partida_ativa = False
        self.sistema = getattr(args, "estilo", None) or TERROR  # estilo da história em preparação
        self._estilo_escolhido: str | None = getattr(args, "estilo", None)  # None = ainda na tela de título
        self.ultimo_tempo: float | None = None
        self.tela_atual: tk.Frame | None = None
        self.area: AreaRolavel | None = None  # a área com rolagem da tela de preparação atual
        self.na_tela_jogo = False
        self.chave_api = os.environ.get("ANTHROPIC_API_KEY", "")  # só em memória, nunca salva
        # Modo leve: sem animações, sem efeito de digitação e sem sons (PCs mais fracos).
        # Fica só o essencial: o modelo, as regras e o texto.
        self.config = ler_config()
        self.leve = bool(getattr(args, "leve", False) or self.config.get("modo_leve", False))
        self.detalhes = bool(self.config.get("detalhes", True))  # mostra o que a camada de regras fez no turno
        self.escala = float(self.config.get("escala_do_texto", 1.0))
        if self.escala not in ESCALAS_DE_TEXTO:
            self.escala = 1.0
        self.som = sons.Som()
        self.som.ligado = bool(self.config.get("som", True))
        self.som.ambiente_ligado = bool(self.config.get("ambiente", True))
        if self.config.get("volume") in range(len(sons.VOLUMES)):
            self.som.nivel = self.config["volume"]
        self._fila_escrita: list[tuple[object, str, bool]] = []
        self._digitando = None  # [texto, posição, tag] da narração sendo "falada"
        self._dado_canvas = None
        self._animacao_inicio = None
        self._pintados: list[tuple[tk.Widget, dict]] = []  # widgets que ficam e mudam de cor com o tema
        self._botoes_fixos: list[tk.Button] = []
        self._painel_opcoes: tk.Frame | None = None
        self._ficha_flutuante = False
        self._esperando = False
        self._reorganizacao = None
        self._ficha_desenhada = None
        self._faixa_desenhada = None

        self.t = temas.ativar(self._estilo_escolhido)
        temas.escolher_familias(tkfont.families(root))
        self.f = {nome: tkfont.Font(root=root) for nome in TAMANHOS_DE_FONTE}
        self._atualizar_fontes()

        root.title(NOME_DO_JOGO)
        try:
            self._icone = pixelart.icone_tk(tk)  # guardado: o Tk perde a imagem sem referência
            root.iconphoto(True, self._icone)
        except tk.TclError:
            pass  # sem ícone, o jogo abre do mesmo jeito
        root.configure(bg=self.t.fundo)
        root.geometry("1180x720")
        root.minsize(760, 480)
        try:
            root.state("zoomed")  # abre maximizado (Windows)
        except tk.TclError:
            pass
        # barra de rolagem escura (a nativa do Windows é branca e não aceita cores)
        self.estilo_ttk = ttk.Style(root)
        try:
            self.estilo_ttk.theme_use("clam")
        except tk.TclError:
            pass
        self._vestir_barras()

        # --- topo: botões empacotados primeiro (direita) para nunca sumirem
        self.topo = self._pintar(tk.Frame(root), bg="painel")
        self.topo.pack(fill="x", side="top")
        self.b: dict[str, tk.Button] = {}
        for chave, texto, comando in (("opcoes", "Opções", self.alternar_opcoes),
                                      ("carregar", "Carregar", self.abrir_carregar),
                                      ("salvar", "Salvar", self.salvar_partida),
                                      ("nova", "Nova partida", self.nova_partida)):
            b = self._botao(self.topo, texto, comando, fixo=True)
            b.pack(side="right", padx=(0, 6), pady=5)
            self.b[chave] = b
        self.status = self._pintar(tk.Label(self.topo, text="", font=self.f["mono"], anchor="w", padx=12, pady=7),
                                   bg="painel", fg="fraco")
        self.status.pack(side="left", fill="x", expand=True)
        self.linha_do_topo = self._pintar(tk.Frame(root, height=1), bg="borda")
        self.linha_do_topo.pack(fill="x", side="top")

        self.area_central = self._pintar(tk.Frame(root), bg="fundo")
        self.area_central.pack(fill="both", expand=True)
        self._montar_tela_jogo()
        self._atualizar()
        root.bind("<Configure>", self._ao_redimensionar_janela, add="+")
        root.bind("<F11>", lambda _e: self.alternar_tela_cheia())
        root.bind("<Escape>", self._ao_esc)
        root.bind("<Control-s>", lambda _e: self.salvar_partida())
        for tecla, passo in (("<Control-plus>", 1), ("<Control-equal>", 1), ("<Control-KP_Add>", 1),
                             ("<Control-minus>", -1), ("<Control-KP_Subtract>", -1)):
            root.bind(tecla, lambda _e, p=passo: self.mudar_tamanho_do_texto(p))
        root.bind("<Button-1>", self._clique_fora_das_opcoes, add="+")
        root.protocol("WM_DELETE_WINDOW", self.fechar)
        if not self.leve:  # gera de antemão os sons mais usados (ficam em cache para as próximas vezes)
            self.som.preparar(("clique", "escolha", "enviar", "dado", "sucesso", "falha", "resposta"))
        self._ajustar_ambiente()
        root.after(50, self._checar_fila)

    def fechar(self) -> None:
        """Fecha a janela: o som ambiente (um processo auxiliar) para junto."""
        self.som.encerrar()
        self.root.destroy()

    def _ajustar_ambiente(self) -> None:
        """O laço de som ambiente acompanha o tema (e fica mudo no Modo leve ou com os sons desligados)."""
        self.som.estilo = self.t.chave
        self.som.definir_ambiente(None if self.leve else self.t.chave)

    # ================================================================ tema

    def _atualizar_fontes(self) -> None:
        narracao, titulos, mono = temas.familia_da_narracao(self.t), temas.familia_dos_titulos(self.t), temas.familia("mono")
        familias = {"serif": narracao, "serif_negrito": narracao, "titulo": titulos, "capa": titulos, "mono": mono,
                    "mono_negrito": mono, "pequena": mono}
        for nome, base in TAMANHOS_DE_FONTE.items():
            negrito = nome in ("serif_negrito", "titulo", "capa", "mono_negrito")
            self.f[nome].configure(family=familias[nome], size=max(7, round(base * self.escala)),
                                   weight="bold" if negrito else "normal")

    def _vestir_barras(self) -> None:
        t = self.t
        self.estilo_ttk.configure("Escura.Vertical.TScrollbar", background=t.borda, troughcolor=t.fundo,
                                  bordercolor=t.fundo, lightcolor=t.borda, darkcolor=t.borda, arrowcolor=t.fraco,
                                  gripcount=0, relief="flat", arrowsize=12)
        self.estilo_ttk.map("Escura.Vertical.TScrollbar",
                            background=[("active", temas.misturar(t.borda, t.texto, 0.25)), ("disabled", t.fundo)])

    def _pintar(self, widget, **papeis):
        """Registra um widget permanente: opção do Tk -> campo do tema (ex.: bg="painel"). Devolve o widget."""
        self._pintados.append((widget, papeis))
        widget.configure(**{opcao: getattr(self.t, campo) for opcao, campo in papeis.items()})
        return widget

    def _aplicar_tema(self, estilo: str | None) -> None:
        """Troca a paleta e as fontes da janela inteira (as telas de preparação são refeitas por quem chama)."""
        novo = temas.tema_de(estilo)
        if novo is self.t:
            return
        self.t = temas.ativar(estilo)
        self._atualizar_fontes()
        self.root.configure(bg=self.t.fundo)
        self._vestir_barras()
        for widget, papeis in self._pintados:
            try:
                widget.configure(**{opcao: getattr(self.t, campo) for opcao, campo in papeis.items()})
            except tk.TclError:
                pass
        for botao in self._botoes_fixos:
            self._vestir_botao(botao)
        self._vestir_log()
        self._ficha_desenhada = self._faixa_desenhada = None
        self._fechar_opcoes()
        self._ajustar_ambiente()
        self._atualizar()

    # ============================================================ utilidades

    def _botao(self, pai, texto: str, comando, principal: bool = False, fixo: bool = False) -> tk.Button:
        b = tk.Button(pai, text=texto, command=comando, relief="flat", bd=0, font=self.f["mono"], padx=14, pady=3,
                      highlightthickness=1, cursor="hand2")
        b.principal = principal
        self._vestir_botao(b)
        b.bind("<Enter>", lambda _e: self._realcar(b, True), add="+")
        b.bind("<Leave>", lambda _e: self._realcar(b, False), add="+")
        b.bind("<ButtonPress-1>", lambda _e: self._som("clique") if str(b.cget("state")) != "disabled" else None, add="+")
        if fixo:
            self._botoes_fixos.append(b)
        return b

    def _vestir_botao(self, b: tk.Button) -> None:
        t = self.t
        try:
            if getattr(b, "principal", False):
                b.configure(bg=t.destaque, fg=t.sobre_destaque, activebackground=temas.misturar(t.destaque, t.texto, 0.2),
                            activeforeground=t.sobre_destaque, highlightbackground=t.destaque,
                            disabledforeground=temas.misturar(t.sobre_destaque, t.destaque, 0.6))
            else:
                b.configure(bg=t.painel, fg=t.texto, activebackground=t.painel_alto, activeforeground=t.texto,
                            highlightbackground=t.borda, disabledforeground=temas.misturar(t.fraco, t.painel, 0.55))
        except tk.TclError:
            pass

    def _realcar(self, b: tk.Button, dentro: bool) -> None:
        try:
            if str(b.cget("state")) == "disabled":
                return
            t = self.t
            if getattr(b, "principal", False):
                b.configure(bg=temas.misturar(t.destaque, t.texto, 0.2) if dentro else t.destaque)
            else:
                b.configure(bg=t.painel_alto if dentro else t.painel)
        except tk.TclError:
            pass

    def _rotulo(self, pai, texto: str = "", fraco: bool = False, fonte: str = "mono", quebra: bool = False,
                desconto: int = 0, **kw) -> tk.Label:
        """quebra=True: o texto quebra a linha na largura da coluna (telas de preparação)."""
        opcoes = dict(bg=pai.cget("bg"), fg=self.t.fraco if fraco else self.t.texto, font=self.f[fonte],
                      justify="left", anchor="w")
        opcoes.update(kw)
        rotulo = tk.Label(pai, text=texto, **opcoes)
        if quebra and self.area is not None:
            self.area.registrar_quebra(rotulo, desconto)
        return rotulo

    def _cartao(self, pai, alto: bool = False, **kw) -> tk.Frame:
        opcoes = dict(bg=self.t.painel_alto if alto else self.t.painel, highlightthickness=1,
                      highlightbackground=self.t.borda, padx=14, pady=10)
        opcoes.update(kw)
        return tk.Frame(pai, **opcoes)

    def _campo(self, pai, variavel=None, largura: int = 30, **kw) -> tk.Entry:
        t = self.t
        return tk.Entry(pai, textvariable=variavel, bg=t.painel, fg=t.texto, insertbackground=t.texto, relief="flat",
                        font=self.f["serif"], width=largura, highlightthickness=1, highlightbackground=t.borda,
                        highlightcolor=t.ouro, **kw)

    def _escolha(self, pai, variavel: tk.Variable, valor, titulo: str, detalhe: str = "", comando=None,
                 forma: str = "losango", fonte: str = "serif_negrito", desconto: int = 90) -> tk.Frame:
        """
        Uma opção clicável (cartão com marca, título e detalhe). Várias com a mesma `variavel` formam um grupo:
        'losango' = uma só escolhida (variavel guarda o valor); 'caixa' = liga e desliga (variavel booleana).
        """
        t = self.t
        cartao = tk.Frame(pai, bg=t.painel, highlightthickness=1, highlightbackground=t.borda, padx=10, pady=6,
                          cursor="hand2")
        marca = Marcador(cartao, forma)
        marca.pack(side="left", anchor="n", pady=3)
        textos = tk.Frame(cartao, bg=t.painel)
        textos.pack(side="left", fill="x", expand=True, padx=(8, 0))
        rotulos = [self._rotulo(textos, titulo, fonte=fonte)]
        rotulos[0].pack(fill="x")
        if detalhe:
            rotulos.append(self._rotulo(textos, detalhe, fraco=True, quebra=True, desconto=desconto))
            rotulos[1].pack(fill="x")

        def marcado() -> bool:
            return bool(variavel.get()) if forma == "caixa" else variavel.get() == valor

        def vestir(*_a) -> None:
            try:
                ligado = marcado()
                fundo = t.painel_alto if ligado else t.painel
                cartao.configure(bg=fundo, highlightbackground=t.ouro if ligado else t.borda)
                textos.configure(bg=fundo)
                marca.configure(bg=fundo)
                marca.desenhar(ligado, t.acento, t.fraco)
                for r in rotulos:
                    r.configure(bg=fundo)
            except tk.TclError:
                pass  # a tela já foi trocada

        def clicar(_e=None) -> None:
            variavel.set((not variavel.get()) if forma == "caixa" else valor)
            self._som("clique")
            if comando:
                comando()

        for w in (cartao, marca, textos, *rotulos):
            w.bind("<Button-1>", clicar)
        variavel.trace_add("write", vestir)
        vestir()
        cartao.clicar = clicar  # (para os testes da interface)
        return cartao

    def _em_segundo_plano(self, funcao, args=(), ao_terminar=None, ao_falhar=None) -> None:
        """Roda funcao(*args) numa thread; os retornos voltam pela fila para a thread da janela."""
        self.pendentes += 1
        self._atualizar()

        def trabalho() -> None:
            inicio = time.perf_counter()
            try:
                resultado = funcao(*args)
            except Exception as erro:
                self.fila.put(("fim", ao_falhar or self._falha_padrao, (str(erro) or erro.__class__.__name__,)))
            else:
                self.fila.put(("fim", ao_terminar, (resultado, time.perf_counter() - inicio)))

        threading.Thread(target=trabalho, daemon=True).start()

    def _na_janela(self, funcao, *args) -> None:
        """Chamável de qualquer thread: agenda funcao(*args) na thread da janela."""
        self.fila.put(("chamar", funcao, args))

    def _checar_fila(self) -> None:
        for _ in range(200):
            try:
                tipo, funcao, args = self.fila.get_nowait()
            except queue.Empty:
                break
            if tipo == "fim":
                self.pendentes = max(0, self.pendentes - 1)
            if funcao is not None:
                try:
                    funcao(*args)
                except tk.TclError:
                    # resultado de uma tarefa que terminou depois que o jogador saiu
                    # daquela tela: os widgets dela já não existem, então é ignorado
                    pass
                except Exception as erro:  # erro na interface não pode matar o loop da fila
                    self._falha_padrao(f"erro interno: {erro}")
            self._atualizar()
        self.root.after(50, self._checar_fila)

    def _falha_padrao(self, mensagem: str) -> None:
        gravar_config(self.config)  # guarda o uso da cota online, se houver
        if mensagem.startswith("O Mestre está cansado"):
            self._escrever(mensagem, "titulo")  # fim de sessão online, não é um erro
            return
        self._som("erro")
        self._escrever(f"[erro] {mensagem}", "erro")

    # ================================================================ telas

    def _nova_tela(self, subtitulo: str = "RPG com IA baseada em estilo literário", cabecalho: bool = True,
                   rolavel: bool = True) -> tk.Frame:
        """
        Esconde o jogo, descarta a tela anterior e devolve o quadro onde a tela nova põe os seus widgets:
        uma coluna central com rolagem (rolavel=True) ou o quadro inteiro (a tela de título).
        """
        self._fechar_opcoes()
        self.tela_jogo.pack_forget()
        self.na_tela_jogo = False
        if self.tela_atual is not None:
            self.tela_atual.destroy()
        self.area = None
        self._animacao_inicio = None
        self.tela_atual = tk.Frame(self.area_central, bg=self.t.fundo)
        self.tela_atual.pack(fill="both", expand=True)
        if cabecalho:
            faixa = tk.Canvas(self.tela_atual, height=76, bg=self.t.ceu, highlightthickness=0)
            faixa.pack(fill="x")

            def titulo(cv, largura, altura) -> None:
                p = desenhos.PincelTk(cv)
                t = self.t
                meia = min(largura / 2 - 70, max(190, 5 * len(subtitulo) + 30))  # uma placa atrás do título
                p.retangulo(largura / 2 - meia, 8, largura / 2 + meia, altura - 8, t.fundo, t.borda)
                p.texto(largura / 2, 14, NOME_DO_JOGO, t.texto, 18, True, ancora="n", familia=temas.familia_dos_titulos(t))
                p.texto(largura / 2, 47, subtitulo, t.ouro, 10, ancora="n")

            self._animacao_inicio = pixelart.AnimacaoTk(
                faixa, self._estilo_escolhido or "geral", animar=not self.leve, recorte=(46, 38), intervalo_ms=90,
                margem_do_personagem=28, ao_desenhar=titulo)
            tk.Frame(self.tela_atual, height=1, bg=self.t.ouro).pack(fill="x")
        if not rolavel:
            self._atualizar()
            return self.tela_atual
        self.area = AreaRolavel(self.tela_atual, self.t.fundo)
        self.area.pack(fill="both", expand=True)
        conteudo = tk.Frame(self.area.interior, bg=self.t.fundo, pady=14)
        conteudo.pack(fill="both", expand=True)
        self._atualizar()
        return conteudo

    def mostrar_jogo(self) -> None:
        self._fechar_opcoes()
        if self.tela_atual is not None:
            self.tela_atual.destroy()
            self.tela_atual = None
        self.area = None
        self._animacao_inicio = None
        estilo = self.loop.estado.ficha.sistema if self.loop else self._estilo_escolhido
        self._aplicar_tema(estilo)
        if self.anim_faixa.tema != (estilo or "geral"):
            self.anim_faixa.trocar(estilo or "geral")
        self.tela_jogo.pack(fill="both", expand=True)
        self.na_tela_jogo = True
        self._reorganizar()
        self._atualizar()
        self.root.after(80, self._focar_entrada)

    def _focar_entrada(self) -> None:
        try:
            if self.na_tela_jogo and str(self.entrada.cget("state")) == "normal":
                self.entrada.focus_set()
        except tk.TclError:
            pass

    def _montar_tela_jogo(self) -> None:
        self.tela_jogo = self._pintar(tk.Frame(self.area_central), bg="fundo")
        # --- a faixa da cena: o lugar, o cenário e a trilha da Jornada do Herói
        self.faixa = tk.Canvas(self.tela_jogo, height=self.ALTURA_DA_FAIXA, highlightthickness=0, bg=self.t.ceu)
        self.anim_faixa = pixelart.AnimacaoTk(self.faixa, "geral", animar=not self.leve, recorte=(32, 56), intervalo_ms=90,
                                              margem_do_personagem=18, ao_desenhar=self._desenhar_faixa)
        self.linha_da_faixa = self._pintar(tk.Frame(self.tela_jogo, height=1), bg="ouro")
        # --- rodapé: a ação do jogador
        self.rodape = self._pintar(tk.Frame(self.tela_jogo), bg="fundo")
        self.rodape.pack(fill="x", side="bottom", padx=14, pady=(0, 12))
        self.botao_enviar = self._botao(self.rodape, "Enviar", self.enviar, principal=True, fixo=True)
        self.botao_enviar.configure(pady=7)
        self.botao_enviar.pack(side="right")
        self.botao_ficha = self._botao(self.rodape, "Ficha", self.alternar_ficha, fixo=True)
        self.botao_ficha.configure(pady=7)
        self.entrada = self._pintar(
            EntradaComHistorico(self.rodape, font=self.f["serif"], relief="flat", highlightthickness=1),
            bg="painel", fg="texto", insertbackground="texto", disabledbackground="painel", disabledforeground="fraco",
            highlightbackground="borda", highlightcolor="ouro")
        self.entrada.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 8))
        self.entrada.bind("<Return>", lambda _e: self.enviar())
        # --- resumo de uma linha (só em janelas estreitas, no lugar da ficha)
        self.resumo = self._pintar(tk.Label(self.tela_jogo, text="", font=self.f["pequena"], anchor="w", padx=16, pady=4),
                                   bg="painel", fg="texto")
        # --- corpo: o registro da história e a ficha
        self.corpo = self._pintar(tk.Frame(self.tela_jogo), bg="fundo")
        self.painel = self._pintar(tk.Canvas(self.corpo, width=desenhos.LARGURA_FICHA, highlightthickness=0), bg="fundo")
        self._pincel_ficha = desenhos.PincelTk(self.painel)
        self._altura_ficha = 560
        self.painel.bind("<Configure>", self._ao_redimensionar_ficha)
        self.coluna_log = self._pintar(tk.Frame(self.corpo), bg="fundo")
        self.coluna_log.pack(side="left", fill="both", expand=True)
        self.log = self._pintar(
            tk.Text(self.coluna_log, font=self.f["serif"], wrap="word", relief="flat", padx=6, pady=6, state="disabled",
                    spacing2=4, highlightthickness=0, borderwidth=0, cursor="arrow"),
            bg="fundo", fg="texto", insertbackground="texto")
        self.log.bind("<Button-1>", self._terminar_digitacao)
        self._margem_log = 6
        self.log.bind("<Configure>", self._ao_redimensionar_log)
        barra = ttk.Scrollbar(self.coluna_log, command=self.log.yview, style="Escura.Vertical.TScrollbar")
        self.log.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        self._vestir_log()
        self._reorganizar()

    def _vestir_log(self) -> None:
        t = self.t
        self.log.tag_configure("narrativa", foreground=t.texto, spacing3=10)
        self.log.tag_configure("titulo", foreground=t.acento, font=self.f["titulo"], spacing3=6)
        self.log.tag_configure("jogador", foreground=t.acento, font=self.f["serif_negrito"])
        self.log.tag_configure("estado", foreground=t.frio, font=self.f["mono"])
        self.log.tag_configure("sistema", foreground=t.fraco, font=self.f["pequena"])
        self.log.tag_configure("dado", foreground=t.ouro, font=self.f["mono"])
        self.log.tag_configure("erro", foreground=t.erro, font=self.f["mono"])
        self.log.tag_configure("bom", foreground=t.frio, font=self.f["mono_negrito"])
        self.log.tag_configure("ruim", foreground=t.erro, font=self.f["mono_negrito"])
        self.log.tag_configure("marco", foreground=t.ouro, font=self.f["mono_negrito"])
        self.log.tag_configure("neutro", foreground=t.texto, font=self.f["mono"])
        self.log.tag_configure("motivo", foreground=t.fraco, font=self.f["pequena"])

    # ------------------------------------------------ janela que se adapta ---

    def _ao_redimensionar_janela(self, evento) -> None:
        if evento.widget is not self.root:
            return
        if self._reorganizacao is not None:
            try:
                self.root.after_cancel(self._reorganizacao)
            except tk.TclError:
                pass
        self._reorganizacao = self.root.after(60, self._reorganizar)

    def _reorganizar(self) -> None:
        """Decide, pelo tamanho da janela, se a faixa da cena e a ficha lateral cabem."""
        self._reorganizacao = None
        try:
            largura, altura = self.root.winfo_width(), self.root.winfo_height()
        except tk.TclError:
            return
        if largura < 50:  # a janela ainda não foi desenhada
            largura, altura = 1180, 720
        com_ficha = largura >= self.LARGURA_MIN_DA_FICHA
        com_faixa = altura >= self.ALTURA_MIN_DA_FAIXA
        estado = (com_ficha, com_faixa)
        if estado == getattr(self, "_arranjo", None):
            return
        self._arranjo = estado
        for w in (self.faixa, self.linha_da_faixa, self.resumo, self.corpo, self.botao_ficha):
            w.pack_forget()
        self.painel.pack_forget()
        self.painel.place_forget()
        self._ficha_flutuante = False
        if com_faixa:
            self.faixa.pack(fill="x", side="top")
            self.linha_da_faixa.pack(fill="x", side="top")
        if com_ficha:
            self.painel.pack(side="right", fill="y", padx=(10, 0), before=self.coluna_log)
        else:
            self.resumo.pack(fill="x", side="bottom", padx=14, pady=(0, 6))
            self.botao_ficha.pack(side="right", padx=(0, 8), before=self.entrada)
        self.corpo.pack(fill="both", expand=True, padx=14, pady=(10, 6))
        self._ficha_desenhada = None
        self._atualizar()

    def alternar_ficha(self) -> None:
        """Janela estreita: mostra a ficha por cima do registro (e esconde de novo)."""
        if getattr(self, "_arranjo", (True, True))[0]:
            return
        self._ficha_flutuante = not self._ficha_flutuante
        if self._ficha_flutuante:
            self.painel.place(in_=self.corpo, relx=1.0, rely=0, anchor="ne", relheight=1.0, width=desenhos.LARGURA_FICHA)
            self.painel.tk.call("raise", self.painel._w)
        else:
            self.painel.place_forget()
        self._ficha_desenhada = None
        self._atualizar()

    def alternar_tela_cheia(self) -> None:
        try:
            self.root.attributes("-fullscreen", not bool(self.root.attributes("-fullscreen")))
        except tk.TclError:
            pass

    def _ao_esc(self, _evento=None) -> None:
        if self._painel_opcoes is not None:
            self._fechar_opcoes()
            return
        try:
            if self.root.attributes("-fullscreen"):
                self.root.attributes("-fullscreen", False)
        except tk.TclError:
            pass

    def _ao_redimensionar_log(self, evento) -> None:
        margem = max(6, (evento.width - self.LARGURA_DE_LEITURA) // 2)
        if margem != self._margem_log:
            self._margem_log = margem
            self.log.configure(padx=margem)

    def _ao_redimensionar_ficha(self, evento) -> None:
        self._altura_ficha = evento.height
        self._desenhar_ficha()

    def _dados_da_ficha(self) -> dict | None:
        if not (self.partida_ativa and self.loop):
            return None
        return dados_da_ficha(self.loop.estado)

    def _desenhar_ficha(self) -> None:
        dados = self._dados_da_ficha()
        chave = (self._altura_ficha, self.t.chave, repr(dados))
        if chave == self._ficha_desenhada:
            return  # nada mudou: não redesenha (isto é chamado a cada atualização da janela)
        self._ficha_desenhada = chave
        desenhos.desenhar_ficha(self._pincel_ficha, desenhos.LARGURA_FICHA, self._altura_ficha, dados, self.t)
        self.resumo.configure(text=desenhos.resumo_da_ficha(dados) or "nenhuma partida em andamento")

    # ------------------------------------------------------ faixa da cena ---

    def _desenhar_faixa(self, cv=None, largura=None, altura=None) -> None:
        """
        A faixa do jogo: à esquerda, uma janela para a cena (o personagem no cenário do estilo); à direita, o
        lugar, o cenário e a trilha da Jornada do Herói (o Módulo de Estrutura, à vista do jogador).
        """
        cv = self.faixa
        largura = largura or cv.winfo_width()
        altura = altura or cv.winfo_height()
        cv.delete("info")
        self._faixa_desenhada = self._chave_da_faixa()
        if largura < 60:
            return
        t = self.t
        p = desenhos.PincelTk(cv, tag="info")
        janela = min(480, max(180, int(largura * 0.32)))  # a cena não passa disto: nada se repete dentro dela
        p.retangulo(janela, 0, largura, altura, t.painel)
        p.linha([(janela, 0), (janela, altura)], t.ouro)
        if not (self.partida_ativa and self.loop):
            p.texto(janela + 22, altura / 2 - 8, "nenhuma partida em andamento", t.fraco, 10)
            return
        estado = self.loop.estado
        indice, total, etapa, concluida = situacao_da_jornada(self.loop.jornada)
        x = janela + 22
        com_trilha = largura - janela >= 620
        largura_da_trilha = min(420, int((largura - janela) * 0.48)) if com_trilha else 0
        limite = max(12, int((largura - x - largura_da_trilha - 50) / 13))
        p.texto(x, 20, "LOCAL", t.ouro, 9, True)
        p.texto(x, 36, desenhos._encurtar(estado.localizacao_atual or "—", limite), t.texto, 16, True,
                familia=temas.familia_dos_titulos(t))
        if estado.cenario:
            p.texto(x, 72, desenhos._encurtar(estado.cenario.titulo, limite + 6), t.fraco, 9)
        if com_trilha:
            x0 = largura - largura_da_trilha - 22
            p.texto(x0, 20, "JORNADA DO HERÓI", t.ouro, 9, True)
            desenhos.desenhar_trilha(p, x0 + 8, 46, largura_da_trilha - 16, indice, total, etapa, t, concluida)
        else:
            legenda = "história concluída" if concluida else f"etapa {indice + 1} de {total} · {etapa}"
            p.texto(largura - 18, 20, legenda, t.ouro, 9, True, ancora="ne")

    def _chave_da_faixa(self):
        if not (self.partida_ativa and self.loop):
            return (self.t.chave, self.faixa.winfo_width(), None)
        e = self.loop.estado
        return (self.t.chave, self.faixa.winfo_width(), e.localizacao_atual, e.cenario.titulo if e.cenario else "",
                situacao_da_jornada(self.loop.jornada))

    # ------------------------------------------------------------ opções ---

    def alternar_opcoes(self) -> None:
        if self._painel_opcoes is not None:
            self._fechar_opcoes()
        else:
            self._abrir_opcoes()

    def _fechar_opcoes(self) -> None:
        if self._painel_opcoes is not None:
            try:
                self._painel_opcoes.destroy()
            except tk.TclError:
                pass
            self._painel_opcoes = None

    def _clique_fora_das_opcoes(self, evento) -> None:
        painel = self._painel_opcoes
        if painel is None:
            return
        w = evento.widget
        try:
            while w is not None:
                if w is painel or w is self.b["opcoes"]:
                    return
                w = w.master
        except AttributeError:
            pass
        self._fechar_opcoes()

    def _abrir_opcoes(self) -> None:
        """Painel de opções por cima da janela (um quadro, não uma janela nova)."""
        t = self.t
        painel = tk.Frame(self.root, bg=t.painel, highlightthickness=1, highlightbackground=t.ouro, padx=14, pady=10)
        self._painel_opcoes = painel
        self._rotulo(painel, "OPÇÕES", fonte="mono_negrito", fg=t.ouro).pack(anchor="w", pady=(0, 6))

        def linha(texto: str, valor: str, comando, ativo: bool = True) -> tk.Button:
            quadro = tk.Frame(painel, bg=t.painel)
            quadro.pack(fill="x", pady=2)
            self._rotulo(quadro, texto, fg=t.texto if ativo else t.fraco).pack(side="left")
            b = self._botao(quadro, valor, comando)
            b.configure(width=11, padx=6, state="normal" if ativo else "disabled")
            b.pack(side="right", padx=(18, 0))
            return b

        def refazer(acao) -> None:
            acao()
            if self._painel_opcoes is not None:  # (trocar de tela fecha o painel)
                self._fechar_opcoes()
                self._abrir_opcoes()

        ligado = {True: "ligado", False: "desligado"}
        linha("Modo leve (sem animações nem sons)", ligado[self.leve], lambda: refazer(self.alternar_leve))
        sem_audio = "" if self.som.disponivel else " (só no Windows)"
        com_som = not self.leve and self.som.disponivel
        linha(f"Efeitos sonoros e voz do Mestre{sem_audio}", ligado[self.som.ligado], lambda: refazer(self.alternar_som),
              ativo=com_som)
        linha("Som ambiente do estilo", ligado[self.som.ambiente_ligado], lambda: refazer(self.alternar_ambiente),
              ativo=com_som and self.som.ligado)
        linha("Volume", sons.NOMES_DOS_VOLUMES[self.som.nivel], lambda: refazer(self.mudar_volume),
              ativo=com_som and self.som.ligado)
        linha("Mostrar o que as regras fizeram no turno", ligado[self.detalhes], lambda: refazer(self.alternar_detalhes))
        quadro = tk.Frame(painel, bg=t.painel)
        quadro.pack(fill="x", pady=2)
        self._rotulo(quadro, f"Tamanho do texto ({round(self.escala * 100)}%)").pack(side="left")
        for texto, passo in (("A+", 1), ("A-", -1)):
            b = self._botao(quadro, texto, lambda p=passo: refazer(lambda: self.mudar_tamanho_do_texto(p)))
            b.configure(width=4, padx=4)
            b.pack(side="right", padx=(6, 0))
        linha("Tela cheia (F11)", "alternar", self.alternar_tela_cheia)
        tk.Frame(painel, height=1, bg=t.borda).pack(fill="x", pady=8)
        livre = self.na_tela_jogo and not self.pendentes
        for texto, comando, pode in (
                ("Trocar modelo", self.trocar_modelo, livre and self.args.backend not in ("mock", "api")),
                ("Configurar IA (instalar e baixar modelos)", self.abrir_configuracao, livre and self.args.backend == "ollama"),
                ("Exportar a história em PDF", self.exportar_pdf, livre and bool(self.loop and self.loop.estado.historico_turnos))):
            b = self._botao(painel, texto, lambda c=comando: (self._fechar_opcoes(), c()))
            b.configure(anchor="w", state="normal" if pode else "disabled")
            b.pack(fill="x", pady=2)
        painel.place(relx=1.0, x=-8, y=self.topo.winfo_height() + 6, anchor="ne")
        painel.tk.call("raise", painel._w)

    def alternar_leve(self) -> None:
        self.leve = not self.leve
        self.config["modo_leve"] = self.leve
        gravar_config(self.config)
        if self._digitando:
            self._terminar_digitacao()
        for animacao in (self._animacao_inicio, self.anim_faixa):
            if animacao is not None:
                animacao.animar = not self.leve
        self._ajustar_ambiente()

    def alternar_som(self) -> None:
        self.som.ligado = not self.som.ligado
        self.config["som"] = self.som.ligado
        gravar_config(self.config)
        self._ajustar_ambiente()
        self._som("escolha")

    def alternar_ambiente(self) -> None:
        self.som.ambiente_ligado = not self.som.ambiente_ligado
        self.config["ambiente"] = self.som.ambiente_ligado
        gravar_config(self.config)
        self._ajustar_ambiente()

    def mudar_volume(self) -> None:
        self.config["volume"] = self.som.mudar_volume()
        gravar_config(self.config)
        self._som("escolha")

    def alternar_detalhes(self) -> None:
        self.detalhes = not self.detalhes
        self.config["detalhes"] = self.detalhes
        gravar_config(self.config)

    def mudar_tamanho_do_texto(self, passo: int) -> None:
        i = ESCALAS_DE_TEXTO.index(self.escala) if self.escala in ESCALAS_DE_TEXTO else 1
        nova = ESCALAS_DE_TEXTO[max(0, min(len(ESCALAS_DE_TEXTO) - 1, i + passo))]
        if nova == self.escala:
            return
        self.escala = nova
        self.config["escala_do_texto"] = nova
        gravar_config(self.config)
        self._atualizar_fontes()

    def _som(self, nome: str) -> None:
        if not self.leve:
            self.som.tocar(nome)

    # ------------------------------------------------- log / narração ---

    def _escrever(self, texto, tag: str, falar: bool = False) -> None:
        """
        Acrescenta ao log, em ordem. `texto` é uma frase ou uma lista de pedaços [(texto, tag), ...] para uma
        linha com mais de uma cor. falar=True: a narração aparece letra a letra com a "voz" do Mestre
        (desligado no Modo leve). O que vem depois espera.
        """
        self._fila_escrita.append((texto, tag, falar and not self.leve))
        if not self._digitando:
            self._processar_escrita()

    def _inserir(self, texto, tag: str, separar: bool = True) -> None:
        self.log.configure(state="normal")
        if separar and self.log.index("end-1c") != "1.0":
            self.log.insert("end", "\n\n")
        if isinstance(texto, str):
            self.log.insert("end", texto, tag)
        else:
            for pedaco, tag_do_pedaco in texto:
                self.log.insert("end", pedaco, tag_do_pedaco)
        self.log.configure(state="disabled")
        self.log.see("end")

    def _processar_escrita(self) -> None:
        while self._fila_escrita and not self._digitando:
            texto, tag, falar = self._fila_escrita.pop(0)
            if not falar or not isinstance(texto, str):
                self._inserir(texto, tag)
                continue
            self._inserir("", tag)
            self._digitando = [texto, 0, tag]
            self.log.after(10, self._digitar)

    def _digitar(self) -> None:
        if not self._digitando:
            return
        texto, pos, tag = self._digitando
        try:
            if not self.log.winfo_exists():
                return
        except tk.TclError:
            return
        fim = min(len(texto), pos + self.VELOCIDADE_DIGITACAO)
        trecho = texto[pos:fim]
        self._inserir(trecho, tag, separar=False)
        # uma "sílaba" por bloco que contém vogal: soa como alguém falando
        if any(c in "aeiouáéíóúâêôãõ" for c in trecho.lower()) and (pos // self.VELOCIDADE_DIGITACAO) % 2 == 0:
            self._som(f"voz_{self.loop.estado.ficha.sistema if self.loop else self.sistema}")
        self._digitando[1] = fim
        if fim >= len(texto):
            self._digitando = None
            self._processar_escrita()
            return
        pausa = 160 if trecho.rstrip()[-1:] in ".!?" else (70 if trecho.rstrip()[-1:] in ",;:" else 22)
        self.log.after(pausa, self._digitar)

    def _terminar_digitacao(self, _evento=None) -> None:
        """Clique no texto ou Enter: mostra o resto da narração de uma vez."""
        if self._digitando:
            texto, pos, tag = self._digitando
            self._digitando = None
            self._inserir(texto[pos:], tag, separar=False)
            self._processar_escrita()

    def _limpar_log(self) -> None:
        self._fila_escrita.clear()
        self._digitando = None
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def _mostrar_carregando(self, titulo: str):
        """Tela de espera sobre o log (o Mestre folheando o livro + frases). Devolve a função que a fecha."""
        cv = tk.Canvas(self.coluna_log, bg=self.t.painel, highlightthickness=1, highlightbackground=self.t.ouro,
                       width=460, height=170)
        cv.place(relx=0.5, rely=0.42, anchor="center")
        indicador = efeitos.Carregando(cv, titulo, animar=not self.leve)

        def fechar() -> None:
            indicador.parar()
            try:
                cv.destroy()
            except tk.TclError:
                pass

        return fechar

    def exportar_pdf(self) -> None:
        if not (self.loop and self.loop.estado.historico_turnos) or self.pendentes:
            return
        try:
            from exportar_pdf import exportar_historia
        except ImportError:
            self._falha_padrao("Para exportar, instale o reportlab: pip install reportlab")
            return
        nome = "".join(c for c in self.loop.estado.ficha.nome if c.isalnum()) or "historia"
        caminho = PASTA_PARTIDAS.parent / "historias" / f"{nome}_{datetime.now():%Y%m%d_%H%M%S}.pdf"
        try:
            exportar_historia(self.loop.estado, caminho)
        except Exception as erro:
            self._falha_padrao(f"Não consegui exportar o PDF: {erro}")
            return
        self._escrever(f"[história exportada em {caminho}]", "estado")
        try:
            os.startfile(str(caminho))  # Windows: abre o PDF
        except (AttributeError, OSError):
            pass

    # ------------------------------------------------------- dado ---

    def _mostrar_dado(self, teste: dict) -> None:
        """Anima o dado sobre o log (some sozinho alguns segundos depois do resultado)."""
        if self.leve:
            return
        if self._dado_canvas is not None:
            try:
                self._dado_canvas.destroy()
            except tk.TclError:
                pass
        tam = efeitos.AnimacaoDado.TAMANHO
        cv = tk.Canvas(self.coluna_log, width=tam, height=tam, bg=self.t.painel, highlightthickness=0)
        cv.place(relx=1.0, x=-30, y=10, anchor="ne")
        self._dado_canvas = cv

        def sumir() -> None:
            cv.after(4500, lambda: cv.destroy() if cv.winfo_exists() else None)

        efeitos.AnimacaoDado(cv, teste, None if self.leve else self.som, ao_terminar=sumir)

    # ---------------------------------------------------- atualização ---

    def _atualizar(self) -> None:
        divisao = f" ({self.divisao_gpu})" if self.divisao_gpu else ""
        tempo = f"  ·  último turno: {self.ultimo_tempo:.1f} s" if self.ultimo_tempo is not None else ""
        ocupado = "  ·  trabalhando…" if self.pendentes else ""
        cota = ""
        if isinstance(self.gerador, BackendComCota):
            cota = f"  ·  energia do Mestre: {100 * self.gerador.restante // max(1, self.gerador.limite)}%"
        self.status.configure(text=f"modelo: {self.nome_backend}{divisao}{tempo}{cota}{ocupado}")

        estado = self.loop.estado if self.loop else None
        self._desenhar_ficha()
        if self._chave_da_faixa() != self._faixa_desenhada:
            self._desenhar_faixa()
        pode_digitar = (self.na_tela_jogo and self.partida_ativa and not self.pendentes
                        and not (estado and estado.fim_de_jogo))
        esperando = bool(self.na_tela_jogo and self.partida_ativa and self.pendentes)
        if esperando != self._esperando:
            self._esperando = esperando
            self.entrada.configure(state="normal")
            self.entrada.delete(0, "end")
            if esperando:
                self.entrada.insert(0, "O Mestre escreve…")
        self.entrada.configure(state="normal" if pode_digitar else "disabled")
        self.botao_enviar.configure(state="normal" if pode_digitar else "disabled",
                                    text="Aguarde" if esperando else "Enviar")
        livre = not self.pendentes
        self.b["nova"].configure(state="normal" if livre and self.na_tela_jogo else "disabled")
        self.b["salvar"].configure(state="normal" if livre and self.na_tela_jogo and self.partida_ativa else "disabled")
        self.b["carregar"].configure(state="normal" if livre else "disabled")
        self.botao_ficha.configure(text="Fechar ficha" if self._ficha_flutuante else "Ficha",
                                   state="normal" if self.partida_ativa else "disabled")

    # ============================================================ início

    def iniciar(self) -> None:
        if self.args.backend == "mock":
            self._usar_gerador(BackendMock(), "mock")
            self.tela_inicio()
            return
        if self.args.backend == "claude":
            try:
                self._usar_gerador(BackendClaude(), "claude")
            except Exception as erro:
                self._usar_gerador(BackendMock(), f"mock (motivo: {str(erro).split('.')[0]})")
            self.tela_inicio()
            return
        if self.args.backend == "api":
            # servidor compatível com a API da OpenAI (LM Studio, llama.cpp, serviços online); chave em GM_API_KEY
            self._usar_gerador(BackendOpenAI(modelo=self.args.modelo_api, url=self.args.url_api,
                                             max_tokens=max(self.args.tokens_max, 700),
                                             temperatura=TEMPERATURA_DO_JOGO), f"api:{self.args.modelo_api}")
            self.tela_inicio()
            return
        tela = self._nova_tela()
        self._rotulo(tela, "Verificando a IA local…", fonte="serif").pack(anchor="w")

        def verificar():
            gpu = None if self.remoto else sel.detectar_gpu()
            return gpu, instalador.servidor_ativo(self.servidor), instalador.modelos_instalados(self.servidor)

        self._em_segundo_plano(verificar, ao_terminar=self._depois_de_verificar)

    def _depois_de_verificar(self, resultado, _segundos) -> None:
        self.gpu, versao, modelos = resultado
        self.nivel = sel.classificar_maquina(self.gpu)
        if self.args.configurar or not versao or not modelos:
            self.tela_configuracao()
        elif self.args.modelo_ollama:
            self.escolher_e_seguir(self.args.modelo_ollama)
        else:
            self.tela_modelo()

    def _usar_gerador(self, gerador, nome: str, base: bool = True) -> None:
        """base=False: troca temporária pelo modelo ajustado do estilo (o escolhido continua sendo a base)."""
        if base:
            self._gerador_base = gerador
        self.gerador = gerador
        self.nome_backend = nome
        if self.loop is not None:
            self.loop.gerador = gerador  # o estado do mundo continua o mesmo

    def _fabrica(self, nome: str) -> BackendOllama:
        return BackendOllama(modelo=nome, host=self.servidor, num_predict=self.args.tokens_max,
                             num_ctx=self.args.contexto, temperatura=TEMPERATURA_DO_JOGO)

    def escolher_e_seguir(self, nome: str) -> None:
        """Ativa o modelo, carrega-o em segundo plano e segue para o próximo passo."""
        try:
            gerador = self._fabrica(nome)
        except ErroDeBackend as erro:
            self._usar_gerador(BackendMock(), f"mock (motivo: {str(erro).split('.')[0]})")
            self.tela_inicio()
            return
        trocando = self.partida_ativa
        self._usar_gerador(gerador, f"ollama:{nome}")
        self.divisao_gpu = "carregando…"
        if trocando:
            self._escrever(f"[modelo trocado para {nome} — o estado do mundo foi mantido]", "estado")

        def carregado(res, _s) -> None:
            segundos, self.divisao_gpu = res
            self._escrever(f"[{nome} carregado em {segundos:.1f} s — {self.divisao_gpu}]", "estado")

        def falhou(msg) -> None:
            self.divisao_gpu = ""
            self._escrever(f"[erro] Não consegui carregar {nome}: {msg}", "erro")

        self._em_segundo_plano(sel.carregar_modelo, (gerador.cliente, nome, "30m", gerador.num_ctx),
                               carregado, falhou)
        if trocando:
            self.mostrar_jogo()
        else:
            self.tela_inicio()  # o jogador cria o personagem enquanto o modelo carrega

    # ================================================= configuração da IA

    def abrir_configuracao(self) -> None:
        if not self.pendentes:
            self.tela_configuracao()

    def tela_configuracao(self) -> None:
        tela = self._nova_tela()
        t = self.t
        self._rotulo(tela, "Configuração da IA", fonte="titulo").pack(anchor="w")

        if self.remoto:
            maquina = f"A IA roda em outro computador: {self.servidor}\n(instalação automática desativada)"
        else:
            gpu = (f"{self.gpu.nome} — {self.gpu.total_gb:.1f} GB de memória de vídeo" if self.gpu
                   else "nenhuma GPU NVIDIA detectada")
            ram = sel.memoria_ram_gb()
            maquina = (f"GPU: {gpu}\nRAM: {ram:.0f} GB\n" if ram else f"GPU: {gpu}\n") + \
                f"Nível desta máquina: {self.nivel.nome.upper()} ({self.nivel.descricao})"
        cartao = self._cartao(tela)
        cartao.pack(fill="x", pady=(8, 8))
        self._rotulo(cartao, maquina, quebra=True, desconto=40).pack(fill="x")
        estado_ollama = self._rotulo(cartao, "Verificando o Ollama…", fraco=True, quebra=True, desconto=40)
        estado_ollama.pack(fill="x", pady=(6, 0))

        self._rotulo(tela, "Modelo indicado por nível e alternativas (com o resultado da avaliação, quando houver):",
                     fonte="mono_negrito", quebra=True).pack(fill="x", pady=(10, 2))
        escolha = tk.StringVar(value=self.nivel.modelo_indicado)
        vistos: list[str] = []
        for nivel in sel.NIVEIS:
            marca = "   ← esta máquina" if nivel.nome == self.nivel.nome and not self.remoto else ""
            self._rotulo(tela, f"{nivel.nome} — {nivel.descricao}{marca}", fraco=nivel.nome != self.nivel.nome,
                         fg=t.ouro if marca else (t.fraco if nivel.nome != self.nivel.nome else t.texto),
                         quebra=True).pack(fill="x", pady=(8, 2))
            for modelo in (nivel.modelo_indicado, *nivel.candidatos):
                if modelo in vistos:
                    self._rotulo(tela, f"      {sel.descrever_modelo(modelo)} (listado acima)", fraco=True,
                                 quebra=True).pack(fill="x")
                    continue
                vistos.append(modelo)
                self._escolha(tela, escolha, modelo, sel.descrever_modelo(modelo), fonte="mono").pack(
                    fill="x", padx=(20, 0), pady=1)

        # barra de progresso: um quadro dentro do outro, redimensionado por place()
        fundo = tk.Frame(tela, bg=t.painel, height=12, highlightthickness=1, highlightbackground=t.borda)
        fundo.pack(fill="x", pady=(14, 4))
        preenchida = tk.Frame(fundo, bg=t.frio)
        preenchida.place(x=0, y=0, relheight=1, relwidth=0)
        etapa = self._rotulo(tela, "", fraco=True, quebra=True)
        etapa.pack(fill="x")

        botoes = tk.Frame(tela, bg=t.fundo)
        botoes.pack(fill="x", pady=(12, 0))
        b_continuar = self._botao(botoes, "Continuar", self.tela_modelo, principal=True)
        b_continuar.pack(side="right")
        b_instalar = self._botao(botoes, "Instalar / baixar o modelo selecionado", None)
        b_instalar.pack(side="right", padx=8)
        if self.partida_ativa:
            self._botao(botoes, "Voltar ao jogo", self.mostrar_jogo).pack(side="left")
        self._botao(botoes, "Usar modelo online", self.tela_modelo).pack(side="left", padx=8)

        def progresso(texto: str, fracao) -> None:  # chamado pela thread de instalação
            self._na_janela(mostrar_progresso, texto, fracao)

        def mostrar_progresso(texto: str, fracao) -> None:
            if not etapa.winfo_exists():
                return
            etapa.configure(text=texto)
            if fracao is not None:
                preenchida.place(x=0, y=0, relheight=1, relwidth=max(0.0, min(1.0, fracao)))

        def verificar() -> None:
            if not b_continuar.winfo_exists():
                return
            b_continuar.configure(state="disabled")

            def ler():
                return instalador.servidor_ativo(self.servidor), instalador.modelos_instalados(self.servidor)

            def mostrar(res, _s) -> None:
                if not estado_ollama.winfo_exists():
                    return
                versao, modelos = res
                if versao:
                    lista = ", ".join(modelos) or "nenhum"
                    estado_ollama.configure(text=f"Ollama {versao} rodando. Modelos instalados: {lista}")
                elif self.remoto:
                    estado_ollama.configure(text=f"O servidor de IA {self.servidor} não respondeu.")
                elif instalador.localizar_ollama():
                    estado_ollama.configure(text="Ollama instalado, mas parado (será iniciado).")
                else:
                    estado_ollama.configure(text="Ollama não instalado (será instalado automaticamente).")
                b_continuar.configure(state="normal" if versao and modelos else "disabled")

            self._em_segundo_plano(ler, ao_terminar=mostrar)

        def instalar() -> None:
            b_instalar.configure(state="disabled")
            b_continuar.configure(state="disabled")
            modelo = escolha.get()

            def terminou(_res, segundos) -> None:
                mostrar_progresso(f"Pronto: {modelo} disponível ({segundos / 60:.1f} min).", 1.0)
                if b_instalar.winfo_exists():
                    b_instalar.configure(state="normal")
                verificar()

            def falhou(msg) -> None:
                mostrar_progresso(f"Falhou: {msg}", None)
                if b_instalar.winfo_exists():
                    b_instalar.configure(state="normal")
                verificar()

            self._em_segundo_plano(instalador.garantir_ambiente, (modelo, progresso, self.servidor),
                                   terminou, falhou)

        b_instalar.configure(command=instalar)
        verificar()

    # ============================================================ modelo

    def trocar_modelo(self) -> None:
        if not self.pendentes:
            self.tela_modelo()

    def tela_modelo(self) -> None:
        tela = self._nova_tela()
        t = self.t
        self._rotulo(tela, "Escolha do modelo", fonte="titulo").pack(anchor="w")

        if self.remoto:
            linha = f"IA local no servidor {self.servidor} (a GPU dele não é medida daqui)."
        elif self.gpu:
            linha = (f"GPU: {self.gpu.nome} — {self.gpu.total_gb:.1f} GB ({self.gpu.livre_gb:.1f} GB livres)  ·  "
                     f"nível {self.nivel.nome}\nO Ollama usa a GPU NVIDIA (CUDA) automaticamente; o que não "
                     "couber na memória de vídeo roda no processador, mais devagar.")
        else:
            linha = "Nenhuma GPU NVIDIA detectada: modelos locais rodarão no processador (mais lento)."
        cartao = self._cartao(tela)
        cartao.pack(fill="x", pady=(8, 4))
        self._rotulo(cartao, linha, quebra=True, desconto=40).pack(fill="x")

        if isinstance(self.gerador, BackendComCota) or isinstance(self.gerador, BackendClaude):
            atual = f"online:{self.gerador.modelo}"
        elif isinstance(self.gerador, BackendOllama):
            atual = self.gerador.modelo
        else:
            atual = None
        escolha = tk.StringVar(value=atual or "")

        self._rotulo(tela, "MODELOS LOCAIS (Ollama — gratuitos, rodam neste computador)", fonte="mono_negrito",
                     fg=t.ouro, quebra=True).pack(fill="x", pady=(10, 2))
        locais = tk.Frame(tela, bg=t.fundo)
        locais.pack(fill="x")
        lendo = self._rotulo(locais, "Lendo os modelos instalados…", fraco=True)
        lendo.pack(fill="x")

        self._rotulo(tela, "MODELOS ONLINE (Anthropic — precisam de internet e de chave de API; uso cobrado)",
                     fonte="mono_negrito", fg=t.ouro, quebra=True).pack(fill="x", pady=(14, 2))
        for modelo_id, descricao in MODELOS_ONLINE.items():
            self._escolha(tela, escolha, f"online:{modelo_id}", f"{descricao} ({modelo_id})",
                          "não avaliado neste trabalho", fonte="mono_negrito").pack(fill="x", pady=2)
        linha_chave = tk.Frame(tela, bg=t.fundo)
        linha_chave.pack(fill="x", pady=(6, 0))
        self._rotulo(linha_chave, "Chave de API:", fraco=True).pack(side="left")
        chave = tk.StringVar(value=self.chave_api)
        self._campo(linha_chave, chave, 40, show="•").pack(side="left", padx=8, ipady=3)
        self._rotulo(linha_chave, "(fica só na memória; não é salva)", fraco=True).pack(side="left")
        aviso = self._rotulo(tela, "", fg=t.erro, quebra=True)
        aviso.pack(fill="x", pady=(6, 0))

        def continuar() -> None:
            valor = escolha.get()
            if not valor:
                aviso.configure(text="Escolha um modelo.")
                return
            if valor.startswith("online:"):
                self.chave_api = chave.get().strip()
                if not self.chave_api:
                    aviso.configure(text="Informe a chave de API para usar um modelo online.")
                    return
                self.escolher_online(valor.split(":", 1)[1])
            else:
                self.escolher_e_seguir(valor)

        botoes = tk.Frame(tela, bg=t.fundo)
        botoes.pack(fill="x", pady=(10, 0))
        self._botao(botoes, "Continuar", continuar, principal=True).pack(side="right")
        if not self.remoto:
            self._botao(botoes, "Baixar outros modelos", self.tela_configuracao).pack(side="right", padx=8)
        if self.partida_ativa:
            self._botao(botoes, "Voltar ao jogo", self.mostrar_jogo).pack(side="left")

        # a lista vem do Ollama pela rede local: é lida fora da thread da janela, para ela não travar
        def listar():
            cliente = self._fabrica("llama3.2:3b").cliente
            return sel.listar_opcoes(cliente, None if self.remoto else self.gpu)

        def mostrar(opcoes, _s) -> None:
            if not locais.winfo_exists():
                return
            lendo.destroy()
            gpu = None if self.remoto else self.gpu
            recomendado = sel.recomendar(opcoes) if opcoes else None
            if not opcoes:
                self._rotulo(locais, "Nenhum modelo instalado no Ollama.", fraco=True).pack(fill="x")
            for o in opcoes:
                marca = "   ★ RECOMENDADO PARA ESTA MÁQUINA" if recomendado and o.nome == recomendado.nome else ""
                if o.info and not o.info.recomendavel:
                    marca = "   (não recomendado)"
                titulo = f"{o.info.rotulo} ({o.nome}){marca}" if o.info else f"{o.nome}   (não avaliado)"
                cabe = f"~{round(100 * o.fracao_gpu_estimada)}% na GPU (estimativa)" if gpu else "—"
                if o.info:
                    detalhe = (f"acerto de estado: {o.info.acerto_texto} · {o.info.latencia_s:.1f} s/turno* · "
                               f"~{o.memoria_gb:.1f} GB · nesta máquina: {cabe}\n{o.info.resumo}")
                else:
                    detalhe = f"sem dados da avaliação · ~{o.memoria_gb:.1f} GB · nesta máquina: {cabe}"
                self._escolha(locais, escolha, o.nome, titulo, detalhe, fonte="mono_negrito").pack(fill="x", pady=2)
            if opcoes:
                self._rotulo(locais, f"* medido em {sel.MAQUINA_DA_MEDICAO}. Em outra máquina o tempo muda.",
                             fraco=True, quebra=True).pack(fill="x", pady=(4, 0))
                if not escolha.get():
                    escolha.set(recomendado.nome if recomendado else opcoes[0].nome)

        def falhou(msg) -> None:
            if locais.winfo_exists():
                lendo.configure(text=f"Não consegui listar os modelos do Ollama: {msg}", fg=t.erro)
                if self.area is not None:
                    self.area.registrar_quebra(lendo)

        self._em_segundo_plano(listar, ao_terminar=mostrar, ao_falhar=falhou)

    def escolher_online(self, modelo_id: str) -> None:
        try:
            gerador = BackendComCota(BackendClaude(modelo=modelo_id, api_key=self.chave_api),
                                     COTA_ONLINE_TOKENS, HORAS_DE_DESCANSO, self.config.setdefault("cota_online", {}))
        except ErroDeBackend as erro:
            self._falha_padrao(str(erro))
            self.tela_modelo()
            return
        trocando = self.partida_ativa
        self._usar_gerador(gerador, f"online:{modelo_id}")
        self.divisao_gpu = "nuvem"
        if trocando:
            self._escrever(f"[modelo trocado para {modelo_id} (online) — o estado do mundo foi mantido]", "estado")
            self.mostrar_jogo()
        else:
            self.tela_inicio()

    # ============================================================ estilo

    def nova_partida(self) -> None:
        if not self.pendentes:
            self._estilo_escolhido = None
            self.tela_inicio()

    def escolher_estilo(self, chave: str) -> None:
        """Na tela de título: o estilo escolhido muda a cena, as cores e a voz do Mestre."""
        self.sistema = self._estilo_escolhido = chave
        self._som("escolha")
        self.tela_inicio()

    def tela_inicio(self) -> None:
        """Tela de título: o narrador antes da escolha; a cena, o personagem e as cores mudam com o estilo."""
        if self.args.partida_rapida and not self.partida_ativa:
            self.tela_personagem()
            return
        escolhido = self._estilo_escolhido
        self._aplicar_tema(escolhido)
        tela = self._nova_tela(cabecalho=False, rolavel=False)
        t = self.t
        rodape = tk.Frame(tela, bg=t.fundo, padx=24, pady=12)
        rodape.pack(fill="x", side="bottom")
        tk.Frame(tela, height=1, bg=t.ouro).pack(fill="x", side="bottom")
        canvas = tk.Canvas(tela, bg=t.ceu, highlightthickness=0, height=120)
        canvas.pack(fill="both", expand=True)
        subtitulo = NOMES_SISTEMAS[escolhido] if escolhido else "um Mestre de Jogo com IA, em mais de um estilo literário"
        self._animacao_inicio = pixelart.AnimacaoTk(
            canvas, escolhido or "geral", NOME_DO_JOGO, subtitulo,
            fonte_titulo=self.f["capa"], fonte_sub=self.f["mono"], animar=not self.leve)

        self._rotulo(rodape, "Escolha o estilo da história", fonte="titulo").pack(anchor="w")
        cartoes = tk.Frame(rodape, bg=t.fundo)
        cartoes.pack(fill="x", pady=(8, 0))
        self.cartoes_de_estilo = {}
        for i, (chave, nome_estilo) in enumerate(NOMES_SISTEMAS.items()):
            cartoes.columnconfigure(i, weight=1, uniform="estilos")
            do_estilo = temas.tema_de(chave)
            ligado = chave == escolhido
            cartao = tk.Frame(cartoes, bg=t.painel_alto if ligado else t.painel, highlightthickness=2 if ligado else 1,
                              highlightbackground=do_estilo.acento if ligado else t.borda, cursor="hand2")
            cartao.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0))
            tk.Frame(cartao, height=4, bg=do_estilo.destaque).pack(fill="x")
            miolo = tk.Frame(cartao, bg=cartao.cget("bg"), padx=12, pady=8)
            miolo.pack(fill="both", expand=True)
            titulo = self._rotulo(miolo, nome_estilo, fonte="serif_negrito", fg=do_estilo.acento if ligado else t.texto)
            titulo.pack(fill="x")
            descricao = self._rotulo(miolo, DESCRICOES_SISTEMAS[chave], fraco=True, wraplength=300)
            descricao.pack(fill="x", pady=(2, 0))
            miolo.bind("<Configure>", lambda e, r=descricao: r.configure(wraplength=max(120, e.width - 26)))

            def entrar(_e, c=cartao, m=miolo, rotulos=(titulo, descricao), on=ligado) -> None:
                if not on:
                    for w in (c, m, *rotulos):
                        w.configure(bg=t.painel_alto)

            def sair(_e, c=cartao, m=miolo, rotulos=(titulo, descricao), on=ligado) -> None:
                if not on:
                    for w in (c, m, *rotulos):
                        w.configure(bg=t.painel)

            for w in (cartao, miolo, titulo, descricao):
                w.bind("<Button-1>", lambda _e, c=chave: self.escolher_estilo(c))
                w.bind("<Enter>", entrar, add="+")
                w.bind("<Leave>", sair, add="+")
            self.cartoes_de_estilo[chave] = cartao

        botoes = tk.Frame(rodape, bg=t.fundo)
        botoes.pack(fill="x", pady=(12, 0))
        b_criar = self._botao(botoes, "Criar personagem", self.tela_personagem, principal=True)
        b_criar.configure(state="normal" if escolhido else "disabled")
        b_criar.pack(side="right")
        if self.partida_ativa:
            self._botao(botoes, "Voltar ao jogo", self.mostrar_jogo).pack(side="left", padx=(0, 8))
        self._botao(botoes, "Carregar partida salva", self.abrir_carregar).pack(side="left")
        self._atualizar()

    # ======================================================== personagem

    def tela_personagem(self) -> None:
        regras = pers.REGRAS[self.sistema]
        self._estilo_escolhido = self.sistema
        if self.args.partida_rapida and not self.partida_ativa:
            d = regras.aleatorio()
            self._aplicar_tema(self.sistema)
            self.tela_cenario(regras.criar(**d), d["itens"])
            return
        self._aplicar_tema(self.sistema)
        tela = self._nova_tela(NOMES_SISTEMAS[self.sistema])
        t = self.t
        self._rotulo(tela, "Criação de personagem", fonte="titulo").pack(anchor="w", pady=(0, 6))

        # estilo da história: decide a ficha, as regras dos dados, os cenários e o prompt do Mestre
        estilos = tk.Frame(tela, bg=t.fundo)
        estilos.pack(fill="x")
        self._rotulo(estilos, "Estilo da história:", fonte="mono_negrito").pack(side="left")

        def trocar_sistema(chave: str) -> None:
            if chave != self.sistema:
                self.sistema = self._estilo_escolhido = chave
                self.tela_personagem()

        for chave, nome_estilo in NOMES_SISTEMAS.items():
            b = self._botao(estilos, nome_estilo, lambda c=chave: trocar_sistema(c), principal=chave == self.sistema)
            b.pack(side="left", padx=(8, 0))
        self._rotulo(tela, DESCRICOES_SISTEMAS[self.sistema], fraco=True, quebra=True).pack(fill="x", pady=(4, 8))

        identidade = self._cartao(tela)
        identidade.pack(fill="x")
        identidade.columnconfigure(1, weight=1)
        nome, conceito = tk.StringVar(), tk.StringVar()
        for linha, (texto, var) in enumerate((("Nome", nome), ("Conceito (opcional)", conceito))):
            self._rotulo(identidade, texto, fraco=True).grid(row=linha, column=0, sticky="w", pady=2, padx=(0, 10))
            campo = self._campo(identidade, var, 34)
            campo.configure(bg=t.fundo)
            campo.grid(row=linha, column=1, sticky="w", pady=2, ipady=2)
            if linha == 0:
                campo.focus_set()
        self._rotulo(identidade, "História (opcional)", fraco=True).grid(row=2, column=0, sticky="nw", pady=2, padx=(0, 10))
        caixa_historia = tk.Text(identidade, bg=t.fundo, fg=t.texto, insertbackground=t.texto, font=self.f["serif"],
                                 relief="flat", width=40, height=3, wrap="word", highlightthickness=1,
                                 highlightbackground=t.borda, highlightcolor=t.ouro)
        caixa_historia.grid(row=2, column=1, sticky="we", pady=2)
        contador = self._rotulo(identidade, "", fraco=True, fonte="pequena")
        contador.grid(row=3, column=1, sticky="w")

        def texto_historia() -> str:
            return caixa_historia.get("1.0", "end").strip()

        def contar(_e=None) -> None:
            n = len(texto_historia())
            contador.configure(text=f"{n}/{TAMANHO_MAX_HISTORIA} — o Mestre usa a história para dar ganchos "
                                    "à aventura" + ("  (o excesso será cortado)" if n > TAMANHO_MAX_HISTORIA else ""))

        caixa_historia.bind("<KeyRelease>", contar)
        contar()

        classe = tk.StringVar(value="")
        atributos = regras.iniciais()
        botoes_de_classe: dict[str, tk.Button] = {}
        if regras.classes:
            quadro_classe = self._cartao(tela)
            quadro_classe.pack(fill="x", pady=(8, 0))
            linha_classe = tk.Frame(quadro_classe, bg=t.painel)
            linha_classe.pack(fill="x")
            self._rotulo(linha_classe, regras.rotulo_da_classe.upper(), fonte="mono_negrito", fg=t.ouro).pack(side="left")
            artigo = "um papel: ele" if regras.rotulo_da_classe == "papel" else "uma classe: ela"
            desc_classe = self._rotulo(quadro_classe, f"Escolha {artigo} sugere os atributos (você pode ajustar).",
                                       fraco=True, quebra=True, desconto=40)

            def escolher_classe(chave: str | None = None) -> None:
                if chave is not None:
                    classe.set(chave)
                atributos.clear()
                atributos.update(regras.iniciais(classe.get()))
                desc_classe.configure(text=regras.descricao_da_classe(classe.get()))
                for k, b in botoes_de_classe.items():
                    b.principal = k == classe.get()
                    self._vestir_botao(b)
                atualizar()

            for chave, nome_classe in regras.classes.items():
                b = self._botao(linha_classe, nome_classe, lambda c=chave: escolher_classe(c))
                b.pack(side="left", padx=(10, 0))
                botoes_de_classe[chave] = b
            desc_classe.pack(fill="x", pady=(6, 0))

        # atributos e itens: lado a lado quando há largura, um embaixo do outro quando não há
        colunas = tk.Frame(tela, bg=t.fundo)
        colunas.pack(fill="x", pady=(8, 0))
        col_attr = self._cartao(colunas)
        col_itens = self._cartao(colunas)

        def arrumar_colunas(largura: int) -> None:
            lado_a_lado = largura >= 820
            col_attr.grid(row=0, column=0, sticky="nsew")
            col_itens.grid(row=0 if lado_a_lado else 1, column=1 if lado_a_lado else 0, sticky="nsew",
                           padx=(10 if lado_a_lado else 0, 0), pady=(0 if lado_a_lado else 8, 0))
            colunas.columnconfigure(0, weight=1)
            colunas.columnconfigure(1, weight=1 if lado_a_lado else 0)

        self.area.ao_mudar_largura(arrumar_colunas)

        self._rotulo(col_attr, regras.titulo_dos_atributos(), fonte="mono_negrito", fg=t.ouro).grid(
            row=0, column=0, columnspan=5, sticky="w", pady=(0, 4))
        valores: dict[str, tk.Label] = {}

        def mudar(a: str, delta: int) -> None:
            novo = atributos.get(a, regras.minimo) + delta
            if not regras.minimo <= novo <= regras.maximo:
                return
            teste = dict(atributos, **{a: novo})
            if regras.custo(teste) <= regras.pontos:
                atributos[a] = novo
                self._som("clique")
                atualizar()

        for n, a in enumerate(regras.atributos, start=1):
            self._rotulo(col_attr, regras.nomes[a]).grid(row=n, column=0, sticky="w")
            menos = self._botao(col_attr, "-", lambda a=a: mudar(a, -1))
            menos.configure(padx=8, width=2)
            menos.grid(row=n, column=1, padx=(10, 2), pady=1)
            valores[a] = self._rotulo(col_attr, "", fonte="mono_negrito", width=7, anchor="center")
            valores[a].grid(row=n, column=2)
            mais = self._botao(col_attr, "+", lambda a=a: mudar(a, +1))
            mais.configure(padx=8, width=2)
            mais.grid(row=n, column=3, padx=2, pady=1)
            self._rotulo(col_attr, regras.dicas[a], fraco=True, fonte="pequena").grid(row=n, column=4, sticky="w", padx=8)
        restantes = self._rotulo(col_attr, "", fonte="mono_negrito")
        restantes.grid(row=len(regras.atributos) + 1, column=0, columnspan=5, sticky="w", pady=(6, 0))
        derivados = self._rotulo(col_attr, "", fraco=True)
        derivados.grid(row=len(regras.atributos) + 2, column=0, columnspan=5, sticky="w")

        self._rotulo(col_itens, f"ITENS INICIAIS (escolha {regras.n_itens})", fonte="mono_negrito", fg=t.ouro).grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 4))
        itens_vars = {i: tk.BooleanVar(value=False) for i in regras.itens}
        for n, item in enumerate(regras.itens):
            self._escolha(col_itens, itens_vars[item], True, item, comando=lambda: atualizar(), forma="caixa",
                          fonte="mono").grid(row=1 + n // 2, column=n % 2, sticky="we", padx=(0, 6), pady=1)
        col_itens.columnconfigure(0, weight=1, uniform="itens")
        col_itens.columnconfigure(1, weight=1, uniform="itens")
        problemas = self._rotulo(tela, "", fg=t.erro, quebra=True)
        problemas.pack(fill="x", pady=(8, 0))

        def escolhidos() -> list[str]:
            return [i for i, v in itens_vars.items() if v.get()]

        def atualizar() -> None:
            for a, lbl in valores.items():
                lbl.configure(text=regras.valor_exibido(atributos.get(a, regras.minimo)))
            falta = regras.pontos - regras.custo(atributos)
            restantes.configure(text=f"Pontos restantes: {falta} (total {regras.pontos})",
                                fg=t.erro if falta < 0 else (t.ouro if falta else t.texto))
            derivados.configure(text=regras.derivados(atributos, classe.get()))
            lista = regras.problemas(nome.get(), atributos, escolhidos(), classe.get())
            problemas.configure(text=("Falta: " + "; ".join(lista)) if lista else "")
            b_criar.configure(state="disabled" if lista else "normal")

        def aleatorio() -> None:
            d = regras.aleatorio()
            nome.set(d["nome"])
            conceito.set(d["conceito"])
            caixa_historia.delete("1.0", "end")
            caixa_historia.insert("1.0", d["historia"])
            contar()
            if d["classe"]:
                escolher_classe(d["classe"])
            atributos.clear()
            atributos.update(d["atributos"])
            for i, v in itens_vars.items():
                v.set(i in d["itens"])
            atualizar()

        def criar() -> None:
            try:
                ficha = regras.criar(nome.get(), conceito.get(), atributos, escolhidos(), texto_historia(),
                                     classe.get())
            except ValueError:
                atualizar()
                return
            self.tela_cenario(ficha, escolhidos())

        botoes = tk.Frame(tela, bg=t.fundo)
        botoes.pack(fill="x", pady=(10, 0))
        b_criar = self._botao(botoes, "Criar personagem", criar, principal=True)
        b_criar.pack(side="right")
        self._botao(botoes, "Aleatório", aleatorio).pack(side="right", padx=8)
        self._botao(botoes, "Voltar", self.tela_inicio).pack(side="left")
        if self.partida_ativa:
            self._botao(botoes, "Voltar ao jogo", self.mostrar_jogo).pack(side="left", padx=(8, 0))
        self._botao(botoes, "Carregar partida salva", self.abrir_carregar).pack(side="left", padx=8)
        nome.trace_add("write", lambda *_: atualizar())
        atualizar()

    # =========================================================== cenário

    def tela_cenario(self, ficha: FichaPersonagem, itens: list[str]) -> None:
        tela = self._nova_tela(NOMES_SISTEMAS[ficha.sistema])
        t = self.t
        self._rotulo(tela, "Onde a história começa?", fonte="titulo").pack(anchor="w")
        aviso = self._rotulo(tela, "", fraco=True, quebra=True)
        aviso.pack(fill="x", pady=(6, 6))
        lista = tk.Frame(tela, bg=t.fundo)
        lista.pack(fill="x")
        escolha = EscolhaDeCenario(self.gerador, historia_personagem=ficha.historia, sistema=ficha.sistema)
        selecionado = tk.IntVar(value=0)

        botoes = tk.Frame(tela, bg=t.fundo)
        botoes.pack(fill="x", pady=(14, 0))
        b_comecar = self._botao(botoes, "Começar", lambda: self.iniciar_partida(
            ficha, itens, escolha.escolher(selecionado.get())), principal=True)
        b_comecar.pack(side="right")
        b_rolar = self._botao(botoes, "Rolar de novo", lambda: gerar(True))
        b_rolar.pack(side="right", padx=8)
        self._botao(botoes, "Voltar", self.tela_personagem).pack(side="left")

        def mostrar(opcoes, _s) -> None:
            if not lista.winfo_exists():
                return
            for w in lista.winfo_children():
                w.destroy()
            selecionado.set(0)
            for i, c in enumerate(opcoes):
                self._escolha(lista, selecionado, i, c.titulo, f"começa em: {c.local_inicial}\n{c.resumo}").pack(
                    fill="x", pady=4)
            reserva = ("  (parte das opções veio da reserva: o modelo não respondeu no formato esperado)"
                       if escolha.usou_reserva else "")
            aviso.configure(text="Escolha o cenário (decisão do jogador principal)." + reserva)
            b_comecar.configure(state="normal")
            b_rolar.configure(text=f"Rolar de novo ({escolha.rerolagens_restantes} restante(s))",
                              state="normal" if escolha.rerolagens_restantes > 0 else "disabled")

        def falhou(msg) -> None:
            if aviso.winfo_exists():
                aviso.configure(text=f"Erro ao gerar cenários: {msg}", fg=t.erro)

        def gerar(rolar: bool = False) -> None:
            aviso.configure(text="Gerando cenários com o modelo… (a primeira vez espera o modelo carregar)", fg=t.fraco)
            for w in lista.winfo_children():
                w.destroy()
            cv = tk.Canvas(lista, bg=t.fundo, highlightthickness=0, height=170)
            cv.pack(fill="x", pady=10)
            efeitos.Carregando(cv, "O Mestre imagina três lugares para começar", animar=not self.leve)
            b_comecar.configure(state="disabled")
            b_rolar.configure(state="disabled")
            self._em_segundo_plano(escolha.rolar_de_novo if rolar else escolha.gerar_opcoes,
                                   ao_terminar=mostrar, ao_falhar=falhou)

        gerar()

    # ================================================ salvar / carregar

    def salvar_partida(self) -> None:
        if not (self.partida_ativa and self.loop) or self.pendentes or not self.na_tela_jogo:
            return
        PASTA_PARTIDAS.mkdir(parents=True, exist_ok=True)
        nome = "".join(c for c in self.loop.estado.ficha.nome if c.isalnum()) or "partida"
        caminho = PASTA_PARTIDAS / f"{nome}_{datetime.now():%Y%m%d_%H%M%S}.json"
        try:
            self.loop.estado.salvar(caminho)
        except OSError as erro:
            self._falha_padrao(f"Não consegui salvar: {erro}")
            return
        self._som("salvar")
        self._escrever(f"[partida salva em {caminho}]", "estado")

    def abrir_carregar(self) -> None:
        if self.pendentes:
            return
        tela = self._nova_tela()
        t = self.t
        self._rotulo(tela, "Carregar partida", fonte="titulo").pack(anchor="w")
        self._rotulo(tela, f"Partidas salvas em {PASTA_PARTIDAS}", fraco=True, quebra=True).pack(fill="x", pady=(4, 10))
        arquivos = sorted(PASTA_PARTIDAS.glob("*.json"), key=lambda a: a.stat().st_mtime, reverse=True) \
            if PASTA_PARTIDAS.exists() else []
        mostradas = 0
        for arquivo in arquivos[:12]:
            try:
                estado = EstadoDoMundo.carregar(arquivo)
            except Exception:
                continue  # arquivo corrompido ou de versão antiga
            mostradas += 1
            quando = datetime.fromtimestamp(arquivo.stat().st_mtime).strftime("%d/%m %H:%M")
            cenario = estado.cenario.titulo if estado.cenario else "—"
            linha = self._cartao(tela)
            linha.pack(fill="x", pady=3)
            self._botao(linha, "Continuar", lambda e=estado: self.continuar_partida(e), principal=True).pack(side="right")
            estilo = NOMES_SISTEMAS.get(estado.ficha.sistema, estado.ficha.sistema)
            self._rotulo(linha, f"{estado.ficha.nome} · {cenario}", fonte="serif_negrito",
                         fg=temas.tema_de(estado.ficha.sistema).acento).pack(anchor="w")
            self._rotulo(linha, f"{estilo} · {len(estado.historico_turnos)} turnos · {quando}", fraco=True).pack(anchor="w")
        if not mostradas:
            self._rotulo(tela, "Nenhuma partida salva ainda.", fraco=True).pack(fill="x")
        botoes = tk.Frame(tela, bg=t.fundo)
        botoes.pack(fill="x", pady=(14, 0))
        voltar = self.mostrar_jogo if self.partida_ativa else self.tela_inicio
        self._botao(botoes, "Voltar", voltar).pack(side="left")

    def continuar_partida(self, estado: EstadoDoMundo) -> None:
        """Retoma uma partida salva: a memória de longo prazo vem junto (histórico completo)."""
        self.loop = criar_agente(self.args.agente, gerador=self.gerador, estado=estado, jornada=GrafoDaJornada())
        self.partida_ativa = True
        self.sistema = self._estilo_escolhido = estado.ficha.sistema
        self.ultimo_tempo = None
        self._limpar_log()
        self.mostrar_jogo()
        if estado.cenario:
            self._escrever(estado.cenario.titulo, "titulo")
        anteriores = estado.historico_turnos[-15:]
        if len(estado.historico_turnos) > len(anteriores):
            self._escrever(f"[… {len(estado.historico_turnos) - len(anteriores)} turnos anteriores guardados na memória]",
                           "sistema")
        for t in anteriores:
            if t["entrada"] != "(abertura)":
                self._escrever(f"> {t['entrada']}", "jogador")
            for teste in t.get("testes", []):
                self._escrever(f"[dados] {Teste(**teste).descricao()}", "dado")
            self._escrever(t["narrativa"], "narrativa")
        self._escrever("[partida carregada — continue de onde parou]", "estado")

    # ============================================================== jogo

    def _gerador_do_estilo(self, estilo: str) -> str:
        """
        Fase 2: se existe um modelo ajustado (LoRA) para este estilo e esta base, usa-o.
        Devolve uma linha para o log ("" se nada mudou).
        """
        base = getattr(self, "_gerador_base", None) or self.gerador
        if not self.args.lora:
            # Na avaliação (Rodadas 9 e 10) os modelos ajustados acertaram MENOS decisões de estado que o
            # modelo base (18/25 e 17/25 contra 20/25 e 21/25) e o ganho de estilo não foi significativo.
            # O jogo usa o modelo base; --lora liga a troca automática para demonstrar a Fase 2.
            return ""
        if not isinstance(base, BackendOllama):
            return ""  # modelo online ou simulado: não há LoRA local
        lora = sel.lora_instalado(base.cliente, estilo, base.modelo)
        if not lora:
            if self.gerador is not base:
                self._usar_gerador(base, base.modelo, base=False)
            return f"[estilo: modelo base {base.modelo} — nenhum ajuste fino (LoRA) instalado para este estilo]"
        try:
            self._usar_gerador(self._fabrica(lora), f"{base.modelo} + LoRA {estilo}", base=False)
        except ErroDeBackend:
            return ""
        return f"[estilo: usando o modelo ajustado {lora} (LoRA sobre {base.modelo})]"

    def iniciar_partida(self, ficha: FichaPersonagem, itens: list[str], cenario: Cenario) -> None:
        aviso_modelo = self._gerador_do_estilo(ficha.sistema)
        estado = EstadoDoMundo(ficha=ficha, inventario_jogador=list(itens))
        self.loop = criar_agente(self.args.agente, gerador=self.gerador, estado=estado, jornada=GrafoDaJornada())
        self.partida_ativa = True
        self.sistema = self._estilo_escolhido = ficha.sistema
        self.ultimo_tempo = None
        self._limpar_log()
        self.mostrar_jogo()
        self._escrever(cenario.titulo, "titulo")
        if aviso_modelo:
            self._escrever(aviso_modelo, "sistema")
        espera = self._mostrar_carregando("Preparando a cena de abertura")

        def abertura(narrativa, segundos) -> None:
            espera()
            self.ultimo_tempo = segundos
            self._som("abertura")
            self._escrever(narrativa, "narrativa", falar=True)

        def falhou(msg) -> None:
            espera()
            self._falha_padrao(msg)

        self._em_segundo_plano(self.loop.iniciar_cenario, (cenario,), abertura, falhou)

    def enviar(self) -> None:
        if self.pendentes or not self.partida_ativa or not self.na_tela_jogo or self.loop.estado.fim_de_jogo:
            return
        texto = self.entrada.get().strip()
        if not texto:
            return
        self.entrada.lembrar(texto)
        self.entrada.delete(0, "end")
        self._terminar_digitacao()
        self._escrever(f"> {texto}", "jogador")
        # o sistema rola ANTES de gerar: o dado gira enquanto o modelo escreve
        testes = self.loop.rolar_teste(texto)
        if testes:
            self._mostrar_dado(testes[0])
        else:
            self._som("enviar")
        self._em_segundo_plano(self.loop.processar_turno, (texto, testes), self._turno_concluido)

    def _turno_concluido(self, turno, segundos) -> None:
        self.ultimo_tempo = segundos
        if isinstance(self.gerador, BackendComCota):
            gravar_config(self.config)
        for t in getattr(turno, "testes", []):
            self._escrever(f"[dados] {Teste(**t).descricao()}", "dado")
            if t.get("tipo") == "sanidade":
                self._mostrar_dado(t)  # o teste de Sanidade só existe depois da narração
        self._escrever(turno.narrativa_gerada, "narrativa", falar=True)
        if self.detalhes:
            for linha in linhas_do_sistema(turno):
                self._escrever(f"[regras: {linha}]", "sistema")
        for r in turno.recusadas:
            self._escrever(f"[o sistema recusou: {r['motivo']}]", "erro")
        mudancas = mudancas_do_turno(turno.atualizacoes_aplicadas, com_motivos=self.detalhes)
        if not self.detalhes:  # sem os detalhes, o que a cena só mostrou (objetos) não vira linha
            mudancas = [m for m in mudancas if not m[0].startswith("Na cena:")]
        if mudancas:
            pedacos: list[tuple[str, str]] = []
            for texto, tom, motivo in mudancas:
                pedacos.append(("  •  " if pedacos else "•  ", "motivo"))
                pedacos.append((texto, tom))
                if motivo:
                    pedacos.append((f" ({motivo})", "motivo"))
            self._escrever(pedacos, "estado")
        self._sons_do_turno(turno)
        fim = self.loop.estado.fim_de_jogo
        if fim:
            self._escrever(MENSAGENS_FIM[fim].format(nome=self.loop.estado.ficha.nome), "titulo")
            self._escrever("[fim de jogo — clique em Nova partida]", "estado")
        self._focar_entrada()

    def _sons_do_turno(self, turno) -> None:
        """Um som por turno, para o que mais pesa nele (a ficha, a reputação, a história)."""
        campos = {u.get("campo"): u.get("valor") for u in turno.atualizacoes_aplicadas}
        fim = self.loop.estado.fim_de_jogo if self.loop else None
        if fim == "concluida":
            self._som("vitoria")
        elif fim:
            self._som("morte")
        elif isinstance(campos.get("vida"), int) and campos["vida"] < 0:
            self._som("ferimento")
        elif isinstance(campos.get("sanidade"), int) and campos["sanidade"] < 0:
            self._som("abalo")
        elif isinstance(campos.get("reputacao_social"), int) and campos["reputacao_social"] < 0:
            self._som("reprovacao")
        elif "jornada_avanca" in campos:
            self._som("etapa")
        elif "inventario" in campos:
            self._som("item")
        elif isinstance(campos.get("vida"), int) and campos["vida"] > 0:
            self._som("cura")
        elif "localizacao" in campos:
            self._som("passos")
        else:
            self._som("resposta")


def main() -> None:
    parser = argparse.ArgumentParser(description="Interface gráfica do GM-Estilístico")
    parser.add_argument("--backend", choices=["ollama", "claude", "api", "mock"], default="ollama")
    parser.add_argument("--modelo-api", default="modelo-local",
                        help="com --backend api: nome do modelo no servidor compatível com a API da OpenAI")
    parser.add_argument("--url-api", default="http://localhost:1234/v1",
                        help="com --backend api: endereço /v1 do servidor (a chave, se houver, vai em GM_API_KEY)")
    parser.add_argument("--agente", choices=sorted(AGENTES), default=AGENTE_PADRAO,
                        help="v2 = formulário + regras (padrão); v1 = agente das Rodadas 1 a 11")
    parser.add_argument("--lora", action="store_true",
                        help="troca para o modelo ajustado (LoRA) do estilo, se instalado (Fase 2)")
    parser.add_argument("--modelo-ollama", default=None, help="pula a tela de escolha e usa este modelo")
    parser.add_argument("--servidor-ia", default=None,
                        help="endereço do Ollama de outro computador (ex.: http://192.168.0.10:11434)")
    parser.add_argument("--configurar", action="store_true", help="abre direto a configuração da IA")
    parser.add_argument("--contexto", type=int, default=None, help="num_ctx do Ollama (ex.: 2048 para GPUs de 4 GB)")
    parser.add_argument("--tokens-max", type=int, default=500)
    parser.add_argument("--partida-rapida", action="store_true", help="cria um personagem aleatório")
    parser.add_argument("--estilo", choices=sorted(NOMES_SISTEMAS), default=None,
                        help="estilo da história já escolhido (com --partida-rapida, o do personagem sorteado)")
    parser.add_argument("--leve", action="store_true",
                        help="Modo leve: sem animações, digitação e sons (para PCs mais fracos)")
    if "--tocar-ambiente" in sys.argv:  # o jogo chamando a si mesmo para tocar o laço de som ambiente (sons.py)
        raise SystemExit(sons.principal_do_ambiente(sys.argv))
    args = parser.parse_args()
    if args.servidor_ia:
        endereco = args.servidor_ia if "://" in args.servidor_ia else f"http://{args.servidor_ia}"
        if endereco.count(":") < 2:  # sem porta: usa a do Ollama
            endereco = endereco.rstrip("/") + ":11434"
        args.servidor_ia = endereco.rstrip("/")

    root = tk.Tk()
    app = AppGM(root, args)
    root.after(100, app.iniciar)
    root.mainloop()


if __name__ == "__main__":
    main()
