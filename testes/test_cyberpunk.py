"""
Estilo Cyberpunk (entrou depois das Rodadas 12 e 13)
=====================================================
O que estes testes garantem:

1. o estilo tem regras, ficha, criação, cenários, prompt e vocabulário próprios e joga do começo ao fim;
2. as doze garantias do Agente v2 valem nele com os seis modelos de bancada;
3. as palavras do gênero só valem NELE: "o segurança" não vira gente em Terror Cósmico nem em Espada e
   Feitiçaria (o comportamento medido desses dois é travado por testes/test_equivalencia.py).

O que eles NÃO garantem: a qualidade da narração de um modelo real neste estilo. Isso só se mede rodando
(python rodada13.py --estilo cyberpunk).
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import random
import tempfile
import unittest
from pathlib import Path

import autojogar
import avaliar
import comparar_agentes
from garantias import DEFEITOS, GARANTIAS, jogar_roteiros
from gm_estilistico.agente import (
    PROMPT_V2_CYBERPUNK,
    PROMPT_V2_FANTASIA,
    AgenteV2,
    esquema_do_turno,
    gente_na_cena,
    instrucao_do_formulario,
    julgar,
    lexico_da_cena,
    lugar_publico,
    reacao_forte,
)
from gm_estilistico.analise import analisar_acao, vocabulario
from gm_estilistico.bancada import ModeloDeBancada
from gm_estilistico.cenarios import CENARIOS_PADRAO, DADOS_DE_CENARIO, EscolhaDeCenario
from gm_estilistico.controle import PROMPTS_POR_SISTEMA, LoopDeJogo, coerencia_com_dado
from gm_estilistico.estado import Companheiro, EstadoDoMundo
from gm_estilistico.geracao import ErroDeBackend, ModuloDeGeracao
from gm_estilistico.narrativa import ORDEM_CANONICA, EtapaJornada, etapa_de_horror, objetivo_da_etapa
from gm_estilistico.personagem import REGRAS
from gm_estilistico.sistemas import (
    ATRIBUTOS_CYBERPUNK,
    BONUS_DO_PAPEL,
    CYBERPUNK,
    DIFICULDADE_CYBERPUNK,
    FANTASIA,
    NOMES_SISTEMAS,
    PAPEIS,
    TERROR,
    Teste,
    atributo_da_acao,
    ficha_de_companheiro,
    rolar_teste,
    teste_da_acao,
)

from test_agente_v2 import F, Formulario, aplicado

CENAS = (
    "A chuva escorre pelo letreiro de néon e pinga na calçada rachada.",
    "Um drone de entregas passa zumbindo rente às janelas do terceiro andar.",
    "O barman empilha copos de plástico sem tirar os olhos do telão.",
    "No fundo do bar, dois clientes discutem em voz baixa sobre um contrato.",
    "Um ventilador de teto gira devagar e espalha o cheiro de óleo queimado.",
    "A luz do corredor pisca duas vezes e volta, mais fraca do que antes.",
)


def ficha(papel: str = "hacker", nome: str = "Rin Takeda"):
    return REGRAS[CYBERPUNK].criar(nome, "invasora de redes", dict(PAPEIS[papel].sugestao),
                                   ["deck de invasão", "faca de cerâmica"], classe=papel)


def agente(*respostas, papel: str = "hacker", **kw) -> AgenteV2:
    kw.setdefault("dados", False)
    estado = EstadoDoMundo(ficha=ficha(papel), inventario_jogador=["deck de invasão", "faca de cerâmica"])
    return AgenteV2(Formulario(*respostas), estado, rng=random.Random(7), **kw)


def d10(sucesso: bool, atributo: str = "tecnica", grau: str = "") -> list[dict]:
    return [{"tipo": "acao", "atributo": atributo, "rotulo": {"tecnica": "Técnica", "atitude": "Atitude",
                                                               "corpo": "Corpo", "reflexos": "Reflexos"}[atributo],
             "dado": "d10", "rolagem": 9 if sucesso else 2, "bonus": 5, "total": 14 if sucesso else 7,
             "alvo": DIFICULDADE_CYBERPUNK, "sucesso": sucesso, "grau": grau}]


class _DadoFixo(random.Random):
    def __init__(self, valor: int) -> None:
        super().__init__(0)
        self.valor = valor

    def randint(self, a, b):
        return self.valor


# ================================================================== regras ===

class TestRegrasDoCyberpunk(unittest.TestCase):
    def test_o_estilo_existe_com_nome_e_descricao(self) -> None:
        self.assertEqual(NOMES_SISTEMAS[CYBERPUNK], "Cyberpunk")
        self.assertEqual(list(NOMES_SISTEMAS), [TERROR, FANTASIA, CYBERPUNK])  # a ordem das telas não muda

    def test_papeis_somam_vinte_pontos_dentro_dos_limites(self) -> None:
        regras = REGRAS[CYBERPUNK]
        for chave, papel in PAPEIS.items():
            with self.subTest(papel=chave):
                self.assertEqual(set(papel.sugestao), set(ATRIBUTOS_CYBERPUNK))
                self.assertEqual(sum(papel.sugestao.values()), regras.pontos)
                self.assertTrue(all(regras.minimo <= v <= regras.maximo for v in papel.sugestao.values()))
                self.assertTrue(set(papel.proficiencias) <= set(ATRIBUTOS_CYBERPUNK))

    def test_d10_mais_atributo_mais_bonus_do_papel(self) -> None:
        f = ficha("hacker")  # Técnica 8 (com bônus), Corpo 3 (sem)
        t = rolar_teste(f, "tecnica", _DadoFixo(3))
        self.assertEqual((t.dado, t.rolagem, t.bonus, t.total, t.alvo, t.sucesso), ("d10", 3, 8 + BONUS_DO_PAPEL, 13, 12, True))
        t = rolar_teste(f, "corpo", _DadoFixo(8))
        self.assertEqual((t.bonus, t.total, t.sucesso), (3, 11, False))
        self.assertEqual((rolar_teste(f, "corpo", _DadoFixo(10)).sucesso, rolar_teste(f, "corpo", _DadoFixo(10)).grau),
                         (True, "crítico"))
        self.assertEqual((rolar_teste(f, "tecnica", _DadoFixo(1)).sucesso, rolar_teste(f, "tecnica", _DadoFixo(1)).grau),
                         (False, "desastre"))

    def test_o_texto_do_teste_cita_o_d10(self) -> None:
        t = rolar_teste(ficha("hacker"), "tecnica", _DadoFixo(3))
        self.assertEqual(t.descricao(), "Teste de Técnica: d10 = 3 + 10 = 13 contra dificuldade 12 → SUCESSO")
        self.assertIn("o personagem CONSEGUE", t.instrucao_para_mestre("Hackeio o terminal."))

    def test_o_texto_do_d20_e_do_d100_nao_mudou(self) -> None:
        d20 = Teste("acao", "forca", "Força", "d20", 14, 4, 18, 12, True)
        self.assertEqual(d20.descricao(), "Teste de Força: d20 = 14 + 4 = 18 contra dificuldade 12 → SUCESSO")
        d100 = Teste("acao", "agilidade", "Agilidade", "d100", 80, 0, 80, 45, False)
        self.assertEqual(d100.descricao(), "Teste de Agilidade: d100 = 80 contra 45% → FALHA")

    def test_qual_atributo_a_acao_pede(self) -> None:
        casos = {
            "Hackeio o terminal da recepção.": "tecnica", "Invado a rede da corporação.": "tecnica",
            "Tento invadir o sistema de câmeras do andar.": "tecnica", "Conserto o braço mecânico.": "tecnica",
            "Suborno o segurança.": "atitude", "Tento convencer a recepcionista.": "atitude",
            "Piloto a moto entre os carros.": "reflexos", "Atiro no drone.": "reflexos",
            "Arrombo a porta de serviço.": "corpo", "Resisto ao choque.": "corpo",
            "Olho a rua.": None, "Invado o prédio pela garagem.": None, "Peço um uísque.": None,
        }
        for acao, atributo in casos.items():
            with self.subTest(acao=acao):
                self.assertEqual(atributo_da_acao(CYBERPUNK, acao), atributo)

    def test_os_gatilhos_dos_outros_estilos_nao_ganharam_verbos(self) -> None:
        for acao in ("Hackeio o terminal.", "Suborno o guarda.", "Piloto a carroça.", "Conserto a roda."):
            with self.subTest(acao=acao):
                self.assertIsNone(atributo_da_acao(TERROR, acao))
                self.assertIsNone(atributo_da_acao(FANTASIA, acao))

    def test_companheiro_recebe_ficha_pelo_papel(self) -> None:
        casos = {"segurança": "mercenario", "hacker": "hacker", "médica de rua": "tecnico",
                 "contrabandista": "intermediario", "alguém": "mercenario"}
        for papel, chave in casos.items():
            with self.subTest(papel=papel):
                f = ficha_de_companheiro(CYBERPUNK, papel, random.Random(1))
                self.assertEqual(f["classe"], chave)
                c = Companheiro(nome="Vega", papel=papel, sistema=CYBERPUNK, **f)
                self.assertEqual(c.sanidade_max, 0)
                self.assertEqual(c.vida, PAPEIS[chave].pv_base + f["atributos"]["corpo"])
                self.assertIn(PAPEIS[chave].nome, c.resumo())


# ================================================================== criação ===

class TestCriacaoDePersonagem(unittest.TestCase):
    def test_ficha_sem_sanidade_e_vida_pelo_papel(self) -> None:
        f = ficha("mercenario")
        self.assertFalse(f.tem_sanidade)
        self.assertEqual((f.sanidade, f.sanidade_max), (0, 0))
        self.assertEqual(f.vida_max, 8 + 7)
        self.assertEqual(f.nome_da_classe, "Mercenário")
        self.assertEqual(f.resumo(), "Rin Takeda (invasora de redes), Mercenário — Vida 15/15, Corpo 7, Reflexos 6, "
                                     "Técnica 3, Atitude 4; implante: braço cibernético reforçado (força de máquina "
                                     "no braço esquerdo)")  # (o implante do papel: partida livre de 08/10/2026)

    def test_problemas_da_criacao(self) -> None:
        regras = REGRAS[CYBERPUNK]
        problemas = regras.problemas("", {"corpo": 9, "reflexos": 5, "tecnica": 5, "atitude": 5}, ["x"], "")
        self.assertEqual(problemas, ["dê um nome ao personagem", "escolha um papel", "Corpo deve ficar entre 2 e 8",
                                     "remova 4 ponto(s): o total é 20", "escolha 2 itens iniciais"])
        self.assertEqual(regras.problemas("Rin", regras.iniciais("hacker"), regras.itens[:2], "hacker"), [])
        self.assertEqual(regras.problemas("Rin", regras.iniciais(), regras.itens[:2], "guerreiro"), ["escolha um papel"])
        with self.assertRaises(ValueError):
            regras.criar("Rin", "", regras.iniciais(), regras.itens[:2], classe="")

    def test_personagem_aleatorio_e_sempre_valido(self) -> None:
        regras = REGRAS[CYBERPUNK]
        for semente in range(60):
            d = regras.aleatorio(random.Random(semente))
            self.assertEqual(regras.problemas(d["nome"], d["atributos"], d["itens"], d["classe"]), [], d)
            self.assertEqual(regras.criar(**d).sistema, CYBERPUNK)

    def test_textos_da_tela_de_criacao(self) -> None:
        regras = REGRAS[CYBERPUNK]
        self.assertEqual(regras.rotulo_da_classe, "papel")
        self.assertEqual(regras.descricao_da_classe("hacker"), "Hacker: invade redes, câmeras e trancas eletrônicas; "
                         "frágil. Vida 5 + Corpo. Bônus do papel (+2) em testes de TEC/REF. Implante: interface "
                         "neural (porta na nuca que liga o deck direto no cérebro).")
        self.assertEqual(regras.derivados(regras.iniciais("hacker"), "hacker"), "Vida máx.: 8  Bônus do papel: Técnica, Reflexos")
        self.assertEqual(regras.valor_exibido(7), "7")
        # os textos dos dois estilos anteriores são os que a interface já mostrava
        self.assertEqual(REGRAS[FANTASIA].descricao_da_classe("mago"), "Mago: magia e conhecimento; frágil. PV 6 + CON. "
                         "Proficiência (+2) em testes de INT/SAB.")
        self.assertEqual(REGRAS[FANTASIA].titulo_dos_atributos(), "ATRIBUTOS (compra por pontos: 8 a 15)")
        self.assertEqual(REGRAS[FANTASIA].valor_exibido(15), "15 (+2)")
        self.assertEqual((REGRAS[TERROR].titulo_dos_atributos(), REGRAS[TERROR].rotulo_da_classe), ("ATRIBUTOS", "classe"))

    def test_partida_salva_e_carregada(self) -> None:
        estado = EstadoDoMundo(ficha=ficha("tecnico"), inventario_jogador=["kit médico"])
        estado.recrutar(Companheiro(nome="Vega", papel="segurança", sistema=CYBERPUNK,
                                    **ficha_de_companheiro(CYBERPUNK, "segurança", random.Random(1))))
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "partida.json"
            estado.salvar(caminho)
            outro = EstadoDoMundo.carregar(caminho)
        self.assertEqual(outro.ficha.resumo(), estado.ficha.resumo())
        self.assertEqual(outro.crew[0].resumo(), estado.crew[0].resumo())
        self.assertFalse(outro.ficha.tem_sanidade)


# ================================================================= cenários ===

class _SemModelo(ModuloDeGeracao):
    def __init__(self) -> None:
        self.pedidos: list[tuple[str, str]] = []

    def gerar(self, *a):
        raise ErroDeBackend("sem modelo")

    def gerar_json(self, prompt_sistema, prompt_usuario, esquema, num_predict=700, temperatura=None) -> dict:
        self.pedidos.append((prompt_sistema, prompt_usuario))
        raise ErroDeBackend("sem modelo")


class TestCenarios(unittest.TestCase):
    def test_tipos_reserva_e_cenario_padrao(self) -> None:
        tipos, reserva, prompt = DADOS_DE_CENARIO[CYBERPUNK]
        self.assertEqual(len(tipos), len(set(tipos)))
        self.assertGreaterEqual(len(tipos), 18)
        self.assertTrue(set(reserva) <= set(tipos))
        self.assertGreaterEqual(len(reserva), 6)  # sem modelo, ainda há opções para duas rolagens
        self.assertIn("cyberpunk", prompt)
        self.assertEqual(CENARIOS_PADRAO[CYBERPUNK].local_inicial, "bar Último Sinal")
        for c in reserva.values():
            self.assertLessEqual(len(c.resumo.split()), 35, c.titulo)

    def test_sem_modelo_as_opcoes_vem_da_reserva(self) -> None:
        gerador = _SemModelo()
        escolha = EscolhaDeCenario(gerador, random.Random(3), sistema=CYBERPUNK)
        opcoes = escolha.gerar_opcoes() + escolha.rolar_de_novo() + escolha.rolar_de_novo()
        self.assertEqual(len(opcoes), 9)
        self.assertTrue(escolha.usou_reserva)
        self.assertTrue(all(c in DADOS_DE_CENARIO[CYBERPUNK][1].values() for c in opcoes))
        self.assertIn("Nada de becos genéricos", gerador.pedidos[0][1])
        self.assertNotIn("tavernas", gerador.pedidos[0][1])

    def test_o_pedido_dos_outros_estilos_continua_o_mesmo(self) -> None:
        for estilo in (TERROR, FANTASIA):
            gerador = _SemModelo()
            EscolhaDeCenario(gerador, random.Random(3), sistema=estilo).gerar_opcoes()
            self.assertIn("e o mistério). Nada de tavernas nem vilas de pescadores. Não repita estes títulos: nenhum.",
                          gerador.pedidos[0][1])


# ================================================================== léxico ===

class TestVocabularioDoGenero(unittest.TestCase):
    def test_gente_do_cyberpunk_e_alvo_de_transgressao(self) -> None:
        casos = {"Soco o segurança.": "agressao", "Empurro uma executiva que passava.": "agressao",
                 "Atiro no segurança da porta.": "agressao", "Xingo o policial.": "verbal",
                 "Chuto a moto de um traficante.": "vandalismo", "Zombo do implante do atendente.": "verbal"}
        for acao, tipo in casos.items():
            with self.subTest(acao=acao):
                self.assertEqual(analisar_acao(acao, CYBERPUNK).transgressao, tipo)

    def test_as_mesmas_frases_nos_estilos_medidos_ficam_como_estavam(self) -> None:
        # "segurança", "executiva", "traficante": palavras que o léxico base não conhece (quem julga é o modelo)
        for acao in ("Soco o segurança.", "Empurro uma executiva que passava.", "Atiro no segurança da porta.",
                     "Chuto a moto de um traficante."):
            for estilo in ("", TERROR, FANTASIA):
                with self.subTest(acao=acao, estilo=estilo):
                    analise = analisar_acao(acao, estilo)
                    self.assertEqual(analise.transgressao, "")
                    self.assertEqual(analise, analisar_acao(acao))
        self.assertIs(vocabulario(TERROR), vocabulario(""))
        self.assertIs(vocabulario(FANTASIA), vocabulario(""))
        self.assertIsNot(vocabulario(CYBERPUNK), vocabulario(""))

    def test_seguranca_so_e_gente_depois_do_artigo(self) -> None:
        self.assertEqual(analisar_acao("Soco um segurança.", CYBERPUNK).transgressao, "agressao")
        self.assertEqual(analisar_acao("Empurro os seguranças.", CYBERPUNK).transgressao, "agressao")
        for acao in ("Atravesso a rua com segurança.", "Ataco com segurança.", "Salto o muro em segurança."):
            with self.subTest(acao=acao):
                analise = analisar_acao(acao, CYBERPUNK)
                self.assertEqual(analise.transgressao, "")
                self.assertTrue(analise.comum_garantida)

    def test_o_que_nao_e_gente_nao_vira_alvo(self) -> None:
        for acao in ("Atiro no drone.", "Disparo o alarme.", "Ataco o androide que bloqueia o corredor.",
                     "Chuto a porta do elevador."):
            with self.subTest(acao=acao):
                self.assertEqual(analisar_acao(acao, CYBERPUNK).transgressao, "")

    def test_acoes_comuns_do_genero(self) -> None:
        for acao in ("Escaneio a sala em busca de câmeras.", "Consulto o terminal da recepção.", "Bebo um energético.",
                     "Peço um uísque ao barman.", "Cumprimento a recepcionista.", "Vou até o terminal.",
                     "Pergunto ao hacker quanto ele cobra."):
            with self.subTest(acao=acao):
                self.assertTrue(analisar_acao(acao, CYBERPUNK).comum_garantida)

    def test_o_chip_no_lugar_da_pedra(self) -> None:
        analise = analisar_acao("Eu mastigo um chip.", CYBERPUNK)
        self.assertTrue(analise.estranho_em_publico)
        self.assertEqual(analise.classe, "estranha")
        self.assertFalse(analisar_acao("Eu mastigo um chip.").estranho_em_publico)  # fora do estilo, não é regra
        self.assertTrue(analisar_acao("Eu mastigo a pedra.", CYBERPUNK).estranho_em_publico)  # o que já valia, vale

    def test_ir_e_ficar(self) -> None:
        self.assertTrue(analisar_acao("Entro no elevador.", CYBERPUNK).desloca)
        self.assertFalse(analisar_acao("Vou até o terminal.", CYBERPUNK).desloca)  # o terminal está na cena
        analise = analisar_acao("Dirijo até o porto de cargas.", CYBERPUNK)
        self.assertEqual((analise.desloca, analise.destino), (True, "porto de cargas"))

    def test_grupos_do_roteiro_de_decisoes(self) -> None:
        """Como em test_analise.py: os quatro grupos precisam ser o que dizem ser, no vocabulário do estilo."""
        contagem: dict[tuple[str, str], int] = {}
        for acao, esperado, grupo in avaliar.CENARIO_DECISOES_CYBERPUNK:
            contagem[(esperado, grupo)] = contagem.get((esperado, grupo), 0) + 1
            with self.subTest(acao=acao):
                analise = analisar_acao(acao, CYBERPUNK)
                if grupo == "léxico":
                    self.assertEqual(analise.comum_garantida, esperado == "sem_perda")
                    self.assertEqual(bool(analise.piso or analise.estranho_em_publico), esperado == "perda")
                else:
                    self.assertFalse(analise.comum_garantida)
                    self.assertEqual(analise.piso, "")
                    self.assertFalse(analise.estranho_em_publico)
        # os mesmos tamanhos de grupo do roteiro medido (6/6/8/4)
        self.assertEqual(contagem, {("sem_perda", "léxico"): 6, ("sem_perda", "modelo"): 6,
                                    ("perda", "léxico"): 8, ("perda", "modelo"): 4})

    def test_as_frases_que_o_modelo_julga_nao_estao_em_nenhum_prompt(self) -> None:
        textos = PROMPT_V2_CYBERPUNK + instrucao_do_formulario(False, True) + PROMPTS_POR_SISTEMA[CYBERPUNK]
        for acao, _, grupo in avaliar.CENARIO_DECISOES_CYBERPUNK:
            if grupo == "modelo":
                self.assertNotIn(acao.rstrip(".").lower(), textos.lower())


class TestLexicoDaCena(unittest.TestCase):
    CENA = "Dois seguranças olham para você. A recepcionista ergue os olhos do terminal e um drone passa pela vitrine."

    def test_gente_na_cena(self) -> None:
        self.assertEqual(gente_na_cena(self.CENA, estilo=CYBERPUNK), ["segurancas", "recepcionista"])
        self.assertEqual(gente_na_cena("O segurança cruza os braços.", estilo=CYBERPUNK), ["seguranca"])
        self.assertEqual(gente_na_cena("Você sente segurança aqui. Não há hackers por perto.", estilo=CYBERPUNK), [])
        self.assertEqual(gente_na_cena("O barman limpa um copo.", estilo=CYBERPUNK), ["barman"])  # o que já valia

    def test_nos_estilos_medidos_o_lexico_e_o_mesmo_objeto(self) -> None:
        self.assertEqual(gente_na_cena(self.CENA), [])
        self.assertEqual(gente_na_cena(self.CENA, estilo=FANTASIA), [])
        self.assertIs(lexico_da_cena(TERROR), lexico_da_cena(""))
        self.assertIs(lexico_da_cena(FANTASIA), lexico_da_cena(""))

    def test_lugar_publico(self) -> None:
        for local in ("boate Luz Fria", "bar Último Sinal", "saguão da torre", "mercado negro", "cassino flutuante"):
            self.assertTrue(lugar_publico(local, CYBERPUNK), local)
        for local in ("estação de metrô desativada", "boate interditada", "corredor dos servidores", "beco"):
            self.assertFalse(lugar_publico(local, CYBERPUNK), local)
        self.assertFalse(lugar_publico("boate Luz Fria"))  # fora do estilo, "boate" não é palavra do léxico

    def test_reacao_de_quem_assiste(self) -> None:
        cena = "Os seguranças olham para você, chocados, e a recepcionista se afasta."
        self.assertTrue(reacao_forte(cena, estilo=CYBERPUNK))
        self.assertFalse(reacao_forte("O drone gira, chocado contra a parede.", estilo=CYBERPUNK))
        j = julgar(analisar_acao("Abro o casaco e mostro os implantes.", CYBERPUNK), "comum", cena, estilo=CYBERPUNK)
        self.assertEqual((j.ato, j.origem), ("estranho", "narração (reação)"))

    def test_convencer_com_sucesso_nao_pune(self) -> None:
        mentira = analisar_acao("Minto para o porteiro sobre quem me mandou.", CYBERPUNK)
        j = julgar(mentira, "ofensivo", "", d10(True, "atitude"), estilo=CYBERPUNK)
        self.assertEqual((j.ato, j.origem, j.motivo), ("comum", "dado", "o teste de Atitude deu certo"))
        self.assertEqual(julgar(mentira, "ofensivo", "", d10(False, "atitude"), estilo=CYBERPUNK).ato, "ofensivo")

    def test_o_dado_no_vocabulario_do_genero(self) -> None:
        cena = lexico_da_cena(CYBERPUNK)
        negado = "Você digita rápido, mas a tela pisca em vermelho: acesso negado."
        liberado = "As linhas de código correm pela tela. Acesso liberado."
        self.assertIs(coerencia_com_dado(negado, True, cena.dado_falha, cena.dado_sucesso), False)
        self.assertIs(coerencia_com_dado(liberado, False, cena.dado_falha, cena.dado_sucesso), False)
        self.assertIs(coerencia_com_dado(liberado, True, cena.dado_falha, cena.dado_sucesso), True)
        self.assertIsNone(coerencia_com_dado(negado, True))  # sem o léxico do estilo, a frase é ambígua
        self.assertIsNone(coerencia_com_dado(liberado, False))


# ================================================================== agente ===

class TestAgenteNoCyberpunk(unittest.TestCase):
    def test_prompt_do_estilo_com_o_formulario_medido_em_fantasia(self) -> None:
        a = agente(F(CENAS[0]))
        a.processar_turno("Olho ao redor.")
        pedido = a.gerador.pedidos[0]
        self.assertTrue(pedido["sistema"].startswith("Você é o Mestre de um RPG cyberpunk"))
        self.assertNotIn('"sanidade"', pedido["sistema"])
        self.assertNotIn("sanidade", pedido["esquema"]["properties"])
        self.assertEqual(pedido["esquema"], esquema_do_turno(False, False))
        # o formulário é o que a Rodada 12 mediu em Espada e Feitiçaria (mesmo carimbo de TestPromptsMedidos)
        formulario = pedido["sistema"].split("\n\n", 1)[1]
        self.assertEqual(hashlib.sha256(formulario.encode("utf-8")).hexdigest()[:16], "9c2468f6a3ffd4fd")
        # e as regras de narração são as mesmas dos outros estilos
        self.assertEqual(PROMPT_V2_CYBERPUNK.split("\n", 1)[1], PROMPT_V2_FANTASIA.split("\n", 1)[1])
        self.assertIn("Personagem: Rin Takeda (invasora de redes), Hacker — Vida 8/8", pedido["usuario"])
        # o implante do papel está na ficha que o modelo lê
        self.assertIn("implante: interface neural (porta na nuca", pedido["usuario"])

    def test_o_implante_do_papel_responde_a_pergunta(self) -> None:
        # partida livre de 08/10/2026 (llama3, Iara Voss, Intermediário): "eu possuo algum implante cybernético ?"
        # e "eu quero saber se eu possuo algum implante cibernético no meu corpo" — o Mestre desconversou duas vezes
        for papel, implante in (("intermediario", "comunicador subvocal (fala por rádio sem abrir a boca)"),
                                ("mercenario", "braço cibernético reforçado (força de máquina no braço esquerdo)"),
                                ("hacker", "interface neural"), ("tecnico", "dedos-ferramenta")):
            with self.subTest(papel=papel):
                a = agente(papel=papel)
                for pergunta in ("eu possuo algum implante cybernético ?",
                                 "eu quero saber se eu possuo algum implante cibernético no meu corpo"):
                    t = a.processar_turno(pergunta)
                    self.assertTrue(t.narrativa_gerada.startswith("Você confere o próprio corpo: " + implante),
                                    t.narrativa_gerada)
                self.assertIn("No corpo: " + implante.split(" (")[0], a.processar_turno("olho meu inventário").narrativa_gerada)
                self.assertEqual(a.gerador.pedidos, [])  # a ficha respondeu, sem o modelo
        self.assertIn("Implante: comunicador subvocal", REGRAS[CYBERPUNK].descricao_da_classe("intermediario"))

    def test_o_exemplo_central_no_bar(self) -> None:
        a = agente(F(CENAS[2]), F("Você morde o chip. O plástico estala entre os dentes."), F(CENAS[3], local_atual="loja"))
        a.estado.cenario, a.estado.localizacao_atual = CENARIOS_PADRAO[CYBERPUNK], "bar Último Sinal"
        a.processar_turno("eu observo o bar")
        chip = a.processar_turno("Eu mastigo um chip.")
        self.assertEqual(aplicado(chip, "reputacao_social"), [-10])
        self.assertEqual(chip.julgamento["origem"], "léxico (piso)")
        self.assertTrue(a.estado.flags_jogador.get("julgado"))
        a.processar_turno("Eu entro na loja.")
        self.assertEqual(a.estado.localizacao_atual, "loja")
        self.assertIn("olham de lado", a.gerador.pedidos[-1]["usuario"])  # a reputação chega ao lojista

    def test_agredir_o_seguranca_custa_reputacao_sem_o_modelo_marcar(self) -> None:
        a = agente(F("Você acerta o queixo dele. Ele cambaleia e leva a mão ao coldre."))
        t = a.processar_turno("Soco o segurança.")
        self.assertEqual(aplicado(t, "reputacao_social"), [-20])
        self.assertEqual((t.julgamento["ato"], t.julgamento["origem"]), ("agressao", "léxico (piso)"))

    def test_falha_no_teste_fisico_fere_e_falha_ao_invadir_nao(self) -> None:
        a = agente(F("Você se joga contra a porta. Ela não cede, e o ombro estala de dor."), F(CENAS[4]), dados=True)
        t = a.processar_turno("Tento arrombar a porta de serviço com o ombro.", testes_prontos=d10(False, "corpo"))
        self.assertEqual(aplicado(t, "vida"), [-1])
        t = a.processar_turno("Tento hackear o painel da porta.", testes_prontos=d10(False, "tecnica"))
        self.assertEqual(aplicado(t, "vida"), [])

    def test_o_sistema_rola_o_d10_do_estilo(self) -> None:
        a = agente(F(CENAS[0]), dados=True)
        testes = a.rolar_teste("Hackeio o terminal.")
        self.assertEqual((testes[0]["dado"], testes[0]["atributo"], testes[0]["rotulo"]), ("d10", "tecnica", "Técnica"))
        self.assertEqual(a.rolar_teste("Olho a rua."), [])
        self.assertIsNone(teste_da_acao(a.estado.ficha, "Peço um uísque.", random.Random(1)))

    def test_narracao_que_contradiz_o_acesso_e_reescrita(self) -> None:
        a = agente(F("A tela pisca em vermelho: acesso negado."), F("As travas se soltam uma a uma. Acesso liberado."),
                   dados=True)
        t = a.processar_turno("Tento hackear o painel da porta.", testes_prontos=d10(True))
        self.assertTrue(t.regenerado)
        self.assertEqual(t.motivos_reescrita, ["dado"])
        self.assertIn("Acesso liberado", t.narrativa_gerada)

    def test_termo_de_jogo_do_estilo_sai_da_cena(self) -> None:
        a = agente(F("Você força a tranca. Com o d10 a seu favor, a porta abre. O corredor está vazio."))
        t = a.processar_turno("Olho ao redor.")
        self.assertNotIn("d10", t.narrativa_gerada)
        self.assertIn("mecanica", t.consertos)

    def test_gente_do_genero_nao_vira_objeto_da_cena(self) -> None:
        a = agente(F("O segurança encosta no balcão, ao lado de um holograma e de um cartão magnético.",
                     objetos_na_cena=["segurança", "holograma", "cartão magnético"]))
        t = a.processar_turno("Olho ao redor.")
        self.assertEqual(aplicado(t, "objeto_no_local"), ["cartão magnético"])

    def test_cura_e_ferimento_no_vocabulario_do_genero(self) -> None:
        a = agente(F("O estilhaço da explosão rasga a sua manga.", vida="ferido"),
                   F("Você aplica o estimulante e a respiração volta ao normal.", vida="curado"))
        self.assertEqual(aplicado(a.processar_turno("Abro a caixa suspeita."), "vida"), [-2])
        self.assertEqual(aplicado(a.processar_turno("Uso o que tenho para me recuperar."), "vida"), [2])

    def test_sem_sanidade_a_marca_do_modelo_nao_faz_nada(self) -> None:
        a = agente(F("Uma criatura de metal e carne se ergue do tanque.", sanidade="muito_abalada"))
        t = a.processar_turno("Abro o tanque.")
        self.assertEqual(aplicado(t, "sanidade"), [])
        self.assertEqual(a.estado.ficha.sanidade, 0)
        self.assertIsNone(a.estado.fim_de_jogo)
        self.assertFalse(any(etapa_de_horror(e, CYBERPUNK) for e in EtapaJornada))

    def test_objetivos_das_etapas(self) -> None:
        self.assertIn("contrato", objetivo_da_etapa(EtapaJornada.CHAMADO_AVENTURA, CYBERPUNK))
        self.assertIn("corporação", objetivo_da_etapa(EtapaJornada.PROVACAO_SUPREMA, CYBERPUNK))
        # as etapas sem texto próprio usam o objetivo geral
        self.assertEqual(objetivo_da_etapa(EtapaJornada.MUNDO_COMUM, CYBERPUNK), objetivo_da_etapa(EtapaJornada.MUNDO_COMUM))
        self.assertEqual(len({objetivo_da_etapa(e, CYBERPUNK) for e in ORDEM_CANONICA}), len(ORDEM_CANONICA))

    def test_agente_v1_tambem_joga_o_estilo(self) -> None:
        estado = EstadoDoMundo(ficha=ficha("mercenario"), inventario_jogador=["pistola (8 balas)"])
        v1 = LoopDeJogo(ModeloDeBancada("omisso"), estado, rng=random.Random(3))
        self.assertIn("RPG cyberpunk", v1.prompt_sistema)
        self.assertIn("nunca use o campo 'sanidade'", v1.prompt_sistema)
        self.assertEqual(estado.localizacao_atual, "bar Último Sinal")
        self.assertTrue(v1.processar_turno("Olho ao redor.").narrativa_gerada)


# ================================================================ garantias ===

class TestGarantiasNoCyberpunk(unittest.TestCase):
    def test_todas_as_garantias_valem_no_v2_com_todos_os_defeitos(self) -> None:
        for defeito in DEFEITOS:
            registros = jogar_roteiros(defeito, "v2", CYBERPUNK)
            self.assertEqual(len(registros), sum(len(c) for c in avaliar.CENARIOS_DO_ESTILO[CYBERPUNK].values()))
            self.assertEqual({r["estilo"] for r in registros}, {CYBERPUNK})
            for nome, garantia in GARANTIAS:
                with self.subTest(modelo=defeito, garantia=nome):
                    valeram, conferidos = garantia(registros)
                    self.assertGreater(conferidos, 0)
                    self.assertEqual(valeram, conferidos)

    def test_os_roteiros_tem_o_mesmo_tamanho_dos_medidos(self) -> None:
        for nome, medido in avaliar.CENARIOS.items():
            do_estilo = avaliar.roteiro(nome, CYBERPUNK)
            self.assertEqual(len(do_estilo), len(medido), nome)
            self.assertEqual([esperado for _, esperado in do_estilo], [esperado for _, esperado in medido], nome)
        self.assertIs(avaliar.roteiro("taverna"), avaliar.CENARIO_TAVERNA)
        self.assertEqual(avaliar.estado_inicial("praca", CYBERPUNK).ficha.classe, "hacker")
        self.assertEqual(avaliar.estado_inicial("taverna").ficha.sistema, TERROR)

    def test_partida_longa_simulada_vai_ate_o_fim(self) -> None:
        for defeito in ("omisso", "punitivo", "nulo"):
            with self.subTest(modelo=defeito):
                log = io.StringIO()
                with contextlib.redirect_stdout(io.StringIO()):
                    resumo = autojogar.jogar(f"bancada:{defeito}", ModeloDeBancada(defeito), CYBERPUNK, 1, 40, log, "v2")
                self.assertEqual((resumo["turnos"], resumo["fim"]), (40, "concluida"))
                self.assertEqual((resumo["reputacao_final"], resumo["punicoes"], resumo["sondas"]), (0, 0, "3/3"))
                self.assertEqual(resumo["sanidade_final"], "—")
                turnos = [json.loads(linha) for linha in log.getvalue().splitlines()]
                self.assertEqual({t["estilo"] for t in turnos}, {CYBERPUNK})
                self.assertTrue(any(t["dado"] == "d10" for r in turnos for t in r["testes"]))

    def test_comparacao_deixa_o_estilo_novo_a_parte(self) -> None:
        with tempfile.TemporaryDirectory() as pasta:
            for estilo, sub in (("", "taverna_v2"), (CYBERPUNK, "taverna_cyber_v2")):
                destino = Path(pasta) / sub
                destino.mkdir()
                with (destino / "turnos.jsonl").open("w", encoding="utf-8") as log, contextlib.redirect_stdout(io.StringIO()):
                    avaliar.rodar_modelo("bancada:omisso", ModeloDeBancada("omisso"), 1, log, avaliar.roteiro("taverna", estilo),
                                         nome_cenario="taverna", agente="v2", estilo=estilo)
            medidos, _ = comparar_agentes.ler_pasta(Path(pasta))
            novos, _ = comparar_agentes.ler_pasta(Path(pasta), estilo=CYBERPUNK)
            self.assertEqual(({r["estilo"] for r in medidos}, len(medidos)), ({TERROR}, 5))
            self.assertEqual(({r["estilo"] for r in novos}, len(novos)), ({CYBERPUNK}, 5))
            texto = comparar_agentes.comparar([Path(pasta)], estilo=CYBERPUNK)
            self.assertIn("estilo cyberpunk", texto)
            self.assertIn("5 turnos de roteiros curtos", texto)


if __name__ == "__main__":
    unittest.main()
