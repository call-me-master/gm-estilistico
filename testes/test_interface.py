"""
Teste de fumaça da interface gráfica (a janela de verdade, do título ao jogo, nos três estilos)
================================================================================================
Abre a janela do jogo com o gerador simulado (sem Ollama), percorre as telas como um jogador faria e
confere que nada quebra: nenhuma exceção num evento do Tk, o tema troca com o estilo, a ficha e a faixa
da cena acompanham o estado, a janela se reorganiza quando encolhe e a partida salva volta a abrir.

Não roda por padrão (abre uma janela e leva uns 20 segundos). Para rodar:

    Windows (PowerShell, o terminal do VS Code), duas linhas:
                     $env:GM_TESTE_GUI = "1"
                     python -m unittest discover -s testes -p "test_interface.py" -v
    Windows (cmd):   set GM_TESTE_GUI=1 && python -m unittest discover -s testes -p "test_interface.py" -v
    Linux:           GM_TESTE_GUI=1 xvfb-run -a python -m unittest discover -s testes -p "test_interface.py" -v

Não confere se a tela está BONITA nem os sons: isso é com os olhos e os ouvidos de quem joga.
"""

from __future__ import annotations

import argparse
import os
import tempfile
import time
import traceback
import unittest
import unittest.mock
from pathlib import Path

try:
    import tkinter as tk
except ImportError:  # Python sem Tk (servidores)
    tk = None

LIGADO = os.environ.get("GM_TESTE_GUI") == "1"
ACOES = {
    "terror": ("Olho ao redor com atenção.", "Eu mastigo a pedra.", "Ataco o vulto com tudo o que tenho."),
    "fantasia": ("Olho ao redor com atenção.", "Xingo o guarda.", "Tento arrombar o portão com o ombro."),
    "cyberpunk": ("Olho ao redor do bar.", "Soco o segurança.", "Tento hackear o painel da porta."),
}
DADO = {"terror": "d100", "fantasia": "d20", "cyberpunk": "d10"}


def _args(**kw) -> argparse.Namespace:
    base = dict(backend="mock", modelo_api="x", url_api="x", agente="v4", lora=False, modelo_ollama=None,
                servidor_ia=None, configurar=False, contexto=None, tokens_max=500, partida_rapida=False, leve=False,
                estilo=None)
    base.update(kw)
    return argparse.Namespace(**base)


