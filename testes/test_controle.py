"""
Teste de ponta a ponta que reproduz o exemplo central do referencial
teórico (Seção 2.3): o jogador come uma pedra, o estado é atualizado,
e a consequência persiste e é consultada em uma interação futura,
fechando o ciclo Ação -> Motor de Jogo -> Gerenciador de Estado ->
Interação Futura -> Motor de Jogo.
"""

from __future__ import annotations

import unittest

from gm_estilistico.controle import LoopDeJogo
from gm_estilistico.estado import EstadoDoMundo
from gm_estilistico.geracao import BackendMock
from gm_estilistico.narrativa import GrafoDaJornada


class TestLoopDeJogo(unittest.TestCase):
    def setUp(self) -> None:
        self.loop = LoopDeJogo(
            gerador=BackendMock(), estado=EstadoDoMundo(), jornada=GrafoDaJornada()
        )

    def test_cenario_mastigar_pedra_ponta_a_ponta(self) -> None:
        turno1 = self.loop.processar_turno("Eu mastigo a pedra.")

        self.assertLess(self.loop.estado.reputacao_social, 0)
        self.assertTrue(self.loop.estado.flags_jogador.get("julgado"))
        self.assertEqual(len(turno1.atualizacoes_aplicadas), 1)

        # interação futura: a consequência não é "esquecida"
        turno2 = self.loop.processar_turno("Eu entro na loja.")
        self.assertIn("desconfiado", turno2.narrativa_gerada.lower())
        self.assertTrue(self.loop.estado.flags_jogador.get("julgado"))

    def test_acao_sem_reputacao_previa_nao_afeta_npc(self) -> None:
        turno = self.loop.processar_turno("Eu entro na loja.")
        self.assertNotIn("desconfiado", turno.narrativa_gerada.lower())

    def test_delta_malformado_do_llm_e_aproveitado(self) -> None:
        # caso real observado com qwen2.5-coder:3b: valor ':-15' em vez de '-15'
        aplicadas = self.loop._aplicar_atualizacoes(
            [{"campo": "reputacao_social", "valor": ":-15", "motivo": "gesto chocante"}]
        )
        self.assertEqual(self.loop.estado.reputacao_social, -15)
        self.assertEqual(aplicadas[0]["valor"], -15)

    def test_proposta_invalida_nao_conta_como_aplicada(self) -> None:
        aplicadas = self.loop._aplicar_atualizacoes(
            [{"campo": "reputacao_social", "valor": "muito", "motivo": "?"}]
        )
        self.assertEqual(aplicadas, [])
        self.assertEqual(self.loop.estado.reputacao_social, 0)

    def test_delta_zero_e_item_em_branco_sao_ignorados(self) -> None:
        # casos reais observados com llama3.2:3b no piloto da avaliação
        aplicadas = self.loop._aplicar_atualizacoes(
            [
                {"campo": "reputacao_social", "valor": "0", "motivo": ""},
                {"campo": "inventario", "valor": " ", "motivo": ""},
            ]
        )
        self.assertEqual(aplicadas, [])
        self.assertEqual(self.loop.estado.historico_eventos, [])

    def test_turno_reporta_etapa_da_jornada(self) -> None:
        turno = self.loop.processar_turno("Eu observo a taverna.")
        self.assertEqual(turno.etapa_da_jornada, "Mundo Comum")


if __name__ == "__main__":
    unittest.main()
