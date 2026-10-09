"""
Agente v3 — o Agente v2 com memória do mundo (gm_estilistico/agente_v3.py)
=========================================================================
O que estes testes garantem, com modelos roteirizados:
1. o v3 decide como o v2 (mesmas regras): as 12 garantias valem com os 6 modelos de bancada, e um turno com a
   mesma resposta do modelo dá o mesmo julgamento, os mesmos itens e o mesmo lugar;
2. o que saiu da janela de 3 turnos volta ao prompt: quem o personagem encontrou, o que disse (a fala ligada
   ao assunto da ação) e o que ele fez com a pessoa;
3. a Jornada liga as etapas ao que o jogador disse que o personagem busca;
4. a memória vai junto na partida salva e só entra no prompt se couber (o contexto do v2 não perde nada).
O que eles NÃO garantem: que um modelo de verdade use a memória. Isso é a Rodada 13 (--com-v3).
"""

from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path

from gm_estilistico.agente import AgenteV2, criar_agente
from gm_estilistico.agente_v3 import AgenteV3
from gm_estilistico.estado import EstadoDoMundo
from gm_estilistico.narrativa import EtapaJornada, GrafoDaJornada

from test_agente_v2 import CENAS, F, Formulario

PROCURA = "Digo ao barman que procuro meu irmão, Tomé, desaparecido há semanas."


def agente(*respostas, estado: EstadoDoMundo | None = None, classe=AgenteV3, **kw):
    kw.setdefault("dados", False)
    return classe(Formulario(*respostas), estado or EstadoDoMundo(), rng=random.Random(7), **kw)


def usuario(a, i: int = -1) -> str:
    return a.gerador.pedidos[i]["usuario"]


class TestMesmasRegrasDoV2(unittest.TestCase):
    def test_garantias_com_os_modelos_de_bancada(self) -> None:
        import garantias

        for estilo in ("", "cyberpunk"):
            tabela = garantias.conferir("v3", estilo)
            falhas = [(nome, d, r) for nome, por_defeito in tabela.items() for d, r in por_defeito.items() if r[0] < r[1]]
            with self.subTest(estilo=estilo or "medidos"):
                self.assertEqual(falhas, [])

    def test_a_mesma_resposta_da_o_mesmo_turno(self) -> None:
        respostas = [F("O barman franze a testa e enxuga um copo.", ato="ofensivo", local_atual="taverna"),
                     F("Você mastiga a pedra diante de todos. O barman arregala os olhos.", ato="estranho"),
                     F("Você sai e chega ao cais, onde as gaivotas gritam.", local_atual="cais")]
        v2, v3 = agente(*respostas, classe=AgenteV2), agente(*respostas)
        for acao in ("Pergunto ao barman as horas.", "Eu mastigo a pedra.", "Vou para o cais."):
            t2, t3 = v2.processar_turno(acao), v3.processar_turno(acao)
            with self.subTest(acao=acao):
                self.assertEqual(t2.narrativa_gerada, t3.narrativa_gerada)
                self.assertEqual(t2.atualizacoes_aplicadas, t3.atualizacoes_aplicadas)
                self.assertEqual({k: v for k, v in t3.julgamento.items() if k != "memoria"}, t2.julgamento)
        self.assertEqual((v2.estado.reputacao_social, v2.estado.localizacao_atual),
                         (v3.estado.reputacao_social, v3.estado.localizacao_atual))
        self.assertEqual(criar_agente("v3", Formulario(), EstadoDoMundo()).versao, "v3")


