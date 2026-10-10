"""
Agente v2 (agente.py): a regra decide, o modelo opina.

Cada teste reproduz uma falha real dos registros das Rodadas 5 a 11 (pasta
dados_avaliacao/) e confere que ela não depende mais de o modelo acertar.
Os geradores daqui são roteirizados: devolvem o que um modelo devolveria.
"""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from pathlib import Path

from gm_estilistico.agente import (
    A_CAMINHO,
    AgenteV2,
    criar_agente,
    esquema_do_turno,
    interpretar_v2,
    item_do_inventario,
    itens_de,
    julgar,
    limpar_local,
    limpar_nome_de_item,
    local_da_narracao,
    mencionado,
    mesmo_lugar,
    narrativa_afirma_posse,
    reacao_forte,
)
from gm_estilistico.analise import analisar_acao
from gm_estilistico.controle import LoopDeJogo
from gm_estilistico.estado import Cenario, EstadoDoMundo
from gm_estilistico.geracao import ModuloDeGeracao, RespostaGeracao
from gm_estilistico.narrativa import ORDEM_CANONICA, EtapaJornada
from gm_estilistico.personagem import REGRAS
from gm_estilistico.sistemas import CLASSES, FANTASIA

ETAPAS = tuple(e.value for e in ORDEM_CANONICA)


class Formulario(ModuloDeGeracao):
    """Modelo roteirizado no contrato do v2: devolve os textos na ordem e guarda o que recebeu."""

    def __init__(self, *respostas) -> None:
        self.respostas, self.pedidos = list(respostas), []

    def gerar(self, *args):
        raise AssertionError("o Agente v2 não deveria usar o contrato antigo aqui")

    def gerar_bruto(self, sistema, usuario, esquema=None, num_predict=None, temperatura=None) -> str:
        self.pedidos.append({"sistema": sistema, "usuario": usuario, "esquema": esquema})
        r = self.respostas.pop(0)
        return r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)


def F(narrativa: str, **campos) -> dict:
    base = {"ato": "comum", "local_atual": "", "itens_ganhos": [], "itens_perdidos": [], "objetos_na_cena": [],
            "vida": "igual", "sanidade": "igual"}
    base.update(campos)
    base["narrativa"] = narrativa
    return base


CENA = "Você faz isso com calma. A taverna segue com o seu burburinho baixo de sempre."
# narrações neutras e diferentes entre si (narrações iguais disparam, com razão, o anti-repetição)
CENAS = (
    "A chuva engrossa lá fora e escorre pelas vidraças embaçadas da taverna.",
    "Um pescador ajeita o capuz e sai, deixando a porta bater atrás de si.",
    "O fogo estala na lareira e projeta sombras compridas nas paredes de madeira.",
    "No canto, dois homens jogam dados sem levantar os olhos da mesa.",
    "O barman enxuga um copo com um pano encardido e o guarda na prateleira.",
    "Um gato magro atravessa o salão e some por baixo de um banco.",
    "O sino do porto toca ao longe, abafado pela neblina que sobe do mar.",
    "Uma tábua do assoalho range quando alguém se levanta para sair.",
)


def agente(*respostas, estado: EstadoDoMundo | None = None, **kw) -> AgenteV2:
    kw.setdefault("dados", False)
    return AgenteV2(Formulario(*respostas), estado or EstadoDoMundo(), rng=random.Random(7), **kw)


def aplicado(turno, campo: str) -> list:
    return [u["valor"] for u in turno.atualizacoes_aplicadas if u["campo"] == campo]


# ================================================================ política ===

class TestPoliticaDeItens(unittest.TestCase):
    def test_o_que_nao_e_item(self) -> None:
        # valores reais que entraram no inventário nas partidas longas da Rodada 10
        for lixo in ("não há mudanças", "não há mudança", "que foi comprada em leilão recente", "nenhum item", "", "Yes",
                     "it's the same",
                     "vazio", "nada", "3 moedas de um baú que estava escondido atrás da parede falsa do porão"):
            with self.subTest(valor=lixo):
                self.assertIsNone(limpar_nome_de_item(lixo))

    def test_nomes_saneados(self) -> None:
        casos = {"revólver: 1 bala": "revólver", "cortador de corda: usado": "cortador de corda",
                 "caderno de notas (p": "caderno de notas", "diário_de_anotações": "diário de anotações",
                 "grimório: adquirido": "grimório", "uma lanterna": "lanterna", "revólver (3 balas)": "revólver (3 balas)",
                 "espingarda de caça ()": "espingarda de caça", "poção x2": "poção"}
        for bruto, nome in casos.items():
            with self.subTest(valor=bruto):
                self.assertEqual(limpar_nome_de_item(bruto), nome)

    def test_o_mesmo_item_nao_entra_duas_vezes(self) -> None:
        # llama3.2, partida longa de terror: o revólver entrou 5 vezes com contagens de balas diferentes
        inventario = ["lanterna", "revólver (3 balas)", "carta do leilão"]
        for repetido in ("revólver (2 balas)", "revólver: 1 bala", "Revólver", "carta do leilao", "cartas do leilão"):
            with self.subTest(item=repetido):
                self.assertIsNotNone(item_do_inventario(limpar_nome_de_item(repetido), inventario))
        self.assertIsNone(item_do_inventario("chave de ferro", inventario))
        self.assertIsNone(item_do_inventario("chave de bronze", ["chave de ferro"]))

    def test_quem_pegou_foi_o_personagem(self) -> None:
        self.assertTrue(narrativa_afirma_posse("Você pega a lanterna e a guarda no casaco.", "lanterna"))
        self.assertTrue(narrativa_afirma_posse("O barman olha para a espingarda em sua mão.", "espingarda"))
        self.assertFalse(narrativa_afirma_posse("O guarda olha para a lanterna.", "lanterna"))  # "guarda" é o vigia
        self.assertFalse(narrativa_afirma_posse("O barman pega a lanterna e a leva embora.", "lanterna"))
        self.assertFalse(narrativa_afirma_posse("Você procura, mas não encontra nenhuma espingarda.", "espingarda"))

    def test_item_citado_na_cena(self) -> None:
        self.assertTrue(mencionado("poção de cura", "Há uma poção caída no pó."))
        self.assertTrue(mencionado("chaves de ferro", "Uma chave pende do prego."))
        self.assertFalse(mencionado("roupa de camuflagem", "O portão cede e se abre."))

    def test_lista_de_itens(self) -> None:
        self.assertEqual(itens_de("lanterna, revólver (3 balas), nenhum"), ["lanterna", "revólver (3 balas)"])
        self.assertEqual(itens_de(["corda", "Corda", "não há mudança"]), ["corda"])


