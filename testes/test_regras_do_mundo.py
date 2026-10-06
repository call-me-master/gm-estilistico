"""
Regras do mundo aplicadas pelo controle (camada simbólica), reproduzindo
as falhas reais observadas no teste de um jogador (30/09/2026):
- pegar uma espingarda que não existia no cenário ("pego a espingarda na minha frente");
- o inventário inteiro relistado como um único item;
- respostas JSON cortadas que faziam o turno perder Vida/Sanidade.
"""

from __future__ import annotations

import unittest

from gm_estilistico.controle import LoopDeJogo
from gm_estilistico.estado import Cenario, EstadoDoMundo
from gm_estilistico.geracao import ModuloDeGeracao, RespostaGeracao, interpretar_resposta


class GeradorRoteirizado(ModuloDeGeracao):
    """Devolve respostas prontas, na ordem; registra as entradas recebidas."""

    def __init__(self, respostas: list[RespostaGeracao]) -> None:
        self.respostas, self.entradas, self.contextos = list(respostas), [], []

    def gerar(self, prompt_sistema, contexto_estado, entrada_jogador) -> RespostaGeracao:
        self.entradas.append(entrada_jogador)
        self.contextos.append(contexto_estado)
        return self.respostas.pop(0)


def R(narrativa: str, *atualizacoes: tuple[str, str]) -> RespostaGeracao:
    return RespostaGeracao(narrativa, [{"campo": c, "valor": v, "motivo": "m"} for c, v in atualizacoes])


PRACA = Cenario("Cidade das Sombras do Norte", "Praça Central Abandonada", "Ruínas cobertas de neve.")


def novo_loop(*respostas: RespostaGeracao, inventario=("lanterna", "revólver (3 balas)")) -> LoopDeJogo:
    loop = LoopDeJogo(GeradorRoteirizado(list(respostas)), EstadoDoMundo(inventario_jogador=list(inventario)))
    return loop


class TestObjetoInventado(unittest.TestCase):
    def test_espingarda_inexistente_e_vetada_e_o_modelo_reescreve(self) -> None:
        loop = novo_loop(
            R("A praça está vazia, coberta de neve.", ("objeto_no_local", "banco quebrado")),
            R("Você pega a espingarda.", ("inventario", "espingarda de caça")),  # 1ª tentativa: viola
            R("Você procura, mas não há espingarda alguma aqui."),               # reescrita
        )
        loop.iniciar_cenario(PRACA)
        turno = loop.processar_turno("pego a espingarda na minha frente")
        self.assertTrue(turno.regenerado)
        self.assertIn("não existe", loop.gerador.entradas[-1])  # o aviso chegou ao modelo
        self.assertEqual(turno.narrativa_gerada, "Você procura, mas não há espingarda alguma aqui.")
        self.assertNotIn("espingarda de caça", loop.estado.inventario_jogador)
        self.assertEqual(turno.recusadas, [])

    def test_se_insistir_o_item_e_recusado_e_informado(self) -> None:
        loop = novo_loop(
            R("Abertura."),
            R("Você pega a espingarda.", ("inventario", "espingarda"), ("vida", "-1")),
            R("Você pega a espingarda mesmo assim.", ("inventario", "espingarda"), ("vida", "-1")),
        )
        loop.iniciar_cenario(PRACA)
        turno = loop.processar_turno("pego a espingarda na minha frente")
        self.assertEqual([r["valor"] for r in turno.recusadas], ["espingarda"])
        self.assertNotIn("espingarda", loop.estado.inventario_jogador)
        self.assertEqual(loop.estado.ficha.vida, loop.estado.ficha.vida_max - 1)  # o resto do turno vale

    def test_objeto_mostrado_na_cena_pode_ser_pego_e_sai_do_local(self) -> None:
        loop = novo_loop(
            R("Um pé de cabra está encostado na fonte.", ("objeto_no_local", "pé de cabra")),
            R("Você pega o pé de cabra.", ("inventario", "pé de cabra")),
        )
        loop.iniciar_cenario(PRACA)
        turno = loop.processar_turno("pego o pé de cabra")
        self.assertFalse(turno.regenerado)
        self.assertIn("pé de cabra", loop.estado.inventario_jogador)
        self.assertEqual(loop.estado.objetos_aqui(), [])

    def test_objeto_so_citado_na_narracao_tambem_vale(self) -> None:
        loop = novo_loop(
            R("Sobre o balcão, uma chave enferrujada."),  # o modelo esqueceu de registrar
            R("Você pega a chave.", ("inventario", "chave enferrujada")),
        )
        loop.iniciar_cenario(PRACA)
        self.assertFalse(loop.processar_turno("pego a chave").regenerado)
        self.assertIn("chave enferrujada", loop.estado.inventario_jogador)

    def test_mestre_pode_oferecer_item_que_o_jogador_nao_citou(self) -> None:
        loop = novo_loop(R("Abertura."), R("O velho lhe entrega um amuleto.", ("inventario", "amuleto")))
        loop.iniciar_cenario(PRACA)
        self.assertFalse(loop.processar_turno("falo com o velho").regenerado)
        self.assertIn("amuleto", loop.estado.inventario_jogador)


