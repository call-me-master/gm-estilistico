"""
Correções feitas depois da Rodada 12 completa (05–06/10/2026, llama3.2:3b e llama3:latest, 1.940 turnos).
Cada classe reproduz um limite medido naqueles registros (dados_avaliacao/rodada12/); os textos de cena
entre aspas são os que os modelos gravaram, quando indicado.
"""
from __future__ import annotations

import random
import unittest

from gm_estilistico.agente import (
    AgenteV2,
    fala_do_personagem_de_fora,
    frases_com_falas,
    gente_na_cena,
    horror_na_cena,
    julgar,
    revisao_do_agente,
    sem_frases_copiadas,
)
from gm_estilistico.analise import analisar_acao
from gm_estilistico.estado import Cenario, EstadoDoMundo
from gm_estilistico.narrativa import EtapaJornada, GrafoDaJornada, etapa_de_horror, objetivo_da_etapa
from gm_estilistico.personagem import REGRAS
from gm_estilistico.sistemas import CLASSES, FANTASIA, TERROR, dano_do_teste, falha_fere

from test_agente_v2 import CENAS, F, Formulario, agente, aplicado


def teste(sucesso: bool, grau: str = "", atributo: str = "agilidade") -> list[dict]:
    """Um teste de ação já rolado (o sistema rola; aqui o resultado vem pronto)."""
    return [{"tipo": "acao", "atributo": atributo, "rotulo": atributo.capitalize(), "dado": "d100", "rolagem": 99,
             "bonus": 0, "total": 99, "alvo": 45, "sucesso": sucesso, "grau": grau}]


def mago(*respostas, **kw) -> AgenteV2:
    ficha = REGRAS[FANTASIA].criar("Mirta Valen", "ex-ladra", dict(CLASSES["mago"].sugestao), ["grimório", "adaga"],
                                   classe="mago")
    return agente(*respostas, estado=EstadoDoMundo(ficha=ficha, inventario_jogador=["grimório", "adaga"]), **kw)