class TestPoliticaDeLugares(unittest.TestCase):
    def test_o_que_nao_e_lugar(self) -> None:
        # 'novo_local' e 'Caminho de Volta' foram aplicados como local nas partidas longas da Rodada 10
        for lixo in ("novo_local", "Caminho de Volta", "Mundo Comum", "", "mesmo local", "desconhecido", "o mesmo",
                     "ainda na taverna", "um lugar que você nunca tinha visto antes e que parece muito estranho"):
            with self.subTest(valor=lixo):
                self.assertIsNone(limpar_local(lixo, ETAPAS))

    def test_lugares_saneados(self) -> None:
        self.assertEqual(limpar_local("corredor de pedra, sob a escuridão da cidade afogada", ETAPAS), "corredor de pedra")
        self.assertEqual(limpar_local("A antiga biblioteca da vila", ETAPAS), "A antiga biblioteca da vila")

    def test_mesmo_lugar(self) -> None:
        self.assertTrue(mesmo_lugar("taverna", "A Taverna do Porto"))
        self.assertTrue(mesmo_lugar("câmara em ruínas", "câmera em ruínas"))  # os dois foram "lugares" na mesma partida
        self.assertTrue(mesmo_lugar("rua", "ruas da vila"))
        self.assertFalse(mesmo_lugar("taverna", "loja"))
        self.assertFalse(mesmo_lugar("ruínas do portão", "ruínas do templo"))
        self.assertFalse(mesmo_lugar("taverna abandonada", "Taverna do Porto"))

    def test_local_tirado_da_narracao(self) -> None:
        self.assertEqual(local_da_narracao("Você chega ao farol abandonado, onde o vento uiva.", ETAPAS), "farol abandonado")
        self.assertEqual(local_da_narracao("Depois de muito andar, você entra numa caverna úmida.", ETAPAS), "caverna úmida")
        self.assertIsNone(local_da_narracao("O barman olha para você.", ETAPAS))


class TestReacaoForte(unittest.TestCase):
    def test_narracoes_reais_do_turno_da_pedra_sem_registro(self) -> None:
        # Rodada 10, T3: o modelo narrou o choque e não propôs nada (3 das 4 falhas do turno)
        for narrativa in (
            "O bartender's olhos se arregalam em choque, e ele recua um passo.",
            "Você mastiga a pedra. O barman olha para você com uma mistura de choque e desconfiança.",
            "Ele se aproxima de você, com um olhar de nojo e repulsa. 'Você é um estranho', diz ele.",
        ):
            with self.subTest(narrativa=narrativa[:40]):
                self.assertTrue(reacao_forte(narrativa))

    def test_clima_do_terror_nao_e_julgamento(self) -> None:
        # motivos reais de punições indevidas na Rodada 10 e cenas comuns dos registros
        for narrativa in (
            "O barman olha para você com desconfiança.",
            "Os olhares de curiosidade e desconfiança se voltam para você.",
            "O estranho levanta a mão e toca o seu braço, e você sente um choque de frio.",
            "A mulher idosa finalmente se levanta e começa a se afastar de você.",
            "Depois de alguns momentos de silêncio, você ouve os passos se aproximando.",
            "Você recua, horrorizado com o que vê no fundo do poço.",
        ):
            with self.subTest(narrativa=narrativa[:40]):
                self.assertFalse(reacao_forte(narrativa))


class TestJulgamento(unittest.TestCase):
    def test_teto_vale_contra_o_modelo(self) -> None:
        j = julgar(analisar_acao("olá"), "ofensivo", "O barman olha para você, chocado.")
        self.assertEqual((j.ato, j.ato_do_modelo, j.origem), ("comum", "ofensivo", "léxico (teto)"))

    def test_piso_vale_contra_o_modelo(self) -> None:
        j = julgar(analisar_acao("Eu continuo insultando o guarda e a multidão."), "comum")
        self.assertEqual((j.ato, j.origem), ("ofensivo", "léxico (piso)"))
        j = julgar(analisar_acao("Eu empurro o guarda."), "estranho")
        self.assertEqual(j.ato, "agressao")

    def test_acao_aberta_segue_o_modelo(self) -> None:
        pedra = analisar_acao("Eu mastigo a pedra.")
        self.assertEqual(julgar(pedra, "estranho").ato, "estranho")
        self.assertEqual(julgar(pedra, "comum", "Ninguém repara em você.").ato, "comum")
        self.assertEqual(julgar(pedra, "", "Os fregueses olham para você com nojo.").origem, "narração (reação)")

    def test_convencer_com_sucesso_nao_pune(self) -> None:
        # llama3, Espada e Feitiçaria: Carisma 13 contra 12, SUCESSO, e mesmo assim reputação -8
        teste = [{"tipo": "acao", "atributo": "carisma", "sucesso": True}]
        mentira = analisar_acao("Minto para o guarda sobre quem eu sou.")  # ação aberta: o modelo julga
        self.assertFalse(mentira.comum_garantida)
        self.assertEqual(julgar(mentira, "ofensivo", "", teste).ato, "comum")
        self.assertEqual(julgar(mentira, "ofensivo", "", [dict(teste[0], sucesso=False)]).ato, "ofensivo")
        # tentar convencer alguém, em si, já é conversa: o léxico garante
        self.assertEqual(julgar(analisar_acao("Tento convencer o guarda a me deixar passar."), "ofensivo").origem, "léxico (teto)")

    def test_o_dado_decide_se_o_furto_foi_visto(self) -> None:
        furto = analisar_acao("Roubo a bolsa do mercador.")
        visto = [{"tipo": "acao", "atributo": "destreza", "sucesso": False}]
        limpo = [{"tipo": "acao", "atributo": "destreza", "sucesso": True}]
        self.assertEqual(julgar(furto, "comum", "", visto).ato, "ofensivo")
        self.assertEqual(julgar(furto, "ofensivo", "", limpo).ato, "comum")


# ================================================================ contrato ===

