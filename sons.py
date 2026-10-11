"""
Sons do jogo: efeitos, a "voz" do Mestre e o som ambiente de cada estilo
=========================================================================
Nada de arquivos de áudio externos: todos os sons são gerados em código (ondas somadas, ruído filtrado,
envelopes) e gravados como WAV numa pasta de cache. Não há direitos autorais de terceiros nem arquivos a
empacotar no .exe.

Como toca (só biblioteca padrão):
- No Windows, com winsound. O winsound toca UM som por vez em cada processo; por isso
  * os efeitos e a voz tocam no processo do jogo, com uma regra de prioridade (a voz do Mestre não corta o
    som de um ferimento; um clique não corta a fanfarra de uma etapa concluída);
  * o som ambiente é um laço tocado por um processo auxiliar (o próprio Python, chamado com
    --tocar-ambiente): o Windows mistura o som dos dois processos. O auxiliar termina sozinho quando o
    jogo fecha.
- Em outros sistemas não há winsound: os sons ficam desligados, sem erro.

A "voz" do Mestre é a técnica dos jogos de texto clássicos: enquanto a narração aparece letra a letra,
cada sílaba toca um "blip" curto com o timbre de uma vogal (formantes) e a altura variando um pouco.

Conferir no seu computador (toca cada som e diz o que usou):

    python sons.py

O que os testes automáticos conferem: que cada som é um WAV válido, sem estouro, com a duração certa;
que os laços de ambiente emendam sem degrau; a regra de prioridade; e o ciclo de vida do processo
auxiliar. Se os sons soam BEM, só ouvindo.
"""

from __future__ import annotations

import atexit
import math
import os
import random
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

TAXA = 22050  # efeitos e voz
TAXA_DO_AMBIENTE = 11025  # os laços são longos e sem agudos importantes: metade da taxa, metade do arquivo
VERSAO = "4"  # muda quando a síntese ou os nomes dos arquivos mudam: o cache antigo deixa de ser usado
DURACAO_DO_AMBIENTE = 12.0  # segundos; as ondas dos laços fecham ciclos inteiros neste tempo
# Volume em porcentagem, de 10 em 10 (cada volume é um arquivo no cache: o winsound não tem controle de volume).
# Antes eram três níveis num botão; nos testes de 08/10/2026 pediram para escolher a porcentagem.
# A porcentagem é de volume PERCEBIDO: a amplitude é (v/100)² (o ouvido percebe a intensidade em escala quase
# logarítmica; com amplitude linear, de 100% a 50% quase não se ouve diferença). 50% ≈ -12 dB, 10% = -40 dB.
PASSO_DO_VOLUME = 10
# config.json com "volume" 0, 1 ou 2: os três níveis de antes (amplitudes 0,45, 0,7 e 1,0) no volume mais próximo
VOLUMES_ANTIGOS = (70, 80, 100)


def arredondar_volume(valor) -> int:
    """0 a 100, de 10 em 10 (o que vier fora disso é trazido para dentro; o que nem é número vira 100)."""
    try:
        numero = float(valor)
        return int(max(0, min(100, round(numero / PASSO_DO_VOLUME) * PASSO_DO_VOLUME)))
    except (TypeError, ValueError, OverflowError):  # (None, texto, NaN, infinito)
        return 100


def amplitude(volume: int) -> float:
    """O fator que multiplica as amostras para o volume em % (curva de volume percebido; veja acima)."""
    return (arredondar_volume(volume) / 100) ** 2


ESTILOS = ("geral", "terror", "fantasia", "cyberpunk")

# ============================================================== síntese ===


def _envelope(i: int, n: int, ataque: float = 0.08, soltura: float = 0.5) -> float:
    a, r = max(1, int(n * ataque)), max(1, int(n * soltura))
    if i < a:
        return i / a
    if i > n - r:
        return max(0.0, (n - i) / r)
    return 1.0


def tom(freq: float, duracao: float, volume: float = 0.3, harmonicos=((1, 1.0), (2, 0.3)), ataque: float = 0.02,
        soltura: float = 0.6, ate: float | None = None, vibrato: tuple[float, float] = (0.0, 0.0),
        taxa: int = TAXA) -> list[float]:
    """
    Uma nota. harmonicos: (múltiplo da frequência, peso). ate: frequência final (a nota desliza).
    vibrato: (vezes por segundo, desvio em Hz).
    """
    n = int(taxa * duracao)
    soma = sum(p for _, p in harmonicos) or 1.0
    fase, amostras = 0.0, []
    for i in range(n):
        t = i / taxa
        f = freq + ((ate - freq) * i / n if ate is not None else 0.0)
        if vibrato[0]:
            f += vibrato[1] * math.sin(2 * math.pi * vibrato[0] * t)
        fase += 2 * math.pi * f / taxa
        v = sum(p * math.sin(m * fase) for m, p in harmonicos) / soma
        amostras.append(volume * _envelope(i, n, ataque, soltura) * v)
    return amostras


