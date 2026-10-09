"""
Sistemas de regras (um por estilo de história)
===============================================
Cada estilo de RPG tem a sua ficha e o seu jeito de resolver ações:

- "terror" — Terror Cósmico (inspirado nos RPGs de horror investigativo):
  Vida e Sanidade; Força, Agilidade e Intelecto (1 a 5); testes de d100
  contra a perícia (atributo x 15) e teste de Sanidade diante do horror.
- "fantasia" — Espada e Feitiçaria (inspirado no d20 do SRD 5.1, CC-BY-4.0):
  classe, Pontos de Vida e seis atributos (8 a 15, compra por pontos) com
  modificadores; testes de d20 + modificador (+ proficiência) contra uma
  dificuldade.
- "cyberpunk" — Cyberpunk (megacidade, corporações, implantes): papel, Vida
  e quatro atributos (2 a 8, 20 pontos); testes de d10 + atributo (+ bônus
  do papel) contra uma dificuldade. Entrou depois das Rodadas 12 e 13: não
  foi medido com modelo real (ver README).

Os testes são a parte SIMBÓLICA da resolução: o código decide QUAL atributo
a ação exige (por palavras-chave da ação do jogador), rola o dado e informa
o resultado ao modelo, que só narra o sucesso ou a falha. Assim o LLM não
"decide" se o personagem consegue — e não precisa de uma chamada extra.
"""

from __future__ import annotations

import random
import re
import unicodedata
from dataclasses import asdict, dataclass

TERROR = "terror"
FANTASIA = "fantasia"
CYBERPUNK = "cyberpunk"
NOMES_SISTEMAS = {TERROR: "Terror Cósmico", FANTASIA: "Espada e Feitiçaria", CYBERPUNK: "Cyberpunk"}
DESCRICOES_SISTEMAS = {
    TERROR: "Investigação e horror: Vida, Sanidade e testes de d100. O mundo é maior do que a mente aguenta.",
    FANTASIA: "Aventura e combate: classe, Pontos de Vida, seis atributos e testes de d20.",
    CYBERPUNK: "Neon e concreto: papel, Vida, quatro atributos e testes de d10. Na megacidade, tudo tem dono e preço.",
}
# estilos cuja ficha não tem Sanidade
SEM_SANIDADE = frozenset({FANTASIA, CYBERPUNK})

# ------------------------------------------------------------- terror ---
ATRIBUTOS_TERROR = ("forca", "agilidade", "intelecto")
NOMES_TERROR = {"forca": "Força", "agilidade": "Agilidade", "intelecto": "Intelecto"}
MULTIPLICADOR_PERICIA = 15  # atributo 1..5 -> 15%..75% de chance no d100
MULTIPLICADOR_SANIDADE = 5  # teste de Sanidade: d100 <= Sanidade atual x 5

# ----------------------------------------------------------- fantasia ---
ATRIBUTOS_FANTASIA = ("forca", "destreza", "constituicao", "inteligencia", "sabedoria", "carisma")
NOMES_FANTASIA = {
    "forca": "Força", "destreza": "Destreza", "constituicao": "Constituição",
    "inteligencia": "Inteligência", "sabedoria": "Sabedoria", "carisma": "Carisma",
}
SIGLAS_FANTASIA = {
    "forca": "FOR", "destreza": "DES", "constituicao": "CON",
    "inteligencia": "INT", "sabedoria": "SAB", "carisma": "CAR",
}
DIFICULDADE_PADRAO = 12  # CD de uma tarefa "média" para um aventureiro de nível 1
BONUS_PROFICIENCIA = 2  # nível 1


@dataclass(frozen=True)
class Classe:
    nome: str
    pv_base: int  # PV máximos = pv_base + modificador de Constituição
    proficiencias: tuple[str, ...]  # atributos em que soma o bônus de proficiência
    sugestao: dict  # distribuição recomendada (custa exatamente 27 pontos)
    descricao: str


