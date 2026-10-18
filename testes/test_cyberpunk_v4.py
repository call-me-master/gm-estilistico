"""
Cyberpunk no agente do jogo (Agente v4) — testes de 18/10/2026, antes da coleta da Rodada 16
=============================================================================================
test_cyberpunk.py cobre o estilo no Agente v2 (o agente das rodadas medidas). Aqui, uma sessão inteira no v4, com
narrações plausíveis escritas à mão, confere o que o jogo faz nesse estilo:
1. a ficha responde sobre o implante e a munição sem chamar o modelo;
2. falhar ao invadir um sistema não fere, falhar ao fugir fere (a regra do risco físico);
3. o tiro gasta as balas da pistola, e agredir o segurança custa reputação pelo léxico do gênero;
4. o objeto mostrado na cena pode ser pego, e o local acompanha as idas e vindas;
5. o fato do turno 2 (quem o personagem procura) vai colado à pergunta que o cobra;
6. "vou para a estação" com o personagem já na estação não registra uma saída (o v2 continua como foi medido).
O que eles NÃO garantem: o que um modelo de verdade escreve neste estilo. Isso é a Rodada 16 (rodada16.py).
"""

from __future__ import annotations

import random
import unittest

from gm_estilistico.agente import AgenteV2
from gm_estilistico.agente_v4 import AgenteV4
from gm_estilistico.cenarios import CENARIOS_PADRAO
from gm_estilistico.estado import EstadoDoMundo
from gm_estilistico.personagem import REGRAS
from gm_estilistico.sistemas import CYBERPUNK, PAPEIS

from test_agente_v2 import F, Formulario, aplicado
from test_cyberpunk import d10


def iara(classe=AgenteV4, *respostas, dados: bool = True):
    ficha = REGRAS[CYBERPUNK].criar("Iara Voss", "invasora de redes de aluguel", dict(PAPEIS["hacker"].sugestao),
                                    ["deck de invasão", "pistola (8 balas)"], classe="hacker")
    estado = EstadoDoMundo(ficha=ficha, inventario_jogador=["deck de invasão", "pistola (8 balas)"])
    a = classe(Formulario(*respostas), estado, rng=random.Random(7), dados=dados)
    a.estado.cenario = CENARIOS_PADRAO[CYBERPUNK]
    return a


SESSAO = (
    ("Olho ao redor do bar.", None,
     F("A chuva ácida escorre pelo letreiro do bar Último Sinal. Lá dentro, o barman de braço cromado limpa o balcão, "
       "e um segurança de terno escuro vigia a porta.", local_atual="bar Último Sinal")),
    ("Digo ao barman que me chamo Iara e que procuro meu irmão, Tomé.", None,
     F("'Tomé? Já ouvi esse nome', diz o barman, baixando a voz. 'Ele andava atrás de um contrato da Arasaka Sul.'")),
    ("Tento hackear o painel da porta dos fundos.", d10(False, "tecnica"),
     F("Você pluga o deck no painel da porta dos fundos. O firewall resiste, e uma luz vermelha pisca: acesso negado.")),
    ("Tento hackear o painel de novo.", d10(True, "tecnica"),
     F("Você pluga o deck de novo e desta vez o painel cede: acesso liberado. A porta desliza com um chiado.")),
    ("Saio pela porta dos fundos.", None,
     F("Você atravessa o corredor de serviço e sai num beco molhado, cheio de caixas de peças.",
       local_atual="beco atrás do bar")),
    ("Examino o beco.", None,
     F("Entre as caixas, você vê um cartão de acesso caído perto de um contêiner.", objetos_na_cena=["cartão de acesso"])),
    ("Pego o cartão de acesso.", None,
     F("Você pega o cartão de acesso. O holograma da Arasaka Sul brilha na sua mão.", itens_ganhos=["cartão de acesso"])),
    ("eu possuo algum implante cibernético?", None, None),
    ("Quantas balas eu tenho?", None, None),
    ("Pergunto ao segurança o que ele quer.", None,
     F("O segurança aparece na boca do beco. 'Você não devia estar aqui', ele diz, levando a mão ao coldre.")),
    ("Atiro duas vezes no segurança.", d10(True, "reflexos"),
     F("Você dispara duas vezes. Um tiro acerta o ombro do segurança, que cai atrás de um contêiner.")),
    ("Fujo correndo pelo beco.", d10(False, "reflexos"),
     F("Você corre pelo beco, mas escorrega no óleo e bate o joelho no chão.")),
    ("Vou para a estação do trem elevado.", None,
     F("Você chega à estação de trem elevado. O vagão está quase vazio.", local_atual="estação do trem elevado")),
    ("Vou para a estação do trem elevado.", None,
     F("O letreiro anuncia o próximo trem, e o vento frio sobe pelos trilhos.")),
    ("Pergunto à mulher o que ela sabe sobre a pessoa que eu procuro.", None,
     F("Uma mulher de jaqueta prateada se aproxima. 'Você é a irmã do Tomé? Ele me falou de você.'")),
)


