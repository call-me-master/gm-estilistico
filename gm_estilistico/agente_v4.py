"""
Agente v4 — o Mestre de mesa
============================
O Agente v3 (o v2 com a memória do mundo) com o que, nas partidas da Rodada 13, separava a narração do modelo da
de um Mestre de RPG numa mesa de verdade (llama3.2:3b, 320 turnos de partidas longas de v2 e v3, revisão
d35e7cb689; contagens e exemplos no DIAGNÓSTICO, seção 13):

1. O MESTRE NÃO JOGA PELO JOGADOR. O modelo pôs palavras na boca do personagem ("'Procuro meu irmão, Tomé', você
   diz", depois de "Sigo em frente") e o chamou pelo nome no meio de uma narração em segunda pessoa ("Dorn Varra
   hesita"). Conserto, sem outra chamada: sai a frase em que o personagem fala quando o jogador não disse nada;
   o nome vira "você" quando a troca não deixa um "ela" solto; quando deixaria, a cena é reescrita.
2. CADA UM NO SEU LUGAR. Com a memória do v3, quem o personagem tinha deixado para trás reaparecia onde ele
   chegava ("o velho sentado" do portão estava na praia, no túnel, na câmara). O prompt separa quem está NESTA
   cena de quem ficou em outro lugar, e diz que o lugar de onde o personagem saiu ficou para trás.
3. NÃO SE REPETE. Frases copiadas de até 12 turnos atrás saem da narração (o v2 olha só os 3 últimos).
4. A CENA ANDA. Quando o jogador repete a ação ("Sigo em frente", 13 vezes seguidas no fim do roteiro), o Mestre
   é instruído a fazer algo acontecer que peça uma decisão; e as regras de narração pedem que cada cena termine
   num ponto que peça a reação do jogador, sem resolvê-la por ele.
5. FECHA E RETOMA. Ao fim da história, um epílogo com o caminho, as pessoas e o que o personagem buscava; ao
   continuar uma partida salva, um "da última vez". Os dois saem da crônica e da memória, sem modelo.

O julgamento, a ficha, os itens, o lugar e a Jornada são os do v2, intactos (o v2 é o que as Rodadas 12 e 13
mediram; a trava de equivalência garante que ele não mudou). NÃO MEDIDO com modelo real: `python rodada14.py`.
"""

from __future__ import annotations

import re

from .agente import (
    A_CAMINHO,
    _encurtar,
    atitude_do_lugar,
    frases_com_falas,
    mesmo_lugar,
    sem_frases_copiadas,
)
from .agente_v3 import AgenteV3, _minuscula
from .analise import Analise, analisar_acao, nomes_do_fato
from .controle import Turno
from .estado import normalizar_texto
from .memoria import Pessoa, fala_do_personagem, falas, mencoes

JANELA_DE_REPETICAO = 12  # narrações anteriores de onde uma frase copiada é tirada (o v2 olha 3)
MAX_NA_RECAPITULACAO = 3
MAX_PESSOAS_NO_EPILOGO = 4
MAX_LUGARES_NO_EPILOGO = 6

# entram nas regras de narração do v2, antes da última ("As 'Instruções deste turno'...")
REGRAS_DO_MESTRE = (
    "- O personagem é do jogador: não escreva falas dele nem decida o que ele faz, sente ou responde além do que o "
    "jogador escreveu. Quem fala na cena são as outras pessoas.\n"
    "- Termine a narração num ponto que peça a reação do jogador (alguém se dirige a ele, algo acontece, um "
    "caminho se abre), sem resolver a cena por ele.\n"
)
_ULTIMA_REGRA = "- As 'Instruções deste turno'"
INSTRUCAO_DE_CONDUCAO = (
    "O jogador repetiu a ação (“{acao}”): não narre só o caminho ou a espera. Faça algo NOVO acontecer agora, "
    "ligado à etapa da história (alguém aparece, um obstáculo, uma descoberta), e termine com algo que peça "
    "uma decisão dele."
)
_CABECALHO = "Pessoas que o personagem já encontrou (as mesmas pessoas: mantenha nomes e papéis; o que disseram continua valendo):"
_AQUI = "Nesta cena agora:"
_NINGUEM_AQUI = "Nesta cena agora: ninguém que o personagem já conheça."
_LONGE = "Em outros lugares (NÃO estão nesta cena; só reaparecem se o personagem for até elas):"

