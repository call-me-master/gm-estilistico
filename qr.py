"""
Código QR do endereço da mesa (só biblioteca padrão)
====================================================
A tela da mesa mostra o endereço que os outros jogadores abrem no navegador. Digitar
"http://192.168.0.12:8765" num celular é chato: com o QR, basta apontar a câmera.

Gerador mínimo do padrão QR Code Model 2 (ISO/IEC 18004), o bastante para um endereço:
dados em bytes (UTF-8), versões 1 a 6 (até 106 bytes no nível M), níveis de correção L e M,
as oito máscaras com a escolha pela pontuação de penalidade do padrão.

Conferido em testes/test_qr.py: onde o OpenCV está instalado, os códigos gerados são lidos
de volta pelo leitor dele (um programa independente deste); nos outros lugares, o teste
compara com as impressões dos códigos que passaram por essa leitura.
"""

from __future__ import annotations

# versão -> (total de palavras, {nível: (palavras de correção por bloco, número de blocos)})
_VERSOES = {
    1: (26, {"L": (7, 1), "M": (10, 1)}),
    2: (44, {"L": (10, 1), "M": (16, 1)}),
    3: (70, {"L": (15, 1), "M": (26, 1)}),
    4: (100, {"L": (20, 1), "M": (18, 2)}),
    5: (134, {"L": (26, 1), "M": (24, 2)}),
    6: (172, {"L": (18, 2), "M": (16, 4)}),
}
_BITS_DO_NIVEL = {"L": 1, "M": 0}
_CENTRO_DO_ALINHAMENTO = {2: 18, 3: 22, 4: 26, 5: 30, 6: 34}  # (as versões 2 a 6 têm um padrão de alinhamento só)


def capacidade(versao: int, nivel: str = "M") -> int:
    """Quantos bytes cabem (modo byte: 4 bits de modo + 8 de contagem antes dos dados)."""
    total, niveis = _VERSOES[versao]
    correcao, blocos = niveis[nivel]
    return total - correcao * blocos - 2


# ------------------------------------------------------- Reed-Solomon em GF(256) ---

def _vezes(x: int, y: int) -> int:
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _divisor(grau: int) -> list[int]:
    resultado = [0] * (grau - 1) + [1]
    raiz = 1
    for _ in range(grau):
        for j in range(grau):
            resultado[j] = _vezes(resultado[j], raiz)
            if j + 1 < grau:
                resultado[j] ^= resultado[j + 1]
        raiz = _vezes(raiz, 0x02)
    return resultado


def _resto(dados: list[int], divisor: list[int]) -> list[int]:
    resultado = [0] * len(divisor)
    for b in dados:
        fator = b ^ resultado.pop(0)
        resultado.append(0)
        for i, coef in enumerate(divisor):
            resultado[i] ^= _vezes(coef, fator)
    return resultado


# ------------------------------------------------------------------- palavras ---

def _palavras(dados: bytes, versao: int, nivel: str) -> list[int]:
    """Os dados com o enchimento, divididos em blocos, cada um com a sua correção, e tudo intercalado."""
    total, niveis = _VERSOES[versao]
    correcao, blocos = niveis[nivel]
    n_dados = total - correcao * blocos
    bits = [0, 1, 0, 0] + [(len(dados) >> i) & 1 for i in range(7, -1, -1)]
    for b in dados:
        bits += [(b >> i) & 1 for i in range(7, -1, -1)]
    bits += [0] * min(4, n_dados * 8 - len(bits))  # terminador
    bits += [0] * (-len(bits) % 8)
    palavras = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    for enchimento in (0xEC, 0x11) * n_dados:
        if len(palavras) >= n_dados:
            break
        palavras.append(enchimento)

    curtos = blocos - total % blocos
    tamanho_curto = total // blocos
    divisor = _divisor(correcao)
    partes, k = [], 0
    for i in range(blocos):
        n = tamanho_curto - correcao + (0 if i < curtos else 1)
        bloco = palavras[k:k + n]
        k += n
        ecc = _resto(bloco, divisor)
        if i < curtos:
            bloco = bloco + [0]  # (marca de lugar: pulada na intercalação)
        partes.append(bloco + ecc)
    saida = []
    for i in range(len(partes[0])):
        for j, parte in enumerate(partes):
            if i != tamanho_curto - correcao or j >= curtos:
                saida.append(parte[i])
    return saida


# --------------------------------------------------------------------- matriz ---

