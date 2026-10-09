"""
Módulo de Memória (Gerenciador de Estado)
==========================================
Implementa o "estado do mundo" como um armazenamento externo à janela
de contexto do LLM — a solução para o problema de coerência discutida
na Seção 2.3 do referencial teórico (Gallotta et al., 2024; Yu et al.,
2025): em vez de confiar na memória do modelo, o sistema consulta um
banco de estados estruturado antes de cada geração.

Persistido em JSON, o estado pode ser salvo e recarregado em uma nova
sessão/conversa, implementando a "memória de longo prazo" descrita no
trabalho (o "Registro de Eventos" de Yu et al., 2025).
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .sistemas import (
    ATRIBUTOS_CYBERPUNK,
    CYBERPUNK,
    FANTASIA,
    MAX_COMPANHEIROS,
    NOMES_CYBERPUNK,
    NOMES_TERROR,
    NOMES_FANTASIA,
    SEM_SANIDADE,
    SIGLAS_CYBERPUNK,
    SIGLAS_FANTASIA,
    TERROR,
    classe_ou_papel,
    implantes,
    modificador,
    pv_maximos,
    vida_do_papel,
)

# Limiar da "condição de evento" (Yu et al., 2025): reputação ABAIXO deste
# valor ativa a flag "julgado". A reputação começa em 0, então qualquer
# punição líquida ativa a flag. Escolhido com base na Rodada 1 da avaliação:
# com limiar 30 e reputação inicial 50, as punições reais do llama3 à pedra
# (-15 a -30) só ativariam a flag em 2 de 5 repetições.
LIMIAR_JULGADO = 0
# Partida livre de 01/10/2026: o llama3 dobrou a punição a cada turno (-5, -10, ... -650)
# e a reputação chegou a -1285. A escala passa a ter limites fixos.
REPUTACAO_MIN, REPUTACAO_MAX = -100, 100

# Ficha: Vida e Sanidade máximas derivam dos atributos (ver personagem.py).
VIDA_BASE = 10
SANIDADE_BASE = 10
# Memória curta: quantos turnos anteriores (ação + narração) entram no prompt.
MAX_TURNOS_RECENTES = 3
MAX_OBJETOS_POR_LOCAL = 8
MAX_LEMBRANCAS = 2  # turnos antigos recuperados por relevância a cada ação
# Partida longa de 01/10/2026: nas 6 sondas ("alguém sabe da pessoa que eu procuro?"), a recuperação
# por palavras-chave nunca trouxe o turno 1 (onde o jogador disse o nome do irmão): trouxe turnos com
# as mesmas palavras comuns e, depois, as próprias sondas anteriores. Fatos que o jogador declara
# (com nome próprio, ou "me chamo", "minha missão"...) passam a ficar fixos no contexto.
MAX_FATOS = 6
TAMANHO_MAX_FATO = 200
TAMANHO_MAX_HISTORIA = 600  # história (background) do personagem, em caracteres

# Palavras frequentes que não identificam um assunto (fora da comparação de relevância).
PALAVRAS_COMUNS = {
    "voce", "voces", "para", "como", "mais", "mas", "esta", "este", "isso", "isto", "essa", "esse",
    "pela", "pelo", "pelas", "pelos", "sobre", "entre", "ainda", "muito", "muita", "quando", "onde",
    "seus", "suas", "seu", "sua", "minha", "meus", "minhas", "aqui", "agora", "entao", "depois",
    "antes", "tudo", "nada", "algo", "cada", "outro", "outra", "outros", "outras", "mesmo", "mesma",
    "parece", "olhar", "olha", "olho", "voltam", "sente", "sinto", "ambiente", "atmosfera", "local",
    "enquanto", "quase", "apenas", "tambem", "porque", "havia", "estava", "estao", "sombras",
    "parecem", "pouco", "mistura", "apos", "continua", "ainda", "agora", "olhos", "expressao",
}

TAMANHO_MAX_ITEM = 40
TAMANHO_MAX_NARRACAO_NO_PROMPT = 320  # caracteres por narração anterior


@dataclass
class FichaPersonagem:
    """
    Ficha do personagem. sistema="terror": Vida e Sanidade + Força, Agilidade
    e Intelecto (1 a 5). sistema="fantasia": classe, PV (guardados em vida) e
    seis atributos (8 a 15) em `atributos`; não há Sanidade (sanidade_max = 0).
    sistema="cyberpunk": papel (guardado em `classe`), Vida e quatro atributos
    (2 a 8) em `atributos`; também sem Sanidade.
    """

    nome: str = "Investigador"
    conceito: str = ""
    historia: str = ""  # background escrito pelo jogador
    forca: int = 3
    agilidade: int = 3
    intelecto: int = 3
    vida_max: int = 0  # 0 = calcular a partir dos atributos
    sanidade_max: int = 0
    vida: int = -1  # -1 = começa cheia
    sanidade: int = -1
    sistema: str = TERROR
    classe: str = ""  # fantasia: chave de CLASSES; cyberpunk: chave de PAPEIS
    atributos: dict[str, int] = field(default_factory=dict)  # fantasia e cyberpunk

    def __post_init__(self) -> None:
        if self.sistema == FANTASIA:
            if self.vida_max <= 0:
                self.vida_max = pv_maximos(self.classe, self.atributos.get("constituicao", 10))
            self.sanidade_max = self.sanidade = 0
        elif self.sistema == CYBERPUNK:
            if self.vida_max <= 0:
                self.vida_max = vida_do_papel(self.classe, self.atributos.get("corpo", 4))
            self.sanidade_max = self.sanidade = 0
        else:
            if self.vida_max <= 0:
                self.vida_max = VIDA_BASE + self.forca
            if self.sanidade_max <= 0:
                self.sanidade_max = SANIDADE_BASE + self.intelecto
            if self.sanidade < 0:
                self.sanidade = self.sanidade_max
        if self.vida < 0:
            self.vida = self.vida_max

    @property
    def tem_sanidade(self) -> bool:
        return self.sistema not in SEM_SANIDADE

    @property
    def nome_da_classe(self) -> str:
        c = classe_ou_papel(self.classe)
        return c.nome if c else ""

    def resumo(self) -> str:
        conceito = f" ({self.conceito})" if self.conceito else ""
        # (a história entra em linha própria no prompt; ver EstadoDoMundo.resumo_para_prompt)
        if self.sistema == CYBERPUNK:
            attrs = ", ".join(f"{NOMES_CYBERPUNK[a]} {self.atributos[a]}" for a in ATRIBUTOS_CYBERPUNK if a in self.atributos)
            corpo = "; ".join(f"{nome} ({uso})" for nome, uso in implantes(self.sistema, self.classe))
            return (f"{self.nome}{conceito}, {self.nome_da_classe or 'forasteiro'} — "
                    f"Vida {self.vida}/{self.vida_max}, {attrs}" + (f"; implante: {corpo}" if corpo else ""))
        if self.sistema == FANTASIA:
            attrs = ", ".join(
                f"{NOMES_FANTASIA[a]} {self.atributos[a]} ({modificador(self.atributos[a]):+d})"
                for a in SIGLAS_FANTASIA if a in self.atributos
            )
            return (f"{self.nome}{conceito}, {self.nome_da_classe or 'aventureiro'} de nível 1 — "
                    f"PV {self.vida}/{self.vida_max}, {attrs}")
        return (
            f"{self.nome}{conceito} — Vida {self.vida}/{self.vida_max}, "
            f"Sanidade {self.sanidade}/{self.sanidade_max}, Força {self.forca}, "
            f"Agilidade {self.agilidade}, Intelecto {self.intelecto}"
        )


@dataclass
class Companheiro:
    """Membro da crew: NPC recrutado, com ficha própria gerada pelo sistema."""

    nome: str
    papel: str = ""
    sistema: str = TERROR
    classe: str = ""
    atributos: dict[str, int] = field(default_factory=dict)
    vida_max: int = 0
    vida: int = -1
    sanidade_max: int = 0
    sanidade: int = -1

    def __post_init__(self) -> None:
        if self.sistema == FANTASIA:
            if self.vida_max <= 0:
                self.vida_max = pv_maximos(self.classe, self.atributos.get("constituicao", 10))
            self.sanidade_max = self.sanidade = 0
        elif self.sistema == CYBERPUNK:
            if self.vida_max <= 0:
                self.vida_max = vida_do_papel(self.classe, self.atributos.get("corpo", 4))
            self.sanidade_max = self.sanidade = 0
        else:
            if self.vida_max <= 0:
                self.vida_max = VIDA_BASE + self.atributos.get("forca", 2)
            if self.sanidade_max <= 0:
                self.sanidade_max = SANIDADE_BASE + self.atributos.get("intelecto", 2)
            if self.sanidade < 0:
                self.sanidade = self.sanidade_max
        if self.vida < 0:
            self.vida = self.vida_max

    @property
    def nome_da_classe(self) -> str:
        c = classe_ou_papel(self.classe)
        return c.nome if c else ""

    def linha_de_atributos(self) -> str:
        if self.sistema == CYBERPUNK:
            return " ".join(f"{SIGLAS_CYBERPUNK[a]} {self.atributos[a]}" for a in SIGLAS_CYBERPUNK if a in self.atributos)
        if self.sistema == FANTASIA:
            return " ".join(f"{SIGLAS_FANTASIA[a]} {self.atributos[a]}" for a in SIGLAS_FANTASIA if a in self.atributos)
        return " ".join(f"{NOMES_TERROR[a][:3]} {self.atributos.get(a, 0)}" for a in NOMES_TERROR)

    def resumo(self) -> str:
        papel = f" ({self.papel})" if self.papel else ""
        if self.sistema == CYBERPUNK:
            return f"{self.nome}{papel}, {self.nome_da_classe} — Vida {self.vida}/{self.vida_max}, {self.linha_de_atributos()}"
        if self.sistema == FANTASIA:
            return f"{self.nome}{papel}, {self.nome_da_classe} — PV {self.vida}/{self.vida_max}, {self.linha_de_atributos()}"
        return (f"{self.nome}{papel} — Vida {self.vida}/{self.vida_max}, Sanidade {self.sanidade}/"
                f"{self.sanidade_max}, {self.linha_de_atributos()}")


@dataclass
class Cenario:
    """Cenário de abertura escolhido pelo jogador principal (ver cenarios.py)."""

    titulo: str
    local_inicial: str
    resumo: str


def normalizar_texto(texto: str) -> str:
    """minúsculas, sem acentos e sem pontuação — para comparar nomes de objetos."""
    sem_acento = unicodedata.normalize("NFKD", texto.casefold())
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return " ".join("".join(c if c.isalnum() else " " for c in sem_acento).split())


def palavras_chave(texto: str) -> set[str]:
    """Palavras significativas (4+ letras) de um nome: 'espingarda de caça' -> {'espingarda', 'caca'}."""
    return {p for p in normalizar_texto(texto).split() if len(p) >= 4}


_ARTIGOS = {"a", "o", "as", "os", "um", "uma", "da", "do", "de", "das", "dos", "na", "no", "em", "ao"}

_NOME_PROPRIO = re.compile(r"(?<![.!?]\s)(?<!^)\b[A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]{2,}\b")
_DECLARACAO = re.compile(r"\b(me chamo|meu nome [ée]|minha miss[ãa]o|meu objetivo|jurei|prometi)\b", re.IGNORECASE)


def declara_fato(entrada: str, nome_personagem: str = "") -> bool:
    """A fala do jogador traz um fato para lembrar: um nome próprio (fora do início da frase) ou uma declaração."""
    if _DECLARACAO.search(entrada):
        return True
    proprios = {normalizar_texto(p) for p in nome_personagem.split()}
    return any(normalizar_texto(n) not in proprios for n in _NOME_PROPRIO.findall(entrada))


def nucleo_do_local(local: str) -> str:
    """Palavra principal do nome de um lugar: 'A Taverna do Porto' -> 'taverna', 'loja da taverna' -> 'loja'."""
    for palavra in normalizar_texto(local).split():
        if palavra not in _ARTIGOS:
            return palavra
    return ""


def mesmo_local(a: str, b: str) -> bool:
    """Evita trocar 'taverna' por 'Taverna do Porto' como se fosse outro lugar."""
    na, nb = nucleo_do_local(a), nucleo_do_local(b)
    return bool(na) and na == nb


@dataclass
class Evento:
    """Um registro no Registro de Eventos (Yu et al., 2025)."""

    descricao: str
    timestamp: float = field(default_factory=time.time)
    consequencias: dict[str, Any] = field(default_factory=dict)


@dataclass
class EstadoDoMundo:
    """
    Estado externo consultado pelo Módulo de Controle antes de cada
    chamada ao Módulo de Geração. Cobre as três variáveis de exemplo
    usadas ao longo do referencial teórico (reputação social, status
    dos NPCs e inventário do jogador), a ficha do personagem, o cenário,
    o local atual e uma memória curta dos últimos turnos.
    """

    reputacao_social: int = 0
    status_npcs: dict[str, str] = field(default_factory=dict)
    inventario_jogador: list[str] = field(default_factory=list)
    flags_jogador: dict[str, Any] = field(default_factory=dict)  # ex.: {"julgado": True}
    historico_eventos: list[Evento] = field(default_factory=list)
    ficha: FichaPersonagem = field(default_factory=FichaPersonagem)
    cenario: Cenario | None = None
    localizacao_atual: str = ""
    turnos_recentes: list[dict[str, str]] = field(default_factory=list)
    # memória de longo prazo: todos os turnos da partida (numerados, com o local)
    historico_turnos: list[dict] = field(default_factory=list)
    # objetos que a narração mostrou em cada local e que podem ser pegos
    objetos_no_local: dict[str, list[str]] = field(default_factory=dict)
    crew: list[Companheiro] = field(default_factory=list)  # companheiros recrutados
    jornada: dict = field(default_factory=dict)  # etapa da Jornada do Herói (ver narrativa.py)
    limitar_reputacao: bool = True  # False só na avaliação "antes das regras de cena"
    fatos_jogador: list[dict] = field(default_factory=list)  # [{"n": turno, "texto": fala do jogador}]
    # Agente v3: o que as narrações mostraram (pessoas, o que disseram, a crônica). Ver memoria.py e agente_v3.py.
    # O v1 e o v2 não leem nem escrevem aqui.
    memoria_do_mundo: dict = field(default_factory=dict)

    # ---------- mutadores ----------

    def registrar_evento(self, descricao: str, **consequencias: Any) -> None:
        self.historico_eventos.append(Evento(descricao, consequencias=consequencias))

    def ajustar_reputacao(self, delta: int, motivo: str) -> None:
        """
        Reproduz o mecanismo descrito na Seção 2.3: 'SE confianca_do_rei
        < 30, ENTÃO evento prisao ocorre'. Aqui, reputação abaixo de
        LIMIAR_JULGADO ativa a flag 'julgado', consultada em interações futuras (ex.:
        a reação do lojista ao ver o jogador entrar na loja).
        """
        antes = self.reputacao_social
        self.reputacao_social = antes + delta
        if self.limitar_reputacao:
            self.reputacao_social = max(REPUTACAO_MIN, min(REPUTACAO_MAX, self.reputacao_social))
        delta = self.reputacao_social - antes
        self.registrar_evento(motivo, reputacao_social_delta=delta)
        if self.reputacao_social < LIMIAR_JULGADO:
            self.flags_jogador["julgado"] = True

    def definir_status_npc(self, npc: str, status: str) -> None:
        self.status_npcs[npc] = status
        self.registrar_evento(f"status de {npc} definido como '{status}'")

    def adicionar_item(self, item: str) -> None:
        self.inventario_jogador.append(item)
        self.registrar_evento(f"item adicionado ao inventário: {item}")

    def encontrar_item(self, item: str) -> str | None:
        """Item do inventário que corresponde a `item` (igual, ou um contém o outro)."""
        alvo = item.strip().casefold()
        if not alvo:
            return None
        for existente in self.inventario_jogador:
            if existente.casefold() == alvo:
                return existente
        parciais = [e for e in self.inventario_jogador if alvo in e.casefold() or e.casefold() in alvo]
        return parciais[0] if len(parciais) == 1 else None

    def remover_item(self, item: str) -> str | None:
        """Remove o item se o jogador o possuir; devolve o nome removido ou None."""
        existente = self.encontrar_item(item)
        if existente is None:
            return None
        self.inventario_jogador.remove(existente)
        self.registrar_evento(f"item removido do inventário: {existente}")
        return existente

    def ajustar_vida(self, delta: int, motivo: str) -> int:
        """Aplica o delta dentro de [0, vida_max]; devolve o delta efetivo."""
        antes = self.ficha.vida
        self.ficha.vida = max(0, min(self.ficha.vida_max, antes + delta))
        efetivo = self.ficha.vida - antes
        if efetivo:
            self.registrar_evento(motivo or "vida alterada", vida_delta=efetivo)
        if self.ficha.vida == 0:
            self.flags_jogador["morto"] = True
        return efetivo

    def ajustar_sanidade(self, delta: int, motivo: str) -> int:
        if not self.ficha.tem_sanidade:
            return 0  # Espada e Feitiçaria e Cyberpunk não têm Sanidade
        antes = self.ficha.sanidade
        self.ficha.sanidade = max(0, min(self.ficha.sanidade_max, antes + delta))
        efetivo = self.ficha.sanidade - antes
        if efetivo:
            self.registrar_evento(motivo or "sanidade alterada", sanidade_delta=efetivo)
        if self.ficha.sanidade == 0:
            self.flags_jogador["enlouquecido"] = True
        return efetivo

    # ---------- objetos do local ----------

    def _chave_local(self) -> str:
        return normalizar_texto(self.localizacao_atual) or "?"

    def objetos_aqui(self) -> list[str]:
        return list(self.objetos_no_local.get(self._chave_local(), []))

    def registrar_objeto(self, objeto: str) -> bool:
        lista = self.objetos_no_local.setdefault(self._chave_local(), [])
        if len(lista) >= MAX_OBJETOS_POR_LOCAL or self.encontrar_objeto_aqui(objeto):
            return False
        lista.append(objeto)
        return True

    def encontrar_objeto_aqui(self, nome: str) -> str | None:
        """Objeto do local atual que corresponde a `nome` (compartilham uma palavra-chave)."""
        chaves = palavras_chave(nome)
        for obj in self.objetos_aqui():
            if chaves & palavras_chave(obj) or normalizar_texto(obj) == normalizar_texto(nome):
                return obj
        return None

    def retirar_objeto_aqui(self, nome: str) -> None:
        obj = self.encontrar_objeto_aqui(nome)
        if obj:
            self.objetos_no_local[self._chave_local()].remove(obj)

    # ---------- crew ----------

    def encontrar_companheiro(self, nome: str) -> Companheiro | None:
        alvo = normalizar_texto(nome)
        if not alvo:
            return None
        for c in self.crew:
            n = normalizar_texto(c.nome)
            if n == alvo or alvo in n.split() or n in alvo.split() or normalizar_texto(c.papel) == alvo:
                return c
        return None

    def recrutar(self, companheiro: Companheiro) -> bool:
        if len(self.crew) >= MAX_COMPANHEIROS or self.encontrar_companheiro(companheiro.nome):
            return False
        self.crew.append(companheiro)
        self.registrar_evento(f"{companheiro.nome} entrou para a crew")
        return True

    def ajustar_vida_companheiro(self, nome: str, delta: int, motivo: str) -> tuple[Companheiro, int] | None:
        c = self.encontrar_companheiro(nome)
        if c is None:
            return None
        antes = c.vida
        c.vida = max(0, min(c.vida_max, antes + delta))
        efetivo = c.vida - antes
        if efetivo:
            self.registrar_evento(f"{c.nome}: {motivo or 'vida alterada'}", companheiro=c.nome, vida_delta=efetivo)
        if c.vida == 0:
            self.crew.remove(c)
            self.registrar_evento(f"{c.nome} morreu")
        return c, efetivo

    def dispensar(self, nome: str, motivo: str = "") -> Companheiro | None:
        c = self.encontrar_companheiro(nome)
        if c is not None:
            self.crew.remove(c)
            self.registrar_evento(f"{c.nome} deixou a crew" + (f" ({motivo})" if motivo else ""))
        return c

    def morrer(self, causa: str) -> None:
        """Fim da partida por morte do personagem (independe do limite de dano por turno)."""
        if self.flags_jogador.get("morto"):
            return
        self.ficha.vida = 0
        self.flags_jogador["morto"] = True
        self.registrar_evento(f"morte do personagem: {causa or 'causa não informada'}")

    def definir_localizacao(self, local: str, motivo: str = "") -> None:
        self.localizacao_atual = local
        self.registrar_evento(f"deslocou-se para: {local}" + (f" ({motivo})" if motivo else ""))

    def registrar_turno(self, entrada: str, narrativa: str, testes: list[dict] | None = None) -> None:
        if declara_fato(entrada, self.ficha.nome) and len(self.fatos_jogador) < MAX_FATOS:
            self.fatos_jogador.append({"n": len(self.historico_turnos) + 1, "texto": entrada[:TAMANHO_MAX_FATO]})
        self.turnos_recentes.append({"entrada": entrada, "narrativa": narrativa})
        del self.turnos_recentes[:-MAX_TURNOS_RECENTES]
        registro = {
            "n": len(self.historico_turnos) + 1,
            "entrada": entrada,
            "narrativa": narrativa,
            "local": self.localizacao_atual,
        }
        if testes:
            registro["testes"] = testes  # para mostrar as rolagens ao carregar a partida
        self.historico_turnos.append(registro)

    def lembrancas_relevantes(self, consulta: str, k: int = MAX_LEMBRANCAS) -> list[dict]:
        """
        Memória de longo prazo: turnos ANTIGOS (fora da memória curta) mais
        relacionados à ação atual, por palavras-chave em comum. O que o
        jogador disse vale o dobro do que foi narrado. Sem embeddings: é
        determinístico, explicável e não precisa de outro modelo.
        """
        chaves = palavras_chave(consulta) - PALAVRAS_COMUNS
        antigos = self.historico_turnos[:-MAX_TURNOS_RECENTES] if len(self.historico_turnos) > MAX_TURNOS_RECENTES else []
        # a mesma pergunta feita antes não é lembrança: ocuparia o lugar do turno que tem a resposta
        igual = normalizar_texto(consulta)
        antigos = [t for t in antigos if normalizar_texto(t["entrada"]) != igual]
        if not chaves or not antigos:
            return []
        pontuados = []
        for t in antigos:
            nota = 2 * len(chaves & palavras_chave(t["entrada"])) + len(chaves & palavras_chave(t["narrativa"]))
            if nota > 0:
                pontuados.append((nota, t["n"], t))
        pontuados.sort(key=lambda x: (-x[0], -x[1]))
        return sorted((t for _, _, t in pontuados[:k]), key=lambda t: t["n"])

    @property
    def fim_de_jogo(self) -> str | None:
        if self.flags_jogador.get("morto"):
            return "morto"
        if self.flags_jogador.get("enlouquecido"):
            return "enlouquecido"
        if self.flags_jogador.get("historia_concluida"):
            return "concluida"
        return None

    # ---------- consulta (o que é injetado no prompt do LLM) ----------

    def resumo_para_prompt(
        self, n_eventos_recentes: int = 5, consulta: str = "", memoria_longa: bool = True
    ) -> str:
        """
        Serializa o estado em texto curto para o Módulo de Controle injetar no prompt.
        consulta: a ação atual do jogador, usada para recuperar lembranças antigas.
        memoria_longa=False desliga a recuperação (para comparação na avaliação).
        """
        partes = [f"Personagem: {self.ficha.resumo()}"]
        if self.ficha.historia:
            historia = self.ficha.historia[:400].rsplit(" ", 1)[0] + "…" if len(self.ficha.historia) > 400 else self.ficha.historia
            partes.append(f"História do personagem (escrita pelo jogador): {historia}")
        if self.cenario:
            partes.append(f"Cenário: {self.cenario.titulo} — {self.cenario.resumo}")
        if self.localizacao_atual:
            partes.append(f"Local atual: {self.localizacao_atual}")
        partes.append(f"Reputação social: {self.reputacao_social}")
        if self.flags_jogador:
            partes.append(f"Flags ativas: {self.flags_jogador}")
        if self.status_npcs:
            partes.append(f"Status dos NPCs: {self.status_npcs}")
        partes.append(f"Inventário: {', '.join(self.inventario_jogador) or 'vazio'}")
        if self.crew:
            partes.append("Companheiros (crew): " + "; ".join(c.resumo() for c in self.crew))
        objetos = self.objetos_aqui()
        partes.append(
            "Objetos no local que podem ser pegos: " + (", ".join(objetos) if objetos else "nenhum registrado")
        )
        recentes = self.historico_eventos[-n_eventos_recentes:]
        if recentes:
            partes.append("Últimos eventos: " + "; ".join(e.descricao for e in recentes))
        if self.turnos_recentes:
            linhas = ["Turnos anteriores (o mais recente por último):"]
            for t in self.turnos_recentes:
                narr = t["narrativa"]
                if len(narr) > TAMANHO_MAX_NARRACAO_NO_PROMPT:
                    narr = narr[:TAMANHO_MAX_NARRACAO_NO_PROMPT].rsplit(" ", 1)[0] + "…"
                linhas.append(f"- Ação: {t['entrada']} | Narração: {narr}")
            partes.append("\n".join(linhas))
        if memoria_longa and self.fatos_jogador:
            partes.append("Fatos que o jogador declarou (verdadeiros nesta história; use os nomes quando o assunto "
                          "voltar):\n" + "\n".join(f"- Turno {f['n']}: {f['texto']}" for f in self.fatos_jogador))
        if memoria_longa and consulta:
            lembrancas = self.lembrancas_relevantes(consulta)
            if lembrancas:
                linhas = ["IMPORTANTE — lembranças de turnos antigos ligadas a esta ação (fatos que já aconteceram; use-os na resposta):"]
                for t in lembrancas:
                    narr = t["narrativa"]
                    if len(narr) > TAMANHO_MAX_NARRACAO_NO_PROMPT:
                        narr = narr[:TAMANHO_MAX_NARRACAO_NO_PROMPT].rsplit(" ", 1)[0] + "…"
                    linhas.append(f"- Turno {t['n']} (em {t['local'] or '?'}): Ação: {t['entrada']} | Narração: {narr}")
                partes.append("\n".join(linhas))
        if memoria_longa and consulta:
            # Rodada 10: com o fato só listado no contexto, o Mestre inventou outra pessoa em 21 de 24 sondas.
            # O fato ligado à ação vai por último, colado na ação, com a ordem de usar o nome.
            chaves = palavras_chave(consulta) - PALAVRAS_COMUNS
            ligados = [f for f in self.fatos_jogador if chaves & palavras_chave(f["texto"])]
            if ligados:
                partes.append("ATENÇÃO — a ação abaixo fala de algo que o jogador já declarou. Não invente outra "
                              "pessoa nem outro motivo; cite na narração os nomes ditos por ele:\n"
                              + "\n".join(f"- \"{f['texto']}\"" for f in ligados))
        return "\n".join(partes)

    # ---------- persistência ----------

    def salvar(self, caminho: str | Path) -> None:
        destino = Path(caminho)
        destino.parent.mkdir(parents=True, exist_ok=True)  # cria a pasta se não existir
        dados = asdict(self)
        if not dados["memoria_do_mundo"]:
            del dados["memoria_do_mundo"]  # (v1 e v2: o arquivo fica igual ao de antes do Agente v3)
        destino.write_text(json.dumps(dados, indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def carregar(cls, caminho: str | Path) -> "EstadoDoMundo":
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
        estado = cls(
            reputacao_social=dados.get("reputacao_social", 0),
            status_npcs=dados.get("status_npcs", {}),
            inventario_jogador=dados.get("inventario_jogador", []),
            flags_jogador=dados.get("flags_jogador", {}),
            localizacao_atual=dados.get("localizacao_atual", ""),
            turnos_recentes=dados.get("turnos_recentes", []),
            objetos_no_local=dados.get("objetos_no_local", {}),
            historico_turnos=dados.get("historico_turnos", []),
        )
        estado.historico_eventos = [Evento(**e) for e in dados.get("historico_eventos", [])]
        if dados.get("ficha"):
            estado.ficha = FichaPersonagem(**dados["ficha"])
        if dados.get("cenario"):
            estado.cenario = Cenario(**dados["cenario"])
        estado.crew = [Companheiro(**c) for c in dados.get("crew", [])]
        estado.jornada = dados.get("jornada", {})
        estado.fatos_jogador = dados.get("fatos_jogador", [])
        memoria = dados.get("memoria_do_mundo")
        estado.memoria_do_mundo = memoria if isinstance(memoria, dict) else {}
        return estado