# a ação do jogador é fala? (além das famílias "fala" e "cortesia" e da ofensa verbal, do léxico de analise.py)
_FALA_NA_ACAO = re.compile(
    r"\b(grito|gritar|minto|mentir|juro|jurar|prometo|prometer|rezo|rezar|canto|cantar|recito|recitar|declaro|"
    r"declarar|anuncio|anunciar|ameaco|ameacar|respondo|responder|repito|repetir|digo|dizer|falo|falar|"
    r"pergunto|perguntar|conto|contar|peco|pedir|chamo|chamar|aviso|avisar)\b")
# o nome é o que o personagem É, não quem age: "se chama Beatriz Lobo", "Eu sou Dorn Varra"
_ANTES_DO_NOME_PREDICADO = re.compile(
    r"(?<![\wÀ-ÿ])(cham[oa]|chamad[oa]|chamam|nome [ée]|nome:|sou|é|era|apresenta como|conhecid[oa] como|de nome)\s*$",
    re.IGNORECASE)
_PRONOME_SUJEITO = re.compile(r"(?:^|[.!?…]\s+|[,;]\s+|\be\s+|\bmas\s+|\bentão\s+)(Ele|Ela|ele|ela)\s+(?!mesm)")
_ASPAS = "\"“”"


def jogador_fala(entrada: str, analise: Analise) -> bool:
    """A ação do jogador é o personagem falando? ("Digo ao barman...", "Pergunto se...", "Xingo o taverneiro")"""
    return bool({"fala", "cortesia"} & set(analise.familias) or analise.transgressao == "verbal"
                or _FALA_NA_ACAO.search(normalizar_texto(entrada))
                or any(a in entrada for a in _ASPAS) or re.search(r"(^|\s)'[^']{2,}'", entrada))


def _mesmo_lugar(a: str, b: str) -> bool:
    """Como agente.mesmo_lugar, mas "a caminho (saiu de X)" só é o mesmo lugar que ele mesmo (não é X)."""
    if a.startswith(A_CAMINHO) or b.startswith(A_CAMINHO):
        return a == b
    return mesmo_lugar(a, b)


def _trechos_fora_das_falas(frase: str) -> list[tuple[int, int]] | None:
    """[(início, fim)] do que está fora das falas; None se a frase tem aspas que não fecham (não se mexe nela)."""
    trechos = falas(frase)
    fora, inicio = [], 0
    for a, b, _ in trechos:
        fora.append((inicio, a))
        inicio = b
    fora.append((inicio, len(frase)))
    resto = "".join(frase[a:b] for a, b in fora)
    if any(c in resto for c in _ASPAS) or re.search(r"(^|\s)'\w", resto):
        return None
    return fora


def _reconstruir(narrativa: str, frases: list[str], novas: list[str]) -> str:
    """A narração com cada frase trocada pela nova ('' tira a frase), sem perder as quebras de parágrafo."""
    pos, saida = 0, []
    for frase, nova in zip(frases, novas):
        i = narrativa.find(frase, pos)
        if i < 0:
            return " ".join(n for n in novas if n)
        saida += [narrativa[pos:i], nova]
        pos = i + len(frase)
    saida.append(narrativa[pos:])
    texto = re.sub(r"[ \t]{2,}", " ", "".join(saida))
    texto = re.sub(r"[ \t]*\n[ \t]*", "\n", texto)
    return re.sub(r"\n{3,}", "\n\n", texto).strip()


def _nomes_do_personagem(frases: list[str], nome: str) -> tuple[list[tuple[int, int, int]], str, list[int]]:
    """
    Onde o nome do personagem aparece como quem age ou recebe a ação, fora das falas: [(frase, início, fim)].
    Fica de fora o nome que é o que ele É ("se chama Beatriz Lobo", "Eu sou Dorn Varra") e o vocativo ("E você,
    Dorn Varra, ..."). Devolve também o texto de fora das falas e onde cada nome termina nele.
    """
    partes = nome.split()
    if not partes:
        return [], "", []
    alternativas = [re.escape(nome)] + ([rf"{re.escape(partes[0])}(?!\s+{re.escape(partes[1])})"] if len(partes) > 1 else [])
    padrao = re.compile(rf"(?<![\wÀ-ÿ])(?:{'|'.join(alternativas)})(?![\wÀ-ÿ])")
    achados: list[tuple[int, int, int]] = []
    texto_fora, fim_dos_nomes = "", []
    for i, frase in enumerate(frases):
        for a, b in _trechos_fora_das_falas(frase) or []:  # (frase com aspas que não fecham: fica como está)
            for m in padrao.finditer(frase, a, b):
                antes, depois = frase[:m.start()].rstrip(), frase[m.end():].lstrip()
                if _ANTES_DO_NOME_PREDICADO.search(antes) or (antes.endswith(",") and depois.startswith(",")):
                    continue
                achados.append((i, m.start(), m.end()))
                fim_dos_nomes.append(len(texto_fora) + m.end() - a)
            texto_fora += frase[a:b] + " "
    return achados, texto_fora, fim_dos_nomes


