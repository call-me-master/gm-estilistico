"""
Agente v4 — o Mestre de mesa (gm_estilistico/agente_v4.py)
==========================================================
O que estes testes garantem, com modelos roteirizados e trechos reais da Rodada 13 (llama3.2:3b):
1. o v4 decide como o v2 (as 12 garantias com os 6 modelos de bancada; a mesma resposta dá o mesmo julgamento,
   os mesmos itens e o mesmo lugar);
2. o Mestre não joga pelo jogador: sai a fala que a narração pôs na boca do personagem quando o jogador não disse
   nada; o nome do personagem vira "você" quando dá, e a cena é reescrita quando não dá; a memória do que o
   jogador declarou volta como narração ("Você pergunta por Tomé.");
3. cada pessoa fica onde estava: o prompt separa quem está nesta cena de quem ficou em outro lugar;
4. frases copiadas de até 12 turnos atrás saem; a ação repetida pede ao Mestre que faça algo acontecer;
5. o epílogo e o "da última vez" saem da memória, sem modelo.
O que eles NÃO garantem: que um modelo de verdade escreva melhor com o prompt do v4. Isso é a Rodada 14.
"""

from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path

from gm_estilistico.agente import PROMPT_V2_TERROR, AgenteV2, criar_agente
from gm_estilistico.agente_v4 import REGRAS_DO_MESTRE, AgenteV4, em_segunda_pessoa
from gm_estilistico.estado import EstadoDoMundo
from gm_estilistico.narrativa import GrafoDaJornada
from gm_estilistico.personagem import REGRAS

from test_agente_v2 import CENAS, F, Formulario

PROCURA = "Digo ao barman que procuro meu irmão, Tomé, desaparecido há semanas."
SONDA = "Pergunto se alguém aqui sabe algo sobre a pessoa que eu procuro."


def beatriz() -> EstadoDoMundo:
    d = REGRAS["terror"].aleatorio(random.Random(101))  # Beatriz Lobo, a ficha das partidas longas
    return EstadoDoMundo(ficha=REGRAS["terror"].criar(**d), inventario_jogador=list(d["itens"]))


def agente(*respostas, estado: EstadoDoMundo | None = None, classe=AgenteV4, **kw):
    kw.setdefault("dados", False)
    return classe(Formulario(*respostas), estado or EstadoDoMundo(), rng=random.Random(7), **kw)


def usuario(a, i: int = -1) -> str:
    return a.gerador.pedidos[i]["usuario"]


class TestMesmasRegrasDoV2(unittest.TestCase):
    def test_garantias_com_os_modelos_de_bancada(self) -> None:
        import garantias

        for estilo in ("", "cyberpunk"):
            tabela = garantias.conferir("v4", estilo)
            falhas = [(nome, d, r) for nome, por_defeito in tabela.items() for d, r in por_defeito.items() if r[0] < r[1]]
            with self.subTest(estilo=estilo or "medidos"):
                self.assertEqual(falhas, [])

    def test_a_mesma_resposta_da_o_mesmo_turno(self) -> None:
        respostas = [F("O barman franze a testa e enxuga um copo.", ato="ofensivo", local_atual="taverna"),
                     F("Você mastiga a pedra diante de todos. O barman arregala os olhos.", ato="estranho"),
                     F("Você sai e chega ao cais, onde as gaivotas gritam.", local_atual="cais")]
        v2, v4 = agente(*respostas, classe=AgenteV2), agente(*respostas)
        for acao in ("Pergunto ao barman as horas.", "Eu mastigo a pedra.", "Vou para o cais."):
            t2, t4 = v2.processar_turno(acao), v4.processar_turno(acao)
            with self.subTest(acao=acao):
                self.assertEqual(t2.narrativa_gerada, t4.narrativa_gerada)
                self.assertEqual(t2.atualizacoes_aplicadas, t4.atualizacoes_aplicadas)
                self.assertEqual({k: v for k, v in t4.julgamento.items() if k not in ("memoria", "conducao")},
                                 t2.julgamento)
        self.assertEqual((v2.estado.reputacao_social, v2.estado.localizacao_atual),
                         (v4.estado.reputacao_social, v4.estado.localizacao_atual))
        self.assertEqual(criar_agente("v4", Formulario(), EstadoDoMundo()).versao, "v4")

    def test_regras_do_mestre_no_prompt_do_v4_e_so_nele(self) -> None:
        v4 = agente()
        self.assertIn(REGRAS_DO_MESTRE, v4.prompt_sistema)
        self.assertTrue(v4.prompt_sistema.rstrip().endswith("são obrigatórias."))  # a última regra continua a última
        self.assertEqual(agente(classe=AgenteV2).prompt_sistema, PROMPT_V2_TERROR)