class TestPessoasNoPrompt(unittest.TestCase):
    def test_o_que_saiu_da_janela_volta_quando_o_assunto_volta(self) -> None:
        # Rodada 12 (llama3, fantasia): o velho disse no T10 onde Tomé foi visto e, no T20, "não sei se é o
        # mesmo homem". Aqui a fala do T10 volta ao prompt quando o jogador pergunta de novo.
        cenas = [F("Um homem idoso e barbudo se aproxima. 'Tomé? Ele foi visto pela última vez perto do porto, "
                   "onde a água é mais profunda', ele diz.")] + [F(c) for c in CENAS[:5]] + \
            [F("Ninguém responde. No canto, o velho barbudo levanta os olhos ao ouvir o nome de Tomé.")]
        a = agente(*cenas)
        a.processar_turno(PROCURA)
        for acao in ("Observo o salão.", "Sento perto da lareira.", "Peço uma caneca de vinho.",
                     "Espero a chuva passar.", "Olho pela janela."):
            a.processar_turno(acao)
        velho = next(p for p in a.pessoas.pessoas if p.nucleo == "homem")
        self.assertEqual(velho.falas[0]["texto"], "Tomé? Ele foi visto pela última vez perto do porto, onde a água é "
                                                  "mais profunda")
        self.assertEqual({p.nucleo for p in a.pessoas.pessoas}, {"homem", "pescador", "barman"})  # (as das CENAS)
        a.processar_turno("Pergunto se alguém aqui sabe algo sobre a pessoa que eu procuro.")
        prompt = usuario(a)
        self.assertIn("Pessoas que o personagem já encontrou", prompt)
        self.assertIn("- um homem idoso e barbudo — apareceu aqui (turno 1); já falou com você. Disse no turno 1: "
                      "“Tomé? Ele foi visto pela última vez perto do porto", prompt)
        # as pessoas vão depois dos turnos anteriores, perto da ação
        self.assertGreater(prompt.index("Pessoas que o personagem"), prompt.index("Turnos anteriores"))
        self.assertIn("um homem idoso e barbudo", a.ultima_memoria["pessoas"])

    def test_o_que_o_personagem_fez_com_a_pessoa(self) -> None:
        a = agente(F("O guarda do portão cruza os braços. 'Ninguém passa', diz o guarda."),
                   F("Você empurra o guarda, que cambaleia e leva a mão à espada.", ato="agressao"),
                   *[F(c) for c in CENAS[:4]])
        a.processar_turno("Peço ao guarda para passar.")
        turno = a.processar_turno("Empurro o guarda.")
        self.assertLess(a.estado.reputacao_social, 0)
        guarda, = a.pessoas.pessoas
        self.assertEqual([(x["n"], x["ato"]) for x in guarda.atos], [(2, "agressao")])
        for acao in ("Observo a rua.", "Espero.", "Olho o céu."):
            a.processar_turno(acao)
        a.processar_turno("Volto a falar com o guarda.")
        self.assertIn("No turno 2, você agrediu esta pessoa (“Empurro o guarda.”).", usuario(a))
        self.assertIn("agressão com o guarda do portão (“Empurro o guarda.”)",
                      next(c["texto"] for c in a.cronica if c["n"] == 2))
        self.assertIn("memoria", turno.julgamento)

    def test_quem_ja_falou_com_ele_entra_mesmo_longe(self) -> None:
        # Rodada 12 (llama3, terror): o capitão que falou com o personagem no T28 o chama de "forasteiro" no T36
        a = agente(F("Na praia, o capitão da vila se aproxima. 'Você não é o primeiro a vir aqui', diz ele.",
                     local_atual="praia"),
                   F("Você chega às dunas. O vento sopra areia nos seus olhos.", local_atual="dunas"),
                   F(CENAS[0]))
        a.processar_turno("Vou para a praia.")
        a.processar_turno("Vou para as dunas.")
        a.processar_turno("Sigo em frente.")
        self.assertIn("- o capitão da vila — apareceu em praia (turno 1); já falou com você.", usuario(a))
        self.assertNotIn("Disse no turno 1", usuario(a))  # longe daqui: só quem é, sem as falas

    def test_a_janela_mostra_quem_a_memoria_lembrou(self) -> None:
        from apresentacao import linhas_do_sistema

        a = agente(F("O barman sorri. 'Bem-vindo', diz o barman."), F(CENAS[0]))
        a.processar_turno("Cumprimento o barman.")
        turno = a.processar_turno("Pergunto ao barman as horas.")
        self.assertIn("a memória lembrou ao Mestre: o barman", linhas_do_sistema(turno))

    def test_consulta_a_ficha_nao_mexe_na_memoria(self) -> None:
        a = agente(F("O barman sorri. 'Bem-vindo', diz o barman."))
        a.processar_turno("Cumprimento o barman.")
        antes = a.estado.memoria_do_mundo
        a.processar_turno("olho meu inventário")
        self.assertEqual(a.estado.memoria_do_mundo, antes)