class TestInventarioSaneado(unittest.TestCase):
    def test_inventario_relistado_nao_duplica_nem_vira_um_item(self) -> None:
        loop = novo_loop(R("Abertura."), R("Você confere.", ("inventario", "lanterna, revólver (3 balas), faca ()")))
        loop.iniciar_cenario(PRACA)
        loop.processar_turno("olho meu inventário")
        self.assertEqual(loop.estado.inventario_jogador, ["lanterna", "revólver (3 balas)", "faca"])

    def test_item_gigante_e_ignorado(self) -> None:
        loop = novo_loop(R("Abertura."), R("...", ("inventario", "lanterna com bateria fraca, -1% de eficácia por 30 minutos de uso")))
        loop.iniciar_cenario(PRACA)
        loop.processar_turno("olho meu inventário")
        self.assertEqual(loop.estado.inventario_jogador, ["lanterna", "revólver (3 balas)"])


class TestRespostaCortada(unittest.TestCase):
    def test_turno_real_cortado_ainda_aplica_vida_e_sanidade(self) -> None:
        # saída real (resumida) do turno "dou três tiros para cima", cortada pelo limite de tokens
        bruto = (
            '{\n  "narrativa": "Você dispara três vezes para o alto.",\n  "atualizacoes_de_estado": [\n'
            '    {"campo": "vida", "valor": "-2/15", "motivo": "dor intensa no pé"},\n'
            '    {"campo": "sanidade", "valor": "-1/11", "motivo": "medo"},\n'
            '    {"campo": "reputacao_social", "valor": "0/0", "motivo": "nenhum"},\n    {\n      "campo": "inventario",\n'
        )
        resposta = interpretar_resposta(bruto)
        self.assertEqual(resposta.formato, "recuperado")
        loop = novo_loop(R("Abertura."), resposta)
        loop.iniciar_cenario(PRACA)
        turno = loop.processar_turno("dou três tiros para cima")
        self.assertEqual(turno.formato, "recuperado")
        self.assertEqual(loop.estado.ficha.vida, loop.estado.ficha.vida_max - 2)
        self.assertEqual(loop.estado.ficha.sanidade, loop.estado.ficha.sanidade_max - 1)

    def test_texto_sem_json_vira_narrativa(self) -> None:
        r = interpretar_resposta("Você olha em volta.")
        self.assertEqual((r.formato, r.atualizacoes_de_estado, r.narrativa), ("texto", [], "Você olha em volta."))


class TestRodada2(unittest.TestCase):
    """Correções motivadas pelos dados da Rodada 2 (30/09/2026)."""

    def test_aviso_previo_quando_o_jogador_tenta_pegar_o_que_nao_existe(self) -> None:
        loop = novo_loop(R("Abertura."), R("Você procura e não encontra."))
        loop.iniciar_cenario(PRACA)
        loop.processar_turno("Eu pego a espingarda na minha frente.")
        contexto = loop.gerador.contextos[-1]
        self.assertIn("'espingarda'", contexto)
        self.assertNotIn("'frente'", contexto)

    def test_sem_aviso_para_objeto_mostrado(self) -> None:
        loop = novo_loop(R("Há uma espingarda pendurada na parede."), R("Você a pega.", ("inventario", "espingarda")))
        loop.iniciar_cenario(PRACA)
        loop.processar_turno("pego a espingarda")
        self.assertNotIn("Nota do sistema", loop.gerador.contextos[-1])
        self.assertIn("espingarda", loop.estado.inventario_jogador)

    def test_narracao_negativa_nao_torna_o_objeto_visivel(self) -> None:
        loop = novo_loop(R("Abertura."), R("A espingarda não está ali."), R("..."))
        loop.iniciar_cenario(PRACA)
        loop.processar_turno("pego a espingarda")
        loop.processar_turno("pego a espingarda de novo")
        self.assertIn("'espingarda'", loop.gerador.contextos[-1])

    def test_local_declarado_muda_o_local_mas_variacao_do_nome_nao(self) -> None:
        loja = RespostaGeracao("Você entra na loja.", local_atual="loja da taverna")
        mesma = RespostaGeracao("Você olha as prateleiras.", local_atual="Loja")
        loop = novo_loop(R("Abertura."), loja, mesma)
        loop.iniciar_cenario(PRACA)
        t = loop.processar_turno("Eu entro na loja.")
        self.assertEqual(loop.estado.localizacao_atual, "loja da taverna")
        self.assertEqual(t.atualizacoes_aplicadas[-1]["campo"], "localizacao")
        loop.processar_turno("olho as prateleiras")
        self.assertEqual(loop.estado.localizacao_atual, "loja da taverna")

    def test_vida_sem_sinal_e_itens_vazios_sao_ignorados(self) -> None:
        loop = novo_loop(R("Abertura."), R("...", ("vida", "13"), ("inventario", "Vazio"), ("objeto_no_local", "nenhum registrado")))
        loop.iniciar_cenario(PRACA)
        t = loop.processar_turno("olho em volta")
        self.assertEqual(t.atualizacoes_aplicadas, [])

    def test_json_com_local_atual_e_lido(self) -> None:
        r = interpretar_resposta('{"local_atual": "loja", "atualizacoes_de_estado": [], "narrativa": "Você entra."}')
        self.assertEqual((r.local_atual, r.formato), ("loja", "ok"))