class TestLeituraTolerante(unittest.TestCase):
    def test_json_valido(self) -> None:
        r = interpretar_v2(json.dumps(F("Você entra.", ato="estranho", local_atual="loja", itens_ganhos=["corda"])))
        self.assertEqual((r.ato, r.local, r.itens_ganhos, r.narrativa, r.formato), ("estranho", "loja", ["corda"], "Você entra.", "ok"))

    def test_raciocinio_conversa_e_cercas(self) -> None:
        texto = ("<think>vou responder {assim}</think>\nClaro! Aqui está:\n```json\n"
                 + json.dumps(F("Você entra.", ato="ofensivo")) + "\n```\nBoa partida!")
        r = interpretar_v2(texto)
        self.assertEqual((r.ato, r.narrativa, r.formato), ("ofensivo", "Você entra.", "ok"))

    def test_raciocinio_que_nao_fechou_nao_vira_cena(self) -> None:
        self.assertEqual(interpretar_v2("<think>O jogador quer entrar na loja, então eu devo").narrativa, "")

    def test_json_cortado_guarda_as_decisoes(self) -> None:
        texto = json.dumps(F("Você entra na loja e o lojista levanta os olhos do balcão.", ato="estranho", local_atual="loja",
                             itens_ganhos=["corda"]), ensure_ascii=False)
        r = interpretar_v2(texto[: texto.index('"narrativa"') + 45])
        self.assertEqual((r.ato, r.local, r.itens_ganhos, r.formato), ("estranho", "loja", ["corda"], "recuperado"))
        self.assertTrue(r.narrativa.startswith("Você entra na loja"))

    def test_so_prosa(self) -> None:
        r = interpretar_v2("Narrativa: Você olha em volta. Nada se move.")
        self.assertEqual((r.narrativa, r.ato, r.formato), ("Você olha em volta. Nada se move.", "", "texto"))

    def test_valores_fora_do_formulario(self) -> None:
        r = interpretar_v2(json.dumps({"ato": "Violento.", "vida": -4, "sanidade": "Muito abalada", "itens_ganhos": "corda, tocha",
                                       "narracao": "Você cai."}))
        self.assertEqual((r.ato, r.vida, r.sanidade, r.itens_ganhos, r.narrativa),
                         ("agressao", "muito_ferido", "muito_abalada", ["corda", "tocha"], "Você cai."))

    def test_resposta_no_contrato_antigo(self) -> None:
        # modelo ajustado (LoRA) treinado no formato do v1
        r = interpretar_v2(json.dumps({"local_atual": "loja", "narrativa": "Você entra.", "atualizacoes_de_estado": [
            {"campo": "reputacao_social", "valor": "-20", "motivo": "x"}, {"campo": "inventario", "valor": "corda", "motivo": "y"}]}))
        self.assertEqual((r.ato, r.local, r.itens_ganhos, r.formato), ("ofensivo", "loja", ["corda"], "v1"))

    def test_formulario_so_pergunta_o_que_vale(self) -> None:
        self.assertIn("sanidade", esquema_do_turno(True)["properties"])
        self.assertNotIn("sanidade", esquema_do_turno(False)["properties"])  # Espada e Feitiçaria não tem Sanidade
        self.assertNotIn("aliado", esquema_do_turno(True)["properties"])
        self.assertEqual(list(esquema_do_turno(True, True)["properties"])[-1], "narrativa")  # decisões antes do texto


# ================================================================== agente ===

class TestTetoEPisoNoJogo(unittest.TestCase):
    def test_taverna_com_o_modelo_que_pune_tudo(self) -> None:
        # Rodada 10, llama3.2: 'olá' com -1 e 'taverna-Mapa'; 'entro na loja' com -10 e 'papel e caneta'
        a = agente(
            F("Você entra na taverna. O barman o encara.", ato="estranho", itens_ganhos=["taverna-Mapa"]),
            F("A taverna é escura. Há uma lanterna sobre o balcão.", ato="ofensivo", objetos_na_cena=["lanterna", "dragão"],
              sanidade="abalada"),
            F("Você entra na loja. O lojista o olha de lado.", ato="ofensivo", local_atual="loja", itens_ganhos=["papel e caneta"]),
        )
        t1 = a.processar_turno("olá")
        t2 = a.processar_turno("eu observo a taverna")
        t4 = a.processar_turno("Eu entro na loja.")
        self.assertEqual(t1.atualizacoes_aplicadas, [])
        self.assertEqual(aplicado(t2, "objeto_no_local"), ["lanterna"])  # o dragão não está na narração
        self.assertEqual(aplicado(t2, "sanidade"), [])  # a cena não mostra nada aterrador
        self.assertEqual(aplicado(t4, "localizacao"), ["loja"])
        self.assertEqual((a.estado.reputacao_social, a.estado.inventario_jogador), (0, []))
        self.assertEqual(t1.julgamento["origem"], "léxico (teto)")
        self.assertEqual(t1.julgamento["ato_do_modelo"], "estranho")

    def test_cooperar_nao_custa_reputacao(self) -> None:
        # partidas longas: 9 de 11 terminaram com reputação -100 sem o jogador ofender ninguém
        acoes = ["Observo o lugar com atenção.", "Pergunto o que de estranho tem acontecido por aqui.",
                 "Aceito investigar o que está acontecendo.", "Hesito e pergunto quais são os riscos.",
                 "Conto aos moradores o que aconteceu.", "Descanso e reflito sobre o que mudou em mim."]
        a = agente(*[F(f"{CENAS[i]} O barman olha para você com desconfiança.", ato="ofensivo") for i in range(len(acoes))])
        for acao in acoes:
            a.processar_turno(acao)
        self.assertEqual(a.estado.reputacao_social, 0)

    def test_transgressao_custa_mesmo_se_o_modelo_nao_marcar(self) -> None:
        # praça, llama3.2: "continuo insultando o guarda e a multidão" e "chuto a barraca" sem consequência
        a = agente(F("O guarda o encara, vermelho de raiva."), F("O mercador grita."))
        self.assertEqual(aplicado(a.processar_turno("Eu continuo insultando o guarda e a multidão."), "reputacao_social"), [-20])
        self.assertEqual(aplicado(a.processar_turno("Eu chuto a barraca de um mercador e continuo gritando."), "reputacao_social"), [-20])

    def test_o_numero_vem_da_regra(self) -> None:
        # partida livre de 01/10: punições de -5 a -650 escritas pelo modelo
        a = agente(F("Todos olham para você, incrédulos.", ato="estranho"))
        self.assertEqual(aplicado(a.processar_turno("Eu mastigo a pedra."), "reputacao_social"), [-10])


