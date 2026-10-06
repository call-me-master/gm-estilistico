"""
Estilos de história (Terror Cósmico x Espada e Feitiçaria): fichas,
criação, cenários e testes de dados rolados pelo sistema.
"""

from __future__ import annotations

import hashlib
import random
import tempfile
import unittest
from pathlib import Path

from gm_estilistico.cenarios import RESERVA_FANTASIA, EscolhaDeCenario
from gm_estilistico.controle import PROMPT_SISTEMA_FANTASIA, PROMPT_SISTEMA_PADRAO, LoopDeJogo
from gm_estilistico.estado import EstadoDoMundo, FichaPersonagem
from gm_estilistico.geracao import ErroDeBackend
from gm_estilistico.personagem import CUSTO_FANTASIA, REGRAS
from gm_estilistico.sistemas import (
    CLASSES,
    FANTASIA,
    TERROR,
    atributo_da_acao,
    modificador,
    rolar_teste,
    teste_de_sanidade,
)
from test_personagem_cenarios import GeradorJSONFalso
from test_regras_do_mundo import R, GeradorRoteirizado


class DadoViciado(random.Random):
    """rng cujo randint devolve sempre o mesmo valor."""

    def __init__(self, valor: int) -> None:
        super().__init__(0)
        self.valor = valor

    def randint(self, a, b):  # noqa: D401
        return self.valor


def guerreiro() -> FichaPersonagem:
    return REGRAS[FANTASIA].criar("Kael", "", dict(CLASSES["guerreiro"].sugestao),
                                  ["espada longa", "escudo"], classe="guerreiro")


class TestAtributoDaAcao(unittest.TestCase):
    def test_verbos_de_risco(self) -> None:
        self.assertEqual(atributo_da_acao(FANTASIA, "Eu ataco o guarda com a espada"), "forca")
        self.assertEqual(atributo_da_acao(FANTASIA, "Tento convencer o guarda a me deixar passar"), "carisma")
        self.assertEqual(atributo_da_acao(TERROR, "Me escondo atrás do balcão"), "agilidade")
        self.assertEqual(atributo_da_acao(TERROR, "Tento decifrar os símbolos"), "intelecto")

    def test_acoes_sem_risco_nao_rolam(self) -> None:
        for entrada in ("Olá, boa noite.", "Olho para a porta de entrada.", "Pego a espada na mesa.",
                        "Pergunto ao bartender sobre o farol."):
            self.assertIsNone(atributo_da_acao(FANTASIA, entrada), entrada)
            self.assertIsNone(atributo_da_acao(TERROR, entrada), entrada)

    def test_vale_o_primeiro_verbo(self) -> None:
        self.assertEqual(atributo_da_acao(FANTASIA, "Corro até ele e ataco"), "destreza")

    def test_terror_nao_tem_carisma(self) -> None:
        self.assertIsNone(atributo_da_acao(TERROR, "Tento convencer o padre"))


class TestRolagens(unittest.TestCase):
    def test_d20_soma_modificador_e_proficiencia(self) -> None:
        teste = rolar_teste(guerreiro(), "forca", DadoViciado(9))  # FOR 15 (+2) + proficiência 2
        self.assertEqual((teste.bonus, teste.total, teste.sucesso), (4, 13, True))
        teste = rolar_teste(guerreiro(), "inteligencia", DadoViciado(9))  # INT 8 (-1), sem proficiência
        self.assertEqual((teste.bonus, teste.total, teste.sucesso), (-1, 8, False))

    def test_20_e_1_naturais(self) -> None:
        self.assertEqual(rolar_teste(guerreiro(), "inteligencia", DadoViciado(20)).grau, "crítico")
        t = rolar_teste(guerreiro(), "forca", DadoViciado(1))
        self.assertEqual((t.sucesso, t.grau), (False, "desastre"))

    def test_d100_do_terror(self) -> None:
        ficha = FichaPersonagem(forca=4)
        self.assertTrue(rolar_teste(ficha, "forca", DadoViciado(60)).sucesso)  # 4 x 15 = 60%
        self.assertFalse(rolar_teste(ficha, "forca", DadoViciado(61)).sucesso)
        self.assertEqual(rolar_teste(ficha, "forca", DadoViciado(10)).grau, "extremo")

    def test_teste_de_sanidade_reduz_a_perda(self) -> None:
        ficha = FichaPersonagem()  # Sanidade 13 -> 65%
        teste, perda = teste_de_sanidade(ficha, -4, DadoViciado(30))
        self.assertEqual((teste.sucesso, perda), (True, -2))
        teste, perda = teste_de_sanidade(ficha, -4, DadoViciado(90))
        self.assertEqual((teste.sucesso, perda), (False, -4))

    def test_modificador(self) -> None:
        self.assertEqual([modificador(v) for v in (8, 10, 11, 12, 15)], [-1, 0, 0, 1, 2])


