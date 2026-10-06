"""
Avaliação Objetiva (Coerência) — Fase 4 da metodologia.
Testa se o Módulo de Memória atualiza corretamente o estado e se as
condições de evento definidas são respeitadas, no espírito do
benchmark RPGBench (Yu et al., 2025): "verificar se o sistema atualiza
corretamente o estado (...) e se as condições de término são
respeitadas".
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from gm_estilistico.estado import EstadoDoMundo


class TestEstadoDoMundo(unittest.TestCase):
    def test_ajustar_reputacao_registra_evento(self) -> None:
        estado = EstadoDoMundo()
        estado.ajustar_reputacao(-15, "comeu uma pedra")
        self.assertEqual(estado.reputacao_social, -15)
        self.assertEqual(len(estado.historico_eventos), 1)
        self.assertEqual(estado.historico_eventos[0].descricao, "comeu uma pedra")

    def test_reputacao_baixa_ativa_flag_julgado(self) -> None:
        """Caso de teste do exemplo central do referencial teórico (Seções 2.2 e 2.3)."""
        estado = EstadoDoMundo()
        estado.ajustar_reputacao(-40, "comeu uma pedra em público")
        self.assertTrue(estado.flags_jogador.get("julgado"))

    def test_reputacao_alta_nao_ativa_flag_julgado(self) -> None:
        estado = EstadoDoMundo()
        estado.ajustar_reputacao(50, "ajudou o ferreiro")
        self.assertNotIn("julgado", estado.flags_jogador)

    def test_persistencia_salvar_e_carregar(self) -> None:
        estado = EstadoDoMundo()
        estado.ajustar_reputacao(-10, "insultou o rei")
        estado.definir_status_npc("Lojista", "hostil")
        estado.adicionar_item("adaga enferrujada")

        # tempfile escolhe uma pasta temporária válida em qualquer sistema (Windows,
        # Linux, macOS). A subpasta "saves" não existe de propósito: salvar() a cria.
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "saves" / "estado_teste.json"
            estado.salvar(caminho)
            recarregado = EstadoDoMundo.carregar(caminho)

        self.assertEqual(recarregado.reputacao_social, estado.reputacao_social)
        self.assertEqual(recarregado.status_npcs, estado.status_npcs)
        self.assertEqual(recarregado.inventario_jogador, estado.inventario_jogador)
        self.assertEqual(len(recarregado.historico_eventos), len(estado.historico_eventos))

    def test_resumo_para_prompt_contem_status_npc(self) -> None:
        estado = EstadoDoMundo()
        estado.definir_status_npc("Lojista", "Julgado")
        self.assertIn("Lojista", estado.resumo_para_prompt())


if __name__ == "__main__":
    unittest.main()
