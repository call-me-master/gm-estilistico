"""Sessão online com cota: quando acaba, o Mestre "vai dormir" por algumas horas."""

from __future__ import annotations

import unittest

from gm_estilistico.geracao import BackendComCota, BackendMock, MestreCansado


class TestCota(unittest.TestCase):
    def test_cansa_e_volta_depois_do_descanso(self) -> None:
        relogio = [1000.0]
        estado: dict = {}
        g = BackendComCota(BackendMock(), limite_tokens=1500, horas_descanso=2, estado=estado, agora=lambda: relogio[0])
        g.gerar("sistema " * 50, "estado " * 50, "olá")
        with self.assertRaises(MestreCansado) as erro:
            for _ in range(10):
                g.gerar("sistema " * 50, "estado " * 50, "olá")
        self.assertIn("O Mestre está cansado", str(erro.exception))
        self.assertIn("volte em", str(erro.exception))
        relogio[0] += 2 * 3600 + 1  # descansou
        g.gerar("s", "e", "olá")
        self.assertLess(estado["usados"], 1500)

    def test_estado_persistido_vale_entre_aberturas(self) -> None:
        estado = {"usados": 0, "bloqueado_ate": 5000.0}
        g = BackendComCota(BackendMock(), estado=estado, agora=lambda: 1000.0)
        with self.assertRaises(MestreCansado):
            g.gerar("s", "e", "olá")


if __name__ == "__main__":
    unittest.main()
