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
    ATRIBUTOS_CYBERPUNK,
    ATRIBUTOS_FANTASIA,
    BONUS_DO_PAPEL,
    BONUS_PROFICIENCIA,
    CLASSES,
    CYBERPUNK,
    FANTASIA,
    IMPLANTES_DO_PAPEL,
    NOMES_CYBERPUNK,
    NOMES_FANTASIA,
    PAPEIS,
    SIGLAS_CYBERPUNK,
    SIGLAS_FANTASIA,
    TERROR,
    modificador,
    pv_maximos,
    vida_do_papel,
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


# ============================================================ Cyberpunk ===
# Quatro atributos de 2 a 8, 20 pontos (um ponto custa um ponto), e um papel no lugar da classe.
PONTOS_CYBERPUNK = 20
ITENS_CYBERPUNK = [
    "pistola (8 balas)", "faca de cerâmica", "deck de invasão", "kit de ferramentas", "kit médico",
    "lanterna tática", "chip de crédito", "óculos de visão noturna", "cabo de fibra", "drone de bolso",
    "máscara filtradora", "cartão de acesso falso",
]
NOMES_ALEATORIOS_CYBERPUNK = ["Rin Takeda", "Dante Moreau", "Iara Voss", "Kato Almeida", "Nyx Ferreira"]
CONCEITOS_CYBERPUNK = ["ex-segurança de corporação", "invasora de redes de aluguel", "médico de clínica clandestina",
                       "contrabandista de chips", "detetive particular falido"]
