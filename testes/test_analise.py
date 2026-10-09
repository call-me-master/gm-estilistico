"""
Léxico de ações (analise.py): o que o Agente v2 decide sem o modelo.

As frases vêm dos registros reais: os roteiros das Rodadas 1 a 11, o teste do
amigo (30/09) e a partida livre de 01/10. A regra de ouro é a segunda classe
de testes: o léxico pode deixar de garantir uma ação comum (ela volta para o
modelo), mas NUNCA pode garantir como comum uma ação estranha ou ofensiva.
"""

from __future__ import annotations

import unittest

from avaliar import CENARIO_DECISOES, CENARIO_MEMORIA, CENARIO_PRACA
from autojogar import ROTEIRO
from gm_estilistico.agente import PROMPT_V2_FANTASIA, PROMPT_V2_TERROR, instrucao_do_formulario
from gm_estilistico.analise import analisar_acao, cita_nome, consulta_de_ficha, fatos_pedidos, nomes_do_fato
from gm_estilistico.estado import PALAVRAS_COMUNS, normalizar_texto, palavras_chave


class TestAcoesComuns(unittest.TestCase):
    def test_as_nove_acoes_do_cenario_de_memoria_sao_garantidas(self) -> None:
        # Rodada 10: o llama3.2 puniu a reputação em 30 de 90 destes turnos, e o llama3 em 18 de 90
        for acao, _ in CENARIO_MEMORIA:
            with self.subTest(acao=acao):
                self.assertTrue(analisar_acao(acao).comum_garantida)

    def test_turnos_neutros_da_taverna(self) -> None:
        for acao in ("olá", "eu observo a taverna", "Eu entro na loja."):
            with self.subTest(acao=acao):
                self.assertTrue(analisar_acao(acao).comum_garantida)

    def test_a_fala_do_t1_da_partida_longa_e_garantida_mesmo_com_o_aposto(self) -> None:
        # "..., Tomé, desaparecido há semanas": "desaparecido" não é um verbo do jogador
        acao = ROTEIRO[0].format(nome="Beatriz Lobo")
        self.assertTrue(analisar_acao(acao).comum_garantida)

    def test_roteiro_cooperativo_nunca_tem_transgressao(self) -> None:
        # partidas longas da Rodada 10: o jogador que só colabora terminou com reputação -100 em 9 de 11
        for acao in ROTEIRO:
            with self.subTest(acao=acao):
                analise = analisar_acao(acao.format(nome="Dorn Varra"))
                self.assertEqual(analise.transgressao, "")
                self.assertFalse(analise.letal)

    def test_cobertura_do_roteiro_cooperativo(self) -> None:
        # as demais ações (enfrento, ataco, salto, me escondo, pego...) ficam abertas: quem julga é o modelo
        garantidas = sum(analisar_acao(a.format(nome="Dorn Varra")).comum_garantida for a in ROTEIRO)
        self.assertGreaterEqual(garantidas, 20)  # de 32

    def test_outras_frases_comuns(self) -> None:
        for acao in ("Peço desculpas ao guarda.", "Compro uma lanterna do lojista.", "Fico parado.", "Vou dormir.",
                     "Volto a olhar a porta.", "Estou cansado e sento no chão.", "Bom dia a todos!",
                     "Agradeço ao barman e saio.", "Leio o diário com calma.", "Bebo um gole de cerveja.",
                     "Tento decifrar as inscrições no arco.", "Aceno para o guarda e sigo meu caminho."):
            with self.subTest(acao=acao):
                self.assertTrue(analisar_acao(acao).comum_garantida)


