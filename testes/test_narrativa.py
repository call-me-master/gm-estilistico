from __future__ import annotations

import unittest

from gm_estilistico.narrativa import ORDEM_CANONICA, EtapaJornada, GrafoDaJornada


class TestGrafoDaJornada(unittest.TestCase):
    def test_estado_inicial(self) -> None:
        grafo = GrafoDaJornada()
        self.assertEqual(grafo.etapa_atual, EtapaJornada.MUNDO_COMUM)
        self.assertEqual(grafo.etapas_concluidas, [])

    def test_concluir_etapa_avanca_sequencia(self) -> None:
        grafo = GrafoDaJornada()
        proxima = grafo.concluir_etapa_atual()
        self.assertEqual(proxima, EtapaJornada.CHAMADO_AVENTURA)
        self.assertIn(EtapaJornada.MUNDO_COMUM, grafo.etapas_concluidas)

    def test_jornada_completa_ao_percorrer_todas_etapas(self) -> None:
        grafo = GrafoDaJornada()
        for _ in range(len(ORDEM_CANONICA) - 1):
            grafo.concluir_etapa_atual()
        self.assertFalse(grafo.jornada_concluida())  # última etapa ainda não marcada como concluída
        grafo.concluir_etapa_atual()
        self.assertTrue(grafo.jornada_concluida())

    def test_condicoes_de_termino_respeitadas(self) -> None:
        """Não deve avançar além da última etapa (condição de término, Fase 4 da metodologia)."""
        grafo = GrafoDaJornada()
        for _ in range(len(ORDEM_CANONICA)):
            grafo.concluir_etapa_atual()
        resultado = grafo.concluir_etapa_atual()
        self.assertIsNone(resultado)
        self.assertEqual(grafo.etapa_atual, ORDEM_CANONICA[-1])

    def test_relatorio_geral_lista_etapas_concluidas(self) -> None:
        grafo = GrafoDaJornada()
        grafo.concluir_etapa_atual()
        relatorio = grafo.relatorio_geral()
        self.assertIn(EtapaJornada.MUNDO_COMUM.value, relatorio)
        self.assertIn(EtapaJornada.CHAMADO_AVENTURA.value, relatorio)


if __name__ == "__main__":
    unittest.main()
