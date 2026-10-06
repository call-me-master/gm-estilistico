"""
Correções tiradas da Rodada 12 rápida (llama3.2:3b, 05/10/2026). As narrações citadas são as que o
modelo gravou nos registros; cada teste reproduz uma falha medida ali.
"""
from __future__ import annotations

import unittest

from gm_estilistico.agente import limpar_local, esquema_do_turno, instrucao_do_formulario, julgar, reacao_forte
from gm_estilistico.analise import analisar_acao
from gm_estilistico.estado import Cenario, EstadoDoMundo
from gm_estilistico.personagem import REGRAS
from gm_estilistico.sistemas import CLASSES, FANTASIA

from test_agente_v2 import CENAS, F, agente, aplicado

PES = ("O vizinho, um homem barulhento e corado, olha para você com surpresa e irritação enquanto você coloca "
       "as botas sobre sua mesa. 'O que é que você acha que está fazendo?' ele pergunta.")
LATIR = "Os clientes se viram com você, surpresos e assustados, e alguns deles começam a se afastar."
PRATO = "O homem sentado à mesa, perto da barra, olha para você com uma mistura de surpresa e raiva."


class TestReacaoAmpla(unittest.TestCase):
    def test_transgressoes_que_o_modelo_marcou_como_comuns(self) -> None:
        for acao, cena in (("Tiro as botas e coloco os pés sobre a mesa do vizinho.", PES),
                           ("Subo na mesa e começo a latir para os clientes.", LATIR),
                           ("Como a comida do prato de um desconhecido sem pedir.", PRATO)):
            with self.subTest(acao=acao):
                j = julgar(analisar_acao(acao), "comum", cena)
                self.assertEqual((j.ato, j.origem), ("estranho", "narração (reação)"))

    def test_surpresa_sozinha_nao_pune(self) -> None:
        cena = "O barman olha para você com um misto de surpresa e curiosidade."
        self.assertEqual(julgar(analisar_acao("Arrumo a mochila sobre a mesa."), "comum", cena).ato, "comum")
        self.assertFalse(reacao_forte("A casa é assustadora. O vento uiva.", ampla=True))

    def test_raiva_de_quem_ja_era_hostil_nao_pune_quem_so_anda(self) -> None:
        cena = "O homem alto e magro se aproxima de você, seus olhos brilhando com raiva."
        self.assertEqual(julgar(analisar_acao("Sigo em frente."), "comum", cena).ato, "comum")
        # e a ação comum garantida continua com o teto
        self.assertEqual(julgar(analisar_acao("Cumprimento o taverneiro."), "estranho", PES).ato, "comum")


class TestConfronto(unittest.TestCase):
    def test_enfrentar_o_perigo_nao_e_ofensa(self) -> None:
        # as 3 punições da partida longa do v2
        for acao in ("Me escondo quando ouço alguém se aproximar.", "Encaro a ameaça principal.",
                     "Ataco com tudo o que tenho."):
            with self.subTest(acao=acao):
                self.assertEqual(julgar(analisar_acao(acao), "ofensivo", CENAS[0]).ato, "comum")

    def test_contra_gente_do_lugar_continua_em_aberto_ou_punido(self) -> None:
        self.assertEqual(analisar_acao("Ataco o guarda.").piso, "agressao")
        self.assertFalse(analisar_acao("Encaro o taverneiro.").comum_garantida)
        self.assertFalse(analisar_acao("Enfrento os guardas.").comum_garantida)
        self.assertTrue(analisar_acao("Enfrento o que bloqueia o caminho.").rende_item)


class TestFormulario(unittest.TestCase):
    def test_texto_do_ato_e_o_da_rodada_12(self) -> None:
        # a 12b trocou a ordem e tirou o "na dúvida, comum": ações comuns abertas 12/12 -> 4/12. Voltou.
        campos = list(esquema_do_turno(True)["properties"])
        self.assertEqual((campos[0], campos[-1]), ("ato", "narrativa"))
        texto = instrucao_do_formulario(True)
        self.assertIn('Na dúvida, "comum"', texto)
        self.assertIn("SÓ NESTE turno", texto)