def ruido(duracao: float, volume: float = 0.3, semente: int = 1, grave: float | None = None,
          agudo: float | None = None, ataque: float = 0.02, soltura: float = 0.6, taxa: int = TAXA) -> list[float]:
    """Ruído branco filtrado: grave = corta acima desta frequência (Hz); agudo = corta abaixo dela."""
    rng = random.Random(semente)
    n = int(taxa * duracao)
    a_baixa = 1 - math.exp(-2 * math.pi * grave / taxa) if grave else 1.0
    a_alta = 1 - math.exp(-2 * math.pi * agudo / taxa) if agudo else 0.0
    baixa = alta = 0.0
    amostras = []
    for i in range(n):
        x = rng.uniform(-1, 1)
        baixa += a_baixa * (x - baixa)
        y = baixa
        if agudo:
            alta += a_alta * (y - alta)
            y -= alta
        amostras.append(volume * _envelope(i, n, ataque, soltura) * y)
    return amostras


def juntar(*partes: tuple[float, list[float]], taxa: int = TAXA) -> list[float]:
    """Soma as partes, cada uma começando no seu instante: (segundos, amostras)."""
    n = max((int(inicio * taxa) + len(amostras) for inicio, amostras in partes), default=0)
    saida = [0.0] * n
    for inicio, amostras in partes:
        base = int(inicio * taxa)
        for i, a in enumerate(amostras):
            saida[base + i] += a
    return saida


def arpejo(notas: list[float], passo: float, duracao: float, volume: float = 0.3, **kw) -> list[float]:
    return juntar(*((k * passo, tom(f, duracao, volume / max(1, len(notas)) ** 0.5, **kw)) for k, f in enumerate(notas)))


_SINO = ((1, 1.0), (2.76, 0.45), (5.4, 0.22), (8.93, 0.1))  # parciais de um sino pequeno
_ASPERO = ((1, 1.0), (3, 0.5), (5, 0.3), (7, 0.18))  # ímpares: zumbido
_SUAVE = ((1, 1.0), (2, 0.18), (3, 0.06))


def _dado() -> list[float]:
    """Chocalho: estalos curtos de ruído, cada vez mais espaçados (o dado parando)."""
    rng = random.Random(4)
    n = int(TAXA * 0.75)
    amostras = [0.0] * n
    t, passo = 0.0, 0.03
    while t < 0.72:
        ini, tam = int(t * TAXA), int(0.012 * TAXA)
        for i in range(tam):
            if ini + i < n:
                amostras[ini + i] += 0.5 * (1 - i / tam) * rng.uniform(-1, 1)
        t += passo
        passo *= 1.18
    return amostras


def _passos() -> list[float]:
    return juntar(*((0.17 * k, ruido(0.09, 0.5 if k % 2 == 0 else 0.38, semente=20 + k, grave=420, ataque=0.02, soltura=0.9))
                    for k in range(3)))


def _abertura(estilo: str) -> list[float]:
    if estilo == "terror":  # um acorde grave e apertado que cresce, com vento
        return juntar((0.0, tom(55.0, 1.7, 0.34, _SUAVE, ataque=0.5, soltura=0.4)),
                      (0.0, tom(82.4, 1.7, 0.22, _SUAVE, ataque=0.6, soltura=0.4)),
                      (0.3, tom(87.3, 1.4, 0.16, _SUAVE, ataque=0.6, soltura=0.4)),
                      (0.0, ruido(1.7, 0.1, semente=7, grave=700, agudo=200, ataque=0.5, soltura=0.5)))
    if estilo == "fantasia":  # uma quinta de trompa que sobe à oitava
        metal = ((1, 1.0), (2, 0.5), (3, 0.3), (4, 0.15))
        return juntar((0.0, tom(196.0, 0.5, 0.26, metal, ataque=0.08, soltura=0.3)),
                      (0.0, tom(293.7, 0.5, 0.18, metal, ataque=0.08, soltura=0.3)),
                      (0.42, tom(392.0, 1.0, 0.26, metal, ataque=0.05, soltura=0.6)),
                      (0.42, tom(293.7, 1.0, 0.16, metal, ataque=0.05, soltura=0.6)))
    if estilo == "cyberpunk":  # arpejo de sintetizador sobre um grave
        return juntar((0.0, tom(55.0, 1.3, 0.3, _ASPERO, ataque=0.05, soltura=0.5)),
                      (0.0, arpejo([220.0, 277.2, 329.6, 440.0, 554.4, 659.3], 0.11, 0.3, 0.5, harmonicos=_ASPERO,
                                   ataque=0.01, soltura=0.7)))
    return arpejo([261.6, 329.6, 392.0], 0.12, 0.6, 0.4, harmonicos=_SINO, ataque=0.005, soltura=0.9)


