"""Memória de longo prazo: histórico completo, recuperação por relevância e persistência."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from gm_estilistico.controle import LoopDeJogo
from gm_estilistico.estado import EstadoDoMundo, FichaPersonagem
from gm_estilistico.personagem import criar_ficha

from test_regras_do_mundo import PRACA, GeradorRoteirizado, R

FILLERS = ["observo as janelas", "sento perto da lareira", "bebo um gole", "escuto a chuva",
           "examino as paredes", "olho para a porta", "espero em silêncio"]


def partida(memoria_longa: bool) -> LoopDeJogo:
    respostas = [R("Abertura."), R("O barman anota o nome Clara num papel.")]
    respostas += [R(f"Nada acontece ({f}).") for f in FILLERS] + [R("Resposta final.")]
    loop = LoopDeJogo(GeradorRoteirizado(respostas), EstadoDoMundo(), memoria_longa=memoria_longa)
    loop.iniciar_cenario(PRACA)
    loop.processar_turno("Digo ao barman que procuro minha irmã, Clara, desaparecida há um mês.")
    for f in FILLERS:
        loop.processar_turno(f)
    loop.processar_turno("Pergunto ao barman se ele lembra quem eu procuro.")
    return loop


class TestMemoriaLonga(unittest.TestCase):
    def test_fato_antigo_volta_ao_prompt_quando_relevante(self) -> None:
        contexto = partida(memoria_longa=True).gerador.contextos[-1]
        self.assertIn("lembranças de turnos antigos", contexto)
        self.assertIn("Clara", contexto)
        # fica depois dos turnos recentes, logo antes da ação (mais perto = mais atenção do modelo)
        self.assertGreater(contexto.index("lembranças de turnos antigos"), contexto.index("Turnos anteriores"))

    def test_sem_memoria_longa_o_fato_se_perde(self) -> None:
        contexto = partida(memoria_longa=False).gerador.contextos[-1]
        self.assertNotIn("Clara", contexto)

    def test_historico_guarda_todos_os_turnos_com_local(self) -> None:
        loop = partida(memoria_longa=True)
        self.assertEqual(len(loop.estado.historico_turnos), 1 + 1 + len(FILLERS) + 1)  # abertura + turnos
        self.assertEqual(loop.estado.historico_turnos[1]["local"], PRACA.local_inicial)

    def test_historia_do_personagem_entra_no_prompt(self) -> None:
        ficha = criar_ficha("Irene", "jornalista", {"forca": 2, "agilidade": 3, "intelecto": 4},
                            ["lanterna", "faca"], historia="Busca o irmão   desaparecido no farol.")
        self.assertEqual(ficha.historia, "Busca o irmão desaparecido no farol.")
        estado = EstadoDoMundo(ficha=ficha)
        self.assertIn("História do personagem", estado.resumo_para_prompt())

    def test_partida_salva_e_recarregada_mantem_a_memoria(self) -> None:
        loop = partida(memoria_longa=True)
        loop.estado.ficha.historia = "Procura Clara."
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "partida.json"
            loop.estado.salvar(caminho)
            recarregado = EstadoDoMundo.carregar(caminho)
        self.assertEqual(len(recarregado.historico_turnos), len(loop.estado.historico_turnos))
        self.assertEqual(recarregado.ficha.historia, "Procura Clara.")
        self.assertIn("Clara", recarregado.resumo_para_prompt(consulta="pergunto ao barman quem eu procuro"))


if __name__ == "__main__":
    unittest.main()