CLASSES = {
    "guerreiro": Classe("Guerreiro", 10, ("forca", "constituicao"),
                        {"forca": 15, "constituicao": 14, "destreza": 13, "sabedoria": 12, "carisma": 10, "inteligencia": 8},
                        "combate corpo a corpo; muitos PV"),
    "ladino": Classe("Ladino", 8, ("destreza", "carisma"),
                     {"destreza": 15, "carisma": 14, "inteligencia": 13, "constituicao": 12, "sabedoria": 10, "forca": 8},
                     "furtividade, fechaduras, lábia"),
    "mago": Classe("Mago", 6, ("inteligencia", "sabedoria"),
                   {"inteligencia": 15, "constituicao": 14, "destreza": 13, "sabedoria": 12, "carisma": 10, "forca": 8},
                   "magia e conhecimento; frágil"),
    "clerigo": Classe("Clérigo", 8, ("sabedoria", "carisma"),
                      {"sabedoria": 15, "constituicao": 14, "forca": 13, "carisma": 12, "inteligencia": 10, "destreza": 8},
                      "fé, cura e presença"),
}


# ---------------------------------------------------------- cyberpunk ---
ATRIBUTOS_CYBERPUNK = ("corpo", "reflexos", "tecnica", "atitude")
NOMES_CYBERPUNK = {"corpo": "Corpo", "reflexos": "Reflexos", "tecnica": "Técnica", "atitude": "Atitude"}
SIGLAS_CYBERPUNK = {"corpo": "COR", "reflexos": "REF", "tecnica": "TEC", "atitude": "ATI"}
DIFICULDADE_CYBERPUNK = 12  # d10 + atributo: 5 acerta em 40%; 8 com o bônus do papel, em 80%
BONUS_DO_PAPEL = 2

# O "papel" faz as vezes da classe (mesmo formato): Vida máxima = pv_base + Corpo; o bônus do papel
# entra nos testes dos atributos em `proficiencias`; a sugestão soma exatamente 20 pontos.
PAPEIS = {
    "mercenario": Classe("Mercenário", 8, ("corpo", "reflexos"),
                         {"corpo": 7, "reflexos": 6, "atitude": 4, "tecnica": 3},
                         "combate e armas; aguenta pancada"),
    "hacker": Classe("Hacker", 5, ("tecnica", "reflexos"),
                     {"tecnica": 8, "reflexos": 5, "atitude": 4, "corpo": 3},
                     "invade redes, câmeras e trancas eletrônicas; frágil"),
    "tecnico": Classe("Técnico", 6, ("tecnica", "corpo"),
                      {"tecnica": 7, "corpo": 5, "reflexos": 4, "atitude": 4},
                      "conserta, improvisa e trata ferimentos"),
    "intermediario": Classe("Intermediário", 6, ("atitude", "reflexos"),
                            {"atitude": 8, "reflexos": 5, "tecnica": 4, "corpo": 3},
                            "negocia, blefa e conhece todo mundo"),
}


# O implante que cada papel traz no corpo (só narrativa: não muda os dados). Partida livre de 08/10/2026 (llama3):
# "eu possuo algum implante cibernético?" — a ficha não dizia nada, e o Mestre desconversou. (nome, o que faz)
IMPLANTES_DO_PAPEL = {
    "mercenario": (("braço cibernético reforçado", "força de máquina no braço esquerdo"),),
    "hacker": (("interface neural", "porta na nuca que liga o deck direto no cérebro"),),
    "tecnico": (("dedos-ferramenta", "chave, alicate e soldador embutidos nos dedos"),),
    "intermediario": (("comunicador subvocal", "fala por rádio sem abrir a boca"),),
}


def implantes(sistema: str, papel: str) -> tuple[tuple[str, str], ...]:
    """Os implantes de um personagem: só o Cyberpunk tem, e vêm do papel."""
    return IMPLANTES_DO_PAPEL.get(papel, ()) if sistema == CYBERPUNK else ()