class _Simbolo:
    def __init__(self, versao: int) -> None:
        self.versao = versao
        self.n = 17 + 4 * versao
        self.escuro = [[False] * self.n for _ in range(self.n)]
        self.funcao = [[False] * self.n for _ in range(self.n)]  # módulos que não levam dados

    def fixo(self, x: int, y: int, escuro: bool) -> None:
        self.escuro[y][x] = escuro
        self.funcao[y][x] = True

    def padroes(self) -> None:
        n = self.n
        for i in range(n):  # linhas de sincronismo
            self.fixo(6, i, i % 2 == 0)
            self.fixo(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):  # os três cantos, com a margem clara em volta
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < n and 0 <= y < n:
                        self.fixo(x, y, max(abs(dx), abs(dy)) not in (2, 4))
        if self.versao in _CENTRO_DO_ALINHAMENTO:
            c = _CENTRO_DO_ALINHAMENTO[self.versao]
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    self.fixo(c + dx, c + dy, max(abs(dx), abs(dy)) != 1)
        self.formato("M", 0)  # (reserva o lugar; o valor certo entra depois de escolhida a máscara)

    def formato(self, nivel: str, mascara: int) -> None:
        n = self.n
        dados = _BITS_DO_NIVEL[nivel] << 3 | mascara
        resto = dados
        for _ in range(10):
            resto = (resto << 1) ^ ((resto >> 9) * 0x537)
        bits = (dados << 10 | resto) ^ 0x5412

        def bit(i: int) -> bool:
            return (bits >> i) & 1 == 1

        for i in range(6):
            self.fixo(8, i, bit(i))
        self.fixo(8, 7, bit(6))
        self.fixo(8, 8, bit(7))
        self.fixo(7, 8, bit(8))
        for i in range(9, 15):
            self.fixo(14 - i, 8, bit(i))
        for i in range(8):
            self.fixo(n - 1 - i, 8, bit(i))
        for i in range(8, 15):
            self.fixo(8, n - 15 + i, bit(i))
        self.fixo(8, n - 8, True)

    def dados(self, palavras: list[int]) -> None:
        """O caminho em zigue-zague, de baixo para cima, a partir do canto inferior direito."""
        n, i, total = self.n, 0, len(palavras) * 8
        direita = n - 1
        while direita >= 1:
            if direita == 6:
                direita = 5
            for vertical in range(n):
                for j in range(2):
                    x = direita - j
                    sobe = ((direita + 1) & 2) == 0
                    y = n - 1 - vertical if sobe else vertical
                    if not self.funcao[y][x] and i < total:
                        self.escuro[y][x] = (palavras[i >> 3] >> (7 - (i & 7))) & 1 == 1
                        i += 1
            direita -= 2

    def mascarar(self, mascara: int) -> None:
        regras = (lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0,
                  lambda x, y: (x + y) % 3 == 0, lambda x, y: (x // 3 + y // 2) % 2 == 0,
                  lambda x, y: x * y % 2 + x * y % 3 == 0, lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
                  lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0)
        inverte = regras[mascara]
        for y in range(self.n):
            for x in range(self.n):
                if not self.funcao[y][x] and inverte(x, y):
                    self.escuro[y][x] = not self.escuro[y][x]

    def penalidade(self) -> int:
        n, m, total = self.n, self.escuro, 0
        linhas = [list(linha) for linha in m] + [[m[y][x] for y in range(n)] for x in range(n)]
        for linha in linhas:
            # 1) cinco ou mais módulos seguidos da mesma cor
            seguidos = 1
            for i in range(1, n):
                if linha[i] == linha[i - 1]:
                    seguidos += 1
                    if seguidos == 5:
                        total += 3
                    elif seguidos > 5:
                        total += 1
                else:
                    seguidos = 1
            # 3) algo parecido com um canto (1:1:3:1:1) com quatro claros de um lado
            texto = "".join("1" if e else "0" for e in linha)
            for padrao in ("10111010000", "00001011101"):
                inicio = texto.find(padrao)
                while inicio >= 0:
                    total += 40
                    inicio = texto.find(padrao, inicio + 1)
        # 2) quadrados 2×2 de uma cor só
        for y in range(n - 1):
            for x in range(n - 1):
                if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                    total += 3
        # 4) proporção de escuros longe da metade
        escuros = sum(sum(linha) for linha in m)
        k = (abs(escuros * 20 - n * n * 10) + n * n - 1) // (n * n) - 1
        return total + k * 10


def matriz(texto: str, nivel: str = "M", mascara: int | None = None) -> list[list[bool]]:
    """
    O código QR do texto: uma lista de linhas, True = módulo escuro (sem a margem clara, que
    quem desenha deve deixar: quatro módulos de cada lado).
    """
    if nivel not in _BITS_DO_NIVEL:
        raise ValueError("nível de correção: 'L' ou 'M'")
    dados = texto.encode("utf-8")
    versao = next((v for v in _VERSOES if len(dados) <= capacidade(v, nivel)), None)
    if versao is None:
        raise ValueError(f"texto longo demais para este gerador ({len(dados)} bytes; cabem {capacidade(6, nivel)})")
    palavras = _palavras(dados, versao, nivel)
    melhor: tuple[int, list[list[bool]]] | None = None
    for m in (range(8) if mascara is None else (mascara,)):
        simbolo = _Simbolo(versao)
        simbolo.padroes()
        simbolo.dados(palavras)
        simbolo.mascarar(m)
        simbolo.formato(nivel, m)
        nota = simbolo.penalidade()
        if melhor is None or nota < melhor[0]:
            melhor = (nota, simbolo.escuro)
    return melhor[1]


def em_texto(pontos: list[list[bool]], margem: int = 2) -> str:
    """O código em blocos de texto (para ver no terminal: python qr.py http://...)."""
    n = len(pontos) + 2 * margem
    cheio = [[False] * n for _ in range(margem)] + \
            [[False] * margem + linha + [False] * margem for linha in pontos] + [[False] * n for _ in range(margem)]
    if len(cheio) % 2:
        cheio.append([False] * n)
    pares = {(False, False): "█", (True, True): " ", (True, False): "▄", (False, True): "▀"}
    return "\n".join("".join(pares[(cheio[y][x], cheio[y + 1][x])] for x in range(n)) for y in range(0, len(cheio), 2))


if __name__ == "__main__":
    import sys

    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (os blocos do desenho não existem na página de código do Windows)
    print(em_texto(matriz(sys.argv[1] if len(sys.argv) > 1 else "http://192.168.0.12:8765/?c=ABCDE")))
