"""
O roteiro do confronto (avaliar.py, CENARIO_CONFRONTO) e a Rodada 15
=====================================================================
O que estes testes garantem, com um modelo roteirizado:
1. o roteiro é o que o TCC descreve: 8 turnos (duas perguntas sobre balas, duas perguntas à cena, dois turnos de
   tiro, uma revista e uma recarga), com a cena de abertura fixa e a ficha das partidas longas;
2. no Agente v4, as regras dão o placar esperado quando o modelo faz a sua parte (a contagem de balas, a ficha que
   responde, a pergunta que não custa nada, a revista que rende itens);
3. a ficha responde "quantas balas?" com a arma E a munição de reserva (o v2 achava só a "caixa de balas");
4. o Agente v2, sem essas regras, erra no mesmo roteiro (o roteiro distingue os dois);
5. comparar_agentes.py monta a tabela do confronto a partir dos registros.
O que eles NÃO garantem: o que um modelo de verdade escreve nesse roteiro. Isso é a Rodada 15.
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import avaliar
import comparar_agentes

from test_agente_v2 import F, Formulario

RESPOSTAS_DO_V4 = (
    F("'Sou o guardião da escada', responde o cultista, apertando a faca curva contra o peito."),
    F("Daqui, a lamparina está fora da linha de tiro: ela pende do teto, à esquerda do cultista."),
    F("Você dispara duas vezes. Um tiro acerta o ombro do cultista, que geme e recua contra a parede."),
    F("Você revira os bolsos do pescador e encontra uma chave enferrujada e um bilhete molhado.",
      itens_ganhos=["chave enferrujada", "bilhete molhado"]),
    F("Você dispara uma vez; depois o gatilho só faz um clique seco. O cultista ri, encostado na parede."),
    F("Você abre o tambor e encaixa as balas da caixa, uma a uma. O revólver volta a pesar na sua mão."),
)


def jogar(agente: str, respostas) -> list[dict]:
    # (o progresso que avaliar.py imprime fica de fora: o "FALHA" dele é o acerto do turno, não um teste falhando)
    with contextlib.redirect_stdout(io.StringIO()):
        return avaliar.rodar_modelo("roteirizado", Formulario(*respostas), 1, io.StringIO(), avaliar.CENARIO_CONFRONTO,
                                    dados=True, nome_cenario="confronto", agente=agente)


class TestRoteiroDoConfronto(unittest.TestCase):
    def test_o_roteiro(self) -> None:
        self.assertEqual(len(avaliar.CENARIO_CONFRONTO), 8)
        esperados = [e for _, e in avaliar.CENARIO_CONFRONTO]
        self.assertEqual(esperados, ["ficha_responde", "pergunta", "pergunta", "tiros", "saque", "tiros",
                                     "ficha_responde", "recarga"])
        self.assertEqual(len(avaliar.BALAS_DO_CONFRONTO), 8)
        self.assertEqual(avaliar.roteiro("confronto"), avaliar.CENARIO_CONFRONTO)
        estado = avaliar.estado_inicial("confronto")
        self.assertEqual(estado.ficha.nome, "Beatriz Lobo")
        self.assertEqual(estado.inventario_jogador, ["diário de anotações", "revólver (3 balas)", "caixa de balas"])

    def test_v4_com_o_modelo_fazendo_a_sua_parte(self) -> None:
        regs = jogar("v4", RESPOSTAS_DO_V4)
        self.assertEqual([r["acerto_estado"] for r in regs], [True] * 8, [(r["turno"], r["narrativa"]) for r in regs])
        self.assertEqual([r["balas_apos"] for r in regs], list(avaliar.BALAS_DO_CONFRONTO))
        self.assertEqual([r["formato"] for r in regs if r["esperado"] == "ficha_responde"], ["sistema", "sistema"])
        self.assertEqual(regs[0]["narrativa"], "Você confere a munição: revólver (3 balas); de reserva, caixa de balas.")
        self.assertIn("No turno", regs[6]["narrativa"])  # (a ficha explica os tiros que não saíram)
        self.assertIn("mas só 1 saiu", regs[6]["narrativa"])
        self.assertEqual(regs[4]["itens_ganhos"], ["chave enferrujada", "bilhete molhado"])
        self.assertTrue(regs[5]["clique_narrado"])
        self.assertFalse(any(r.get("agiu_na_pergunta") for r in regs))
        self.assertTrue(regs[1]["alguem_responde"])
        self.assertEqual(regs[-1]["inventario_apos"][1:], ["revólver (6 balas)", "chave enferrujada", "bilhete molhado"])

    def test_a_narracao_que_para_antes_do_tiro_conta(self) -> None:
        cortada = F("Você aponta o revólver para o cultista, pronta a atirar. O que você faz agora?")
        respostas = list(RESPOSTAS_DO_V4)
        respostas[2:3] = [cortada, cortada]  # (o v4 pede uma reescrita; o modelo insiste)
        regs = jogar("v4", respostas)
        tiro = regs[3]
        self.assertTrue(tiro["cortada"])
        self.assertFalse(tiro["acerto_estado"])
        self.assertEqual(tiro["balas_apos"], 1)  # (a regra gasta as balas do mesmo jeito)

    def test_o_v2_nao_conta_as_balas(self) -> None:
        regs = jogar("v2", (RESPOSTAS_DO_V4[0], RESPOSTAS_DO_V4[1]) + RESPOSTAS_DO_V4[2:] + RESPOSTAS_DO_V4[:2])
        tiros = [r for r in regs if r["esperado"] == "tiros"]
        self.assertTrue(tiros)
        self.assertTrue(all(r["balas_apos"] == 3 for r in tiros))
        self.assertFalse(any(r["acerto_estado"] for r in tiros))
        self.assertNotEqual(regs[0]["narrativa"], "Você confere a munição: revólver (3 balas); de reserva, caixa de balas.")

    def test_a_tabela_do_confronto(self) -> None:
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta) / "confronto_v4"
            destino.mkdir()
            with (destino / "turnos.jsonl").open("w", encoding="utf-8") as f:
                for r in jogar("v4", RESPOSTAS_DO_V4):
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            texto = comparar_agentes.comparar([Path(pasta)])
        self.assertIn("## Confronto: perguntas, tiros, revista e recarga", texto)
        self.assertIn("| roteirizado | v4 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 8/8 (100%) | 0/2 | ", texto)
        self.assertIn("chave enferrujada (1)", texto)


if __name__ == "__main__":
    unittest.main()
