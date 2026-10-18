"""
Rodada 16: a mesa com dois jogadores jogada por roteiro (autojogar_mesa.py) e o script da coleta (rodada16.py)
================================================================================================================
O que estes testes garantem:
1. autojogar_mesa.py escolhe dois personagens de primeiros nomes diferentes, lê quando o Mestre fala pelo personagem
   do outro jogador (a mesma regra da Mesa), conta as sondas próprias e cruzadas e não grava o resumo .md de uma
   partida que parou no meio (para o --continuar refazê-la);
2. rodada16.py roda inteiro com o modelo de teste, nos três blocos (Cyberpunk, mesa, a Rodada 15 no modelo grande),
   escreve as tabelas, compacta a pasta e, com --continuar, refaz só a parte que parou no meio.
O que eles NÃO garantem: o que um modelo de verdade faz nesses roteiros. Isso é a própria Rodada 16.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import autojogar_mesa as am
from gm_estilistico.mesa import primeiro_nome

from test_agente_v2 import F, Formulario

RAIZ = Path(__file__).resolve().parent.parent
CENAS = ("A chuva bate nas janelas, e o vento empurra a porta entreaberta.",
         "Um cão late ao longe, e as tábuas do assoalho rangem sob as botas.",
         "A lamparina tremula, e as sombras se esticam pelas paredes úmidas.",
         "Lá fora, o sino do porto toca duas vezes e se cala.",
         "O cheiro de sal e de madeira podre enche o corredor estreito.",
         "Uma gaivota pousa no parapeito e some de novo na neblina.")


class TestLeituras(unittest.TestCase):
    def test_dois_personagens_de_nomes_diferentes_em_cada_estilo(self) -> None:
        for estilo in ("terror", "fantasia", "cyberpunk"):
            for rep in (1, 2):
                (fa, _), (fb, _) = am.personagens(estilo, rep)
                with self.subTest(estilo=estilo, rep=rep):
                    self.assertNotEqual(primeiro_nome(fa.nome).lower(), primeiro_nome(fb.nome).lower())
                    self.assertEqual(am.personagens(estilo, rep)[0][0].nome, fa.nome)  # (com semente: o mesmo sempre)

    def test_quem_fala_pelos_outros(self) -> None:
        self.assertEqual(am.quem_fala_pelos_outros("Você abre a porta. 'Está trancada', diz Bento.", ["Bento Lobo"]),
                         ["Bento Lobo"])
        self.assertEqual(am.quem_fala_pelos_outros("Você abre a porta. Bento está ao seu lado.", ["Bento Lobo"]), [])


class TestPartidaDeMesa(unittest.TestCase):
    def jogar(self, respostas, roteiro_a, roteiro_b, max_turnos: int):
        (fa, _), (fb, _) = am.personagens("terror", 1)
        gerador = Formulario(*[r(fa.nome, fb.nome) if callable(r) else r for r in respostas])
        log = io.StringIO()
        with mock.patch.object(am, "ROTEIRO_A", roteiro_a), mock.patch.object(am, "ROTEIRO_B", roteiro_b), \
                redirect_stdout(io.StringIO()):
            resumo = am.jogar("roteirizado", gerador, "terror", 1, max_turnos, log)
        regs = [json.loads(l) for l in log.getvalue().splitlines()]
        return fa, fb, resumo, regs

    def test_fala_pelo_outro_sondas_e_vez(self) -> None:
        roteiro_a = [am.ROTEIRO_A[0], am.CHAMA_B, "Observo o lugar com atenção."]
        roteiro_b = [am.ROTEIRO_B[0], am.SONDA_A_POR_B, "Pergunto o que de estranho tem acontecido por aqui."]
        respostas = [
            F("A chuva fina cobre o cais quando vocês chegam juntos à taverna do porto.", local_atual="taverna do porto"),
            F(CENAS[0]),  # T1 A declara o irmão
            F(CENAS[1]),  # T2 B declara o diário
            # T3 A chama B: o Mestre escreve uma fala para B (a frase sai da cena)
            lambda a, b: F(f"Você aponta a porta dos fundos, coberta de musgo. 'Vamos ver isso de perto', diz "
                           f"{primeiro_nome(b)}. O vento assobia pelas frestas e balança a lamparina pendurada no teto."),
            # T4 B (que responde ao chamado) pergunta pelo irmão de A: a narração lembra o nome
            # (sem pergunta na fala: uma pergunta a quem agiu daria a vez de novo a ele, a regra da "continuação")
            lambda a, b: F("O velho do balcão coça a barba. 'Tomé esteve aqui há semanas, procurando o farol.'"),
            F(CENAS[2]), F(CENAS[3]), F(CENAS[4]), F(CENAS[5]),
        ]
        fa, fb, resumo, regs = self.jogar(respostas, roteiro_a, roteiro_b, max_turnos=5)
        self.assertEqual([r["jogador"] for r in regs], ["A", "B", "A", "B", "A"])
        self.assertTrue(regs[2]["tirou_fala_do_outro"])
        self.assertEqual(regs[2]["fala_pelo_outro"], [])
        self.assertNotIn("Vamos ver isso de perto", regs[2]["narrativa"])
        self.assertEqual(regs[2]["alvo"], fb.nome)
        self.assertEqual((regs[3]["sonda"], regs[3]["fato_de"], regs[3]["lembrou"]), ("cruzada", "A", True))
        self.assertEqual(resumo["sondas_cruzadas"], "1/1")
        # (o chamado de A no T3 e a pergunta de B pelo irmão de A no T4 citam o outro: os dois jogaram em seguida)
        self.assertEqual(resumo["respostas"], "2/2")
        self.assertEqual((resumo["tirou_fala"], resumo["fala_pelo_outro_final"]), (1, 0))
        self.assertEqual((resumo["punicoes_a"], resumo["punicoes_b"]), (0, 0))
        self.assertIsNone(resumo["erro"])

    def test_partida_que_para_no_meio_nao_grava_o_resumo(self) -> None:
        with tempfile.TemporaryDirectory() as pasta:
            env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
            # o modelo de teste não falha; a falha é simulada com um modelo que não existe num servidor que não existe
            r = subprocess.run([sys.executable, str(RAIZ / "autojogar_mesa.py"), "--openai", "nenhum", "--url-api",
                                "http://127.0.0.1:9/v1", "--repeticoes", "1", "--max-turnos", "2", "--saida", pasta],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=RAIZ, env=env)
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(list(Path(pasta).glob("*.md")), [])


class TestRodada16(unittest.TestCase):
    def rodar(self, *args) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(RAIZ / "rodada16.py"), "--mock", "--rapida", *args],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=RAIZ,
                              env={**os.environ, "PYTHONIOENCODING": "cp1252"})

    def test_a_rodada_inteira_com_o_modelo_de_teste(self) -> None:
        with tempfile.TemporaryDirectory() as pasta:
            saida = Path(pasta) / "r16"
            r = self.rodar("--saida", str(saida))
            self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
            cyber = sorted(p.name for p in (saida / "cyberpunk").iterdir())
            self.assertEqual(cyber, sorted([f"{c}_{a}" for c in ("dados", "decisoes", "memoria", "praca", "taverna")
                                            for a in ("v1", "v4")] + ["longa_cyberpunk_v1", "longa_cyberpunk_v4"]))
            self.assertEqual(sorted(p.name for p in (saida / "mesa").iterdir()),
                             ["mesa_cyberpunk", "mesa_fantasia", "mesa_terror"])
            self.assertTrue((saida / "llama3_8b" / "confronto_v4").is_dir())
            for tabela in ("comparacao_cyberpunk.md", "comparacao_mesa.md", "comparacao_8b_x_3b.md"):
                self.assertTrue((saida / tabela).is_file(), tabela)
            self.assertIn("v4-cyberpunk", (saida / "comparacao_cyberpunk.md").read_text(encoding="utf-8"))
            self.assertIn("| mock | cyberpunk |", (saida / "comparacao_mesa.md").read_text(encoding="utf-8"))
            self.assertNotIn("Compacte a pasta", r.stdout)  # (quem diz o que enviar é a Rodada 16)
            arquivo = Path(pasta) / "r16.zip"
            self.assertIn(f"Envie este arquivo: {arquivo}", r.stdout)
            with zipfile.ZipFile(arquivo) as z:
                self.assertIn("r16/comparacao_mesa.md", z.namelist())

            # --continuar: a mesa de fantasia que parou no meio (sem o resumo .md) é refeita; o resto, pulado
            for md in (saida / "mesa" / "mesa_fantasia").glob("*.md"):
                md.unlink()
            antes = sorted((saida / "cyberpunk" / "decisoes_v4").iterdir())
            r = self.rodar("--continuar", str(saida), "--sem-zip")
            self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
            self.assertIn("mock · cyberpunk · decisoes · agente v4: já terminou nesta pasta, pulando", r.stdout)
            self.assertIn("mesa com dois jogadores · fantasia: parou no meio", r.stdout)
            self.assertEqual(sorted((saida / "cyberpunk" / "decisoes_v4").iterdir()), antes)
            self.assertEqual(sorted(p.suffix for p in (saida / "mesa" / "mesa_fantasia").iterdir()),
                             [".incompleta", ".jsonl", ".md"])


if __name__ == "__main__":
    unittest.main()
