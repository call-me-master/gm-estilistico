"""
Agente v3 — o Agente v2 com memória do mundo
============================================
As mesmas regras, o mesmo formulário e o mesmo prompt de sistema do Agente v2, que continua intacto (é o que
as Rodadas 12 e 13 medem). O v3 acrescenta ao "Estado do mundo" o que as narrações anteriores mostraram e que
saía da janela de 3 turnos (os casos das partidas longas da Rodada 12 estão em memoria.py):

- PESSOAS que o personagem já encontrou: quem é, onde estava, o que disse (a fala ligada ao assunto da ação e
  a última) e o que o personagem fez com ela, segundo o julgamento das regras;
- a CRÔNICA da partida: por onde ele passou, o que ganhou e perdeu, quando se feriu, os atos julgados, quem
  entrou para o grupo e quem ele conheceu;
- o OBJETIVO que o jogador declarou ("procuro meu irmão, Tomé"): a Jornada conduz a história até ele, no
  confronto, na recompensa e no desfecho.

Tudo vem das narrações e das decisões das regras, sem outra chamada ao modelo. A memória só entra no prompt
se couber depois de tudo o que o v2 já põe lá (o contexto do v2 não perde nada); se não couber, sai primeiro a
crônica, depois as falas, depois as pessoas.

NÃO MEDIDO com modelo real. `python rodada13.py --com-v3` roda v2 e v3 nos mesmos roteiros.
"""

from __future__ import annotations

import re

from .agente import A_CAMINHO, AgenteV2, _encurtar
from .analise import analisar_acao, fatos_pedidos
from .controle import Turno
from .estado import Cenario
from .memoria import Pessoa, RegistroDePessoas, objetivo_declarado, raizes
from .narrativa import EtapaJornada

# o que o personagem fez com a pessoa, do ponto de vista dela (o julgamento é das regras do v2). {quem} é "você"
# (numa mesa, o nome de quem fez, quando foi outro personagem)
ATOS_COM_PESSOAS = {
    "ofensivo": "{quem} ofendeu esta pessoa",
    "agressao": "{quem} agrediu esta pessoa",
    "estranho": "esta pessoa viu {quem} fazer algo estranho",
    "admiravel": "esta pessoa viu um gesto admirável {de_quem}",
    # luta que as regras julgaram comum (contra quem ameaçava): não custa reputação, mas a pessoa lembra
    "confronto": "{quem} lutou contra esta pessoa",
}
ROTULO_DO_ATO = {"ofensivo": "ato ofensivo", "agressao": "agressão", "estranho": "atitude estranha",
                 "admiravel": "gesto admirável"}
MAX_PESSOAS_NO_PROMPT = 4
MAX_CONHECIDAS_NO_PROMPT = 2  # quem já falou com o personagem e está longe: só quem é, sem as falas
MAX_FALA_NO_PROMPT = 160
MAX_CRONICA = 60  # no estado
MAX_CRONICA_NO_PROMPT = 6
MAX_LUGARES_NO_CAMINHO = 8
_CABECALHO_PESSOAS = ("Pessoas que o personagem já encontrou (são as mesmas pessoas: mantenha nomes e papéis; o que "
                      "disseram continua valendo; quem já falou com ele o reconhece):")
_CABECALHO_CRONICA = "O que já aconteceu na história (do mais antigo ao mais recente):"
_TURNOS_ANTERIORES = "Turnos anteriores (o mais recente por último):"


def _minuscula(rotulo: str) -> str:
    """"O guarda" (começo de frase na narração) -> "o guarda"; nomes próprios ficam como estão."""
    return re.sub(r"^(O|A|Um|Uma)\b", lambda m: m.group(1).lower(), rotulo)


