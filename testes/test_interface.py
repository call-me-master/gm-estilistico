"""
Teste de fumaça da interface gráfica (a janela de verdade, do título ao jogo, nos três estilos)
================================================================================================
Abre a janela do jogo com o gerador simulado (sem Ollama), percorre as telas como um jogador faria e
confere que nada quebra: nenhuma exceção num evento do Tk, o tema troca com o estilo, a ficha e a faixa
da cena acompanham o estado, a janela se reorganiza quando encolhe e a partida salva volta a abrir.

Não roda por padrão (abre uma janela e leva uns 20 segundos). Para rodar:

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
    base = dict(backend="mock", modelo_api="x", url_api="x", agente="v2", lora=False, modelo_ollama=None,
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
        self.root.geometry("1280x760+0+0")
        self.app.iniciar()
        self.girar(0.3)
        return self.app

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
                self.root.geometry(f"{tamanho}+0+0")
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
        self.root.geometry("800x500+0+0")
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
        processo = som._laco
        app.fechar()  # fechar a janela encerra o processo do som ambiente
        self.assertIsNotNone(processo.poll())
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
