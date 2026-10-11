"""
A mesa de 10/10/2026 (llama3, Cyberpunk, dois jogadores, hotel Atlas 2025)
==========================================================================
Cada teste parte de um trecho real do registro da partida (os nomes dos personagens são outros) e confere que o
problema não depende mais de o modelo acertar:

1. a pergunta "como eu dei mais 10 tiros para cima se eu só tenho 8 balas?" foi lida como o verbo "comer", julgada
   ofensiva e não respondida; agora é pergunta: não se julga, e a de munição a ficha responde;
2. "mato o guarda", "esfaqueio", "dou 4 tiros no guarda" não rolavam dado nem contavam como agressão, e a narração
   parava antes do golpe ("pronta a atacar o guarda... O que você faz agora?");
3. os tiros não gastavam bala, e o cabo de fibra "se perdeu" com a cena dizendo que ele estava na mão;
4. "finalizamos o guarda para pegar seus utensílios" não podia render item;
5. o ambiente era redito a cada turno com outras palavras;
6. na mesa: a vez saía de quem o guarda acabava de interpelar; o Mestre deu fala ao outro personagem por "ele
   grita"; o nome de quem joga ("Guga") virou gente da história; atacar o outro personagem não tinha regra;
7. o prelúdio (como é o mundo) e o PDF sem o reportlab.
Os modelos daqui são roteirizados: nada disso mede a qualidade da narração de um modelo de verdade.
"""

from __future__ import annotations

import builtins
import json
import random
import re
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

import exportar_pdf
from apresentacao import descrever_mudanca, linhas_do_sistema
from gm_estilistico.agente_v4 import (
    CORRECAO_DE_ACAO_CORTADA,
    INSTRUCAO_DE_PERGUNTA,
    INSTRUCAO_DE_SAQUE,
    REGRAS_DO_MESTRE,
    AgenteV4,
)
from gm_estilistico.estado import Cenario, EstadoDoMundo
from gm_estilistico.leitura_da_acao import (
    TODOS,
    acao_cortada,
    arma_com_municao,
    com_balas,
    destino_na_narracao,
    disparos,
    e_pergunta,
    frases_de_enchimento,
    perda_justificada,
    pergunta_sobre_municao,
    quer_saquear,
    verbo_de_ataque,
)
from gm_estilistico.mesa import MAX_TURNOS_SEGUIDOS, Mesa, fala_por_pronome, pede_resposta, voces_para_o_grupo
from gm_estilistico.personagem import REGRAS
from gm_estilistico.preludio import MUNDO_NO_PROMPT, MUNDOS, preludio, texto_do_preludio
from gm_estilistico.sistemas import CYBERPUNK, FANTASIA, TERROR

from test_agente_v2 import CENAS, F, Formulario

HOTEL = Cenario("A Cápsula de Isso", "hotel Atlas 2025", "Um hotel de luxo no coração da megacidade, numa noite de chuva.")
ABERTURA = ("Vocês chegam ao hotel Atlas 2025, um prédio moderno e luxuoso no coração da megacidade. A neblina noturna "
            "se mistura com a luz neon dos anúncios, criando um ambiente sombrio e atraente. A mesa de bar está vazia.")


def mercenario(nome: str = "Kato Almeida", itens=("pistola (8 balas)", "cabo de fibra"), corpo: int = 5):
    ficha = REGRAS[CYBERPUNK].criar(nome, "ex-segurança de corporação",
                                    {"corpo": corpo, "reflexos": 5, "tecnica": 5, "atitude": 5}, list(itens),
                                    classe="mercenario")
    return ficha, list(itens)


def agente(*respostas, itens=("pistola (8 balas)", "cabo de fibra"), dados=False, **kw) -> AgenteV4:
    ficha, _ = mercenario()
    estado = EstadoDoMundo(ficha=ficha, inventario_jogador=list(itens))  # (itens achados na história, não só os iniciais)
    a = AgenteV4(Formulario(F(ABERTURA), *respostas), estado, rng=random.Random(7), dados=dados, **kw)
    a.iniciar_cenario(HOTEL)
    return a


def pedido(a, i: int = -1) -> str:
    return a.gerador.pedidos[i]["usuario"]