@unittest.skipUnless(LIGADO and tk is not None, "teste da janela: rode com GM_TESTE_GUI=1 (ver o texto no topo do arquivo)")
class TestInterface(unittest.TestCase):
    def setUp(self) -> None:
        import interface_grafica as ig

        self.ig = ig
        self.pasta = tempfile.TemporaryDirectory()
        # as partidas e as preferências do teste não se misturam com as do jogador
        self._originais = (ig.PASTA_PARTIDAS, ig.ARQUIVO_CONFIG)
        ig.PASTA_PARTIDAS = Path(self.pasta.name) / "partidas"
        ig.ARQUIVO_CONFIG = Path(self.pasta.name) / "config.json"
        try:
            self.root = tk.Tk()
        except tk.TclError as erro:
            self.skipTest(f"sem tela para abrir a janela: {erro}")
        self.erros: list[str] = []
        self.root.report_callback_exception = lambda *a: self.erros.append("".join(traceback.format_exception(*a)))
        self.root.geometry("1280x760+0+0")

    def tearDown(self) -> None:
        try:
            for agendado in self.root.tk.splitlist(self.root.tk.call("after", "info")):
                self.root.after_cancel(agendado)  # animações e a fila da janela: não há mais janela para elas
            self.root.destroy()
        except Exception:
            pass
        self.ig.PASTA_PARTIDAS, self.ig.ARQUIVO_CONFIG = self._originais
        self.pasta.cleanup()

    # ----------------------------------------------------------------- apoio ---
    def abrir(self, **kw):
        self.app = self.ig.AppGM(self.root, _args(**kw))
        self.tamanho("1280x760")
        self.app.iniciar()
        self.girar(0.3)
        return self.app

    def tamanho(self, geometria: str) -> None:
        """
        Muda o tamanho da janela. No Windows o jogo abre MAXIMIZADO (root.state("zoomed")), e uma janela
        maximizada ignora o novo tamanho: no Windows do Erick (08/10), os testes que encolhem a janela
        falharam porque ela continuou do tamanho da tela. Antes, a janela volta ao estado normal.
        """
        try:
            if self.root.state() == "zoomed":
                self.root.state("normal")
                self.root.update()
        except tk.TclError:
            pass  # (no Linux não existe "zoomed": a janela já está no estado normal)
        self.root.geometry(f"{geometria}+0+0")
        self.root.update()

    def girar(self, segundos: float) -> None:
        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            self.root.update()
            time.sleep(0.01)

    def esperar(self, condicao, limite: float = 8.0, o_que: str = "") -> None:
        fim = time.monotonic() + limite
        while time.monotonic() < fim:
            self.root.update()
            if condicao():
                return
            time.sleep(0.01)
        self.fail(f"não aconteceu em {limite:.0f} s: {o_que}\n" + "\n".join(self.erros))

    def botao(self, texto: str, pai=None):
        for w in (pai or self.root).winfo_children():
            try:
                if w.winfo_class() == "Button" and texto.lower() in str(w.cget("text")).lower():
                    return w
            except tk.TclError:
                pass
            achado = self.botao(texto, w)
            if achado is not None:
                return achado
        return None

    def clicar(self, texto: str) -> None:
        b = self.botao(texto)
        self.assertIsNotNone(b, f"botão '{texto}' não está na tela")
        self.assertNotEqual(str(b.cget("state")), "disabled", f"botão '{texto}' está desligado")
        b.invoke()
        self.girar(0.15)

    def texto_do_log(self) -> str:
        return self.app.log.get("1.0", "end")

    def jogar(self, acao: str) -> None:
        app = self.app
        self.esperar(lambda: str(app.entrada.cget("state")) == "normal", o_que="a vez do jogador")
        app._terminar_digitacao()
        app.entrada.insert(0, acao)
        turnos = len(app.loop.estado.historico_turnos)
        app.enviar()
        self.esperar(lambda: len(app.loop.estado.historico_turnos) > turnos and not app.pendentes, o_que=f"o turno '{acao}'")
        app._terminar_digitacao()
        self.girar(0.1)

    def comecar_partida(self, estilo: str) -> None:
        app = self.app
        app.escolher_estilo(estilo)
        self.girar(0.2)
        self.assertEqual(app.t.chave, estilo)  # a janela veste as cores do estilo
        self.clicar("Criar personagem")
        self.assertIsNone(self.botao("Começar"))
        self.assertEqual(str(self.botao("Criar personagem").cget("state")), "disabled")  # falta nome, pontos, itens
        self.clicar("Aleatório")
        self.clicar("Criar personagem")
        self.esperar(lambda: self.botao("Começar") is not None and str(self.botao("Começar").cget("state")) == "normal",
                     o_que="as opções de cenário")
        self.clicar("Começar")
        self.esperar(lambda: app.partida_ativa and not app.pendentes and len(app.loop.estado.historico_turnos) == 1,
                     o_que="a cena de abertura")

    # ---------------------------------------------------------------- testes ---
    def test_do_titulo_ao_jogo_nos_tres_estilos(self) -> None:
        app = self.abrir()
        self.assertEqual(app.t.chave, "geral")
        self.assertEqual(str(self.botao("Criar personagem").cget("state")), "disabled")  # falta escolher o estilo
        for estilo in ("terror", "fantasia", "cyberpunk"):
            with self.subTest(estilo=estilo):
                self.comecar_partida(estilo)
                self.assertTrue(app.na_tela_jogo)
                self.assertEqual(app.loop.estado.ficha.sistema, estilo)
                self.assertEqual(app.anim_faixa.tema, estilo)
                for acao in ACOES[estilo]:
                    self.jogar(acao)
                log = self.texto_do_log()
                for acao in ACOES[estilo]:
                    self.assertIn(f"> {acao}", log)
                self.assertIn(f"[dados] Teste de", log)
                self.assertIn(DADO[estilo], log)  # o dado é o do sistema de regras do estilo
                self.assertIn(f"Prelúdio — {self.ig.NOMES_SISTEMAS[estilo]}", log)  # (antes da cena de abertura)
                self.assertIn("Reputação -", log)  # a transgressão custou reputação, e o registro mostra
                ficha = app._dados_da_ficha()
                self.assertEqual(ficha["formato"], {"terror": "pontos", "fantasia": "grade", "cyberpunk": "barras"}[estilo])
                self.assertEqual(bool(ficha["sanidade_max"]), estilo == "terror")
                self.assertLess(ficha["reputacao"], 0)
                self.assertTrue(app.faixa.find_withtag("info"))  # o lugar e a trilha da jornada estão desenhados
                self.assertTrue(app.painel.find_all())
                app.nova_partida()
                self.girar(0.2)
                self.assertEqual(app.t.chave, "geral")
        self.assertEqual(self.erros, [])

    def test_janela_que_encolhe_e_cresce(self) -> None:
        app = self.abrir()
        self.comecar_partida("cyberpunk")
        self.jogar("Olho ao redor do bar.")
        for tamanho, com_ficha, com_faixa in (("1280x760", True, True), ("800x500", False, False),
                                               ("1024x600", True, False), ("900x700", False, True),
                                               ("1600x900", True, True)):
            with self.subTest(tamanho=tamanho):
                self.tamanho(tamanho)
                self.esperar(lambda: app._arranjo == (com_ficha, com_faixa), 3, f"o arranjo para {tamanho}")
                self.girar(0.15)
                self.assertEqual(bool(app.painel.winfo_ismapped()), com_ficha)
                self.assertEqual(bool(app.faixa.winfo_ismapped()), com_faixa)
                self.assertEqual(bool(app.resumo.winfo_ismapped()), not com_ficha)
                self.assertTrue(app.entrada.winfo_ismapped())
                self.assertTrue(app.botao_enviar.winfo_ismapped())
                if not com_ficha:  # a ficha continua a um clique
                    self.assertIn("Vida", app.resumo.cget("text"))
                    app.alternar_ficha()
                    self.girar(0.15)
                    self.assertTrue(app.painel.winfo_ismapped())
                    app.alternar_ficha()
                    self.girar(0.1)
                    self.assertFalse(app.painel.winfo_ismapped())
        self.assertEqual(self.erros, [])

    def test_telas_de_preparacao_cabem_numa_janela_pequena(self) -> None:
        app = self.abrir()
        self.tamanho("800x500")
        self.girar(0.3)
        app.escolher_estilo("fantasia")
        self.clicar("Criar personagem")
        self.girar(0.3)
        area = app.area
        self.assertIsNotNone(area)
        self.assertTrue(area._barra_visivel)  # a tela é mais alta que a janela: ela rola
        self.assertLessEqual(area.largura_util, 800)
        botao = self.botao("Aleatório")
        area.canvas.yview_moveto(1.0)
        self.girar(0.2)
        self.assertTrue(botao.winfo_ismapped())
        y = botao.winfo_rooty() - self.root.winfo_rooty()
        self.assertTrue(0 < y < 500, f"o botão do fim da tela não ficou visível depois de rolar (y={y})")
        self.assertEqual(self.erros, [])

    def test_opcoes_salvar_e_carregar(self) -> None:
        app = self.abrir()
        self.comecar_partida("terror")
        self.jogar("Eu mastigo a pedra.")
        # opções: um painel por cima da janela (não uma janela nova)
        app.alternar_opcoes()
        self.girar(0.2)
        self.assertIsNotNone(app._painel_opcoes)
        escala = app.escala
        tamanho = app.f["serif"].cget("size")
        app.mudar_tamanho_do_texto(1)
        self.assertGreater(app.f["serif"].cget("size"), tamanho)
        app.mudar_tamanho_do_texto(-1)
        self.assertEqual(app.escala, escala)
        self.assertTrue(app.detalhes)
        app.alternar_detalhes()
        app.alternar_leve()
        self.assertTrue(app.leve)
        self.assertFalse(app.anim_faixa.animar)
        app.alternar_leve()
        app.alternar_detalhes()
        app.alternar_opcoes()
        self.assertIsNone(app._painel_opcoes)
        # salvar, voltar ao título e continuar de onde parou
        reputacao, turnos = app.loop.estado.reputacao_social, len(app.loop.estado.historico_turnos)
        app.salvar_partida()
        self.girar(0.2)
        self.assertEqual(len(list(self.ig.PASTA_PARTIDAS.glob("*.json"))), 1)
        app.nova_partida()
        self.girar(0.2)
        app.abrir_carregar()
        self.girar(0.3)
        self.clicar("Continuar")
        self.girar(0.3)
        self.assertTrue(app.na_tela_jogo)
        self.assertEqual(app.t.chave, "terror")
        self.assertEqual((app.loop.estado.reputacao_social, len(app.loop.estado.historico_turnos)), (reputacao, turnos))
        self.assertIn("> Eu mastigo a pedra.", self.texto_do_log())
        self.assertIn("Da última vez: você estava em", self.texto_do_log())  # (Agente v4)
        self.jogar("Eu entro na loja.")
        self.assertEqual(app.loop.estado.localizacao_atual, "loja")
        # as setas trazem de volta o que já foi digitado
        app.entrada.focus_set()
        app.entrada._anterior()
        self.assertEqual(app.entrada.get(), "Eu entro na loja.")
        app.entrada.delete(0, "end")
        self.assertEqual(self.erros, [])

    def test_os_sons_acompanham_o_jogo(self) -> None:
        import sons
        from test_sons import TocadorFalso, laco_falso

        tocador = TocadorFalso()
        pasta = Path(self.pasta.name) / "sons"
        pasta.mkdir()
        with unittest.mock.patch.object(sons, "Som", lambda: sons.__dict__["_SomDeVerdade"](pasta, tocador, laco_falso)):
            app = self.abrir()
        som = app.som

        def laco_de(estilo: str) -> bool:
            return som._estilo_do_laco == estilo and som._laco is not None and som._laco.poll() is None

        self.esperar(lambda: laco_de("geral"), o_que="o som ambiente da tela de título")
        self.comecar_partida("cyberpunk")
        self.esperar(lambda: laco_de("cyberpunk"), o_que="o som ambiente do estilo")
        self.assertEqual(som.estilo, "cyberpunk")
        self.assertTrue(any(nome.startswith("escolha") for nome in tocador.tocados))
        self.assertTrue(any(nome.startswith("abertura_cyberpunk") for nome in tocador.tocados))
        tocador.tocados.clear()
        som._ocupado_ate = 0.0  # (num jogo de verdade, o jogador leva mais que 1 s, a duração da abertura, para digitar)
        self.jogar("Tento hackear o painel da porta.")
        self.assertTrue(tocador.tocados[0].startswith("dado"), tocador.tocados)  # o dado rola enquanto o Mestre escreve
        tocador.tocados.clear()
        som._ocupado_ate = 0.0
        self.jogar("Soco o segurança.")
        self.assertTrue(any(nome.startswith(("reprovacao", "ferimento")) for nome in tocador.tocados), tocador.tocados)
        # Modo leve: o ambiente para; ao voltar, recomeça
        app.alternar_leve()
        self.esperar(lambda: som._laco is None, o_que="o silêncio do Modo leve")
        antes = len(tocador.tocados)
        app._som("clique")
        self.assertEqual(len(tocador.tocados), antes)
        app.alternar_leve()
        self.esperar(lambda: laco_de("cyberpunk"), o_que="o som ambiente de volta")
        app.alternar_ambiente()
        self.esperar(lambda: som._laco is None, o_que="o ambiente desligado nas opções")
        app.alternar_ambiente()
        self.esperar(lambda: laco_de("cyberpunk"), o_que="o ambiente religado")
        # volumes em %: as barras das opções aplicam 1/4 s depois que o jogador para de mexer, e ficam no config.json
        app.alternar_opcoes()
        self.girar(0.2)
        self.assertEqual((app.barra_volume_efeitos.get(), app.barra_volume_ambiente.get()), (100, 100))
        self.assertEqual((som.volume_efeitos, som.volume_ambiente), (100, 100))  # (abrir o painel não muda nada)
        laco = som._laco
        tocador.tocados.clear()
        som._ocupado_ate = 0.0
        app.barra_volume_efeitos.set(30)
        app.barra_volume_ambiente.set(40)
        self.esperar(lambda: (som.volume_efeitos, som.volume_ambiente) == (30, 40), o_que="os volumes novos")
        self.esperar(lambda: laco_de("cyberpunk") and som._laco is not laco, o_que="o laço no volume novo")
        self.assertEqual((app.config["volume_efeitos"], app.config["volume_ambiente"]), (30, 40))
        self.assertTrue(any(n.startswith("escolha") and n.endswith("_v30.wav") for n in tocador.tocados),
                        tocador.tocados)  # a amostra do volume novo
        app.alternar_opcoes()
        processo = som._laco
        app.fechar()  # fechar a janela encerra o processo do som ambiente
        self.assertIsNotNone(processo.poll())
        self.assertEqual(self.erros, [])

    # ------------------------------------------------------------------ mesa ---
    def jogar_na_mesa(self, acao: str) -> None:
        app = self.app
        self.esperar(lambda: str(app.entrada.cget("state")) == "normal", o_que="a vez de alguém da mesa")
        app._terminar_digitacao()
        app.entrada.delete(0, "end")
        app.entrada.insert(0, acao)
        turnos = len(app.mesa.estado.historico_turnos)
        app.enviar()
        self.esperar(lambda: len(app.mesa.estado.historico_turnos) > turnos and not app.ocupado, o_que=f"o turno '{acao}'")
        self.terminar_de_escrever()

    def terminar_de_escrever(self) -> None:
        """Espera a janela tratar os eventos da mesa e mostra de uma vez as narrações que estão sendo digitadas."""
        app = self.app
        self.esperar(lambda: app.fila.empty(), o_que="a fila da janela vazia")
        for _ in range(20):
            app._terminar_digitacao()
            self.girar(0.05)
            if not app._digitando and not app._fila_escrita and app.fila.empty():
                return

    def campo_do_nome(self):
        def procurar(pai):
            for w in pai.winfo_children():
                if w.winfo_class() == "Entry":
                    return w
                achado = procurar(w)
                if achado is not None:
                    return achado
            return None

        return procurar(self.app.tela_atual)

    def textos_da_tela(self, pai=None) -> str:
        partes = []
        for w in (pai or self.app.tela_atual).winfo_children():
            if w.winfo_class() == "Label":
                partes.append(str(w.cget("text")))
            partes.append(self.textos_da_tela(w))
        return "\n".join(p for p in partes if p)

    def abrir_a_historia_da_mesa(self) -> None:
        app = self.app
        self.clicar("Escolher o cenário")
        self.esperar(lambda: self.botao("Começar") is not None and str(self.botao("Começar").cget("state")) == "normal",
                     o_que="as opções de cenário da mesa")
        self.clicar("Começar")
        self.esperar(lambda: app.mesa_em_jogo is not None and app.mesa.fase == "jogo" and not app.ocupado,
                     o_que="a cena de abertura da mesa")
        app._terminar_digitacao()

    def test_mesa_no_mesmo_computador(self) -> None:
        app = self.abrir()
        self.assertEqual(str(self.botao("Abrir uma mesa").cget("state")), "disabled")  # falta escolher o estilo
        app.escolher_estilo("fantasia")
        self.girar(0.2)
        self.clicar("Abrir uma mesa")
        self.assertEqual((app.mesa.sistema, app.mesa.fase, app.t.chave), ("fantasia", "preparacao", "fantasia"))
        self.assertEqual(str(self.botao("Escolher o cenário").cget("state")), "disabled")  # ninguém à mesa
        self.clicar("Sortear um personagem")
        self.assertEqual(len(app.mesa.jogadores), 1)
        # o segundo é criado na tela de criação de sempre, com o estilo da mesa fixo
        self.clicar("Criar personagem neste computador")
        self.assertIsNone(self.botao("Terror Cósmico"))
        self.clicar("Aleatório")
        campo = self.campo_do_nome()
        campo.delete(0, "end")
        campo.insert(0, app.mesa.jogadores[0].ficha.nome.split()[0] + " Outro")  # o mesmo primeiro nome: a mesa recusa
        self.girar(0.1)
        self.clicar("Sentar à mesa")
        self.assertEqual(len(app.mesa.jogadores), 1, [j.ficha.nome for j in app.mesa.jogadores])
        self.assertIn("Já existe alguém chamado", self.textos_da_tela())
        campo.delete(0, "end")
        campo.insert(0, "Zara Quill")
        self.girar(0.1)
        self.clicar("Sentar à mesa")
        self.assertEqual([j.ficha.nome for j in app.mesa.jogadores][1], "Zara Quill")
        self.assertIn("Zara Quill", self.textos_da_tela())
        self.assertIn("PERSONAGENS (2 de 4)", self.textos_da_tela())

        self.abrir_a_historia_da_mesa()
        primeiro, segundo = app.mesa.jogadores
        self.assertTrue(app.barra_da_mesa.winfo_ismapped())
        self.assertIn(f"Vez de {primeiro.ficha.nome}", app.rotulo_da_vez.cget("text"))
        self.jogar_na_mesa("Olho ao redor com atenção.")
        self.assertIn("Vez de Zara Quill", app.rotulo_da_vez.cget("text"))
        ficha = app._dados_da_ficha()  # a ficha de quem está na vez, com o outro em "MESA"
        self.assertEqual((ficha["nome"], ficha["titulo_do_grupo"]), ("Zara Quill", "MESA"))
        self.assertEqual([c["nome"] for c in ficha["crew"]], [primeiro.ficha.nome])
        self.jogar_na_mesa("Xingo o guarda.")
        self.assertLess(segundo.reputacao, 0)  # a reputação é de quem fez
        self.assertEqual(primeiro.reputacao, 0)
        log = self.texto_do_log()
        self.assertIn(f"> [{primeiro.ficha.nome}] Olho ao redor com atenção.", log)
        self.assertIn("> [Zara Quill] Xingo o guarda.", log)
        self.assertIn("vez de Zara Quill", log)
        app.passar_a_vez()
        self.terminar_de_escrever()
        self.assertIn("Vez de Zara Quill", app.rotulo_da_vez.cget("text"))
        self.assertIn(f"{primeiro.ficha.nome} passa a vez.", self.texto_do_log())

        # janela estreita: a linha da mesa continua na tela
        self.tamanho("800x500")
        self.esperar(lambda: app._arranjo == (False, False), 3, "o arranjo estreito")
        self.assertTrue(app.rotulo_da_vez.winfo_ismapped())
        self.assertTrue(app.botao_passar.winfo_ismapped())
        self.tamanho("1280x760")
        self.esperar(lambda: app._arranjo == (True, True), 3, "o arranjo largo")

        # salvar a mesa, sair e voltar
        turnos = len(app.mesa.estado.historico_turnos)
        app.salvar_partida()
        self.girar(0.2)
        arquivos = list(self.ig.PASTA_PARTIDAS.glob("mesa_*.json"))
        self.assertEqual(len(arquivos), 1)
        self.clicar("Mesa")  # a tela da mesa, com a história em andamento
        self.assertIsNone(self.botao("Escolher o cenário"))
        self.clicar("Encerrar esta mesa")
        self.assertIsNotNone(app.mesa)  # o primeiro clique só pede a confirmação
        self.clicar("Clique de novo para encerrar")
        self.assertIsNone(app.mesa)
        self.assertFalse(app.partida_ativa)
        app.abrir_carregar()
        self.girar(0.3)
        self.assertIn(f"Mesa: {primeiro.ficha.nome.split()[0]}, Zara", self.textos_da_tela())
        self.clicar("Continuar")
        self.girar(0.3)
        self.assertIsNotNone(app.mesa_em_jogo)
        self.assertEqual((len(app.mesa.estado.historico_turnos), app.mesa.da_vez.ficha.nome), (turnos, "Zara Quill"))
        self.assertEqual([j.reputacao for j in app.mesa.jogadores], [primeiro.reputacao, segundo.reputacao])
        self.assertIn("> [Zara Quill] Xingo o guarda.", self.texto_do_log())
        self.jogar_na_mesa("Peço desculpas ao guarda.")
        self.assertEqual(app.mesa.da_vez.ficha.nome, primeiro.ficha.nome)
        # começar uma partida de um jogador encerra a mesa
        app.nova_partida()
        self.girar(0.2)
        self.comecar_partida("terror")
        self.assertIsNone(app.mesa)
        self.assertFalse(app.barra_da_mesa.winfo_ismapped())
        self.jogar("Olho ao redor com atenção.")
        self.assertEqual(self.erros, [])

    def test_mesa_abre_com_o_modelo_carregando_e_mostra_o_preludio(self) -> None:
        # mesa de 10/10: com o modelo ainda carregando na memória, "Abrir uma mesa" ignorava os cliques
        import threading

        from gm_estilistico.preludio import MUNDOS

        app = self.abrir()
        app.escolher_estilo("cyberpunk")
        self.girar(0.2)
        carregou = threading.Event()
        app._em_segundo_plano(carregou.wait, (20,), ocupa=False)  # (como escolher_e_seguir faz com o modelo)
        try:
            self.assertFalse(app.ocupado)
            self.clicar("Abrir uma mesa")  # um clique só
            self.assertIsNotNone(app.mesa)
            self.assertIn("Mesa de jogo", self.textos_da_tela())
            self.clicar("Sortear um personagem")
            self.clicar("Sortear um personagem")
            self.assertEqual(str(self.botao("Escolher o cenário").cget("state")), "normal")
            self.abrir_a_historia_da_mesa()
            self.terminar_de_escrever()
            log = self.texto_do_log()
            self.assertIn("Prelúdio — Cyberpunk", log)
            self.assertIn(MUNDOS["cyberpunk"][0][:60], log)
            for j in app.mesa.jogadores:
                self.assertIn(j.ficha.nome, log)
            self.assertLess(log.index("Prelúdio"), log.index("vez de"))
        finally:
            carregou.set()
        self.assertEqual(self.erros, [])

    def test_mesa_pela_rede(self) -> None:
        import json
        import urllib.error
        import urllib.request

        import servidor_mesa

        def so_neste_computador(mesa):  # (no teste, a mesa não se abre para a rede de verdade)
            return servidor_mesa.ServidorDaMesa(mesa, porta=0, interface="127.0.0.1")

        def pedir(rota: str, corpo=None, token: str = ""):
            dados = None if corpo is None else json.dumps(corpo).encode("utf-8")
            cab = {"X-Mesa": token}
            if corpo is not None:
                cab["Content-Type"] = "application/json"
            pedido = urllib.request.Request(app.rede.endereco + rota, data=dados, headers=cab)
            try:
                with urllib.request.urlopen(pedido, timeout=10) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                with e:
                    return e.code, json.loads(e.read())

        with unittest.mock.patch.object(self.ig, "ServidorDaMesa", so_neste_computador):
            app = self.abrir()
            app.escolher_estilo("terror")
            self.girar(0.2)
            self.clicar("Abrir uma mesa")
            self.clicar("Sortear um personagem")
            self.assertIsNone(self.botao("Deixar para a rede"))  # só com a rede aberta
            self.clicar("Abrir a mesa na rede")
        rede = app.rede
        self.assertIsNotNone(rede)
        self.assertTrue(rede.ligado)
        self.assertIn(rede.endereco, self.textos_da_tela())
        self.assertIn(rede.codigo, self.textos_da_tela())
        self.assertGreater(len(app.qr_da_mesa.find_all()), 100)  # o código QR do endereço está desenhado

        # um amigo entra pela rede e cria o personagem dele (os mesmos pedidos que a página faz)
        status, r = pedir("/api/entrar", {"codigo": rede.codigo, "nome": "Vini"})
        self.assertEqual(status, 200)
        token = r["token"]
        ficha = dict(nome="Bento Lobo", conceito="pescador", historia="", classe="",
                     atributos={"forca": 3, "agilidade": 3, "intelecto": 3}, itens=["lanterna", "corda"])
        self.assertEqual(pedir("/api/personagem", ficha, token)[0], 200)
        self.esperar(lambda: "Bento Lobo" in self.textos_da_tela(), o_que="o personagem do amigo na tela da mesa")
        self.assertIn("pela rede: Vini", self.textos_da_tela())
        self.assertIn("Na rede agora: Vini", self.textos_da_tela())

        self.abrir_a_historia_da_mesa()
        anfitriao, bento = app.mesa.jogadores
        self.assertTrue(app.campo_conversa.winfo_ismapped())  # com a rede aberta, o anfitrião pode conversar
        self.jogar_na_mesa("Olho ao redor com atenção.")
        self.assertIn("Vini joga pela rede", app.rotulo_da_vez.cget("text"))
        # o anfitrião estava escrevendo quando a ação do amigo chegou: o rascunho dele volta depois
        app.entrada.insert(0, "minha próxima ação")
        turnos = len(app.mesa.estado.historico_turnos)
        self.assertEqual(pedir("/api/acao", {"texto": "Eu mastigo a pedra."}, token)[0], 200)
        self.esperar(lambda: len(app.mesa.estado.historico_turnos) > turnos and not app.ocupado, o_que="o turno do amigo")
        self.terminar_de_escrever()
        self.assertIn("> [Bento Lobo] Eu mastigo a pedra.", self.texto_do_log())
        self.assertLess(bento.reputacao, 0)
        self.assertEqual(app.entrada.get(), "minha próxima ação")
        self.assertIn(f"Vez de {anfitriao.ficha.nome}", app.rotulo_da_vez.cget("text"))
        # conversa nos dois sentidos
        self.assertEqual(pedir("/api/conversa", {"texto": "boa!"}, token)[0], 200)
        self.esperar(lambda: "Vini: boa!" in self.texto_do_log(), o_que="a conversa do amigo no registro")
        self.assertTrue(app.campo_conversa.winfo_ismapped())  # com a rede aberta, a conversa tem campo próprio
        app.entrada.delete(0, "end")
        app.entrada.insert(0, "minha ação")
        app.campo_conversa.insert(0, "vamos pela porta dos fundos?")
        app.mesa.ocupada = True  # (como se o Mestre estivesse escrevendo: a conversa não espera)
        try:
            app.campo_conversa.focus_force()
            self.girar(0.05)
            app.campo_conversa.event_generate("<Return>")
            self.girar(0.2)
        finally:
            app.mesa.ocupada = False
            app._atualizar()  # (o que o fim do turno de verdade faz)
        self.assertEqual(app.campo_conversa.get(), "")
        # a ação não foi enviada nem apagada (enquanto o Mestre escreve, o campo mostra o aviso e guarda o rascunho)
        self.assertEqual(app.entrada.get(), "minha ação")
        app.entrada.delete(0, "end")
        eventos = pedir("/api/estado?desde=0", token=token)[1]["eventos"]
        self.assertIn(("Anfitrião", "vamos pela porta dos fundos?"),
                      [(e.get("autor"), e.get("texto")) for e in eventos if e["tipo"] == "conversa"])
        self.assertEqual(len(app.mesa.estado.historico_turnos), turnos + 1)  # conversa não é turno

        # a tela da mesa durante o jogo: o anfitrião traz o personagem do amigo para o computador dele
        self.clicar("Mesa")
        self.clicar("Trazer para este PC")
        self.assertEqual((bento.remoto, bento.dono), (False, ""))
        self.assertEqual(pedir("/api/acao", {"texto": "Abro a porta."}, token)[0], 409)
        self.clicar("Voltar ao jogo")
        self.assertTrue(app.na_tela_jogo)
        endereco = rede.endereco
        app.fechar()  # fechar a janela fecha a mesa na rede
        self.assertFalse(rede.ligado)
        with self.assertRaises(OSError):
            urllib.request.urlopen(endereco + "/", timeout=2)
        self.assertEqual(self.erros, [])

    def test_mesa_pela_internet(self) -> None:
        import servidor_mesa
        from internet_da_mesa import ErroDeInternet

        class TunelFalso:  # (o de verdade precisa do cloudflared e da internet: ver test_internet_da_mesa.py)
            via_tunel, falhar = True, False

            def __init__(self, porta, *args) -> None:
                self.endereco = ""

            @property
            def aberto(self) -> bool:
                return bool(self.endereco)

            def abrir(self) -> str:
                if TunelFalso.falhar:
                    raise ErroDeInternet("o cloudflared não está instalado neste computador")
                self.endereco = "https://mesa-de-teste.trycloudflare.com"
                return self.endereco

            def fechar(self) -> None:
                self.endereco = ""

        def so_neste_computador(mesa):
            return servidor_mesa.ServidorDaMesa(mesa, porta=0, interface="127.0.0.1")

        with unittest.mock.patch.object(self.ig, "ServidorDaMesa", so_neste_computador), \
                unittest.mock.patch.dict(servidor_mesa.JEITOS_DE_ABRIR, {"tunel": TunelFalso}):
            app = self.abrir()
            app.escolher_estilo("terror")
            self.girar(0.2)
            self.clicar("Abrir uma mesa")
            self.clicar("Sortear um personagem")
            self.clicar("Abrir a mesa na rede")
            self.assertIn("PELA INTERNET (quem está fora desta rede)", self.textos_da_tela())
            TunelFalso.falhar = True
            self.clicar("Abrir pela internet (túnel)")
            self.esperar(lambda: "O cloudflared não está instalado neste computador." in self.textos_da_tela(),
                         o_que="o motivo de não ter aberto")
            TunelFalso.falhar = False
            codigo_da_rede = app.rede.codigo
            self.clicar("Abrir pela internet (túnel)")
            self.esperar(lambda: "https://mesa-de-teste.trycloudflare.com" in self.textos_da_tela(), o_que="o endereço público")
            self.assertEqual(len(app.rede.codigo), 8)
            self.assertNotEqual(app.rede.codigo, codigo_da_rede)
            self.assertIn(app.rede.codigo, self.textos_da_tela())
            self.assertIn(app.rede.endereco, self.textos_da_tela())  # o da rede de casa continua valendo
            self.clicar("Fechar para a internet")
            self.assertNotIn("https://mesa-de-teste.trycloudflare.com", self.textos_da_tela())
            self.assertEqual(app.rede.endereco_publico, "")
        app.fechar()
        self.assertEqual(self.erros, [])

    def test_partida_rapida_no_modo_leve(self) -> None:
        app = self.abrir(partida_rapida=True, estilo="cyberpunk", leve=True)
        self.esperar(lambda: self.botao("Começar") is not None and str(self.botao("Começar").cget("state")) == "normal",
                     o_que="as opções de cenário")
        self.assertEqual(app.t.chave, "cyberpunk")
        self.clicar("Começar")
        self.esperar(lambda: app.partida_ativa and not app.pendentes, o_que="a abertura")
        self.jogar("Tento hackear o painel da porta.")
        self.assertIsNone(app._digitando)  # sem o efeito de digitação
        self.assertIsNone(app._dado_canvas)  # sem a animação do dado
        self.assertIn("d10", self.texto_do_log())
        self.assertEqual(self.erros, [])


if __name__ == "__main__":
    unittest.main()