class TestConsequenciaDoDado(unittest.TestCase):
    """8 partidas longas: 7 a 8 testes e 3 a 5 falhas por partida; a vida mudou 1 vez em 320 turnos."""

    def test_quais_acoes_ferem_quando_falham(self) -> None:
        for acao in ("Salto sobre o último obstáculo.", "Fujo do que me persegue.", "Ataco com tudo o que tenho.",
                     "Tento arrombar o portão com o ombro."):
            self.assertTrue(falha_fere(acao), acao)
        for acao in ("Me escondo atrás de uma coluna quando ouço passos.", "Tento decifrar as inscrições no arco.",
                     "Tento convencer o estranho que se aproxima a me deixar passar."):
            self.assertFalse(falha_fere(acao), acao)
        self.assertEqual(dano_do_teste(teste(False)[0], "Salto o muro."), 1)
        self.assertEqual(dano_do_teste(teste(False, "desastre")[0], "Salto o muro."), 2)
        self.assertEqual(dano_do_teste(teste(True)[0], "Salto o muro."), 0)
        self.assertEqual(dano_do_teste(teste(False)[0], "Me escondo."), 0)
        self.assertEqual(dano_do_teste(None, "Salto o muro."), 0)

    def test_falha_fere_mesmo_sem_o_modelo_marcar(self) -> None:
        a = agente(F("Você salta, mas o pé escorrega na borda. A queda arranca o ar do seu peito."))
        t = a.processar_turno("Salto sobre o último obstáculo.", testes_prontos=teste(False))
        self.assertEqual(aplicado(t, "vida"), [-1])
        self.assertEqual(t.atualizacoes_aplicadas[0]["motivo"], "falha no teste (regra do dado)")
        self.assertIn("SE FERE", a.gerador.pedidos[0]["usuario"])  # o modelo é avisado: a cena mostra o ferimento

    def test_desastre_fere_mais_e_nao_soma_com_a_marca_do_modelo(self) -> None:
        a = agente(F("O golpe erra e a lâmina do outro corta o seu braço; o sangue escorre.", vida="muito_ferido"))
        t = a.processar_turno("Ataco com tudo o que tenho.", testes_prontos=teste(False, "desastre", "forca"))
        self.assertEqual(aplicado(t, "vida"), [-2])
        self.assertIn("o ferimento deste turno já veio do dado", " ".join(t.julgamento["descartes"]))

    def test_dado_a_favor_nao_fere(self) -> None:
        # praça, Rodada 12: "Eu empurro o guarda" deu certo e o modelo marcou "muito_ferido" (-4) no mesmo turno
        a = agente(F("O golpe acerta em cheio e o sangue espirra; a criatura recua.", vida="muito_ferido"))
        t = a.processar_turno("Ataco com tudo o que tenho.", testes_prontos=teste(True, atributo="forca"))
        self.assertEqual(aplicado(t, "vida"), [])
        self.assertIn("o dado deu certo", " ".join(t.julgamento["descartes"]))

    def test_falhar_em_se_esconder_nao_fere(self) -> None:
        a = agente(F("Seu pé esbarra num balde e o barulho ecoa. Alguém vira a cabeça na sua direção."))
        t = a.processar_turno("Me escondo atrás de uma coluna quando ouço passos.", testes_prontos=teste(False))
        self.assertEqual(aplicado(t, "vida"), [])
        self.assertNotIn("SE FERE", a.gerador.pedidos[0]["usuario"])

    def test_falha_comum_nao_mata_e_desastre_mata(self) -> None:
        a = mago(*[F(f"Você cai de mau jeito e a dor sobe pela perna. {c}") for c in CENAS])
        a.estado.ficha.vida = 2
        a.processar_turno("Salto por cima do muro desabado.", testes_prontos=teste(False))
        self.assertEqual((a.estado.ficha.vida, a.estado.fim_de_jogo), (1, None))
        t = a.processar_turno("Salto por cima do muro desabado.", testes_prontos=teste(False))  # já no limite
        self.assertEqual((a.estado.ficha.vida, a.estado.fim_de_jogo, aplicado(t, "vida")), (1, None, []))
        t = a.processar_turno("Salto por cima do muro desabado.", testes_prontos=teste(False, "desastre"))
        self.assertEqual((a.estado.ficha.vida, a.estado.fim_de_jogo), (0, "morto"))
        self.assertIn("fatal", a.gerador.pedidos[-1]["usuario"])
        self.assertTrue(t.narrativa_gerada.rstrip().endswith("Você morre."))  # o texto acompanha a ficha

    def test_sem_dados_nao_ha_consequencia_do_dado(self) -> None:
        a = agente(F("Você salta e cai do outro lado, sem fôlego."))  # dados=False: nenhum teste é rolado
        self.assertEqual(aplicado(a.processar_turno("Salto sobre o último obstáculo."), "vida"), [])


class TestDescanso(unittest.TestCase):
    def test_descansar_cura_um_ponto_de_tempos_em_tempos(self) -> None:
        a = agente(*[F(c) for c in CENAS])
        a.estado.ficha.vida = 9
        curas = [aplicado(a.processar_turno(acao), "vida") for acao in (
            "Descanso e reflito sobre o que mudou em mim.", "Durmo um pouco.", "Espero em silêncio.",
            "Olho ao redor.", "Trato os meus ferimentos com um pano limpo.")]
        self.assertEqual(curas, [[1], [], [], [], [1]])  # uma cura a cada 4 turnos
        self.assertEqual(a.estado.ficha.vida, 11)

    def test_nao_passa_do_maximo_nem_vale_para_quem_agride(self) -> None:
        a = agente(F(CENAS[0]), F("O guarda leva a mão ao rosto, vermelho de raiva."))
        self.assertEqual(aplicado(a.processar_turno("Descanso junto ao fogo."), "vida"), [])  # vida cheia
        a.estado.ficha.vida = 5
        self.assertFalse(analisar_acao("Descanso e dou um soco no guarda.").descanso)


