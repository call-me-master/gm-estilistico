"""Testes da criação de personagem, dos cenários e dos campos novos do estado (Rodada 2)."""

from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path

from gm_estilistico.cenarios import CENARIO_PADRAO, N_OPCOES, REROLAGENS, EscolhaDeCenario
from gm_estilistico.controle import LIMITE_VIDA_SANIDADE_POR_TURNO, LoopDeJogo
from gm_estilistico.estado import Cenario, EstadoDoMundo, FichaPersonagem
from gm_estilistico.geracao import BackendMock, ErroDeBackend
from gm_estilistico.personagem import (
    ITENS_INICIAIS,
    PONTOS_TOTAIS,
    criar_ficha,
    personagem_aleatorio,
    problemas_da_criacao,
)


class GeradorJSONFalso(BackendMock):
    """Mock que também responde a gerar_json, como um LLM real faria."""

    def __init__(self, resposta=None, erro: Exception | None = None) -> None:
        self.resposta, self.erro, self.prompts = resposta, erro, []

    def gerar_json(self, prompt_sistema, prompt_usuario, esquema, num_predict=700, temperatura=None):
        self.prompts.append(prompt_usuario)
        if self.erro:
            raise self.erro
        return self.resposta


def _cenario_json(n: int, prefixo: str = "C") -> dict:
    return {"cenarios": [{"titulo": f"{prefixo}{i}", "local_inicial": f"local {i}", "resumo": "algo"} for i in range(n)]}


class TestPersonagem(unittest.TestCase):
    def test_criacao_valida_calcula_vida_e_sanidade(self) -> None:
        ficha = criar_ficha("Helena", "médica", {"forca": 2, "agilidade": 3, "intelecto": 4}, ITENS_INICIAIS[:2])
        self.assertEqual((ficha.vida, ficha.vida_max), (12, 12))
        self.assertEqual((ficha.sanidade, ficha.sanidade_max), (14, 14))

    def test_pontos_errados_e_nome_vazio_sao_apontados(self) -> None:
        problemas = problemas_da_criacao("", {"forca": 1, "agilidade": 1, "intelecto": 1}, ITENS_INICIAIS[:2])
        self.assertTrue(any("nome" in p for p in problemas))
        self.assertTrue(any("restante" in p for p in problemas))
        with self.assertRaises(ValueError):
            criar_ficha("X", "", {"forca": 6, "agilidade": 2, "intelecto": 1}, ITENS_INICIAIS[:2])

    def test_personagem_aleatorio_e_sempre_valido(self) -> None:
        rng = random.Random(0)
        for _ in range(50):
            nome, _conceito, atributos, itens = personagem_aleatorio(rng)
            self.assertEqual(problemas_da_criacao(nome, atributos, itens), [])
            self.assertEqual(sum(atributos.values()), PONTOS_TOTAIS)


class TestCenarios(unittest.TestCase):
    def test_tres_opcoes_do_modelo_e_duas_rolagens(self) -> None:
        escolha = EscolhaDeCenario(GeradorJSONFalso(_cenario_json(3)), random.Random(1))
        self.assertEqual(len(escolha.gerar_opcoes()), N_OPCOES)
        self.assertFalse(escolha.usou_reserva)
        for _ in range(REROLAGENS):
            escolha.rolar_de_novo()
        with self.assertRaises(ValueError):
            escolha.rolar_de_novo()

    def test_tipos_de_lugar_nao_se_repetem_entre_rolagens(self) -> None:
        gerador = GeradorJSONFalso(_cenario_json(3))
        escolha = EscolhaDeCenario(gerador, random.Random(2))
        escolha.gerar_opcoes()
        escolha.rolar_de_novo()
        self.assertEqual(len(escolha._tipos_usados), 6)

    def test_modelo_falhando_usa_reserva_sem_repetir(self) -> None:
        escolha = EscolhaDeCenario(GeradorJSONFalso(erro=ErroDeBackend("fora do ar")), random.Random(3))
        opcoes = escolha.gerar_opcoes()
        self.assertTrue(escolha.usou_reserva)
        self.assertEqual(len({c.titulo for c in opcoes}), N_OPCOES)

    def test_resposta_parcial_completa_com_reserva(self) -> None:
        escolha = EscolhaDeCenario(GeradorJSONFalso(_cenario_json(1)), random.Random(4))
        opcoes = escolha.gerar_opcoes()
        self.assertEqual(opcoes[0].titulo, "C0")
        self.assertTrue(escolha.usou_reserva)
        self.assertEqual(len(opcoes), N_OPCOES)


class TestEstadoRodada2(unittest.TestCase):
    def setUp(self) -> None:
        self.loop = LoopDeJogo(BackendMock())

    def test_sem_cenario_usa_a_taverna_padrao(self) -> None:
        self.assertEqual(self.loop.estado.cenario, CENARIO_PADRAO)
        self.assertEqual(self.loop.estado.localizacao_atual, "taverna")

    def test_dano_limitado_por_turno_e_morte(self) -> None:
        aplicadas = self.loop._aplicar_atualizacoes([{"campo": "vida", "valor": "-100", "motivo": "queda"}])
        self.assertEqual(aplicadas[0]["valor"], -LIMITE_VIDA_SANIDADE_POR_TURNO)
        self.loop.estado.ajustar_vida(-100, "fim")
        self.assertEqual(self.loop.estado.fim_de_jogo, "morto")
        self.assertIn("terminou", self.loop.processar_turno("olá").narrativa_gerada)

    def test_so_remove_item_que_o_jogador_tem(self) -> None:
        self.loop.estado.adicionar_item("revólver (3 balas)")
        aplicadas = self.loop._aplicar_atualizacoes(
            [
                {"campo": "inventario_remover", "valor": "espada", "motivo": ""},
                {"campo": "inventario_remover", "valor": "revólver", "motivo": "atirou"},
            ]
        )
        self.assertEqual([u["valor"] for u in aplicadas], ["revólver (3 balas)"])
        self.assertEqual(self.loop.estado.inventario_jogador, [])

    def test_localizacao_e_memoria_curta_entram_no_prompt(self) -> None:
        self.loop._aplicar_atualizacoes([{"campo": "localizacao", "valor": "loja", "motivo": "entrou"}])
        self.loop.processar_turno("Eu entro na loja.")
        resumo = self.loop.estado.resumo_para_prompt()
        self.assertIn("Local atual: loja", resumo)
        self.assertIn("Ação: Eu entro na loja.", resumo)
        for i in range(5):
            self.loop.processar_turno(f"ação {i}")
        self.assertEqual(len(self.loop.estado.turnos_recentes), 3)

    def test_abertura_define_local_e_nao_altera_estado(self) -> None:
        narrativa = self.loop.iniciar_cenario(Cenario("Paralaxe", "cúpula do observatório", "..."))
        self.assertIn("cúpula do observatório", narrativa)
        self.assertEqual(self.loop.estado.reputacao_social, 0)

    def test_salvar_e_carregar_ficha_e_cenario(self) -> None:
        estado = EstadoDoMundo(ficha=FichaPersonagem("Irene", "jornalista", 2, 3, 4))
        estado.cenario = Cenario("Paralaxe", "cúpula", "...")
        estado.ajustar_sanidade(-3, "viu a estrela")
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "s.json"
            estado.salvar(caminho)
            recarregado = EstadoDoMundo.carregar(caminho)
        self.assertEqual(recarregado.ficha, estado.ficha)
        self.assertEqual(recarregado.cenario, estado.cenario)


if __name__ == "__main__":
    unittest.main()