def cita_o_personagem(narrativa: str, nome: str) -> bool:
    """O narrador chama o personagem pelo nome, fora das falas ("Dorn Varra hesita")? (medida da Rodada 14)"""
    return bool(_nomes_do_personagem(frases_com_falas(narrativa), nome)[0])


def em_segunda_pessoa(narrativa: str, nome: str) -> tuple[str, bool]:
    """
    -> (narração, ainda_em_terceira). Numa narração que já fala com "você", troca o nome do personagem (fora das
    falas) por "você": "Dorn Varra hesita, olhando para o velho" -> "Você hesita, olhando para o velho". O verbo
    não muda ("Dorn Varra hesita" e "você hesita" são a mesma pessoa do verbo). Não troca o nome que é o que
    alguém diz que ele é ("se chama Beatriz Lobo"), nem o vocativo ("E você, Dorn Varra, ..."). Se depois do nome
    a narração continua falando dele por "ele/ela" ("Beatriz Lobo se aproxima. Ela hesita"), a troca deixaria um
    "ela" sem dono: nada muda e ainda_em_terceira = True (quem chama decide reescrever).
    """
    if not nome.split() or not re.search(r"\b[Vv]ocês?\b", narrativa):
        return narrativa, False
    frases = frases_com_falas(narrativa)
    trocas, texto_fora, fim_dos_nomes = _nomes_do_personagem(frases, nome)
    if not trocas:
        return narrativa, False
    for m in _PRONOME_SUJEITO.finditer(texto_fora):
        antes = [f for f in fim_dos_nomes if f <= m.start(1)]
        if antes and not mencoes(texto_fora[antes[-1]:m.start(1)]):
            return narrativa, True  # "ela", depois do nome e sem outra pessoa no meio, é o personagem
    novas = list(frases)
    for i, a, b in reversed(trocas):
        antes = novas[i][:a].rstrip()
        maiuscula = not antes or antes[-1] in ".!?…:\"”'’—"
        novas[i] = novas[i][:a] + ("Você" if maiuscula else "você") + novas[i][b:]
    return _reconstruir(narrativa, frases, novas), False


def _marcante(p: Pessoa) -> bool:
    return bool(p.nome or p.falas)