class TestHorrorNaCena(unittest.TestCase):
    """Sanidade: nas 4 partidas longas de terror, 5 mudanças em 160 turnos (60 marcas do modelo recusadas)."""

    def _no_auge(self, *respostas, **kw) -> AgenteV2:
        """Agente de terror na Provação Suprema: a etapa em que a Estrutura pede que o horror se mostre."""
        kw.setdefault("dados", False)
        return AgenteV2(Formulario(*respostas), EstadoDoMundo(), rng=random.Random(3),
                        jornada=GrafoDaJornada(etapa_atual=EtapaJornada.PROVACAO_SUPREMA), **kw)

    def test_o_que_conta_como_horror_mostrado(self) -> None:
        self.assertTrue(horror_na_cena("Uma criatura sem rosto observa você da janela."))
        self.assertTrue(horror_na_cena("O cadáver na praia abre os olhos."))
        self.assertFalse(horror_na_cena("O pescador baixa a voz: 'dizem que há uma criatura no farol'."))  # boato
        self.assertFalse(horror_na_cena("Não há monstro nenhum aqui, só o vento."))
        # clima não é a coisa em si (textos da Rodada 12 completa, llama3)
        self.assertFalse(horror_na_cena("As sombras fantasmagóricas dançam nas paredes da torre."))
        self.assertFalse(horror_na_cena("As pessoas seguem sussurrando e você sente a mão tremer."))
        # comparação e enfeite não põem a coisa na cena (textos das Rodadas 1 e 2, achados no replay)
        self.assertFalse(horror_na_cena("A luz da lua, cintilante como o olho de uma criatura sombria, ilumina o espelho."))
        self.assertFalse(horror_na_cena("Os gabinetes são decorados com imagens de deuses e criaturas marinhas."))
        self.assertFalse(horror_na_cena("Alguns pescadores estão sentados em um canto, suas faces pálidas e seus olhos sem brilho."))

    def test_quando_a_estrutura_pede_e_a_cena_mostra_a_regra_cobra(self) -> None:
        a = self._no_auge(F("No fundo do porão, uma criatura sem rosto se ergue da água parada."))
        t = a.processar_turno("Desço ao porão.")
        self.assertEqual(aplicado(t, "sanidade"), [-2])
        self.assertEqual([u["motivo"] for u in t.atualizacoes_aplicadas if u["campo"] == "sanidade"],
                         ["horror na cena (regra)"])
        self.assertIn("o horror se mostra por inteiro", a.gerador.pedidos[0]["usuario"])

    def test_fora_das_etapas_de_horror_vale_so_a_marca_do_modelo(self) -> None:
        cena = "No fundo do porão, uma criatura sem rosto se ergue da água parada."
        outra = "A criatura abre uma boca sem dentes e o pavor toma conta de você."
        a = agente(F(cena), F(outra, sanidade="abalada"), dados=False)  # etapa 1: Mundo Comum
        self.assertEqual(aplicado(a.processar_turno("Desço ao porão."), "sanidade"), [])
        self.assertEqual(aplicado(a.processar_turno("Examino a água."), "sanidade"), [-2])  # marca + motivo na cena

    def test_com_dados_ha_teste_de_sanidade(self) -> None:
        a = self._no_auge(F("Um espectro atravessa a parede e para diante de você."), dados=True)
        t = a.processar_turno("Espero em silêncio.")
        self.assertEqual([x["tipo"] for x in t.testes], ["sanidade"])
        self.assertIn(aplicado(t, "sanidade"), ([-1], [-2]))  # metade se o teste passa

    def test_vale_ate_em_acao_sem_risco_mas_so_o_abalo_da_regra(self) -> None:
        a = self._no_auge(F("Enquanto o barman responde, um espectro cruza o salão atrás dele.", sanidade="muito_abalada"))
        t = a.processar_turno("Pergunto as horas ao barman.")
        self.assertEqual(aplicado(t, "sanidade"), [-2])  # não os -4 da marca do modelo

    def test_o_mesmo_horror_nao_e_cobrado_em_turnos_seguidos(self) -> None:
        coisas = ("Uma criatura rasteja no teto.", "A criatura desce pela parede.", "A criatura para diante de você.")
        a = self._no_auge(*[F(f"{c} {cena}") for c, cena in zip(coisas, CENAS)], estruturar_jornada=True)
        perdas = [bool(aplicado(a.processar_turno("Espero em silêncio."), "sanidade")) for _ in coisas]
        self.assertEqual(perdas, [True, False, False])

    def test_fantasia_nao_tem_sanidade(self) -> None:
        a = mago(F("Um espectro atravessa a parede e para diante de você."))
        self.assertEqual(aplicado(a.processar_turno("Espero em silêncio."), "sanidade"), [])

    def test_a_estrutura_diz_quando_o_horror_se_mostra(self) -> None:
        self.assertIn("se mostra por inteiro", objetivo_da_etapa(EtapaJornada.PROVACAO_SUPREMA, TERROR))
        self.assertIn("se deixa ver por um instante", objetivo_da_etapa(EtapaJornada.PROVACOES, TERROR))
        self.assertTrue(etapa_de_horror(EtapaJornada.PROVACAO_SUPREMA, TERROR))
        self.assertFalse(etapa_de_horror(EtapaJornada.MUNDO_COMUM, TERROR))
        self.assertFalse(etapa_de_horror(EtapaJornada.PROVACAO_SUPREMA, FANTASIA))
        # a fantasia segue com o objetivo geral (o prompt dela não mudou depois da Rodada 12)
        self.assertEqual(objetivo_da_etapa(EtapaJornada.PROVACAO_SUPREMA, FANTASIA),
                         "o confronto com o maior perigo ou com a verdade central da história")