# (nome, prioridade): 3 = acontecimento do jogo; 2 = dado e avisos; 1 = interface; 0 = voz
PRIORIDADES = {
    "clique": 1, "escolha": 1, "enviar": 1, "erro": 2, "salvar": 2, "resposta": 2, "dado": 2, "item": 2, "passos": 2,
    "sucesso": 3, "falha": 3, "critico": 3, "desastre": 3, "ferimento": 3, "cura": 3, "abalo": 3, "reprovacao": 3,
    "admiracao": 3, "etapa": 3, "morte": 3, "vitoria": 3, "abertura": 3, "vez": 2, "mensagem": 1,
}
EFEITOS = tuple(PRIORIDADES)


def sintetizar(nome: str, estilo: str = "geral") -> list[float]:
    """As amostras (entre -1 e 1, a TAXA por segundo) de um efeito. KeyError se o nome não existe."""
    if nome == "clique":
        return juntar((0.0, ruido(0.025, 0.22, semente=3, agudo=1800, ataque=0.01, soltura=0.9)),
                      (0.0, tom(1700.0, 0.03, 0.12, ataque=0.01, soltura=0.9)))
    if nome == "escolha":
        return juntar((0.0, tom(660.0, 0.08, 0.2, _SUAVE, soltura=0.7)), (0.07, tom(990.0, 0.13, 0.2, _SUAVE, soltura=0.8)))
    if nome == "enviar":
        return tom(330.0, 0.13, 0.16, _SUAVE, ate=660.0, ataque=0.1, soltura=0.6)
    if nome == "erro":
        return tom(130.8, 0.24, 0.26, _ASPERO, ataque=0.02, soltura=0.4)
    if nome == "salvar":
        return arpejo([523.3, 659.3, 784.0], 0.07, 0.2, 0.36, harmonicos=_SUAVE, soltura=0.8)
    if nome == "resposta":
        return tom(880.0, 0.5, 0.2, _SINO, ataque=0.004, soltura=0.95)
    if nome == "vez":  # mesa com vários jogadores: é a sua vez
        return juntar((0.0, tom(587.3, 0.14, 0.22, _SINO, ataque=0.005, soltura=0.9)),
                      (0.12, tom(880.0, 0.4, 0.22, _SINO, ataque=0.005, soltura=0.95)))
    if nome == "mensagem":
        return tom(1174.7, 0.12, 0.12, _SUAVE, ataque=0.01, soltura=0.9)
    if nome == "dado":
        return _dado()
    if nome == "sucesso":
        return arpejo([523.3, 659.3, 784.0], 0.16, 0.34, 0.5, soltura=0.7)
    if nome == "critico":
        return arpejo([523.3, 659.3, 784.0, 1046.5], 0.12, 0.5, 0.6, harmonicos=_SINO, ataque=0.005, soltura=0.9)
    if nome == "falha":
        return arpejo([311.1, 233.1], 0.27, 0.3, 0.42, soltura=0.7)
    if nome == "desastre":
        return juntar((0.0, tom(98.0, 0.8, 0.3, _ASPERO, ataque=0.01, soltura=0.7)),
                      (0.0, tom(103.8, 0.8, 0.26, _ASPERO, ataque=0.01, soltura=0.7)),
                      (0.0, ruido(0.12, 0.4, semente=9, grave=500, ataque=0.01, soltura=0.9)))
    if nome == "ferimento":
        return juntar((0.0, tom(72.0, 0.3, 0.55, _SUAVE, ate=42.0, ataque=0.01, soltura=0.8)),
                      (0.0, ruido(0.09, 0.4, semente=5, grave=900, ataque=0.01, soltura=0.9)))
    if nome == "cura":
        return arpejo([659.3, 784.0, 987.8, 1318.5], 0.08, 0.3, 0.36, harmonicos=_SUAVE, soltura=0.85)
    if nome == "abalo":
        return juntar((0.0, tom(700.0, 0.9, 0.2, _SUAVE, ate=180.0, ataque=0.05, soltura=0.5, vibrato=(9.0, 28.0))),
                      (0.0, tom(55.0, 0.9, 0.2, _SUAVE, ataque=0.2, soltura=0.5)))
    if nome == "reprovacao":
        return juntar((0.0, tom(196.0, 0.22, 0.2, _ASPERO, soltura=0.6)), (0.0, tom(207.7, 0.22, 0.16, _ASPERO, soltura=0.6)),
                      (0.2, tom(146.8, 0.36, 0.2, _ASPERO, soltura=0.7)), (0.2, tom(155.6, 0.36, 0.16, _ASPERO, soltura=0.7)))
    if nome == "admiracao":
        return juntar((0.0, tom(784.0, 0.12, 0.2, _SINO, ataque=0.005, soltura=0.9)),
                      (0.1, tom(1174.7, 0.32, 0.2, _SINO, ataque=0.005, soltura=0.95)))
    if nome == "item":
        return juntar((0.0, tom(1318.5, 0.08, 0.18, _SINO, ataque=0.005, soltura=0.9)),
                      (0.07, tom(1760.0, 0.22, 0.18, _SINO, ataque=0.005, soltura=0.95)))
    if nome == "passos":
        return _passos()
    if nome == "etapa":
        return juntar((0.0, tom(523.3, 0.9, 0.24, _SINO, ataque=0.004, soltura=0.95)),
                      (0.18, tom(784.0, 0.8, 0.2, _SINO, ataque=0.004, soltura=0.95)))
    if nome == "morte":
        return juntar((0.0, arpejo([220.0, 207.7, 185.0, 164.8, 146.8], 0.26, 0.5, 0.5, harmonicos=_SUAVE, soltura=0.7)),
                      (0.0, tom(55.0, 1.6, 0.26, _SUAVE, ataque=0.2, soltura=0.5)))
    if nome == "vitoria":
        acordes = ([261.6, 329.6, 392.0], [349.2, 440.0, 523.3], [392.0, 493.9, 587.3], [523.3, 659.3, 784.0, 1046.5])
        return juntar(*((0.3 * k, tom(f, 0.34 if k < 3 else 0.9, 0.16, soltura=0.6 if k < 3 else 0.85))
                        for k, acorde in enumerate(acordes) for f in acorde))
    if nome == "abertura":
        return _abertura(estilo)
    raise KeyError(nome)