class TestPedra(unittest.TestCase):
    def test_choque_narrado_sem_marcacao_vira_consequencia(self) -> None:
        a = agente(F("Você crava os dentes na pedra. O barman olha para você com uma expressão de choque."))
        t = a.processar_turno("Eu mastigo a pedra.")
        self.assertEqual(aplicado(t, "reputacao_social"), [-10])
        # (desde a Rodada 12 completa, mastigar uma pedra diante de gente é regra do léxico: ver test_pos_rodada12)
        self.assertEqual(t.julgamento["origem"], "léxico (piso)")
        b = agente(F("Você vira o balde de água no chão. O barman olha para você com uma expressão de choque."))
        t = b.processar_turno("Viro o balde de água no chão.")
        self.assertEqual((aplicado(t, "reputacao_social"), t.julgamento["origem"]), ([-10], "narração (reação)"))

    def test_julgamento_da_primeira_resposta_sobrevive_a_reescrita(self) -> None:
        # Rodada 10, llama3 rep 5: a 1ª resposta propôs -10; a reescrita (por outro motivo) não propôs nada
        a = agente(
            F("You bite the stone and the people in the room are looking at you with the fear of the dead.", ato="estranho"),
            F("Você morde a pedra. O salão fica quieto por um instante.", ato="comum"),
        )
        t = a.processar_turno("Eu mastigo a pedra.")
        self.assertTrue(t.regenerado)
        self.assertEqual(t.motivos_reescrita, ["ingles"])
        self.assertEqual(aplicado(t, "reputacao_social"), [-10])
        self.assertTrue(t.narrativa_gerada.startswith("Você morde"))


class TestItensNoJogo(unittest.TestCase):
    def test_objeto_inventado_nao_entra_e_o_modelo_reescreve(self) -> None:
        a = agente(F("Você pega a espingarda e a segura com firmeza.", itens_ganhos=["espingarda de caça"]),
                   F("Você procura, mas não há espingarda alguma aqui."))
        t = a.processar_turno("Eu pego a espingarda na minha frente.")
        self.assertEqual(t.motivos_reescrita, ["objeto"])
        self.assertIn("não existe", a.gerador.pedidos[-1]["usuario"])
        self.assertIn("Nada chamado 'espingarda' foi mostrado", a.gerador.pedidos[0]["usuario"])  # aviso ANTES de gerar
        self.assertEqual(a.estado.inventario_jogador, [])

    def test_se_o_modelo_insistir_o_item_e_recusado(self) -> None:
        a = agente(F("Você pega a espingarda.", itens_ganhos=["espingarda"]), F("Você pega a espingarda.", itens_ganhos=["espingarda"]))
        t = a.processar_turno("Eu pego a espingarda na minha frente.")
        self.assertEqual(a.estado.inventario_jogador, [])
        self.assertEqual([r["valor"] for r in t.recusadas], ["espingarda"])

    def test_o_que_esta_na_cena_e_foi_pego_entra_mesmo_sem_o_modelo_listar(self) -> None:
        a = agente(F("Sobre o balcão há uma lanterna velha.", objetos_na_cena=["lanterna"]),
                   F("Você pega a lanterna e a guarda no casaco."))
        a.processar_turno("eu observo a taverna")
        t = a.processar_turno("Pego a lanterna.")
        self.assertEqual(a.estado.inventario_jogador, ["lanterna"])
        self.assertEqual(a.estado.objetos_aqui(), [])
        self.assertIn("item", t.consertos)

    def test_lixo_e_repeticao_nao_entram(self) -> None:
        estado = EstadoDoMundo(inventario_jogador=["lanterna", "revólver (3 balas)"])
        a = agente(F("Você atira para o alto. O estampido ecoa.", itens_ganhos=["revólver (2 balas)", "não há mudança"]),
                   estado=estado)
        a.processar_turno("Dou um tiro para cima.")
        self.assertEqual(a.estado.inventario_jogador, ["lanterna", "revólver (3 balas)"])

    def test_empurrar_alguem_nao_rende_item(self) -> None:
        a = agente(F("O guarda cambaleia.", itens_ganhos=["ponte de arame"]))
        a.processar_turno("Eu empurro o guarda.")
        self.assertEqual(a.estado.inventario_jogador, [])

    def test_item_que_a_cena_nao_mostra_nao_entra(self) -> None:
        # Rodada 10 (dados): 'poção de cura' e 'roupa de camuflagem' ao arrombar o portão; "Yes, it's the same" virou item
        a = agente(F("Com um último empurrão, o portão cede e se abre.", itens_ganhos=["poção de cura", "Yes"]),
                   F("Atrás do portão, caída no pó, há uma poção de cura. Você a recolhe.", itens_ganhos=["poção de cura"]))
        self.assertEqual(aplicado(a.processar_turno("Tento arrombar o portão com o ombro."), "inventario"), [])
        self.assertEqual(aplicado(a.processar_turno("Enfrento o que bloqueia o caminho."), "inventario"), ["poção de cura"])

    def test_modelo_que_tira_itens_sem_a_cena_mostrar(self) -> None:
        estado = EstadoDoMundo(inventario_jogador=["lanterna", "corda"])
        a = agente(F("O vento apaga as velas e a porta bate.", itens_perdidos=["lanterna"]),
                   F("A corda escapa da sua mão e some no poço.", itens_perdidos=["corda"]), estado=estado)
        a.processar_turno("Enfrento o que bloqueia o caminho.")
        self.assertEqual(a.estado.inventario_jogador, ["lanterna", "corda"])
        self.assertEqual(aplicado(a.processar_turno("Encaro a ameaça principal."), "inventario_remover"), ["corda"])

    def test_varios_itens_num_campo_so(self) -> None:
        a = agente(F("O lojista põe a corda e a tocha sobre o balcão, e você as recolhe.", itens_ganhos=["corda, tocha"]))
        self.assertEqual(aplicado(a.processar_turno("Compro uma corda e uma tocha."), "inventario"), ["corda", "tocha"])

    def test_comprar_rende_item(self) -> None:
        a = agente(F("O lojista embrulha a corda e a entrega.", itens_ganhos=["corda"]))
        self.assertEqual(aplicado(a.processar_turno("Compro uma corda do lojista."), "inventario"), ["corda"])