class TestObjetivoNaJornada(unittest.TestCase):
    def test_as_etapas_falam_do_que_o_personagem_busca(self) -> None:
        a = agente(*[F(c) for c in CENAS] * 2)
        a.processar_turno(PROCURA)
        self.assertNotIn("busca", a._linha_da_jornada())  # Mundo Comum: ainda não
        casos = {EtapaJornada.CHAMADO_AVENTURA: "Ligue a cena ao que o personagem busca: “procuro meu irmão, Tomé, "
                                                "desaparecido há semanas”.",
                 EtapaJornada.PROVACAO_SUPREMA: "O confronto tem a ver com o que o personagem busca",
                 EtapaJornada.RECOMPENSA: "nesta etapa ele o alcança ou descobre a verdade sobre isso",
                 EtapaJornada.RETORNO_TRANSFORMADO: "O desfecho responde ao que o personagem buscava"}
        for etapa, trecho in casos.items():
            a.jornada.etapa_atual = etapa
            with self.subTest(etapa=etapa.value):
                self.assertIn(trecho, a._linha_da_jornada())
        a.processar_turno("Observo o salão.")
        self.assertIn("O desfecho responde ao que o personagem buscava", usuario(a))

    def test_sem_objetivo_declarado_a_linha_e_a_do_v2(self) -> None:
        v2, v3 = agente(classe=AgenteV2), agente()
        for etapa in (EtapaJornada.CHAMADO_AVENTURA, EtapaJornada.RECOMPENSA):
            v2.jornada.etapa_atual = v3.jornada.etapa_atual = etapa
            self.assertEqual(v2._linha_da_jornada(), v3._linha_da_jornada())


class TestPartidaSalvaEContexto(unittest.TestCase):
    def test_a_memoria_vai_e_volta_com_a_partida_salva(self) -> None:
        a = agente(F("O barman sorri. 'Bem-vindo à Taverna do Porto', diz o barman."), F(CENAS[0]))
        a.processar_turno("Cumprimento o barman.")
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "partida.json"
            a.estado.salvar(caminho)
            de_volta = EstadoDoMundo.carregar(caminho)
            b = AgenteV3(Formulario(F(CENAS[1])), de_volta, rng=random.Random(7), dados=False,
                         jornada=GrafoDaJornada())
            self.assertEqual(b.pessoas.como_dict(), a.pessoas.como_dict())
            self.assertEqual(b.cronica, a.cronica)
            # a partida do v2 não ganha a chave nova: o arquivo fica como era
            v2 = agente(F(CENAS[2]), classe=AgenteV2)
            v2.processar_turno("Observo o salão.")
            v2.estado.salvar(caminho)
            self.assertNotIn("memoria_do_mundo", caminho.read_text(encoding="utf-8"))

    def test_so_entra_o_que_cabe_e_o_contexto_do_v2_nao_perde_nada(self) -> None:
        fala = "'Tomé foi visto no porto, perto do barco partido, na noite da tempestade', diz o barman."
        respostas = [F(f"O barman limpa o balcão. {fala}")] + [F(c) for c in CENAS]
        for limite in (None, 1400):
            v2 = agente(*respostas, classe=AgenteV2, limite_de_contexto=limite)
            v3 = agente(*respostas, limite_de_contexto=limite)
            for acao in ("Pergunto ao barman sobre Tomé.", "Observo o salão.", "Espero.", "Olho pela janela.",
                         "Pergunto ao barman sobre Tomé de novo."):
                v2.processar_turno(acao)
                v3.processar_turno(acao)
            p2, p3 = usuario(v2), usuario(v3)
            with self.subTest(limite=limite):
                # tudo o que o v2 mandou está no prompt do v3 (a memória só acrescenta)
                for linha in p2.split("\n"):
                    self.assertIn(linha, p3)
                if limite is None:
                    self.assertIn("Pessoas que o personagem já encontrou", p3)
                orcamento = v3._orcamento_de_caracteres(p3.split("Estado do mundo:\n")[0])
                contexto = p3.split("Estado do mundo:\n", 1)[1].split("\n\nInstruções deste turno")[0]
                self.assertLessEqual(len(contexto), max(orcamento, len(p2.split("Estado do mundo:\n", 1)[1]
                                                                       .split("\n\nInstruções deste turno")[0])))


if __name__ == "__main__":
    unittest.main()
