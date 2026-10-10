"""
Memória do mundo — gm_estilistico/memoria.py
============================================
A leitura das narrações (quem aparece, quem diz o quê) com trechos REAIS das partidas longas da Rodada 12
(llama3 e llama3.2:3b, Agente v2). O que estes testes garantem: a leitura de cada caso; o que eles não
garantem: a leitura de toda narração possível (a amostra conferida à mão está no DIAGNÓSTICO, seção 12).
"""

from __future__ import annotations

import json
import unittest

from gm_estilistico.memoria import Pessoa, RegistroDePessoas, falas, mencoes, objetivo_declarado


def descricoes(texto: str) -> list[tuple[str, list[str], str, str]]:
    return [(m.nucleo, sorted(m.tracos), m.origem, m.nome) for m in mencoes(texto)]


class TestQuemAparece(unittest.TestCase):
    def test_papel_tracos_e_origem(self) -> None:
        casos = {
            "O homem bebendo sozinho em uma mesa olha para você.": [("homem", ["bebendo", "sozinho"], "", "")],
            "De repente, um homem de meia-idade surge à sua frente.": [("homem", ["de meia idade"], "", "")],
            "O capitão da vila está parado ao lado do farol.": [("capitao", [], "da vila", "")],
            "um homem idoso e barbudo se aproxima.": [("homem", ["barbudo", "idoso"], "", "")],
            "Você entra e vê o pescador João, sentado à barra.": [("pescador", [], "", "João")],
        }
        for texto, esperado in casos.items():
            with self.subTest(texto=texto):
                self.assertEqual(descricoes(texto), esperado)

    def test_nomes_e_apostos(self) -> None:
        # "a senhora Olímpia, proprietária da taverna" e "João, o dono da taverna": uma pessoa, não duas
        self.assertEqual(descricoes("A senhora Olímpia, proprietária da taverna, se aproxima de você."),
                         [("proprietaria", [], "da taverna", "Olímpia")])
        self.assertEqual(descricoes("João, o dono da taverna, olha para você."), [("dono", [], "da taverna", "João")])
        self.assertEqual(descricoes("O velho pescador, Gabriel, está sentado."), [("pescador", ["velho"], "", "Gabriel")])
        self.assertEqual(descricoes("O capitão da vila, um homem idoso e cansado, olha para você."),
                         [("capitao", ["cansado", "idoso"], "da vila", "")])
        self.assertEqual(descricoes("Você vê o Professor Jorge na mesa."), [("professor", [], "", "Professor Jorge")])

    def test_o_que_nao_e_alguem_na_cena(self) -> None:
        for texto in ("Ele era um pescador que desapareceu há tempo.",  # descreve alguém (Tomé), não põe na cena
                      "Ele parece ter sido o guardião da torre.",
                      "O farol queimado pendente da vigia parece um olho.",
                      "Os guardas cercam a praça.",  # grupo
                      "a casa do pescador fica no fim da rua."):  # depois de "do", quase nunca está na cena
            with self.subTest(texto=texto):
                self.assertEqual(mencoes(texto), [])
        # "e o guarda na prateleira" é o verbo guardar (uma das CENAS dos testes do v2)
        self.assertEqual([m.nucleo for m in mencoes("O barman enxuga um copo e o guarda na prateleira.")], ["barman"])

    def test_falas_entre_aspas_e_travessao(self) -> None:
        self.assertEqual([t for _, _, t in falas("'Riscos? Há muitos riscos', ele diz. 'Se quiser saber, arrisque.'")],
                         ["Riscos? Há muitos riscos", "Se quiser saber, arrisque."])
        self.assertEqual([t for _, _, t in falas("“Quem é você?”, pergunta o guarda.")], ["Quem é você?"])
        self.assertEqual([t for _, _, t in falas("— Quem é você? — pergunta o guarda.")], ["Quem é você?"])
        self.assertEqual(falas("Você olha a d'água e espera."), [])  # apóstrofo não abre fala