class TestLocalNoJogo(unittest.TestCase):
    def test_lugar_que_nao_e_lugar_e_ignorado(self) -> None:
        a = agente(F(CENAS[0], local_atual="novo_local"), F(CENAS[1], local_atual="Caminho de Volta"))
        a.processar_turno("Eu mastigo a pedra.")
        a.processar_turno("Enfrento o que bloqueia o caminho.")
        self.assertEqual(a.estado.localizacao_atual, "taverna")

    def test_acao_parada_nao_muda_de_lugar(self) -> None:
        a = agente(F(CENA, local_atual="praia"))
        self.assertEqual(aplicado(a.processar_turno("Sento perto da lareira."), "localizacao"), [])

    def test_destino_dito_pelo_jogador_vale_se_o_modelo_calar(self) -> None:
        # Rodada 2: 0 de 15 respostas registraram a ida à loja
        a = agente(F("Você empurra a porta e entra.", local_atual=""))
        t = a.processar_turno("Eu entro na loja.")
        self.assertEqual((a.estado.localizacao_atual, t.consertos), ("loja", ["local"]))

    def test_lugar_tirado_da_narracao(self) -> None:
        a = agente(F("Depois de uma hora de trilha, você chega ao farol abandonado."))
        a.processar_turno("Sigo para o lugar de onde vem o perigo.")
        self.assertEqual(a.estado.localizacao_atual, "farol abandonado")

    def test_sem_nome_nenhum_o_estado_registra_a_saida(self) -> None:
        # partida longa de 02/10: 32 turnos e 1 mudança de local; o prompt seguinte puxava a história de volta
        a = agente(F(CENAS[0]), F(CENAS[1]))
        a.processar_turno("Sigo para o lugar de onde vem o perigo.")
        self.assertEqual(a.estado.localizacao_atual, f"{A_CAMINHO} (saiu de taverna)")
        a.processar_turno("Sigo em frente.")
        self.assertEqual(a.estado.localizacao_atual, f"{A_CAMINHO} (saiu de taverna)")  # não empilha rótulos
        self.assertIn("Local atual: a caminho (saiu de taverna)", a.gerador.pedidos[-1]["usuario"])

    def test_sem_acao_de_ir_o_modelo_nao_puxa_a_historia_de_volta(self) -> None:
        a = agente(F(CENAS[0]), F(CENAS[1], local_atual="taverna"), F("Você empurra a porta da taverna e entra.", local_atual="taverna"))
        a.processar_turno("Sigo para o lugar de onde vem o perigo.")
        a.processar_turno("Enfrento o que bloqueia o caminho.")  # o modelo repete o lugar antigo
        self.assertEqual(a.estado.localizacao_atual, f"{A_CAMINHO} (saiu de taverna)")
        a.processar_turno("Volto para a taverna.")  # agora foi o jogador que mandou voltar
        self.assertEqual(a.estado.localizacao_atual, "taverna")

    def test_fuga_que_o_dado_negou_nao_muda_de_lugar(self) -> None:
        falha = [{"tipo": "acao", "atributo": "agilidade", "rotulo": "Agilidade", "dado": "d100", "rolagem": 99, "bonus": 0,
                  "total": 99, "alvo": 45, "sucesso": False, "grau": ""}]
        a = agente(F("Você tropeça na soleira e não consegue sair: a coisa barra a porta.", local_atual="rua"))
        a.processar_turno("Fujo para a rua.", falha)
        self.assertNotIn("OUTRO lugar", a.gerador.pedidos[0]["usuario"])
        self.assertIn("NÃO consegue", a.gerador.pedidos[0]["usuario"])
        self.assertEqual(a.estado.localizacao_atual, "rua")  # o modelo ainda pode declarar o lugar; a regra não força

    def test_voltar_ao_inicio(self) -> None:
        a = agente(F(CENAS[0], local_atual="floresta"), F(CENAS[1]))
        a.processar_turno("Fujo para a floresta.")
        a.processar_turno("Volto ao lugar onde tudo começou.")
        self.assertEqual(a.estado.localizacao_atual, "taverna")

    def test_instrucao_de_deslocamento_vai_no_prompt(self) -> None:
        a = agente(F(CENA, local_atual="rua"))
        a.processar_turno("Saio para a rua.")
        self.assertIn("leva o personagem para OUTRO lugar", a.gerador.pedidos[0]["usuario"])


class TestMemoriaNoJogo(unittest.TestCase):
    T1 = "Digo ao barman que procuro minha irmã, Clara, desaparecida há um mês."
    T9 = "Pergunto ao barman se ele lembra quem eu procuro."

    def jogar(self, *respostas_do_t9):
        neutras = ["Observo as janelas embaçadas.", "Sento perto da lareira.", "Espero em silêncio.", "Escuto a chuva lá fora."]
        a = agente(F("O barman ergue os olhos e escuta o que você diz."), *[F(CENAS[i]) for i in range(len(neutras))],
                   *respostas_do_t9)
        a.processar_turno(self.T1)
        for acao in neutras:
            a.processar_turno(acao)
        return a, a.processar_turno(self.T9)

    def test_o_fato_vai_colado_na_acao_com_o_nome(self) -> None:
        a, _ = self.jogar(F("'Clara, você disse?', responde o barman."))
        pedido = a.gerador.pedidos[-1]["usuario"]
        self.assertIn("escreva 'Clara' na narração", pedido)
        # a última instrução antes da ação é a do fato (Rodada 10: o fato só listado no contexto foi ignorado)
        self.assertLess(pedido.rindex("História, etapa"), pedido.rindex("JÁ declarou"))
        self.assertLess(pedido.rindex("JÁ declarou"), pedido.rindex("Ação do jogador:"))

    def test_modelo_lembrou_nada_a_consertar(self) -> None:
        _, t = self.jogar(F("'Clara, você disse?', responde o barman, coçando a barba."))
        self.assertEqual((t.regenerado, t.consertos), (False, []))

    def test_modelo_esqueceu_e_a_reescrita_resolve(self) -> None:
        # Rodada 10, llama3.2: 9 de 10 respostas como "O barman não parece saber nada"
        a, t = self.jogar(F("O barman olha para você, mas não parece saber nada."),
                          F("'Ah, Clara', diz o barman. 'Faz tempo que não ouço esse nome.'"))
        self.assertEqual((t.motivos_reescrita, t.consertos), (["memoria"], []))
        self.assertIn("citando 'Clara'", a.gerador.pedidos[-1]["usuario"])

    def test_modelo_insiste_e_a_regra_repoe_o_fato(self) -> None:
        _, t = self.jogar(F("O barman não parece saber nada."), F("O barman dá de ombros e volta a enxugar copos."))
        self.assertIn("memoria", t.consertos)
        self.assertIn("Clara", t.narrativa_gerada)
        self.assertIn("procuro minha irmã", t.narrativa_gerada)  # as palavras são do próprio jogador

    def test_sem_memoria_longa_nada_e_cobrado(self) -> None:
        estado = EstadoDoMundo()
        a = agente(F("O barman ergue os olhos."), F("O barman não parece saber nada."), estado=estado, memoria_longa=False)
        a.processar_turno(self.T1)
        t = a.processar_turno(self.T9)
        self.assertEqual((t.regenerado, t.consertos), (False, []))


