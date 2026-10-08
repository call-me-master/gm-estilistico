"""
Código QR do endereço da mesa (qr.py)
=====================================
1. Onde o OpenCV está instalado, cada código gerado é lido de volta pelo leitor dele (um programa
   independente deste gerador), nos dois níveis de correção, nas oito máscaras e nas seis versões.
2. Em qualquer lugar: a estrutura do símbolo (tamanho, cantos, linhas de sincronismo) e as impressões
   (SHA-256) de códigos que passaram pela leitura do item 1 em 08/10/2026.
"""
from __future__ import annotations

import hashlib
import unittest

import qr

try:
    import cv2
    import numpy as np
except ImportError:  # (o jogo não usa o OpenCV; só este teste, onde houver)
    cv2 = None

TEXTOS = ("http://192.168.0.12:8765/?c=ABCDE", "http://10.0.0.7:8765/?c=K7M2Q", "http://192.168.100.123:18765/?c=ZZZZZ",
          "A", "x" * 14, "x" * 15, "ação: café às 7h", "x" * 106, "y" * 84, "z" * 85, "http://localhost:8765/?c=QWERT")
IMPRESSOES = {  # conferidas pela leitura do OpenCV 5.0 antes de entrarem aqui
    "http://192.168.0.12:8765/?c=ABCDE": "4da513357dbff015",
    "http://10.0.0.7:8765/?c=K7M2Q": "b847dac3af38a795",
    "http://192.168.100.123:18765/?c=ZZZZZ": "ef8c7f09a1c1f2aa",
    "http://localhost:8765/?c=QWERT": "720fafd884ae42c3",
}


def impressao(m) -> str:
    return hashlib.sha256("".join("1" if e else "0" for linha in m for e in linha).encode()).hexdigest()[:16]


class TestQR(unittest.TestCase):
    def test_versao_pelo_tamanho_do_texto(self) -> None:
        for n, lado in ((1, 21), (14, 21), (15, 25), (26, 25), (27, 29), (42, 29), (43, 33), (62, 33), (63, 37),
                        (84, 37), (85, 41), (106, 41)):
            self.assertEqual(len(qr.matriz("x" * n)), lado, n)
        with self.assertRaises(ValueError):
            qr.matriz("x" * 107)
        with self.assertRaises(ValueError):
            qr.matriz("x", nivel="H")

    def test_estrutura_do_simbolo(self) -> None:
        m = qr.matriz("http://192.168.0.12:8765/?c=ABCDE")
        n = len(m)
        canto = [[max(abs(dx), abs(dy)) != 2 for dx in range(-3, 4)] for dy in range(-3, 4)]
        for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):
            self.assertEqual([linha[cx - 3:cx + 4] for linha in m[cy - 3:cy + 4]], canto)
        self.assertEqual([m[6][i] for i in range(8, n - 8)], [i % 2 == 0 for i in range(8, n - 8)])
        self.assertEqual([m[i][6] for i in range(8, n - 8)], [i % 2 == 0 for i in range(8, n - 8)])
        self.assertTrue(m[n - 8][8])  # o módulo escuro fixo

    def test_impressoes_dos_codigos_conferidos(self) -> None:
        for texto, esperado in IMPRESSOES.items():
            self.assertEqual(impressao(qr.matriz(texto)), esperado, texto)

    def test_em_texto(self) -> None:
        linhas = qr.em_texto(qr.matriz("A")).splitlines()
        self.assertEqual(len(linhas), (21 + 4 + 1) // 2)
        self.assertTrue(all(len(l) == 25 for l in linhas))

    @unittest.skipIf(cv2 is None, "OpenCV não instalado (só este teste o usa)")
    def test_lido_de_volta_por_um_leitor_independente(self) -> None:
        leitor = cv2.QRCodeDetector()

        def imagem(m, escala: int = 8, margem: int = 4):
            lado = (len(m) + 2 * margem) * escala
            img = np.full((lado, lado), 255, np.uint8)
            for y, linha in enumerate(m):
                for x, escuro in enumerate(linha):
                    if escuro:
                        img[(y + margem) * escala:(y + margem + 1) * escala, (x + margem) * escala:(x + margem + 1) * escala] = 0
            return img

        for nivel in ("L", "M"):
            for texto in TEXTOS:
                if len(texto.encode("utf-8")) > qr.capacidade(6, nivel):
                    continue
                for mascara in (None, *range(8)):
                    with self.subTest(nivel=nivel, texto=texto[:20], mascara=mascara):
                        lido, _, _ = leitor.detectAndDecode(imagem(qr.matriz(texto, nivel, mascara)))
                        self.assertEqual(lido, texto)


if __name__ == "__main__":
    unittest.main()
