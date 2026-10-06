"""
Interface gráfica do protótipo GM-Estilístico (Tkinter).
==========================================================
Uma única janela, com telas que se substituem (sem janelas modais —
elas impediam a janela de voltar depois de minimizada):

    Configuração da IA -> Modelo -> Personagem -> Cenário -> Jogo

- Configuração da IA: detecta a máquina (GPU/RAM), classifica em
  Baixo/Médio/Alto/Muito alto, instala o Ollama se faltar e baixa o
  modelo indicado, com barra de progresso. Aparece sozinha quando não há
  Ollama ou modelo; também pelo botão "Configurar IA" ou --configurar.
- Modelo: escolha entre os modelos baixados, com dados da avaliação.
- Personagem: criação livre (nome, pontos de atributo, itens).
- Cenário: 3 opções geradas pelo modelo, até 2 novas rolagens.
- Jogo: narrativa + painel com ficha, local e inventário.

Uso:
    python interface_grafica.py                               # fluxo completo
    python interface_grafica.py --configurar                   # abre direto a configuração da IA
    python interface_grafica.py --modelo-ollama llama3:latest    # pula a escolha de modelo
    python interface_grafica.py --servidor-ia http://192.168.0.10:11434   # usa a IA de outro PC
    python interface_grafica.py --partida-rapida               # personagem aleatório
    python interface_grafica.py --backend mock                 # offline, sem LLM

Chamadas lentas (modelo, instalação) rodam em threads; o Tkinter não é
thread-safe, então as threads só postam funções numa fila que a janela
executa a cada 50 ms.
"""

from __future__ import annotations

import argparse
import os
import queue
import random
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk

import desenhos
import efeitos
import json
import pixelart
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
    MestreCansado,
)

# Abaixo do padrão do Ollama (0,8): texto mais previsível, com menos erros de conjugação.
TEMPERATURA_DO_JOGO = 0.5
# Sessão online (PCs sem GPU): cota estimada por sessão e descanso do Mestre.
COTA_ONLINE_TOKENS = 60_000
HORAS_DE_DESCANSO = 6
from gm_estilistico.narrativa import GrafoDaJornada
from gm_estilistico.sistemas import (
    BONUS_PROFICIENCIA,
    CLASSES,
    DESCRICOES_SISTEMAS,
    NOMES_SISTEMAS,
    SIGLAS_FANTASIA,
    TERROR,
    Teste,
    modificador,
)

# ---------------------------------------------------------------- paleta ---
BG = "#181310"          # madeira queimada / breu
BG_PAINEL = "#221b17"
TEXTO = "#e9dcc3"        # pergaminho à luz de vela
TEXTO_FRACO = "#9c8f78"
ACCENT = "#8c3b34"       # sangue seco
ACCENT_FRIO = "#4f6a5c"  # verde doentio (o "cósmico")
ERRO = "#c96b5a"

NOME_DO_JOGO = "Call Me Master"  # nome de exibição; no TCC, o protótipo é o GM-Estilístico
# a pasta continua "GM-Estilistico" para não perder as partidas já salvas
PASTA_PARTIDAS = Path.home() / "GM-Estilistico" / "partidas"
ARQUIVO_CONFIG = Path.home() / "GM-Estilistico" / "config.json"  # preferências (Modo leve, som)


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

# O que o Agente v2 arrumou no turno sem pedir outra resposta ao modelo (ver gm_estilistico/agente.py).
CONSERTOS = {
    "memoria": "lembrou o que você já tinha dito",
    "reacao": "fez o mundo reagir",
    "local": "atualizou o lugar",
    "item": "pôs no inventário o que você pegou",
    "morte": "encerrou a história do personagem",
}

MENSAGENS_FIM = {
    "morto": "Seu corpo não resiste. A história de {nome} termina aqui.",
    "enlouquecido": "Algo em sua mente se parte de vez. {nome} não volta a ser quem era.",
    "concluida": "E assim termina a jornada de {nome}. Fim.",
}


def _fontes() -> dict[str, tkfont.Font]:
    serif = tkfont.Font(family="Georgia", size=12)
    if serif.actual("family").lower() != "georgia":  # sistema sem Georgia: usa serif genérica
        serif.configure(family="Times New Roman")
    return {
        "serif": serif,
        "serif_negrito": tkfont.Font(family=serif.actual("family"), size=12, weight="bold"),
        "titulo": tkfont.Font(family=serif.actual("family"), size=16, weight="bold"),
        "capa": tkfont.Font(family=serif.actual("family"), size=34, weight="bold"),
        "mono": tkfont.Font(family="Consolas", size=10),
        "mono_negrito": tkfont.Font(family="Consolas", size=10, weight="bold"),
    }