class TestFichaFantasia(unittest.TestCase):
    def test_pv_pela_classe_e_constituicao(self) -> None:
        self.assertEqual(guerreiro().vida_max, 12)  # 10 + CON 14 (+2)
        self.assertEqual(guerreiro().sanidade_max, 0)

    def test_sem_sanidade_nao_enlouquece(self) -> None:
        estado = EstadoDoMundo(ficha=guerreiro())
        self.assertEqual(estado.ajustar_sanidade(-5, "horror"), 0)
        self.assertIsNone(estado.fim_de_jogo)
        self.assertNotIn("Sanidade", estado.ficha.resumo())
        self.assertIn("Guerreiro", estado.ficha.resumo())

    def test_salvar_e_carregar(self) -> None:
        estado = EstadoDoMundo(ficha=guerreiro())
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "p.json"
            estado.salvar(caminho)
            ficha = EstadoDoMundo.carregar(caminho).ficha
        self.assertEqual((ficha.sistema, ficha.classe, ficha.atributos["forca"], ficha.vida_max),
                         (FANTASIA, "guerreiro", 15, 12))


class TestCriacao(unittest.TestCase):
    def test_sugestoes_das_classes_custam_27(self) -> None:
        for chave, classe in CLASSES.items():
            self.assertEqual(sum(CUSTO_FANTASIA[v] for v in classe.sugestao.values()), 27, chave)

    def test_problemas(self) -> None:
        regras = REGRAS[FANTASIA]
        attrs = regras.iniciais("mago")
        self.assertIn("escolha uma classe", regras.problemas("X", attrs, ["adaga", "cajado"], ""))
        attrs["forca"] = 9
        self.assertTrue(any("remova" in p for p in regras.problemas("X", attrs, ["adaga", "cajado"], "mago")))
        with self.assertRaises(ValueError):
            regras.criar("X", "", attrs, ["adaga", "cajado"], classe="mago")

    def test_aleatorio_sempre_valido(self) -> None:
        for sistema, regras in REGRAS.items():
            for i in range(30):
                d = regras.aleatorio(random.Random(i))
                self.assertEqual(regras.problemas(d["nome"], d["atributos"], d["itens"], d["classe"]), [], sistema)


class TestLoopComDados(unittest.TestCase):
    def test_acao_arriscada_leva_o_resultado_ao_modelo(self) -> None:
        gerador = GeradorRoteirizado([R("Sua lâmina passa longe.")])
        loop = LoopDeJogo(gerador, EstadoDoMundo(ficha=guerreiro()), rng=DadoViciado(2))
        turno = loop.processar_turno("Eu ataco o bandido")
        self.assertEqual(len(turno.testes), 1)
        self.assertFalse(turno.testes[0]["sucesso"])  # 2 + 4 = 6 < 12
        self.assertIn("Teste de dados", gerador.contextos[0])
        self.assertIn("FALHA", gerador.contextos[0])

    def test_sem_dados_nao_rola(self) -> None:
        gerador = GeradorRoteirizado([R("Nada.")])
        loop = LoopDeJogo(gerador, EstadoDoMundo(), dados=False)
        turno = loop.processar_turno("Eu ataco o bandido")
        self.assertEqual(turno.testes, [])
        self.assertNotIn("Teste de dados", gerador.contextos[0])

    def test_acao_neutra_nao_rola(self) -> None:
        gerador = GeradorRoteirizado([R("Silêncio.")])
        turno = LoopDeJogo(gerador, EstadoDoMundo()).processar_turno("Olho em volta.")
        self.assertEqual(turno.testes, [])

    def test_horror_rola_sanidade(self) -> None:
        gerador = GeradorRoteirizado([R("A coisa sorri.", ("sanidade", "-4"))])
        loop = LoopDeJogo(gerador, EstadoDoMundo(), rng=DadoViciado(5))
        turno = loop.processar_turno("Olho pela janela.")
        self.assertEqual(turno.testes[0]["tipo"], "sanidade")
        self.assertEqual(loop.estado.ficha.sanidade, loop.estado.ficha.sanidade_max - 2)

    def test_fantasia_ignora_sanidade_e_usa_seu_prompt(self) -> None:
        gerador = GeradorRoteirizado([R("O ídolo brilha.", ("sanidade", "-3"), ("vida", "-2"))])
        loop = LoopDeJogo(gerador, EstadoDoMundo(ficha=guerreiro()))
        turno = loop.processar_turno("Olho o ídolo.")
        self.assertEqual([u["campo"] for u in turno.atualizacoes_aplicadas], ["vida"])
        self.assertEqual(loop.prompt_sistema, PROMPT_SISTEMA_FANTASIA)
        self.assertEqual(loop.estado.cenario.titulo, "O Portão da Cidade Afogada")