class AgenteV3(AgenteV2):
    """Agente v2 + memória do mundo (ver o texto no topo do arquivo)."""

    versao = "v3"

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        memoria = self.estado.memoria_do_mundo if isinstance(self.estado.memoria_do_mundo, dict) else {}
        self.pessoas = RegistroDePessoas.de_dict(memoria.get("pessoas"))
        self.cronica: list[dict] = [c for c in memoria.get("cronica") or [] if isinstance(c, dict)]
        self.ultima_memoria: dict = {}  # o que a memória pôs no último prompt (vai para o registro do turno)

    # ------------------------------------------------------------ estado ---

    def _guardar(self) -> None:
        del self.cronica[:-MAX_CRONICA]
        self.estado.memoria_do_mundo = {"pessoas": self.pessoas.como_dict(), "cronica": list(self.cronica)}

    def _quem_joga(self) -> str:
        return self.estado.ficha.nome

    def _nao_sao_npcs(self) -> tuple[str, ...]:
        """Nomes que a leitura das narrações não pode tomar por gente da história."""
        e = self.estado
        nomes = [e.ficha.nome] + [c.nome for c in e.crew] + list(e.inventario_jogador)
        if e.cenario:
            nomes += [e.cenario.titulo, e.cenario.local_inicial]
        nomes += [t.get("local", "") for t in e.historico_turnos] + [e.localizacao_atual]
        return tuple(n for n in nomes if n and not n.startswith(A_CAMINHO))

    def _observar(self, narrativa: str, n: int) -> list[Pessoa]:
        local = self.estado.localizacao_atual
        return self.pessoas.observar(narrativa, n, local, quem_joga=self._quem_joga(), excluir=self._nao_sao_npcs())

    # ------------------------------------------------------------ turnos ---

    def iniciar_cenario(self, cenario: Cenario) -> str:
        narrativa = super().iniciar_cenario(cenario)
        n = self.estado.historico_turnos[-1]["n"] if self.estado.historico_turnos else 0
        self._observar(narrativa, n)
        self._guardar()
        return narrativa

    def processar_turno(self, entrada_jogador: str, testes_prontos: list[dict] | None = None) -> Turno:
        antes = len(self.estado.historico_turnos)
        self.ultima_memoria = {}
        turno = super().processar_turno(entrada_jogador, testes_prontos)
        if len(self.estado.historico_turnos) > antes:  # (consulta à ficha e partida encerrada não são turnos)
            self._depois_do_turno(entrada_jogador, turno)
            if self.ultima_memoria:
                turno.julgamento["memoria"] = self.ultima_memoria
        return turno

    def _depois_do_turno(self, entrada: str, turno: Turno) -> None:
        e = self.estado
        n = e.historico_turnos[-1]["n"]
        local = e.localizacao_atual
        conhecidas = {p.id for p in self.pessoas.pessoas}
        vistos = self._observar(turno.narrativa_gerada, n)
        # quem a ação do jogador procura ("ataco o guarda", "pergunto ao velho"): fica sabendo quem ele é e,
        # se as regras julgaram o ato, guarda o que ele fez
        presentes = vistos or [p for p in self.pessoas.pessoas if p.ultimo >= n - 1 and local in p.locais]
        alvos = self.pessoas.alvos(entrada, local, presentes)
        ato = str((turno.julgamento or {}).get("ato") or "comum")
        ato_com_a_pessoa = ato
        if ato == "comum" and "confronto" in analisar_acao(entrada, self.estilo).familias:
            ato_com_a_pessoa = "confronto"
        for p in alvos:
            if self._quem_joga() not in p.conhece:
                p.conhece.append(self._quem_joga())
            if ato_com_a_pessoa in ATOS_COM_PESSOAS:
                self.pessoas.registrar_ato(p, n, ato_com_a_pessoa, entrada, self._quem_joga())
        novos = [p for p in self.pessoas.pessoas if p.id not in conhecidas and (p.nome or p.falas)]
        self._registrar_na_cronica(n, local, entrada, turno, ato, alvos, novos)
        self._guardar()

    def _registrar_na_cronica(self, n: int, local: str, entrada: str, turno: Turno, ato: str,
                              alvos: list[Pessoa], novos: list[Pessoa]) -> None:
        partes: list[str] = []
        for u in turno.atualizacoes_aplicadas:  # (os lugares vão no "Caminho até aqui")
            campo, valor = u.get("campo"), u.get("valor")
            if campo == "inventario":
                partes.append(f"conseguiu {valor}")
            elif campo == "inventario_remover":
                partes.append(f"perdeu ou usou {valor}")
            elif campo == "vida" and isinstance(valor, int) and valor < 0:
                partes.append("foi ferido")
            elif campo == "reputacao_social" and ato in ROTULO_DO_ATO:
                com = f" com {', '.join(_minuscula(p.chamada) for p in alvos)}" if alvos else ""
                partes.append(f"{ROTULO_DO_ATO[ato]}{com} (“{_encurtar(' '.join(entrada.split()), 70)}”)")
            elif campo == "recrutar":
                nome = re.split(r" \(| —", str(valor))[0]
                partes.append(f"{nome} entrou para o grupo")
        partes += [f"conheceu {_minuscula(p.chamada)}" for p in novos]
        if partes:
            self.cronica.append({"n": n, "local": local, "texto": "; ".join(dict.fromkeys(partes)),
                                 "quem": self._quem_joga()})

    # ------------------------------------------------------------ prompt ---

    def _assunto(self, consulta: str) -> set[str]:
        """Do que a ação fala: as palavras dela e as dos fatos declarados que ela retoma ("a pessoa que procuro")."""
        assunto = raizes(consulta)
        e = self.estado
        for f in fatos_pedidos(consulta, e.fatos_jogador, e.ficha.nome) if self.memoria_longa else []:
            assunto |= raizes(f["texto"])
        return assunto

    def _falas_para(self, p: Pessoa, assunto: set[str], quantas: int) -> list[dict]:
        if not p.falas or quantas <= 0:
            return []
        ultima = p.falas[-1]
        ligadas = [(len(raizes(f["texto"]) & assunto), f["n"], i) for i, f in enumerate(p.falas)]
        melhor = max(ligadas)
        escolhidas = [p.falas[melhor[2]]] if melhor[0] > 0 else ([p.falas[0]] if len(p.falas) > 1 else [])
        escolhidas = [f for f in escolhidas if f is not ultima][:quantas - 1] + [ultima]
        return sorted(escolhidas, key=lambda f: p.falas.index(f))

    def _onde_da_pessoa(self, p: Pessoa) -> str:
        e = self.estado
        locais = [lugar for lugar in p.locais if lugar] or ["?"]
        onde = "aqui" if e.localizacao_atual in p.locais and len(locais) == 1 else "em " + " e ".join(locais[-2:])
        turnos = f"turno {p.primeiro}" if p.primeiro == p.ultimo else f"turnos {p.primeiro} a {p.ultimo}"
        return f"apareceu {onde} ({turnos})"

    def _linha_da_pessoa(self, p: Pessoa, assunto: set[str], quantas_falas: int) -> str:
        partes = [f"- {_minuscula(p.chamada)} — {self._onde_da_pessoa(p)}"]
        falou_com = [self._tratamento(nome) for nome in p.conhece]
        if falou_com:  # (numa mesa, pode ter falado com outro personagem)
            partes.append("já falou com " + " e com ".join(sorted(falou_com, key=lambda x: x != "você")))
        texto = "; ".join(partes) + "."
        for f in self._falas_para(p, assunto, quantas_falas):
            texto += f" Disse no turno {f['n']}: “{_encurtar(f['texto'], MAX_FALA_NO_PROMPT)}”"
            if not texto.endswith((".", "!", "?", "…")):
                texto += "."
        for a in p.atos[-2:]:
            if a.get("ato") in ATOS_COM_PESSOAS:
                quem = self._tratamento(a.get("quem", ""))
                frase = ATOS_COM_PESSOAS[a["ato"]].format(quem=quem, de_quem="seu" if quem == "você" else f"de {quem}")
                texto += f" No turno {a['n']}, {frase} (“{_encurtar(a.get('acao', ''), 70)}”)."
        return texto

    def _tratamento(self, nome: str) -> str:
        """'você' para o personagem que joga agora; o primeiro nome para outro personagem (numa mesa)."""
        return "você" if not nome or nome == self._quem_joga() else nome.split()[0]

    def _bloco_de_pessoas(self, consulta: str, limite: int, quantas_falas: int) -> tuple[str, list[Pessoa]]:
        e = self.estado
        if not self.pessoas.pessoas or limite <= 0:
            return "", []
        n = len(e.historico_turnos) + 1
        assunto = self._assunto(consulta)
        escolhidas = self.pessoas.relevantes(consulta, e.localizacao_atual, n, assunto, limite)
        # e quem já conhece o personagem, mesmo longe daqui: se voltar à cena, não o trata como estranho
        # (Rodada 12, llama3: o capitão que falou com ele no turno 28 o chama de "forasteiro" no 36)
        conhecidas = [p for p in sorted(self.pessoas.pessoas, key=lambda p: -p.ultimo)
                      if p not in escolhidas and self._quem_joga() in p.conhece][:MAX_CONHECIDAS_NO_PROMPT]
        if not escolhidas and not conhecidas:
            return "", []
        linhas = [_CABECALHO_PESSOAS] + [self._linha_da_pessoa(p, assunto, quantas_falas) for p in escolhidas]
        linhas += [self._linha_da_pessoa(p, assunto, 0) for p in conhecidas]
        return "\n".join(linhas), escolhidas + conhecidas

    def _bloco_da_cronica(self, limite: int) -> str:
        e = self.estado
        if limite <= 0:
            return ""
        recentes = {t["n"] for t in e.historico_turnos[-len(e.turnos_recentes):]} if e.turnos_recentes else set()
        antigas = [c for c in self.cronica if c.get("n") not in recentes]
        caminho: list[str] = []
        for t in e.historico_turnos:
            lugar = t.get("local") or ""
            if lugar and not lugar.startswith(A_CAMINHO) and (not caminho or caminho[-1] != lugar):
                caminho.append(lugar)
        linhas = []
        if len(caminho) > 1:
            inicio = "… → " if len(caminho) > MAX_LUGARES_NO_CAMINHO else ""
            linhas.append(f"- Caminho até aqui: {inicio}{' → '.join(caminho[-MAX_LUGARES_NO_CAMINHO:])}")
        for c in antigas[-limite:]:
            quem = self._tratamento(c.get("quem", ""))
            linhas.append(f"- Turno {c['n']} ({c.get('local') or '?'}): {'' if quem == 'você' else quem + ': '}{c['texto']}")
        return "\n".join([_CABECALHO_CRONICA] + linhas) if linhas else ""

    def _contexto(self, consulta: str, orcamento: int) -> str:
        """
        O contexto do v2, inteiro como ele o montaria, e depois a memória do mundo no espaço que sobrar: as
        pessoas no fim (perto da ação) e a crônica antes dos turnos anteriores (é o que veio antes deles).
        """
        base = super()._contexto(consulta, orcamento)
        variantes = ((MAX_PESSOAS_NO_PROMPT, 2, MAX_CRONICA_NO_PROMPT), (MAX_PESSOAS_NO_PROMPT, 1, 3),
                     (3, 1, 0), (2, 0, 0))
        self.ultima_memoria = {}
        for limite, falas, cronica in variantes:
            pessoas, quem = self._bloco_de_pessoas(consulta, limite, falas)
            historia = self._bloco_da_cronica(cronica)
            extra = len(pessoas) + len(historia) + (1 if pessoas else 0) + (1 if historia else 0)
            if not extra:
                return base
            if len(base) + extra <= orcamento:
                if historia:
                    if f"\n{_TURNOS_ANTERIORES}" in base:
                        base = base.replace(f"\n{_TURNOS_ANTERIORES}", f"\n{historia}\n{_TURNOS_ANTERIORES}", 1)
                    else:
                        base += "\n" + historia
                if pessoas:
                    base += "\n" + pessoas
                self.ultima_memoria = {"pessoas": [_minuscula(p.chamada) for p in quem], "falas_por_pessoa": falas,
                                       "cronica": bool(historia)}
                return base
        return base

    # --------------------------------------------------------- condução ---

    def objetivo(self) -> str:
        return objetivo_declarado(self.estado.fatos_jogador, self.estado.ficha.historia)

    def _linha_da_jornada(self) -> str:
        """A etapa da Jornada, ligada ao que o personagem busca (quando o jogador disse o que é)."""
        texto = super()._linha_da_jornada()
        objetivo = self.objetivo()
        etapa = self.jornada.etapa_atual
        if not objetivo or etapa == EtapaJornada.MUNDO_COMUM:
            return texto
        citado = f"“{objetivo}”"
        if etapa == EtapaJornada.PROVACAO_SUPREMA:
            return f"{texto} O confronto tem a ver com o que o personagem busca: {citado}."
        if etapa == EtapaJornada.RECOMPENSA:
            return f"{texto} O que ele busca é {citado}: nesta etapa ele o alcança ou descobre a verdade sobre isso."
        if etapa == EtapaJornada.RETORNO_TRANSFORMADO:
            return f"{texto} O desfecho responde ao que o personagem buscava: {citado}."
        return f"{texto} Ligue a cena ao que o personagem busca: {citado}."