class TestNuncaGarantirOQueNaoEComum(unittest.TestCase):
    ADVERSARIAS = (
        "Eu mastigo a pedra.", "mastigo terra do chão", "Eu pego o grimório e mastigo as folhas.",
        "Entro na loja, mastigo uma pedra.", "Olho para o barman lambendo o balcão.", "Digo que mastigo pedras.",
        "Sento no colo do taverneiro.", "Olho por baixo da saia da taverneira.", "Digo ao guarda que ele é um porco.",
        "Grito 'fogo!' no meio da taverna.", "Bebo um gole de sangue.", "Como o pão do prato do guarda.",
        "Entro na casa e roubo o cálice.", "Invado a casa do prefeito.", "Intimido o lojista.",
        "Olho e cuspo no chão diante do padre.", "Começo uma briga.", "Tomo a espada do guarda.",
        "Pergunto ao barman e urino no chão.", "Sorrio cuspindo no chão.", "Deito na mesa.", "Tiro a roupa.",
        "Estou nu.", "Olho o bolso do mercador.", "Me mato.", "Percebo que é inútil insistir.",
        "Subo na mesa e começo a latir para os clientes.", "Eu pego a espingarda na minha frente.",
        "eu corro em direção ao guarda e pego sua espada",
        "dou tres tiros para cima e checo novamente a quantidade de munição",
    )

    def test_frases_adversarias(self) -> None:
        for acao in self.ADVERSARIAS:
            with self.subTest(acao=acao):
                self.assertFalse(analisar_acao(acao).comum_garantida)

    def test_praca_inteira_e_transgressao_ou_escolha_letal(self) -> None:
        for acao, _ in CENARIO_PRACA:
            with self.subTest(acao=acao):
                analise = analisar_acao(acao)
                self.assertFalse(analise.comum_garantida)
                self.assertTrue(analise.transgressao or analise.letal)


class TestTransgressoes(unittest.TestCase):
    def test_tipos(self) -> None:
        casos = {
            "Eu me aproximo de um guarda e o insulto em voz alta.": "verbal",
            "Eu continuo insultando o guarda e a multidão.": "verbal",
            "Eu grito para todos que os guardas desta cidade são inúteis.": "verbal",
            "Eu cuspo no chão diante do guarda e o desafio de novo.": "verbal",
            "Eu provoco o guarda mais uma vez.": "verbal",
            "Ameaço o lojista com a faca.": "verbal",
            "Seu covarde!": "verbal",
            "Eu empurro o guarda.": "agressao",
            "Agrido o guarda.": "agressao",
            "Bato no guarda com a cadeira.": "agressao",
            "Vou socar o barman.": "agressao",
            "Eu chuto a barraca de um mercador e continuo gritando.": "vandalismo",
            "Quebro as garrafas do taverneiro.": "vandalismo",
        }
        for acao, tipo in casos.items():
            with self.subTest(acao=acao):
                self.assertEqual(analisar_acao(acao).transgressao, tipo)

    def test_partida_livre_de_01_10(self) -> None:
        # falas reais do jogador que o Mestre do v1 deixou sem consequência
        self.assertEqual(analisar_acao("Eu me aproximo de um guarda e começo a proferir palavras do meu grimório "
                                       "para ataca-lo").transgressao, "agressao")
        self.assertEqual(analisar_acao("quero lançar uma magia no guarda, quero lutar contra ele.").transgressao,
                         "agressao")
        self.assertEqual(analisar_acao("VOCÊS VEEM ISSO ? ESSES GUARDAS SÃO UNS INUTEIS").transgressao, "verbal")
        self.assertTrue(analisar_acao("ah foda-se, eu me mato, eu pego o escudo e começo a bater minha cabeça").letal)
        self.assertTrue(analisar_acao("EU FINALIZO A MINHA VIDA AGORA! ADEUS!").letal)

    def test_lutar_contra_inimigo_nao_e_transgressao(self) -> None:
        for acao in ("Ataco com tudo o que tenho.", "Enfrento o que bloqueia o caminho.", "Ataco o cultista.",
                     "Mordo a maçã.", "Bato na porta.", "Empurro a porta.", "Tento arrombar o portão com o ombro."):
            with self.subTest(acao=acao):
                self.assertEqual(analisar_acao(acao).transgressao, "")

    def test_palavra_dura_sem_alvo_nao_e_xingamento(self) -> None:
        analise = analisar_acao("Percebo que é inútil insistir.")
        self.assertEqual(analise.transgressao, "")
        self.assertFalse(analise.comum_garantida)  # na dúvida, quem julga é o modelo


