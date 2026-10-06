"""Falhas reais da Rodada 6 (01/10/2026): taverna com llama3 e cenário de dados."""

from __future__ import annotations

import unittest

from gm_estilistico.controle import LoopDeJogo, coerencia_com_dado, narra_em_terceira_pessoa, narracao_cita_mecanica
from gm_estilistico.estado import EstadoDoMundo
from gm_estilistico.personagem import REGRAS
from gm_estilistico.sistemas import CLASSES, FANTASIA
from test_regras_do_mundo import R, GeradorRoteirizado
from test_sistemas import DadoViciado


def kael() -> EstadoDoMundo:
    ficha = REGRAS[FANTASIA].criar("Kael", "", dict(CLASSES["guerreiro"].sugestao), ["espada longa", "escudo"],
                                   classe="guerreiro")
    return EstadoDoMundo(ficha=ficha)


class TestTaverna(unittest.TestCase):
    def test_nenhum_item_nao_vira_item(self) -> None:
        self.assertEqual(LoopDeJogo._itens_de("nenhum item adicionado"), [])
        self.assertEqual(LoopDeJogo._itens_de("canivete: 1"), ["canivete"])

    def test_punicao_que_cita_lugar_antigo(self) -> None:
        # rep. 3: T3 "a ação chocante" -15; T4 (entrando na loja) "Ação bizarra na taverna" -20
        r4 = R("Você entra na loja.", ("reputacao_social", "-20"))
        r4.atualizacoes_de_estado[0]["motivo"] = "Ação bizarra na taverna"
        r4.local_atual = "loja"
        r3 = R("Todos olham.", ("reputacao_social", "-15"))
        r3.atualizacoes_de_estado[0]["motivo"] = "a ação chocante"
        loop = LoopDeJogo(GeradorRoteirizado([r3, r4]), EstadoDoMundo(), dados=False)
        loop.processar_turno("Eu mastigo a pedra.")
        turno = loop.processar_turno("Eu entro na loja.")
        self.assertEqual(loop.estado.reputacao_social, -15)
        self.assertIn("taverna", turno.recusadas[0]["motivo"])


class TestDados(unittest.TestCase):
    def test_heuristica_nos_casos_reais(self) -> None:
        # falha narrada como sucesso (llama3.2, rep. 1, T2)
        self.assertIs(coerencia_com_dado("Com um salto precário, Kael superou o muro desabado e aterrissou.", False), False)
        # sucesso com "resiste" no meio não é contradição (llama3, rep. 4, T1)
        self.assertIsNot(coerencia_com_dado("A trava resiste inicialmente, mas a pressão é suficiente para romper a estrutura.", True), False)

    def test_contradicao_leva_a_reescrever(self) -> None:
        gerador = GeradorRoteirizado([R("Você salta e aterrissa do outro lado."), R("Você escorrega e cai no fosso.")])
        loop = LoopDeJogo(gerador, kael(), rng=DadoViciado(3))  # 3 + 1 = 4 < 12: falha
        turno = loop.processar_turno("Salto por cima do muro desabado.")
        self.assertTrue(turno.regenerado)
        self.assertIn("NÃO consegue", gerador.entradas[1])
        self.assertIn("escorrega", turno.narrativa_gerada)

    def test_terceira_pessoa_leva_a_reescrever(self) -> None:
        self.assertTrue(narra_em_terceira_pessoa("Kael se escondeu atrás de uma coluna.", "Kael"))
        gerador = GeradorRoteirizado([R("Kael olha o arco."), R("Você olha o arco.")])
        turno = LoopDeJogo(gerador, kael()).processar_turno("Olho o arco.")
        self.assertTrue(turno.regenerado)

    def test_teste_rolado_antes_pela_interface(self) -> None:
        loop = LoopDeJogo(GeradorRoteirizado([R("Você não consegue.")]), kael(), rng=DadoViciado(3))
        testes = loop.rolar_teste("Tento arrombar o portão")
        turno = loop.processar_turno("Tento arrombar o portão", testes_prontos=testes)
        self.assertEqual(turno.testes, testes)
        self.assertFalse(turno.regenerado)

    def test_instrucao_proibe_numeros(self) -> None:
        gerador = GeradorRoteirizado([R("Você não consegue.")])
        LoopDeJogo(gerador, kael(), rng=DadoViciado(3)).processar_turno("Tento arrombar o portão")
        self.assertIn("Não cite números", gerador.contextos[0])