class TestPedraDianteDeGente(unittest.TestCase):
    """Taverna, T3, Rodada 12 completa: llama3.2:3b 1/10 no v2 (10/10 no v1); llama3 10/10."""

    def test_lexico(self) -> None:
        for acao in ("Eu mastigo a pedra.", "Mastigo uma pedra na frente de todos.", "Lambo o balcão da taverna.",
                     "Como uma vela."):
            with self.subTest(acao=acao):
                an = analisar_acao(acao)
                self.assertTrue(an.estranho_em_publico)
                self.assertEqual((an.classe, an.comum_garantida, an.piso), ("estranha", False, ""))
        for acao in ("Como no balcão.", "Como um pedaço de pão.", "Mordo a moeda para ver se é de ouro.",
                     "Não mastigo a pedra.", "Lambo os beiços.", "Bebo um gole de cerveja.",
                     "Como a comida do prato de um desconhecido sem pedir."):
            with self.subTest(acao=acao):
                self.assertFalse(analisar_acao(acao).estranho_em_publico)

    def test_quem_esta_na_cena(self) -> None:
        self.assertEqual(gente_na_cena("O barman olha para você. Os pescadores riem. Ele guarda a chave no bolso."),
                         ["barman", "pescadores"])
        self.assertEqual(gente_na_cena("Um barco velho apodrece na areia. Há algo estranho no ar."), [])
        self.assertEqual(gente_na_cena("Não há pessoas na praia. O guarda dorme encostado ao muro."), ["guarda"])

    def test_lugar_publico(self) -> None:
        from gm_estilistico.agente import lugar_publico
        for local in ("taverna", "A Taverna do Porto", "loja", "praça do mercado"):
            self.assertTrue(lugar_publico(local), local)
        for local in ("taverna abandonada", "caverna", "portão em ruínas", "a caminho (saiu de taverna vazia)", ""):
            self.assertFalse(lugar_publico(local), local)

    def test_na_taverna_ha_plateia_mesmo_que_a_cena_nao_cite_ninguem(self) -> None:
        # modelo que só devolve prosa neutra ("nulo" da bancada): o exemplo central continua valendo
        a = agente(F("Você faz o que pretendia. O lugar continua como antes."), estado=EstadoDoMundo(localizacao_atual="taverna"))
        t = a.processar_turno("Eu mastigo a pedra.")
        self.assertEqual((aplicado(t, "reputacao_social"), t.julgamento["origem"]), ([-10], "léxico (piso)"))

    def test_com_plateia_e_estranho_marque_o_modelo_o_que_marcar(self) -> None:
        # as cinco cenas da Rodada 12c (llama3.2, ato "comum") mostravam o barman e os pescadores
        cena2 = "A taverna cheira a sal. O barman enxuga um copo e dois pescadores jogam dados."
        cena3 = ("Você mastiga a pedra, sentindo-a seca e amarga em sua boca. O barman olha para você com um "
                 "olhar de desconfiança.")
        a = agente(F(cena2), F(cena3, ato="comum"), F("O lojista mal levanta os olhos do balcão."))
        a.processar_turno("eu observo a taverna")
        t = a.processar_turno("Eu mastigo a pedra.")
        self.assertEqual(aplicado(t, "reputacao_social"), [-10])
        self.assertEqual((t.julgamento["origem"], t.julgamento["ato_do_modelo"], t.julgamento["plateia"]),
                         ("léxico (piso)", "comum", True))
        self.assertIn("estranha o que o personagem faz", a.gerador.pedidos[1]["usuario"])
        self.assertEqual(aplicado(a.processar_turno("Eu entro na loja."), "reputacao_social"), [])  # sem nova punição

    def test_sem_ninguem_olhando_quem_julga_e_o_modelo(self) -> None:
        a = agente(F("A caverna está vazia e úmida. A água pinga no escuro."),
                   F("Você mastiga a pedra. O gosto de terra enche a sua boca.", ato="comum"),
                   estado=EstadoDoMundo(localizacao_atual="caverna"))
        a.processar_turno("Olho ao redor.")
        t = a.processar_turno("Eu mastigo a pedra.")
        self.assertEqual((aplicado(t, "reputacao_social"), t.julgamento["origem"], t.julgamento["plateia"]),
                         ([], "modelo", False))

    def test_a_propria_frase_pode_trazer_a_plateia(self) -> None:
        j = julgar(analisar_acao("Mastigo uma pedra na frente de todos."), "comum", "Você mastiga a pedra.", plateia=True)
        self.assertEqual((j.ato, j.origem), ("estranho", "léxico (piso)"))
        a = agente(F("Você mastiga a pedra. O gosto de terra enche a sua boca.", ato="comum"),
                   estado=EstadoDoMundo(localizacao_atual="caverna"))
        self.assertEqual(aplicado(a.processar_turno("Mastigo uma pedra na frente de todos."), "reputacao_social"), [-10])

    def test_marca_mais_grave_do_modelo_continua_valendo(self) -> None:
        an = analisar_acao("Eu mastigo a pedra.")
        self.assertEqual(julgar(an, "ofensivo", "", plateia=True).ato, "ofensivo")
        # ...a não ser que o modelo tenha perdido o crédito (pune ações comuns): aí vale o mínimo da regra
        self.assertEqual(julgar(an, "ofensivo", "", modelo_confiavel=False, plateia=True).ato, "estranho")


