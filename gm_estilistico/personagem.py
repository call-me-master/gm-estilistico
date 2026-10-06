"""
Criação de personagem (livre)
==============================
Um conjunto de regras por estilo de história (ver sistemas.py). No Terror
Cósmico, o jogador dá um nome (e, se quiser, um conceito, como "professor de
história"), distribui pontos entre Força, Agilidade e Intelecto e
escolhe itens iniciais. As regras ficam aqui, fora da interface, para
serem testáveis e reaproveitáveis (ex.: numa versão multijogador).

Vida máxima = VIDA_BASE + Força; Sanidade máxima = SANIDADE_BASE + Intelecto
(ver estado.py).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .estado import TAMANHO_MAX_HISTORIA, FichaPersonagem
from .sistemas import (
    ATRIBUTOS_FANTASIA,
    CLASSES,
    FANTASIA,
    NOMES_FANTASIA,
    TERROR,
    modificador,
    pv_maximos,
)

ATRIBUTOS = ("forca", "agilidade", "intelecto")
NOMES_ATRIBUTOS = {"forca": "Força", "agilidade": "Agilidade", "intelecto": "Intelecto"}
ATRIBUTO_MIN = 1
ATRIBUTO_MAX = 5
PONTOS_TOTAIS = 9  # ex.: 3/3/3 equilibrado, ou 5/3/1 especializado

ITENS_INICIAIS = [
    "lanterna",
    "faca",
    "revólver (3 balas)",
    "diário de anotações",
    "crucifixo de prata",
    "frasco de láudano",
    "corda",
    "caixa de fósforos",
]
N_ITENS_INICIAIS = 2

NOMES_ALEATORIOS = ["Helena Vasconcelos", "Tomás Albuquerque", "Irene Duarte", "Joaquim Prado", "Beatriz Lobo"]
HISTORIAS_ALEATORIAS = [
    "Voltou à região depois de receber uma carta sem remetente, escrita com a letra do pai morto.",
    "Sobreviveu a um naufrágio em que ninguém mais foi encontrado; desde então, ouve o mar em sonhos.",
    "Procura a irmã, que desapareceu depois de estudar um livro antigo comprado num leilão.",
]
CONCEITOS_ALEATORIOS = ["professora de história", "ex-marinheiro", "médico rural", "jornalista", "padre desiludido"]


def problemas_da_criacao(nome: str, atributos: dict[str, int], itens: list[str]) -> list[str]:
    """Lista o que falta ou está errado; vazia = pode criar."""
    problemas = []
    if not nome.strip():
        problemas.append("dê um nome ao personagem")
    for a in ATRIBUTOS:
        v = atributos.get(a, 0)
        if not ATRIBUTO_MIN <= v <= ATRIBUTO_MAX:
            problemas.append(f"{NOMES_ATRIBUTOS[a]} deve ficar entre {ATRIBUTO_MIN} e {ATRIBUTO_MAX}")
    restantes = PONTOS_TOTAIS - sum(atributos.get(a, 0) for a in ATRIBUTOS)
    if restantes > 0:
        problemas.append(f"distribua os {restantes} ponto(s) restante(s)")
    elif restantes < 0:
        problemas.append(f"remova {-restantes} ponto(s): o total é {PONTOS_TOTAIS}")
    if len(itens) != N_ITENS_INICIAIS:
        problemas.append(f"escolha {N_ITENS_INICIAIS} itens iniciais")
    elif any(i not in ITENS_INICIAIS for i in itens):
        problemas.append("item inicial inválido")
    return problemas


def criar_ficha(
    nome: str, conceito: str, atributos: dict[str, int], itens: list[str], historia: str = ""
) -> FichaPersonagem:
    problemas = problemas_da_criacao(nome, atributos, itens)
    if problemas:
        raise ValueError("; ".join(problemas))
    historia = " ".join(historia.split())[:TAMANHO_MAX_HISTORIA]
    return FichaPersonagem(
        nome=nome.strip(), conceito=conceito.strip(), historia=historia, **{a: atributos[a] for a in ATRIBUTOS}
    )


def personagem_aleatorio(rng: random.Random | None = None) -> tuple[str, str, dict[str, int], list[str]]:
    """(nome, conceito, atributos, itens) válidos, para uma partida rápida."""
    rng = rng or random.Random()
    atributos = {a: ATRIBUTO_MIN for a in ATRIBUTOS}
    for _ in range(PONTOS_TOTAIS - ATRIBUTO_MIN * len(ATRIBUTOS)):
        a = rng.choice([x for x in ATRIBUTOS if atributos[x] < ATRIBUTO_MAX])
        atributos[a] += 1
    return (
        rng.choice(NOMES_ALEATORIOS),
        rng.choice(CONCEITOS_ALEATORIOS),
        atributos,
        rng.sample(ITENS_INICIAIS, N_ITENS_INICIAIS),
    )


# ================================================= Espada e Feitiçaria ===
# Compra por pontos do SRD 5.1: atributos de 8 a 15, 27 pontos.
CUSTO_FANTASIA = {8: 0, 9: 1, 10: 2, 11: 3, 12: 4, 13: 5, 14: 7, 15: 9}
PONTOS_FANTASIA = 27
ITENS_FANTASIA = [
    "espada longa", "machado de batalha", "arco curto e flechas", "adaga", "cajado",
    "símbolo sagrado", "escudo", "tocha", "corda de cânhamo", "poção de cura",
    "ferramentas de ladrão", "grimório",
]
NOMES_ALEATORIOS_FANTASIA = ["Kael Durano", "Mirta Valen", "Orin Saltes", "Sabra Ithe", "Dorn Varra"]
CONCEITOS_FANTASIA = ["mercenário do norte", "ex-ladra de templos", "erudita exilada", "pirata arrependido", "caçador de bruxos"]
HISTORIAS_FANTASIA = [
    "Desertou de um exército que saqueava aldeias; carrega a espada do capitão que matou ao fugir.",
    "Roubou um ídolo de um templo esquecido e, desde então, sonha com a voz de quem o esculpiu.",
    "Procura o feiticeiro que transformou sua cidade natal em pedra numa única noite.",
]


@dataclass(frozen=True)
class RegrasDeCriacao:
    """O que a tela de criação precisa saber de cada estilo (a interface é uma só)."""

    sistema: str
    atributos: tuple[str, ...]
    nomes: dict
    dicas: dict
    minimo: int
    maximo: int
    pontos: int
    itens: list
    n_itens: int = N_ITENS_INICIAIS
    classes: dict = field(default_factory=dict)  # {} = sem classe

    def custo(self, atributos: dict[str, int]) -> int:
        if self.sistema == FANTASIA:
            return sum(CUSTO_FANTASIA.get(atributos.get(a, self.minimo), 99) for a in self.atributos)
        return sum(atributos.get(a, 0) for a in self.atributos)

    def iniciais(self, classe: str = "") -> dict[str, int]:
        if self.sistema == FANTASIA and classe in CLASSES:
            return dict(CLASSES[classe].sugestao)
        return {a: self.minimo for a in self.atributos}

    def problemas(self, nome: str, atributos: dict[str, int], itens: list[str], classe: str = "") -> list[str]:
        if self.sistema != FANTASIA:
            return problemas_da_criacao(nome, atributos, itens)
        problemas = []
        if not nome.strip():
            problemas.append("dê um nome ao personagem")
        if classe not in CLASSES:
            problemas.append("escolha uma classe")
        for a in self.atributos:
            if not self.minimo <= atributos.get(a, 0) <= self.maximo:
                problemas.append(f"{self.nomes[a]} deve ficar entre {self.minimo} e {self.maximo}")
        restantes = self.pontos - self.custo(atributos)
        if restantes > 0:
            problemas.append(f"gaste os {restantes} ponto(s) restante(s)")
        elif restantes < 0:
            problemas.append(f"remova {-restantes} ponto(s): o total é {self.pontos}")
        if len(itens) != self.n_itens:
            problemas.append(f"escolha {self.n_itens} itens iniciais")
        elif any(i not in self.itens for i in itens):
            problemas.append("item inicial inválido")
        return problemas

    def criar(self, nome: str, conceito: str, atributos: dict[str, int], itens: list[str],
              historia: str = "", classe: str = "") -> FichaPersonagem:
        if self.sistema != FANTASIA:
            return criar_ficha(nome, conceito, atributos, itens, historia)
        problemas = self.problemas(nome, atributos, itens, classe)
        if problemas:
            raise ValueError("; ".join(problemas))
        return FichaPersonagem(
            nome=nome.strip(), conceito=conceito.strip(),
            historia=" ".join(historia.split())[:TAMANHO_MAX_HISTORIA],
            sistema=FANTASIA, classe=classe, atributos={a: atributos[a] for a in self.atributos},
        )

    def aleatorio(self, rng: random.Random | None = None) -> dict:
        """Personagem válido para uma partida rápida: nome, conceito, classe, atributos, itens, historia."""
        rng = rng or random.Random()
        if self.sistema != FANTASIA:
            nome, conceito, atributos, itens = personagem_aleatorio(rng)
            return dict(nome=nome, conceito=conceito, classe="", atributos=atributos, itens=itens,
                        historia=rng.choice(HISTORIAS_ALEATORIAS))
        classe = rng.choice(sorted(CLASSES))
        return dict(nome=rng.choice(NOMES_ALEATORIOS_FANTASIA), conceito=rng.choice(CONCEITOS_FANTASIA),
                    classe=classe, atributos=self.iniciais(classe), itens=rng.sample(self.itens, self.n_itens),
                    historia=rng.choice(HISTORIAS_FANTASIA))

    def derivados(self, atributos: dict[str, int], classe: str = "") -> str:
        if self.sistema == FANTASIA:
            mods = "  ".join(f"{self.nomes[a][:3].upper()} {modificador(atributos.get(a, 10)):+d}" for a in self.atributos)
            pv = pv_maximos(classe, atributos.get("constituicao", 10)) if classe in CLASSES else "—"
            return f"PV máx.: {pv}   Modificadores: {mods}"
        from .estado import SANIDADE_BASE, VIDA_BASE
        return (f"Vida máx.: {VIDA_BASE + atributos.get('forca', 0)}   "
                f"Sanidade máx.: {SANIDADE_BASE + atributos.get('intelecto', 0)}")


REGRAS = {
    TERROR: RegrasDeCriacao(
        TERROR, ATRIBUTOS, NOMES_ATRIBUTOS,
        {"forca": "ações físicas; aumenta a Vida", "agilidade": "esquiva, furtividade",
         "intelecto": "investigar; aumenta a Sanidade"},
        ATRIBUTO_MIN, ATRIBUTO_MAX, PONTOS_TOTAIS, ITENS_INICIAIS,
    ),
    FANTASIA: RegrasDeCriacao(
        FANTASIA, ATRIBUTOS_FANTASIA, NOMES_FANTASIA,
        {"forca": "atacar, arrombar, levantar", "destreza": "esquiva, furtividade, arcos",
         "constituicao": "resistir; aumenta os PV", "inteligencia": "investigar, decifrar, magia",
         "sabedoria": "perceber, rastrear, fé", "carisma": "convencer, enganar, intimidar"},
        8, 15, PONTOS_FANTASIA, ITENS_FANTASIA, classes={k: c.nome for k, c in CLASSES.items()},
    ),
}