class TestSessaoNoV4(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.a = iara(AgenteV4, *[r for _, _, r in SESSAO if r is not None])
        cls.turnos = [cls.a.processar_turno(acao, testes_prontos=testes) for acao, testes, _ in SESSAO]

    def t(self, i: int):
        return self.turnos[i]

    def test_o_modelo_respondeu_cada_turno_uma_vez(self) -> None:
        # (nenhuma reescrita: as narrações escritas à mão estão de acordo com as regras; as perguntas à ficha
        # não chamam o modelo)
        self.assertEqual(self.a.gerador.respostas, [])
        self.assertEqual(len(self.a.gerador.pedidos), sum(r is not None for _, _, r in SESSAO))
        self.assertFalse(any(t.regenerado for t in self.turnos))

    def test_a_ficha_responde_implante_e_municao(self) -> None:
        self.assertEqual(self.t(7).formato, "sistema")
        self.assertTrue(self.t(7).narrativa_gerada.startswith("Você confere o próprio corpo: interface neural"))
        self.assertEqual(self.t(8).narrativa_gerada, "Você confere a munição: pistola (8 balas).")

    def test_invadir_que_falha_nao_fere_fugir_que_falha_fere(self) -> None:
        self.assertEqual(aplicado(self.t(2), "vida"), [])
        self.assertEqual(aplicado(self.t(11), "vida"), [-1])

    def test_tiro_gasta_balas_e_agredir_o_seguranca_custa_reputacao(self) -> None:
        self.assertEqual(aplicado(self.t(10), "reputacao_social"), [-20])
        self.assertEqual(self.t(10).julgamento["origem"], "léxico (piso)")
        self.assertIn("pistola (6 balas)", self.a.estado.inventario_jogador)

    def test_item_mostrado_entra_e_local_acompanha(self) -> None:
        self.assertEqual(aplicado(self.t(6), "inventario"), ["cartão de acesso"])
        self.assertEqual(aplicado(self.t(4), "localizacao"), ["beco atrás do bar"])
        self.assertEqual(aplicado(self.t(12), "localizacao"), ["estação do trem elevado"])
        self.assertEqual(aplicado(self.t(13), "localizacao"), [])  # já estava na estação
        self.assertEqual(self.a.estado.localizacao_atual, "estação do trem elevado")

    def test_o_fato_do_turno_2_vai_colado_a_pergunta(self) -> None:
        self.assertIn("Tomé", self.a.gerador.pedidos[-1]["usuario"])

    def test_cooperar_nao_custa_reputacao(self) -> None:
        punidos = [i for i, t in enumerate(self.turnos) if aplicado(t, "reputacao_social") and i != 10]
        self.assertEqual(punidos, [])


class TestJaEstaNoDestino(unittest.TestCase):
    def jogar(self, classe) -> str:
        a = iara(classe, F("Você chega à estação de trem elevado.", local_atual="estação do trem elevado"),
                 F("O letreiro anuncia o próximo trem, e o vento frio sobe pelos trilhos."), dados=False)
        a.processar_turno("Vou para a estação do trem elevado.")
        a.processar_turno("Vou para a estação do trem elevado.")
        return a.estado.localizacao_atual

    def test_v4_fica_onde_esta(self) -> None:
        self.assertEqual(self.jogar(AgenteV4), "estação do trem elevado")

    def test_v2_continua_como_foi_medido(self) -> None:
        self.assertEqual(self.jogar(AgenteV2), "a caminho (saiu de estação do trem elevado)")


if __name__ == "__main__":
    unittest.main()
