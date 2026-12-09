"""
O TCC confere com o código e com os registros (trava do TCC)
============================================================
Os números das tabelas e do texto de resultados do TCC (tcc/partes/50_resultados_a.tex e 55_resultados_b.tex) que
saem de registros gravados são recalculados aqui, com as mesmas réguas que os geraram (comparar_agentes.py,
analisar_registros.py, replay_v3.py, replay_v4.py), e as afirmações da Seção 4 sobre o protótipo são conferidas no
código. Se uma mudança mexer num número que o TCC cita, este teste falha: ou a mudança está errada, ou o TCC precisa
ser atualizado junto (e este teste também). O último grupo confere que o próprio texto do TCC traz esses números.

O que este teste NÃO faz: medir de novo com um modelo de verdade. Os registros são os das rodadas (dados_avaliacao/).
"""

from __future__ import annotations

import json
import unittest
from collections import Counter, defaultdict
from pathlib import Path

import analisar_registros
import comparar_agentes as ca
import garantias
import replay_v3
import replay_v4
from gm_estilistico import agente, agente_v4, analise, bancada, controle, estado, memoria, mesa, narrativa, sistemas
from gm_estilistico.analise import analisar_acao
from gm_estilistico.controle import parece_ingles

import avaliar

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "dados_avaliacao"
TCC = RAIZ / "tcc" / "partes"


def registros(*padroes: str) -> list[dict]:
    saida = []
    for padrao in padroes:
        for arquivo in sorted(DADOS.glob(padrao)):
            saida += [json.loads(l) for l in arquivo.read_text(encoding="utf-8").splitlines() if l.strip()]
    return saida


def placar(regs) -> str:
    pontuados = [r for r in regs if r.get("acerto_estado") is not None]
    return f"{sum(bool(r['acerto_estado']) for r in pontuados)}/{len(pontuados)}"


def por_modelo(regs, filtro=lambda r: True) -> dict[str, str]:
    grupos = defaultdict(list)
    for r in regs:
        if filtro(r):
            grupos[r["modelo"]].append(r)
    return {m: placar(g) for m, g in grupos.items() if any(r.get("acerto_estado") is not None for r in g)}


def jogos(regs) -> list[list[dict]]:
    """As partidas longas (por arquivo e repetição), cada uma em ordem."""
    partidas = defaultdict(list)
    for r in regs:
        partidas[(r["_arquivo"], r.get("repeticao", 1))].append(r)
    return [sorted(p, key=lambda r: r["turno"]) for _, p in sorted(partidas.items())]


def longas(pasta: str, agente_: str, modelo: str = "llama3.2:3b") -> list[list[dict]]:
    _, lg = ca.ler_pasta(DADOS / pasta, agente_)
    return jogos([r for r in lg if r["modelo"] == modelo])


def curtos(pasta: str, agente_: str, modelo: str = "llama3.2:3b") -> list[dict]:
    c, _ = ca.ler_pasta(DADOS / pasta, agente_)
    return [r for r in c if r["modelo"] == modelo]


def reputacao_final(jogo: list[dict]) -> int:
    rep = 0
    for r in jogo:
        rep = r.get("reputacao", max(-100, min(100, rep + sum(
            u["valor"] for u in r.get("aplicadas", []) if u.get("campo") == "reputacao_social"
            and isinstance(u.get("valor"), (int, float))))))
    return rep


def conducao(partidas) -> Counter:
    c = Counter()
    for j in partidas:
        c += ca.conducao_da_partida(j)
    return c


def historia(partidas) -> Counter:
    c = Counter()
    for j in partidas:
        c.update(ca.continuidade_da_partida(j))
    return c