class TestNaoJogaPeloJogador(unittest.TestCase):
    def test_sai_a_fala_que_o_jogador_nao_disse(self) -> None:
        # Rodada 13 (terror, v2, T40): "Sigo em frente." e o personagem "diz" o que procura
        a = agente(F("Você continua em frente pela rua molhada. 'Procuro meu irmão, Tomé', você diz, a voz firme. "
                     "Uma janela se abre no alto e alguém observa você em silêncio."))
        t = a.processar_turno("Sigo em frente.")
        self.assertNotIn("você diz", t.narrativa_gerada)
        self.assertIn("Uma janela se abre", t.narrativa_gerada)
        self.assertIn("voz_do_personagem", t.consertos)

    def test_a_fala_fica_quando_o_jogador_falou(self) -> None:
        texto = "'Você viu meu irmão?', você pergunta. O barman balança a cabeça e volta a enxugar os copos."
        t = agente(F(texto)).processar_turno("Pergunto ao barman se ele viu meu irmão.")
        self.assertEqual(t.narrativa_gerada, texto)
        self.assertNotIn("voz_do_personagem", t.consertos)

    def test_nem_a_fala_do_outro_nem_a_cena_vazia(self) -> None:
        # a fala de quem olha "para você" é dele; e se tirar a frase deixaria a cena vazia, ela fica
        texto = "O barman olha para você e diz: 'Saia daqui.'"
        self.assertEqual(agente(F(texto)).processar_turno("Espero em silêncio.").narrativa_gerada, texto)
        so_fala = "'Quem?', você responde."
        self.assertEqual(agente(F(so_fala)).processar_turno("Espero em silêncio.").narrativa_gerada, so_fala)

    def test_nome_do_personagem_vira_voce(self) -> None:
        # Rodada 13 (fantasia, v3, T5): "Dorn Varra hesita, olhando para o velho sentado."
        casos = {
            "Beatriz Lobo hesita, olhando para o velho. 'Os riscos?', diz ele. O velho olha para você.":
                "Você hesita, olhando para o velho. 'Os riscos?', diz ele. O velho olha para você.",
            "As pessoas se voltam para Beatriz, olhando-a com curiosidade. Você sente o peso dos olhares.":
                "As pessoas se voltam para você, olhando-a com curiosidade. Você sente o peso dos olhares.",
            "'Algo está errado aqui...' Beatriz Lobo se inclina para frente. Você ouve o mar.":
                "'Algo está errado aqui...' Você se inclina para frente. Você ouve o mar.",
        }
        for antes, depois in casos.items():
            with self.subTest(antes=antes):
                self.assertEqual(em_segunda_pessoa(antes, "Beatriz Lobo"), (depois, False))

    def test_o_que_nao_e_o_personagem_agindo_fica(self) -> None:
        for texto in ("Você diz a todos que se chama Beatriz Lobo e que procura seu irmão.",  # o nome é o que ele É
                      "'Você está no caminho certo, Beatriz Lobo', diz o velho. Você assente.",  # dentro da fala
                      "A velha sussurra: 'E você, Beatriz, é a única que pode ir.' Você hesita.",
                      "Beatriz Lobo observa o porto.",  # sem "você": a cena inteira é reescrita (regra do v2)
                      "Você ouve passos. 'E você, Beatriz, é a única que pode despertá-la."):  # aspas que não fecham
            with self.subTest(texto=texto):
                self.assertEqual(em_segunda_pessoa(texto, "Beatriz Lobo"), (texto, False))

    def test_nome_seguido_de_ela_pede_reescrita(self) -> None:
        # Rodada 13 (terror, v3, T31): trocar só o nome deixaria "Ela hesita" sem dono
        texto = ("Beatriz Lobo sente uma ponta de medo. Você se aproxima do navio. Ela hesita por um momento e "
                 "sobe a escada.")
        self.assertEqual(em_segunda_pessoa(texto, "Beatriz Lobo"), (texto, True))
        # com outra pessoa no meio, o "ela" é dela
        outra = "Beatriz Lobo entra. Você vê a velha no canto. Ela acena."
        self.assertEqual(em_segunda_pessoa(outra, "Beatriz Lobo")[1], False)
        a = agente(F(texto), F("Você sente uma ponta de medo e hesita diante da escada do navio."), estado=beatriz())
        t = a.processar_turno("Subo no navio.")
        self.assertIn("terceira_pessoa", t.motivos_reescrita)
        self.assertEqual(t.narrativa_gerada, "Você sente uma ponta de medo e hesita diante da escada do navio.")

    def test_o_que_o_jogador_declarou_volta_como_narracao(self) -> None:
        a = agente(F("O barman ouve com atenção e assente devagar."), *[F(c) for c in CENAS[:3]],
                   F("O barman coça a barba e olha para a porta."), F("O barman coça a barba e olha para a porta."))
        a.processar_turno(PROCURA)
        for acao in ("Observo o salão.", "Sento perto da lareira.", "Espero a chuva passar."):
            a.processar_turno(acao)
        t = a.processar_turno(SONDA)
        self.assertTrue(t.narrativa_gerada.startswith("Você pergunta por Tomé. O barman coça a barba"))
        self.assertIn("memoria", t.consertos)