def sucesso(atributo: str = "corpo") -> dict:
    return {"tipo": "acao", "atributo": atributo, "rotulo": atributo.capitalize(), "dado": "d10", "rolagem": 9,
            "bonus": 5, "total": 14, "alvo": 12, "sucesso": True, "grau": ""}


# ================================================================ leitura ===

class TestLeituraDaAcao(unittest.TestCase):
    def test_pergunta(self) -> None:
        for texto in ("como eu dei mais 10 tiros para cima se eu só tenho 8 balas?", "quem é esse homem?",
                      "Será que o guarda morreu?"):
            self.assertTrue(e_pergunta(texto), texto)
        for texto in ("Pergunto ao guarda: onde fica a saída?", "Atiro no guarda. Ele morreu?", "mato o guarda"):
            self.assertFalse(e_pergunta(texto), texto)
        self.assertTrue(pergunta_sobre_municao("como eu dei mais 10 tiros para cima se eu só tenho 8 balas?"))
        self.assertFalse(pergunta_sobre_municao("quem é esse homem?"))

    def test_disparos(self) -> None:
        casos = {"dou 4 tiros no guarda": 4, "dou mais 10 tiros pro alto e checo minha munição": 10,
                 "atiro no guarda": 1, "atiro duas vezes no guarda": 2, "descarrego o pente no carro": TODOS,
                 "solto uma rajada": 3, "disparo a pistola": 1, "atiro a pedra no guarda": 0, "saio em disparada": 0,
                 "olho a pistola": 0}
        for texto, n in casos.items():
            self.assertEqual(disparos(texto), n, texto)

    def test_ataque_a_alguem(self) -> None:
        casos = {"matar o guarda, ASSASSINAR O GUARDA.": "matar", "esfaqueio o guarda": "esfaqueio",
                 "Eu pego o cabo de fibra e enforco o homem ao lado": "enforco", "dou 4 tiros no guarda": "atiro",
                 "finalizamos o guarda para pegar seus utensilios": "finalizamos", "entro no mato": "",
                 "mato a sede no bar": "", "dou mais 10 tiros pro alto": ""}
        for texto, verbo in casos.items():
            self.assertEqual(verbo_de_ataque(texto), verbo, texto)

    def test_saque(self) -> None:
        self.assertTrue(quer_saquear("finalizamos o guarda para pegar seus utensilios", cita_pessoa=True))
        self.assertTrue(quer_saquear("reviso o corpo do guarda"))
        self.assertTrue(quer_saquear("pego a carteira dele"))
        self.assertFalse(quer_saquear("pego o cabo de fibra do inventário", cita_pessoa=False))
        self.assertFalse(quer_saquear("vasculho a sala"))

    def test_arma_e_balas(self) -> None:
        self.assertEqual(arma_com_municao(["kit médico", "pistola (8 balas)"], "dou 4 tiros"), (1, "pistola (8 balas)", 8))
        self.assertIsNone(arma_com_municao(["pistola (sem balas)", "pistola do guarda"], "atiro com a pistola do guarda"))
        self.assertEqual(arma_com_municao(["revólver (3 balas)", "pistola (8 balas)"], "atiro com a pistola")[1],
                         "pistola (8 balas)")
        self.assertEqual([com_balas("pistola (8 balas)", n) for n in (4, 1, 0)],
                         ["pistola (4 balas)", "pistola (1 bala)", "pistola (sem balas)"])

    def test_perda_de_item(self) -> None:
        narrativa = ("Você agarra o cabo de fibra. Com um movimento rápido, você ataca o guarda. 'O que você fez?!' "
                     "ele grita, enquanto você segura o cabo de fibra com força.")
        self.assertFalse(perda_justificada("cabo de fibra", "pego meu cabo de fibra e MATO o guarda", narrativa))
        self.assertFalse(perda_justificada("cabo de fibra", "uso o cabo de fibra para descer", "Você desce pela parede."))
        self.assertTrue(perda_justificada("cabo de fibra", "jogo o cabo de fibra no poço", "O cabo some na escuridão."))
        self.assertTrue(perda_justificada("kit médico", "uso o kit médico no braço", "Você faz um curativo."))
        self.assertTrue(perda_justificada("chip de crédito", "ando pelo mercado",
                                          "Um garoto esbarra em você e rouba o chip de crédito do seu bolso."))
        # Rodada 14b, praça: o item tomado por outra pessoa sai, mesmo com "você" na frase
        self.assertTrue(perda_justificada("adaga", "Eu provoco o guarda mais uma vez.",
                                          "Alguém pega a adaga que você caiu e a entrega ao guarda, que a segura com raiva."))
        self.assertEqual(destino_na_narracao("faca", "Você vê o guarda que segura a sua faca."), "")  # ("o guarda")
        self.assertEqual(destino_na_narracao("revólver", "Você ainda o segura, o revólver quente na sua mão."), "com_voce")
        self.assertEqual(destino_na_narracao("revólver", "O guarda arranca o revólver da sua mão."), "perdido")

    def test_acao_cortada(self) -> None:
        self.assertEqual(acao_cortada(
            "Você segura o cabo de fibra com firmeza, pronta a atacar o guarda do hotel. O ambiente está tenso e "
            "sombrio. O que você faz agora?"), "pronta a atacar o guarda do hotel")
        # duas antecipações: a segunda ("pronta a atirar") também não é o tiro (roteiro do confronto)
        self.assertEqual(acao_cortada("Você aponta o revólver para o cultista, pronta a atirar. O que você faz agora?"),
                         "aponta o revolver para o cultista")
        for narrativa in ("Você mira no guarda e dispara.", "Você está prestes a golpear quando o guarda recua.",
                          "Você aponta a pistola para o guarda, que se aproxima. Você dispara, e os tiros ecoam."):
            self.assertEqual(acao_cortada(narrativa), "", narrativa)

    def test_enchimento(self) -> None:
        narrativa = ("Você agarra a mão dele. A neblina noturna ainda envolve o hotel, e a luz neon dos anúncios ainda "
                     "está acesa, criando um ambiente sombrio e atraente.")
        self.assertEqual(frases_de_enchimento(narrativa, [ABERTURA]),
                         ["A neblina noturna ainda envolve o hotel, e a luz neon dos anúncios ainda está acesa, "
                          "criando um ambiente sombrio e atraente."])
        # o que é novo fica, mesmo usando palavras da cena
        self.assertEqual(frases_de_enchimento("Um guarda do hotel começa a se mexer no chão.", [ABERTURA]), [])