def vida_do_papel(papel: str, corpo: int) -> int:
    p = PAPEIS.get(papel) or PAPEIS["mercenario"]
    return max(1, p.pv_base + corpo)


def classe_ou_papel(chave: str) -> Classe | None:
    """A classe (Espada e Feitiçaria) ou o papel (Cyberpunk) com esta chave; as chaves não se repetem."""
    return CLASSES.get(chave) or PAPEIS.get(chave)


def modificador(valor: int) -> int:
    """Modificador de atributo do d20: 10-11 -> 0, 15 -> +2, 8 -> -1."""
    return (valor - 10) // 2


def pv_maximos(classe: str, constituicao: int) -> int:
    c = CLASSES.get(classe) or CLASSES["guerreiro"]
    return max(1, c.pv_base + modificador(constituicao))


# ------------------------------------------- qual atributo a ação usa ---

def _normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in t if not unicodedata.combining(c))


def _verbos(*palavras: str) -> str:
    return r"\b(" + "|".join(palavras) + r")\b"


_FORCA = ("ataco|atacar|golpeio|golpear|soco|socar|chuto|chutar|empurro|empurrar|arrombo|arrombar|"
          "forco|forcar|quebro|quebrar|derrubo|derrubar|levanto|levantar|luto|lutar|arrasto|arrastar|"
          "arranco|arrancar|estrangulo|esmago")
_AGIL = ("fujo|fugir|corro|correr|salto|saltar|pulo|pular|esquivo|esquivar|desvio|desviar|escondo|esconder|"
         "esgueiro|esgueirar|escalo|escalar|atiro|atirar|disparo|disparar|arremesso|arremessar|lanco|lancar|"
         "roubo|roubar|furto|furtar|destranco|destrancar|desarmo|desarmar")
_INTELECTO = ("decifro|decifrar|traduzo|traduzir|investigo|investigar|examino|examinar|analiso|analisar|"
              "estudo|estudar|deduzo|deduzir|identifico|identificar")
_CONSTITUICAO = "resisto|resistir|aguento|aguentar|suporto|suportar"
_SABEDORIA = "rastreio|rastrear|escuto|escutar|rezo|rezar|oro|orar|curo|curar|medito|meditar"
_CARISMA = ("convenco|convencer|persuado|persuadir|minto|mentir|engano|enganar|intimido|intimidar|"
            "ameaco|ameacar|barganho|barganhar|negocio|negociar|seduzo|seduzir|blefo|blefar")

# Cyberpunk: os mesmos verbos de risco, mais os do gênero (invadir um sistema, pilotar, subornar)
_TECNICA = (_INTELECTO + "|hackeio|hackear|haqueio|haquear|craqueio|craquear|decodifico|decodificar|descriptografo|"
            "descriptografar|conserto|consertar|reparo|reparar|programo|programar|reprogramo|reprogramar|"
            "desativo|desativar|saboto|sabotar|desbloqueio|desbloquear|rastreio|rastrear|curo|curar|opero|operar|"
            "suturo|suturar|soldo|soldar|clono|clonar"
            # "invado a rede", "invado o sistema de câmeras" (invadir um prédio não é um teste de Técnica)
            r"|(?:invado|invadir)\s+(?:\w+\s+){0,3}?(?:rede|redes|sistema|sistemas|servidor|servidores|terminal|"
            r"banco de dados|cameras|firewall|mainframe|conta|contas|drone|drones|painel|computador|console)")
_REFLEXOS = _AGIL + "|piloto|pilotar|manobro|manobrar|persigo|perseguir|miro|mirar"
_ATITUDE = _CARISMA + "|suborno|subornar|chantageio|chantagear|pressiono|pressionar"

