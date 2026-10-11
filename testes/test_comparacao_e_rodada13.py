"""
As ferramentas de medida: comparar_agentes.py (tabelas por série) e rodada13.py (a rodada inteira).
Os números conferidos aqui são os da Rodada 12 completa, que vem no projeto (dados_avaliacao/rodada12).
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import avaliar
import comparar_agentes as comp
from gm_estilistico.agente import revisao_do_agente
from gm_estilistico.geracao import BackendMock

RAIZ = Path(__file__).resolve().parent.parent
R12 = RAIZ / "dados_avaliacao" / "rodada12"


@unittest.skipUnless(R12.exists(), "registros da Rodada 12 não estão nesta cópia do projeto")
class TestComparacaoSobreARodada12(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.texto = comp.comparar([R12])
        cls.curtos, cls.longos = comp.ler_pasta(R12)

    def test_tamanho_da_rodada(self) -> None:
        self.assertEqual((len(self.curtos), len(self.longos)), (1300, 640))
        self.assertEqual(comp.series_de(self.curtos + self.longos), ["v1", "v2"])

    def test_placares_publicados(self) -> None:
        for linha in ("| decisoes | llama3.2:3b | 91/120 (76%) | 105/120 (88%) | 0.0293 |",
                      "| decisoes | llama3:latest | 112/120 (93%) | 114/120 (95%) | 0.7842 |",
                      "| taverna | llama3.2:3b | 49/50 (98%) | 41/50 (82%) | 0.0157 |",
                      "| taverna | llama3:latest | 44/50 (88%) | 50/50 (100%) | 0.0267 |",
                      "| llama3.2:3b | v2 | 10/10 | 10/10 | 1/10 | 10/10 | 10/10 |",
                      "| llama3.2:3b | v2 | com | 10/10 (100%) | 10/10 (100%) | 0 em 90 turnos |",
                      "| llama3:latest | v1 | com | 9/10 (90%) | 9/10 (90%) | 23 em 90 turnos |"):
            self.assertIn(linha, self.texto)

    def test_grupos_das_decisoes_usam_a_regua_de_hoje(self) -> None:
        # gravadas como "modelo" na Rodada 12; hoje são regra do léxico (o texto avisa)
        self.assertIn("foram gravadas como 'modelo' e depois viraram regra do léxico", self.texto)
        self.assertIn("| llama3.2:3b | v2 | 30/30 (100%) | 30/30 (100%) | 34/40 (85%) | 11/20 (55%) | 105/120 (88%) |", self.texto)
        self.assertIn("| Lambo o balcão da taverna. | perda | 5/5 | 0/5 | 2/5 | 0/5 |", self.texto)

    def test_lugar_e_ficha_nas_partidas_longas(self) -> None:
        # llama3, terror, v2: 11 de 14 deslocamentos com nome nos turnos do roteiro; a vida não mudou
        linha = next(l for l in self.texto.splitlines() if l.startswith("| llama3:latest | terror | v2 | 11 / 1 / 2 |"))
        self.assertIn("| 0, 0 | 0, 1 | 0/4 |", linha)
        # v1: o lugar não acompanha a ação (0 de 14)
        self.assertIn("| llama3:latest | terror | v1 | 0 / 0 / 14 |", self.texto)

    def test_series_escolhidas_a_mao(self) -> None:
        texto = comp.comparar([], [(R12, "v1", "antes"), (R12, "v2", "depois")])
        self.assertIn("| Cenário | Modelo | antes | depois | p (antes × depois) |", texto)
        self.assertIn("| decisoes | llama3.2:3b | 91/120 (76%) | 105/120 (88%) | 0.0293 |", texto)

    def test_pares_de_comparacao(self) -> None:
        self.assertEqual(comp._pares(["v1", "v2"]), [("v1", "v2")])
        self.assertEqual(comp._pares(["v1-R12", "v2-R12", "v2-R13", "v2+plateia-R13"]),
                         [("v1-R12", "v2-R12"), ("v2-R12", "v2-R13"), ("v2-R13", "v2+plateia-R13"), ("v1-R12", "v2-R13")])

    def test_fisher(self) -> None:
        self.assertAlmostEqual(comp.fisher(91, 29, 105, 15), 0.0293, places=4)
        self.assertEqual(comp.fisher(5, 0, 5, 0), 1.0)


class TestRegistros(unittest.TestCase):
    def _rodar(self, **kw) -> list[dict]:
        with contextlib.redirect_stdout(io.StringIO()):  # (o progresso que avaliar.py imprime)
            return avaliar.rodar_modelo("mock", BackendMock(), 1, io.StringIO(), avaliar.CENARIOS["decisoes"][:3],
                                        nome_cenario="decisoes", **kw)

    def test_cada_turno_leva_o_carimbo_da_revisao(self) -> None:
        regs = self._rodar(agente="v2")
        self.assertEqual({r["revisao"] for r in regs}, {revisao_do_agente()})
        self.assertEqual({r["agente"] for r in regs}, {"v2"})
        self.assertTrue(all("rascunho" in r and "vida_apos" in r for r in regs))

    def test_o_experimento_da_plateia_e_uma_serie_a_parte(self) -> None:
        self.assertEqual({r["agente"] for r in self._rodar(agente="v2", plateia=True)}, {"v2+plateia"})


class TestContinuidadeDaHistoria(unittest.TestCase):
    def test_desfecho_e_reencontros(self) -> None:
        from comparar_agentes import continuidade_da_partida

        def turno(n, etapa, narrativa, acao="Sigo em frente.", local="cais"):
            return {"turno": n, "etapa_antes": etapa, "narrativa": narrativa, "acao": acao, "local": local}

        jogo = [turno(1, "Mundo Comum", "O capitão da vila olha para você. 'Bem-vinda', diz ele.",
                      acao="Digo a quem estiver por perto que me chamo Lia e que procuro meu irmão, Tomé, desaparecido."),
                turno(2, "Recompensa", "No farol, você encontra o diário de Tomé."),
                turno(3, "Caminho de Volta", "O capitão da vila te encara. 'Quem é você, forasteira?', pergunta ele."),
                turno(4, "Retorno Transformado", "Você volta para casa com as respostas.")]
        m = continuidade_da_partida(jogo)
        self.assertEqual((m["objetivo"], m["finais"]), (1, 3))  # só o turno 2 cita Tomé
        self.assertEqual((m["estranhos"], m["reencontros"]), (1, 1))  # o capitão já tinha falado com ela


class TestConducaoDeMesa(unittest.TestCase):
    def test_o_que_um_mestre_nao_faria(self) -> None:
        from comparar_agentes import conducao_da_partida

        def turno(n, acao, narrativa, local="taverna", aplicadas=()):
            return {"turno": n, "acao": acao, "narrativa": narrativa, "local": local, "estilo": "terror",
                    "aplicadas": list(aplicadas)}

        jogo = [turno(1, "Digo a quem estiver por perto que me chamo Lia Moura e que procuro meu irmão, Tomé.",
                      "O velho sentado no canto ergue os olhos. 'Tomé? Não conheço', diz o velho."),
                turno(2, "Saio da taverna.", "Lia Moura sai para a chuva. Você sente o frio.", local="cais"),
                turno(3, "Sigo em frente.", "O velho sentado está no cais, olhando para você. 'Quem?', você responde.",
                      local="cais"),
                turno(4, "Sigo em frente.", "A chuva cai sobre o cais. Você continua andando?", local="cais"),
                turno(5, "Sigo em frente.", "Uma mulher de capa vermelha surge da neblina. 'Você é a irmã dele?', "
                                            "pergunta a mulher.", local="cais")]
        c = conducao_da_partida(jogo)
        self.assertEqual(c["turnos"], 5)
        self.assertEqual(c["voz"], 1)  # turno 3: "você responde" sem o jogador ter dito nada
        self.assertEqual(c["nome"], 1)  # turno 2: "Lia Moura sai para a chuva"
        self.assertEqual(c["fora_do_lugar"], 1)  # o velho ficou na taverna e aparece no cais
        self.assertEqual((c["com_novidade"], c["repetidas"]), (1, 2))  # só no turno 5 alguém novo aparece
        self.assertEqual(c["pergunta"], 3)  # (o "Tomé?" no meio da fala do turno 1 não conta)


class TestRodada14(unittest.TestCase):
    def test_a_rodada_roda_com_o_modelo_de_teste(self) -> None:
        with tempfile.TemporaryDirectory() as pasta:
            saida = Path(pasta) / "r14"
            r = subprocess.run([sys.executable, str(RAIZ / "rodada14.py"), "--mock", "--rapida", "--com-v2",
                                "--saida", str(saida)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=RAIZ,
                               env={**os.environ, "PYTHONIOENCODING": "cp1252"})
            self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
            pastas = sorted(p.name for p in saida.iterdir() if p.is_dir())
            self.assertEqual(pastas, sorted([f"{c}_{a}" for c in ("dados", "decisoes", "memoria", "praca", "taverna")
                                             for a in ("v2", "v4")] + ["longa_fantasia_v2", "longa_fantasia_v4",
                                                                        "longa_terror_v2", "longa_terror_v4"]))
            tabela = (saida / "comparacao.md").read_text(encoding="utf-8")
            for serie in ("v2-R13", "v3-R13", "v2-R14", "v4-R14"):
                self.assertIn(serie, tabela)
            self.assertIn("## Partidas longas: a condução", tabela)


class TestRodada15(unittest.TestCase):
    def test_a_rodada_roda_com_o_modelo_de_teste(self) -> None:
        with tempfile.TemporaryDirectory() as pasta:
            saida = Path(pasta) / "r15"
            r = subprocess.run([sys.executable, str(RAIZ / "rodada15.py"), "--mock", "--rapida", "--saida", str(saida)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=RAIZ,
                               env={**os.environ, "PYTHONIOENCODING": "cp1252"})
            self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
            pastas = sorted(p.name for p in saida.iterdir() if p.is_dir())
            self.assertEqual(pastas, sorted([f"{c}_v4" for c in ("dados", "decisoes", "memoria", "praca", "taverna",
                                                                  "confronto")] + ["confronto_v2", "longa_fantasia_v4",
                                                                                   "longa_terror_v4"]))
            tabela = (saida / "comparacao.md").read_text(encoding="utf-8")
            for serie in ("v2-R13", "v4-R14", "v4-R14cd", "v4-R15", "v2-R15"):
                self.assertIn(serie, tabela)
            self.assertIn("## Confronto: perguntas, tiros, revista e recarga", tabela)
            self.assertIn("p (v4-R14cd × v4-R15)", tabela)

            # --continuar: o confronto que parou no meio (sem o resumo .md) é refeito; o resto, pulado
            for md in (saida / "confronto_v4").glob("*.md"):
                md.unlink()
            antes = sorted((saida / "decisoes_v4").iterdir())
            r = subprocess.run([sys.executable, str(RAIZ / "rodada15.py"), "--mock", "--rapida", "--continuar", str(saida)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=RAIZ,
                               env={**os.environ, "PYTHONIOENCODING": "cp1252"})
            self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
            self.assertIn("mock · decisoes · agente v4: já terminou nesta pasta, pulando", r.stdout)
            self.assertIn("parou no meio", r.stdout)
            self.assertEqual(sorted((saida / "decisoes_v4").iterdir()), antes)
            confronto = sorted(p.suffix for p in (saida / "confronto_v4").iterdir())
            self.assertEqual(confronto, [".incompleta", ".jsonl", ".md"])


class TestRodada13(unittest.TestCase):
    def test_a_rodada_inteira_roda_com_o_modelo_de_teste(self) -> None:
        with tempfile.TemporaryDirectory() as pasta:
            saida = Path(pasta) / "r13"
            # PYTHONIOENCODING=cp1252: a saída capturada como no Windows (onde, em 08/10, o avaliar.py morreu
            # ao imprimir "→" e a rodada contou o modelo como ausente)
            r = subprocess.run([sys.executable, str(RAIZ / "rodada13.py"), "--mock", "--rapida", "--com-v3",
                                "--saida", str(saida)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=RAIZ,
                               env={**os.environ, "PYTHONIOENCODING": "cp1252"})
            self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
            pastas = sorted(p.name for p in saida.iterdir() if p.is_dir())
            self.assertEqual(pastas, ["dados_v2", "decisoes_v2", "decisoes_v2p", "longa_fantasia_v2", "longa_fantasia_v3",
                                      "longa_terror_v2", "longa_terror_v3", "memoria_v2", "memoria_v3", "praca_v2",
                                      "taverna_v2", "taverna_v2p"])
            tabela = (saida / "comparacao.md").read_text(encoding="utf-8")
            self.assertIn("v2-R13", tabela)
            self.assertIn("v3-R13", tabela)  # o Agente v3 nas partidas longas e no roteiro de memória
            self.assertIn("## Partidas longas: a história e as pessoas", tabela)
            self.assertIn("v2+plateia-R13", tabela)
            self.assertIn(revisao_do_agente(), tabela)  # a tabela diz com que versão do código foi medida
            longa = [json.loads(l) for l in next((saida / "longa_terror_v2").glob("*.jsonl")).read_text(encoding="utf-8").splitlines()]
            self.assertTrue(all("propostas" in t and "vida" in t and "revisao" in t for t in longa))


if __name__ == "__main__":
    unittest.main()