class AgenteV4(AgenteV3):
    """Agente v3 + o que faz dele um Mestre de mesa (ver o texto no topo do arquivo)."""

    versao = "v4"

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        i = self.prompt_sistema.find(_ULTIMA_REGRA)
        self.prompt_sistema = (self.prompt_sistema[:i] + REGRAS_DO_MESTRE + self.prompt_sistema[i:] if i >= 0
                               else f"{self.prompt_sistema}\n{REGRAS_DO_MESTRE.rstrip()}")
        self._entrada = ""
        self._jogador_falou = False
        self._repetida = False
        self._presenca: dict[str, list[str]] = {}

    # ------------------------------------------------------------ turnos ---

    def processar_turno(self, entrada_jogador: str, testes_prontos: list[dict] | None = None) -> Turno:
        self._entrada = entrada_jogador
        self._jogador_falou = jogador_fala(entrada_jogador, analisar_acao(entrada_jogador, self.estilo))
        recentes = [t["entrada"] for t in self.estado.historico_turnos[-2:] if t.get("entrada") != "(abertura)"]
        self._repetida = normalizar_texto(entrada_jogador) in {normalizar_texto(a) for a in recentes}
        self._presenca = {}
        turno = super().processar_turno(entrada_jogador, testes_prontos)
        if turno.julgamento is not None and self._repetida and turno.formato != "sistema":
            turno.julgamento["conducao"] = True
        return turno

    # ------------------------------------------------- o texto do Mestre ---

    def _consertar_texto(self, narrativa: str, anteriores: list[str]) -> tuple[str, list[str]]:
        narrativa, consertos = super()._consertar_texto(narrativa, anteriores)
        # 3. frases copiadas de até 12 turnos atrás (o v2 já tirou as dos 3 últimos)
        longe = [t["narrativa"] for t in self.estado.historico_turnos[-JANELA_DE_REPETICAO:]]
        if longe:
            sem_copia = sem_frases_copiadas(narrativa, longe)
            if sem_copia != narrativa and len(sem_copia) >= 40:
                narrativa = sem_copia
                if "repeticao" not in consertos:
                    consertos.append("repeticao")
        # 1. o personagem não fala quando o jogador não disse nada
        if not self._jogador_falou:
            frases = frases_com_falas(narrativa)
            novas = ["" if fala_do_personagem(f) else f for f in frases]
            if novas != frases and len(" ".join(n for n in novas if n)) >= 40:
                narrativa = _reconstruir(narrativa, frases, novas)
                consertos.append("voz_do_personagem")
        # 1. o nome do personagem, numa narração que já fala com "você", vira "você"
        trocada, _ = em_segunda_pessoa(narrativa, self._quem_joga())
        if trocada != narrativa:
            narrativa = trocada
            consertos.append("segunda_pessoa")
        return narrativa, consertos

    def _motivos_de_reescrita(self, narrativa, analise, teste_acao, ausentes, nomes, anteriores) -> list[str]:
        motivos = super()._motivos_de_reescrita(narrativa, analise, teste_acao, ausentes, nomes, anteriores)
        if "terceira_pessoa" not in motivos and motivos != ["vazio"] and em_segunda_pessoa(narrativa, self._quem_joga())[1]:
            motivos.append("terceira_pessoa")  # o nome sobrou porque a cena fala dele por "ele/ela": reescrever
        return motivos

    def _lembrete(self, pedidos: list[dict]) -> str:
        """O nome que o jogador declarou volta à cena como narração, não como fala dele ("Você pergunta por Tomé.")."""
        nomes = list(dict.fromkeys(n for f in pedidos for n in nomes_do_fato(f["texto"], self.estado.ficha.nome)))
        if not nomes:
            return super()._lembrete(pedidos)
        quem = " e ".join(nomes)
        acao = normalizar_texto(self._entrada)
        if "pergunt" in acao:
            return f"Você pergunta por {quem}."
        if self._jogador_falou:
            return f"Você fala de {quem}."
        if re.search(r"\b(procur|busc)", acao):
            return f"Você procura {quem}."
        return f"Você pensa em {quem}."

    def _instrucoes(self, analise: Analise, *args, **kwargs) -> list[str]:
        linhas = super()._instrucoes(analise, *args, **kwargs)
        if self._repetida and not analise.letal and not self.estado.fim_de_jogo:
            linhas.insert(1 if self.estruturar_jornada else 0,
                          INSTRUCAO_DE_CONDUCAO.format(acao=_encurtar(" ".join(self._entrada.split()), 60)))
        return linhas

    # ------------------------------------------------------------ prompt ---

    def _onde(self, p: Pessoa) -> str:
        return p.onde or (p.locais[-1] if p.locais else "")

    def _esta_aqui(self, p: Pessoa) -> bool:
        onde = self._onde(p)
        return bool(onde) and _mesmo_lugar(onde, self.estado.localizacao_atual)

    def _onde_da_pessoa(self, p: Pessoa) -> str:
        """Onde ela está AGORA (o v3 dizia só onde tinha aparecido): aqui, ou onde ficou."""
        if self._esta_aqui(p):
            return "está aqui"
        lugar = self._onde(p)
        if lugar.startswith(A_CAMINHO):
            saiu = re.search(r"\(saiu de (.+)\)$", lugar)
            onde = "ficou no caminho" + (f" que sai de {saiu.group(1)}" if saiu else "")
        else:
            onde = f"ficou em {lugar or '?'}"
        return f"{onde} (apareceu por último no turno {p.ultimo})"

    def _bloco_de_pessoas(self, consulta: str, limite: int, quantas_falas: int) -> tuple[str, list[Pessoa]]:
        texto, quem = super()._bloco_de_pessoas(consulta, limite, quantas_falas)
        if not quem:
            return texto, quem
        linhas = texto.split("\n")[1:]  # (sem o cabeçalho do v3)
        aqui = [(p, l) for p, l in zip(quem, linhas) if self._esta_aqui(p)]
        longe = [(p, l) for p, l in zip(quem, linhas) if not self._esta_aqui(p)]
        partes = [_CABECALHO]
        partes += [_AQUI] + [l for _, l in aqui] if aqui else [_NINGUEM_AQUI]
        if longe:
            partes += [_LONGE] + [l for _, l in longe]
        self._presenca = {"aqui": [_minuscula(p.chamada) for p, _ in aqui],
                          "longe": [_minuscula(p.chamada) for p, _ in longe]}
        return "\n".join(partes), [p for p, _ in aqui] + [p for p, _ in longe]

    def _contexto(self, consulta: str, orcamento: int) -> str:
        texto = super()._contexto(consulta, orcamento)
        # "a caminho (saiu de X)": X ficou para trás (Rodada 13: com o estado "a caminho", a cena voltava à taverna)
        texto = re.sub(r"^Local atual: a caminho \(saiu de (.+)\)$",
                       r"Local atual: a caminho — o personagem saiu de \1 (que ficou para trás) e ainda não chegou "
                       r"a outro lugar", texto, count=1, flags=re.MULTILINE)
        if self.ultima_memoria and self._presenca:
            self.ultima_memoria.update(self._presenca)
        return texto

    # ------------------------------------------------- fechar e retomar ---

    def _caminho(self) -> list[str]:
        """Os lugares por onde o personagem passou, na ordem da primeira passagem (sem repetir)."""
        caminho: list[str] = []
        for t in self.estado.historico_turnos:
            lugar = t.get("local") or ""
            if lugar and not lugar.startswith(A_CAMINHO) and not any(mesmo_lugar(lugar, c) for c in caminho):
                caminho.append(lugar)
        if not caminho and self.estado.cenario:
            caminho.append(self.estado.cenario.local_inicial)
        if len(caminho) > MAX_LUGARES_NO_EPILOGO:
            caminho = caminho[:2] + ["…"] + caminho[-(MAX_LUGARES_NO_EPILOGO - 3):]
        return caminho

    def _quem_cruzou(self) -> list[str]:
        """Quem marcou a história: com nome, ou que falou com o personagem, ou com quem ele fez algo."""
        eu = self._quem_joga()
        marcantes = [p for p in self.pessoas.pessoas if p.nome or eu in p.conhece or p.atos]
        marcantes.sort(key=lambda p: (not p.nome, -(len(p.falas) + 2 * len(p.atos)), p.primeiro))
        return [_minuscula(p.chamada) for p in marcantes[:MAX_PESSOAS_NO_EPILOGO]]

    def epilogo(self) -> str:
        """O fecho da história, quando ela acaba (concluída, morte ou loucura). Vazio enquanto ela continua."""
        e = self.estado
        fim = e.fim_de_jogo
        if not fim:
            return ""
        f = e.ficha
        linhas = [f"Caminho: {' → '.join(self._caminho())}."]
        cruzou = self._quem_cruzou()
        if cruzou:
            linhas.append(f"Pessoas que marcaram a história: {', '.join(cruzou)}.")
        objetivo = self.objetivo()
        if objetivo:
            linhas.append(f"O que buscava: “{objetivo}”." if fim == "concluida" else f"Buscava “{objetivo}”; a busca ficou sem fim.")
        if fim == "concluida":
            linhas.append(f"Leva consigo: {', '.join(e.inventario_jogador)}." if e.inventario_jogador else "Sai de mãos vazias.")
            marcas = [m for m, c in (("ferido", f.vida < f.vida_max),
                                     ("abalado", f.tem_sanidade and f.sanidade < f.sanidade_max)) if c]
            if marcas:
                linhas.append(f"Termina {' e '.join(marcas)}.")
            linhas.append(f"Para as pessoas daqui, é {atitude_do_lugar(e.reputacao_social).split(':')[0]}.")
        return f"Epílogo de {f.nome}. " + " ".join(linhas)

    def recapitulacao(self) -> str:
        """'Da última vez': o que o Mestre diz ao retomar uma partida salva (vazio se ela nem começou)."""
        e = self.estado
        if not e.historico_turnos or e.fim_de_jogo:
            return ""
        local = e.localizacao_atual
        saiu = re.search(r"\(saiu de (.+)\)$", local) if local.startswith(A_CAMINHO) else None
        onde = f"a caminho, depois de sair de {saiu.group(1)}" if saiu else f"em {local}"
        partes = [f"Da última vez: você estava {onde}."]
        objetivo = self.objetivo()
        if objetivo:
            partes.append(f"O que você busca, nas suas palavras: “{objetivo}”.")
        eu = self._quem_joga()
        eventos = [c["texto"] for c in self.cronica if c.get("quem", eu) == eu][-MAX_NA_RECAPITULACAO:]
        if eventos:
            partes.append("Pelo caminho: " + "; ".join(eventos) + ".")
        perto = [p for p in self.pessoas.pessoas if self._esta_aqui(p) and _marcante(p)]
        if perto:
            perto.sort(key=lambda p: -p.ultimo)
            nomes = [_minuscula(p.chamada) + (" (já falou com você)" if eu in p.conhece else "") for p in perto[:3]]
            partes.append("Por perto: " + ", ".join(nomes) + ".")
        return " ".join(partes)