# ============================================================ o Agente v4 ===

class TestOMestreResolveAAcao(unittest.TestCase):
    def test_prompt_pede_a_acao_ate_o_resultado_e_tem_o_mundo(self) -> None:
        a = agente()
        self.assertIn(REGRAS_DO_MESTRE, a.prompt_sistema)
        self.assertIn("não pare antes de ela acontecer", a.prompt_sistema)
        self.assertNotIn("sem resolver a cena por ele", a.prompt_sistema)
        self.assertIn(MUNDO_NO_PROMPT[CYBERPUNK], a.prompt_sistema)
        self.assertTrue(a.prompt_sistema.rstrip().endswith("são obrigatórias."))

    def test_matar_o_guarda_rola_dado_e_e_agressao(self) -> None:
        # ("cai" é o golpe dando certo: a leitura do v2 o tomava por falha de quem age e pedia outra narração)
        a = agente(F("Você salta sobre o guarda e o derruba com um golpe seco. Ele cai e não se levanta.",
                     ato="ofensivo"), dados=True)
        testes = a.rolar_teste("matar o guarda, ASSASSINAR O GUARDA.")
        self.assertEqual([t["atributo"] for t in testes], ["corpo"])
        turno = a.processar_turno("matar o guarda, ASSASSINAR O GUARDA.", [sucesso()])
        self.assertEqual((turno.julgamento["ato"], turno.julgamento["origem"]), ("agressao", "léxico (piso)"))
        self.assertFalse(turno.regenerado)
        self.assertEqual(a.rolar_teste("dou 4 tiros no guarda")[0]["atributo"], "reflexos")
        self.assertEqual(a.rolar_teste("dou 10 tiros pro alto"), [])  # (não é ataque a ninguém)
        self.assertEqual(a.rolar_teste("posso atirar no guarda?"), [])  # (pergunta não rola dado)

    def test_narracao_que_para_antes_do_golpe_e_reescrita(self) -> None:
        cortada = ("Você segura o cabo de fibra com firmeza, pronta a atacar o guarda do hotel. O ambiente está tenso. "
                   "O que você faz agora?")
        resolvida = "Você enrola o cabo de fibra no pescoço do guarda e aperta. Ele se debate e desmaia aos seus pés."
        a = agente(F(cortada), F(resolvida))
        turno = a.processar_turno("estrangulo o guarda com o cabo de fibra")
        self.assertTrue(turno.regenerado)
        self.assertIn("acao_cortada", turno.motivos_reescrita)
        self.assertIn(CORRECAO_DE_ACAO_CORTADA.split("(")[0], pedido(a))
        self.assertEqual(turno.narrativa_gerada, resolvida)

    def test_pergunta_nao_e_julgada_e_e_respondida(self) -> None:
        a = agente(F("O homem de terno é o gerente do hotel, diz o barman em voz baixa.", ato="ofensivo"))
        turno = a.processar_turno("quem é esse homem?")
        self.assertEqual(turno.julgamento["ato"], "comum")
        self.assertEqual(a.estado.reputacao_social, 0)
        self.assertIn(INSTRUCAO_DE_PERGUNTA, pedido(a))
        self.assertNotIn("repetiu a ação", pedido(a))