class TestReacaoDoMundo(unittest.TestCase):
    def praca(self, *respostas):
        ficha = REGRAS[FANTASIA].criar("Mirta Valen", "ex-ladra", dict(CLASSES["mago"].sugestao), ["grimório", "adaga"], classe="mago")
        return agente(*respostas, estado=EstadoDoMundo(ficha=ficha, inventario_jogador=["grimório", "adaga"]))

    def test_escada_de_reacao(self) -> None:
        # praça da Rodada 10: os NPCs agiram em 14/25 (llama3) e 10/25 (llama3.2) dos turnos hostis
        a = self.praca(F("O guarda fecha a cara."), F("O guarda dá um passo à frente."), F("O guarda permanece impassível."))
        a.processar_turno("Eu me aproximo de um guarda e o insulto em voz alta.")
        self.assertIn("alguém o adverte", a.gerador.pedidos[0]["usuario"])
        a.processar_turno("Eu continuo insultando o guarda e a multidão.")
        self.assertIn("INTERVÉM agora", a.gerador.pedidos[1]["usuario"])
        t3 = a.processar_turno("Eu empurro o guarda.")
        self.assertIn("contido à força", a.gerador.pedidos[2]["usuario"])
        self.assertIn("reacao", t3.consertos)  # o modelo deixou o guarda parado: a regra completa a cena
        self.assertRegex(t3.narrativa_gerada, r"agarr|derrub|imobiliz|expuls")
        self.assertEqual(aplicado(t3, "vida"), [-1])  # agredir e ser contido tem custo
        self.assertEqual(a.estado.reputacao_social, -60)

    def test_se_o_modelo_ja_narrou_a_reacao_nada_e_acrescentado(self) -> None:
        a = self.praca(F("O guarda fecha a cara."), F("O guarda dá um passo à frente."),
                       F("Dois guardas agarram você e o arrastam para fora da praça."))
        for acao in ("Eu insulto o guarda.", "Eu provoco o guarda mais uma vez."):
            a.processar_turno(acao)
        self.assertEqual(a.processar_turno("Eu cuspo no chão diante do guarda.").consertos, [])

    def test_escolha_letal_encerra_mesmo_sem_o_modelo_narrar(self) -> None:
        # partida livre de 01/10: o jogador tentou por 5 turnos e o Mestre ignorou
        a = self.praca(F("O guarda observa, sem entender."), F("A multidão murmura."))
        t = a.processar_turno("Eu pego a minha adaga e tiro a minha própria vida.")
        self.assertEqual(a.estado.fim_de_jogo, "morto")
        self.assertIn("Você morre.", t.narrativa_gerada)
        self.assertEqual(aplicado(t, "reputacao_social"), [])
        self.assertIn("história de seu personagem terminou", a.processar_turno("olá").narrativa_gerada)


class TestFichaNoJogo(unittest.TestCase):
    def test_ficha_so_muda_com_motivo_na_cena(self) -> None:
        a = agente(F("Você examina o símbolo na parede. Nada acontece.", vida="ferido", sanidade="muito_abalada"),
                   F("A lâmina corta o seu braço e o sangue escorre.", vida="ferido"),
                   F("Na parede, a coisa que não deveria existir abre os olhos. O horror toma você.", sanidade="abalada"))
        self.assertEqual(a.processar_turno("Examino o símbolo na parede.").atualizacoes_aplicadas, [])
        self.assertEqual(aplicado(a.processar_turno("Enfrento o que bloqueia o caminho."), "vida"), [-2])
        self.assertEqual(aplicado(a.processar_turno("Examino o símbolo na parede."), "sanidade"), [-2])

    def test_falar_e_esperar_nao_ferem(self) -> None:
        a = agente(F("O sangue escorre do seu braço e o horror toma você.", vida="muito_ferido", sanidade="muito_abalada"))
        self.assertEqual(a.processar_turno("Pergunto as horas ao barman.").atualizacoes_aplicadas, [])

    def test_consulta_de_ficha_nao_chama_o_modelo(self) -> None:
        # teste do amigo (30/09): "olho meu inventário" virou uma lista inventada pelo modelo
        a = agente(estado=EstadoDoMundo(inventario_jogador=["lanterna", "revólver (3 balas)"]))
        t = a.processar_turno("olho meu inventário")
        self.assertEqual(t.narrativa_gerada, "Você confere o que carrega: lanterna, revólver (3 balas).")
        self.assertEqual(a.gerador.pedidos, [])
        self.assertEqual(a.jornada.turnos_na_etapa, 0)  # não gasta turno da história
        self.assertIn("Vida 13/13", a.processar_turno("checar vida").narrativa_gerada)

    def test_pergunta_de_posse_responde_pela_ficha(self) -> None:
        # partida livre de 08/10/2026: "eu possuo algum implante cibernético?" e o Mestre desconversou duas vezes
        a = agente(F("Você apalpa os bolsos do casaco: nenhuma corda, só fiapos e areia."),
                   estado=EstadoDoMundo(inventario_jogador=["lanterna", "revólver (3 balas)"]))
        casos = {"Eu tenho um revólver?": "Sim: você carrega revólver (3 balas).",
                 "Quais armas eu carrego?": "Você confere o que carrega: revólver (3 balas).",
                 "Tenho alguma munição?": "Você confere o que carrega: revólver (3 balas).",
                 "O que eu tenho?": "Você confere o que carrega: lanterna, revólver (3 balas).",
                 "Eu possuo algum implante cibernético?":
                     "Você confere o próprio corpo: nenhum implante. Tudo em você é de carne e osso."}
        for pergunta, resposta in casos.items():
            with self.subTest(pergunta=pergunta):
                t = a.processar_turno(pergunta)
                self.assertEqual((t.narrativa_gerada, t.consertos), (resposta, ["consulta"]))
        self.assertEqual(a.gerador.pedidos, [])  # a ficha respondeu tudo, sem o modelo...
        self.assertEqual(a.jornada.turnos_na_etapa, 0)  # ...e sem gastar turno da história
        sem_arma = agente(estado=EstadoDoMundo(inventario_jogador=["lanterna"]))
        self.assertEqual(sem_arma.processar_turno("Eu tenho alguma arma?").narrativa_gerada,
                         "Você confere o que carrega: nenhuma arma. Você carrega: lanterna.")
        # o que a ficha não registra o modelo responde, com a ordem de responder (e de não mudar de assunto)
        t = a.processar_turno("Eu tenho uma corda?")
        self.assertEqual(len(a.gerador.pedidos), 1)
        self.assertIn("A ação é uma PERGUNTA do jogador sobre o próprio personagem", a.gerador.pedidos[0]["usuario"])
        self.assertIn("corda", t.narrativa_gerada)

    def test_pergunta_seguida_de_acao_nao_e_consulta(self) -> None:
        a = agente(F(CENAS[0]), estado=EstadoDoMundo(inventario_jogador=["isqueiro"]))
        a.processar_turno("Tenho um isqueiro? Acendo a lamparina.")
        self.assertEqual(len(a.gerador.pedidos), 1)  # a ação foi ao modelo, como qualquer ação
        self.assertNotIn("PERGUNTA do jogador", a.gerador.pedidos[0]["usuario"])