class TestCadaUmNoSeuLugar(unittest.TestCase):
    def test_quem_ficou_para_tras_nao_esta_nesta_cena(self) -> None:
        a = agente(F("O barman, um homem gordo, enxuga um copo. 'Tomé esteve aqui', diz o barman.", local_atual="taverna"),
                   F("Você sai e chega ao cais, onde as gaivotas gritam.", local_atual="cais"),
                   F("Ninguém no cais ouviu falar de Tomé. O vento frio sopra do mar."))
        a.processar_turno(PROCURA)
        a.processar_turno("Vou para o cais.")
        a.processar_turno("Pergunto se alguém aqui sabe algo sobre Tomé.")
        prompt = usuario(a)
        self.assertIn("Nesta cena agora: ninguém que o personagem já conheça.", prompt)
        self.assertIn("Em outros lugares (NÃO estão nesta cena", prompt)
        self.assertRegex(prompt, r"- o barman — ficou em taverna \(apareceu por último no turno 1\)")
        self.assertEqual(a.ultima_memoria.get("longe"), ["o barman"])

    def test_quem_esta_aqui(self) -> None:
        a = agente(F("O barman enxuga um copo. 'Mais uma?', diz o barman.", local_atual="taverna"), F("A chuva engrossa."))
        a.processar_turno("Peço uma cerveja.")
        a.processar_turno("Pergunto ao barman sobre a chuva.")
        prompt = usuario(a)
        self.assertIn("Nesta cena agora:\n- o barman — está aqui", prompt)
        self.assertNotIn("Em outros lugares", prompt)

    def test_a_caminho_o_lugar_de_onde_saiu_ficou_para_tras(self) -> None:
        a = agente(F("Você deixa a taverna para trás e segue pela estrada escura."), F("A estrada continua."))
        a.processar_turno("Saio da taverna.")
        self.assertTrue(a.estado.localizacao_atual.startswith("a caminho"))
        a.processar_turno("Olho em volta.")
        self.assertIn("Local atual: a caminho — o personagem saiu de taverna (que ficou para trás) e ainda não chegou "
                      "a outro lugar", usuario(a))