# Vogais (formantes F1, F2 aproximados) e altura da voz de cada estilo.
_VOGAIS = {"a": (750, 1250), "e": (500, 1800), "o": (500, 900), "u": (350, 800)}
_VOZES = {"terror": 95.0, "fantasia": 125.0, "geral": 110.0, "cyberpunk": 150.0}


def silaba(f0: float, formantes: tuple[float, float], duracao: float = 0.07, volume: float = 0.35,
           sintetica: bool = False) -> list[float]:
    """Voz "de boneco": harmônicos de f0 reforçados perto dos formantes da vogal. sintetica: timbre de máquina."""
    n = int(TAXA * duracao)
    harmonicos = [(k, sum(math.exp(-((k * f0 - f) / 260.0) ** 2) for f in formantes) + 0.15 / k)
                  for k in range(1, int(3000 / f0))]
    if sintetica:  # só os harmônicos ímpares e um tremor rápido: soa como um alto-falante barato
        harmonicos = [(k, p) for k, p in harmonicos if k % 2 == 1]
    soma = sum(p for _, p in harmonicos) or 1.0
    amostras = []
    for i in range(n):
        t = i / TAXA
        v = sum(p * math.sin(2 * math.pi * k * f0 * t) for k, p in harmonicos) / soma
        if sintetica:
            v *= 0.6 + 0.4 * math.sin(2 * math.pi * 62.0 * t)
        amostras.append(volume * _envelope(i, n) * v)
    return amostras


def silabas_da_voz(estilo: str) -> list[list[float]]:
    f0 = _VOZES.get(estilo, 110.0)
    return [silaba(f0 * fator, formantes, sintetica=estilo == "cyberpunk")
            for formantes in _VOGAIS.values() for fator in (0.92, 1.0, 1.1)]


# ------------------------------------------------------------ ambiente ---

def _ciclos(freq: float, duracao: float = DURACAO_DO_AMBIENTE) -> float:
    """A frequência mais próxima que fecha um número inteiro de ciclos no laço (sem degrau na emenda)."""
    return round(freq * duracao) / duracao


def _ruido_em_laco(volume: float, semente: int, grave: float | None, agudo: float | None,
                   ondas: tuple[tuple[int, float], ...] = (), duracao: float = DURACAO_DO_AMBIENTE) -> list[float]:
    """
    Ruído filtrado que emenda consigo mesmo: gera um pouco a mais e funde o fim no começo.
    ondas: (ciclos no laço, profundidade de 0 a 1) — o volume sobe e desce devagar (rajadas de vento, ondas do mar).
    """
    taxa = TAXA_DO_AMBIENTE
    n, fusao = int(taxa * duracao), int(taxa * 0.6)
    bruto = ruido(duracao + 0.6, 1.0, semente, grave, agudo, ataque=0.0, soltura=0.0, taxa=taxa)
    saida = []
    for i in range(n):
        x = bruto[i]
        if i < fusao:  # fusão de potência constante entre a sobra do fim e o começo
            f = i / fusao
            x = x * math.sqrt(f) + bruto[n + i] * math.sqrt(1 - f)
        ganho = 1.0
        for ciclos, profundidade in ondas:
            ganho *= 1 - profundidade * (0.5 + 0.5 * math.sin(2 * math.pi * ciclos * i / n + ciclos))
        saida.append(volume * ganho * x)
    return saida