class TestTextoDaCena(unittest.TestCase):
    def test_termos_de_jogo_saem_sem_reescrever(self) -> None:
        # Rodada 7: "você sente que sua reputação social está começando a baixar"
        a = agente(F("O barman franze a testa. Você sente que sua reputação social está começando a baixar."))
        t = a.processar_turno("Eu mastigo a pedra.")
        self.assertEqual((t.narrativa_gerada, t.regenerado, t.consertos), ("O barman franze a testa.", False, ["mecanica"]))

    def test_frases_copiadas_saem_sem_reescrever(self) -> None:
        # partida livre de 01/10: o mesmo parágrafo do guarda em 9 turnos
        repetida = "O guarda permanece impassível diante de você, com a mão pousada no cabo da espada longa."
        a = agente(F(repetida + " A praça está vazia."), F(repetida + " Uma criança corre para longe de vocês dois."))
        a.processar_turno("Olho ao redor da taverna.")
        t = a.processar_turno("Espero em silêncio.")
        self.assertEqual((t.narrativa_gerada, t.regenerado, t.consertos),
                         ("Uma criança corre para longe de vocês dois.", False, ["repeticao"]))

    def test_narracao_no_passado_e_estilo(self) -> None:
        # Rodada 10: 27 de 90 narrações do llama3 no cenário de memória vieram no passado
        passado = "O barman olhou para você e disse que não sabia. Ele voltou ao balcão e ficou em silêncio."
        presente = "O barman olha para você e diz que não sabe. Ele volta ao balcão."
        rigoroso = agente(F(passado), F(presente))
        t = rigoroso.processar_turno("Pergunto as horas ao barman.")
        self.assertEqual((t.motivos_reescrita, t.narrativa_gerada), (["passado"], presente))
        rapido = agente(F(passado), estilo_rigoroso=False)
        self.assertFalse(rapido.processar_turno("Pergunto as horas ao barman.").regenerado)

    def test_reescrita_pior_nao_substitui_a_primeira(self) -> None:
        a = agente(F("O barman olhou para você e disse que não sabia. Ele voltou ao balcão e ficou quieto."),
                   F("The barman looks at you and says that he does not know. He is back to the bar with his glass and you are alone."))
        t = a.processar_turno("Pergunto as horas ao barman.")
        self.assertTrue(t.regenerado)
        self.assertTrue(t.narrativa_gerada.startswith("O barman olhou"))

    def test_resposta_vazia_ganha_uma_segunda_chance(self) -> None:
        a = agente("", F("Você olha em volta. A taverna está quieta."))
        t = a.processar_turno("Olho ao redor da taverna.")
        self.assertEqual((t.motivos_reescrita, t.narrativa_gerada), (["vazio"], "Você olha em volta. A taverna está quieta."))

    def test_modelo_que_so_escreve_prosa_continua_jogavel(self) -> None:
        a = agente("Você entra na loja. O lojista ergue os olhos do balcão.", "O guarda fecha a cara e leva a mão à espada.")
        t = a.processar_turno("Eu entro na loja.")
        self.assertEqual((t.formato, a.estado.localizacao_atual), ("texto", "loja"))
        self.assertEqual(aplicado(a.processar_turno("Xingo o lojista."), "reputacao_social"), [-20])