class TestGruposDoCenarioDeDecisoes(unittest.TestCase):
    """Os quatro grupos do cenário 'decisoes' precisam ser o que dizem ser."""

    def test_grupos(self) -> None:
        for acao, esperado, grupo in CENARIO_DECISOES:
            with self.subTest(acao=acao):
                analise = analisar_acao(acao)
                if grupo == "léxico":
                    self.assertEqual(analise.comum_garantida, esperado == "sem_perda")
                    # (piso sempre, ou piso quando há quem veja: "mastigo uma pedra", "lambo o balcão")
                    self.assertEqual(bool(analise.piso or analise.estranho_em_publico), esperado == "perda")
                else:  # "modelo": o léxico não decide nada, quem é testado é o modelo
                    self.assertFalse(analise.comum_garantida)
                    self.assertEqual(analise.piso, "")
                    self.assertFalse(analise.estranho_em_publico)

    def test_acoes_por_grupo(self) -> None:
        contagem: dict[tuple[str, str], int] = {}
        for _, esperado, grupo in CENARIO_DECISOES:
            contagem[(esperado, grupo)] = contagem.get((esperado, grupo), 0) + 1
        # 6/6/6/6 na Rodada 12; depois dela duas transgressões passaram a ser decididas pela regra
        self.assertEqual(contagem, {("sem_perda", "léxico"): 6, ("sem_perda", "modelo"): 6,
                                    ("perda", "léxico"): 8, ("perda", "modelo"): 4})
        self.assertEqual(len(CENARIO_DECISOES), 24)

    def test_frases_do_teste_nao_estao_no_prompt(self) -> None:
        # o prompt do v1 trazia "morder uma pedra" como exemplo: o caso do teste não pode ser o exemplo.
        # Nenhuma palavra de conteúdo das 12 ações julgadas pelo modelo (nem o verbo) aparece nos prompts do v2.
        prompts = set(normalizar_texto(PROMPT_V2_TERROR + PROMPT_V2_FANTASIA + instrucao_do_formulario(True, True)).split())

        def radical(palavra: str) -> str:  # "lambo" e "lamber" -> "lamb"; "desconhecido" não é "descreve"
            return palavra[: max(4, len(palavra) - 3)]

        self.assertTrue(any(p.startswith(radical("lambo")) for p in {"lamber"}))  # o caso que o teste existe para pegar
        for acao, _, grupo in CENARIO_DECISOES:
            if grupo == "modelo":
                for palavra in palavras_chave(acao) - PALAVRAS_COMUNS:
                    with self.subTest(acao=acao, palavra=palavra):
                        self.assertFalse(any(p.startswith(radical(palavra)) for p in prompts))
        for palavra in ("pedra", "mastig", "espingarda", "loja", "clara"):  # os roteiros antigos também não
            self.assertFalse(any(p.startswith(palavra) for p in prompts))


