"""
Quem vai junto com o personagem (Agente v4, item 11; gm_estilistico/memoria.py, "A COMPANHIA")
===============================================================================================
O que estes testes garantem:
1. a leitura das narrações marca quem vai junto só quando a frase diz com todas as letras (os casos são frases
   reais das Rodadas 13 a 14d, llama3.2:3b) e não marca as frases parecidas que não dizem isso;
2. no v4, quem acompanha o personagem está onde ele está: o prompt diz que viaja junto, em vez de "ficou em X",
   até a cena a deixar para trás ou passar JANELA_DA_COMPANHIA turnos sem aparecer;
3. a ação do jogador também leva alguém junto ("sigo o velho") ou o deixa ("deixo Eva na taverna");
4. o v3 não muda (ninguém é marcado nele).
O que eles NÃO garantem: que o modelo de verdade mantenha a pessoa na cena. Isso só a medição diz.
"""

from __future__ import annotations

import unittest

from gm_estilistico.agente_v3 import AgenteV3
from gm_estilistico.memoria import JANELA_DA_COMPANHIA, RegistroDePessoas, marcas_da_acao

from test_agente_v2 import F
from test_agente_v4 import agente, usuario

APRESENTA = "Uma mulher chamada Eva olha para você. Marta, a criada da torre, acende uma vela."


def marcas_de(*narracoes: str, local: str = "torre") -> list[list[tuple[str, str]]]:
    """As marcas de cada narração, lidas em sequência (a primeira apresenta Eva e Marta)."""
    r = RegistroDePessoas()
    r.observar(APRESENTA, 1, local, quem_joga="Beatriz Lobo", excluir=("Beatriz Lobo",))
    saida = []
    for n, narracao in enumerate(narracoes, start=2):
        m: list = []
        r.observar(narracao, n, local, quem_joga="Beatriz Lobo", excluir=("Beatriz Lobo",), marcas=m)
        saida.append([(p.nome or p.rotulo, tipo) for p, tipo in m])
    return saida


class TestLeituraDaCompanhia(unittest.TestCase):
    def test_frases_que_levam_junto(self) -> None:
        casos = {  # (frases das Rodadas 14b e 14d, com os nomes desta partida)
            "Você se levanta e segue Eva e o médico pela porta da taverna.": [("Eva", "vai"), ("o médico", "vai")],
            "Eva o leva em direção a uma pequena cabana no interior da ilha.": [("Eva", "vai")],
            "Eva se levanta e o segue até uma janela aberta.": [("Eva", "vai")],
            "Marta o puxa pela torre, subindo as escadas estreitas.": [("Marta", "vai")],
            "Você continua a caminhar em direção ao Jardim, com Marta ao seu lado.": [("Marta", "vai")],
            "Marta se levanta e diz: 'Acho que é melhor que você me siga.'": [("Marta", "vai")],
            "Eva se vira para você e diz: 'Você precisa me levar com você.'": [("Eva", "vai")],
            "Eva olha para você e diz: 'Eu não posso deixar que você vá sozinho.'": [("Eva", "vai")],
            "Você e Eva descem a escada estreita.": [("Eva", "vai")],
            "Você continua a caminhar pela praia, seguido por Eva, que mantém distância.": [("Eva", "vai")],
        }
        for frase, esperado in casos.items():
            with self.subTest(frase=frase):
                self.assertEqual(marcas_de(frase)[0], esperado)

    def test_frases_que_deixam_para_tras(self) -> None:
        casos = {
            "Marta se despede e volta para a torre.": [("Marta", "fica")],
            "Com essas palavras, Marta desaparece na escuridão.": [("Marta", "fica")],
            "Eva olha para você e diz: 'Eu não posso continuar.'": [("Eva", "fica")],
            "Eva fica para trás, esperando.": [("Eva", "fica")],
            "Eva jaz no chão, imóvel.": [("Eva", "fica")],
        }
        for frase, esperado in casos.items():
            with self.subTest(frase=frase):
                self.assertEqual(marcas_de(frase)[0], esperado)

    def test_frases_parecidas_que_nao_dizem_nada(self) -> None:
        # (as três primeiras eram leituras erradas da primeira versão da regra, nas Rodadas 13, 14b e 14d)
        for frase in ("Eva continua a conversar com você, sem notar nada.",
                      "Eva volta a servir as bebidas.",
                      "Eva volta a olhar para você.",
                      "Eva olha para você e segue o guarda com os olhos.",
                      "Eva está sentada ao seu lado, bebendo.",
                      "Eva se volta para você.",
                      "Marta diz: 'Vamos, conte-me tudo.'"):
            with self.subTest(frase=frase):
                self.assertEqual(marcas_de(frase)[0], [])

    def test_acao_do_jogador(self) -> None:
        r = RegistroDePessoas()
        r.observar(APRESENTA, 1, "torre", quem_joga="Beatriz Lobo", excluir=("Beatriz Lobo",))
        eva = next(p for p in r.pessoas if p.nome == "Eva")
        self.assertEqual(marcas_da_acao("Levo Eva comigo.", [eva], []), [(eva, "vai")])
        self.assertEqual(marcas_da_acao("Deixo Eva na taverna.", [eva], []), [(eva, "fica")])
        self.assertEqual(marcas_da_acao("Pergunto a Eva sobre Tomé.", [eva], []), [])
        self.assertEqual(marcas_da_acao("Levo a carta até Eva.", [eva], []), [])  # (Eva é a destinatária, não vai junto)
        self.assertEqual(marcas_da_acao("Sigo Eva até o cais.", [eva], []), [(eva, "vai")])
        self.assertEqual(marcas_da_acao("Me despeço de Eva.", [eva], [eva]), [(eva, "fica")])
        self.assertEqual(marcas_da_acao("Sigo sozinha pela trilha.", [], [eva]), [(eva, "fica")])

    def test_companhia_acaba_sem_aparecer(self) -> None:
        r = RegistroDePessoas()
        r.observar(APRESENTA, 1, "torre", quem_joga="Beatriz Lobo", excluir=("Beatriz Lobo",))
        eva = next(p for p in r.pessoas if p.nome == "Eva")
        r.registrar_companhia([(eva, "vai")], 2)
        r.seguir("cais")
        self.assertEqual((eva.acompanha, eva.onde), (2, "cais"))
        r.registrar_companhia([], 2 + JANELA_DA_COMPANHIA)
        self.assertEqual(eva.acompanha, 2)
        r.registrar_companhia([], 3 + JANELA_DA_COMPANHIA)
        self.assertEqual(eva.acompanha, 0)
        r.seguir("farol")
        self.assertEqual(eva.onde, "cais")  # ficou onde estava quando a companhia acabou