def _nota_em_laco(freq: float, volume: float, onda: int = 1, harmonicos=_SUAVE,
                  duracao: float = DURACAO_DO_AMBIENTE) -> list[float]:
    """Nota sustentada que respira (`onda` ciclos de volume no laço) e fecha ciclos inteiros."""
    taxa = TAXA_DO_AMBIENTE
    n = int(taxa * duracao)
    f = _ciclos(freq, duracao)
    soma = sum(p for _, p in harmonicos) or 1.0
    saida = []
    for i in range(n):
        fase = 2 * math.pi * f * i / taxa
        v = sum(p * math.sin(m * fase) for m, p in harmonicos if m == int(m)) / soma
        ganho = 0.55 + 0.45 * math.sin(2 * math.pi * onda * i / n + onda)
        saida.append(volume * ganho * v)
    return saida


def _estalos(volume: float, semente: int, quantos: int, duracao: float = DURACAO_DO_AMBIENTE) -> list[float]:
    """Estalos esparsos (lenha no fogo), longe da emenda do laço."""
    taxa = TAXA_DO_AMBIENTE
    rng = random.Random(semente)
    n = int(taxa * duracao)
    saida = [0.0] * n
    for _ in range(quantos):
        ini, tam = rng.randrange(int(0.3 * taxa), n - int(0.3 * taxa)), rng.randrange(20, 90)
        forca = volume * rng.uniform(0.4, 1.0)
        for i in range(tam):
            saida[ini + i] += forca * (1 - i / tam) ** 2 * rng.uniform(-1, 1)
    return saida


def _somar(*faixas: list[float]) -> list[float]:
    return [sum(valores) for valores in zip(*faixas)]


def ambiente(estilo: str) -> list[float]:
    """O laço de som ambiente do estilo (TAXA_DO_AMBIENTE amostras por segundo, DURACAO_DO_AMBIENTE segundos)."""
    if estilo == "terror":  # vento, mar ao longe e um grave quase inaudível
        return _somar(_ruido_em_laco(0.30, 11, grave=900, agudo=220, ondas=((3, 0.7), (5, 0.4))),
                      _ruido_em_laco(0.55, 12, grave=260, agudo=None, ondas=((2, 0.85),)),
                      _nota_em_laco(55.0, 0.05, onda=1), _nota_em_laco(82.5, 0.03, onda=2))
    if estilo == "fantasia":  # um acorde aberto que respira, fogueira e brisa
        return _somar(_nota_em_laco(130.81, 0.07, onda=2), _nota_em_laco(196.0, 0.06, onda=3),
                      _nota_em_laco(293.66, 0.035, onda=5), _estalos(0.22, 21, 46),
                      _ruido_em_laco(0.10, 22, grave=1400, agudo=400, ondas=((4, 0.6),)))
    if estilo == "cyberpunk":  # chuva, o zumbido da rede elétrica e um acorde menor de sintetizador
        return _somar(_ruido_em_laco(0.20, 31, grave=None, agudo=1500, ondas=((7, 0.25),)),
                      _nota_em_laco(60.0, 0.035, onda=1, harmonicos=((1, 1.0), (2, 0.6), (3, 0.2))),
                      _nota_em_laco(110.0, 0.05, onda=2, harmonicos=_ASPERO), _nota_em_laco(164.81, 0.035, onda=3),
                      _nota_em_laco(130.81, 0.03, onda=5))
    return _somar(_nota_em_laco(146.83, 0.06, onda=2), _nota_em_laco(220.0, 0.045, onda=3),  # geral: só o acorde
                  _ruido_em_laco(0.06, 41, grave=800, agudo=300, ondas=((3, 0.6),)))


# ============================================================== arquivos ===

def gravar_wav(caminho: Path, amostras: list[float], taxa: int = TAXA, volume: float = 1.0) -> float:
    """Grava mono, 16 bits. Devolve a duração em segundos. Amostras fora de [-1, 1] são limitadas."""
    quadros = b"".join(struct.pack("<h", int(max(-1.0, min(1.0, a * volume)) * 32000)) for a in amostras)
    temporario = caminho.with_suffix(".tmp")
    # o arquivo é aberto antes do wave: se a pasta sumiu (o jogo fechou no meio), o erro sai limpo
    with open(temporario, "wb") as arquivo, wave.open(arquivo, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(quadros)
    _renomear(temporario, caminho)  # um arquivo pela metade nunca fica com o nome final
    return len(amostras) / taxa


def _renomear(origem: Path, destino: Path, tentativas: int = 20, pausa: float = 0.1) -> None:
    """
    os.replace, com novas tentativas no Windows: logo depois de gravado, o arquivo pode estar aberto pelo antivírus
    ou pelo indexador ("acesso negado", "arquivo em uso"), e a falha desligava o som ambiente da sessão inteira.
    """
    for vez in range(tentativas):
        try:
            os.replace(origem, destino)
            return
        except PermissionError:
            if vez == tentativas - 1:
                raise
            time.sleep(pausa)


def pasta_do_cache() -> Path:
    """Onde os WAVs ficam entre uma sessão e outra (os laços de ambiente levam cerca de um segundo para gerar)."""
    try:
        pasta = Path.home() / "GM-Estilistico" / "sons" / f"v{VERSAO}"
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / ".teste").write_text("ok", encoding="utf-8")
        return pasta
    except OSError:
        return Path(tempfile.mkdtemp(prefix="gm_sons_"))