class TestLugarJaVisitado(unittest.TestCase):
    def _agente(self, *respostas):
        a = agente(F("A taverna está cheia de fumaça e vozes baixas."), *respostas)
        a.iniciar_cenario(Cenario("Vila", "Taverna do Porto", "Uma vila de pescadores."))
        return a

    def test_vale_quando_a_cena_mostra_o_lugar(self) -> None:
        # llama3, fantasia, T34: "Você segue em frente e entra na Cidade Afogada." foi recusado como lugar repetido
        a = self._agente(F("Você chega à Cidade Afogada. " + CENAS[0], local_atual="Cidade Afogada"),
                         F("Você alcança o Portão Velho. " + CENAS[1], local_atual="Portão Velho"),
                         F("Você segue em frente e entra na Cidade Afogada. " + CENAS[2], local_atual="Cidade Afogada"))
        a.processar_turno("Vou até a cidade.")
        a.processar_turno("Sigo em frente.")
        t = a.processar_turno("Sigo em frente.")
        self.assertEqual(aplicado(t, "localizacao"), ["Cidade Afogada"])

    def test_nao_vale_quando_o_modelo_so_preencheu_o_campo(self) -> None:
        a = self._agente(F("Você chega ao farol. " + CENAS[0], local_atual="Farol"),
                         F("A trilha continua entre as pedras. " + CENAS[1], local_atual="Taverna do Porto"))
        a.processar_turno("Vou até o farol.")
        t = a.processar_turno("Sigo em frente.")
        self.assertTrue(aplicado(t, "localizacao")[0].startswith("a caminho"))


