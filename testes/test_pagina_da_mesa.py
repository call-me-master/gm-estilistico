"""
A página da mesa num navegador de verdade (Chromium, via Playwright)
====================================================================
Só roda onde o Playwright e o Chromium estão instalados; nos outros lugares os testes são pulados (o jogo
não depende deles). Confere o caminho inteiro de um jogador pela rede: entrar com o código, criar o
personagem, esperar a vez, agir, conversar — e que nada do que os jogadores escrevem vira HTML.

Não cobre: navegadores de celular de verdade (Safari do iPhone, Chrome do Android) nem outro aparelho na rede.
"""
from __future__ import annotations

import json
import random
import time
import unittest

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # (o jogo não usa o Playwright; só este teste)
    sync_playwright = None

from gm_estilistico.geracao import ModuloDeGeracao
from gm_estilistico.mesa import Mesa
from gm_estilistico.sistemas import CYBERPUNK, TERROR
from servidor_mesa import ServidorDaMesa

from test_mesa import TAVERNA, investigador

ATAQUE = '<img src=x onerror="window.invadido=1"><script>window.invadido=1</script>'


CENAS_DO_TESTE = (
    "A chuva bate nas janelas da taverna. Vocês entram juntos e o salão se cala.",
    "Você puxa uma cadeira para perto do fogo, e o barman acompanha o gesto com os olhos.",
    "Você sente o vento frio entrar pela fresta; as velas tremem sobre o balcão.",
    "Você ouve passos no andar de cima, e um pescador ergue o rosto para o teto.",
    "Você nota um embrulho escondido debaixo do banco mais afastado da porta.",
    "Você vê a névoa do porto encostar nas vidraças como um bicho curioso.",
)


class Narrador(ModuloDeGeracao):
    """Devolve uma cena diferente por pedido (cenas iguais disparariam, com razão, a regra anti-repetição)."""

    def __init__(self) -> None:
        self.n = 0

    def gerar(self, *a):
        raise NotImplementedError

    def gerar_bruto(self, sistema, usuario, esquema=None, num_predict=None, temperatura=None) -> str:
        cena = CENAS_DO_TESTE[self.n % len(CENAS_DO_TESTE)]
        self.n += 1
        return json.dumps({"ato": "comum", "local_atual": "", "itens_ganhos": [], "itens_perdidos": [],
                           "objetos_na_cena": [], "vida": "igual", "sanidade": "igual", "narrativa": cena}, ensure_ascii=False)