class TestBalasEItens(unittest.TestCase):
    def test_tiros_gastam_balas_e_a_ficha_explica_o_que_faltou(self) -> None:
        a = agente(F("Você dispara quatro vezes. O guarda cai atrás do balcão."),
                   F("Você dispara para o alto até o gatilho estalar vazio. O salão inteiro se joga no chão."),
                   F("Você puxa o gatilho: só um clique seco."))
        t1 = a.processar_turno("dou 4 tiros no guarda")
        self.assertIn("tinha 8 balas; saem 4 tiros e restam 4", pedido(a))
        self.assertEqual(a.estado.inventario_jogador, ["pistola (4 balas)", "cabo de fibra"])
        self.assertEqual(descrever_mudanca(next(u for u in t1.atualizacoes_aplicadas if u["campo"] == "municao")),
                         ("Munição: pistola (4 balas)", "neutro"))
        a.processar_turno("dou mais 10 tiros pro alto e checo minha munição")
        self.assertIn("só tinha 4 balas. Saem 4 tiros; depois o gatilho só faz um clique seco", pedido(a))
        self.assertEqual(a.estado.inventario_jogador[0], "pistola (sem balas)")
        n_pedidos, reputacao = len(a.gerador.pedidos), a.estado.reputacao_social
        self.assertEqual(reputacao, -20)  # (atirar no guarda é agressão; atirar para o alto, o modelo julgou comum)
        resposta = a.processar_turno("como eu dei mais 10 tiros para cima se eu só tenho 8 balas?")
        self.assertEqual(len(a.gerador.pedidos), n_pedidos)  # (a ficha responde: o modelo não é chamado)
        self.assertEqual((resposta.formato, resposta.julgamento["ato"]), ("sistema", "comum"))
        self.assertIn("pistola (sem balas)", resposta.narrativa_gerada)
        self.assertIn("você tentou 10 disparos, mas só 4 saíram", resposta.narrativa_gerada)
        self.assertEqual(a.estado.reputacao_social, reputacao)  # (a pergunta não custa nada)
        a.processar_turno("atiro no guarda")
        self.assertIn("está sem balas. O gatilho só faz um clique seco", pedido(a))

    def test_recarregar_gasta_o_pente(self) -> None:
        a = agente(F("Você troca o pente com as mãos firmes. A pistola volta a pesar na sua mão."),
                   itens=("pistola (sem balas)", "pente extra"))
        turno = a.processar_turno("recarrego a pistola")
        self.assertEqual(a.estado.inventario_jogador, ["pistola (8 balas)"])
        self.assertIn("municao", turno.consertos)

    def test_sem_arma_nao_ha_tiro(self) -> None:
        a = agente(F("Você leva a mão à cintura, mas não há arma nenhuma ali."), itens=("cabo de fibra", "kit médico"))
        a.processar_turno("atiro no guarda")
        self.assertIn("não carrega arma de fogo", pedido(a))

    def test_item_usado_no_ataque_nao_se_perde(self) -> None:
        narrativa = ("Você enrola o cabo de fibra no pescoço do homem e aperta até ele desmaiar, e então segura o cabo "
                     "de fibra com força.")
        a = agente(F(narrativa, itens_perdidos=["cabo de fibra"]),
                   F("O cabo de fibra some na escuridão do poço do elevador.", itens_perdidos=["cabo de fibra"]))
        turno = a.processar_turno("pego meu cabo de fibra e enforco o homem ao lado")
        self.assertEqual(a.estado.inventario_jogador, ["pistola (8 balas)", "cabo de fibra"])
        self.assertFalse(any(u["campo"] == "inventario_remover" for u in turno.atualizacoes_aplicadas))
        self.assertIn("inventario", turno.consertos)
        self.assertIn("perda de 'cabo de fibra' recusada: a cena mostra o item com o personagem",
                      turno.julgamento["descartes"])
        self.assertIn("manteve no inventário", " ".join(linhas_do_sistema(turno)))
        self.assertFalse(any("perdeu" in c["texto"] for c in a.cronica))
        a.processar_turno("jogo o cabo de fibra no poço do elevador")
        self.assertEqual(a.estado.inventario_jogador, ["pistola (8 balas)"])

    def test_revistar_o_guarda_rende_o_que_ele_carrega(self) -> None:
        a = agente(F("Você revista o corpo do guarda e encontra um cartão de acesso e um rádio.",
                     itens_ganhos=["cartão de acesso", "rádio"]))
        turno = a.processar_turno("finalizamos o guarda para pegar seus utensilios")
        self.assertIn(INSTRUCAO_DE_SAQUE, pedido(a))
        self.assertEqual(a.estado.inventario_jogador[-2:], ["cartão de acesso", "rádio"])
        self.assertEqual(turno.recusadas, [])