# ================================================================ tocar ===

class TocadorWinsound:
    """Toca um WAV sem esperar (Windows). Um som por vez neste processo: o novo corta o anterior."""

    def __init__(self) -> None:
        try:
            import winsound  # só existe no Windows

            self._ws = winsound
        except ImportError:
            self._ws = None

    @property
    def disponivel(self) -> bool:
        return self._ws is not None

    def tocar(self, caminho: Path) -> None:
        ws = self._ws
        ws.PlaySound(str(caminho), ws.SND_FILENAME | ws.SND_ASYNC | ws.SND_NODEFAULT)

    def parar(self) -> None:
        if self._ws is not None:
            self._ws.PlaySound(None, self._ws.SND_PURGE)


def comando_do_ambiente(caminho: Path) -> list[str]:
    """A linha de comando do processo auxiliar que toca o laço (o próprio jogo, noutro papel)."""
    if getattr(sys, "frozen", False):  # dentro do .exe: o executável é o jogo
        return [sys.executable, "--tocar-ambiente", str(caminho), str(os.getpid())]
    return [sys.executable, str(Path(__file__).resolve()), "--tocar-ambiente", str(caminho), str(os.getpid())]


class Som:
    """
    Os sons do jogo. tocar(nome) para efeitos e voz ("voz_terror"...); definir_ambiente(estilo) para o laço.
    Gera cada WAV na primeira vez em que é pedido e o guarda no cache.
    """

    def __init__(self, pasta: Path | None = None, tocador=None, comando_do_laco=comando_do_ambiente) -> None:
        self.ligado = True
        self.ambiente_ligado = True
        self.volume_efeitos = 100  # % — efeitos e a voz do Mestre
        self.volume_ambiente = 100  # % — o laço de som ambiente
        self.estilo = "geral"  # muda o timbre da abertura
        self._pasta = pasta
        self._tocador = tocador if tocador is not None else TocadorWinsound()
        self._comando_do_laco = comando_do_laco
        self._arquivos: dict[tuple[str, int], list[tuple[Path, float]]] = {}
        self._rng = random.Random()
        self._trava = threading.RLock()  # (reentrante: o laço segura a vez enquanto gera o arquivo)
        self._trabalhos: list[threading.Thread] = []  # o que está sendo gerado em segundo plano
        self._ocupado_ate = 0.0
        self._prioridade = -1
        self._laco: subprocess.Popen | None = None
        self._estilo_do_laco: str | None = None
        self._estilo_pedido: str | None = None
        self._pedido_de_laco = 0
        atexit.register(self.encerrar)

    # ------------------------------------------------------------ estado ---
    @property
    def disponivel(self) -> bool:
        return bool(getattr(self._tocador, "disponivel", False))

    @property
    def pasta(self) -> Path:
        if self._pasta is None:
            self._pasta = pasta_do_cache()
        return self._pasta

    def definir_volumes(self, efeitos=None, ambiente=None) -> tuple[int, int]:
        """
        Volumes em % (de 10 em 10; 0 = mudo). O laço de ambiente recomeça no volume novo. Devolve (efeitos, ambiente).
        """
        if efeitos is not None:
            self.volume_efeitos = arredondar_volume(efeitos)
        if ambiente is not None:
            novo = arredondar_volume(ambiente)
            if novo != self.volume_ambiente:
                self.volume_ambiente = novo
                pedido = self._estilo_pedido
                self.definir_ambiente(None)  # para o laço no volume antigo...
                self.definir_ambiente(pedido)  # ...e o recomeça no novo (no zero, fica parado)
        return self.volume_efeitos, self.volume_ambiente

    # ---------------------------------------------------------- arquivos ---
    def _preparar(self, nome: str) -> list[tuple[Path, float]]:
        """[(arquivo, duração)] do som pedido, gerando o que faltar. Lista vazia = som que não existe."""
        estilo = self.estilo if nome == "abertura" else ""
        volume = self.volume_efeitos
        chave = (f"{nome}@{estilo}", volume)
        with self._trava:
            if chave in self._arquivos:
                return self._arquivos[chave]
            try:
                if nome.startswith("voz_"):
                    conjuntos = silabas_da_voz(nome[4:])
                elif nome in PRIORIDADES:
                    conjuntos = [sintetizar(nome, estilo or "geral")]
                else:
                    conjuntos = []
            except KeyError:
                conjuntos = []
            arquivos = []
            for i, amostras in enumerate(conjuntos):
                sufixo = f"_{estilo}" if estilo else ""
                caminho = self.pasta / f"{nome}{sufixo}_{i}_v{volume}.wav"
                duracao = len(amostras) / TAXA
                if not caminho.exists():
                    gravar_wav(caminho, amostras, TAXA, amplitude(volume))
                arquivos.append((caminho, duracao))
            self._arquivos[chave] = arquivos
            return arquivos

    def arquivo_do_ambiente(self, estilo: str) -> Path:
        volume = self.volume_ambiente or 100  # (mudo não toca; o arquivo, se pedido, sai no volume cheio)
        caminho = self.pasta / f"ambiente_{estilo}_v{volume}.wav"
        with self._trava:
            if not caminho.exists():
                gravar_wav(caminho, ambiente(estilo), TAXA_DO_AMBIENTE, amplitude(volume))
        return caminho

    def preparar(self, nomes) -> None:
        """Gera de antemão (numa thread) os sons que vão ser usados, para o primeiro toque não atrasar."""
        def trabalho() -> None:
            for nome in nomes:
                try:
                    self._preparar(nome)
                except Exception:
                    pass

        self._em_segundo_plano(trabalho)

    def _em_segundo_plano(self, trabalho) -> None:
        self._trabalhos = [t for t in self._trabalhos if t.is_alive()]
        fio = threading.Thread(target=trabalho, daemon=True)
        self._trabalhos.append(fio)
        fio.start()

    def aguardar(self, limite: float = 10.0) -> None:
        """Espera o que está sendo gerado em segundo plano terminar (os testes, antes de apagar a pasta)."""
        fim = time.monotonic() + limite
        for fio in list(self._trabalhos):
            fio.join(max(0.0, fim - time.monotonic()))

    # ------------------------------------------------------------- tocar ---
    def tocar(self, nome: str) -> bool:
        """
        Toca o som, a menos que um som MAIS importante ainda esteja tocando (a voz não corta um ferimento).
        Devolve True se tocou. Nunca levanta erro: sem placa de som, o jogo segue em silêncio.
        """
        if not (self.ligado and self.disponivel) or self.volume_efeitos <= 0:
            return False
        prioridade = 0 if nome.startswith("voz_") else PRIORIDADES.get(nome)
        if prioridade is None:
            return False  # som que este gerador não conhece
        agora = time.monotonic()
        if agora < self._ocupado_ate and prioridade < self._prioridade:
            return False
        try:
            arquivos = self._preparar(nome)
            if not arquivos:
                return False
            caminho, duracao = self._rng.choice(arquivos)
            self._tocador.tocar(caminho)
        except Exception:
            self.ligado = False  # placa de som indisponível: segue em silêncio
            return False
        self._ocupado_ate, self._prioridade = agora + duracao, prioridade
        return True

    # ---------------------------------------------------------- ambiente ---
    def definir_ambiente(self, estilo: str | None) -> None:
        """
        Liga o laço do estilo (ou troca de laço, ou desliga com None). O laço é gerado e lançado fora da thread
        que chama; se outro pedido chegar no meio, vale o último.
        """
        self._estilo_pedido = estilo  # (o que o jogo pediu: volta a valer quando o volume sai do zero)
        if estilo is not None and (not (self.ligado and self.ambiente_ligado and self.disponivel)
                                   or self.volume_ambiente <= 0):
            estilo = None
        if estilo == self._estilo_do_laco:
            return
        self._estilo_do_laco = estilo
        self._pedido_de_laco += 1
        pedido = self._pedido_de_laco
        self._parar_laco()
        if estilo is None:
            return

        def trabalho() -> None:
            try:
                with self._trava:  # um laço gerado por vez...
                    if pedido != self._pedido_de_laco:
                        return  # ...e quem ficou para trás enquanto esperava a vez nem gera o arquivo
                    caminho = self.arquivo_do_ambiente(estilo)
                if pedido != self._pedido_de_laco:
                    return  # o jogador já trocou de estilo ou desligou
                opcoes = {"creationflags": 0x08000000} if os.name == "nt" else {}  # sem janela de console
                processo = subprocess.Popen(self._comando_do_laco(caminho), stdin=subprocess.PIPE,
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **opcoes)
                if pedido != self._pedido_de_laco:
                    self._encerrar_processo(processo)
                    return
                self._laco = processo
            except Exception:
                self.ambiente_ligado = False  # sem processo auxiliar, sem ambiente (os efeitos continuam)

        self._em_segundo_plano(trabalho)

    @staticmethod
    def _encerrar_processo(processo: subprocess.Popen) -> None:
        try:
            if processo.stdin:
                processo.stdin.close()  # o auxiliar sai quando o canal fecha
            processo.wait(timeout=1.0)
        except Exception:
            try:
                processo.terminate()
            except Exception:
                pass

    def _parar_laco(self) -> None:
        processo, self._laco = self._laco, None
        if processo is not None:
            self._encerrar_processo(processo)

    def encerrar(self) -> None:
        """Ao fechar o jogo: para o laço de ambiente e o som em curso."""
        self._pedido_de_laco += 1
        self._estilo_do_laco = self._estilo_pedido = None
        self._parar_laco()
        try:
            if self.disponivel:
                self._tocador.parar()
        except Exception:
            pass