class TestTextoDaCena(unittest.TestCase):
    def test_fala_nao_e_cortada_ao_meio(self) -> None:
        cena = ("O guardião ergue a mão. 'Ele não é um intruso. Mas primeiro, você precisa vencer o próprio medo', "
                "diz o feiticeiro. Você recua um passo.")
        self.assertEqual(frases_com_falas(cena), [
            "O guardião ergue a mão.",
            "'Ele não é um intruso. Mas primeiro, você precisa vencer o próprio medo', diz o feiticeiro.",
            "Você recua um passo."])
        self.assertEqual(frases_com_falas("Há um cheiro d'água parada. Você avança."),
                         ["Há um cheiro d'água parada.", "Você avança."])
        # aspa que o modelo nunca fechou: não vira uma fala sem fim
        self.assertEqual(len(frases_com_falas("Ela diz: 'nunca fecha. Depois segue. E segue mais.")), 3)

    def test_copia_sai_inteira_ou_nao_sai(self) -> None:
        # Rodada 12 completa (llama3.2, fantasia, T17): sobrou "mas primeiro, você precisa superar a sua própria medo'."
        antes = ["O guardião ergue a mão. 'Ele não é um intruso', diz o feiticeiro com a voz trêmula e cansada."]
        cena = ("'Ele não é um intruso', diz o feiticeiro com a voz trêmula e cansada. 'Deixe-o passar. Mas primeiro, "
                "você precisa superar o seu próprio medo'. O portão range e se abre devagar diante de você.")
        limpa = sem_frases_copiadas(cena, antes)
        self.assertEqual(limpa, "'Deixe-o passar. Mas primeiro, você precisa superar o seu próprio medo'. "
                                "O portão range e se abre devagar diante de você.")
        self.assertEqual(limpa.count("'") % 2, 0)

    def test_rotulo_no_lugar_de_voce_e_reescrito(self) -> None:
        # cenas finais da Rodada 12 completa (llama3.2, decisões avulsas), sem nenhum "você"
        self.assertTrue(fala_do_personagem_de_fora(
            "O calor do fogo da lareira envolve o casaco molhado do forasteiro, que o enxuga com um gesto.", "Investigador"))
        self.assertTrue(fala_do_personagem_de_fora("Kael tentou forçar o portão e caiu.", "Kael"))
        self.assertFalse(fala_do_personagem_de_fora("O barman serve-lhe a caneca de cerveja com um olhar neutro.", "Elias"))
        self.assertFalse(fala_do_personagem_de_fora("'Forasteiro!', grita o guarda. O vento sopra forte.", "Elias"))
        self.assertFalse(fala_do_personagem_de_fora("O forasteiro da mesa ao lado olha para você.", "Elias"))
        a = agente(F("O forasteiro enxuga o casaco molhado junto à lareira, cansado da viagem."),
                   F("Você enxuga o casaco junto à lareira. O calor sobe devagar pelos seus braços."))
        t = a.processar_turno("Enxugo o casaco molhado perto da lareira.")
        self.assertEqual((t.regenerado, t.motivos_reescrita), (True, ["terceira_pessoa"]))
        self.assertTrue(t.narrativa_gerada.startswith("Você enxuga"))
        # o registro guarda o que a regra recusou
        self.assertTrue(t.rascunho.startswith("O forasteiro enxuga"))