class TestQuemDizOQue(unittest.TestCase):
    """Narrações reais da partida longa de terror do llama3 (Rodada 12, v2, repetição 1)."""

    def setUp(self) -> None:
        self.r = RegistroDePessoas()

    def ler(self, n: int, local: str, texto: str) -> list[Pessoa]:
        return self.r.observar(texto, n, local, quem_joga="Beatriz Lobo", excluir=("Beatriz Lobo",))

    def test_ele_diz_continua_sendo_quem_estava_em_cena(self) -> None:
        self.ler(1, "taverna", "O homem bebendo sozinho em uma mesa olha para você com um olhar vazio, como se não "
                               "tivesse ouvido sua pergunta.")
        # a narração seguinte começa com "ele diz", sem dizer quem: é quem a anterior deixou em cena
        self.ler(4, "taverna", "'Você não é daqui', ele diz em um tom baixo. 'Ninguém investiga o que está "
                               "acontecendo aqui. Se você quiser saber o que está acontecendo, precisará encontrar o "
                               "capitão da vila. Ele é o único que sabe.'")
        bebado, = self.r.pessoas
        self.assertEqual(bebado.rotulo, "O homem bebendo sozinho")
        self.assertEqual(len(bebado.falas), 1)  # as duas falas do mesmo turno viram uma
        self.assertIn("precisará encontrar o capitão da vila", bebado.falas[0]["texto"])
        self.assertEqual(bebado.conhece, ["Beatriz Lobo"])
        # o capitão foi CITADO na fala, não apareceu: não entra como pessoa da cena
        self.assertFalse(any(p.nucleo == "capitao" for p in self.r.pessoas))

    def test_quem_se_apresenta_ganha_o_nome(self) -> None:
        self.ler(16, "Sala de Estudos",
                 "Você vê um homem sentado à mesa, estudando um Livro Antigo. Ele olha para você e sorri. 'Você é o "
                 "Beatriz Lobo', ele diz. 'Eu sou o Professor Jorge. Eu tenho informações sobre seu irmão, Tomé.'")
        jorge, = self.r.pessoas
        self.assertEqual((jorge.nome, jorge.chamada), ("Professor Jorge", "Professor Jorge"))
        self.assertIn("Eu tenho informações sobre seu irmão, Tomé.", jorge.falas[0]["texto"])
        self.ler(17, "Sala de Estudos", "Jorge fecha o livro. 'Tomé Lobo... isso é um nome que eu não ouço há "
                                        "muito tempo', ele diz.")
        self.assertEqual(len(self.r.pessoas), 1)  # "Jorge" sozinho é o mesmo Professor Jorge
        self.assertEqual([f["n"] for f in jorge.falas], [16, 17])

    def test_a_mesma_pessoa_em_outro_lugar_e_um_homem_qualquer_nao(self) -> None:
        self.ler(9, "Praia", "O capitão da vila está parado ao lado do farol, olhando para você com um olhar sério.")
        self.ler(29, "a caminho (saiu de taverna)",
                 "O capitão da vila, que está sentado em uma duna próxima, se levanta e se aproxima de você com um "
                 "olhar sério. 'Você não é o primeiro a vir aqui', diz ele.")
        capitao, = self.r.pessoas
        self.assertEqual((capitao.primeiro, capitao.ultimo, capitao.locais), (9, 29, ["Praia"]))
        self.assertEqual(capitao.falas[0]["texto"], "Você não é o primeiro a vir aqui")
        # "o homem", sem nada que o distinga e em outro lugar, não é o capitão nem vira pessoa nova
        self.ler(30, "Dunas", "O homem se aproxima de você.")
        self.assertEqual(len(self.r.pessoas), 1)

    def test_fala_de_alguem_que_a_regra_nao_sabe_quem_e_fica_sem_dono(self) -> None:
        self.ler(24, "portão em ruínas", "O homem idoso e barbudo se aproxima. 'Você está aqui para encontrar seu "
                                         "irmão?', ele pergunta.")
        # Rodada 12 (llama3, fantasia): "um deles pergunta" depois dos moradores — não é o velho
        self.ler(25, "portão em ruínas", "Os moradores se aproximam, curiosos. 'Você está louco?' um deles pergunta. "
                                         "'A cidade está sob o mar há mil anos!' outro acrescenta.")
        # e o que está escrito não é fala de ninguém, nem a fala imaginada
        self.ler(26, "portão em ruínas", "Sobre a porta da torre, você vê uma mensagem escrita: 'Siga o farol.'")
        self.ler(27, "portão em ruínas", "O homem idoso e barbudo olha para você como se estivesse dizendo: "
                                         "'Você não está pronto'.")
        velho, = self.r.pessoas
        self.assertEqual([f["n"] for f in velho.falas], [24])

    def test_a_fala_do_personagem_nao_e_de_ninguem(self) -> None:
        self.ler(5, "taverna", "O barman olha para você. 'Sim, eu preciso encontrar minha irmã', você responde.")
        barman, = self.r.pessoas
        self.assertEqual(barman.falas, [])

    def test_adverbio_no_comeco_da_frase_nao_e_nome(self) -> None:
        # Rodada 14 (terror, v4): "Súbito, a figura se vira" deu à figura o nome "Súbito", a memória o pôs no
        # prompt e o modelo fez dele um personagem ("Súbito sorri amavelmente")
        for frase in ("Súbito, a figura se vira e olha para você.", "Lentamente, o guarda se vira.",
                      "Felizmente, a mulher para de gritar."):
            with self.subTest(frase=frase):
                self.assertEqual([m.nome for m in mencoes(frase)], [""])
        self.assertEqual([m.nome for m in mencoes("João, o dono da taverna, sorri.")], ["João"])

    def test_quem_recebe_a_pergunta_nao_e_quem_pergunta(self) -> None:
        # Rodada 13 (llama3.2:3b, memória, v2): a pergunta do personagem ia para o barman
        self.ler(8, "taverna", "O barman limpa o balcão.")
        self.ler(9, "taverna", "Você olha para o barman com determinação e pergunta: 'Você lembra de alguém "
                               "procurando? Clara.' O barman hesita.")
        # ...e a resposta de quem recebeu continua sendo dele
        self.ler(10, "taverna", "Você olha para o barman, que responde: 'Nunca ouvi esse nome.'")
        self.ler(11, "taverna", "Enquanto você conversa com o barman, ele diz: 'Volte amanhã.'")
        barman, = self.r.pessoas
        self.assertEqual([f["texto"] for f in barman.falas], ["Nunca ouvi esse nome.", "Volte amanhã."])

    def test_onde_cada_pessoa_ficou(self) -> None:
        self.ler(1, "portão em ruínas", "Um velho sentado no chão olha para você.")
        self.ler(2, "a caminho (saiu de portão em ruínas)", "O vento sopra forte.")
        self.ler(3, "praia", "O pescador conserta a rede.")
        velho, pescador = self.r.pessoas
        self.assertEqual((velho.onde, pescador.onde), ("portão em ruínas", "praia"))
        self.ler(4, "a caminho (saiu de praia)", "O pescador caminha ao seu lado.")
        self.assertEqual(pescador.onde, "a caminho (saiu de praia)")
        self.assertEqual(pescador.locais, ["praia"])  # ("a caminho" não é lugar da história)

    def test_frase_em_que_o_personagem_fala(self) -> None:
        from gm_estilistico.memoria import fala_do_personagem
        # trechos reais da Rodada 13 (llama3.2:3b)
        do_personagem = (
            "'Procuro meu irmão, Tomé', você diz, a voz firme.",
            "Você se aproxima do barman e diz: 'Procuro meu irmão, Tomé. Você ouviu alguma coisa sobre ele?'",
            "'Quem?' você responde, mas o barman não parece ter uma resposta clara.",
            "Você se vira para a velha e pergunta: 'O que aconteceu aqui?'",
        )
        de_outro = (
            "Ele vê você e, com um gesto de desespero, grita: 'Não! Não é isso!'",
            "Ele inclina-se para frente, como se tentasse persuadir você, e diz: 'Você não parece bem.'",
            "O barman olha para você e diz: 'Saia daqui.'",
            "'Quem é você?', pergunta uma voz.",
            "Você olha em volta e alguém grita: 'Fuja!'",
            "Você vê uma mensagem escrita na porta: 'Siga o farol.'",
            "Você entra na taverna.",
        )
        for frase in do_personagem:
            with self.subTest(frase=frase):
                self.assertTrue(fala_do_personagem(frase))
        for frase in de_outro:
            with self.subTest(frase=frase):
                self.assertFalse(fala_do_personagem(frase))

    def test_persistencia_e_limite_de_falas(self) -> None:
        self.ler(1, "taverna", "O barman limpa um copo.")
        barman, = self.r.pessoas
        for n in range(2, 40):
            self.ler(n, "taverna", f"'Esta é a fala número {n} do barman', diz o barman.")
        self.assertEqual(len(barman.falas), 24)
        self.assertEqual(barman.falas[-1]["n"], 39)
        de_volta = RegistroDePessoas.de_dict(json.loads(json.dumps(self.r.como_dict())))
        self.assertEqual(de_volta.como_dict(), self.r.como_dict())
        self.assertEqual(RegistroDePessoas.de_dict(None).pessoas, [])
        self.assertEqual(RegistroDePessoas.de_dict({"pessoas": [{"lixo": 1}, "x"]}).pessoas, [])


class TestObjetivo(unittest.TestCase):
    def test_o_que_o_jogador_disse_que_busca(self) -> None:
        fatos = [{"n": 2, "texto": "Digo a quem estiver por perto que me chamo Beatriz Lobo e que procuro meu irmão, "
                                   "Tomé, desaparecido há semanas."}]
        self.assertEqual(objetivo_declarado(fatos), "procuro meu irmão, Tomé, desaparecido há semanas")
        self.assertEqual(objetivo_declarado([], "Médica de clínica clandestina. Jurei vingar a morte da minha "
                                                "irmã Clara."), "Jurei vingar a morte da minha irmã Clara")
        self.assertEqual(objetivo_declarado([{"n": 1, "texto": "Me chamo Lia."}], "Uma ladra de Ribeira."), "")


if __name__ == "__main__":
    unittest.main()
