"""
Mesa (multijogador) — PROTÓTIPO
================================
Vários personagens na mesma história, um de cada vez. O agente (o v4: o Agente v2 com a memória do mundo e a
condução de mesa; ver agente_v3.py e agente_v4.py) foi construído para UM personagem, e a Mesa não muda nenhuma
regra dele: antes de cada
turno ela põe no estado do mundo a ficha, o inventário, os fatos e a reputação de quem vai agir; depois do
turno, recolhe o que é só dele.

De cada personagem: a ficha (Vida, Sanidade, atributos), o inventário, os fatos que ele declarou, a
reputação (as pessoas julgam quem fez), a morte ou a loucura, os turnos hostis seguidos e os intervalos das
regras de ferimento e de descanso, contados nos turnos DELE.

Da mesa: o lugar, os objetos da cena, os companheiros recrutados, a etapa da Jornada do Herói e a memória
(curta e longa, e a memória do mundo: as pessoas da história e o que disseram; o que cada personagem fez com
elas fica marcado com o nome de quem fez).

A memória guarda cada narração como foi escrita (em segunda pessoa, para quem agiu) e de quem era a vez. No
prompt de outro jogador o turno entra em terceira pessoa: "você" vira o nome de quem agiu. Em português a
conjugação é a mesma ("você abre a porta" / "Rin abre a porta"), então a troca é só de uma palavra.

Com um jogador só, a Mesa monta os mesmos prompts e chega aos mesmos turnos que o Agente v4 (conferido em
testes/test_mesa.py). Com mais de um, o comportamento das REGRAS está coberto por testes com modelos
roteirizados; a qualidade da narração de um modelo de verdade numa mesa NÃO foi medida.

A Mesa não sabe nada de rede nem de janela: quem a usa (interface_grafica.py, servidor_mesa.py) lê os
eventos (`eventos_desde`) ou registra um ouvinte (`ao_evento`).
"""

from __future__ import annotations

import dataclasses
import json
import random
import re
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .agente import INSTRUCAO_ABERTURA_V2, frases_com_falas
from .agente_v4 import AgenteV4
from .controle import Turno
from .estado import (
    Cenario,
    EstadoDoMundo,
    FichaPersonagem,
    declara_fato,
    normalizar_texto,
)
from .geracao import ModuloDeGeracao
from .narrativa import ORDEM_CANONICA
from .sistemas import FANTASIA, TERROR

MAX_JOGADORES = 4
TAMANHO_MAX_ACAO = 400  # caracteres de uma ação (o texto de um jogador vai para o prompt do modelo)
TAMANHO_MAX_CONVERSA = 300  # caracteres de uma mensagem da conversa da mesa (não vai para o modelo)
TAMANHO_MAX_NOME = 40
TAMANHO_MAX_DONO = 24
MAX_EVENTOS = 800  # quantos eventos ficam guardados para quem entra depois (a história inteira fica no estado)
ITENS_NA_LINHA_DO_GRUPO = 4

PREPARACAO, JOGO, FIM = "preparacao", "jogo", "fim"


class ErroDaMesa(Exception):
    """Pedido que a mesa não pode atender agora; a mensagem é para o jogador ler."""


def limpar_texto(texto: object, limite: int) -> str:
    """Uma linha só, sem caracteres de controle: o que um jogador escreve entra no prompt do modelo."""
    limpo = "".join(c if c.isprintable() else " " for c in str(texto or ""))
    return " ".join(limpo.split())[:limite].strip()


_VOCE = re.compile(r"\bvocê\b", re.IGNORECASE)


def em_terceira_pessoa(narrativa: str, nome: str) -> str:
    """'Você abre a porta.' -> 'Rin abre a porta.' ('vocês' continua: é o grupo)."""
    return _VOCE.sub(nome, narrativa)


def primeiro_nome(nome: str) -> str:
    return nome.split()[0] if nome.split() else nome


def turno_visto_por(turno: dict, de_quem: str) -> dict:
    """Um turno da memória como entra no prompt: igual para quem o jogou, em terceira pessoa para os outros."""
    quem, nome = turno.get("quem"), turno.get("nome")
    if not quem or not nome or quem == de_quem:
        return turno
    return {**turno, "entrada": f"[{nome}] {turno['entrada']}",
            "narrativa": em_terceira_pessoa(turno["narrativa"], primeiro_nome(nome))}