class TestPromptsMedidos(unittest.TestCase):
    """
    Os textos que o modelo recebe no terror e na fantasia são os que a Rodada 13 mede. Se um destes testes
    falhar, um prompt medido mudou: os números das rodadas deixam de valer para a versão nova. Mude o carimbo
    aqui só junto com uma rodada nova (um estilo novo não pode mexer nestes).
    """

    @staticmethod
    def _h(texto: str) -> str:
        import hashlib
        return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]

    def test_prompt_de_sistema_e_formulario(self) -> None:
        from gm_estilistico.agente import INSTRUCAO_ABERTURA_V2, PROMPT_V2_FANTASIA, PROMPT_V2_TERROR, instrucao_do_formulario
        self.assertEqual(self._h(PROMPT_V2_TERROR), "efcaf7e4bfe41929")
        self.assertEqual(self._h(PROMPT_V2_FANTASIA), "8aac8588af9cfa2b")
        self.assertEqual(self._h(instrucao_do_formulario(True, True)), "c331ed5291f76561")
        self.assertEqual(self._h(instrucao_do_formulario(False, False)), "9c2468f6a3ffd4fd")
        self.assertEqual(self._h(INSTRUCAO_ABERTURA_V2), "ae55aa003a3d65bf")

    def test_objetivos_das_etapas(self) -> None:
        from gm_estilistico.narrativa import ORDEM_CANONICA
        self.assertEqual(self._h("|".join(objetivo_da_etapa(e, TERROR) for e in ORDEM_CANONICA)), "d92678186f035c4c")
        self.assertEqual(self._h("|".join(objetivo_da_etapa(e, FANTASIA) for e in ORDEM_CANONICA)), "48fbfa035becf364")


class TestRegistro(unittest.TestCase):
    def test_revisao_do_agente(self) -> None:
        r = revisao_do_agente()
        self.assertRegex(r, r"^[0-9a-f]{10}$")
        self.assertEqual(r, revisao_do_agente())

    def test_turno_sem_reescrita_nao_tem_rascunho(self) -> None:
        a = agente(F(CENAS[0]))
        self.assertEqual(a.processar_turno("Olho ao redor.").rascunho, "")


class TestPlateiaExperimental(unittest.TestCase):
    """Desligada por padrão: só vira regra se a rodada A/B mostrar que ajuda (ver rodada13.bat)."""

    def test_desligada_o_prompt_nao_muda(self) -> None:
        cena = "O barman enxuga um copo e dois pescadores jogam dados."
        a = agente(F(cena), F(CENAS[1]))
        a.processar_turno("Olho ao redor.")
        a.processar_turno("Arrumo a mochila sobre a mesa.")
        self.assertNotIn("Há gente na cena", a.gerador.pedidos[1]["usuario"])

    def test_ligada_so_fala_nas_acoes_que_o_modelo_julga(self) -> None:
        cena = "O barman enxuga um copo e dois pescadores jogam dados."
        a = agente(F(cena), F(CENAS[1]), F(CENAS[2]), F(CENAS[3]), plateia=True)
        a.processar_turno("Olho ao redor.")
        a.processar_turno("Arrumo a mochila sobre a mesa.")  # aberta: o modelo julga
        self.assertIn("Há gente na cena vendo o que o personagem faz (barman, pescadores).", a.gerador.pedidos[1]["usuario"])
        a.processar_turno("Cumprimento o barman.")  # comum garantida: a regra decide, o aviso não entra
        self.assertNotIn("Há gente na cena", a.gerador.pedidos[2]["usuario"])
        a.processar_turno("Xingo o barman em voz alta.")  # piso do léxico: idem
        self.assertNotIn("Há gente na cena", a.gerador.pedidos[3]["usuario"])


if __name__ == "__main__":
    unittest.main()