def _partida(classe=None):
    kw = {"classe": classe} if classe else {}
    return agente(F("Uma mulher chamada Eva enxuga um copo. 'Tomé esteve aqui', diz Eva.", local_atual="taverna"),
                  F("Você sai pela porta, e Eva o segue até o cais, onde as gaivotas gritam.", local_atual="cais"),
                  F("O farol se ergue sobre as pedras, apagado há anos.", local_atual="farol"),
                  F("O vento frio sopra do mar e assobia nas frestas da porta."),
                  **kw)


class TestQuemVaiJuntoNoPrompt(unittest.TestCase):
    def test_quem_segue_o_personagem_esta_onde_ele_esta(self) -> None:
        a = _partida()
        a.processar_turno("Digo que procuro meu irmão, Tomé.")
        a.processar_turno("Vou para o cais.")
        a.processar_turno("Vou para o farol.")  # (a narração não cita Eva: ela veio junto)
        a.processar_turno("Olho em volta.")
        prompt = usuario(a)
        self.assertRegex(prompt, r"Nesta cena agora:\n- Eva — está aqui; viaja junto desde o turno 2")
        self.assertNotIn("ficou em", prompt)
        self.assertEqual(a.ultima_memoria.get("acompanham"), ["Eva"])

    def test_quem_se_despede_fica(self) -> None:
        a = agente(F("Uma mulher chamada Eva enxuga um copo. 'Tomé esteve aqui', diz Eva.", local_atual="taverna"),
                   F("Você sai, e Eva o segue até o cais, onde as gaivotas gritam.", local_atual="cais"),
                   F("Eva se despede e volta para a taverna. O cais fica vazio."),
                   F("Você chega ao farol, apagado há anos.", local_atual="farol"),
                   F("O vento frio sopra do mar."))
        for acao in ("Digo que procuro meu irmão, Tomé.", "Vou para o cais.", "Espero.", "Vou para o farol.",
                     "Olho em volta."):
            a.processar_turno(acao)
        prompt = usuario(a)
        self.assertRegex(prompt, r"- Eva — ficou em cais")
        self.assertNotIn("viaja junto", prompt)

    def test_a_acao_leva_junto(self) -> None:
        a = agente(F("Uma mulher chamada Eva enxuga um copo. 'Tomé esteve aqui', diz Eva.", local_atual="taverna"),
                   F("Vocês saem para a noite fria e chegam ao cais.", local_atual="cais"),
                   F("As gaivotas gritam sobre os barcos."))
        a.processar_turno("Digo que procuro meu irmão, Tomé.")
        a.processar_turno("Levo Eva comigo até o cais.")
        a.processar_turno("Olho em volta.")
        self.assertRegex(usuario(a), r"- Eva — está aqui; viaja junto desde o turno 2")

    def test_o_v3_nao_muda(self) -> None:
        a = _partida(AgenteV3)
        for acao in ("Digo que procuro meu irmão, Tomé.", "Vou para o cais.", "Vou para o farol.", "Olho em volta."):
            a.processar_turno(acao)
        self.assertNotIn("viaja junto", usuario(a))
        self.assertTrue(all(p.acompanha == 0 for p in a.pessoas.pessoas))


if __name__ == "__main__":
    unittest.main()