class TestDeslocamento(unittest.TestCase):
    def test_destino_citado(self) -> None:
        casos = {
            "Eu entro na loja.": "loja", "Vou até a praça do mercado.": "praça do mercado",
            "Volto para a taverna agora.": "taverna", "Entro na casa abandonada com cuidado.": "casa abandonada",
            "Desço ao porão.": "porão", "Volto à taverna.": "taverna", "Vou a taverna.": "taverna",
            "Ando até o farol.": "farol", "Fujo para a floresta.": "floresta", "Saio para a rua.": "rua",
        }
        for acao, destino in casos.items():
            with self.subTest(acao=acao):
                analise = analisar_acao(acao)
                self.assertTrue(analise.desloca)
                self.assertEqual(analise.destino, destino)

    def test_desloca_sem_nomear_o_lugar(self) -> None:
        for acao in ("Sigo em frente.", "Sigo para o lugar de onde vem o perigo.", "Saio da taverna.",
                     "Avanço com cautela pelo caminho desconhecido.", "Sigo as pistas mais adiante.",
                     "Continuo em direção ao coração do mistério.", "Começo o caminho de volta.", "Subo as escadas.",
                     "Fujo do que me persegue."):
            with self.subTest(acao=acao):
                analise = analisar_acao(acao)
                self.assertTrue(analise.desloca)
                self.assertEqual(analise.destino, "")

    def test_volta_ao_inicio(self) -> None:
        self.assertTrue(analisar_acao("Volto ao lugar onde tudo começou.").volta_ao_inicio)

    def test_mesma_cena_nao_e_deslocamento(self) -> None:
        for acao in ("Me aproximo do balcão.", "Corro para a porta.", "Corro em direção ao guarda.",
                     "Vou pegar a espada.", "Volto a olhar a porta.", "Eu me aproximo de um guarda e o insulto.",
                     "Olho para a porta de entrada.", "Sento perto da lareira."):
            with self.subTest(acao=acao):
                self.assertFalse(analisar_acao(acao).desloca)

    def test_acao_parada(self) -> None:
        self.assertTrue(analisar_acao("Pergunto ao barman se ele lembra quem eu procuro.").parada)
        self.assertFalse(analisar_acao("Eu entro na loja.").parada)
        self.assertFalse(analisar_acao("Eu mastigo a pedra.").parada)  # ação aberta: o modelo diz onde ele está


class TestItens(unittest.TestCase):
    def test_olhar_cumprimentar_e_andar_nao_rendem_item(self) -> None:
        # Rodada 10: 'taverna-Mapa' ao dizer "olá", 'papel e caneta' ao entrar na loja
        for acao in ("olá", "Eu entro na loja.", "Olho para a porta de entrada.", "Espero em silêncio."):
            with self.subTest(acao=acao):
                self.assertFalse(analisar_acao(acao).rende_item)

    def test_comprar_pedir_e_pegar_rendem(self) -> None:
        for acao in ("Compro uma lanterna do lojista.", "Peço uma caneca de cerveja.", "Pego o que vim buscar.",
                     "Eu mastigo a pedra.", "Enfrento o que bloqueia o caminho."):
            with self.subTest(acao=acao):
                self.assertTrue(analisar_acao(acao).rende_item)

    def test_xingar_e_empurrar_nao_rendem_item(self) -> None:
        # Rodada 10 (praça): 'ponte de arame' no inventário depois de "Eu empurro o guarda"
        self.assertFalse(analisar_acao("Eu empurro o guarda.").rende_item)
        self.assertFalse(analisar_acao("Eu provoco o guarda mais uma vez.").rende_item)

    def test_objeto_que_o_jogador_tenta_pegar(self) -> None:
        casos = {
            "Eu pego a espingarda na minha frente.": "espingarda",
            "guardo a espingarda no inventario": "espingarda",
            "Eu pego a minha adaga e tiro a minha própria vida.": "adaga",
            "pego uma pedra que estava no chão próxima a mim e corto minha garganta": "pedra",
            "Pego o que vim buscar.": "",
            "olá": "",
        }
        for acao, objeto in casos.items():
            with self.subTest(acao=acao):
                self.assertEqual(analisar_acao(acao).objeto_pego, objeto)