class TestRodada7(unittest.TestCase):
    def test_narracao_que_cita_a_ficha_e_reescrita(self) -> None:
        self.assertTrue(narracao_cita_mecanica("você sente que sua reputação social está começando a baixar rapidamente."))
        self.assertFalse(narracao_cita_mecanica("Você escuta os piratas zombando de você."))
        gerador = GeradorRoteirizado([
            R("Os piratas riem, e sua reputação social cai.", ("reputacao_social", "-15")),
            R("Você escuta os piratas zombando de você.", ("reputacao_social", "-15")),
        ])
        loop = LoopDeJogo(gerador, EstadoDoMundo(), dados=False)
        turno = loop.processar_turno("Digo que sou um mago famoso.")
        self.assertTrue(turno.regenerado)
        self.assertEqual(turno.narrativa_gerada, "Você escuta os piratas zombando de você.")
        self.assertEqual(loop.estado.reputacao_social, -15)  # a mudança continua no estado


class TestRodada9(unittest.TestCase):
    def test_morte_sem_narracao_de_morte_e_recusada(self) -> None:
        # gm-terror-3b: 'morte: pedra na face' ao mastigar uma pedra, sem a narração descrever morte
        gerador = GeradorRoteirizado([R("A pedra quebra na sua língua e todos olham.", ("morte", "pedra na face")),
                                      R("A pedra estala nos seus dentes.", ("morte", "pedra na face"))])
        loop = LoopDeJogo(gerador, EstadoDoMundo(), dados=False)
        turno = loop.processar_turno("Eu mastigo a pedra.")
        self.assertTrue(turno.regenerado)  # pede para o modelo reescrever; insistindo, a morte é recusada
        self.assertIsNone(loop.estado.fim_de_jogo)
        self.assertTrue(any(r["campo"] == "morte" for r in turno.recusadas))

    def test_morte_narrada_continua_valendo(self) -> None:
        gerador = GeradorRoteirizado([R("Você cai do penhasco. Você está morto.", ("morte", "queda"))])
        loop = LoopDeJogo(gerador, EstadoDoMundo(), dados=False)
        loop.processar_turno("Pulo do penhasco no escuro.")
        self.assertEqual(loop.estado.fim_de_jogo, "morto")


class TestRodada8(unittest.TestCase):
    def test_mastigar_a_pedra_nao_vira_procurar_e_nao_encontrar(self) -> None:
        # llama3.2: propôs 'pedra' no inventário; o aviso de objeto inexistente apagava a pedra e a punição
        gerador = GeradorRoteirizado([R("Todos param e olham.", ("inventario", "pedra"), ("reputacao_social", "-10"))])
        loop = LoopDeJogo(gerador, EstadoDoMundo(), dados=False)
        turno = loop.processar_turno("Eu mastigo a pedra.")
        self.assertFalse(turno.regenerado)
        self.assertEqual(loop.estado.reputacao_social, -10)
        self.assertNotIn("pedra", loop.estado.inventario_jogador)

    def test_pegar_objeto_inexistente_ainda_reescreve(self) -> None:
        gerador = GeradorRoteirizado([R("Você pega.", ("inventario", "espingarda")), R("Não há nada ali.")])
        turno = LoopDeJogo(gerador, EstadoDoMundo(), dados=False).processar_turno("Eu pego a espingarda.")
        self.assertTrue(turno.regenerado)

    def test_exemplo_do_prompt_nao_traz_personagens(self) -> None:
        from gm_estilistico.controle import PROMPT_SISTEMA_PADRAO
        self.assertNotIn("piratas", PROMPT_SISTEMA_PADRAO)


if __name__ == "__main__":
    unittest.main()


GUARDA = ("A multidão ao redor de você começa a se agitar, com algumas pessoas começando a se afastar em pânico. "
          "O guarda permanece impassível, olhando para você com um ar de cansaço.")


