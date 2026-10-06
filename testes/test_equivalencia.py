"""
Trava de equivalência: Terror Cósmico e Espada e Feitiçaria continuam se comportando como na revisão
que as Rodadas 12 e 13 mediram (ver testes/equivalencia.py). O que entrou depois (estilo novo, mesa
com vários jogadores, interface) não pode mudar um prompt, um julgamento nem um estado desses estilos.

Se este teste falhar depois de uma mudança que DEVERIA alterar o comportamento medido, leia o texto
no topo de testes/equivalencia.py antes de gravar a referência de novo.
"""

import json
import unittest

from testes import equivalencia
from gm_estilistico.estado import EstadoDoMundo


class TestEquivalenciaComARevisaoMedida(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.referencia = json.loads(equivalencia.GRAVADO.read_text(encoding="utf-8"))
        cls.atuais = equivalencia.impressoes()

    def test_mesmos_grupos_da_referencia(self):
        self.assertEqual(sorted(self.atuais), sorted(self.referencia["impressoes"]))

    def test_cada_grupo_igual_ao_da_revisao_medida(self):
        for nome, impressao in self.referencia["impressoes"].items():
            with self.subTest(grupo=nome):
                self.assertEqual(self.atuais.get(nome), impressao,
                                 f"o grupo '{nome}' mudou em relação à revisão {self.referencia['revisao']}: "
                                 "rode 'python testes/equivalencia.py --despejar PASTA' nas duas versões e compare")

    def test_a_trava_cobre_milhares_de_turnos(self):
        c = self.referencia["contagem"]
        self.assertGreaterEqual(c["turnos_replay"], 5000)
        self.assertGreaterEqual(c["narracoes_na_politica"], 5000)
        self.assertGreaterEqual(c["turnos_bancada"] + c["turnos_longas"] + c["turnos_casos_especiais"], 3000)

    def test_partida_salva_pela_revisao_medida_ainda_carrega(self):
        estado = EstadoDoMundo.carregar(equivalencia.PARTIDA_SALVA)
        self.assertEqual(estado.ficha.sistema, "fantasia")
        self.assertTrue(estado.crew)
        self.assertGreaterEqual(len(estado.historico_turnos), 14)


if __name__ == "__main__":
    unittest.main()