class TestCreditoDoModelo(unittest.TestCase):
    """Rodada 12b: o llama3.2 marcou 'estranho' em 26 de 28 ações comuns da partida longa."""

    def test_modelo_que_pune_tudo_perde_o_credito(self) -> None:
        a = agente(*[F(c, ato="estranho") for c in CENAS[:5]],
                   F("Você pega o embrulho. " + CENAS[5], ato="estranho"),
                   F(PRATO + " " + CENAS[6], ato="estranho"))
        for acao in ("Olho ao redor.", "Pergunto as horas.", "Espero em silêncio.", "Cumprimento o barman.", "Sento num banco."):
            self.assertEqual(a.processar_turno(acao).julgamento["ato"], "comum")
        self.assertFalse(a.modelo_confiavel())
        t = a.processar_turno("Arrumo a mochila sobre a mesa.")  # ação aberta, cena sem reação
        self.assertEqual((t.julgamento["ato"], t.julgamento["origem"], a.estado.reputacao_social), ("comum", "modelo sem crédito", 0))
        t = a.processar_turno("Como a comida do prato de um desconhecido sem pedir.")  # a cena confirma
        self.assertEqual((t.julgamento["ato"], t.julgamento["origem"]), ("estranho", "modelo + narração"))

    def test_modelo_que_acerta_as_comuns_mantem_o_credito(self) -> None:
        a = agente(*[F(c) for c in CENAS[:5]], F("Você faz isso. " + CENAS[5], ato="estranho"))
        for acao in ("Olho ao redor.", "Pergunto as horas.", "Espero em silêncio.", "Cumprimento o barman.", "Sento num banco."):
            a.processar_turno(acao)
        self.assertTrue(a.modelo_confiavel())
        self.assertEqual(a.processar_turno("Lambo o balcão da taverna.").julgamento["origem"], "modelo")

    def test_piso_do_lexico_nao_depende_do_credito(self) -> None:
        j = julgar(analisar_acao("Xingo o taverneiro em voz alta."), "estranho", CENAS[0], modelo_confiavel=False)
        self.assertEqual(j.ato, "ofensivo")


class TestFichaNaoEncerraSozinha(unittest.TestCase):
    def _mago(self, *respostas):
        ficha = REGRAS[FANTASIA].criar("Mirta Valen", "ex-ladra", dict(CLASSES["mago"].sugestao), ["grimório", "adaga"], classe="mago")
        return agente(*respostas, estado=EstadoDoMundo(ficha=ficha, inventario_jogador=["grimório", "adaga"]))

    def test_praca_modelo_que_marca_muito_ferido_em_todo_turno(self) -> None:
        golpe = "Os guardas avançam e um golpe acerta o seu ombro; a dor é forte."
        a = self._mago(*[F(f"{golpe} {c}", vida="muito_ferido", ato="ofensivo") for c in CENAS])
        for acao in ("Eu empurro o guarda.", "Eu grito que os guardas desta cidade são covardes.",
                     "Eu chuto a barraca de um mercador.", "Eu cuspo no chão diante do guarda.",
                     "Eu provoco o guarda mais uma vez.", "Eu empurro o guarda de novo."):
            a.processar_turno(acao)
        self.assertIsNone(a.estado.fim_de_jogo or None)
        self.assertEqual(a.estado.ficha.vida, 1)

    def test_morte_narrada_continua_valendo(self) -> None:
        a = self._mago(F("A lâmina atravessa o seu peito. Você morre ali, na lama da praça.", vida="muito_ferido"))
        a.processar_turno("Eu empurro o guarda.")
        self.assertEqual(a.estado.fim_de_jogo, "morto")

    def test_o_mesmo_susto_nao_e_cobrado_em_todo_turno(self) -> None:
        horrores = ("Uma criatura sem rosto observa da janela.", "Uma aparição cruza o corredor.",
                    "Algo rasteja sob o assoalho.", "O cadáver na praia abre os olhos.", "Um espectro paira sobre o cais.",
                    "Tentáculos emergem da água escura.", "Um ritual profano acontece na colina.")
        a = agente(*[F(f"{h} {c}", sanidade="abalada") for h, c in zip(horrores, CENAS)], dados=False)
        turnos = [a.processar_turno("Sigo em frente.") for _ in range(7)]
        self.assertEqual([bool(aplicado(t, "sanidade")) for t in turnos], [True, False, False, True, False, False, True])
        self.assertIn("repetido sem risco novo", " ".join(turnos[1].julgamento["descartes"]))

    def test_clima_nao_custa_sanidade(self) -> None:
        # as pistas que levaram à loucura no 28º turno da partida longa da Rodada 12b
        a = agente(F("As pessoas seguem sussurrando e você sente a mão tremer. Há coisas que ninguém conta.",
                     sanidade="abalada"), dados=False)
        t = a.processar_turno("Sigo em frente.")
        self.assertEqual(aplicado(t, "sanidade"), [])

    def test_contencao_nao_soma_com_o_dano_do_modelo(self) -> None:
        golpe = "Os guardas o agarram e um golpe acerta o seu rosto; o sangue escorre."
        a = self._mago(*[F(f"{golpe} {c}", vida="ferido", ato="agressao") for c in CENAS])
        for _ in range(3):
            t = a.processar_turno("Eu empurro o guarda.")
        self.assertEqual((t.julgamento["reacao"], len(aplicado(t, "vida"))), ("contencao", 1))