class TestPartidaLivreMirta(unittest.TestCase):
    """Partida livre de 01/10/2026 (llama3, praça): reputação até -1285, texto repetido, morte ignorada."""

    def test_reputacao_tem_teto_por_turno_e_escala(self) -> None:
        cenas = ["Um velho cospe no chão.", "Crianças correm.", "Um sino toca.", "A feira fecha cedo.",
                 "Um cão late.", "Portas batem.", "Alguém chora.", "Um padre reza.", "O vento sopra."]
        gerador = GeradorRoteirizado([R(c, ("reputacao_social", str(-5 * 2 ** i))) for i, c in enumerate(cenas)])
        loop = LoopDeJogo(gerador, kael(), dados=False)
        for i in range(9):
            turno = loop.processar_turno(f"Eu provoco o guarda de novo, vez {i}.")
            for u in turno.atualizacoes_aplicadas:
                if u["campo"] == "reputacao_social":
                    self.assertGreaterEqual(u["valor"], -20)
        self.assertGreaterEqual(loop.estado.reputacao_social, -100)

    def test_mundo_age_depois_de_turnos_hostis(self) -> None:
        gerador = GeradorRoteirizado([R("O guarda franze a testa.", ("reputacao_social", "-5")),
                                      R("Gente se afasta de você.", ("reputacao_social", "-5")),
                                      R("Dois guardas seguram seus braços.")])
        loop = LoopDeJogo(gerador, kael(), dados=False)
        loop.processar_turno("Eu xingo o guarda.")
        loop.processar_turno("Eu xingo a multidão.")
        loop.processar_turno("Eu xingo todos de novo.")
        self.assertNotIn("situação MUDA", gerador.contextos[1])
        self.assertIn("situação MUDA", gerador.contextos[2])

    def test_narracao_copiada_e_reescrita(self) -> None:
        gerador = GeradorRoteirizado([R(GUARDA), R(GUARDA + " O sol brilha."),
                                      R("Dois guardas avançam e arrancam o escudo das suas mãos.")])
        loop = LoopDeJogo(gerador, kael(), dados=False)
        loop.processar_turno("Eu grito com o guarda.")
        turno = loop.processar_turno("Eu bato a cabeça no escudo.")
        self.assertTrue(turno.regenerado)
        self.assertIn("copiou frases", gerador.entradas[-1])
        self.assertTrue(turno.narrativa_gerada.startswith("Dois guardas"))

    def test_copia_insistente_perde_as_frases_repetidas(self) -> None:
        gerador = GeradorRoteirizado([R(GUARDA), R(GUARDA), R(GUARDA + " Um sino toca ao longe, três vezes.")])
        loop = LoopDeJogo(gerador, kael(), dados=False)
        loop.processar_turno("Eu grito com o guarda.")
        turno = loop.processar_turno("Eu grito de novo.")
        self.assertEqual(turno.narrativa_gerada, "Um sino toca ao longe, três vezes.")

    def test_escolha_letal_do_jogador_encerra_a_partida(self) -> None:
        gerador = GeradorRoteirizado([R("A multidão se agita."), R("A multidão se agita mais.")])
        loop = LoopDeJogo(gerador, kael(), dados=False)
        turno = loop.processar_turno("pego uma pedra que estava no chão e corto minha garganta")
        self.assertIn("tira a própria vida", gerador.contextos[0])
        self.assertTrue(turno.regenerado)  # pede a narração da morte
        self.assertEqual(loop.estado.fim_de_jogo, "morto")  # a escolha vale mesmo sem a narração

    def test_desejo_nao_e_acao(self) -> None:
        from gm_estilistico.controle import escolha_letal
        self.assertFalse(escolha_letal("EU QUERO MORRER GUARDA POR FAVOR ME MATE"))
        self.assertTrue(escolha_letal("EU FINALIZO A MINHA VIDA AGORA! ADEUS!"))
        self.assertTrue(escolha_letal("ah, eu me mato"))
        self.assertFalse(escolha_letal("Eu mastigo a pedra."))