_SomDeVerdade = Som  # (os testes da interface trocam sons.Som por uma fábrica e ainda precisam da classe)


# ============================================== processo auxiliar do laço ===

def _pai_vivo(pid: int):
    """Função que diz se o processo `pid` ainda existe, ou None se não há como saber neste sistema."""
    if os.name == "nt":
        try:
            import ctypes

            SINCRONIZAR = 0x00100000
            alca = ctypes.windll.kernel32.OpenProcess(SINCRONIZAR, False, pid)
            if not alca:
                return None
            return lambda: ctypes.windll.kernel32.WaitForSingleObject(alca, 0) != 0  # 0 = o processo terminou
        except Exception:
            return None
    return lambda: os.getppid() == pid


def tocar_ambiente(caminho: str, pid_do_pai: int, tocar_em_laco=None, entrada=None, intervalo: float = 0.5) -> int:
    """
    Corpo do processo auxiliar: toca o WAV em laço até o jogo mandar parar (fechando o canal de entrada) ou
    sumir. Se não houver como saber que o jogo fechou, não toca nada: um som que ninguém consegue desligar é
    pior que silêncio. Devolve 0 se tocou.
    """
    entrada = sys.stdin if entrada is None else entrada
    parar = threading.Event()
    vigias = 0
    if entrada is not None:
        def ler() -> None:
            try:
                entrada.read()
            except Exception:
                pass
            parar.set()

        threading.Thread(target=ler, daemon=True).start()
        vigias += 1
    vivo = _pai_vivo(pid_do_pai) if pid_do_pai else None
    if vivo is not None:
        vigias += 1
    if not vigias:
        return 2
    if tocar_em_laco is None:
        import winsound

        def tocar_em_laco(arquivo):  # noqa: F811
            winsound.PlaySound(arquivo, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP | winsound.SND_NODEFAULT)
            return lambda: winsound.PlaySound(None, winsound.SND_PURGE)
    parar_som = tocar_em_laco(caminho)
    try:
        while not parar.wait(intervalo):
            if vivo is not None and not vivo():
                break
    finally:
        if parar_som:
            parar_som()
    return 0