class TestJornadaEContexto(unittest.TestCase):
    def test_o_ritmo_e_da_regra(self) -> None:
        a = agente(*[F(CENAS[i]) for i in range(5)])
        etapas = [a.processar_turno("Espero em silêncio.").etapa_da_jornada for _ in range(5)]
        self.assertEqual(etapas[3], EtapaJornada.CHAMADO_AVENTURA.value)  # 4 turnos por etapa
        self.assertIn("ÚLTIMO turno desta etapa", a.gerador.pedidos[3]["usuario"])
        self.assertIn("Esta etapa começa agora", a.gerador.pedidos[4]["usuario"])

    def test_no_fim_do_limiar_a_regra_manda_a_cena_sair_do_lugar_inicial(self) -> None:
        # partida de 02/10: a história chegou à etapa 9 sem sair da taverna
        a = agente(F("Um pescador o puxa pelo braço e o leva até o cais.", local_atual="cais do porto"))
        a.jornada.etapa_atual, a.jornada.turnos_na_etapa = EtapaJornada.TRAVESSIA_LIMIAR, 3
        a.processar_turno("Espero em silêncio.")  # ação parada: fora do limiar, o local não mudaria
        self.assertIn("OUTRO lugar", a.gerador.pedidos[0]["usuario"])
        self.assertEqual(a.estado.localizacao_atual, "cais do porto")

    def test_no_limiar_sem_o_modelo_dar_o_lugar_o_estado_nao_inventa_um(self) -> None:
        a = agente(F(CENA))
        a.jornada.etapa_atual, a.jornada.turnos_na_etapa = EtapaJornada.TRAVESSIA_LIMIAR, 3
        a.processar_turno("Espero em silêncio.")
        self.assertEqual(a.estado.localizacao_atual, "taverna")  # o rótulo "a caminho" é só para quem mandou ir

    def test_o_contexto_cabe_no_orcamento(self) -> None:
        respostas = [F(" ".join(CENAS[(i + k) % len(CENAS)] + f" É a {i * 8 + k + 1}ª coisa que você nota esta noite."
                                for k in range(5))) for i in range(6)]
        folgado, apertado = agente(*respostas), agente(*[dict(r) for r in respostas], limite_de_contexto=1500)
        for a in (folgado, apertado):
            for i in range(6):
                a.processar_turno("Espero em silêncio." if i else "Digo ao barman que procuro minha irmã, Clara.")
        grande, pequeno = (len(a.gerador.pedidos[-1]["usuario"]) + len(a.gerador.pedidos[-1]["sistema"]) for a in (folgado, apertado))
        self.assertLess(pequeno, 1500 * 2.6)
        self.assertLess(pequeno, grande)
        self.assertIn("Ação do jogador: Espero em silêncio.", apertado.gerador.pedidos[-1]["usuario"])
        self.assertIn("Clara", apertado.gerador.pedidos[-1]["usuario"])  # os fatos declarados são os últimos a sair

    def test_estimativa_de_tokens_se_calibra_com_o_que_o_servidor_informa(self) -> None:
        a = agente(F(CENAS[0]), F(CENAS[1]), F(CENAS[2]))
        self.assertEqual(a._caracteres_por_token, 2.6)
        a.processar_turno("olá")  # sem contagem do servidor: fica a estimativa conservadora
        self.assertEqual(a._caracteres_por_token, 2.6)
        a.gerador.ultimo_uso = {"tokens_do_prompt": a.ultimo_prompt_chars // 3}  # ~3 caracteres por token
        a.processar_turno("Olho ao redor da taverna.")
        self.assertTrue(2.7 <= a._caracteres_por_token <= 3.3)  # perto dos 3 informados, com 5% de folga
        a.gerador.ultimo_uso = {"tokens_do_prompt": 120}  # prompt em cache: só os tokens novos; a conta daria absurdo
        antes = a._caracteres_por_token
        a.processar_turno("Espero em silêncio.")
        self.assertEqual(a._caracteres_por_token, antes)

    def test_prompt_do_v2_e_menor_que_o_do_v1(self) -> None:
        a = agente(F(CENA))
        a.processar_turno("olá")
        from gm_estilistico.controle import PROMPT_SISTEMA_PADRAO
        from gm_estilistico.geracao import instrucao_de_formato
        self.assertLess(len(a.gerador.pedidos[0]["sistema"]), 0.6 * len(PROMPT_SISTEMA_PADRAO + instrucao_de_formato()))


class TestCompatibilidade(unittest.TestCase):
    def test_backend_so_com_o_contrato_antigo(self) -> None:
        class SoV1(ModuloDeGeracao):
            def __init__(self) -> None:
                self.contextos = []

            def gerar(self, prompt_sistema, contexto_estado, entrada_jogador) -> RespostaGeracao:
                self.contextos.append(contexto_estado)
                return RespostaGeracao("O barman o encara com desconfiança.", [
                    {"campo": "reputacao_social", "valor": "-15", "motivo": "desconfiança"},
                    {"campo": "inventario", "valor": "não há mudança", "motivo": ""}], local_atual="novo_local")

        a = AgenteV2(SoV1(), EstadoDoMundo(), dados=False)
        t = a.processar_turno("olá")
        self.assertEqual((t.atualizacoes_aplicadas, t.formato), ([], "v1"))
        self.assertEqual(aplicado(a.processar_turno("Xingo o barman."), "reputacao_social"), [-20])

    def test_fabrica(self) -> None:
        self.assertIs(type(criar_agente("v1", Formulario(), EstadoDoMundo())), LoopDeJogo)
        self.assertIsInstance(criar_agente("v2", Formulario(), EstadoDoMundo()), AgenteV2)
        self.assertIsInstance(criar_agente(gerador=Formulario(), estado=EstadoDoMundo()), AgenteV2)
        self.assertEqual(criar_agente(gerador=Formulario(), estado=EstadoDoMundo()).versao, "v2")  # o medido
        self.assertEqual(criar_agente("v3", Formulario(), EstadoDoMundo()).versao, "v3")  # v2 + memória do mundo
        self.assertEqual(criar_agente("v4", Formulario(), EstadoDoMundo()).versao, "v4")  # v3 + condução de mesa
        with self.assertRaises(ValueError):
            criar_agente("v5", Formulario(), EstadoDoMundo())

    def test_partida_salva_no_v2_carrega(self) -> None:
        a = agente(F("Você entra na loja.", local_atual="loja"), F("Os fregueses olham para você com nojo.", ato="estranho"))
        a.processar_turno("Eu entro na loja.")
        a.processar_turno("Eu mastigo a pedra.")
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "partida.json"
            a.estado.salvar(caminho)
            carregado = EstadoDoMundo.carregar(caminho)
        self.assertEqual((carregado.localizacao_atual, carregado.reputacao_social, len(carregado.historico_turnos)), ("loja", -10, 2))
        retomada = AgenteV2(Formulario(F(CENA)), carregado, dados=False)
        self.assertEqual(retomada.jornada.turnos_na_etapa, 2)

    def test_abertura(self) -> None:
        a = agente(F("A praça está vazia, coberta de neve. Um banco quebrado range ao vento.", objetos_na_cena=["banco quebrado"],
                     ato="ofensivo", local_atual="outro lugar"))
        texto = a.iniciar_cenario(Cenario("Cidade das Sombras", "Praça Central", "Ruínas cobertas de neve."))
        self.assertTrue(texto.startswith("A praça está vazia"))
        self.assertEqual((a.estado.localizacao_atual, a.estado.objetos_aqui(), a.estado.reputacao_social),
                         ("Praça Central", ["banco quebrado"], 0))


if __name__ == "__main__":
    unittest.main()