GATILHOS = {
    CYBERPUNK: {
        "corpo": re.compile(_verbos(_FORCA, _CONSTITUICAO)),
        "reflexos": re.compile(_verbos(_REFLEXOS)),
        "tecnica": re.compile(_verbos(_TECNICA)),
        "atitude": re.compile(_verbos(_ATITUDE)),
    },
    TERROR: {
        "forca": re.compile(_verbos(_FORCA)),
        "agilidade": re.compile(_verbos(_AGIL)),
        "intelecto": re.compile(_verbos(_INTELECTO)),
    },
    FANTASIA: {
        "forca": re.compile(_verbos(_FORCA)),
        "destreza": re.compile(_verbos(_AGIL)),
        "constituicao": re.compile(_verbos(_CONSTITUICAO)),
        "inteligencia": re.compile(_verbos(_INTELECTO)),
        "sabedoria": re.compile(_verbos(_SABEDORIA)),
        "carisma": re.compile(_verbos(_CARISMA)),
    },
}


def atributo_da_acao(sistema: str, entrada: str) -> str | None:
    """
    Atributo testado pela ação (o verbo de risco que aparece PRIMEIRO), ou
    None para ações sem risco — olhar, conversar, andar, pegar não são testadas.
    """
    texto = _normalizar(entrada)
    achados = []
    for atributo, padrao in GATILHOS.get(sistema, {}).items():
        m = padrao.search(texto)
        if m:
            achados.append((m.start(), atributo))
    return min(achados)[1] if achados else None


# Ações em que PERDER o teste machuca: brigar, forçar uma passagem, saltar, fugir. Falhar em se esconder, em
# decifrar ou em convencer tem outro custo (ser visto, não entender, ouvir um não), mas não fere.
_FERE_NA_FALHA = re.compile(_verbos(
    "ataco|atacar|golpeio|golpear|soco|socar|chuto|chutar|luto|lutar|estrangulo|esmago|arrombo|arrombar|"
    "forco|forcar|derrubo|derrubar|fujo|fugir|corro|correr|salto|saltar|pulo|pular|esquivo|esquivar|"
    "desvio|desviar|escalo|escalar"))
DANO_DA_FALHA = 1  # falha comum num teste de risco físico
DANO_DO_DESASTRE = 2  # 1 natural no d20; 96 a 100 no d100


def falha_fere(entrada: str) -> bool:
    """A ação é das que machucam quando o dado falha? (a consequência é da regra, não do modelo)"""
    return bool(_FERE_NA_FALHA.search(_normalizar(entrada)))


def dano_do_teste(teste: dict | None, entrada: str) -> int:
    """
    Vida perdida por causa do dado: 0 se o teste deu certo ou a ação não é de risco físico.
    Rodada 12 completa: em 8 partidas de 40 turnos houve de 7 a 8 testes e de 3 a 5 falhas por partida, e a
    vida mudou 1 vez em 320 turnos, porque dependia de o modelo marcar o ferimento.
    """
    if not teste or teste.get("tipo") != "acao" or teste.get("sucesso") or not falha_fere(entrada):
        return 0
    return DANO_DO_DESASTRE if teste.get("grau") == "desastre" else DANO_DA_FALHA


# -------------------------------------------------------------- testes ---