def principal_do_ambiente(argumentos: list[str]) -> int:
    """`... --tocar-ambiente ARQUIVO PID`: chamado pelo jogo, nunca pelo jogador."""
    try:
        i = argumentos.index("--tocar-ambiente")
        caminho, pid = argumentos[i + 1], int(argumentos[i + 2]) if len(argumentos) > i + 2 else 0
    except (ValueError, IndexError):
        return 2
    try:
        return tocar_ambiente(caminho, pid)
    except Exception:
        return 1


# ============================================================ conferência ===

def conferir() -> None:
    """python sons.py — gera todos os sons, diz onde ficaram e, no Windows, toca um por um."""
    som = Som()
    print(f"Pasta dos sons: {som.pasta}")
    print(f"Saída de áudio: {'winsound (Windows)' if som.disponivel else 'nenhuma neste sistema (os sons ficam desligados)'}")
    for nome in EFEITOS + tuple(f"voz_{e}" for e in ESTILOS):
        inicio = time.perf_counter()
        arquivos = som._preparar(nome)
        duracao = max(d for _, d in arquivos)
        print(f"  {nome:14} {len(arquivos)} arquivo(s), {duracao:4.2f} s (gerado em {time.perf_counter() - inicio:4.2f} s)", end="")
        if som.disponivel:
            som._ocupado_ate = 0.0
            print("  tocando…", end="", flush=True)
            som.tocar(nome)
            time.sleep(duracao + 0.25)
        print()
    if som.disponivel:
        print("  volumes: o mesmo efeito em 100%, 60%, 30% e 10%…", end="", flush=True)
        for volume in (100, 60, 30, 10):
            som.definir_volumes(efeitos=volume)
            som._ocupado_ate = 0.0
            som.tocar("sucesso")
            time.sleep(max(d for _, d in som._preparar("sucesso")) + 0.4)
        som.definir_volumes(efeitos=100)
        print()
    for estilo in ESTILOS:
        inicio = time.perf_counter()
        caminho = som.arquivo_do_ambiente(estilo)
        print(f"  ambiente_{estilo:10} {caminho.name} (gerado em {time.perf_counter() - inicio:4.2f} s)", end="")
        if som.disponivel:
            print("  5 segundos do laço + um efeito por cima…", end="", flush=True)
            som.definir_ambiente(estilo)
            time.sleep(2.5)
            som._ocupado_ate = 0.0
            som.tocar("item")
            time.sleep(2.5)
            som.definir_ambiente(None)
            time.sleep(0.4)
        print()
    som.encerrar()
    print("Fim. Se algum som não tocou, falhou ou soou cortado, diga qual.")


if __name__ == "__main__":
    if "--tocar-ambiente" in sys.argv:
        raise SystemExit(principal_do_ambiente(sys.argv))
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()
    conferir()