class AppGM:
    def __init__(self, root: tk.Tk, args: argparse.Namespace) -> None:
        self.root = root
        self.args = args
        self.fila: queue.Queue = queue.Queue()
        self.pendentes = 0
        self.f = _fontes()

        self.servidor = args.servidor_ia or instalador.HOST_PADRAO
        self.remoto = bool(args.servidor_ia)
        self.gpu = None
        self.nivel = sel.classificar_maquina(None)
        self.gerador = None
        self.nome_backend = "—"
        self.divisao_gpu = ""
        self.loop: LoopDeJogo | None = None
        self.partida_ativa = False
        self.sistema = TERROR  # estilo da história escolhido na criação de personagem
        self.ultimo_tempo: float | None = None
        self.tela_atual: tk.Frame | None = None
        self.na_tela_jogo = False
        self.chave_api = os.environ.get("ANTHROPIC_API_KEY", "")  # só em memória, nunca salva
        # Modo leve: sem animações, sem efeito de digitação e sem sons (PCs mais fracos).
        # Fica só o essencial: o modelo, as regras e o texto.
        self.config = ler_config()
        self.leve = bool(getattr(args, "leve", False) or self.config.get("modo_leve", False))
        self.som = efeitos.Som()
        self.som.ligado = bool(self.config.get("som", True))
        self._fila_escrita: list[tuple[str, str, bool]] = []
        self._digitando = None  # [texto, posição, tag] da narração sendo "falada"
        self._dado_canvas = None
        self._animacao_inicio = None

        root.title(NOME_DO_JOGO)
        try:
            self._icone = pixelart.icone_tk(tk)  # guardado: o Tk perde a imagem sem referência
            root.iconphoto(True, self._icone)
        except tk.TclError:
            pass  # sem ícone, o jogo abre do mesmo jeito
        root.configure(bg=BG)
        root.geometry("1180x720")
        root.minsize(760, 480)
        try:
            root.state("zoomed")  # abre maximizado (Windows)
        except tk.TclError:
            pass
        # barra de rolagem escura (a nativa do Windows é branca e não aceita cores)
        estilo = ttk.Style(root)
        try:
            estilo.theme_use("clam")
        except tk.TclError:
            pass
        estilo.configure("Escura.Vertical.TScrollbar", background="#3a302a", troughcolor=BG, bordercolor=BG,
                         lightcolor="#3a302a", darkcolor="#3a302a", arrowcolor=TEXTO_FRACO, gripcount=0,
                         relief="flat", arrowsize=12)
        estilo.map("Escura.Vertical.TScrollbar", background=[("active", "#5a4a3c"), ("disabled", BG)])

        # --- topo: botões empacotados primeiro (direita) para nunca sumirem
        topo = tk.Frame(root, bg=BG_PAINEL)
        topo.pack(fill="x", side="top")
        self.botoes_topo = []
        for texto, comando in (("Configurar IA", self.abrir_configuracao),
                               ("Trocar modelo", self.trocar_modelo),
                               ("Carregar", self.abrir_carregar),
                               ("Salvar", self.salvar_partida),
                               ("Exportar PDF", self.exportar_pdf),
                               ("Nova partida", self.nova_partida)):
            b = self._botao(topo, texto, comando)
            b.pack(side="right", padx=(0, 6), pady=4)
            self.botoes_topo.append(b)
        self.botao_som = self._botao(topo, "", self.alternar_som)
        self.botao_som.pack(side="right", padx=(0, 6), pady=4)
        self.botao_leve = self._botao(topo, "", self.alternar_leve)
        self.botao_leve.pack(side="right", padx=(0, 6), pady=4)
        self._rotular_preferencias()
        self.status = tk.Label(topo, text="", bg=BG_PAINEL, fg=TEXTO_FRACO, font=self.f["mono"],
                               anchor="w", padx=10, pady=6)
        self.status.pack(side="left", fill="x", expand=True)

        self.area = tk.Frame(root, bg=BG)
        self.area.pack(fill="both", expand=True)
        self._montar_tela_jogo()
        self._atualizar()
        root.after(50, self._checar_fila)

    # ============================================================ utilidades

    def _botao(self, pai, texto: str, comando, principal: bool = False) -> tk.Button:
        return tk.Button(
            pai, text=texto, command=comando, bg=ACCENT if principal else BG_PAINEL,
            fg=TEXTO if principal else TEXTO_FRACO, activebackground=ACCENT_FRIO,
            relief="flat", font=self.f["mono"], padx=14,
        )

    def _rotulo(self, pai, texto: str = "", fraco: bool = False, fonte: str = "mono", **kw) -> tk.Label:
        opcoes = dict(bg=BG, fg=TEXTO_FRACO if fraco else TEXTO, font=self.f[fonte],
                      justify="left", anchor="w")
        opcoes.update(kw)
        return tk.Label(pai, text=texto, **opcoes)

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
        self._escrever(f"[erro] {mensagem}", "erro")

    # ================================================================ telas

    def _nova_tela(self, subtitulo: str = "RPG com IA baseada em estilo literário", cabecalho: bool = True) -> tk.Frame:
        """Esconde o jogo, descarta a tela anterior e devolve um quadro vazio (abaixo do cabeçalho)."""
        self.tela_jogo.pack_forget()
        self.na_tela_jogo = False
        if self.tela_atual is not None:
            self.tela_atual.destroy()
        self.tela_atual = tk.Frame(self.area, bg=BG)
        self.tela_atual.pack(fill="both", expand=True)
        if not cabecalho:
            self._atualizar()
            return self.tela_atual
        cab = tk.Canvas(self.tela_atual, height=desenhos.ALTURA_CABECALHO, bg=BG, highlightthickness=0)
        cab.pack(fill="x")
        pincel = desenhos.PincelTk(cab)
        cab.bind("<Configure>", lambda e: desenhos.desenhar_cabecalho(
            pincel, e.width, desenhos.ALTURA_CABECALHO, NOME_DO_JOGO, subtitulo))
        conteudo = tk.Frame(self.tela_atual, bg=BG, padx=24, pady=12)
        conteudo.pack(fill="both", expand=True)

        def centralizar(evento, quadro=conteudo, tela=self.tela_atual) -> None:
            # telas largas: o conteúdo fica numa coluna central, não colado à esquerda
            if evento.widget is tela and quadro.winfo_exists():
                quadro.pack_configure(padx=max(0, (evento.width - 1180) // 2))

        self.tela_atual.bind("<Configure>", centralizar)
        self._atualizar()
        return conteudo

    def mostrar_jogo(self) -> None:
        if self.tela_atual is not None:
            self.tela_atual.destroy()
            self.tela_atual = None
        self.tela_jogo.pack(fill="both", expand=True)
        self.na_tela_jogo = True
        self._atualizar()

    def _montar_tela_jogo(self) -> None:
        self.tela_jogo = tk.Frame(self.area, bg=BG)
        rodape = tk.Frame(self.tela_jogo, bg=BG)
        rodape.pack(fill="x", side="bottom", padx=14, pady=(0, 14))
        self.botao_enviar = self._botao(rodape, "Enviar", self.enviar, principal=True)
        self.botao_enviar.pack(side="right")
        self.entrada = tk.Entry(rodape, bg=BG_PAINEL, fg=TEXTO, insertbackground=TEXTO,
                                disabledbackground=BG_PAINEL, disabledforeground=TEXTO_FRACO,
                                highlightthickness=1, highlightbackground="#3a302a", highlightcolor="#a8864f",
                                font=self.f["serif"], relief="flat")
        self.entrada.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 8))
        self.entrada.bind("<Return>", lambda _e: self.enviar())

        corpo = tk.Frame(self.tela_jogo, bg=BG)
        corpo.pack(fill="both", expand=True, padx=14, pady=(10, 6))
        self.painel = tk.Canvas(corpo, width=desenhos.LARGURA_FICHA, bg=BG, highlightthickness=0)
        self.painel.pack(side="right", fill="y", padx=(10, 0))
        self._pincel_ficha = desenhos.PincelTk(self.painel)
        self._altura_ficha = 560
        self.painel.bind("<Configure>", self._ao_redimensionar_ficha)
        self.log = tk.Text(corpo, bg=BG, fg=TEXTO, insertbackground=TEXTO, font=self.f["serif"],
                           wrap="word", relief="flat", padx=6, pady=6, state="disabled",
                           spacing2=4, highlightthickness=0, borderwidth=0, cursor="arrow")
        self.log.bind("<Button-1>", self._terminar_digitacao)
        self._margem_log = 6
        self.log.bind("<Configure>", self._ao_redimensionar_log)
        barra = ttk.Scrollbar(corpo, command=self.log.yview, style="Escura.Vertical.TScrollbar")
        self.log.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        self.log.tag_configure("narrativa", foreground=TEXTO, spacing3=10)
        self.log.tag_configure("titulo", foreground=ACCENT, font=self.f["serif_negrito"])
        self.log.tag_configure("jogador", foreground=ACCENT, font=self.f["serif_negrito"])
        self.log.tag_configure("estado", foreground=ACCENT_FRIO, font=self.f["mono"])
        self.log.tag_configure("erro", foreground=ERRO, font=self.f["mono"])

    LARGURA_DE_LEITURA = 980  # em telas largas, o texto fica numa coluna central (linhas legíveis)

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
        e, f = self.loop.estado, self.loop.estado.ficha
        return dict(nome=f.nome, conceito=f.conceito, vida=f.vida, vida_max=f.vida_max,
                    sanidade=f.sanidade, sanidade_max=f.sanidade_max, forca=f.forca,
                    agilidade=f.agilidade, intelecto=f.intelecto, reputacao=e.reputacao_social,
                    julgado=bool(e.flags_jogador.get("julgado")), local=e.localizacao_atual,
                    inventario=list(e.inventario_jogador), sistema=f.sistema, classe=f.nome_da_classe,
                    atributos=[(SIGLAS_FANTASIA[a], f.atributos[a]) for a in SIGLAS_FANTASIA if a in f.atributos],
                    crew=[dict(nome=c.nome, classe=c.nome_da_classe or c.papel, vida=c.vida, vida_max=c.vida_max,
                               sanidade=c.sanidade, sanidade_max=c.sanidade_max, atributos=c.linha_de_atributos())
                          for c in e.crew])

    def _desenhar_ficha(self) -> None:
        dados = self._dados_da_ficha()
        chave = (self._altura_ficha, repr(dados))
        if chave == getattr(self, "_ficha_desenhada", None):
            return  # nada mudou: não redesenha (isto é chamado a cada atualização da janela)
        self._ficha_desenhada = chave
        desenhos.desenhar_ficha(self._pincel_ficha, desenhos.LARGURA_FICHA, self._altura_ficha, dados)

    # ------------------------------------------------ preferências ---

    def _rotular_preferencias(self) -> None:
        self.botao_leve.configure(text=f"Modo leve: {'ligado' if self.leve else 'desligado'}")
        sem_audio = "" if self.som.disponivel else " (só no Windows)"
        self.botao_som.configure(text=f"Som: {'ligado' if self.som.ligado else 'desligado'}{sem_audio}",
                                 state="normal" if not self.leve else "disabled")

    def alternar_leve(self) -> None:
        self.leve = not self.leve
        self.config["modo_leve"] = self.leve
        gravar_config(self.config)
        self._rotular_preferencias()
        if self._digitando:
            self._terminar_digitacao()
        if self._animacao_inicio is not None:
            self._animacao_inicio.animar = not self.leve

    def alternar_som(self) -> None:
        self.som.ligado = not self.som.ligado
        self.config["som"] = self.som.ligado
        gravar_config(self.config)
        self._rotular_preferencias()

    def _som(self, nome: str) -> None:
        if not self.leve:
            self.som.tocar(nome)

    # ------------------------------------------------- log / narração ---

    def _escrever(self, texto: str, tag: str, falar: bool = False) -> None:
        """
        Acrescenta ao log, em ordem. falar=True: a narração aparece letra a letra
        com a "voz" do Mestre (desligado no Modo leve). O que vem depois espera.
        """
        self._fila_escrita.append((texto, tag, falar and not self.leve))
        if not self._digitando:
            self._processar_escrita()

    def _inserir(self, texto: str, tag: str, separar: bool = True) -> None:
        self.log.configure(state="normal")
        if separar and self.log.index("end-1c") != "1.0":
            self.log.insert("end", "\n\n")
        self.log.insert("end", texto, tag)
        self.log.configure(state="disabled")
        self.log.see("end")

    def _processar_escrita(self) -> None:
        while self._fila_escrita and not self._digitando:
            texto, tag, falar = self._fila_escrita.pop(0)
            if not falar:
                self._inserir(texto, tag)
                continue
            self._inserir("", tag)
            self._digitando = [texto, 0, tag]
            self.log.after(10, self._digitar)

    VELOCIDADE_DIGITACAO = 3  # caracteres a cada 22 ms (~135 por segundo)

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

    def _mostrar_carregando(self, titulo: str):
        """Tela de espera sobre o log (d20 girando + frases). Devolve a função que a fecha."""
        cv = tk.Canvas(self.log.master, bg="#120e0b", highlightthickness=1, highlightbackground="#c9a13a",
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
        cv = tk.Canvas(self.log.master, width=tam, height=tam, bg="#120e0b", highlightthickness=0)
        cv.place(relx=1.0, x=-desenhos.LARGURA_FICHA - 40, y=10, anchor="ne")
        self._dado_canvas = cv

        def sumir() -> None:
            cv.after(4500, lambda: cv.destroy() if cv.winfo_exists() else None)

        efeitos.AnimacaoDado(cv, teste, None if self.leve else self.som, ao_terminar=sumir)

    def _atualizar(self) -> None:
        divisao = f" ({self.divisao_gpu})" if self.divisao_gpu else ""
        tempo = f"  |  último turno: {self.ultimo_tempo:.1f} s" if self.ultimo_tempo is not None else ""
        etapa = f"  |  {self.loop.jornada.etapa_atual.value}" if self.loop else ""
        ocupado = "  |  trabalhando..." if self.pendentes else ""
        cota = ""
        if isinstance(self.gerador, BackendComCota):
            cota = f"  |  energia do Mestre: {100 * self.gerador.restante // max(1, self.gerador.limite)}%"
        self.status.configure(text=f"modelo: {self.nome_backend}{divisao}{tempo}{etapa}{cota}{ocupado}")

        estado = self.loop.estado if self.loop else None
        self._desenhar_ficha()
        pode_digitar = (self.na_tela_jogo and self.partida_ativa and not self.pendentes
                        and not (estado and estado.fim_de_jogo))
        self.entrada.configure(state="normal" if pode_digitar else "disabled")
        self.botao_enviar.configure(state="normal" if pode_digitar else "disabled",
                                    text="Aguarde" if self.pendentes and self.na_tela_jogo else "Enviar")
        e_ollama = self.args.backend == "ollama"
        for b in self.botoes_topo:
            pode = self.na_tela_jogo and not self.pendentes
            if b.cget("text") == "Configurar IA":
                pode = pode and e_ollama
            elif b.cget("text") == "Trocar modelo":
                pode = pode and self.args.backend not in ("mock", "api")
            elif b.cget("text") == "Carregar":
                pode = not self.pendentes
            b.configure(state="normal" if pode else "disabled")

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
        self._rotulo(tela, "Verificando a IA local...", fonte="serif").pack(anchor="w")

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
        self.divisao_gpu = "carregando..."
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
        self._rotulo(tela, "Configuração da IA", fonte="titulo").pack(anchor="w")

        if self.remoto:
            maquina = f"A IA roda em outro computador: {self.servidor}\n(instalação automática desativada)"
        else:
            gpu = (f"{self.gpu.nome} — {self.gpu.total_gb:.1f} GB de memória de vídeo" if self.gpu
                   else "nenhuma GPU NVIDIA detectada")
            ram = sel.memoria_ram_gb()
            maquina = (f"GPU: {gpu}\nRAM: {ram:.0f} GB\n" if ram else f"GPU: {gpu}\n") + \
                f"Nível desta máquina: {self.nivel.nome.upper()} ({self.nivel.descricao})"
        self._rotulo(tela, maquina, bg=BG_PAINEL, padx=12, pady=8).pack(fill="x", pady=(8, 8))

        estado_ollama = self._rotulo(tela, "Verificando o Ollama...", fraco=True)
        estado_ollama.pack(fill="x")

        self._rotulo(tela, "Modelo indicado por nível e alternativas (com o resultado da avaliação, quando houver):",
                     fonte="mono_negrito").pack(fill="x", pady=(10, 2))
        escolha = tk.StringVar(value=self.nivel.modelo_indicado)
        vistos: list[str] = []
        for nivel in sel.NIVEIS:
            marca = "   ← esta máquina" if nivel.nome == self.nivel.nome and not self.remoto else ""
            self._rotulo(tela, f"{nivel.nome} — {nivel.descricao}{marca}",
                         fraco=nivel.nome != self.nivel.nome).pack(fill="x", pady=(6, 0))
            for modelo in (nivel.modelo_indicado, *nivel.candidatos):
                if modelo in vistos:
                    self._rotulo(tela, f"      {sel.descrever_modelo(modelo)} (listado acima)", fraco=True).pack(fill="x")
                    continue
                vistos.append(modelo)
                tk.Radiobutton(tela, text=sel.descrever_modelo(modelo), variable=escolha, value=modelo,
                               bg=BG, fg=TEXTO, selectcolor=BG_PAINEL, activebackground=BG,
                               activeforeground=TEXTO, font=self.f["mono"], anchor="w").pack(fill="x", padx=20)

        # barra de progresso: um quadro dentro do outro, redimensionado por place()
        fundo = tk.Frame(tela, bg=BG_PAINEL, height=12, width=600)
        fundo.pack(anchor="w", pady=(14, 4))
        preenchida = tk.Frame(fundo, bg=ACCENT_FRIO)
        preenchida.place(x=0, y=0, relheight=1, relwidth=0)
        etapa = self._rotulo(tela, "", fraco=True)
        etapa.pack(fill="x")

        botoes = tk.Frame(tela, bg=BG)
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
        self._rotulo(tela, "Escolha do modelo", fonte="titulo").pack(anchor="w")
        opcoes, erro_local, gpu = [], "", None
        try:
            cliente = self._fabrica("llama3.2:3b").cliente
            gpu = None if self.remoto else self.gpu
            opcoes = sel.listar_opcoes(cliente, gpu)
        except Exception as erro:
            erro_local = str(erro)
        recomendado = sel.recomendar(opcoes) if opcoes else None

        if self.remoto:
            linha = f"IA local no servidor {self.servidor} (a GPU dele não é medida daqui)."
        elif self.gpu:
            linha = (f"GPU: {self.gpu.nome} — {self.gpu.total_gb:.1f} GB ({self.gpu.livre_gb:.1f} GB livres)  ·  "
                     f"nível {self.nivel.nome}\nO Ollama usa a GPU NVIDIA (CUDA) automaticamente; o que não "
                     "couber na memória de vídeo roda no processador, mais devagar.")
        else:
            linha = "Nenhuma GPU NVIDIA detectada: modelos locais rodarão no processador (mais lento)."
        self._rotulo(tela, linha, bg=BG_PAINEL, padx=12, pady=8).pack(fill="x", pady=(8, 4))

        if isinstance(self.gerador, BackendClaude):
            atual = f"online:{self.gerador.modelo}"
        elif isinstance(self.gerador, BackendOllama):
            atual = self.gerador.modelo
        else:
            atual = None
        padrao = recomendado.nome if recomendado else (opcoes[0].nome if opcoes else f"online:{next(iter(MODELOS_ONLINE))}")
        escolha = tk.StringVar(value=atual or padrao)

        self._rotulo(tela, "MODELOS LOCAIS (Ollama — gratuitos, rodam neste computador)",
                     fonte="mono_negrito").pack(fill="x", pady=(8, 0))
        if erro_local:
            self._rotulo(tela, f"Não consegui listar os modelos do Ollama: {erro_local}", fg=ERRO).pack(fill="x")
        for o in opcoes:
            marca = "   ★ RECOMENDADO PARA ESTA MÁQUINA" if recomendado and o.nome == recomendado.nome else ""
            if o.info and not o.info.recomendavel:
                marca = "   (não recomendado)"
            rotulo = f"{o.info.rotulo} ({o.nome}){marca}" if o.info else f"{o.nome}   (não avaliado)"
            tk.Radiobutton(tela, text=rotulo, variable=escolha, value=o.nome, bg=BG, fg=TEXTO,
                           selectcolor=BG_PAINEL, activebackground=BG, activeforeground=TEXTO,
                           font=self.f["mono_negrito"], anchor="w").pack(fill="x", pady=(6, 0))
            cabe = f"~{round(100 * o.fracao_gpu_estimada)}% na GPU (estimativa)" if gpu else "—"
            if o.info:
                detalhe = (f"acerto de estado: {o.info.acerto_texto} · {o.info.latencia_s:.1f} s/turno* · "
                           f"~{o.memoria_gb:.1f} GB · nesta máquina: {cabe}\n{o.info.resumo}")
            else:
                detalhe = f"sem dados da avaliação · ~{o.memoria_gb:.1f} GB · nesta máquina: {cabe}"
            self._rotulo(tela, detalhe, fraco=True, wraplength=820, padx=26).pack(fill="x")
        if opcoes:
            self._rotulo(tela, f"* medido em {sel.MAQUINA_DA_MEDICAO}. Em outra máquina o tempo muda.",
                         fraco=True).pack(fill="x", pady=(4, 0))

        self._rotulo(tela, "MODELOS ONLINE (Anthropic — precisam de internet e de chave de API; uso cobrado)",
                     fonte="mono_negrito").pack(fill="x", pady=(14, 0))
        for modelo_id, descricao in MODELOS_ONLINE.items():
            tk.Radiobutton(tela, text=f"{descricao} ({modelo_id})   (não avaliado)", variable=escolha,
                           value=f"online:{modelo_id}", bg=BG, fg=TEXTO, selectcolor=BG_PAINEL,
                           activebackground=BG, activeforeground=TEXTO, font=self.f["mono_negrito"],
                           anchor="w").pack(fill="x", pady=(6, 0))
        linha_chave = tk.Frame(tela, bg=BG)
        linha_chave.pack(fill="x", pady=(6, 0), padx=26)
        self._rotulo(linha_chave, "Chave de API:", fraco=True).pack(side="left")
        chave = tk.StringVar(value=self.chave_api)
        tk.Entry(linha_chave, textvariable=chave, show="•", bg=BG_PAINEL, fg=TEXTO, insertbackground=TEXTO,
                 font=self.f["mono"], relief="flat", width=48).pack(side="left", padx=8, ipady=3)
        self._rotulo(linha_chave, "(fica só na memória; não é salva)", fraco=True).pack(side="left")
        aviso = self._rotulo(tela, "", fg=ERRO)
        aviso.pack(fill="x", pady=(6, 0))

        def continuar() -> None:
            valor = escolha.get()
            if valor.startswith("online:"):
                self.chave_api = chave.get().strip()
                if not self.chave_api:
                    aviso.configure(text="Informe a chave de API para usar um modelo online.")
                    return
                self.escolher_online(valor.split(":", 1)[1])
            else:
                self.escolher_e_seguir(valor)

        botoes = tk.Frame(tela, bg=BG)
        botoes.pack(fill="x", pady=(10, 0))
        self._botao(botoes, "Continuar", continuar, principal=True).pack(side="right")
        if not self.remoto:
            self._botao(botoes, "Baixar outros modelos", self.tela_configuracao).pack(side="right", padx=8)
        if self.partida_ativa:
            self._botao(botoes, "Voltar ao jogo", self.mostrar_jogo).pack(side="left")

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

    # ======================================================== personagem

    def nova_partida(self) -> None:
        if not self.pendentes:
            self.tela_inicio()

    def tela_inicio(self) -> None:
        """Tela de título: o narrador antes da escolha; o personagem e o cenário mudam com o estilo."""
        if self.args.partida_rapida and not self.partida_ativa:
            self.tela_personagem()
            return
        tela = self._nova_tela(cabecalho=False)
        canvas = tk.Canvas(tela, bg="#0b0a12", highlightthickness=0, height=360)
        canvas.pack(fill="both", expand=True)
        animacao = pixelart.AnimacaoTk(
            canvas, "geral", NOME_DO_JOGO, "um Mestre de Jogo com IA, em mais de um estilo literário",
            fonte_titulo=self.f["capa"], fonte_sub=self.f["mono"], animar=not self.leve)
        self._animacao_inicio = animacao
        rodape = tk.Frame(tela, bg=BG, padx=24, pady=12)
        rodape.pack(fill="x")
        self._rotulo(rodape, "Escolha o estilo da história", fonte="titulo").pack(anchor="w")
        cartoes = tk.Frame(rodape, bg=BG)
        cartoes.pack(fill="x", pady=(6, 0))
        botoes_estilo = {}

        def escolher(chave: str) -> None:
            self.sistema = chave
            animacao.trocar(chave, NOMES_SISTEMAS[chave])
            for k, b in botoes_estilo.items():
                b.configure(bg=ACCENT if k == chave else BG_PAINEL, fg=TEXTO if k == chave else TEXTO_FRACO)
            b_criar.configure(state="normal")

        for chave, nome_estilo in NOMES_SISTEMAS.items():
            cartao = tk.Frame(cartoes, bg=BG)
            cartao.pack(side="left", fill="x", expand=True, padx=(0, 16))
            b = self._botao(cartao, nome_estilo, lambda c=chave: escolher(c))
            b.configure(font=self.f["serif_negrito"], pady=6)
            b.pack(fill="x")
            botoes_estilo[chave] = b
            self._rotulo(cartao, DESCRICOES_SISTEMAS[chave], fraco=True, wraplength=520).pack(fill="x", pady=(4, 0))

        botoes = tk.Frame(rodape, bg=BG)
        botoes.pack(fill="x", pady=(12, 0))
        b_criar = self._botao(botoes, "Criar personagem", self.tela_personagem, principal=True)
        b_criar.configure(state="disabled")
        b_criar.pack(side="right")
        if self.partida_ativa:
            self._botao(botoes, "Voltar ao jogo", self.mostrar_jogo).pack(side="left")
        self._botao(botoes, "Carregar partida salva", self.abrir_carregar).pack(side="left", padx=8)

    def tela_personagem(self) -> None:
        regras = pers.REGRAS[self.sistema]
        if self.args.partida_rapida and not self.partida_ativa:
            d = regras.aleatorio()
            self.tela_cenario(regras.criar(**d), d["itens"])
            return
        tela = self._nova_tela(NOMES_SISTEMAS[self.sistema])
        self._rotulo(tela, "Criação de personagem", fonte="titulo").pack(anchor="w", pady=(0, 6))

        # estilo da história: decide a ficha, as regras dos dados, os cenários e o prompt do Mestre
        estilos = tk.Frame(tela, bg=BG)
        estilos.pack(fill="x")
        self._rotulo(estilos, "Estilo da história:", fonte="mono_negrito").pack(side="left")
        var_sistema = tk.StringVar(value=self.sistema)

        def trocar_sistema() -> None:
            if var_sistema.get() != self.sistema:
                self.sistema = var_sistema.get()
                self.tela_personagem()

        for chave, nome_estilo in NOMES_SISTEMAS.items():
            tk.Radiobutton(estilos, text=nome_estilo, variable=var_sistema, value=chave, command=trocar_sistema,
                           bg=BG, fg=TEXTO, selectcolor=BG_PAINEL, activebackground=BG, activeforeground=TEXTO,
                           font=self.f["mono"]).pack(side="left", padx=(10, 0))
        self._rotulo(tela, DESCRICOES_SISTEMAS[self.sistema], fraco=True).pack(fill="x", pady=(0, 6))

        grade = tk.Frame(tela, bg=BG)
        grade.pack(anchor="w", fill="x")
        nome, conceito = tk.StringVar(), tk.StringVar()
        for linha, (texto, var) in enumerate((("Nome", nome), ("Conceito (opcional)", conceito))):
            self._rotulo(grade, texto, fraco=True).grid(row=linha, column=0, sticky="w", pady=2)
            tk.Entry(grade, textvariable=var, bg=BG_PAINEL, fg=TEXTO, insertbackground=TEXTO,
                     font=self.f["serif"], relief="flat", width=30).grid(row=linha, column=1, sticky="w", pady=2)

        self._rotulo(grade, "História (opcional)", fraco=True).grid(row=2, column=0, sticky="nw", pady=2)
        caixa_historia = tk.Text(grade, bg=BG_PAINEL, fg=TEXTO, insertbackground=TEXTO, font=self.f["serif"],
                                 relief="flat", width=70, height=3, wrap="word")
        caixa_historia.grid(row=2, column=1, sticky="we", pady=2)
        contador = self._rotulo(grade, "", fraco=True)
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
        if regras.classes:
            linha_classe = tk.Frame(tela, bg=BG)
            linha_classe.pack(fill="x", pady=(8, 0))
            self._rotulo(linha_classe, "CLASSE", fonte="mono_negrito").pack(side="left")
            desc_classe = self._rotulo(tela, "Escolha uma classe: ela sugere os atributos (você pode ajustar).",
                                       fraco=True)

            def escolher_classe() -> None:
                atributos.clear()
                atributos.update(regras.iniciais(classe.get()))
                c = CLASSES[classe.get()]
                siglas = "/".join(SIGLAS_FANTASIA[a] for a in c.proficiencias)
                desc_classe.configure(text=f"{c.nome}: {c.descricao}. PV {c.pv_base} + CON. "
                                           f"Proficiência (+{BONUS_PROFICIENCIA}) em testes de {siglas}.")
                atualizar()

            for chave, nome_classe in regras.classes.items():
                tk.Radiobutton(linha_classe, text=nome_classe, variable=classe, value=chave, command=escolher_classe,
                               bg=BG, fg=TEXTO, selectcolor=BG_PAINEL, activebackground=BG, activeforeground=TEXTO,
                               font=self.f["mono"]).pack(side="left", padx=(10, 0))
            desc_classe.pack(fill="x")

        # atributos (esquerda) e itens (direita), lado a lado para caber em telas baixas
        colunas = tk.Frame(tela, bg=BG)
        colunas.pack(fill="x", pady=(8, 0))
        col_attr = tk.Frame(colunas, bg=BG)
        col_attr.pack(side="left", anchor="n")
        col_itens = tk.Frame(colunas, bg=BG)
        col_itens.pack(side="left", anchor="n", padx=(36, 0))

        titulo_attr = ("ATRIBUTOS (compra por pontos: 8 a 15)" if regras.classes else "ATRIBUTOS")
        self._rotulo(col_attr, titulo_attr, fonte="mono_negrito").grid(row=0, column=0, columnspan=5, sticky="w")
        valores: dict[str, tk.Label] = {}

        def mudar(a: str, delta: int) -> None:
            novo = atributos.get(a, regras.minimo) + delta
            if not regras.minimo <= novo <= regras.maximo:
                return
            teste = dict(atributos, **{a: novo})
            if regras.custo(teste) <= regras.pontos:
                atributos[a] = novo
                atualizar()

        for n, a in enumerate(regras.atributos, start=1):
            self._rotulo(col_attr, regras.nomes[a], fraco=True).grid(row=n, column=0, sticky="w")
            self._botao(col_attr, "−", lambda a=a: mudar(a, -1)).grid(row=n, column=1, padx=2, pady=1)
            valores[a] = self._rotulo(col_attr, "", fonte="mono_negrito", width=7, anchor="center")
            valores[a].grid(row=n, column=2)
            self._botao(col_attr, "+", lambda a=a: mudar(a, +1)).grid(row=n, column=3, padx=2, pady=1)
            self._rotulo(col_attr, regras.dicas[a], fraco=True).grid(row=n, column=4, sticky="w", padx=8)
        restantes = self._rotulo(col_attr, "", fonte="mono_negrito")
        restantes.grid(row=len(regras.atributos) + 1, column=0, columnspan=5, sticky="w", pady=(4, 0))
        derivados = self._rotulo(col_attr, "", fraco=True)
        derivados.grid(row=len(regras.atributos) + 2, column=0, columnspan=5, sticky="w")

        self._rotulo(col_itens, f"ITENS INICIAIS (escolha {regras.n_itens})", fonte="mono_negrito").grid(
            row=0, column=0, columnspan=2, sticky="w")
        itens_vars = {i: tk.BooleanVar(value=False) for i in regras.itens}
        for n, item in enumerate(regras.itens):
            tk.Checkbutton(col_itens, text=item, variable=itens_vars[item], command=lambda: atualizar(), bg=BG,
                           fg=TEXTO, selectcolor=BG_PAINEL, activebackground=BG, activeforeground=TEXTO,
                           font=self.f["mono"], anchor="w").grid(row=1 + n // 2, column=n % 2, sticky="w")
        problemas = self._rotulo(tela, "", fg=ERRO, wraplength=800)
        problemas.pack(fill="x", pady=(8, 0))

        def escolhidos() -> list[str]:
            return [i for i, v in itens_vars.items() if v.get()]

        def atualizar() -> None:
            for a, lbl in valores.items():
                v = atributos.get(a, regras.minimo)
                lbl.configure(text=f"{v} ({modificador(v):+d})" if regras.classes else str(v))
            falta = regras.pontos - regras.custo(atributos)
            restantes.configure(text=f"Pontos restantes: {falta} (total {regras.pontos})")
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
            classe.set(d["classe"])
            if d["classe"]:
                escolher_classe()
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

        botoes = tk.Frame(tela, bg=BG)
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
        tela = self._nova_tela()
        self._rotulo(tela, "Onde a história começa?", fonte="titulo").pack(anchor="w")
        aviso = self._rotulo(tela, "", bg=BG_PAINEL, padx=12, pady=8)
        aviso.pack(fill="x", pady=(8, 4))
        lista = tk.Frame(tela, bg=BG)
        lista.pack(fill="x")
        escolha = EscolhaDeCenario(self.gerador, historia_personagem=ficha.historia, sistema=ficha.sistema)
        selecionado = tk.IntVar(value=0)

        botoes = tk.Frame(tela, bg=BG)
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
                tk.Radiobutton(lista, text=c.titulo, variable=selecionado, value=i, bg=BG, fg=TEXTO,
                               selectcolor=BG_PAINEL, activebackground=BG, activeforeground=TEXTO,
                               font=self.f["serif_negrito"], anchor="w").pack(fill="x", pady=(10, 0))
                self._rotulo(lista, f"começa em: {c.local_inicial}\n{c.resumo}", fraco=True,
                             wraplength=820, padx=26).pack(fill="x")
            reserva = ("  (parte das opções veio da reserva: o modelo não respondeu no formato esperado)"
                       if escolha.usou_reserva else "")
            aviso.configure(text="Escolha o cenário (decisão do jogador principal)." + reserva)
            b_comecar.configure(state="normal")
            b_rolar.configure(text=f"Rolar de novo ({escolha.rerolagens_restantes} restante(s))",
                              state="normal" if escolha.rerolagens_restantes > 0 else "disabled")

        def falhou(msg) -> None:
            if aviso.winfo_exists():
                aviso.configure(text=f"Erro ao gerar cenários: {msg}")

        def gerar(rolar: bool = False) -> None:
            aviso.configure(text="Gerando cenários com o modelo... (a primeira vez espera o modelo carregar)")
            for w in lista.winfo_children():
                w.destroy()
            cv = tk.Canvas(lista, bg=BG, highlightthickness=0, height=170)
            cv.pack(fill="x", pady=10)
            efeitos.Carregando(cv, "O Mestre imagina três lugares para começar", animar=not self.leve)
            b_comecar.configure(state="disabled")
            b_rolar.configure(state="disabled")
            self._em_segundo_plano(escolha.rolar_de_novo if rolar else escolha.gerar_opcoes,
                                   ao_terminar=mostrar, ao_falhar=falhou)

        gerar()

    # ================================================ salvar / carregar

    def salvar_partida(self) -> None:
        if not (self.partida_ativa and self.loop) or self.pendentes:
            return
        PASTA_PARTIDAS.mkdir(parents=True, exist_ok=True)
        nome = "".join(c for c in self.loop.estado.ficha.nome if c.isalnum()) or "partida"
        caminho = PASTA_PARTIDAS / f"{nome}_{datetime.now():%Y%m%d_%H%M%S}.json"
        try:
            self.loop.estado.salvar(caminho)
        except OSError as erro:
            self._falha_padrao(f"Não consegui salvar: {erro}")
            return
        self._escrever(f"[partida salva em {caminho}]", "estado")

    def abrir_carregar(self) -> None:
        if self.pendentes:
            return
        tela = self._nova_tela()
        self._rotulo(tela, "Carregar partida", fonte="titulo").pack(anchor="w")
        self._rotulo(tela, f"Partidas salvas em {PASTA_PARTIDAS}", fraco=True).pack(fill="x", pady=(4, 10))
        arquivos = sorted(PASTA_PARTIDAS.glob("*.json"), key=lambda a: a.stat().st_mtime, reverse=True) \
            if PASTA_PARTIDAS.exists() else []
        if not arquivos:
            self._rotulo(tela, "Nenhuma partida salva ainda.", fraco=True).pack(fill="x")
        for arquivo in arquivos[:12]:
            try:
                estado = EstadoDoMundo.carregar(arquivo)
            except Exception:
                continue  # arquivo corrompido ou de versão antiga
            quando = datetime.fromtimestamp(arquivo.stat().st_mtime).strftime("%d/%m %H:%M")
            cenario = estado.cenario.titulo if estado.cenario else "—"
            linha = tk.Frame(tela, bg=BG)
            linha.pack(fill="x", pady=3)
            self._rotulo(linha, f"{estado.ficha.nome} · {cenario} · {len(estado.historico_turnos)} turnos · {quando}"
                         ).pack(side="left")
            self._botao(linha, "Continuar", lambda e=estado: self.continuar_partida(e)).pack(side="right")
        botoes = tk.Frame(tela, bg=BG)
        botoes.pack(fill="x", pady=(14, 0))
        voltar = self.mostrar_jogo if self.partida_ativa else self.tela_inicio
        self._botao(botoes, "Voltar", voltar).pack(side="left")

    def continuar_partida(self, estado: EstadoDoMundo) -> None:
        """Retoma uma partida salva: a memória de longo prazo vem junto (histórico completo)."""
        self.loop = criar_agente(self.args.agente, gerador=self.gerador, estado=estado, jornada=GrafoDaJornada())
        self.partida_ativa = True
        self.ultimo_tempo = None
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.mostrar_jogo()
        if estado.cenario:
            self._escrever(estado.cenario.titulo, "titulo")
        anteriores = estado.historico_turnos[-15:]
        if len(estado.historico_turnos) > len(anteriores):
            self._escrever(f"[… {len(estado.historico_turnos) - len(anteriores)} turnos anteriores guardados na memória]",
                           "estado")
        for t in anteriores:
            if t["entrada"] != "(abertura)":
                self._escrever(f"> {t['entrada']}", "jogador")
            for teste in t.get("testes", []):
                self._escrever(f"[dados] {Teste(**teste).descricao()}", "estado")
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
        self.ultimo_tempo = None
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.mostrar_jogo()
        self._escrever(cenario.titulo, "titulo")
        if aviso_modelo:
            self._escrever(aviso_modelo, "estado")
        self._escrever("[preparando a cena de abertura...]", "estado")
        espera = self._mostrar_carregando("Preparando a cena de abertura")

        def abertura(narrativa, segundos) -> None:
            espera()
            self.ultimo_tempo = segundos
            self._escrever(narrativa, "narrativa", falar=True)

        def falhou(msg) -> None:
            espera()
            self._falha_padrao(msg)

        self._em_segundo_plano(self.loop.iniciar_cenario, (cenario,), abertura, falhou)

    def enviar(self) -> None:
        if self.pendentes or not self.partida_ativa:
            return
        texto = self.entrada.get().strip()
        if not texto:
            return
        self.entrada.delete(0, "end")
        self._terminar_digitacao()
        self._escrever(f"> {texto}", "jogador")
        # o sistema rola ANTES de gerar: o dado gira enquanto o modelo escreve
        testes = self.loop.rolar_teste(texto)
        if testes:
            self._mostrar_dado(testes[0])
        self._em_segundo_plano(self.loop.processar_turno, (texto, testes), self._turno_concluido)

    def _turno_concluido(self, turno, segundos) -> None:
        self.ultimo_tempo = segundos
        if isinstance(self.gerador, BackendComCota):
            gravar_config(self.config)
        for t in getattr(turno, "testes", []):
            self._escrever(f"[dados] {Teste(**t).descricao()}", "estado")
            if t.get("tipo") == "sanidade":
                self._mostrar_dado(t)  # o teste de Sanidade só existe depois da narração
        self._escrever(turno.narrativa_gerada, "narrativa", falar=True)
        if turno.regenerado:
            self._escrever("[sistema: a 1ª resposta violou uma regra do mundo e o modelo reescreveu o turno]",
                           "estado")
        consertos = [CONSERTOS[c] for c in getattr(turno, "consertos", []) if c in CONSERTOS]
        if consertos:
            self._escrever(f"[sistema: a regra completou a cena — {'; '.join(consertos)}]", "estado")
        for r in turno.recusadas:
            self._escrever(f"[sistema recusou: {r['motivo']}]", "erro")
        if turno.atualizacoes_aplicadas:
            resumo = "; ".join(f"{u.get('campo')} -> {u.get('valor')} ({u.get('motivo', '')})"
                               for u in turno.atualizacoes_aplicadas)
            self._escrever(f"[estado atualizado: {resumo}]", "estado")
        fim = self.loop.estado.fim_de_jogo
        if fim:
            self._escrever(MENSAGENS_FIM[fim].format(nome=self.loop.estado.ficha.nome), "titulo")
            self._escrever("[fim de jogo — clique em Nova partida]", "estado")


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
    parser.add_argument("--leve", action="store_true",
                        help="Modo leve: sem animações, digitação e sons (para PCs mais fracos)")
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