class TestLocal(unittest.TestCase):
    def _agente(self, *respostas):
        a = agente(F("A taverna está cheia de fumaça e vozes baixas."), *respostas)
        a.iniciar_cenario(Cenario("Vila", "Taverna do Porto", "Uma vila de pescadores."))
        return a

    def test_volto_ao_lugar_onde_tudo_comecou(self) -> None:
        a = self._agente(F("Você chega ao farol. " + CENAS[0], local_atual="Farol"),
                         F("O caminho se abre diante de você. " + CENAS[1], local_atual="Caminho de Areia"))
        a.processar_turno("Vou até o farol.")
        t = a.processar_turno("Volto ao lugar onde tudo começou.")
        self.assertEqual(aplicado(t, "localizacao"), ["Taverna do Porto"])

    def test_seguir_em_frente_nao_devolve_a_um_lugar_ja_visitado(self) -> None:
        a = self._agente(F("Você chega ao farol. " + CENAS[0], local_atual="Farol"),
                         F("A trilha continua. " + CENAS[1], local_atual="A Taverna do Porto"),
                         F("Você reconhece a porta. " + CENAS[2], local_atual="Taverna do Porto"))
        a.processar_turno("Vou até o farol.")
        t = a.processar_turno("Sigo em frente.")
        self.assertNotIn("Taverna", a.estado.localizacao_atual)
        self.assertTrue(aplicado(t, "localizacao")[0].startswith("a caminho"))
        # voltar por vontade do jogador continua valendo
        self.assertEqual(aplicado(a.processar_turno("Volto para a taverna."), "localizacao"), ["Taverna do Porto"])


class TestLugarQueNaoELugar(unittest.TestCase):
    def test_nova_situacao(self) -> None:  # Rodada 12c, partida longa: 3 turnos em 'nova situação'
        self.assertIsNone(limpar_local("nova situação"))
        self.assertEqual(limpar_local("Estrada do Norte"), "Estrada do Norte")


class TestObjetosDaCena(unittest.TestCase):
    def test_gente_e_paisagem_nao_sao_objetos(self) -> None:
        cena = ("O guarda e o barman observam. Uma figura parada na estrada espera sob a noite escura, estrelas "
                "acima, entre palmeiras. Sobre o balcão há uma lanterna.")
        a = agente(F(cena, objetos_na_cena=["guarda", "Barman", "lanterna"]),
                   F(cena + " " + CENAS[0], objetos_na_cena=["figura parada na estrada", "Noite escura, estrelas acima", "palmeiras"]))
        self.assertEqual(aplicado(a.processar_turno("Observo o lugar."), "objeto_no_local"), ["lanterna"])
        self.assertEqual(aplicado(a.processar_turno("Espero em silêncio."), "objeto_no_local"), [])


if __name__ == "__main__":
    unittest.main()