def linha_do_grupo(ficha: FichaPersonagem, inventario: list[str]) -> str:
    """Um personagem de outro jogador, em uma linha do contexto (nome, quem é, como está, o que carrega)."""
    conceito = f" ({ficha.conceito})" if ficha.conceito else ""
    classe = f", {ficha.nome_da_classe}" if ficha.nome_da_classe else ""
    vida = "PV" if ficha.sistema == FANTASIA else "Vida"
    sanidade = f", Sanidade {ficha.sanidade}/{ficha.sanidade_max}" if ficha.tem_sanidade else ""
    carrega = f"; carrega: {', '.join(inventario[:ITENS_NA_LINHA_DO_GRUPO])}" if inventario else ""
    return f"{ficha.nome}{conceito}{classe} — {vida} {ficha.vida}/{ficha.vida_max}{sanidade}{carrega}"


# Mesa de 08/10/2026 (llama3, Espada e Feitiçaria): "Vocês se olham, e Sabra Ithe pergunta: 'Você ouviu isso
# também?'" — o Mestre pôs uma fala na boca do personagem de OUTRO jogador, mesmo com a instrução de não fazer isso.
_VERBOS_DE_FALA = (r"(pergunta|perguntou|perguntam|diz|disse|dizem|disseram|responde|respondeu|respondem|grita|gritou"
                   r"|gritam|sussurra|sussurrou|sussurram|murmura|murmurou|murmuram|fala|falou|falam|exclama|exclamou"
                   r"|comenta|comentou|comentam|pede|pediu|pedem|avisa|avisou|avisam|insiste|insistiu|retruca|retrucou"
                   r"|concorda|concordou|concordam|sugere|sugeriu|sugerem|propõe|propoe|propôs|anuncia|anunciou|anunciam)")
# a palavra antes do nome diz que ele é com quem se fala, não quem fala ("o guarda se vira para Sabra e diz...")
_PREPOSICOES = frozenset({"para", "pra", "à", "ao", "com", "de", "do", "da", "por", "pela", "pelo", "sobre", "contra",
                          "entre", "até", "ante", "perante"})


def fala_por(frase: str, nome: str) -> bool:
    """
    A frase dá uma fala a este personagem? "Sabra pergunta: ...", "Sabra, a mercenária, diz que...", "— Ouviu? —
    pergunta Sabra". Não conta quando quem fala é "você" ("Sabra observa enquanto você diz...") nem quando ela
    é só a destinatária ("você pergunta a Sabra...", "o guarda se vira para Sabra e diz...").
    """
    n = re.escape(primeiro_nome(nome))
    for achado in re.finditer(rf"\b{n}\b((?:[\s,]+[^\s,.!?:;]+){{0,6}}?)[\s,]+{_VERBOS_DE_FALA}\b", frase, re.IGNORECASE):
        antes = [p.strip(",;:—-").casefold() for p in frase[:achado.start()].split()[-2:]]
        if antes[-1:] and (antes[-1] in _PREPOSICOES or (antes[-1] in ("a", "o") and antes[:1] and antes[0] in _PREPOSICOES)):
            continue
        meio = achado.group(1).split()
        if meio[-1:] and meio[-1].casefold() in ("você", "vocês"):
            continue
        return True
    return bool(re.search(rf"\b{_VERBOS_DE_FALA}\s+{n}\b", frase, re.IGNORECASE))


def lista_de_nomes(nomes: list[str]) -> str:
    return nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + " e " + nomes[-1]


@dataclass
class Jogador:
    """Um personagem da mesa e o que é só dele."""

    id: str
    ficha: FichaPersonagem
    inventario: list[str] = field(default_factory=list)
    dono: str = ""  # nome de quem joga (vazio = quem está no computador do anfitrião)
    remoto: bool = False  # jogado por alguém na rede
    conectado: bool = True  # (rede) quem joga está ligado agora
    fatos: list[dict] = field(default_factory=list)
    flags: dict = field(default_factory=dict)  # julgado, morto, enlouquecido
    reputacao: int = 0
    turnos: int = 0  # turnos que este personagem já jogou
    turnos_hostis: int = 0
    ultima_perda: dict[str, int] = field(default_factory=dict)  # campo -> turno PRÓPRIO da última perda
    ultima_cura: int | None = None  # turno próprio da última cura por descanso

    @property
    def fim(self) -> str:
        return "morto" if self.flags.get("morto") else ("enlouquecido" if self.flags.get("enlouquecido") else "")

    @property
    def vivo(self) -> bool:
        return not self.fim

    def como_dict(self) -> dict:
        dados = asdict(self)
        dados.pop("conectado")
        return dados

    @classmethod
    def de_dict(cls, dados: dict) -> "Jogador":
        campos = {c.name for c in dataclasses.fields(cls)} - {"ficha", "conectado"}
        return cls(ficha=FichaPersonagem(**dados["ficha"]), conectado=not dados.get("remoto", False),
                   **{k: v for k, v in dados.items() if k in campos})

    def publico(self, da_vez: bool = False) -> dict:
        """O que os outros veem deste personagem (lista da mesa)."""
        f = self.ficha
        return dict(id=self.id, nome=f.nome, conceito=f.conceito, classe=f.nome_da_classe, dono=self.dono,
                    remoto=self.remoto, conectado=self.conectado, fim=self.fim, da_vez=da_vez, vida=f.vida,
                    vida_max=f.vida_max, sanidade=f.sanidade, sanidade_max=f.sanidade_max if f.tem_sanidade else 0)


