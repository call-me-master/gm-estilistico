"""Módulo de Estrutura: a Jornada do Herói avança e a história termina."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from gm_estilistico.controle import LoopDeJogo
from gm_estilistico.estado import EstadoDoMundo
from gm_estilistico.narrativa import ORDEM_CANONICA, TURNOS_ATE_CONDUZIR, EtapaJornada
from test_regras_do_mundo import R, GeradorRoteirizado


def avanca(texto="Algo acontece."):
    return R(texto, ("jornada_avanca", "o objetivo aconteceu"))


class TestJornada(unittest.TestCase):
    def test_objetivo_da_etapa_vai_no_prompt(self) -> None:
        gerador = GeradorRoteirizado([R("Nada.")])
        LoopDeJogo(gerador, EstadoDoMundo(), dados=False).processar_turno("Olho em volta.")
        self.assertIn("Jornada do Herói — etapa 1/10: Mundo Comum", gerador.contextos[0])

    def test_nao_pula_etapa_no_primeiro_turno(self) -> None:
        loop = LoopDeJogo(GeradorRoteirizado([avanca(), avanca()]), EstadoDoMundo(), dados=False)
        loop.processar_turno("Olho em volta.")
        self.assertEqual(loop.jornada.etapa_atual, EtapaJornada.MUNDO_COMUM)  # 1 turno só
        loop.processar_turno("Escuto.")
        self.assertEqual(loop.jornada.etapa_atual, EtapaJornada.CHAMADO_AVENTURA)

    def test_historia_termina_na_ultima_etapa(self) -> None:
        loop = LoopDeJogo(GeradorRoteirizado([avanca() for _ in range(40)]), EstadoDoMundo(), dados=False)
        turnos = 0
        while not loop.estado.fim_de_jogo and turnos < 40:
            loop.processar_turno("Sigo em frente.")
            turnos += 1
        self.assertEqual(loop.estado.fim_de_jogo, "concluida")
        self.assertEqual(turnos, 2 * len(ORDEM_CANONICA))  # mínimo de 2 turnos por etapa
        self.assertTrue(loop.jornada.jornada_concluida())

    def test_mestre_e_instruido_a_conduzir_quando_a_historia_para(self) -> None:
        gerador = GeradorRoteirizado([R("Nada.") for _ in range(TURNOS_ATE_CONDUZIR + 1)])
        loop = LoopDeJogo(gerador, EstadoDoMundo(), dados=False)
        for _ in range(TURNOS_ATE_CONDUZIR + 1):
            loop.processar_turno("Espero.")
        self.assertIn("conduza a cena", gerador.contextos[-1])
        self.assertNotIn("conduza a cena", gerador.contextos[0])

    def test_jornada_salva_e_carregada(self) -> None:
        loop = LoopDeJogo(GeradorRoteirizado([avanca(), avanca()]), EstadoDoMundo(), dados=False)
        loop.processar_turno("a")
        loop.processar_turno("b")
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "p.json"
            loop.estado.salvar(caminho)
            novo = LoopDeJogo(GeradorRoteirizado([]), EstadoDoMundo.carregar(caminho))
        self.assertEqual(novo.jornada.etapa_atual, EtapaJornada.CHAMADO_AVENTURA)


if __name__ == "__main__":
    unittest.main()