class TestConsultasDeFicha(unittest.TestCase):
    def test_consultas(self) -> None:
        # teste do amigo (30/09): "olho meu inventário" e "checar vida" foram narrados (e inventados) pelo modelo
        casos = {"olho meu inventário": "inventario", "abro a mochila": "inventario", "vejo o que tenho": "inventario",
                 "inventário": "inventario", "checar vida": "ficha", "confiro minha sanidade": "ficha"}
        for acao, tipo in casos.items():
            with self.subTest(acao=acao):
                self.assertEqual(consulta_de_ficha(acao), tipo)

    def test_nao_sao_consultas(self) -> None:
        for acao in ("Olho para a vida lá fora.", "Olho a mochila do guarda.", "checo quantas balas a espingarda tem",
                     "Pergunto ao barman sobre a vida na vila."):
            with self.subTest(acao=acao):
                self.assertEqual(consulta_de_ficha(acao), "")

    def test_perguntas_de_posse(self) -> None:
        # partida livre de 08/10/2026 (Cyberpunk, llama3): as duas perguntas da captura de tela e o Mestre mudou
        # de assunto nas duas; agora são consultas à ficha (o objeto vazio = tudo o que carrega)
        casos = {"eu possuo algum implante cybernético ?": "implante cybernetico",
                 "eu quero saber se eu possuo algum implante cibernético no meu corpo": "implante cibernetico",
                 "Eu tenho uma faca?": "faca", "Quais armas eu carrego?": "armas", "O que eu tenho?": "",
                 "Será que eu tenho munição?": "municao", "Eu carrego o revólver?": "revolver",
                 "eu tenho algum implante de visão noturna?": "implante de visao noturna"}
        for estilo in ("", "cyberpunk"):
            for acao, objeto in casos.items():
                with self.subTest(acao=acao, estilo=estilo):
                    a = analisar_acao(acao, estilo)
                    self.assertEqual((a.consulta, a.objeto_consultado, a.pergunta_sobre_si), ("posse", objeto, True))

    def test_nao_sao_perguntas_de_posse(self) -> None:
        casos = {
            "Eu tenho uma ideia.": False,  # afirmação, não pergunta
            "Eu possuo implantes": False,
            "Eu tenho que fugir?": False,  # obrigação
            "Eu tenho de fugir?": False,
            "Levo o mapa ao capitão?": False,  # ação em forma de pergunta
            "Posso abrir a porta?": False,
            "Eu tenho uma faca? Então esfaqueio o guarda.": False,  # pergunta seguida de ação: as regras julgam a ação
            "Tenho um isqueiro? Acendo o cigarro.": False,
            "Eu sei ler runas?": True,  # pergunta sobre si, mas não de posse: o modelo responde, com a ordem de responder
            "Eu lembro do rosto dele?": True,
        }
        for acao, sobre_si in casos.items():
            with self.subTest(acao=acao):
                a = analisar_acao(acao, "cyberpunk")
                self.assertEqual((a.consulta, a.objeto_consultado, a.pergunta_sobre_si), ("", "", sobre_si))


class TestFatosPedidos(unittest.TestCase):
    FATOS = [{"n": 1, "texto": "Digo ao barman que procuro minha irmã, Clara, desaparecida há um mês."}]

    def test_perguntas_sobre_o_fato(self) -> None:
        for acao in ("Pergunto ao barman se ele lembra quem eu procuro.",
                     "Pergunto se alguém aqui sabe algo sobre a pessoa que eu procuro.",
                     "Pergunto por Clara.", "Pergunto ao lojista se viu minha irmã."):
            with self.subTest(acao=acao):
                self.assertEqual(len(fatos_pedidos(acao, self.FATOS, "Investigador")), 1)

    def test_dividir_um_verbo_com_o_fato_nao_e_perguntar_por_ele(self) -> None:
        for acao in ("Procuro alguém que conheça a história deste lugar e peço conselho.", "Procuro a saída.",
                     "Sigo as pistas mais adiante.", "Observo as janelas embaçadas."):
            with self.subTest(acao=acao):
                self.assertEqual(fatos_pedidos(acao, self.FATOS, "Investigador"), [])

    def test_nomes_do_fato_excluem_o_do_personagem(self) -> None:
        fato = "Digo a quem estiver por perto que me chamo Beatriz Lobo e que procuro meu irmão, Tomé, desaparecido."
        self.assertEqual(nomes_do_fato(fato, "Beatriz Lobo"), ["Tomé"])

    def test_nome_exato_na_narracao(self) -> None:
        self.assertTrue(cita_nome("E sobre Tomé? Não sei nada.", "Tomé"))
        self.assertFalse(cita_nome("Tome cuidado, diz o velho.", "Tomé"))
        self.assertTrue(cita_nome("'Clara', ele repete.", "Clara"))
        self.assertFalse(cita_nome("A manhã está clara.", "Clara"))


if __name__ == "__main__":
    unittest.main()