# ================================================================= agente ===

INSTRUCAO_DA_VEZ = "Mesa com mais de um jogador: quem age agora é {nome}; só {nome} é 'você' nesta narração. "
INSTRUCAO_UM_OUTRO = ("Há outro personagem na cena, de outro jogador: {outros}. Pode citá-lo pelo nome, mas não "
                      "decida ações nem falas por ele.")
INSTRUCAO_VARIOS_OUTROS = ("Há outros personagens na cena, de outros jogadores: {outros}. Pode citá-los pelo nome, "
                           "mas não decida ações nem falas por eles.")
INSTRUCAO_DE_ABERTURA_DA_MESA = ("Mesa com mais de um jogador: {todos} chegam juntos ao lugar. Abra a cena para o "
                                 "grupo, tratando-o por 'vocês', sem decidir ações por ninguém.")
_ANTES_DO_GRUPO = "\nObjetos no local que podem ser pegos:"


class AgenteDaMesa(AgenteV4):
    """O agente do jogo com um protagonista por vez: só muda o que o modelo LÊ sobre os outros personagens."""

    def __init__(self, *args, mesa: "Mesa", **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.mesa = mesa

    def _nao_sao_npcs(self) -> tuple[str, ...]:
        """Os personagens dos jogadores não entram na memória como gente da história."""
        return super()._nao_sao_npcs() + tuple(j.ficha.nome for j in self.mesa.jogadores)

    def _outros(self) -> list[Jogador]:
        ativo = self.mesa.da_vez
        return [j for j in self.mesa.jogadores if j.vivo and j is not ativo]

    def _bloco_do_grupo(self) -> str:
        outros = self._outros()
        if not outros:
            return ""
        # (a mesa tem um lugar só: quando um personagem muda de lugar, o grupo vai junto)
        return ("Grupo do personagem (personagens de outros jogadores; o grupo anda junto e está todo no Local "
                "atual):\n" + "\n".join(f"- {linha_do_grupo(j.ficha, j.inventario)}" for j in outros))

    def _contexto(self, consulta: str, orcamento: int) -> str:
        """
        O contexto do agente, do ponto de vista de quem age: os turnos dos outros em terceira pessoa, só os
        atos DELE no que se comenta, e os outros personagens numa linha cada.
        """
        e, ativo = self.estado, self.mesa.da_vez
        meu = ativo.id if ativo else ""
        bloco = self._bloco_do_grupo()
        recentes, historico, eventos = e.turnos_recentes, e.historico_turnos, e.historico_eventos
        e.turnos_recentes = [turno_visto_por(t, meu) for t in recentes]
        e.historico_turnos = [turno_visto_por(t, meu) for t in historico]
        e.historico_eventos = [ev for ev in eventos if ev.consequencias.get("quem", meu) == meu]
        try:
            texto = super()._contexto(consulta, orcamento - (len(bloco) + 1 if bloco else 0))
        finally:
            e.turnos_recentes, e.historico_turnos, e.historico_eventos = recentes, historico, eventos
        if not bloco:
            return texto
        if _ANTES_DO_GRUPO in texto:
            return texto.replace(_ANTES_DO_GRUPO, f"\n{bloco}{_ANTES_DO_GRUPO}", 1)
        return f"{texto}\n{bloco}"

    def _instrucao_da_mesa(self, entrada: str) -> str:
        outros = self._outros()
        ativo = self.mesa.da_vez
        if not outros or ativo is None:
            return ""
        nomes = [j.ficha.nome for j in outros]
        if entrada == INSTRUCAO_ABERTURA_V2:
            return INSTRUCAO_DE_ABERTURA_DA_MESA.format(todos=lista_de_nomes([ativo.ficha.nome] + nomes))
        presentes = INSTRUCAO_UM_OUTRO if len(nomes) == 1 else INSTRUCAO_VARIOS_OUTROS
        return INSTRUCAO_DA_VEZ.format(nome=ativo.ficha.nome) + presentes.format(outros=lista_de_nomes(nomes))

    def _gerar(self, entrada: str, instrucoes: list[str], com_aliado: bool = False):
        extra = self._instrucao_da_mesa(entrada)
        return super()._gerar(entrada, instrucoes + [extra] if extra else instrucoes, com_aliado)

    def _quem_fala_por_outro(self, narrativa: str) -> list[str]:
        return [j.ficha.nome for j in self._outros() if any(fala_por(f, j.ficha.nome) for f in frases_com_falas(narrativa))]

    def _consertar_texto(self, narrativa: str, anteriores: list[str]) -> tuple[str, list[str]]:
        """Além dos consertos do agente: a frase em que o Mestre fala por outro jogador sai da cena."""
        narrativa, consertos = super()._consertar_texto(narrativa, anteriores)
        outros = self._outros()
        if not outros:
            return narrativa, consertos
        frases = frases_com_falas(narrativa)
        ficam = [f for f in frases if not any(fala_por(f, j.ficha.nome) for j in outros)]
        if len(ficam) < len(frases) and len(" ".join(ficam)) >= 40:
            return " ".join(ficam), consertos + ["grupo"]
        return narrativa, consertos

    def _motivos_de_reescrita(self, narrativa, analise, teste_acao, ausentes, nomes, anteriores) -> list[str]:
        motivos = super()._motivos_de_reescrita(narrativa, analise, teste_acao, ausentes, nomes, anteriores)
        if self._quem_fala_por_outro(narrativa):  # (só sobra quando tirar a frase deixaria a cena vazia)
            motivos.append("outro_jogador")
        return motivos

    def _correcoes(self, motivos, teste_acao, ausentes, nomes) -> list[str]:
        linhas = super()._correcoes(motivos, teste_acao, ausentes, nomes)
        if "outro_jogador" in motivos and self.mesa.da_vez is not None:
            nomes_dos_outros = [j.ficha.nome for j in self._outros()]
            quem = (f"{nomes_dos_outros[0]} é personagem de outro jogador: não escreva falas nem decisões desse "
                    "personagem" if len(nomes_dos_outros) == 1 else
                    f"{lista_de_nomes(nomes_dos_outros)} são personagens de outros jogadores: não escreva falas nem "
                    "decisões desses personagens")
            linhas.append(f"CORREÇÃO: {quem}. Narre só o que acontece com {self.mesa.da_vez.ficha.nome} e o que o "
                          "mundo faz.")
        return linhas


# =================================================================== mesa ===

class Mesa:
    def __init__(self, gerador: ModuloDeGeracao, sistema: str = TERROR, *, rng: random.Random | None = None,
                 ao_evento=None, **opcoes_do_agente) -> None:
        """
        opcoes_do_agente: as do Agente v2 (dados, memoria_longa, estruturar_jornada, limite_de_contexto...).
        ao_evento(evento): chamado a cada evento, na thread que o gerou (a interface só o põe numa fila).
        """
        self._gerador = gerador
        self.sistema = sistema
        self.rng = rng or random.Random()
        self.opcoes = opcoes_do_agente
        self.ao_evento = ao_evento
        self.jogadores: list[Jogador] = []
        self.estado: EstadoDoMundo | None = None
        self.agente: AgenteDaMesa | None = None
        self.fase = PREPARACAO
        self.fim: str | None = None  # "concluida" (a história chegou ao fim) ou "todos" (ninguém restou)
        self.ocupada = False  # o Mestre está escrevendo
        self.eventos: list[dict] = []
        self._n = 0  # número do último evento
        self._seq = 0  # número do último jogador criado (os ids não se repetem)
        self._senha = 0  # número da ocupação em curso (ver _liberar)
        self._vez: Jogador | None = None
        self._trava = threading.RLock()
        self._novidade = threading.Condition(self._trava)

    @property
    def gerador(self) -> ModuloDeGeracao:
        return self.agente.gerador if self.agente is not None else self._gerador

    @gerador.setter
    def gerador(self, gerador: ModuloDeGeracao) -> None:
        """Trocar de modelo no meio da história: o estado do mundo continua o mesmo."""
        self._gerador = gerador
        if self.agente is not None:
            self.agente.gerador = gerador

    # ------------------------------------------------------------ eventos ---

    def _emitir(self, tipo: str, **dados) -> dict:
        with self._trava:
            self._n += 1
            evento = {"n": self._n, "tipo": tipo, **dados}
            self.eventos.append(evento)
            del self.eventos[:-MAX_EVENTOS]
            self._novidade.notify_all()
            if self.ao_evento is not None:
                try:
                    self.ao_evento(evento)
                except Exception:
                    pass  # um ouvinte com defeito não pode parar a mesa
        return evento

    def eventos_desde(self, n: int = 0, espera: float = 0.0) -> list[dict]:
        """Eventos de número maior que n. espera > 0: aguarda até esse tempo (em segundos) por um evento novo."""
        with self._novidade:
            if espera > 0 and self._n <= n:
                self._novidade.wait(espera)
            return [ev for ev in self.eventos if ev["n"] > n]

    def acordar_quem_espera(self) -> None:
        """Quem está em eventos_desde(espera=...) volta agora (o servidor da rede vai fechar)."""
        with self._novidade:
            self._novidade.notify_all()

    @property
    def ultimo_evento(self) -> int:
        return self._n

    # ---------------------------------------------------------- jogadores ---

    def jogador(self, pid: str) -> Jogador:
        for j in self.jogadores:
            if j.id == pid:
                return j
        raise ErroDaMesa("esse personagem não está na mesa")

    @property
    def vivos(self) -> list[Jogador]:
        return [j for j in self.jogadores if j.vivo]

    @property
    def da_vez(self) -> Jogador | None:
        return self._vez

    def adicionar(self, ficha: FichaPersonagem, itens: list[str], dono: str = "", remoto: bool = False) -> Jogador:
        with self._trava:
            if self.fase == FIM:
                raise ErroDaMesa("a história desta mesa já terminou")
            if len(self.jogadores) >= MAX_JOGADORES:
                raise ErroDaMesa(f"a mesa já tem {MAX_JOGADORES} personagens")
            if ficha.sistema != self.sistema:
                raise ErroDaMesa("o personagem é de outro estilo de história")
            ficha.nome = limpar_texto(ficha.nome, TAMANHO_MAX_NOME)
            ficha.conceito = limpar_texto(ficha.conceito, 60)
            primeiro = normalizar_texto(ficha.nome).split()[:1]
            if not primeiro:
                raise ErroDaMesa("dê um nome ao personagem")
            xara = next((o for o in self.jogadores if normalizar_texto(o.ficha.nome).split()[:1] == primeiro), None)
            if xara is not None:
                # o primeiro nome é como a narração chama cada um: dois iguais confundiriam a mesa e o modelo
                raise ErroDaMesa(f"já existe alguém chamado {primeiro_nome(xara.ficha.nome)} nesta mesa")
            self._seq += 1
            j = Jogador(id=f"j{self._seq}", ficha=ficha, inventario=list(itens),
                        dono=limpar_texto(dono, TAMANHO_MAX_DONO), remoto=remoto)
            self.jogadores.append(j)
            self._emitir("sistema", texto=f"{ficha.nome} entra na história." if self.fase == JOGO
                         else f"{ficha.nome} senta-se à mesa.")
            return j

    def remover(self, pid: str) -> None:
        with self._trava:
            if self.ocupada:
                raise ErroDaMesa("espere o Mestre terminar de escrever")
            j = self.jogador(pid)
            proximo = self._proximo(j) if self._vez is j else None
            self.jogadores.remove(j)
            self._emitir("sistema", texto=f"{j.ficha.nome} deixa a mesa.")
            if self._vez is not j:
                return
            self._vez = None
            if self.fase == JOGO and not self.fim:
                if proximo is None or proximo is j:
                    self._encerrar("todos")
                else:
                    self._entrar(proximo)
                    self._emitir("vez", quem=proximo.id, nome=proximo.ficha.nome)

    def entregar(self, pid: str, dono: str = "", remoto: bool = False, conectado: bool = True) -> Jogador:
        """Muda quem joga um personagem (alguém da rede assume, ou ele volta para o computador do anfitrião)."""
        with self._trava:
            j = self.jogador(pid)
            j.dono, j.remoto, j.conectado = limpar_texto(dono, TAMANHO_MAX_DONO), remoto, conectado
            return j

    # ------------------------------------------------- o personagem da vez ---

    def _proximo(self, depois: Jogador | None) -> Jogador | None:
        if depois is None or depois not in self.jogadores:
            return next(iter(self.vivos), None)
        i = self.jogadores.index(depois)
        return next((j for j in self.jogadores[i + 1:] + self.jogadores[:i + 1] if j.vivo), None)

    def _entrar(self, j: Jogador) -> None:
        """Põe no estado do mundo (e no agente) o que é do personagem que vai agir."""
        e, ag = self.estado, self.agente
        e.ficha, e.inventario_jogador, e.fatos_jogador, e.flags_jogador = j.ficha, j.inventario, j.fatos, j.flags
        e.reputacao_social = j.reputacao
        ag._turnos_hostis = j.turnos_hostis
        # os intervalos das regras de perda e de cura contam turnos da partida; aqui, os turnos DESTE personagem
        geral, proprio = len(e.historico_turnos) + 1, j.turnos + 1
        ag._ultima_perda = {campo: geral - (proprio - k) for campo, k in j.ultima_perda.items()}
        ag._ultima_cura = -99 if j.ultima_cura is None else geral - (proprio - j.ultima_cura)
        self._vez = j

    def _sair(self, j: Jogador, entrada: str, n_eventos: int) -> None:
        """Depois de um turno registrado: recolhe o que é do personagem e marca na memória de quem foi a vez."""
        e, ag = self.estado, self.agente
        j.reputacao = e.reputacao_social
        j.turnos_hostis = ag._turnos_hostis
        geral, proprio = len(e.historico_turnos), j.turnos + 1
        for campo, turno in ag._ultima_perda.items():
            if turno == geral:
                j.ultima_perda[campo] = proprio
        if ag._ultima_cura == geral:
            j.ultima_cura = proprio
        j.turnos = proprio
        marca = {"quem": j.id, "nome": j.ficha.nome}
        e.historico_turnos[-1].update(marca)
        e.turnos_recentes[-1].update(marca)
        for evento in e.historico_eventos[n_eventos:]:
            evento.consequencias.setdefault("quem", j.id)
        # citar outro personagem da mesa não é "declarar um fato" (a regra da memória fixaria o nome dele)
        nomes_da_mesa = " ".join(o.ficha.nome for o in self.jogadores)
        if j.fatos and j.fatos[-1].get("n") == geral and not declara_fato(entrada, nomes_da_mesa):
            j.fatos.pop()

    def _avancar(self, j: Jogador) -> None:
        if j.flags.get("historia_concluida"):
            self._encerrar("concluida")
            return
        proximo = self._proximo(j)
        if proximo is None:
            self._encerrar("todos")
            return
        self._entrar(proximo)
        self._emitir("vez", quem=proximo.id, nome=proximo.ficha.nome)

    def _encerrar(self, motivo: str) -> None:
        self.fim, self.fase = motivo, FIM
        self._emitir("fim", motivo=motivo)

    # ------------------------------------------------------------- o jogo ---

    def _ocupar(self) -> int:
        """(com a trava) Marca a mesa como ocupada e devolve a senha desta ocupação."""
        self._senha += 1
        self.ocupada = True
        return self._senha

    def _liberar(self, senha: int) -> None:
        """
        Desocupa a mesa, se a ocupação ainda for a desta senha. O turno desocupa ANTES de emitir os seus
        últimos eventos (quem os recebe já encontra a mesa livre); o `finally` de quem chamou repete o pedido
        por garantia e não pode desocupar um turno seguinte que já tenha começado.
        """
        with self._trava:
            if self.ocupada and self._senha == senha:
                self.ocupada = False
                self._novidade.notify_all()

    def _em_segundo_plano(self, senha: int, funcao, *args) -> None:
        def trabalho() -> None:
            try:
                funcao(*args)
            except Exception:
                pass  # (o erro já saiu como evento)
            finally:
                self._liberar(senha)

        threading.Thread(target=trabalho, daemon=True).start()

    def _preparar_abertura(self) -> int:
        """Reserva a mesa e monta o estado do mundo e o agente (rápido: ainda sem chamar o modelo)."""
        with self._trava:
            if self.fase != PREPARACAO:
                raise ErroDaMesa("a história desta mesa já começou")
            if not self.jogadores:
                raise ErroDaMesa("a mesa precisa de pelo menos um personagem")
            if self.ocupada:
                raise ErroDaMesa("o Mestre já está preparando a cena")
            primeiro = self.jogadores[0]
            estado = EstadoDoMundo(ficha=primeiro.ficha, inventario_jogador=primeiro.inventario)
            agente = AgenteDaMesa(self._gerador, estado, mesa=self, rng=self.rng, **self.opcoes)
            self.estado, self.agente = estado, agente
            self._entrar(primeiro)
            return self._ocupar()

    def _abrir(self, cenario: Cenario, senha: int) -> str:
        try:
            narrativa = self.agente.iniciar_cenario(cenario)
        except Exception as erro:
            with self._trava:
                self.estado = self.agente = self._vez = None  # a mesa volta para a preparação
                self._liberar(senha)
                self._emitir("erro", texto=str(erro) or erro.__class__.__name__)
            raise
        with self._trava:
            primeiro = self._vez
            self.fase = JOGO
            self._liberar(senha)
            self._emitir("abertura", titulo=cenario.titulo, narrativa=narrativa)
            self._emitir("vez", quem=primeiro.id, nome=primeiro.ficha.nome)
        return narrativa

    def abrir(self, cenario: Cenario) -> str:
        """Começa a história (espera o modelo): devolve a cena de abertura."""
        senha = self._preparar_abertura()
        try:
            return self._abrir(cenario, senha)
        finally:
            self._liberar(senha)

    def iniciar(self, cenario: Cenario) -> None:
        """
        Começa a história em segundo plano: a cena chega no evento 'abertura' (ou 'erro'). O estado do mundo
        e o agente já existem quando esta função volta.
        """
        senha = self._preparar_abertura()
        self._em_segundo_plano(senha, self._abrir, cenario, senha)

    def _reservar(self, pid: str | None, texto: str) -> tuple[Jogador, str, int]:
        with self._trava:
            if self.fase == PREPARACAO:
                raise ErroDaMesa("a história ainda não começou")
            if self.fase == FIM or self.fim:
                raise ErroDaMesa("a história desta mesa terminou")
            if self.ocupada:
                raise ErroDaMesa("o Mestre ainda está escrevendo")
            j = self._vez
            if pid is not None and pid != j.id:
                self.jogador(pid)  # (um id que não existe tem a sua própria mensagem)
                raise ErroDaMesa(f"agora é a vez de {j.ficha.nome}")
            texto = limpar_texto(str(texto or "")[:20 * TAMANHO_MAX_ACAO], 10 * TAMANHO_MAX_ACAO)
            if len(texto) > TAMANHO_MAX_ACAO:
                raise ErroDaMesa(f"a ação é longa demais (no máximo {TAMANHO_MAX_ACAO} caracteres)")
            if not texto:
                raise ErroDaMesa("escreva o que o personagem faz")
            return j, texto, self._ocupar()

    def _executar(self, j: Jogador, texto: str, senha: int) -> Turno:
        e, ag = self.estado, self.agente
        testes = ag.rolar_teste(texto)  # o dado rola antes: todos o veem girar enquanto o modelo escreve
        self._emitir("acao", quem=j.id, nome=j.ficha.nome, texto=texto, testes=testes)
        n_turnos, n_eventos = len(e.historico_turnos), len(e.historico_eventos)
        try:
            turno = ag.processar_turno(texto, testes)
        except Exception as erro:
            with self._trava:
                self._liberar(senha)
                self._emitir("erro", quem=j.id, texto=str(erro) or erro.__class__.__name__)
            raise
        with self._trava:
            registrou = len(e.historico_turnos) > n_turnos  # (consultar a ficha não gasta a vez)
            if registrou:
                self._sair(j, texto, n_eventos)
            self._liberar(senha)
            self._emitir("turno", quem=j.id, nome=j.ficha.nome, turno=turno, fim_do_personagem=j.fim,
                         registrou=registrou)
            if registrou:
                self._avancar(j)
        return turno

    def jogar(self, pid: str | None, texto: str) -> Turno:
        """A ação de quem está na vez (espera o modelo). pid=None: quem estiver na vez."""
        j, texto, senha = self._reservar(pid, texto)
        try:
            return self._executar(j, texto, senha)
        finally:
            self._liberar(senha)

    def enviar(self, pid: str | None, texto: str) -> None:
        """Como jogar(), em segundo plano: o resultado chega nos eventos 'acao' e 'turno' (ou 'erro')."""
        j, texto, senha = self._reservar(pid, texto)
        self._em_segundo_plano(senha, self._executar, j, texto, senha)

    def passar(self, pid: str | None = None) -> None:
        """Quem está na vez não age agora (ou o anfitrião pula quem não responde)."""
        with self._trava:
            if self.fase != JOGO or self.fim:
                raise ErroDaMesa("não há história em andamento")
            if self.ocupada:
                raise ErroDaMesa("o Mestre ainda está escrevendo")
            j = self._vez
            if pid is not None and pid != j.id:
                raise ErroDaMesa(f"agora é a vez de {j.ficha.nome}")
            if len(self.vivos) < 2:
                raise ErroDaMesa("não há mais ninguém para receber a vez")
            self._emitir("sistema", texto=f"{j.ficha.nome} passa a vez.")
            self._avancar(j)

    def avisar(self, texto: str) -> None:
        """Um aviso para todos (quem entrou, quem saiu da rede)."""
        self._emitir("sistema", texto=limpar_texto(texto, 200))

    def conversar(self, autor: str, texto: str) -> None:
        """Conversa da mesa (fora do personagem): todos leem, o modelo não."""
        texto = limpar_texto(texto, TAMANHO_MAX_CONVERSA)
        if texto:
            self._emitir("conversa", autor=limpar_texto(autor, TAMANHO_MAX_DONO) or "?", texto=texto)

    # ------------------------------------------------------------ leitura ---

    def estado_de(self, pid: str) -> EstadoDoMundo:
        """O estado do mundo como um personagem o vê: a ficha, o inventário e a reputação dele; o resto é da mesa."""
        with self._trava:
            j = self.jogador(pid)
            if self.estado is None:  # (antes de a história começar só existe a ficha)
                return EstadoDoMundo(ficha=j.ficha, inventario_jogador=j.inventario)
            return dataclasses.replace(self.estado, ficha=j.ficha, inventario_jogador=j.inventario,
                                       fatos_jogador=j.fatos, flags_jogador=j.flags, reputacao_social=j.reputacao)

    def grupo_de(self, pid: str) -> list[dict]:
        """Os outros personagens, no formato que a ficha desenha (ver desenhos.desenhar_ficha)."""
        with self._trava:
            em_jogo = self.fase == JOGO and not self.fim
            return [dict(nome=j.ficha.nome, classe=j.ficha.nome_da_classe or j.ficha.conceito,
                         vida=j.ficha.vida, vida_max=j.ficha.vida_max, sanidade=j.ficha.sanidade,
                         sanidade_max=j.ficha.sanidade_max if j.ficha.tem_sanidade else 0, atributos="",
                         nota="fora da história" if j.fim else (f"joga: {j.dono}" if j.dono else ""),
                         da_vez=em_jogo and j is self._vez, fim=j.fim)
                    for j in self.jogadores if j.id != pid]

    def quadro(self) -> dict:
        """A situação da mesa para quem a mostra (só tipos simples: vira JSON)."""
        with self._trava:
            em_jogo = self.fase == JOGO and not self.fim
            vez = self._vez if em_jogo else None
            quadro = dict(fase=self.fase, estilo=self.sistema, ocupada=self.ocupada, fim=self.fim, n=self._n,
                          vez=vez.id if vez else None, nome_da_vez=vez.ficha.nome if vez else "",
                          vagas=MAX_JOGADORES - len(self.jogadores),
                          jogadores=[j.publico(da_vez=j is vez) for j in self.jogadores])
            e = self.estado
            if e is not None:
                jornada = self.agente.jornada
                quadro.update(local=e.localizacao_atual, cenario=e.cenario.titulo if e.cenario else "",
                              turnos=len(e.historico_turnos),
                              jornada=dict(indice=ORDEM_CANONICA.index(jornada.etapa_atual), total=len(ORDEM_CANONICA),
                                           etapa=jornada.etapa_atual.value, concluida=jornada.jornada_concluida()),
                              companheiros=[c.nome for c in e.crew])
            return quadro

    # --------------------------------------------------------- persistência ---

    def salvar(self, caminho: str | Path) -> None:
        """
        O arquivo é uma partida salva comum (o estado do mundo, com a ficha de quem está na vez) mais a chave
        "mesa" com os personagens. Carregado como partida de um jogador, continua com o personagem da vez.
        """
        with self._trava:
            if self.estado is None:
                raise ErroDaMesa("a história ainda não começou")
            dados = asdict(self.estado)
            if not dados.get("memoria_do_mundo"):
                dados.pop("memoria_do_mundo", None)  # (como em EstadoDoMundo.salvar)
            dados["mesa"] = {"versao": 1, "vez": self._vez.id if self._vez else None, "seq": self._seq,
                             "fim": self.fim, "jogadores": [j.como_dict() for j in self.jogadores]}
        destino = Path(caminho)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(json.dumps(dados, indent=2, ensure_ascii=False), encoding="utf-8")

    @staticmethod
    def nomes_no_arquivo(caminho: str | Path) -> list[str] | None:
        """Os personagens de uma mesa salva (None se o arquivo não é de uma mesa)."""
        try:
            guardado = json.loads(Path(caminho).read_text(encoding="utf-8")).get("mesa")
            return [str(j["ficha"]["nome"]) for j in guardado["jogadores"]] or None
        except (OSError, ValueError, AttributeError, KeyError, TypeError):
            return None

    @staticmethod
    def e_de_mesa(caminho: str | Path) -> bool:
        return Mesa.nomes_no_arquivo(caminho) is not None

    @classmethod
    def carregar(cls, caminho: str | Path, gerador: ModuloDeGeracao, **opcoes) -> "Mesa":
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
        guardado = dados.get("mesa")
        if not isinstance(guardado, dict) or not guardado.get("jogadores"):
            raise ErroDaMesa("este arquivo não é de uma mesa")
        estado = EstadoDoMundo.carregar(caminho)
        mesa = cls(gerador, estado.ficha.sistema, **opcoes)
        mesa.jogadores = [Jogador.de_dict(d) for d in guardado["jogadores"]][:MAX_JOGADORES]
        mesa._seq = int(guardado.get("seq") or len(mesa.jogadores))
        mesa.estado = estado
        mesa.agente = AgenteDaMesa(gerador, estado, mesa=mesa, rng=mesa.rng, **mesa.opcoes)
        mesa.fase, mesa.fim = (FIM if guardado.get("fim") else JOGO), guardado.get("fim")
        da_vez = next((j for j in mesa.jogadores if j.id == guardado.get("vez")), None)
        if da_vez is None or (not da_vez.vivo and not mesa.fim):
            da_vez = mesa._proximo(None) or mesa.jogadores[0]
        mesa._entrar(da_vez)
        return mesa


__all__ = ["AgenteDaMesa", "ErroDaMesa", "Jogador", "Mesa", "MAX_JOGADORES", "TAMANHO_MAX_ACAO",
           "TAMANHO_MAX_CONVERSA", "em_terceira_pessoa", "limpar_texto", "turno_visto_por"]