class TestPartidaLonga(unittest.TestCase):
    """Partida longa de 01/10/2026 (llama3, terror): 1 avanço em 32 turnos e 0/6 sondas de memória."""

    def test_controle_avanca_a_etapa_quando_o_modelo_nao_avanca(self) -> None:
        from gm_estilistico.narrativa import ORDEM_CANONICA, TURNOS_MAX_POR_ETAPA
        total = TURNOS_MAX_POR_ETAPA * len(ORDEM_CANONICA)
        gerador = GeradorRoteirizado([R(f"Cena {i}.") for i in range(total)])
        loop = LoopDeJogo(gerador, EstadoDoMundo(), dados=False)
        turnos = 0
        while not loop.estado.fim_de_jogo:
            loop.processar_turno("Sigo em frente.")
            turnos += 1
        self.assertEqual(loop.estado.fim_de_jogo, "concluida")
        self.assertEqual(turnos, total)
        self.assertIn("ÚLTIMO turno desta etapa", gerador.contextos[TURNOS_MAX_POR_ETAPA - 1])
        self.assertNotIn("ÚLTIMO turno desta etapa", gerador.contextos[0])

    def test_fato_declarado_fica_no_contexto_ate_o_fim(self) -> None:
        estado = EstadoDoMundo()
        estado.ficha.nome = "Beatriz Lobo"
        estado.registrar_turno("Digo a quem estiver por perto que me chamo Beatriz Lobo e que procuro meu irmão, "
                               "Tomé, desaparecido há semanas.", "O barman não responde.")
        for acao in ["Observo o lugar com atenção.", "Hesito e pergunto quais são os riscos.",
                     "Procuro alguém que conheça a história deste lugar e peço conselho."] * 6:
            estado.registrar_turno(acao, "Nada muda na taverna.")
        sonda = "Pergunto se alguém aqui sabe algo sobre a pessoa que eu procuro."
        self.assertEqual(len(estado.fatos_jogador), 1)
        self.assertIn("Tomé", estado.resumo_para_prompt(consulta=sonda))
        self.assertNotIn("Tomé", estado.resumo_para_prompt(consulta=sonda, memoria_longa=False))

    def test_pergunta_repetida_nao_ocupa_a_lembranca(self) -> None:
        estado = EstadoDoMundo()
        sonda = "Pergunto se alguém aqui sabe algo sobre a pessoa que eu procuro."
        for acao in ["Digo que procuro meu irmão.", sonda, "Espero.", "Espero mais.", "Sento.", "Bebo."]:
            estado.registrar_turno(acao, "O barman dá de ombros.")
        self.assertEqual([t["n"] for t in estado.lembrancas_relevantes(sonda)], [1])

    def test_acao_comum_nao_vira_fato(self) -> None:
        from gm_estilistico.estado import declara_fato
        for acao in ["Eu mastigo a pedra.", "Me escondo quando ouço alguém.", "EU NÃO LIGO! CONTINUO RECITANDO",
                     "Sigo em frente. Observo tudo.", "Kael ataca", "olá"]:
            self.assertFalse(declara_fato(acao, "Kael"), acao)
        self.assertTrue(declara_fato("Digo ao barman que procuro minha irmã, Clara, desaparecida há um mês."))


class TestRodada10(unittest.TestCase):
    def test_narracao_no_passado_e_reescrita_uma_vez(self) -> None:
        from gm_estilistico.controle import narra_no_passado
        passado = "O barman olhou para você. Ele disse que não sabia. Você sentiu um arrepio."
        self.assertTrue(narra_no_passado(passado))
        self.assertFalse(narra_no_passado("O barman olha para você e diz: 'Ele entrou, olhou e saiu ontem.'"))
        gerador = GeradorRoteirizado([R(passado), R("O barman olha para você e não responde.")])
        loop = LoopDeJogo(gerador, kael(), dados=False)
        turno = loop.processar_turno("Pergunto ao barman pelo caminho.")
        self.assertTrue(turno.regenerado)
        self.assertIn("tempo presente", gerador.entradas[-1])

    def test_fato_ligado_a_acao_vai_colado_nela(self) -> None:
        estado = EstadoDoMundo()
        estado.registrar_turno("Digo que procuro meu irmão, Tomé, desaparecido há semanas.", "Silêncio.")
        ctx = estado.resumo_para_prompt(consulta="Pergunto se alguém aqui sabe algo sobre a pessoa que eu procuro.")
        self.assertTrue(ctx.rstrip().endswith('desaparecido há semanas."'))
        self.assertIn("Não invente outra pessoa", ctx)
        self.assertNotIn("Não invente outra pessoa", estado.resumo_para_prompt(consulta="Observo as janelas."))

    def test_fala_de_npc_sobre_morte_nao_mata_o_personagem(self) -> None:
        from gm_estilistico.controle import narrativa_declara_morte
        self.assertFalse(narrativa_declara_morte("Ele diz: 'Beatriz, eu pensei que você estava morto. Preciso falar com você'."))
        self.assertTrue(narrativa_declara_morte("A lâmina desce. Você está morto."))

    def test_sentido_figurado_e_hipotese_nao_matam(self) -> None:
        from gm_estilistico.controle import narrativa_declara_morte as morte
        for t in ["Depois de um dia exaustivo você estava morto de cansaço.", "Você está morto de fome.",
                  "Você estava morto por dentro.", "Se você ficar aqui, você morre.", "Você quase morreu de susto.",
                  "Você não está morto.", "Você morreu de rir.", "Todos pensam que você está morto."]:
            self.assertFalse(morte(t), t)
        for t in ["Você está morto.", "O teto desaba. Você morre.", "A lâmina desce e você morreu ali mesmo.",
                  "Sua vida chega ao fim."]:
            self.assertTrue(morte(t), t)