@unittest.skipIf(sync_playwright is None, "Playwright não instalado (só este teste precisa dele)")
class TestPaginaNoNavegador(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._pw = sync_playwright().start()
        try:
            cls.navegador = cls._pw.chromium.launch()
        except Exception as erro:  # sem Chromium neste computador
            cls._pw.stop()
            raise unittest.SkipTest(f"Chromium não disponível: {str(erro).splitlines()[0]}")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.navegador.close()
        cls._pw.stop()

    def setUp(self) -> None:
        self.mesa = Mesa(Narrador(), TERROR, rng=random.Random(3), dados=False)
        self.mesa.adicionar(*investigador("Ana Prado"))
        self.servidor = ServidorDaMesa(self.mesa, porta=0, interface="127.0.0.1")
        self.servidor.iniciar()
        self.servidor.porta = self.servidor._http.server_address[1]
        self.addCleanup(self.servidor.parar)
        self.problemas: list[str] = []

    def pagina(self, largura: int = 390, altura: int = 760, celular: bool = True):
        contexto = self.navegador.new_context(viewport={"width": largura, "height": altura}, is_mobile=celular,
                                              has_touch=celular)
        self.addCleanup(contexto.close)
        pg = contexto.new_page()
        pg.set_default_timeout(8000)
        pg.on("pageerror", lambda e: self.problemas.append(f"erro de script: {e}"))
        pg.on("console", lambda m: self.problemas.append(m.text) if "Content Security Policy" in m.text else None)
        return pg

    def esperar(self, pg, expressao: str, prazo: float = 8.0) -> None:
        """
        Espera a expressão ficar verdadeira na página. (O wait_for_function do Playwright usa eval dentro da
        página, e a política de conteúdo do servidor o proíbe — como deve; aqui a pergunta é feita de fora.)
        """
        fim = time.time() + prazo
        while time.time() < fim:
            if pg.evaluate(expressao):
                return
            time.sleep(0.05)
        self.fail(f"a página não chegou a: {expressao}")

    def entrar(self, pg, nome: str, personagem: str) -> None:
        pg.goto(self.servidor.endereco_com_codigo)
        pg.fill("#nome", nome)
        pg.click("#b-entrar")
        pg.wait_for_selector("#formulario h1")
        pg.click("text=Aleatório")
        self.esperar(pg, "document.querySelector('#formulario input').value.length > 0")
        pg.fill("#formulario input >> nth=0", personagem)
        pg.wait_for_selector("#b-criar:not([disabled])")
        pg.click("#b-criar")
        pg.wait_for_selector("#espera:not([hidden]), #registro .narr")

    def esperar_a_mesa(self) -> None:
        prazo = time.time() + 8
        while self.mesa.ocupada and time.time() < prazo:
            time.sleep(0.02)

    def test_do_codigo_ate_a_acao(self) -> None:
        pg = self.pagina()
        pg.goto(self.servidor.endereco + "/")
        pg.fill("#codigo", "ERRO1")
        pg.fill("#nome", "Vini")
        pg.click("#b-entrar")
        self.esperar(pg, "document.getElementById('erro-entrar').textContent.includes('não confere')")
        self.assertEqual(len(self.servidor.sessoes), 0)

        self.entrar(pg, "Vini", "Bento Lobo")
        bento = self.mesa.jogador("j2")
        self.assertEqual((bento.ficha.nome, bento.dono, bento.remoto), ("Bento Lobo", "Vini", True))
        self.assertIn("Esperando o anfitrião", pg.inner_text("#faixa-vez"))
        self.assertIn("Ana Prado", pg.inner_text("#espera"))
        self.assertTrue(pg.is_hidden("#linha-acao") or pg.is_disabled("#acao"))

        self.mesa.abrir(TAVERNA)
        pg.wait_for_selector("#registro .narr")
        self.assertIn("Vocês entram juntos", pg.inner_text("#registro"))
        self.assertEqual(pg.inner_text("#local"), "taverna")
        self.assertIn("etapa 1 de 10", pg.inner_text("#etapa"))
        self.assertIn("Vez de Ana Prado", pg.inner_text("#faixa-vez"))
        self.assertTrue(pg.is_disabled("#acao"))
        self.assertTrue(pg.is_disabled("#b-agir"))

        self.mesa.jogar("j1", "Sento junto à lareira.")  # o anfitrião joga no computador dele
        pg.wait_for_selector("#faixa-vez.minha")
        self.assertIn("Sua vez, Bento Lobo!", pg.inner_text("#faixa-vez"))
        self.assertIn("Sua vez", pg.title())
        self.assertIn("Ana puxa uma cadeira", pg.inner_text("#registro"))  # o turno dela, em terceira pessoa
        self.assertNotIn("Você puxa uma cadeira", pg.inner_text("#registro"))
        pg.fill("#acao", "Abro a janela.")
        pg.click("#b-agir")
        self.esperar(pg, "document.getElementById('registro').innerText.includes('Você sente o vento frio')")  # o dele
        self.esperar_a_mesa()
        self.assertEqual(self.mesa.estado.historico_turnos[-1]["entrada"], "Abro a janela.")
        self.assertEqual(self.mesa.estado.historico_turnos[-1]["quem"], "j2")
        self.assertEqual(pg.input_value("#acao"), "")
        self.esperar(pg, "document.getElementById('faixa-vez').textContent.includes('Vez de Ana Prado')")

        # a ficha (no celular ela abre por cima da história)
        self.assertTrue(pg.is_hidden("#ficha"))
        pg.click("#b-ficha")
        pg.wait_for_selector("#ficha .nome")
        self.assertEqual(pg.inner_text("#ficha .nome"), "Bento Lobo")
        self.assertIn("MESA", pg.inner_text("#ficha"))
        self.assertIn("Ana Prado", pg.inner_text("#ficha"))
        pg.click("#b-ficha")
        self.assertTrue(pg.is_hidden("#ficha"))

        # recarregar a página não perde o lugar na mesa
        pg.reload()
        pg.wait_for_selector("#registro .narr")
        self.assertTrue(pg.is_hidden("#tela-entrar"))
        self.assertIn("Abro a janela.", pg.inner_text("#registro"))
        self.assertEqual(len(self.servidor.sessoes), 1)
        self.assertEqual(self.problemas, [])

    def test_texto_de_jogador_nunca_vira_html(self) -> None:
        self.mesa.adicionar(*investigador("Caio <b>Reis</b>"))  # um nome com marcação
        pg = self.pagina(1280, 760, celular=False)
        self.entrar(pg, "Vini <i>x</i>", "Bento Lobo")
        self.mesa.abrir(TAVERNA)
        pg.wait_for_selector("#registro .narr")
        self.mesa.conversar("Anfitrião", ATAQUE)
        self.mesa.jogar("j1", ATAQUE)
        self.mesa.jogar("j2", "Observo a porta.")  # (Caio; o jogador da página é o j3)
        pg.wait_for_selector("#faixa-vez.minha")
        pg.fill("#conversa", ATAQUE)
        pg.click("#b-falar")
        self.esperar(pg, "document.querySelectorAll('#registro .conversa').length >= 2")
        registro = pg.inner_text("#registro")
        self.assertIn(ATAQUE, registro)  # aparece como TEXTO
        self.assertEqual(pg.locator("#registro img, #registro script, #registro b b, #ficha img, #espera img").count(), 0)
        self.assertIsNone(pg.evaluate("window.invadido === undefined ? null : window.invadido"))
        self.assertIn("Caio <b>Reis</b>", pg.inner_text("#ficha"))  # (em tela larga a ficha fica ao lado)
        self.assertEqual(self.problemas, [])

    def test_dois_navegadores_e_o_tema_do_estilo(self) -> None:
        self.mesa.sistema = CYBERPUNK  # (só para conferir as cores: a mesa deste teste não chega a jogar)
        cel, pc = self.pagina(), self.pagina(1280, 760, celular=False)
        for pg in (cel, pc):
            pg.goto(self.servidor.endereco_com_codigo)
            self.esperar(pg, "document.getElementById('estilo').textContent.includes('Cyberpunk')")
        self.assertEqual(cel.input_value("#codigo"), self.servidor.codigo)  # veio no endereço (QR)
        fundo = cel.evaluate("getComputedStyle(document.body).backgroundColor")
        self.assertEqual(fundo, "rgb(10, 11, 20)")  # tema.TEMAS['cyberpunk'].fundo = #0a0b14
        # nada estoura a largura da tela do celular
        self.assertLessEqual(cel.evaluate("document.documentElement.scrollWidth"), 390)
        self.assertEqual(self.problemas, [])


if __name__ == "__main__":
    unittest.main()