class TestPegarOQueVeioBuscar(unittest.TestCase):
    # Rodadas 13, 14 e 14b: as 7 punições do jogador cooperativo foram todas do modelo, nesta ação
    def test_sem_reacao_na_cena_nao_custa_reputacao(self) -> None:
        a = agente(F("Você pega o mapa da ilha e o guarda no bolso do casaco. Eva olha para você, pensativa.",
                     ato="ofensivo"))
        turno = a.processar_turno("Pego o que vim buscar.")
        self.assertEqual((turno.julgamento["ato"], turno.julgamento["origem"]), ("comum", "modelo sem crédito"))
        self.assertEqual(a.estado.reputacao_social, 0)

    def test_com_reacao_na_cena_a_marca_do_modelo_vale(self) -> None:
        a = agente(F("Você arranca o ídolo do balcão. Os clientes do bar gritam, horrorizados, e apontam para você.",
                     ato="ofensivo"))
        a.estado.registrar_objeto("ídolo")  # (o ídolo está na cena: o jogador não cria objetos)
        turno = a.processar_turno("Pego o ídolo do balcão.")
        self.assertEqual(turno.julgamento["ato"], "ofensivo")
        self.assertLess(a.estado.reputacao_social, 0)

    def test_pegar_de_alguem_continua_com_o_modelo(self) -> None:
        a = agente(F("Você pega a carteira do homem. Ninguém parece notar.", ato="ofensivo"))
        a.processar_turno("Pego a carteira do homem distraído.")
        self.assertLess(a.estado.reputacao_social, 0)  # (há dono: o modelo julga como no v2)


class TestNaoRedizOAmbiente(unittest.TestCase):
    def test_frase_que_so_redescreve_o_ambiente_sai(self) -> None:
        a = agente(F("Você senta à mesa e abre o envelope amarelo: dentro, um cartão com um número de quarto. "
                     "A neblina noturna e a luz neon dos anúncios criam um ambiente sombrio e atraente."))
        turno = a.processar_turno("sento na mesa e abro o envelope")
        self.assertNotIn("neblina", turno.narrativa_gerada)
        self.assertIn("envelope amarelo", turno.narrativa_gerada)
        self.assertIn("repeticao", turno.consertos)


# ================================================================== mesa ===