class TestCrew(unittest.TestCase):
    def _loop(self, *respostas, dado=15):
        return LoopDeJogo(GeradorRoteirizado(list(respostas)), EstadoDoMundo(ficha=guerreiro()), rng=DadoViciado(dado))

    def test_recruta_com_ficha_do_sistema(self) -> None:
        loop = self._loop(R("Bram aceita.", ("recrutar", "Bram:guarda")))
        turno = loop.processar_turno("Tento convencer o guarda a entrar na minha party")
        self.assertTrue(turno.testes[0]["sucesso"])
        bram = loop.estado.crew[0]
        self.assertEqual((bram.nome, bram.classe, bram.vida_max, bram.atributos["forca"]), ("Bram", "guerreiro", 12, 15))
        self.assertIn("Companheiros (crew): Bram (guarda), Guerreiro", loop.estado.resumo_para_prompt())

    def test_teste_falho_nao_recruta(self) -> None:
        loop = self._loop(R("Ele ri.", ("recrutar", "Bram:guarda")), dado=2)
        turno = loop.processar_turno("Tento convencer o guarda a entrar na minha party")
        self.assertEqual(loop.estado.crew, [])
        self.assertIn("teste falhou", turno.recusadas[0]["motivo"])

    def test_sem_convite_nao_recruta(self) -> None:
        loop = self._loop(R("O guarda decide te seguir.", ("recrutar", "Bram:guarda")))
        turno = loop.processar_turno("Pergunto ao guarda onde fica o templo.")
        self.assertEqual(loop.estado.crew, [])
        self.assertTrue(turno.recusadas)

    def test_limite_dano_e_morte_do_companheiro(self) -> None:
        loop = self._loop(R("Bram aceita.", ("recrutar", "Bram:guarda")),
                          R("Uma flecha.", ("companheiro_vida", "Bram:-30")),
                          R("Outra.", ("companheiro_vida", "Bram:-5")),
                          R("E outra.", ("companheiro_vida", "Bram:-5")))
        loop.processar_turno("Convido o guarda para o grupo")
        loop.processar_turno("Olho em volta.")
        self.assertEqual(loop.estado.crew[0].vida, 7)  # no máximo -5 por turno
        loop.processar_turno("Olho em volta.")
        loop.processar_turno("Olho em volta.")
        self.assertEqual(loop.estado.crew, [])
        self.assertTrue(any("Bram morreu" in e.descricao for e in loop.estado.historico_eventos))

    def test_terror_e_salvar(self) -> None:
        loop = LoopDeJogo(GeradorRoteirizado([R("Ela vem.", ("recrutar", "Dra. Ana:médica"))]), EstadoDoMundo(),
                          rng=random.Random(1))
        loop.processar_turno("Peço à médica que venha comigo")
        ana = loop.estado.crew[0]
        self.assertEqual((ana.atributos["intelecto"], sum(ana.atributos.values())), (4, 9))
        self.assertGreater(ana.sanidade_max, 0)
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "p.json"
            loop.estado.salvar(caminho)
            self.assertEqual(EstadoDoMundo.carregar(caminho).crew[0].nome, "Dra. Ana")

    def test_convencer_com_sucesso_nao_pune(self) -> None:
        # caso real: Carisma 13 contra 12, SUCESSO, e reputação -8 "convencido o guarda"
        loop = self._loop(R("O guarda aceita.", ("reputacao_social", "-8")))
        turno = loop.processar_turno("quero rodar persuasão no guarda para convencer ele")
        self.assertEqual(loop.estado.reputacao_social, 0)
        self.assertTrue(turno.recusadas)


class TestPromptsECenarios(unittest.TestCase):
    def test_prompt_de_terror_nao_mudou(self) -> None:
        # versão 4 do prompt (depois da Rodada 10): narração no presente, frases curtas. v3 (Rodadas 8-10): exemplo da reação genérico (o exemplo "piratas" vazava para a taverna).
        # Se este teste falhar, o prompt mudou: registre a nova versão antes de comparar rodadas.
        self.assertEqual(hashlib.sha256(PROMPT_SISTEMA_PADRAO.encode()).hexdigest(),
                         "a4009a1e8981bdb2a45e4fd5620bac77fdf40a9f5155383bab306ac61df779a9")

    def test_prompt_de_fantasia_nao_pede_sanidade(self) -> None:
        self.assertIn("espada e feitiçaria", PROMPT_SISTEMA_FANTASIA)
        self.assertNotIn("'sanidade' negativa", PROMPT_SISTEMA_FANTASIA)

    def test_reserva_de_fantasia(self) -> None:
        escolha = EscolhaDeCenario(GeradorJSONFalso(erro=ErroDeBackend("fora")), random.Random(1), sistema=FANTASIA)
        opcoes = escolha.gerar_opcoes()
        titulos = {c.titulo for c in RESERVA_FANTASIA.values()}
        self.assertTrue(all(c.titulo in titulos for c in opcoes))


if __name__ == "__main__":
    unittest.main()