@dataclass
class Teste:
    tipo: str  # "acao" ou "sanidade"
    atributo: str
    rotulo: str  # nome do atributo exibido
    dado: str  # "d20" ou "d100"
    rolagem: int
    bonus: int
    total: int
    alvo: int  # dificuldade (d20) ou chance máxima (d100)
    sucesso: bool
    grau: str = ""  # "", "crítico", "extremo", "desastre"

    def descricao(self) -> str:
        if self.dado in ("d20", "d10"):
            conta = (f"{self.dado} = {self.rolagem} {'+' if self.bonus >= 0 else '-'} {abs(self.bonus)} = {self.total} "
                     f"contra dificuldade {self.alvo}")
        else:
            conta = f"d100 = {self.rolagem} contra {self.alvo}%"
        resultado = "SUCESSO" if self.sucesso else "FALHA"
        if self.grau:
            resultado += f" ({self.grau})"
        return f"Teste de {self.rotulo}: {conta} → {resultado}"

    def instrucao_para_mestre(self, acao: str = "") -> str:
        if self.sucesso:
            como = ("narre um resultado excepcional" if self.grau in ("crítico", "extremo")
                    else "narre a tentativa dando certo")
            fato = "o personagem CONSEGUE fazer o que tentou"
        else:
            como = ("narre um fracasso com uma complicação séria (sem matar o personagem só por isso)"
                    if self.grau == "desastre" else "narre a tentativa falhando, com uma consequência coerente")
            fato = "o personagem NÃO consegue fazer o que tentou"
        if acao:
            fato += f" ('{acao.strip()[:120]}')"
        # Rodada 6: os modelos citavam "sua Inteligência de 8 (+1)" e "18 contra a dificuldade 12" na narração
        return (f"Teste de dados (já rolado pelo sistema — respeite o resultado): {self.descricao()}. "
                f"Resultado: {fato}. {como[0].upper() + como[1:]}; não transforme falha em sucesso nem "
                "sucesso em falha. Não cite números, dados, atributos nem a dificuldade na narração.")

    def como_dict(self) -> dict:
        return asdict(self)


def valor_do_atributo(ficha, atributo: str) -> int:
    sistema = getattr(ficha, "sistema", TERROR)
    if sistema == FANTASIA:
        return int(ficha.atributos.get(atributo, 10))
    if sistema == CYBERPUNK:
        return int(ficha.atributos.get(atributo, 4))
    return int(getattr(ficha, atributo, 3))


def rolar_teste(ficha, atributo: str, rng: random.Random, dificuldade: int = DIFICULDADE_PADRAO) -> Teste:
    valor = valor_do_atributo(ficha, atributo)
    if getattr(ficha, "sistema", TERROR) == CYBERPUNK:
        papel = PAPEIS.get(ficha.classe)
        bonus = valor + (BONUS_DO_PAPEL if papel and atributo in papel.proficiencias else 0)
        d = rng.randint(1, 10)
        total = d + bonus
        if d == 10:
            sucesso, grau = True, "crítico"
        elif d == 1:
            sucesso, grau = False, "desastre"
        else:
            sucesso, grau = total >= DIFICULDADE_CYBERPUNK, ""
        return Teste("acao", atributo, NOMES_CYBERPUNK[atributo], "d10", d, bonus, total, DIFICULDADE_CYBERPUNK, sucesso, grau)
    if getattr(ficha, "sistema", TERROR) == FANTASIA:
        classe = CLASSES.get(ficha.classe)
        bonus = modificador(valor) + (BONUS_PROFICIENCIA if classe and atributo in classe.proficiencias else 0)
        d = rng.randint(1, 20)
        total = d + bonus
        if d == 20:
            sucesso, grau = True, "crítico"
        elif d == 1:
            sucesso, grau = False, "desastre"
        else:
            sucesso, grau = total >= dificuldade, ""
        return Teste("acao", atributo, NOMES_FANTASIA[atributo], "d20", d, bonus, total, dificuldade, sucesso, grau)
    alvo = valor * MULTIPLICADOR_PERICIA
    d = rng.randint(1, 100)
    sucesso = d <= alvo
    grau = "extremo" if d <= alvo // 5 else ("desastre" if d >= 96 and not sucesso else "")
    return Teste("acao", atributo, NOMES_TERROR.get(atributo, atributo), "d100", d, 0, d, alvo, sucesso, grau)


def teste_da_acao(ficha, entrada: str, rng: random.Random) -> Teste | None:
    """Rola o teste que a ação exige, ou None se a ação não tem risco."""
    atributo = atributo_da_acao(getattr(ficha, "sistema", TERROR), entrada)
    return rolar_teste(ficha, atributo, rng) if atributo else None