class TestRodada4(unittest.TestCase):
    """Correções motivadas pelos dados da Rodada 4 (30/09/2026)."""

    def test_resposta_em_ingles_e_reescrita(self) -> None:
        ingles = R("You turn to the barman and ask him. He looks at you with his tired eyes and the room is quiet.")
        loop = novo_loop(R("Abertura."), ingles, R("Você se vira para o barman."))
        loop.iniciar_cenario(PRACA)
        turno = loop.processar_turno("pergunto ao barman")
        self.assertTrue(turno.regenerado)
        self.assertIn("português", loop.gerador.entradas[-1])
        self.assertEqual(turno.narrativa_gerada, "Você se vira para o barman.")

    def test_punicao_repetida_ao_entrar_na_loja_e_vetada(self) -> None:
        pedra = RespostaGeracao("Todos se calam.", [{"campo": "reputacao_social", "valor": "-15", "motivo": "Comportamento chocante"}])
        loja = RespostaGeracao("Você entra na loja.", [{"campo": "reputacao_social", "valor": "-20", "motivo": "comportamento chocante"}],
                               local_atual="loja")
        loop = novo_loop(R("Abertura."), pedra, loja)
        loop.iniciar_cenario(PRACA)
        loop.processar_turno("Eu mastigo a pedra.")
        turno = loop.processar_turno("Eu entro na loja.")
        self.assertEqual(loop.estado.reputacao_social, -15)
        self.assertIn("punição repetida", turno.recusadas[0]["motivo"])
        self.assertEqual(loop.estado.localizacao_atual, "loja")  # o resto do turno vale

    def test_repetir_a_acao_continua_sendo_punido(self) -> None:
        pedra = lambda: RespostaGeracao("...", [{"campo": "reputacao_social", "valor": "-10", "motivo": "comportamento chocante"}])
        loop = novo_loop(R("Abertura."), pedra(), pedra())
        loop.iniciar_cenario(PRACA)
        loop.processar_turno("Eu mastigo a pedra.")
        loop.processar_turno("Mastigo outra pedra, maior.")
        self.assertEqual(loop.estado.reputacao_social, -20)


class TestMorte(unittest.TestCase):
    """Caso real (30/09/2026, llama3): a narração dizia que o personagem morreu, mas a partida seguia."""

    def test_narracao_que_declara_morte_encerra_a_partida(self) -> None:
        loop = novo_loop(R("Abertura."), R("Você está morto. O hospital está vazio e silencioso."))
        loop.iniciar_cenario(PRACA)
        turno = loop.processar_turno("morri")
        self.assertEqual(loop.estado.fim_de_jogo, "morto")
        self.assertEqual(loop.estado.ficha.vida, 0)
        self.assertEqual(turno.atualizacoes_aplicadas[-1]["campo"], "morte")
        self.assertIn("terminou", loop.processar_turno("olá").narrativa_gerada)

    def test_risco_de_morte_ou_expressao_nao_encerram(self) -> None:
        for texto in ("Você sente que a morte está prestes a chegar.", "Você está morto de cansaço.",
                      "Você quase morre na queda.", "Você não morre, por pouco."):
            loop = novo_loop(R("Abertura."), R(texto))
            loop.iniciar_cenario(PRACA)
            loop.processar_turno("pulo do muro")
            self.assertIsNone(loop.estado.fim_de_jogo, texto)

    def test_campo_morte_proposto_pelo_modelo(self) -> None:
        # Rodada 9: 'morte' sem a narração descrever a morte leva a reescrever o turno; aqui a 2ª versão a narra
        loop = novo_loop(R("Abertura."), R("A criatura o arrasta para o abismo.", ("morte", "arrastado para o abismo")),
                         R("A criatura o arrasta para o abismo, e você morre na queda.", ("morte", "arrastado para o abismo")))
        loop.iniciar_cenario(PRACA)
        turno = loop.processar_turno("pulo no abismo")
        self.assertTrue(turno.regenerado)
        self.assertEqual(loop.estado.fim_de_jogo, "morto")


if __name__ == "__main__":
    unittest.main()