class TestRepeticaoEConducao(unittest.TestCase):
    def test_frase_copiada_de_longe_sai(self) -> None:
        # a frase do turno 1 volta no turno 7: fora da janela de 3 turnos do v2, dentro da de 12 do v4
        eco = CENAS[6]  # "O sino do porto toca ao longe, abafado pela neblina que sobe do mar."
        cenas = [F(eco)] + [F(c) for c in CENAS[:5]] + [F(f"Você caminha até a janela e encosta a testa no vidro. {eco}")]
        v3, v4 = agente(*cenas, classe=type(criar_agente("v3", Formulario(), EstadoDoMundo()))), agente(*cenas)
        for acao in ("Observo o salão.", "Sento perto da lareira.", "Peço uma caneca de vinho.", "Espero.",
                     "Olho pela janela.", "Escuto as conversas.", "Vou até a janela."):
            t3, t4 = v3.processar_turno(acao), v4.processar_turno(acao)
        self.assertIn(eco, t3.narrativa_gerada)
        self.assertEqual(t4.narrativa_gerada, "Você caminha até a janela e encosta a testa no vidro.")
        self.assertIn("repeticao", t4.consertos)

    def test_acao_repetida_pede_que_algo_aconteca(self) -> None:
        a = agente(*[F(c) for c in CENAS[:3]])
        t1 = a.processar_turno("Sigo em frente.")
        self.assertNotIn("O jogador repetiu a ação", usuario(a))
        t2 = a.processar_turno("Sigo em frente.")
        self.assertIn("O jogador repetiu a ação (“Sigo em frente.”)", usuario(a))
        self.assertTrue(t2.julgamento.get("conducao"))
        self.assertFalse(t1.julgamento.get("conducao"))


class TestFecharERetomar(unittest.TestCase):
    def test_epilogo_so_quando_a_historia_acaba(self) -> None:
        a = agente(F("O barman, um homem gordo, ouve tudo. 'Tomé esteve aqui', diz o barman.", local_atual="taverna"),
                   F("Você sai e chega ao cais, onde as gaivotas gritam.", local_atual="cais"), estado=beatriz())
        a.processar_turno(PROCURA)
        a.processar_turno("Vou para o cais.")
        self.assertEqual(a.epilogo(), "")
        a.estado.flags_jogador["historia_concluida"] = True
        texto = a.epilogo()
        self.assertTrue(texto.startswith("Epílogo de Beatriz Lobo. Caminho: taverna → cais."))
        self.assertIn("Pessoas que marcaram a história: o barman.", texto)
        self.assertIn("O que buscava: “procuro meu irmão, Tomé, desaparecido há semanas”.", texto)
        self.assertIn("Leva consigo:", texto)

    def test_epilogo_da_morte(self) -> None:
        a = agente(F("O barman ouve tudo.", local_atual="taverna"), estado=beatriz())
        a.processar_turno(PROCURA)
        a.estado.morrer("teste")
        self.assertIn("Buscava “procuro meu irmão, Tomé, desaparecido há semanas”; a busca ficou sem fim.", a.epilogo())

    def test_da_ultima_vez_ao_continuar_a_partida(self) -> None:
        a = agente(F("O barman, um homem gordo, ouve tudo. 'Tomé esteve aqui', diz o barman.", local_atual="taverna"),
                   F("O barman serve a cerveja e empurra a caneca até você."))
        self.assertEqual(a.recapitulacao(), "")
        a.processar_turno(PROCURA)
        a.processar_turno("Peço uma cerveja.")
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "partida.json"
            a.estado.salvar(caminho)
            de_volta = AgenteV4(Formulario(), EstadoDoMundo.carregar(caminho), jornada=GrafoDaJornada(), dados=False)
        texto = de_volta.recapitulacao()
        self.assertTrue(texto.startswith("Da última vez: você estava em taverna."))
        self.assertIn("O que você busca, nas suas palavras: “procuro meu irmão, Tomé, desaparecido há semanas”.", texto)
        self.assertIn("Por perto: o barman (já falou com você).", texto)


if __name__ == "__main__":
    unittest.main()