HISTORIAS_CYBERPUNK = [
    "Foi demitido da corporação na noite em que o laboratório pegou fogo; guarda um crachá que ainda abre uma porta.",
    "Deve dinheiro a quem pagou pelo implante que salvou sua vida, e o prazo acabou ontem.",
    "Procura a irmã, que entrou num prédio da Zona Alta para uma entrevista de emprego e não apareceu em câmera nenhuma depois.",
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
    rotulo_da_classe: str = "classe"  # no Cyberpunk a escolha se chama "papel"

    def _tabela(self) -> dict:
        """As classes (ou papéis) deste estilo, com as regras de cada uma."""
        return PAPEIS if self.sistema == CYBERPUNK else (CLASSES if self.sistema == FANTASIA else {})

    def descricao_da_classe(self, chave: str) -> str:
        """Linha mostrada na criação quando o jogador escolhe a classe ou o papel."""
        c = self._tabela().get(chave)
        if c is None:
            return ""
        if self.sistema == CYBERPUNK:
            siglas = "/".join(SIGLAS_CYBERPUNK[a] for a in c.proficiencias)
            corpo = "; ".join(f"{nome} ({uso})" for nome, uso in IMPLANTES_DO_PAPEL.get(chave, ()))
            return (f"{c.nome}: {c.descricao}. Vida {c.pv_base} + Corpo. "
                    f"Bônus do papel (+{BONUS_DO_PAPEL}) em testes de {siglas}." + (f" Implante: {corpo}." if corpo else ""))
        siglas = "/".join(SIGLAS_FANTASIA[a] for a in c.proficiencias)
        return (f"{c.nome}: {c.descricao}. PV {c.pv_base} + CON. "
                f"Proficiência (+{BONUS_PROFICIENCIA}) em testes de {siglas}.")

    def titulo_dos_atributos(self) -> str:
        if self.sistema == FANTASIA:
            return "ATRIBUTOS (compra por pontos: 8 a 15)"
        if self.sistema == CYBERPUNK:
            return f"ATRIBUTOS ({self.minimo} a {self.maximo}; d10 + atributo contra a dificuldade)"
        return "ATRIBUTOS"

    def valor_exibido(self, valor: int) -> str:
        return f"{valor} ({modificador(valor):+d})" if self.sistema == FANTASIA else str(valor)

    def custo(self, atributos: dict[str, int]) -> int:
        if self.sistema == FANTASIA:
            return sum(CUSTO_FANTASIA.get(atributos.get(a, self.minimo), 99) for a in self.atributos)
        return sum(atributos.get(a, 0) for a in self.atributos)

    def iniciais(self, classe: str = "") -> dict[str, int]:
        if self.sistema == FANTASIA and classe in CLASSES:
            return dict(CLASSES[classe].sugestao)
        if self.sistema == CYBERPUNK:
            if classe in PAPEIS:
                return dict(PAPEIS[classe].sugestao)
            return {a: self.pontos // len(self.atributos) for a in self.atributos}  # 5/5/5/5: ficha equilibrada
        return {a: self.minimo for a in self.atributos}

    def problemas(self, nome: str, atributos: dict[str, int], itens: list[str], classe: str = "") -> list[str]:
        if not self.classes:
            return problemas_da_criacao(nome, atributos, itens)
        problemas = []
        if not nome.strip():
            problemas.append("dê um nome ao personagem")
        if classe not in self._tabela():
            problemas.append("escolha um papel" if self.sistema == CYBERPUNK else "escolha uma classe")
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
        if not self.classes:
            return criar_ficha(nome, conceito, atributos, itens, historia)
        problemas = self.problemas(nome, atributos, itens, classe)
        if problemas:
            raise ValueError("; ".join(problemas))
        return FichaPersonagem(
            nome=nome.strip(), conceito=conceito.strip(),
            historia=" ".join(historia.split())[:TAMANHO_MAX_HISTORIA],
            sistema=self.sistema, classe=classe, atributos={a: atributos[a] for a in self.atributos},
        )

    def aleatorio(self, rng: random.Random | None = None) -> dict:
        """Personagem válido para uma partida rápida: nome, conceito, classe, atributos, itens, historia."""
        rng = rng or random.Random()
        if self.sistema == CYBERPUNK:
            papel = rng.choice(sorted(PAPEIS))
            return dict(nome=rng.choice(NOMES_ALEATORIOS_CYBERPUNK), conceito=rng.choice(CONCEITOS_CYBERPUNK),
                        classe=papel, atributos=self.iniciais(papel), itens=rng.sample(self.itens, self.n_itens),
                        historia=rng.choice(HISTORIAS_CYBERPUNK))
        if self.sistema != FANTASIA:
            nome, conceito, atributos, itens = personagem_aleatorio(rng)
            return dict(nome=nome, conceito=conceito, classe="", atributos=atributos, itens=itens,
                        historia=rng.choice(HISTORIAS_ALEATORIAS))
        classe = rng.choice(sorted(CLASSES))
        return dict(nome=rng.choice(NOMES_ALEATORIOS_FANTASIA), conceito=rng.choice(CONCEITOS_FANTASIA),
                    classe=classe, atributos=self.iniciais(classe), itens=rng.sample(self.itens, self.n_itens),
                    historia=rng.choice(HISTORIAS_FANTASIA))

    def derivados(self, atributos: dict[str, int], classe: str = "") -> str:
        if self.sistema == CYBERPUNK:
            papel = PAPEIS.get(classe)
            vida = vida_do_papel(classe, atributos.get("corpo", self.minimo)) if papel else "—"
            bonus = ("  Bônus do papel: " + ", ".join(NOMES_CYBERPUNK[a] for a in papel.proficiencias)) if papel else ""
            return f"Vida máx.: {vida}{bonus}"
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
    CYBERPUNK: RegrasDeCriacao(
        CYBERPUNK, ATRIBUTOS_CYBERPUNK, NOMES_CYBERPUNK,
        {"corpo": "brigar, arrombar, aguentar; aumenta a Vida", "reflexos": "atirar, esquivar, furtividade, pilotar",
         "tecnica": "invadir sistemas, consertar, tratar ferimentos", "atitude": "convencer, blefar, intimidar, negociar"},
        2, 8, PONTOS_CYBERPUNK, ITENS_CYBERPUNK, classes={k: c.nome for k, c in PAPEIS.items()},
        rotulo_da_classe="papel",
    ),
}