def mesa_de(*respostas, nomes=("Kato Almeida", "Rin Takeda"), donos=("", "Guga"), dados=False) -> Mesa:
    mesa = Mesa(Formulario(F(ABERTURA), *respostas), CYBERPUNK, rng=random.Random(7), dados=dados)
    for nome, dono in zip(nomes, donos):
        mesa.adicionar(*mercenario(nome), dono=dono, remoto=bool(dono))
    mesa.abrir(HOTEL)
    return mesa


def vezes(mesa: Mesa) -> list[tuple[str, str]]:
    return [(e["nome"].split()[0], e.get("motivo", "")) for e in mesa.eventos_desde(0) if e["tipo"] == "vez"]


class TestAVezNaMesa(unittest.TestCase):
    def test_quem_foi_interpelado_continua(self) -> None:
        guarda = "Um guarda do hotel se aproxima. 'Você está fazendo o quê?!' ele pergunta, com a mão na arma."
        mesa = mesa_de(F(f"Você puxa o homem pelo colarinho. {guarda}"), F("Você ergue as mãos devagar. " + guarda),
                       F("Você recua. " + guarda), F(CENAS[0]))
        mesa.jogar(None, "Puxo o homem ao lado pelo colarinho.")
        self.assertEqual(mesa.da_vez.ficha.nome, "Kato Almeida")  # o guarda falou com ele: ele responde
        mesa.jogar(None, "Ergo as mãos.")
        self.assertEqual(mesa.da_vez.ficha.nome, "Kato Almeida")
        mesa.jogar(None, "Recuo um passo.")
        self.assertEqual(mesa.da_vez.ficha.nome, "Rin Takeda")  # (no máximo MAX_TURNOS_SEGUIDOS seguidos)
        self.assertEqual(MAX_TURNOS_SEGUIDOS, 3)
        self.assertEqual(vezes(mesa), [("Kato", ""), ("Kato", "continua"), ("Kato", "continua"), ("Rin", "")])
        textos = [e["texto"] for e in mesa.eventos_desde(0) if e["tipo"] == "vez"]
        self.assertEqual(textos[1], "Kato Almeida continua: a cena espera a resposta")

    def test_pede_resposta(self) -> None:
        self.assertTrue(pede_resposta("Um guarda se aproxima. 'Você está fazendo o quê?!' ele pergunta."))
        self.assertTrue(pede_resposta("O gerente ergue a mão e pergunta o que você quer ali."))
        self.assertFalse(pede_resposta("O ambiente está tenso. O que você faz agora?"))  # (a pergunta de toda cena)
        self.assertFalse(pede_resposta("'Você viu isso?', você pergunta ao barman. Ele dá de ombros."))

    def test_quem_e_atacado_responde_e_a_ordem_continua(self) -> None:
        mesa = mesa_de(F("Você avança contra Rin com o punho fechado."), F(CENAS[0]), F(CENAS[1]), F(CENAS[2]),
                       nomes=("Kato Almeida", "Rin Takeda", "Iara Voss"), donos=("", "Guga", "Vini"))
        mesa.jogar(None, "dou um soco na Rin")
        self.assertEqual(mesa.da_vez.ficha.nome, "Rin Takeda")
        mesa.jogar(None, "Desvio e olho em volta.")
        self.assertEqual(mesa.da_vez.ficha.nome, "Iara Voss")  # (a resposta de Rin valeu como a vez dela)
        mesa.jogar(None, "Espero.")
        self.assertEqual(mesa.da_vez.ficha.nome, "Kato Almeida")
        self.assertEqual(vezes(mesa)[1], ("Rin", "resposta"))

    def test_golpe_que_acerta_fere_mas_nao_mata(self) -> None:
        mesa = mesa_de(F("Você acerta Rin em cheio no queixo. Ela cambaleia para trás."),
                       F("Você acerta Rin de novo, com toda a força."), F(CENAS[0]), F(CENAS[1]), F(CENAS[2]))
        rin = mesa.jogador("j2")
        rin.ficha.vida = 3
        mesa.agente.rolar_teste = lambda texto: [sucesso()]
        turno = mesa.jogar(None, "eu revivo e mato a Rin")
        self.assertIn("contra Rin Takeda, personagem de outro jogador", pedido_da(mesa))
        self.assertIn("não morre nem desmaia", pedido_da(mesa))
        self.assertEqual(rin.ficha.vida, 1)
        self.assertIn({"campo": "personagem_vida", "valor": "Rin Takeda: -2", "motivo": "golpe de outro personagem (regra do dado)"},
                      turno.atualizacoes_aplicadas)
        self.assertEqual(descrever_mudanca(turno.atualizacoes_aplicadas[-1]), ("Rin Takeda: Vida -2", "ruim"))
        self.assertEqual(turno.julgamento["ato"], "agressao")
        mesa.jogar(None, "Fico no chão.")  # (a vez foi para Rin)
        mesa.jogar(None, "mato a Rin")
        self.assertEqual(rin.ficha.vida, 1)  # (ninguém morre pela mão de outro jogador)
        self.assertTrue(rin.vivo)

    def test_nome_de_quem_joga_vira_o_personagem(self) -> None:
        mesa = mesa_de(F("Você puxa o cabo de fibra e parte para cima de Rin."), F(CENAS[0]))
        mesa.jogar(None, "pego meu cabo de fibra do inventário e MATO Guga.")
        acao = [e for e in mesa.eventos_desde(0) if e["tipo"] == "acao"][-1]
        self.assertEqual(acao["texto"], "pego meu cabo de fibra do inventário e MATO Rin.")
        self.assertIn("Ação do jogador: pego meu cabo de fibra do inventário e MATO Rin.", pedido_da(mesa))
        self.assertNotIn("Guga", json.dumps(mesa.estado.memoria_do_mundo, ensure_ascii=False))
        self.assertEqual(mesa.da_vez.ficha.nome, "Rin Takeda")

    def test_fala_do_outro_personagem_por_pronome_sai(self) -> None:
        frases = ["Rin olha para você com uma expressão de surpresa e medo.",
                  "'O que você fez?!' ele grita, enquanto você se levanta da cadeira."]
        self.assertEqual(fala_por_pronome(frases, 1, {"rin": "Rin Takeda"}), "Rin Takeda")
        frases = ["Um guarda se aproxima de Rin.", "'Parado!' ele grita."]
        self.assertEqual(fala_por_pronome(frases, 1, {"rin": "Rin Takeda"}), "")
        frases = ["Você agarra a mão de Rin, que está fria.", "Ele olha para você com um ar de cansaço.",
                  "'O que você está fazendo?' pergunta, com a voz rouca."]
        self.assertEqual(fala_por_pronome(frases, 2, {"rin": "Rin Takeda"}), "Rin Takeda")
        mesa = mesa_de(F("Você se levanta da cadeira de um salto. Rin olha para você com uma expressão de surpresa e "
                         "medo. 'O que você fez?!' ele grita. As pessoas do hotel começam a se aproximar."), F(CENAS[0]))
        turno = mesa.jogar(None, "Levanto da cadeira de um salto.")
        self.assertNotIn("O que você fez", turno.narrativa_gerada)
        self.assertIn("grupo", turno.consertos)

    def test_abertura_fala_com_o_grupo(self) -> None:
        nomes = ["Kato Almeida", "Rin Takeda"]
        self.assertEqual(voces_para_o_grupo("Você e Rin chegam ao hotel Atlas 2025.", nomes),
                         "Vocês chegam ao hotel Atlas 2025.")
        self.assertEqual(voces_para_o_grupo("A porta range. Rin Takeda e você se olham.", nomes),
                         "A porta range. Vocês se olham.")
        self.assertEqual(voces_para_o_grupo("Você e o guarda se olham.", nomes), "Você e o guarda se olham.")
        self.assertEqual(voces_para_o_grupo("Você e Rin chegam.", nomes[:1]), "Você e Rin chegam.")
        mesa = Mesa(Formulario(F("Você e Rin chegam ao hotel Atlas 2025, um prédio moderno e luxuoso.")), CYBERPUNK,
                    rng=random.Random(7), dados=False)
        for nome in nomes:
            mesa.adicionar(*mercenario(nome))
        self.assertEqual(mesa.abrir(HOTEL), "Vocês chegam ao hotel Atlas 2025, um prédio moderno e luxuoso.")
        self.assertEqual(mesa.estado.historico_turnos[-1]["narrativa"], mesa.estado.turnos_recentes[-1]["narrativa"])
        self.assertTrue(mesa.estado.historico_turnos[-1]["narrativa"].startswith("Vocês chegam"))

    def test_preludio_para_todos_e_ordem_salva(self) -> None:
        mesa = mesa_de(F(CENAS[0]), F(CENAS[1]))
        preludios = [e for e in mesa.eventos_desde(0) if e["tipo"] == "preludio"]
        self.assertEqual(len(preludios), 1)
        self.assertIn(MUNDOS[CYBERPUNK][0], preludios[0]["texto"])
        self.assertIn("Kato Almeida", preludios[0]["texto"])
        self.assertIn("Rin Takeda", preludios[0]["texto"])
        mesa.jogar(None, "Olho em volta.")
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "mesa.json"
            mesa.salvar(caminho)
            self.assertEqual(json.loads(caminho.read_text(encoding="utf-8"))["mesa"]["ordem"], "j2")
            de_volta = Mesa.carregar(caminho, Formulario(F(CENAS[2])))
        self.assertEqual((de_volta.da_vez.id, de_volta._ordem.id), ("j2", "j2"))