def teste_de_sanidade(ficha, perda: int, rng: random.Random) -> tuple[Teste, int]:
    """
    Terror: diante do horror, d100 contra Sanidade atual x 5. Sucesso reduz
    a perda pela metade (mínimo 1). Devolve (teste, perda final, negativa).
    """
    alvo = ficha.sanidade * MULTIPLICADOR_SANIDADE
    d = rng.randint(1, 100)
    sucesso = d <= alvo
    final = -max(1, abs(perda) // 2) if sucesso else -abs(perda)
    return Teste("sanidade", "sanidade", "Sanidade", "d100", d, 0, d, alvo, sucesso), final


# ------------------------------------------------------- companheiros ---
# A ficha de um companheiro recrutado é gerada pelo SISTEMA a partir do papel
# ("guarda", "sacerdotisa"...), não pelo modelo: os números ficam coerentes
# com as regras do estilo e são reproduzíveis.
MAX_COMPANHEIROS = 3

PAPEIS_FANTASIA = {
    "guerreiro": ("guarda", "soldado", "mercenari", "cavaleir", "gladiador", "capita", "barbar", "ferreir",
                  "vigia", "sentinela", "guerreir", "lutador"),
    "ladino": ("ladra", "ladrao", "batedor", "espia", "pirata", "contrabandista", "assassin", "arqueir",
               "cacador", "cacadora", "ladin"),
    "mago": ("mago", "maga", "feiticeir", "bruxo", "bruxa", "alquimista", "erudit", "sabio", "sabia", "aprendiz"),
    "clerigo": ("sacerdot", "monge", "curandeir", "clerig", "padre", "freira", "devot", "peregrin"),
}
PAPEIS_TERROR = {
    "forca": ("guarda", "policial", "marinheir", "estivador", "soldado", "pescador", "ferreir", "lenhador"),
    "agilidade": ("ladra", "ladrao", "batedor", "cacador", "cacadora", "contrabandista", "menino", "menina", "acrobata"),
    "intelecto": ("medic", "professor", "padre", "bibliotecari", "jornalista", "estudante", "detetive", "erudit"),
}


PAPEIS_DE_COMPANHEIRO_CYBERPUNK = {
    "mercenario": ("mercenari", "soldado", "seguranca", "guarda", "capanga", "policial", "militar", "lutador",
                   "atirador", "cacador", "cacadora", "samurai", "motoqueir"),
    "hacker": ("hacker", "invasor", "programador", "analista", "pirata", "decodificador"),
    "tecnico": ("tecnic", "mecanic", "medic", "engenheir", "cirurgi", "doutor", "enfermeir", "cientista"),
    "intermediario": ("intermediari", "contrabandista", "negociante", "traficante", "informante", "jornalista",
                      "executiv", "vendedor", "barman", "detetive", "advogad", "cantor"),
}


def _papel_em(papel: str, tabela: dict) -> str | None:
    texto = _normalizar(papel)
    for chave, radicais in tabela.items():
        if any(r in texto for r in radicais):
            return chave
    return None


def ficha_de_companheiro(sistema: str, papel: str, rng: random.Random) -> dict:
    """classe e atributos de um companheiro, a partir do papel dele na história."""
    if sistema == CYBERPUNK:
        chave = _papel_em(papel, PAPEIS_DE_COMPANHEIRO_CYBERPUNK) or "mercenario"
        return {"classe": chave, "atributos": dict(PAPEIS[chave].sugestao)}
    if sistema == FANTASIA:
        classe = _papel_em(papel, PAPEIS_FANTASIA) or "guerreiro"
        return {"classe": classe, "atributos": dict(CLASSES[classe].sugestao)}
    principal = _papel_em(papel, PAPEIS_TERROR) or rng.choice(ATRIBUTOS_TERROR)
    atributos = {a: 2 for a in ATRIBUTOS_TERROR}
    atributos[principal] = 4
    outro = rng.choice([a for a in ATRIBUTOS_TERROR if a != principal])
    atributos[outro] += 1  # total 9 pontos, como o personagem do jogador
    return {"classe": "", "atributos": atributos}