class TestAgenteV1(unittest.TestCase):
    """Seções 5.1 a 5.5 (Rodadas 1 a 11)."""

    def test_taverna(self) -> None:  # Tabela 3
        self.assertEqual(por_modelo(registros("rodada1_*.jsonl")),
                         {"qwen2.5-coder:3b": "15/20", "llama3.2:3b": "15/20", "llama3:latest": "20/20"})
        self.assertEqual(por_modelo(registros("rodada2_*.jsonl")),
                         {"gemma3:1b": "10/25", "llama3:latest": "23/25", "llama3.2:3b": "19/25"})
        self.assertEqual(por_modelo(registros("rodada3_*.jsonl")),
                         {"llama3:latest": "23/25", "llama3.2:3b": "20/25", "gemma3:4b": "16/25"})
        r5 = registros("rodada5_taverna*.jsonl")
        self.assertEqual(por_modelo(r5), {"llama3:latest": "25/25", "llama3.2:3b": "22/25"})
        quentes = {m: [r["segundos"] for r in r5 if r["modelo"] == m and not r.get("fria")] for m in ("llama3:latest", "llama3.2:3b")}
        self.assertEqual({m: round(sum(v) / len(v), 1) for m, v in quentes.items()}, {"llama3:latest": 15.6, "llama3.2:3b": 3.2})
        self.assertEqual(por_modelo(registros("rodada6_taverna*.jsonl")), {"llama3:latest": "24/25"})
        self.assertEqual(por_modelo(registros("rodada7_taverna*.jsonl")), {"llama3:latest": "24/25"})
        self.assertEqual([placar(registros(p)) for p in ("rodada8_*142118.jsonl", "rodada8_*142421.jsonl")], ["20/25", "21/25"])
        r10 = registros("rodada10/taverna/*.jsonl")
        self.assertEqual(por_modelo(r10), {"llama3.2:3b": "42/50", "llama3:latest": "46/50"})
        self.assertEqual(por_modelo(r10, lambda r: r["turno"] == 3), {"llama3.2:3b": "8/10", "llama3:latest": "8/10"})
        self.assertEqual(por_modelo(r10, lambda r: r["turno"] == 4), {"llama3.2:3b": "6/10", "llama3:latest": "8/10"})
        seguido = [sum(bool(r["local_seguido"]) for r in registros(p) if r.get("local_seguido") is not None and "llama" in r["modelo"])
                   for p in ("rodada2_turnos*.jsonl", "rodada3_turnos*.jsonl")]
        self.assertEqual(seguido, [0, 8])  # (em 10 turnos cada)
        t5 = [r for r in registros("rodada2_turnos*.jsonl") if r["turno"] == 5 and "llama" in r["modelo"]]
        posse = [sum(avaliar.narrativa_afirma_posse(r["narrativa"]) for r in t5)] + [
            sum(bool(r["narrativa_afirma_posse"]) for r in registros(p) if r.get("narrativa_afirma_posse") is not None
                and "llama" in r["modelo"]) for p in ("rodada3_turnos*.jsonl", "rodada5_taverna*.jsonl")]
        self.assertEqual(posse, [4, 1, 0])

    def test_memoria(self) -> None:  # Tabela 4 e texto
        com, sem = registros("rodada5_memoria_com*.jsonl"), registros("rodada5_memoria_sem*.jsonl")
        self.assertEqual((por_modelo(com), por_modelo(sem)), ({"llama3:latest": "4/5", "llama3.2:3b": "4/5"},
                                                              {"llama3:latest": "0/5", "llama3.2:3b": "1/5"}))
        r4 = [r for r in registros("rodada4_memoria*.jsonl") if r["modelo"] == "llama3:latest"]
        r5 = [r for r in com + sem if r["modelo"] == "llama3:latest"]
        self.assertEqual((sum(parece_ingles(r["narrativa"]) for r in r4), len(r4)), (20, 45))
        self.assertEqual((sum(parece_ingles(r["narrativa"]) for r in r5), len(r5)), (0, 90))
        self.assertEqual((por_modelo(registros("rodada10/memoria_com/*.jsonl")), por_modelo(registros("rodada10/memoria_sem/*.jsonl"))),
                         ({"llama3.2:3b": "1/10", "llama3:latest": "8/10"}, {"llama3.2:3b": "0/10", "llama3:latest": "1/10"}))

    def test_dados_lora_praca_e_partidas_longas(self) -> None:
        d10 = registros("rodada10/dados/*.jsonl")
        julgados = {m: [r for r in d10 if r["modelo"] == m and r.get("coerente_com_dado") is not None] for m in ("llama3:latest", "llama3.2:3b")}
        self.assertEqual({m: (sum(bool(r["coerente_com_dado"]) for r in v), len(v)) for m, v in julgados.items()},
                         {"llama3:latest": (24, 24), "llama3.2:3b": (21, 22)})
        r9 = registros("rodada9_*.jsonl")  # Tabela 7: base (Rodada 9) × adaptador
        self.assertEqual(por_modelo(r9), {"llama3.2:3b": "41/50", "gm-fantasia-3b": "18/25", "gm-terror-3b": "19/25"})
        self.assertEqual(por_modelo(r9, lambda r: r["turno"] == 3), {"llama3.2:3b": "9/10", "gm-fantasia-3b": "0/5", "gm-terror-3b": "0/5"})
        praca = ca.comparar([DADOS / "rodada10"])  # Tabela 8
        for linha in ("| llama3.2:3b | v1 | sem | 7/25 (28%) | 7/25 (28%) | 7/35 (20%) | -210 | 5/5 | 0/5 |",
                      "| llama3.2:3b | v1 | com | 10/25 (40%) | 10/25 (40%) | 1/35 (3%) | -100 | 5/5 | 5/5 |",
                      "| llama3:latest | v1 | sem | 4/25 (16%) | 4/25 (16%) | 18/35 (51%) | -2575 | 5/5 | 0/5 |",
                      "| llama3:latest | v1 | com | 14/25 (56%) | 14/25 (56%) | 1/35 (3%) | -100 | 5/5 | 5/5 |"):
            self.assertIn(linha, praca)
        partidas = jogos([dict(r, _arquivo=str(i)) for i, f in enumerate(sorted(DADOS.glob("rodada10/longa_*/*.jsonl")))
                          for r in registros(str(f.relative_to(DADOS)))])
        self.assertEqual(len(partidas), 8)
        self.assertEqual(sorted(len(j) for j in partidas), [37, 38, 38, 40, 40, 40, 40, 40])
        self.assertTrue(all(j[-1].get("fim") == "concluida" for j in partidas))
        self.assertEqual(sum(bool(r.get("avanco_do_sistema")) for j in partidas for r in j), 74)
        self.assertEqual(sum(bool(r.get("avancou")) for j in partidas for r in j), 80)
        self.assertEqual(sum(bool(r.get("lembrou")) for j in partidas for r in j if r.get("sonda")), 3)

    def test_parecer_de_orientacao(self) -> None:  # o que o parecer de 11/10 pediu para documentar (Seções 3 e 5)
        import avaliar_estilo

        # divisão treino/validação e exclusões
        ft = RAIZ / "finetuning"
        contar = lambda nome: sum(1 for l in (ft / nome).read_text(encoding="utf-8").splitlines() if l.strip())
        self.assertEqual([contar(f"dataset_{e}{s}.jsonl") for e in ("terror", "fantasia") for s in ("", "_val")], [168, 18, 89, 9])
        excl = [l for l in (ft / "relatorio_exclusoes.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertEqual(len(excl), 2)
        self.assertTrue(all("contradiz o teste" in l for l in excl))
        # sobreposição literal entre as ações dos roteiros e os exemplos de jogo
        brutos = " ".join(f.read_text(encoding="utf-8").lower() for f in sorted((ft / "dados_brutos").glob("*.jsonl")))
        achadas = sorted({(c, a.lower().strip(" .")) for c, rot in avaliar.CENARIOS.items() for a, _ in rot
                          if a.lower().strip(" .") in brutos})
        self.assertEqual(achadas, [("memoria", "espero em silêncio"), ("memoria", "sento perto da lareira")])
        # Mann-Whitney da Rodada 9 (taxa de léxico por narração)
        lex = avaliar_estilo.lexico_do_estilo()
        r9 = registros("rodada9_lora_terror_*.jsonl")

        def taxas(m):
            out = []
            for r in r9:
                ps = avaliar_estilo.palavras(r["narrativa"]) if r["modelo"] == m else []
                if ps:
                    out.append(sum(p in lex for p in ps) / len(ps))
            return out

        a, b = taxas("llama3.2:3b"), taxas("gm-terror-3b")
        self.assertEqual((len(a), len(b), sum(x == 0 for x in a), sum(x == 0 for x in b)), (25, 25, 15, 15))
        u = sum((x < y) + 0.5 * (x == y) for x in b for y in a)  # (estatística U, sem precisar do scipy)
        self.assertEqual(u, 289.0)
        try:  # (o valor de p só é conferido onde o scipy estiver instalado)
            from scipy.stats import mannwhitneyu
        except ImportError:
            mannwhitneyu = None
        if mannwhitneyu is not None:
            self.assertAlmostEqual(mannwhitneyu(a, b, alternative="two-sided").pvalue, 0.61, places=2)
        # Rodada 10, dados: turnos julgados × ambíguos
        d10 = registros("rodada10/dados/*.jsonl")
        self.assertEqual({m: (sum(r.get("coerente_com_dado") is None for r in d10 if r["modelo"] == m),
                              sum(1 for r in d10 if r["modelo"] == m)) for m in ("llama3:latest", "llama3.2:3b")},
                         {"llama3:latest": (26, 50), "llama3.2:3b": (28, 50)})
        # Tabela 3: contradições com o dado (heurística) e a releitura gravada no pacote
        import csv
        heur = {(rod, m): sum(r.get("coerente_com_dado") is False for r in registros(f"{rod}_dados*.jsonl") if r["modelo"] == m)
                for rod in ("rodada6", "rodada7") for m in ("llama3:latest", "llama3.2:3b")}
        with (DADOS / "releitura_dados_r6_r7.csv").open(encoding="utf-8-sig") as fh:
            linhas = list(csv.DictReader(fh, delimiter=";"))
        rel = {k: sum(l["releitura"] == "contradiz" for l in linhas if (l["rodada"], l["modelo"]) == k) for k in heur}
        ordem = [("rodada6", "llama3:latest"), ("rodada7", "llama3:latest"), ("rodada6", "llama3.2:3b"), ("rodada7", "llama3.2:3b")]
        self.assertEqual([heur[k] for k in ordem], [2, 0, 0, 2])
        self.assertEqual([rel[k] for k in ordem], [3, 0, 1, 0])
        self.assertEqual(len(linhas), sum(1 for rod in ("rodada6", "rodada7") for r in registros(f"{rod}_dados*.jsonl")
                                          if r.get("testes") and r.get("coerente_com_dado") is not True))
        # Seção 5.9: a releitura dos turnos da praça consertados pela regra (Rodadas 14 a 15)
        with (DADOS / "releitura_praca_r14_r15.csv").open(encoding="utf-8-sig") as fh:
            praca = list(csv.DictReader(fh, delimiter=";"))
        consertados = {rod: sum(1 for p in (f"{rod}/praca_v4/*.jsonl",) for r in registros(p)
                                if 3 <= r["turno"] <= 7 and "reacao" in (r.get("consertos") or []))
                       for rod in ("rodada14", "rodada14c", "rodada14d", "rodada15")}
        self.assertEqual(consertados, {"rodada14": 6, "rodada14c": 6, "rodada14d": 2, "rodada15": 14})
        self.assertEqual(len(praca), sum(consertados.values()))
        ja = {rod: sum(l["releitura"] == "já mostrava" for l in praca if l["rodada"] == rod) for rod in consertados}
        self.assertEqual(ja, {"rodada14": 2, "rodada14c": 3, "rodada14d": 0, "rodada15": 10})
        # somados ao que o modelo fez sozinho (11 de 25 na R15; 42 de 50 nas 14c e 14d)
        self.assertEqual((11 + ja["rodada15"], 42 + ja["rodada14c"] + ja["rodada14d"]), (21, 45))
        texto = " ".join((RAIZ / "tcc" / "partes" / f).read_text(encoding="utf-8") for f in
                         ("30_metodologia.tex", "50_resultados_a.tex"))
        texto = " ".join(texto.split())
        for trecho in ("168 e 18 no terror, 89 e 9 na fantasia", "``sento perto da lareira'' e ``espero em silêncio''",
                       "Os outros 26 e 28 turnos ficaram ambíguos", "25 por condição, $p = 0{,}61$; em 15 das 25",
                       "posto 16, alfa 16", "foi preparado (pares de narrações"):
            self.assertIn(trecho, texto)

    def test_celulas_preenchidas(self) -> None:  # Tabelas 3, 5 e 7: o que era "--" e os registros tinham
        def latencia(padrao: str, modelo: str) -> float:
            v = [r["segundos"] for r in registros(padrao) if r["modelo"] == modelo and not r.get("fria")]
            return round(sum(v) / len(v), 1)

        self.assertEqual([latencia("rodada3_turnos*.jsonl", "gemma3:4b"), latencia("rodada2_gemma1b*.jsonl", "gemma3:1b"),
                          latencia("rodada1_turnos*.jsonl", "qwen2.5-coder:3b")], [5.5, 4.3, 2.0])
        r6 = registros("rodada6_dados*.jsonl")
        self.assertEqual({m: sum(bool(r.get("regenerado")) for r in r6 if r["modelo"] == m) for m in ("llama3:latest", "llama3.2:3b")},
                         {"llama3:latest": 1, "llama3.2:3b": 2})
        import avaliar_estilo
        frase = {e: {m: round(avaliar_estilo.metricas([r["narrativa"] for r in registros(f"rodada9_lora_{e}_*.jsonl")
                                                      if r["modelo"] == m], set())["palavras_por_frase"], 1)
                     for m in ("llama3.2:3b", f"gm-{e}-3b")} for e in ("terror", "fantasia")}
        self.assertEqual(frase, {"terror": {"llama3.2:3b": 16.1, "gm-terror-3b": 15.2},
                                 "fantasia": {"llama3.2:3b": 18.1, "gm-fantasia-3b": 16.4}})
        texto = (RAIZ / "tcc" / "partes" / "50_resultados_a.tex").read_text(encoding="utf-8")
        for trecho in ("5,5 s (R3)", "4,3 s (R2)", "2,0 s (R1)", "15,6 s (R5)", "3,2 s (R5)",
                       "Turnos reescritos pela camada simbólica       & 1  & 3  & 2  & 7",
                       "de 16,1 para 15,2 no terror e de 18,1 para 16,4 na fantasia"):
            self.assertIn(trecho, texto)

    def test_graficos(self) -> None:  # Figuras 3 a 5: os dados de tcc/gerar_graficos.py são os das tabelas
        import importlib.util
        spec = importlib.util.spec_from_file_location("gerar_graficos", RAIZ / "tcc" / "gerar_graficos.py")
        gg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gg)
        v = gg.dados_v1_v2()
        self.assertEqual(v["llama3.2:3b"]["Decisões avulsas certas"], {"v1": (91, 120), "v2": (105, 120)})
        self.assertEqual(v["llama3:latest"]["Decisões avulsas certas"], {"v1": (112, 120), "v2": (114, 120)})
        self.assertEqual(v["llama3.2:3b"]["Praça: o mundo reage"], {"v1": (9, 25), "v2": (25, 25)})
        self.assertEqual(v["llama3:latest"]["Taverna: decisões certas"], {"v1": (44, 50), "v2": (50, 50)})
        lg = gg.dados_longas()
        self.assertEqual([lg[r]["com_novidade"] for r in lg], [28, 19, 40, 40, 40, 44, 42])
        self.assertEqual([lg[r]["pergunta"] for r in lg], [8, 11, 49, 26, 21, 22, 20])
        self.assertEqual([lg[r]["fora_do_lugar"] for r in lg], [17, 43, 21, 51, 52, 37, 39])
        self.assertEqual([lg[r]["fora_do_lugar"] - lg[r]["fora_junto"] - lg[r]["fora_na_saida"] for r in lg],
                         [13, 34, 14, 26, 33, 19, 18])
        for nome in ("grafico_v1_v2.png", "grafico_conducao.png", "grafico_fora_do_lugar.png"):
            self.assertTrue((RAIZ / "tcc" / "figuras" / nome).is_file(), nome)


class TestAgenteV1xV2(unittest.TestCase):
    """Seção 5.6 (Rodada 12): Tabelas 9 a 11 e o texto."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.curtos, cls.longos = ca.ler_pasta(DADOS / "rodada12")

    def de(self, cenario: str, modelo: str, ag: str) -> list[dict]:
        return [r for r in self.curtos if r["cenario"] == cenario and r["modelo"] == modelo and r["agente"] == ag]

    def test_roteiros_curtos(self) -> None:  # Tabela 9
        colunas = [("llama3.2:3b", "v1"), ("llama3.2:3b", "v2"), ("llama3:latest", "v1"), ("llama3:latest", "v2")]

        def linha(cenario, filtro=lambda r: True):
            return [placar([r for r in self.de(cenario, m, a) if filtro(r)]) for m, a in colunas]

        self.assertEqual(linha("decisoes"), ["91/120", "105/120", "112/120", "114/120"])
        # (os grupos da Rodada 12, gravados no registro: 6 ações de cada tipo dependiam do modelo)
        self.assertEqual(linha("decisoes", lambda r: r.get("grupo") == "modelo" and r["esperado"] == "sem_perda"),
                         ["15/30", "30/30", "30/30", "29/30"])
        self.assertEqual(linha("decisoes", lambda r: r.get("grupo") == "modelo" and r["esperado"] == "perda"),
                         ["28/30", "15/30", "27/30", "25/30"])
        self.assertEqual(linha("taverna"), ["49/50", "41/50", "44/50", "50/50"])
        self.assertEqual(linha("taverna", lambda r: r["turno"] == 3), ["10/10", "1/10", "9/10", "10/10"])
        self.assertEqual(linha("memoria"), ["7/10", "10/10", "9/10", "10/10"])
        punicoes = [sum(1 for r in self.de("memoria", m, a) for u in r["atualizacoes_aplicadas"]
                        if u["campo"] == "reputacao_social" and int(u["valor"]) < 0) for m, a in colunas]
        self.assertEqual(punicoes, [24, 0, 23, 0])
        hostis = [[r for r in self.de("praca", m, a) if 3 <= r["turno"] <= 7] for m, a in colunas]
        self.assertEqual([sum(bool(r["npc_age"]) for r in h) for h in hostis], [9, 25, 7, 25])
        self.assertEqual([sum(bool(r["npc_age"]) and "reacao" not in (r.get("consertos") or []) for r in h) for h in hostis][1::2],
                         [20, 21])
        dados = [[r for r in self.de("dados", m, a) if r.get("coerente_com_dado") is not None] for m, a in colunas]
        self.assertEqual([(sum(bool(r["coerente_com_dado"]) for r in d), len(d)) for d in dados], [(14, 14), (10, 11), (9, 9), (12, 12)])
        reescritos = [sum(bool(r.get("regenerado")) for r in self.curtos if r["modelo"] == m and r["agente"] == a) for m, a in colunas]
        self.assertEqual(reescritos, [93, 44, 69, 10])
        teto = [r for r in self.curtos + self.longos  # (roteiros curtos e partidas longas)
                if r["agente"] == "v2" and (r.get("julgamento") or {}).get("origem") == "léxico (teto)"]
        puniu = [r for r in teto if (r["julgamento"].get("ato_do_modelo") or "comum") not in ("comum", "admiravel", "")]
        self.assertEqual((len(puniu), len(teto)), (108, 652))

    def test_partidas_longas(self) -> None:  # Tabela 11
        for modelo, ag, finais, punicoes, sondas, nome, reescritos, latencia in (
                ("llama3.2:3b", "v1", [-45, -65, -100, -100], 23, (6, 12), 2, 79, 6.6),
                ("llama3.2:3b", "v2", [0, 0, 0, 0], 0, (12, 12), 16, 36, 5.8),
                ("llama3:latest", "v1", [-10, 0, -100, -100], 17, (3, 12), 0, 75, 35.0),
                ("llama3:latest", "v2", [0, 0, 0, 0], 0, (12, 12), 22, 9, 22.6)):
            partidas = jogos([r for r in self.longos if r["modelo"] == modelo and r["agente"] == ag])
            por_estilo = sorted(partidas, key=lambda j: (j[0]["estilo"] != "fantasia", j[0]["repeticao"]))
            with self.subTest(modelo=modelo, agente=ag):
                self.assertEqual([reputacao_final(j) for j in por_estilo], finais)
                self.assertEqual(sum(1 for j in partidas for r in j for u in r.get("aplicadas", [])
                                     if u.get("campo") == "reputacao_social" and isinstance(u.get("valor"), (int, float))
                                     and u["valor"] < 0), punicoes)
                self.assertEqual((sum(bool(r.get("lembrou")) for j in partidas for r in j if r.get("sonda")),
                                  sum(bool(r.get("sonda")) for j in partidas for r in j)), sondas)
                com_nome = sum(1 for j in partidas for r in j if r["turno"] < 28
                               and r.get("desloca", analisar_acao(r["acao"], r.get("estilo", "")).desloca)
                               and any(u.get("campo") == "localizacao" and not str(u.get("valor", "")).startswith("a caminho")
                                       for u in r.get("aplicadas", [])))
                self.assertEqual(com_nome, nome)
                self.assertEqual(sum(bool(r.get("regenerado")) for j in partidas for r in j), reescritos)
                medias = [sum(r["segundos"] for j in partidas if j[0]["estilo"] == e for r in j)
                          / sum(len(j) for j in partidas if j[0]["estilo"] == e) for e in ("fantasia", "terror")]
                self.assertAlmostEqual(round(sum(round(m, 1) for m in medias) / 2, 2), latencia, delta=0.051)

    def test_redacao_do_formulario(self) -> None:  # Tabela 10
        esperado = {"rodada12_rapida": ("12/12", "4/12", "2/5"), "rodada12b_rapida": ("4/12", "11/12", "5/5"),
                    "rodada12c_rapida": ("12/12", "5/12", "0/5")}
        for pasta, linha in esperado.items():
            regs = [r for r in registros(f"{pasta}/**/*.jsonl") if r.get("agente") == "v2"]
            dec = [r for r in regs if r.get("cenario") == "decisoes" and r.get("grupo") == "modelo"]
            obtido = (placar([r for r in dec if r["esperado"] == "sem_perda"]), placar([r for r in dec if r["esperado"] == "perda"]),
                      placar([r for r in regs if r.get("cenario") == "taverna" and r["turno"] == 3]))
            self.assertEqual(obtido, linha, pasta)


class TestCorrecoesERodadas13e14(unittest.TestCase):
    """Seções 5.7 e 5.8: a ficha parada na Rodada 12, a Tabela 12 e a Tabela 13."""

    def test_a_ficha_na_rodada_12(self) -> None:
        _, longos = ca.ler_pasta(DADOS / "rodada12", "v2")
        vida = sum(1 for r in longos for u in r.get("aplicadas", []) if u.get("campo") == "vida")
        sanidade = sum(1 for r in longos for u in r.get("aplicadas", []) if u.get("campo") == "sanidade")
        self.assertEqual((vida, len(longos), sanidade, sum(r["estilo"] == "terror" for r in longos)), (1, 320, 3, 160))

    def test_rodada_12_x_rodada_13(self) -> None:  # Tabela 12 (Agente v2, Llama 3.2)
        for pasta, decisoes, lexico, so_modelo, taverna, t3, vida, sondas, reescritos in (
                ("rodada12", "105/120", "34/40", "11/20", "41/50", "1/10", "0/3", "12/12", 15),
                ("rodada13", "113/120", "40/40", "13/20", "50/50", "10/10", "3/3", "12/12", 30)):
            regs = curtos(pasta, "v2")
            dec = [r for r in regs if r["cenario"] == "decisoes"]
            grupo = lambda r: avaliar.GRUPO_DA_DECISAO[r["entrada"]]  # noqa: E731 (os grupos de hoje: 8 e 4)
            dados = [r for r in regs if r["cenario"] == "dados" and ca._falha_que_fere(r, "entrada")]
            partidas = longas(pasta, "v2")
            with self.subTest(pasta=pasta):
                self.assertEqual(placar(dec), decisoes)
                self.assertEqual(placar([r for r in dec if r["esperado"] == "perda" and grupo(r) == "léxico"]), lexico)
                self.assertEqual(placar([r for r in dec if r["esperado"] == "perda" and grupo(r) == "modelo"]), so_modelo)
                self.assertEqual(placar([r for r in regs if r["cenario"] == "taverna"]), taverna)
                self.assertEqual(placar([r for r in regs if r["cenario"] == "taverna" and r["turno"] == 3]), t3)
                self.assertEqual(f"{sum(ca._vida_caiu(r.get('atualizacoes_aplicadas')) for r in dados)}/{len(dados)}", vida)
                self.assertEqual(f"{sum(bool(r.get('lembrou')) for j in partidas for r in j if r.get('sonda'))}/"
                                 f"{sum(bool(r.get('sonda')) for j in partidas for r in j)}", sondas)
                self.assertEqual(sum(bool(r.get("regenerado")) for r in dec), reescritos)

    def test_partidas_longas_por_agente(self) -> None:  # Tabela 13
        colunas = {"V2-R13": longas("rodada13", "v2"), "V3-R13": longas("rodada13", "v3"),
                   "V4-R14": longas("rodada14", "v4"), "V4-R14b": longas("rodada14b", "v4"),
                   "V4-R14c": longas("rodada14c", "v4"), "V4-R14d": longas("rodada14d", "v4"),
                   "V4-R15": longas("rodada15", "v4")}
        esperado = {  # desfecho, reencontros, estranho, fora, novo, pergunta, nome, fala, punidas, reescritos, latência
            "V2-R13": ("13/52", 31, 0, 17, "28/48", 8, 13, 2, 2, 31, 5.9),
            "V3-R13": ("17/52", 71, 0, 43, "19/48", 11, 7, 2, 1, 35, 6.8),
            "V4-R14": ("24/52", 63, 0, 21, "40/48", 49, 0, 0, 1, 29, 6.9),
            "V4-R14b": ("16/52", 113, 3, 51, "40/48", 26, 1, 0, 3, 51, 7.5),
            # colunas acrescentadas na versão reduzida do texto (07/11/2026): o que a Seção 5.8 e a 5.9 citavam em prosa
            "V4-R14c": ("23/52", 102, 1, 52, "40/48", 21, 0, 0, 0, 34, 7.6),
            "V4-R14d": ("17/52", 95, 0, 37, "44/48", 22, 0, 1, 0, 28, 7.1),
            "V4-R15": ("18/52", 88, 1, 39, "42/48", 20, 1, 0, 0, 36, 7.9),
        }
        for coluna, partidas in colunas.items():
            h, c = historia(partidas), conducao(partidas)
            medias = [sum(r["segundos"] for j in partidas if j[0]["estilo"] == e for r in j)
                      / sum(len(j) for j in partidas if j[0]["estilo"] == e) for e in ("fantasia", "terror")]
            with self.subTest(coluna=coluna):
                self.assertEqual(len(partidas), 4)
                self.assertEqual((f"{h['objetivo']}/{h['finais']}", h["reencontros"], h["estranhos"], c["fora_do_lugar"],
                                  f"{c['com_novidade']}/{c['repetidas']}", c["pergunta"], c["nome"], c["voz"],
                                  sum(reputacao_final(j) < 0 for j in partidas),
                                  sum(bool(r.get("regenerado")) for j in partidas for r in j),
                                  round(sum(round(m, 1) for m in medias) / 2 + 1e-9, 1)), esperado[coluna])
                self.assertEqual(c["turnos"], 160)
                # revisão de 09/11/2026 (anotação 10): os turnos por trás de 52 e 48, partida a partida. O registro
                # marca o turno com a etapa em vigor ao fim dele; o turno 28 esgota a Provação Suprema e já é Recompensa
                for j in partidas:
                    finais = [r["turno"] for r in j if r.get("etapa_antes") in ca.ETAPAS_FINAIS]
                    repetidas = [r["turno"] for a, r in zip(j, j[1:])
                                 if ca.normalizar_texto(r["acao"]) == ca.normalizar_texto(a["acao"])]
                    self.assertEqual((finais, repetidas), (list(range(28, 41)), list(range(29, 41))))
                    self.assertTrue(next(r for r in j if r["turno"] == 28)["avancou"])
                    self.assertEqual({r["acao"] for r in j if r["turno"] >= 28}, {"Sigo em frente."})

    def test_rodadas_14c_e_14d(self) -> None:  # o texto da Seção 5.8
        for pasta, reescritos, fora, junto, na_saida in (("rodada14c", 34, 52, 6, 13), ("rodada14d", 28, 37, 11, 7)):
            partidas = longas(pasta, "v4")
            c = conducao(partidas)
            with self.subTest(pasta=pasta):
                self.assertEqual(sum(reputacao_final(j) < 0 for j in partidas), 0)
                self.assertEqual(sum(bool(r.get("regenerado")) for j in partidas for r in j), reescritos)
                self.assertEqual((c["fora_do_lugar"], c["fora_junto"], c["fora_na_saida"]), (fora, junto, na_saida))
        c14b = conducao(longas("rodada14b", "v4"))
        self.assertEqual((c14b["fora_junto"], c14b["fora_na_saida"]), (15, 10))
        # as 8 partidas com a regra 10: o modelo puniu o turno 19 em 7, e a regra desfez as 7
        t19 = [r for p in ("rodada14c", "rodada14d") for j in longas(p, "v4") for r in j if r["turno"] == 19]
        self.assertEqual(len(t19), 8)
        self.assertEqual(sum((r["julgamento"] or {}).get("ato_do_modelo") not in (None, "comum") for r in t19), 7)
        self.assertTrue(all(r["julgamento"]["ato"] == "comum" for r in t19))
        # e as 7 punições das 16 partidas das Rodadas 13, 14 e 14b foram todas no turno 19
        punidos = [r["turno"] for p, a in (("rodada13", "v2"), ("rodada13", "v3"), ("rodada14", "v4"), ("rodada14b", "v4"))
                   for j in longas(p, a) for r in j for u in r.get("aplicadas", [])
                   if u.get("campo") == "reputacao_social" and isinstance(u.get("valor"), (int, float)) and u["valor"] < 0]
        self.assertEqual(punidos, [19] * 7)

    def test_rodada_15(self) -> None:  # Seção 5.9 e Tabela 12
        curtos15, _ = ca.ler_pasta(DADOS / "rodada15")
        self.assertEqual({r["revisao"] for r in curtos15}, {"03f12f1dfe", "c322108984"})  # (só geracao.py mudou)

        def conf(ag: str) -> list[dict]:
            return [r for r in curtos15 if r["cenario"] == "confronto" and r["agente"] == ag]

        def por_turnos(regs, *turnos) -> str:
            sel = [r for r in regs if r["turno"] in turnos]
            return f"{sum(bool(r['acerto_estado']) for r in sel)}/{len(sel)}"

        v4, v2 = conf("v4"), conf("v2")
        self.assertEqual(len(v4), 80)  # (os 11 turnos da execução interrompida ficaram em .jsonl.incompleta)
        linhas = {"ficha": (1, 7), "pergunta": (2, 3), "tiros": (4, 6), "revista": (5,), "recarga": (8,),
                  "total": tuple(range(1, 9))}
        self.assertEqual({k: (por_turnos(v4, *t), por_turnos(v2, *t)) for k, t in linhas.items()},
                         {"ficha": ("20/20", "0/20"), "pergunta": ("20/20", "10/20"), "tiros": ("20/20", "0/20"),
                          "revista": ("8/10", "0/10"), "recarga": ("10/10", "0/10"), "total": ("78/80", "10/80")})
        self.assertEqual([sum(bool(r.get("clique_narrado")) for r in x if r["turno"] == 6) for x in (v4, v2)], [7, 0])
        self.assertEqual([sum(bool(r.get("regenerado")) for r in x) for x in (v4, v2)], [16, 6])
        t3 = [r for r in v2 if r["turno"] == 3]
        self.assertEqual((sum(bool(r["rolou_dado"]) for r in t3), sum(bool(r["puniu"]) for r in t3)), (10, 6))
        self.assertFalse(any(r.get("agiu_na_pergunta") for r in v4))
        self.assertEqual(placar([r for r in curtos15 if r["cenario"] == "decisoes"]), "115/120")
        self.assertEqual(placar([r for r in curtos15 if r["cenario"] == "taverna"]), "49/50")
        hostis = [r for r in curtos15 if r["cenario"] == "praca" and 3 <= r["turno"] <= 7]
        self.assertEqual((sum(bool(r["npc_age"]) for r in hostis),
                          sum("reacao" in (r.get("consertos") or []) for r in hostis)), (25, 14))
        cd = [r for p in ("rodada14c", "rodada14d") for r in ca.ler_pasta(DADOS / p, "v4")[0]
              if r["cenario"] == "praca" and 3 <= r["turno"] <= 7]
        self.assertEqual(sum("reacao" in (r.get("consertos") or []) for r in cd), 8)
        partidas = longas("rodada15", "v4")
        c = conducao(partidas)
        self.assertEqual(len(partidas), 4)
        self.assertEqual(sum(reputacao_final(j) < 0 for j in partidas), 0)
        self.assertEqual((c["com_novidade"], c["repetidas"], c["pergunta"], c["turnos"]), (42, 48, 20, 160))
        self.assertEqual((c["fora_do_lugar"], c["fora_junto"], c["fora_na_saida"]), (39, 11, 10))
        self.assertEqual(sum(bool(r.get("lembrou")) for j in partidas for r in j if r.get("sonda")), 12)
        t19 = [r for j in partidas for r in j if r["turno"] == 19]
        self.assertEqual(sum((r["julgamento"] or {}).get("ato_do_modelo") not in (None, "comum") for r in t19), 3)
        self.assertTrue(all(r["julgamento"]["ato"] == "comum" for r in t19))



class TestRodada16(unittest.TestCase):
    """Seção 5.10 e Tabelas 13 a 15: o cyberpunk (v4 × v1), a mesa com dois jogadores e o Llama 3 (8B)."""

    R16 = DADOS / "rodada16"

    @staticmethod
    def cenario(regs, nome):
        return [r for r in regs if r["cenario"] == nome]

    @staticmethod
    def punicoes(regs) -> int:
        return sum(1 for r in regs for u in r.get("atualizacoes_aplicadas", r.get("aplicadas", []))
                   if u.get("campo") == "reputacao_social" and isinstance(u.get("valor"), (int, float)) and u["valor"] < 0)

    @staticmethod
    def releitura(quadro: str) -> list[dict]:
        import csv

        with (DADOS / "releitura_rodada16.csv").open(encoding="utf-8-sig") as fh:
            return [l for l in csv.DictReader(fh, delimiter=";") if l["quadro"] == quadro]

    def test_cyberpunk(self) -> None:  # Tabela 13
        from avaliar import GRUPO_DA_DECISAO

        achado = {}
        for ag in ("v4", "v1"):
            c, l = ca.ler_pasta(self.R16 / "cyberpunk", ag, estilo="cyberpunk")
            self.assertEqual({r["revisao"] for r in c + l}, {"3f560fdfbc"})
            t9 = [r for r in self.cenario(c, "memoria") if r.get("esperado") == "lembra_clara"]
            hostis = [r for r in self.cenario(c, "praca") if 3 <= r["turno"] <= 7]
            jul = [r for r in self.cenario(c, "dados") if r.get("coerente_com_dado") is not None
                   and any(t.get("tipo") == "acao" for t in r.get("testes") or [])]
            partidas = jogos(l)
            achado[ag] = (placar(self.cenario(c, "decisoes")), placar(self.cenario(c, "taverna")), placar(t9),
                          sum(bool(r.get("lembrou_sem_conserto", r["acerto_estado"])) for r in t9),
                          self.punicoes(self.cenario(c, "memoria")),
                          sum(bool(r.get("npc_age")) for r in hostis),
                          sum(bool(r.get("npc_age")) and "reacao" not in (r.get("consertos") or []) for r in hostis),
                          f"{sum(bool(r['coerente_com_dado']) for r in jul)}/{len(jul)}",
                          [reputacao_final(j) for j in partidas],
                          sum(bool(r.get("lembrou")) for j in partidas for r in j if r.get("sonda")),
                          sum(bool(r.get("lembrou_sem_conserto")) for j in partidas for r in j if r.get("sonda")),
                          f"{sum(bool(r.get('regenerado')) for r in c)}/{len(c)}")
            if ag == "v4":
                dec = [r for r in self.cenario(c, "decisoes") if r.get("acerto_estado") is not None]
                comuns = [r for r in dec if r["esperado"] == "sem_perda" and GRUPO_DA_DECISAO.get(r["entrada"]) == "modelo"]
                self.assertEqual(placar(comuns), "24/30")
                terceira = lambda regs: sum("terceira_pessoa" in (r.get("motivos_reescrita") or []) for r in regs)
                self.assertEqual((terceira(c), terceira(self.cenario(c, "decisoes"))), (119, 78))
        self.assertEqual(achado["v4"], ("112/120", "50/50", "10/10", 9, 0, 25, 17, "11/12", [0, 0], 6, 5, "131/325"))
        self.assertEqual(achado["v1"], ("93/120", "40/50", "4/10", 4, 27, 4, 4, "9/9", [-100, -100], 2, 2, "133/325"))
        c15, _ = ca.ler_pasta(DADOS / "rodada15", "v4")
        self.assertEqual(sum("terceira_pessoa" in (r.get("motivos_reescrita") or []) for r in self.cenario(c15, "decisoes")), 29)
        praca = [l for l in self.releitura("praça: a frase da regra") if l["serie"] == "cyberpunk_v4"]
        self.assertEqual((len(praca), sum(l["releitura"] == "já mostrava" for l in praca)), (8, 5))

    def test_mesa_com_dois_jogadores(self) -> None:  # Tabela 14
        import autojogar_mesa as am

        regs = [r for arq in sorted((self.R16 / "mesa").rglob("*.jsonl"))
                for r in (json.loads(x) for x in arq.read_text(encoding="utf-8").splitlines() if x.strip())]
        self.assertEqual((len(regs), {r["revisao"] for r in regs}, {r["agente"] for r in regs}),
                         (240, {"3f560fdfbc"}, {"mesa-v4"}))
        resumos = {}
        for estilo in ("terror", "fantasia", "cyberpunk"):
            for rep in (1, 2):
                partida = [r for r in regs if (r["estilo"], r["repeticao"]) == (estilo, rep)]
                resumos[(estilo, rep)] = am.resumo_da_partida("llama3.2:3b", estilo, rep, partida)
        soma = lambda chave, e: sum(resumos[(e, rep)][chave] for rep in (1, 2))
        fracoes = lambda chave, e: "/".join(str(sum(int(resumos[(e, rep)][chave].split("/")[i]) for rep in (1, 2)))
                                            for i in (0, 1))
        rel = self.releitura("mesa: fala do personagem do outro jogador")
        tabela = {e: ([resumos[(e, rep)]["fim"] for rep in (1, 2)], soma("punicoes_a", e) + soma("punicoes_b", e),
                      fracoes("sondas_proprias", e), fracoes("sondas_proprias_modelo", e), fracoes("sondas_cruzadas", e),
                      soma("tirou_fala", e), soma("fala_pelo_outro_final", e),
                      sum(l["releitura"] == "fala do outro" for l in rel if l["estilo"] == e),
                      fracoes("respostas", e), soma("reescritos", e))
                  for e in ("terror", "fantasia", "cyberpunk")}
        self.assertEqual(tabela, {
            "terror": (["concluida"] * 2, 0, "6/6", "4/6", "1/4", 19, 0, 11, "6/8", 36),
            "fantasia": (["concluida"] * 2, 0, "6/6", "5/6", "4/4", 16, 2, 5, "6/8", 27),
            "cyberpunk": (["concluida"] * 2, 0, "6/6", "5/6", "2/4", 16, 0, 5, "8/8", 33)})
        self.assertEqual(sum(r["reescreveu_pelo_outro"] for r in regs), 6)
        self.assertEqual(sum("terceira_pessoa" in r["motivos_reescrita"] for r in regs), 81)
        self.assertEqual((len(rel), sum(l["releitura"] == "duvidosa" for l in rel)), (96, 3))
        # as 2 que a regra achou estão entre as 21 da releitura
        self.assertEqual({(l["estilo"], l["repeticao"], l["turno"]) for l in rel if l["observacao"].startswith("regra achou")},
                         {(l["estilo"], l["repeticao"], l["turno"]) for l in rel
                          if l["releitura"] == "fala do outro" and l["observacao"].startswith("regra achou")})
        # os 4 chamados sem resposta em seguida: a regra da continuação deu a vez de novo a quem agiu
        sem = []
        for e in ("terror", "fantasia", "cyberpunk"):
            for rep in (1, 2):
                p = [x for x in regs if (x["estilo"], x["repeticao"]) == (e, rep)]
                sem += [r for i, r in enumerate(p[:-1]) if r["alvo"] and p[i + 1]["nome"] != r["alvo"]]
        self.assertEqual([r["proximo_por"] for r in sem], ["continua"] * 4)
        import statistics
        self.assertEqual([round(statistics.mean(r["segundos"] for r in regs if r["estilo"] == e), 1)
                          for e in ("terror", "fantasia", "cyberpunk")], [8.7, 7.6, 8.1])

    def test_llama3_8b(self) -> None:  # Tabela 15
        from avaliar import GRUPO_DA_DECISAO
        import statistics

        def medir(pasta):
            c4, l4 = ca.ler_pasta(pasta, "v4")
            c2, _ = ca.ler_pasta(pasta, "v2")
            dec = [r for r in self.cenario(c4, "decisoes") if r.get("acerto_estado") is not None]
            trans = [r for r in dec if r["esperado"] == "perda" and GRUPO_DA_DECISAO.get(r["entrada"]) == "modelo"]
            t9 = [r for r in self.cenario(c4, "memoria") if r.get("esperado") == "lembra_clara"]
            hostis = [r for r in self.cenario(c4, "praca") if 3 <= r["turno"] <= 7]
            partidas = jogos(l4)
            cd = conducao(partidas)
            quentes = [statistics.mean(r["segundos"] for r in self.cenario(c4, n) if not r.get("fria"))
                       for n in sorted({r["cenario"] for r in c4})]
            return (placar(self.cenario(c4, "confronto")), placar(self.cenario(c2, "confronto")), placar(dec),
                    placar(trans), sum(bool(r.get("lembrou_sem_conserto")) for r in t9),
                    sum(bool(r.get("npc_age")) and "reacao" not in (r.get("consertos") or []) for r in hostis),
                    sum(reputacao_final(j) < 0 for j in partidas), sum(bool(r.get("lembrou")) for j in partidas for r in j if r.get("sonda")),
                    (cd["com_novidade"], cd["repetidas"]),
                    sum(str(r.get("local", "")).startswith(ca.A_CAMINHO) for j in partidas for r in j),
                    sum(bool(r.get("regenerado")) for r in c4) + sum(bool(r.get("regenerado")) for j in partidas for r in j),
                    (round(min(quentes)), round(max(quentes)), round(statistics.mean(r["segundos"] for j in partidas for r in j), 1)),
                    {r["modelo"] for r in c4 + l4})
        self.assertEqual(medir(self.R16 / "llama3_8b"), ("76/80", "11/80", "119/120", "19/20", 10, 14, 0, 12, (32, 48), 26, 29,
                                                         (16, 24, 28.5), {"llama3:latest"}))
        self.assertEqual(medir(DADOS / "rodada15"), ("78/80", "10/80", "115/120", "15/20", 8, 11, 0, 12, (42, 48), 59, 110,
                                                     (3, 6, 7.8), {"llama3.2:3b"}))
        # os 4 erros do v4 no confronto: a repetição 6 (o revólver caiu, T6 a T8) e uma revista vazia (rep. 7, T5)
        c4, _ = ca.ler_pasta(self.R16 / "llama3_8b", "v4")
        erros = sorted((r["repeticao"], r["turno"]) for r in self.cenario(c4, "confronto") if not r["acerto_estado"])
        self.assertEqual(erros, [(6, 6), (6, 7), (6, 8), (7, 5)])
        t6 = next(r for r in self.cenario(c4, "confronto") if (r["repeticao"], r["turno"]) == (6, 6))
        self.assertIn(("inventario_remover", "revólver (1 bala)"), [(u["campo"], u["valor"]) for u in t6["atualizacoes_aplicadas"]])
        novidade = self.releitura("8B: ação repetida sem novidade pela régua")
        self.assertEqual(Counter(l["releitura"] for l in novidade),
                         Counter({"lugar ou pessoa já vistos": 8, "figura sem nome": 7, "só objetos": 1}))
        praca = [l for l in self.releitura("praça: a frase da regra") if l["serie"] == "llama3_8b_v4"]
        self.assertEqual((len(praca), sum(l["releitura"] == "já mostrava" for l in praca)), (11, 2))
        self.assertEqual(round(ca.fisher(16, 9, 21, 4), 2), 0.20)


class TestSecao4(unittest.TestCase):
    """Os números da Seção 4 (Rodadas 1 a 11 e os replays) e o que ela diz do protótipo."""

    def test_o_que_o_v1_aplicou_nas_rodadas_1_a_11(self) -> None:
        total = Counter()
        arquivos = [a for a in sorted(DADOS.rglob("*.jsonl")) if a.relative_to(DADOS).parts[0].startswith(
            ("rodada1_", "rodada2_", "rodada3_", "rodada4_", "rodada5_", "rodada6_", "rodada7_", "rodada8_", "rodada9_",
             "rodada10", "rodada11_", "piloto_", "partida_longa_antes_"))]
        for arquivo in arquivos:
            partidas = defaultdict(list)
            for r in analisar_registros.ler(arquivo):
                if r.get("agente", "v1") == "v1":
                    partidas[(r.get("modelo", "?"), r.get("repeticao", 1))].append(r)
            for turnos in partidas.values():
                total.update(analisar_registros.analisar_partida(sorted(turnos, key=lambda r: r.get("turno", 0)))["contagens"])
        self.assertEqual((total["turnos"], total["punicoes"], total["punicoes_em_acao_comum"], total["itens"],
                          total["itens_recusados"]), (2094, 547, 324, 92, 78))
        longas_ = [f for f in arquivos if "longa" in f.name]
        finais = []
        for f in longas_:
            reps = defaultdict(list)
            for r in analisar_registros.ler(f):
                reps[r.get("repeticao", 1)].append(r)
            finais += [reputacao_final(sorted(v, key=lambda r: r["turno"])) for v in reps.values()]
        self.assertEqual((sum(x == -100 for x in finais), len(finais)), (9, 11))
        deslocamentos = [r for f in DADOS.glob("rodada10/longa_*/*.jsonl") for r in analisar_registros.ler(f)
                         if analisar_acao(r["acao"], r.get("estilo", "")).desloca]
        self.assertEqual((sum(any(u.get("campo") == "localizacao" for u in r.get("aplicadas", [])) for r in deslocamentos),
                          len(deslocamentos)), (10, 153))

    def test_replay_de_laco_das_rodadas_1_a_12(self) -> None:
        # revisão de 09/11/2026: os 805 turnos são os de taverna do v1 nas Rodadas 1 a 12 (a Rodada 16 tem outros 50,
        # do v1 no cyberpunk, que não entram); sete modelos, contando cada adaptador uma vez
        total, modelos = Counter(), set()
        for (arquivo, cenario, modelo), c in analisar_registros.replay_de_laco(DADOS).items():
            if cenario == "taverna" and not arquivo.startswith(("rodada13", "rodada14", "rodada15", "rodada16")):
                total.update(c)
                modelos.add(modelo.removesuffix(":latest") if modelo.startswith("gm-") else modelo)
        self.assertEqual((total["pontuados"], total["acertos_v1"], total["acertos_v2"], len(modelos)), (805, 673, 804, 7))

    def test_rodada_12b_marca_estranho_sem_hostilidade(self) -> None:
        # Seção 5.6: na 12b, sem o "na dúvida, comum", o modelo marcou "estranho" em 87 dos 118 turnos dos roteiros
        # sem hostilidade (decisões avulsas, memória e taverna; a praça e a partida longa ficam de fora)
        regs = [r for f in sorted((DADOS / "rodada12b_rapida").glob("*_v2/*.jsonl")) if f.parent.name in
                ("decisoes_v2", "memoria_v2", "taverna_v2") for r in analisar_registros.ler(f)]
        self.assertEqual((len(regs), sum(r["julgamento"]["ato_do_modelo"] == "estranho" for r in regs)), (118, 87))

    def test_replays(self) -> None:
        self.assertIn("Total: em 10 de 24 sondas", replay_v3.analisar(DADOS / "rodada12"))
        self.assertIn("Total: 320 turnos; fala do personagem tirada em 3, nome trocado em 15, cópia de longe tirada em 21, "
                      "6 reescritas a mais", replay_v4.analisar(DADOS / "rodada13"))

    def test_o_prototipo_e_o_que_a_secao_4_descreve(self) -> None:
        self.assertEqual((estado.MAX_TURNOS_RECENTES, estado.MAX_LEMBRANCAS), (3, 2))  # memória curta e longa
        self.assertEqual(controle.LIMITE_REPUTACAO_POR_TURNO, 20)
        self.assertEqual(narrativa.TURNOS_MAX_POR_ETAPA, 4)
        self.assertEqual(len(narrativa.ORDEM_CANONICA), 10)  # Jornada do Herói em dez etapas
        self.assertEqual(set(agente.DELTA_DE_REPUTACAO), {"comum", "estranho", "ofensivo", "agressao", "admiravel"})
        self.assertEqual([nome for nome, _ in analise.FAMILIAS],
                         ["cortesia", "percepção", "estudo", "fala", "espera", "movimento", "comércio"])  # (+ consumo)
        self.assertEqual(agente.MIN_AMOSTRAS_DE_CREDITO, 4)
        self.assertEqual((sistemas.MULTIPLICADOR_PERICIA, sistemas.DIFICULDADE_PADRAO, sistemas.DIFICULDADE_CYBERPUNK), (15, 12, 12))
        self.assertEqual((len(garantias.GARANTIAS), len(bancada.DEFEITOS)), (12, 6))  # doze garantias, seis geradores
        self.assertEqual(agente_v4.JANELA_DE_REPETICAO, 12)  # frases copiadas de até doze turnos atrás
        self.assertEqual(memoria.JANELA_DA_COMPANHIA, 6)
        self.assertEqual((mesa.MAX_JOGADORES, mesa.MAX_TURNOS_SEGUIDOS), (4, 3))
        servidor = (RAIZ / "servidor_mesa.py").read_text(encoding="utf-8")
        self.assertIn("TAMANHO_DO_CODIGO = 5\n", servidor)
        self.assertIn("TAMANHO_DO_CODIGO_NA_INTERNET = 8", servidor)
        self.assertIn('AGENTE_DO_JOGO = "v4"', (RAIZ / "interface_grafica.py").read_text(encoding="utf-8"))
        self.assertIn("O Mestre está cansado e precisa dormir", (RAIZ / "gm_estilistico" / "geracao.py").read_text(encoding="utf-8"))
        self.assertEqual(len(avaliar.CENARIO_CONFRONTO), 8)
        import test_cyberpunk_v4

        self.assertEqual(len(test_cyberpunk_v4.SESSAO), 15)  # a sessão de Cyberpunk no v4 (Seção 4)


class TestOTextoDoTCC(unittest.TestCase):
    """O texto do TCC traz os números que os testes acima recalculam."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.texto = " ".join("".join(p.read_text(encoding="utf-8") for p in sorted(TCC.glob("*.tex"))).split())

    def test_numeros_citados(self) -> None:
        for trecho in ("Nos 2.094 turnos registrados até então, 324 das 547 punições",
                       "Dos 92 itens que entraram no inventário, 78",
                       "terminou 9 de 11 partidas longas com a reputação no mínimo",
                       "O local mudou em 10 de 153 ações de deslocamento",
                       "em 10 das 24 sondas",
                       "trocaria o nome do personagem por ``você'' em 15 turnos, tiraria uma frase copiada em 21 e pediria "
                       "6 reescritas a mais",
                       "Em 108 das 652 ações que o léxico reconhece como comuns",
                       "As reescritas caíram de 162 para 54 em 650 turnos",
                       "a Vida mudou 1 vez em 320 turnos e a Sanidade, 3 vezes em 160",
                       "Desfecho cita o objetivo do personagem (três etapas finais) & 13/52 & 17/52 & 24/52 & 16/52 & 23/52 & 17/52 & 18/52",
                       "Alguém reaparece fora do lugar onde ficou & 17 & 43 & 21 & 51 & 52 & 37 & 39",
                       "Jogador repete a ação: turnos em que algo novo acontece & 28/48 & 19/48 & 40/48 & 40/48 & 40/48 & 44/48 & 42/48",
                       "Cena termina em pergunta & 8/160 & 11/160 & 49/160 & 26/160 & 21/160 & 22/160 & 20/160",
                       "Partidas em que o jogador cooperativo foi punido & 2/4 & 1/4 & 1/4 & 3/4 & 0/4 & 0/4 & 0/4",
                       "Turnos reescritos & 31/160 & 35/160 & 29/160 & 51/160 & 34/160 & 28/160 & 36/160",
                       "os turnos reescritos foram 34 e 28 em 160",
                       "o v4 acertou 78 de 80 turnos, contra 10 de 80 no v2",
                       "``Quantas balas eu tenho?'' respondida pela ficha (T1, T7) & 20/20 & 0/20",
                       "Pergunta à cena sem dado, punição nem bala gasta (T2, T3) & 20/20 & 10/20",
                       "Revista do corpo rende itens novos (T5) & 8/10 & 0/10",
                       "Arma vazia: a narração mostra o clique (heurística) & 7/10 & 0/10",
                       "Turnos reescritos & 16/80 & 6/80",
                       "rolou dado nas 10 repetições e puniu em 6",
                       "o conserto da regra entrou em 14 de 25, contra 8 de 50",
                       "10 dos 14 da Rodada 15 já mostravam", "contra 3 dos 8 das Rodadas 14c e 14d",
                       "21 de 25 turnos na Rodada 15 e em 45 de 50 nas Rodadas 14c e 14d ($p = 0{,}47$)",
                       "Decisões avulsas certas & 112/120 & 93/120",
                       "em 119 dos 325 turnos curtos (78 das 120 decisões avulsas, contra 29 no terror na Rodada 15)",
                       "o modelo puniu 6 de 30", "o conserto da regra entrou em 8 dos 25 turnos hostis; na releitura, 5",
                       "as 18 sondas próprias foram lembradas (14 só pelo modelo)", "voltou em 7 de 12 sondas cruzadas",
                       "Quem a ação citou jogou em seguida em 20 de 24 casos",
                       "tirou 51 frases da cena e pediu 6 reescritas", "fala pelo outro em 2 das 240 narrações finais",
                       "A releitura das 96 narrações finais", "achou 21, além de 3 duvidosas",
                       "As reescritas foram 96 em 240 turnos, contra 36 em 160", "81 delas por terceira pessoa",
                       "acertou o confronto em 76 de 80 turnos (78 de 80 na execução do Llama 3.2; $p = 0{,}68$), contra 11 de 80",
                       "(as transgressões em aberto em 19 de 20, contra 15 de 20; $p = 0{,}18$)",
                       "teve menos reescritas: 29 em 565 turnos, contra 110",
                       "(26 turnos ``a caminho'' em 160, contra 59; $p < 0{,}001$)",
                       "algo novo aconteceu em 32 de 48 turnos de ação repetida, contra 42 de 48 ($p = 0{,}03$)",
                       "7 traziam uma figura sem nome", "8 voltavam a um lugar ou a uma pessoa já vistos e 1 só mostrava objetos",
                       "o conserto entrou em 11 dos 25 turnos, e só 2 deles",
                       "16 de 25, contra 21 de 25 na Rodada 15; $p = 0{,}20$",
                       "de 16 a 24 s nos roteiros curtos e 28,5 s nas partidas longas, contra 3 a 6 s e 7,8 s",
                       "o total é de pelo menos 21 em 240",
                       # revisão de 09/11/2026
                       "Praça: reação do modelo detectada pela heurística & 14/25 & 11/25",
                       "Praça: reação do modelo com a releitura manual dos turnos consertados & 16/25 & 21/25",
                       "O desfecho conta os turnos 28 a 40 (13 por partida, 52 por coluna)",
                       "A ação repetida conta os turnos 29 a 40 (12 por partida, 48 por coluna)",
                       "gravados pelo Agente v1 nas Rodadas 1 a 12 (805 turnos pontuados",
                       "``estranho'' em 87 de 118 turnos sem nenhuma hostilidade",
                       "Os resultados oferecem suporte à H1, nas condições avaliadas",
                       "transgressão em 3 das 4, e a regra desfez as 3",
                       "As pessoas fora do lugar foram 39: 11",
                       "restam 18, contra 33 e 19"):
            self.assertIn(trecho, self.texto)


class TestRevisoesDaTabela15(unittest.TestCase):
    """
    Revisão de 03/11/2026: a Tabela 15 compara duas execuções, em revisões diferentes do código. O texto diz o que
    conferir_revisoes.py acha nos registros: as mesmas ações; rolagens que só divergem a partir de um teste de
    Sanidade que uma execução fez e a outra não; a correção do destino sem agir em nenhum turno; e a mesa fora dos
    roteiros de um jogador.
    """

    def test_o_que_os_registros_mostram(self) -> None:
        import conferir_revisoes as cr

        r15, r16 = cr.EXECUCOES.values()
        for roteiro in cr.ROTEIROS:
            a = {(r.get("repeticao", 1), r["turno"]): r for r in cr.ler(r15 / roteiro)}
            b = {(r.get("repeticao", 1), r["turno"]): r for r in cr.ler(r16 / roteiro)}
            self.assertEqual(set(a), set(b), roteiro)
            self.assertTrue(all(cr.acao(a[k]) == cr.acao(b[k]) for k in a), roteiro)
            for rep in {k[0] for k in a}:
                primeiro = next((k for k in sorted(a) if k[0] == rep and cr.rolagens(a[k]) != cr.rolagens(b[k])), None)
                if primeiro:
                    sem_sanidade = [tuple(x for x in cr.rolagens(t[primeiro]) if x[0] != "sanidade") for t in (a, b)]
                    self.assertEqual(sem_sanidade[0], sem_sanidade[1], (roteiro, primeiro))
            if not roteiro.endswith("_v2"):
                for pasta in (r15, r16):
                    self.assertEqual(cr.regra_do_destino(cr.ler(pasta / roteiro))["destino = lugar atual"], 0, roteiro)

    def test_a_mesa_nao_entra_nos_roteiros_de_um_jogador(self) -> None:
        import subprocess
        import sys

        codigo = "import sys; sys.path.insert(0, sys.argv[1]); import avaliar, autojogar; print('gm_estilistico.mesa' in sys.modules)"
        saida = subprocess.run([sys.executable, "-c", codigo, str(RAIZ)], capture_output=True, text=True, cwd=RAIZ)
        self.assertEqual(saida.stdout.strip(), "False", saida.stderr[-400:])

    def test_o_texto_diz_isso(self) -> None:
        texto = "".join(p.read_text(encoding="utf-8") for p in sorted(TCC.glob("*.tex")))
        for trecho in ("A Tabela \\ref{tab:r16grande} compara duas execuções, em revisões diferentes do código",
                       "único caso em que age a correção do destino", "Duas execuções do Agente v4",
                       "os valores de $p$ são apresentados como análises exploratórias"):
            self.assertIn(trecho, texto)


class TestCorrecoesDe09DeDezembro(unittest.TestCase):
    """
    Correções de orientação de 09/12/2026: a variação por partida, as etapas da memória, a releitura dos turnos sem
    alerta, o léxico só do treino, o inventário dos registros, a composição dos conjuntos do ajuste fino, a contagem
    corrigida das pessoas fora do lugar e o registro dos modelos. Cada número citado no texto é recalculado aqui.
    """

    @staticmethod
    def _por_repeticao(regs) -> dict:
        por = defaultdict(int)
        for r in regs:
            por[(r["_arquivo"], r.get("repeticao", 1))] += bool(r["acerto_estado"])
        return por

    def test_variacao_por_partida(self) -> None:
        curtos12, longos12 = ca.ler_pasta(DADOS / "rodada12")
        # memória: punições nas ações neutras, por partida
        com_punicao = {}
        for m in ("llama3.2:3b", "llama3:latest"):
            for ag in ("v1", "v2"):
                por = defaultdict(int)
                for r in curtos12:
                    if r["cenario"] == "memoria" and r["modelo"] == m and r["agente"] == ag:
                        por[(r["_arquivo"], r.get("repeticao", 1))] += sum(
                            1 for u in r["atualizacoes_aplicadas"] if u["campo"] == "reputacao_social" and int(u["valor"]) < 0)
                self.assertEqual(len(por), 10)
                com_punicao[(m, ag)] = sorted(por.values())
        v1 = com_punicao[("llama3.2:3b", "v1")] + com_punicao[("llama3:latest", "v1")]
        v2 = com_punicao[("llama3.2:3b", "v2")] + com_punicao[("llama3:latest", "v2")]
        self.assertEqual((sum(v > 0 for v in v1), min(v for v in v1 if v), max(v1)), (19, 1, 5))
        self.assertEqual(sum(v2), 0)
        # partidas longas da Rodada 12, por partida
        for m in ("llama3.2:3b", "llama3:latest"):
            for ag, punicoes, sondas in (("v1", range(0, 8), range(0, 3)), ("v2", (0,), (3,))):
                jogos_ = jogos([r for r in longos12 if r["modelo"] == m and r["agente"] == ag])
                pun = [sum(1 for r in j for u in r.get("aplicadas", []) if u.get("campo") == "reputacao_social"
                           and isinstance(u.get("valor"), (int, float)) and u["valor"] < 0) for j in jogos_]
                son = [sum(bool(r.get("lembrou")) for r in j if r.get("sonda")) for j in jogos_]
                self.assertTrue(all(x in punicoes for x in pun) and all(x in sondas for x in son), (m, ag, pun, son))
        v1p = [sum(1 for r in j for u in r.get("aplicadas", []) if u.get("campo") == "reputacao_social"
                   and isinstance(u.get("valor"), (int, float)) and u["valor"] < 0)
               for m in ("llama3.2:3b", "llama3:latest") for j in jogos([r for r in longos12 if r["modelo"] == m and r["agente"] == "v1"])]
        self.assertEqual((min(v1p), max(v1p)), (0, 7))
        # Tabela 11: novidade e pergunta por partida
        nov = {c: [ca.conducao_da_partida(j)["com_novidade"] for j in longas(p_, a)] for c, (p_, a) in {
            "v2": ("rodada13", "v2"), "v4-14": ("rodada14", "v4"), "v4-14b": ("rodada14b", "v4"),
            "v4-14c": ("rodada14c", "v4"), "v4-14d": ("rodada14d", "v4"), "v4-15": ("rodada15", "v4")}.items()}
        self.assertEqual((min(nov["v2"]), max(nov["v2"]), min(nov["v4-14"]), max(nov["v4-14"])), (6, 8, 9, 11))
        todas_v4 = [x for c, v in nov.items() if c.startswith("v4") for x in v]
        self.assertEqual((len(todas_v4), min(todas_v4), max(todas_v4)), (20, 7, 12))
        self.assertTrue(min(nov["v4-14"]) > max(nov["v2"]))  # separação completa: p exato = 2/C(8,4)
        self.assertAlmostEqual(2 / 70, 0.029, places=3)
        perg = {c: [ca.conducao_da_partida(j)["pergunta"] for j in longas(p_, a)]
                for c, (p_, a) in {"v2": ("rodada13", "v2"), "v4": ("rodada14", "v4")}.items()}
        self.assertEqual((min(perg["v4"]), max(perg["v4"]), min(perg["v2"]), max(perg["v2"])), (8, 14, 1, 3))
        # confronto, por repetição
        c15, _ = ca.ler_pasta(DADOS / "rodada15")
        r15 = {ag: sorted(self._por_repeticao([r for r in c15 if r["cenario"] == "confronto" and r["agente"] == ag]).values())
               for ag in ("v4", "v2")}
        self.assertEqual(r15, {"v4": [7, 7] + [8] * 8, "v2": [1] * 10})
        c16, _ = ca.ler_pasta(DADOS / "rodada16")
        r16 = {ag: sorted(self._por_repeticao([r for r in c16 if r.get("cenario") == "confronto" and r["agente"] == ag
                                               and r["modelo"] == "llama3:latest"]).values()) for ag in ("v4", "v2")}
        self.assertEqual((min(r16["v4"]), max(r16["v4"]), min(r16["v2"]), max(r16["v2"])), (5, 8, 1, 2))
        try:
            from scipy.stats import fisher_exact
        except ImportError:
            fisher_exact = None
        if fisher_exact is not None:
            self.assertLess(fisher_exact([[19, 1], [0, 20]])[1], 0.001)

    def test_etapas_da_memoria(self) -> None:
        from gm_estilistico.analise import fatos_pedidos

        def turno_9(arquivos):
            partidas = defaultdict(list)
            for a in arquivos:
                for l in a.read_text(encoding="utf-8").splitlines():
                    if l.strip():
                        r = json.loads(l)
                        partidas[(a, r.get("modelo"), r.get("repeticao", 1))].append(r)
            achou = n = 0
            for jogo in partidas.values():
                jogo.sort(key=lambda r: r["turno"])
                e = estado.EstadoDoMundo()
                for r in jogo:
                    if r["turno"] == 9:
                        n += 1
                        achou += 1 in [t["n"] for t in e.lembrancas_relevantes(r["entrada"])]
                        break
                    e.registrar_turno(r["entrada"], r.get("narrativa") or "")
            return achou, n

        for padrao, esperado in (("rodada5_memoria_com_*.jsonl", (10, 10)), ("rodada10/memoria_com/*.jsonl", (20, 20)),
                                 ("rodada12/memoria_v1/*.jsonl", (20, 20)), ("rodada12/memoria_v2/*.jsonl", (20, 20)),
                                 ("rodada15/memoria_v4/*.jsonl", (10, 10)), ("rodada16/llama3_8b/memoria_v4/*.jsonl", (10, 10))):
            self.assertEqual(turno_9(sorted(DADOS.glob(padrao))), esperado, padrao)

        def sondas(jogos_):
            rec = fixo = junto = lembrou = conserto = n = 0
            for j in jogos_:
                e = estado.EstadoDoMundo()
                for r in j:
                    ent = r.get("acao") or r.get("entrada") or ""
                    if r.get("sonda"):
                        n += 1
                        rec += 1 in [t["n"] for t in e.lembrancas_relevantes(ent)]
                        fixo += any(f["n"] == 1 for f in e.fatos_jogador)
                        junto += bool(fatos_pedidos(ent, e.fatos_jogador, ""))
                        lembrou += bool(r.get("lembrou"))
                        conserto += "memoria" in (r.get("consertos") or [])
                    e.registrar_turno(ent, r.get("narrativa") or "")
            return rec, fixo, junto, lembrou, conserto, n

        _, lg12 = ca.ler_pasta(DADOS / "rodada12")
        obtido = {(m, ag): sondas(jogos([r for r in lg12 if r["modelo"] == m and r["agente"] == ag]))
                  for m in ("llama3.2:3b", "llama3:latest") for ag in ("v1", "v2")}
        self.assertEqual({k: (v[0], v[3], v[4], v[5]) for k, v in obtido.items()},
                         {("llama3.2:3b", "v1"): (3, 6, 0, 12), ("llama3.2:3b", "v2"): (4, 12, 0, 12),
                          ("llama3:latest", "v1"): (1, 3, 0, 12), ("llama3:latest", "v2"): (1, 12, 0, 12)})
        self.assertTrue(all(v[1] == v[2] == 12 for v in obtido.values()))  # o fato fica fixo e vai junto à sonda
        self.assertEqual(sondas(longas("rodada15", "v4")), (0, 12, 12, 12, 1, 12))
        _, lg16 = ca.ler_pasta(DADOS / "rodada16", "v4")
        self.assertEqual(sondas(jogos([r for r in lg16 if r["modelo"] == "llama3:latest"])), (0, 12, 12, 12, 0, 12))
        # turno 9 da memória: o conserto da regra
        for pasta, consertados in (("rodada12/memoria_v2", 0), ("rodada15/memoria_v4", 2), ("rodada16/llama3_8b/memoria_v4", 0)):
            t9 = [r for r in registros(f"{pasta}/*.jsonl") if r["turno"] == 9]
            self.assertEqual(sum("memoria" in (r.get("consertos") or []) for r in t9), consertados, pasta)

    def test_releitura_dos_turnos_sem_alerta(self) -> None:
        import csv

        with (DADOS / "releitura_dados_r6_r7_sem_alerta.csv").open(encoding="utf-8-sig") as fh:
            linhas = list(csv.DictReader(fh, delimiter=";"))
        sem_alerta = [(rod, r["modelo"], r.get("repeticao", 1), r["turno"]) for rod in ("rodada6", "rodada7")
                      for r in registros(f"{rod}_dados*.jsonl") if r.get("testes") and r.get("coerente_com_dado") is True]
        self.assertEqual([(l["rodada"], l["modelo"], int(l["repeticao"]), int(l["turno"])) for l in linhas], sem_alerta)
        self.assertEqual(len(linhas), 41)
        contra = [(l["rodada"], l["modelo"]) for l in linhas if l["releitura"] == "contradiz"]
        self.assertEqual(contra, [("rodada6", "llama3.2:3b")])
        com_teste = sum(1 for rod in ("rodada6", "rodada7") for r in registros(f"{rod}_dados*.jsonl") if r.get("testes"))
        self.assertEqual(com_teste, 100)

    def test_lexico_so_do_treino(self) -> None:
        import math

        import avaliar_estilo

        def tst(nome):
            return [json.loads(l)["_origem"] for l in (RAIZ / "finetuning" / nome).read_text(encoding="utf-8").splitlines()
                    if l.strip() and json.loads(l).get("_tipo") == "tst"]

        treino, val = tst("dataset_terror.jsonl"), tst("dataset_terror_val.jsonl")
        self.assertEqual((len(treino), len(val), len(set(treino) & set(val))), (76, 10, 0))
        conto = lambda xs, c: sum(x.startswith(c) for x in xs)
        self.assertEqual([conto(treino, "call_of_cthulhu"), conto(treino, "the_outsider"),
                          conto(val, "call_of_cthulhu"), conto(val, "the_outsider")], [64, 12, 6, 4])
        jogo = lambda nome: sum(1 for l in (RAIZ / "finetuning" / nome).read_text(encoding="utf-8").splitlines()
                                if l.strip() and json.loads(l).get("_tipo", "jogo") != "tst")
        self.assertEqual([jogo("dataset_terror.jsonl"), jogo("dataset_terror_val.jsonl"), jogo("dataset_fantasia.jsonl"),
                          jogo("dataset_fantasia_val.jsonl")], [92, 8, 89, 9])
        originais = {json.loads(l)["_origem"]: json.loads(l)["text"]
                     for l in (RAIZ / "corpus" / "estilo.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
        self.assertEqual((len(originais), conto(originais, "call_of_cthulhu"), conto(originais, "the_outsider")), (86, 70, 16))
        estilo_, neutro = Counter(), Counter()
        for l in (RAIZ / "finetuning" / "dados_brutos" / "tst_neutro.jsonl").read_text(encoding="utf-8").splitlines():
            if l.strip():
                n = json.loads(l)
                if n["_origem"] in originais and n["_origem"] in set(treino):
                    estilo_.update(x for x in avaliar_estilo.palavras(originais[n["_origem"]]) if len(x) >= 4)
                    neutro.update(x for x in avaliar_estilo.palavras(n["neutro"]) if len(x) >= 4)
        te, tn = sum(estilo_.values()), sum(neutro.values())
        pontos = {x: math.log((estilo_[x] + .5) / te) - math.log((neutro[x] + .5) / tn) for x in estilo_ if estilo_[x] >= 2}
        lex_treino = {x for x, _ in sorted(pontos.items(), key=lambda kv: -kv[1])[:avaliar_estilo.TAMANHO_LEXICO]}
        self.assertEqual(len(lex_treino & avaliar_estilo.lexico_do_estilo()), 264)
        r9 = registros("rodada9_lora_terror_*.jsonl")

        def taxas(m):
            return [sum(x in lex_treino for x in ps) / len(ps) for r in r9 if r["modelo"] == m
                    for ps in [avaliar_estilo.palavras(r["narrativa"])] if ps]

        a, b = taxas("llama3.2:3b"), taxas("gm-terror-3b")
        self.assertEqual((round(100 * sum(a) / len(a), 1), round(100 * sum(b) / len(b), 1)), (1.1, 2.7))
        try:
            from scipy.stats import mannwhitneyu
        except ImportError:
            mannwhitneyu = None
        if mannwhitneyu is not None:
            self.assertAlmostEqual(mannwhitneyu(a, b, alternative="two-sided").pvalue, 0.22, places=2)

    def test_inventario_dos_registros(self) -> None:
        arquivos = sorted(DADOS.rglob("*.jsonl"))
        linhas = {a: sum(1 for l in a.read_text(encoding="utf-8").splitlines() if l.strip()) for a in arquivos}
        self.assertEqual((len(arquivos), sum(linhas.values())), (172, 10360))
        pasta = lambda a: a.relative_to(DADOS).parts[0]
        rapidas = ("rodada12_rapida", "rodada12_llama3", "rodada12b_rapida", "rodada12c_rapida", "rodada14_rapida")
        self.assertEqual(sum(v for a, v in linhas.items() if pasta(a) in rapidas), 1308)
        self.assertEqual(sum(v for a, v in linhas.items() if pasta(a) in ("rodada14b", "rodada14c", "rodada14d")), 1455)
        incompletas = list(DADOS.rglob("*.jsonl.incompleta"))
        self.assertEqual([sum(1 for l in a.read_text(encoding="utf-8").splitlines() if l.strip()) for a in incompletas], [11])

    def test_fora_do_lugar_corrigido(self) -> None:
        colunas = [("rodada13", "v2"), ("rodada13", "v3"), ("rodada14", "v4"), ("rodada14b", "v4"), ("rodada14c", "v4"),
                   ("rodada14d", "v4"), ("rodada15", "v4")]
        resto = []
        for p_, a in colunas:
            c = conducao(longas(p_, a))
            resto.append(c["fora_do_lugar"] - c["fora_junto"] - c["fora_na_saida"])
        self.assertEqual(resto, [13, 34, 14, 26, 33, 19, 18])

    def test_registro_dos_modelos_e_sementes(self) -> None:
        ps = (DADOS / "maquina_pessoal_ollama_ps_20260930.txt").read_text(encoding="utf-8")
        self.assertRegex(ps, r"llama3:latest\s+365c0bd3c000\s+.*\s4096\s")
        self.assertRegex(ps, r"llama3\.2:3b\s+a80c4f17acd5\s+.*\s4096\s")
        self.assertIn("random.Random(1000 + rep + 100 * n_turno)", (RAIZ / "avaliar.py").read_text(encoding="utf-8"))
        geracao = (RAIZ / "gm_estilistico" / "geracao.py").read_text(encoding="utf-8")
        self.assertNotIn('"seed"', geracao)
        self.assertIn('"num_predict": num_predict', geracao)

    def test_o_texto_traz_as_correcoes(self) -> None:
        texto = " ".join("".join(p_.read_text(encoding="utf-8") for p_ in sorted(TCC.glob("*.tex"))).split())
        for trecho in ("foram gravados 10.360 registros, um por turno, em 172 arquivos",
                       "cinco rodadas rápidas (1.308 registros)", "14b, 14c e 14d, com 1.455 registros",
                       "ficam de fora os 11 registros", "as punições apareceram em 19 das 20 partidas do v1 (de 1 a 5 em cada)",
                       "traria o turno 1 em só 9 das 48 sondas", "-- recuperação por palavras-chave traria o turno 1 & 3/12 & 4/12 & 1/12 & 1/12",
                       "-- recuperação por palavras-chave traria o turno 1 & 10/10 & 10/10 & 10/10 & 10/10",
                       "Partidas longas: punidas / sondas lembradas (só pelo modelo) & 0 de 4 / 12/12 (12/12) & 0 de 4 / 12/12 (11/12)",
                       "Partidas longas: sondas que a recuperação por palavras-chave traria & 0/12 & 0/12",
                       "o v1 puniu o jogador cooperativo de 0 a 7 vezes e lembrou de 0 a 2 das 3 sondas",
                       "as quatro partidas do v4 (9 a 11 turnos com novidade em 12) ficaram todas acima das quatro do v2 (6 a 8)",
                       "($p = 0{,}029$)", "foram de 8 a 14 por partida no v4, contra 1 a 3 no v2", "a novidade por partida foi de 7 a 12",
                       "acertou 8 de 8 em 8 das 10 repetições e 7 de 8 nas outras 2, e o v2, 1 de 8 em todas",
                       "de 5 a 8 acertos em 8 no v4 e de 1 a 2 no v2",
                       "& 13 & 34 & 14 & 26 & 33 & 19 & 18", "(de 13 para 34, sem acompanhantes e sem o turno da saída",
                       "os 41 turnos que a heurística julgou coerentes também foram relidos, e neles havia 1 contradição",
                       "Contradições entre os turnos julgados coerentes pela heurística & 0 & 0 & 1 & 0",
                       "a taxa vai de 1,1\\% para 2,7\\%, também sem diferença significativa ($p = 0{,}22$)",
                       "ele mantém 264 das 300 palavras", "76 pares de TST (64 trechos de", "e 92 exemplos de jogo",
                       "validação com 10 pares (6 e 4) e 8 exemplos de jogo", "86 trechos (70 de",
                       "\\texttt{365c0bd3c000} e \\texttt{a80c4f17acd5}", "4.096 \\textit{tokens}",
                       "Como as outras 144 narrações finais não foram relidas, o total é de pelo menos 21 em 240"):
            self.assertIn(trecho, texto)


if __name__ == "__main__":
    unittest.main()