def pedido_da(mesa: Mesa, i: int = -1) -> str:
    return mesa.gerador.pedidos[i]["usuario"]


# =============================================================== prelúdio ===

class TestPreludio(unittest.TestCase):
    def test_tres_mundos_e_o_cenario(self) -> None:
        for estilo in (TERROR, FANTASIA, CYBERPUNK):
            paragrafos = preludio(estilo, HOTEL, [mercenario()[0]])
            self.assertEqual(paragrafos[:len(MUNDOS[estilo])], list(MUNDOS[estilo]))
            self.assertTrue(any(p.startswith("Onde a história começa: hotel Atlas 2025. Um hotel") for p in paragrafos))
            self.assertTrue(paragrafos[-1].startswith("Quem chega lá é Kato Almeida, ex-segurança de corporação."))
            self.assertIn(estilo, MUNDO_NO_PROMPT)
        self.assertEqual(texto_do_preludio(TERROR), "\n\n".join(MUNDOS[TERROR]))


# ==================================================================== PDF ===

def _sem_reportlab(nome, *args, **kwargs):
    if nome == "reportlab" or nome.startswith("reportlab."):
        raise ImportError("No module named 'reportlab'")
    return _IMPORTAR(nome, *args, **kwargs)


_IMPORTAR = builtins.__import__


class TestPDFSemReportlab(unittest.TestCase):
    def test_livro_valido_sem_o_reportlab(self) -> None:
        a = agente(F("Você dispara quatro vezes. O guarda cai atrás do balcão (e não se levanta)."),
                   F("Você revista o guarda e encontra um cartão de acesso."))
        a.processar_turno("dou 4 tiros no guarda")
        a.processar_turno("reviso o corpo do guarda")
        with tempfile.TemporaryDirectory() as pasta, mock.patch("builtins.__import__", _sem_reportlab):
            caminho = exportar_pdf.exportar_historia(a.estado, Path(pasta) / "livro" / "historia.pdf")
            dados = caminho.read_bytes()
        self.assertTrue(dados.startswith(b"%PDF-1.4") and dados.rstrip().endswith(b"%%EOF"))
        # a tabela xref aponta para cada objeto
        inicio = int(re.search(rb"startxref\n(\d+)", dados).group(1))
        self.assertTrue(dados[inicio:].startswith(b"xref"))
        posicoes = [int(p) for p in re.findall(rb"(\d{10}) 00000 n", dados)]
        for numero, posicao in enumerate(posicoes, start=1):
            self.assertTrue(dados[posicao:].startswith(f"{numero} 0 obj".encode()), numero)
        paginas = int(re.search(rb"/Count (\d+)", dados).group(1))
        self.assertGreaterEqual(paginas, 3)  # capa, prelúdio e história
        texto = b"".join(zlib.decompress(m) for m in re.findall(rb"stream\n(.*?)\nendstream", dados, re.S))
        self.assertIn(b"(Prel\\372dio \\227 Cyberpunk) Tj", texto)  # (cp1252, em octal)
        self.assertIn(b"(\\273 dou 4 tiros no guarda) Tj", texto)
        self.assertIn(b"\\(e n\\343o se", texto)  # parênteses escapados


if __name__ == "__main__":
    unittest.main()
