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
mediram; a trava de equivalência garante que ele não mudou). Os itens 1 a 5 foram medidos na Rodada 14 (DIAGNÓSTICO,
seção 16); os itens 6 a 9 que os roteiros exercitam, na 14b; o 10, nas 14c e 14d.

Depois da mesa de 10/10/2026 (llama3, Cyberpunk, dois jogadores; casos em leitura_da_acao.py e no DIAGNÓSTICO,
seção 15), o v4 também:

6. RESOLVE A AÇÃO. As regras pedem a ação acontecendo até o resultado; ataque a alguém rola dado mesmo quando o
   léxico medido não conhece o verbo ("mato", "esfaqueio", "dou 4 tiros") e conta como agressão; a narração que
   para antes do golpe ("pronta a atacar o guarda...") é reescrita.
7. RESPONDE PERGUNTAS. Pergunta não é ato: não se julga, responde-se (e a de munição, a ficha responde).
8. CONTA AS BALAS E GUARDA OS ITENS. Cada tiro sai da "pistola (8 balas)"; sem balas, o gatilho só faz clique.
   Um item só sai do inventário se a ação o dá, larga ou gasta, ou se a cena diz que ele se foi. Revistar alguém
   pode render o que essa pessoa carrega.
9. NÃO REDIZ O AMBIENTE. A frase que só repete o clima dos turnos anteriores com outras palavras sai.
10. NÃO PUNE QUEM SÓ PEGA O QUE É SEU DE BUSCAR. Depois das Rodadas 14 e 14b (seção 16 do DIAGNÓSTICO): pegar o que
   não é de ninguém da cena só custa reputação se a narração mostrar a reação de quem assiste.
11. QUEM VAI JUNTO, VAI JUNTO. Na Rodada 14b, duas pessoas viajaram com o personagem por quase toda a partida, e a
   memória as dava como "ficou em X" a cada lugar novo. Quem a narração mostra indo junto ("Eva o segue", "com
   Marta ao seu lado", "me siga") ou a ação leva junto ("sigo o velho") acompanha o personagem: está onde ele está,
   e o prompt diz que viaja junto, até a cena a deixar para trás, ela se despedir ou morrer, ou passar
   JANELA_DA_COMPANHIA turnos sem aparecer (memoria.py, "A COMPANHIA"). NÃO MEDIDO com modelo real.
"""

from __future__ import annotations

import re
from dataclasses import replace

from .agente import (
    A_CAMINHO,
    _encurtar,
    atitude_do_lugar,
    frases_com_falas,
    limpar_local,
    mesmo_lugar,
    sem_frases_copiadas,
)
from .agente_v3 import AgenteV3, _minuscula
from .analise import Analise, nomes_do_fato
from .controle import Turno
from .estado import normalizar_texto
from .leitura_da_acao import (
    TODOS,
    acao_cortada,
    arma_com_municao,
    ataque_a_distancia,
    balas_do_item,
    capacidade,
    com_balas,
    destino_na_narracao,
    disparos,
    e_pergunta,
    frases_de_enchimento,
    municao_avulsa,
    perda_justificada,
    pergunta_sobre_municao,
    quer_recarregar,
    quer_saquear,
    tem_com_que_atirar,
    tiro_sem_alvo,
    verbo_de_ataque,
)
from .memoria import Pessoa, fala_do_personagem, falas, marcas_da_acao, mencoes
from .preludio import MUNDO_NO_PROMPT
from .sistemas import CYBERPUNK, FANTASIA, TERROR
from .sistemas import rolar_teste as rolar_teste_de_atributo

JANELA_DE_REPETICAO = 12  # narrações anteriores de onde uma frase copiada é tirada (o v2 olha 3)
MAX_NA_RECAPITULACAO = 3
MAX_PESSOAS_NO_EPILOGO = 4
MAX_LUGARES_NO_EPILOGO = 6

# entram nas regras de narração do v2, antes da última ("As 'Instruções deste turno'...")
# Até a Rodada 14 rápida a segunda regra dizia "Termine a narração num ponto que peça a reação do jogador ..., sem
# resolver a cena por ele"; na mesa de 10/10 o llama3 leu isso como "não resolva a ação" ("matar o guarda" ->
# "pronta a atacar o guarda... O que você faz agora?").
REGRAS_DO_MESTRE = (
    "- O personagem é do jogador: não escreva falas dele nem decida o que ele faz, sente ou responde além do que o "
    "jogador escreveu. Quem fala na cena são as outras pessoas.\n"
    "- Narre a ação do jogador acontecendo AGORA, até o resultado (dá certo ou falha, conforme o dado e o mundo); "
    "não pare antes de ela acontecer. Depois, termine num ponto que peça a próxima decisão dele (alguém se dirige "
    "a ele, algo acontece, um caminho se abre).\n"
    "- Não descreva de novo o lugar a cada turno (o clima, as luzes, os cheiros): conte só o que mudou.\n"
)
_ULTIMA_REGRA = "- As 'Instruções deste turno'"
INSTRUCAO_DE_CONDUCAO = (
    "O jogador repetiu a ação (“{acao}”): não narre só o caminho ou a espera. Faça algo NOVO acontecer agora, "
    "ligado à etapa da história (alguém aparece, um obstáculo, uma descoberta), e termine com algo que peça "
    "uma decisão dele."
)
INSTRUCAO_DE_PERGUNTA = (
    "A ação é uma PERGUNTA do jogador, não um ato do personagem. Responda a ela de forma direta na narração, com "
    "base no Estado do mundo: se for dirigida a alguém da cena, essa pessoa responde; se não, o narrador responde. "
    "Não mude de assunto e não faça o personagem agir."
)
INSTRUCAO_DE_SAQUE = (
    "O jogador procura o que uma pessoa (ou um corpo) carrega: diga o que ele encontra — 1 ou 2 objetos que essa "
    "pessoa teria de verdade, como uma arma, um documento, dinheiro ou uma chave — e ponha esses objetos em "
    "itens_ganhos. Se não há ninguém ali para revistar, diga isso."
)
CORRECAO_DE_ACAO_CORTADA = (
    "CORREÇÃO: a narração parou antes de o ataque acontecer (“{trecho}”). O jogador já decidiu: narre o golpe ou o "
    "tiro acontecendo AGORA e o resultado dele, conforme o dado; só depois, o que muda na cena."
)
# atributo do ataque em cada estilo: (corpo a corpo, à distância)
ATRIBUTO_DO_ATAQUE = {TERROR: ("forca", "agilidade"), FANTASIA: ("forca", "destreza"), CYBERPUNK: ("corpo", "reflexos")}
_CRIATURAS = frozenset(
    "criatura criaturas monstro monstros coisa fera feras besta bestas demonio demonios zumbi zumbis androide "
    "androides robo robos drone drones cao caes cachorro lobo lobos goblin goblins orc orcs esqueleto esqueletos "
    "aranha aranhas serpente serpentes cobra cobras rato ratos inimigo inimigos alvo alvos vulto vultos sombra "
    "sombras".split())
_PALAVRAS_DE_MUNICAO = frozenset("bala balas municao tiro tiros disparo disparos pente carregador".split())
# o golpe deu certo ou não (só nos turnos de ataque: ver AgenteV4._coerencia_com_dado)
_ATAQUE_FALHOU = re.compile(r"\b(erra|errou|errando|nao acerta|nao atinge|nao consegue|desvia|desviou|se esquiva|"
                            r"esquiva|bloqueia|bloqueou|apara|aparou|escapa|escapou|em vao|falha|falhou|fracassa)\b")
_ATAQUE_ACERTOU = re.compile(r"\b(acerta|acertou|atinge|atingiu|derruba|derrubou|desaba|desabou|tomba|tombou|cai|"
                             r"caiu|sangra|grita de dor|geme|desmaia|desmaiou|inconsciente|morre|morreu|ferido|ferida)\b")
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


def coerencia_do_ataque(narrativa: str, sucesso: bool) -> bool | None:
    """
    Num ataque, "o guarda cai" é o golpe dando certo (a leitura do v2 toma "cai" por falha de quem age, e pedia
    outra narração); "ele desvia" e "você erra" são o golpe falhando. None se a narração não diz, ou diz os dois.
    """
    texto = normalizar_texto(narrativa)
    falha, exito = bool(_ATAQUE_FALHOU.search(texto)), bool(_ATAQUE_ACERTOU.search(texto))
    if falha == exito:
        return None
    return exito if sucesso else falha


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
        mundo = MUNDO_NO_PROMPT.get(self.estilo)
        if mundo and "\nComo narrar:" in self.prompt_sistema:  # (o que os jogadores leram no prelúdio)
            self.prompt_sistema = self.prompt_sistema.replace("\nComo narrar:", f"\n{mundo}\nComo narrar:", 1)
        self._entrada = ""
        self._jogador_falou = False
        self._repetida = False
        self._presenca: dict[str, list[str]] = {}
        self._pergunta = False
        self._saque = False
        self._ataque = ""
        self._tiro: dict | None = None
        self._trecho_cortado = ""
        self._inventario_antes: list[str] = []
        self._pega_sem_dono = False
        self._marcas_da_acao: list = []

    def _ja_esta_no_destino(self, analise, etapas: tuple[str, ...]) -> bool:
        """
        "Vou para a estação" com o personagem já na estação: não é uma saída (teste com o Cyberpunk de 18/10/2026:
        a regra da saída registrava "a caminho (saiu de estação do trem elevado)").
        """
        destino = limpar_local(analise.destino, etapas) if analise.destino else None
        return bool(destino) and mesmo_lugar(destino, self.estado.localizacao_atual)

    # ------------------------------------------------------------ turnos ---

    def processar_turno(self, entrada_jogador: str, testes_prontos: list[dict] | None = None) -> Turno:
        self._entrada = entrada_jogador
        analise = self._analisar(entrada_jogador)
        self._jogador_falou = jogador_fala(entrada_jogador, analise)
        # 7. pergunta: o v2 já trata a pergunta sobre o próprio personagem; esta é a pergunta em geral
        self._pergunta = (e_pergunta(entrada_jogador) and not analise.consulta and not analise.transgressao
                          and not analise.pergunta_sobre_si)
        self._saque = not self._pergunta and quer_saquear(entrada_jogador, analise.cita_pessoa)
        # 10. pegar o que não é de ninguém da cena ("Pego o que vim buscar.") não é furto por si só
        self._pega_sem_dono = (analise.pega and not analise.furto and not analise.transgressao and not self._saque
                               and not self._cita_alguem(entrada_jogador, analise))
        self._ataque = "" if self._pergunta or e_pergunta(entrada_jogador) else verbo_de_ataque(entrada_jogador)
        self._tiro = None if e_pergunta(entrada_jogador) or self.estado.fim_de_jogo else self._planejar_disparos(entrada_jogador)
        self._trecho_cortado = ""
        self._inventario_antes = list(self.estado.inventario_jogador)
        recentes = [t["entrada"] for t in self.estado.historico_turnos[-2:] if t.get("entrada") != "(abertura)"]
        self._repetida = normalizar_texto(entrada_jogador) in {normalizar_texto(a) for a in recentes}
        self._presenca = {}
        try:
            turno = super().processar_turno(entrada_jogador, testes_prontos)
        finally:
            self._saque = self._pega_sem_dono = False  # (valem só durante o turno)
        if turno.julgamento is not None and self._repetida and turno.formato != "sistema":
            turno.julgamento["conducao"] = True
        return turno

    def _analisar(self, entrada: str) -> Analise:
        """
        A leitura do v2, mais o que ela não sabe (leitura_da_acao.py): pergunta não se julga; atacar uma pessoa
        com um verbo que o léxico não conhece é agressão; revistar alguém pode render item.
        """
        base = super()._analisar(entrada)
        if base.letal or base.consulta:
            return base
        if e_pergunta(entrada) and not base.transgressao:
            if pergunta_sobre_municao(entrada):  # quem responde é a ficha (ver _resposta_de_posse)
                return replace(base, consulta="posse", objeto_consultado="balas", comum_garantida=True,
                               pergunta_sobre_si=True, motivo="pergunta sobre a munição: a ficha responde")
            return replace(base, comum_garantida=True, rende_item=False, pega=False, objeto_pego="", furto=False,
                           desloca=False, destino="", parada=True, estranho_em_publico=False,
                           motivo="pergunta do jogador: não é um ato")
        verbo = verbo_de_ataque(entrada)
        if verbo and not base.transgressao and self._cita_alguem(entrada, base):
            base = replace(base, transgressao="agressao", comum_garantida=False, motivo=f"'{verbo}' contra uma pessoa")
        if quer_saquear(entrada, base.cita_pessoa) and not base.rende_item:
            base = replace(base, rende_item=True)
        return base

    def modelo_confiavel(self) -> bool:
        """
        10. Nas partidas longas das Rodadas 13, 14 e 14b, TODAS as punições do jogador cooperativo (7 em 16 partidas,
        nos três agentes) foram do modelo em "Pego o que vim buscar.": pegar o que não é de ninguém da cena. Nessa
        ação, a marca do modelo só vale se a narração mostrar a reação de quem assiste (o caminho do v2 para o modelo
        sem crédito); nenhuma das 7 narrações mostrava.
        """
        return not self._pega_sem_dono and super().modelo_confiavel()

    def _cita_alguem(self, entrada: str, analise: Analise) -> bool:
        """A ação é contra uma PESSOA (o léxico diz; a Mesa acrescenta os personagens dos outros jogadores)."""
        return analise.cita_pessoa

    def rolar_teste(self, entrada_jogador: str) -> list[dict]:
        """
        O teste do v2, mais o do ataque que o léxico medido não conhece ("mato o guarda", "esfaqueio", "dou 4 tiros
        no guarda"): sem dado, o modelo parava antes do golpe. Pergunta não rola dado.
        """
        if e_pergunta(entrada_jogador):
            return []
        testes = super().rolar_teste(entrada_jogador)
        if testes or not self.dados or self.estado.fim_de_jogo:
            return testes
        if not verbo_de_ataque(entrada_jogador):
            return []
        analise = self._analisar(entrada_jogador)
        palavras = set(normalizar_texto(entrada_jogador).split())
        a_distancia = ataque_a_distancia(entrada_jogador) or bool(disparos(entrada_jogador))
        if not (self._cita_alguem(entrada_jogador, analise) or palavras & _CRIATURAS
                or (a_distancia and not tiro_sem_alvo(entrada_jogador))):
            return []
        perto, longe = ATRIBUTO_DO_ATAQUE.get(self.estilo, ATRIBUTO_DO_ATAQUE[TERROR])
        return [rolar_teste_de_atributo(self.estado.ficha, longe if a_distancia else perto, self.rng).como_dict()]

    # -------------------------------------------------- munição e itens ---

    def _planejar_disparos(self, entrada: str) -> dict | None:
        """O que a regra da munição decide ANTES de o modelo escrever (vai nas instruções do turno)."""
        inventario = self.estado.inventario_jogador
        tiros = disparos(entrada)
        if not tiros:
            if not quer_recarregar(entrada):
                return None
            arma = arma_com_municao(inventario, entrada)
            if arma is None:
                return None
            reserva = municao_avulsa(inventario)
            return {"tipo": "recarga", "item": arma[1], "balas": arma[2], "reserva": reserva[1] if reserva else "",
                    "capacidade": max(capacidade(arma[1]), arma[2])}
        arma = arma_com_municao(inventario, entrada)
        if arma is None:
            return None if tem_com_que_atirar(inventario) else {"tipo": "sem_arma"}
        _, item, balas = arma
        pedidos = balas if tiros == TODOS else tiros
        saem = min(pedidos, balas)
        return {"tipo": "tiro", "item": item, "balas": balas, "pedidos": max(pedidos, saem), "saem": saem,
                "restam": balas - saem}

    def _instrucao_de_municao(self) -> str:
        t = self._tiro
        if not t:
            return ""
        if t["tipo"] == "sem_arma":
            return ("O personagem não carrega arma de fogo: ele não tem com que atirar. Narre isso, sem inventar uma "
                    "arma para ele.")
        arma = re.sub(r"\s*\([^)]*\)", "", t["item"]).strip()
        if t["tipo"] == "recarga":
            if not t["reserva"]:
                return (f"O personagem não tem munição de reserva para recarregar {arma}: ele procura e não "
                        "encontra.")
            return f"Regra da munição: o personagem recarrega {arma} com {t['reserva']}; a arma fica carregada."
        if not t["balas"]:
            return f"Regra da munição: {arma} está sem balas. O gatilho só faz um clique seco: nenhum tiro sai."
        if t["pedidos"] > t["saem"]:
            return (f"Regra da munição: {arma} só tinha {t['balas']} {'bala' if t['balas'] == 1 else 'balas'}. Saem "
                    f"{t['saem']} {'tiro' if t['saem'] == 1 else 'tiros'}; depois o gatilho só faz um clique seco e a "
                    "arma fica sem balas. Narre isso.")
        return (f"Regra da munição: {arma} tinha {t['balas']} balas; saem {t['saem']} "
                f"{'tiro' if t['saem'] == 1 else 'tiros'} e restam {t['restam']}. Se a narração falar das balas, use "
                "esses números.")

    def _gastar_municao(self, turno: Turno) -> None:
        """Depois do turno: a contagem de balas muda no nome do item ("pistola (8 balas)" -> "pistola (4 balas)")."""
        t, e = self._tiro, self.estado
        if not t or t["tipo"] not in ("tiro", "recarga") or t["item"] not in e.inventario_jogador:
            return
        i = e.inventario_jogador.index(t["item"])
        if t["tipo"] == "recarga":
            if not t["reserva"] or t["reserva"] not in e.inventario_jogador:
                return
            e.inventario_jogador.remove(t["reserva"])
            i = e.inventario_jogador.index(t["item"])
            novo, motivo = com_balas(t["item"], t["capacidade"]), f"recarregada com {t['reserva']}"
            e.flags_jogador.pop("municao_faltou", None)
        else:
            if not t["saem"]:
                return
            novo = com_balas(t["item"], t["restam"])
            motivo = f"{t['saem']} {'disparo' if t['saem'] == 1 else 'disparos'}"
            e.flags_jogador.pop("municao_faltou", None)
            if t["pedidos"] > t["saem"]:
                motivo += f"; os outros {t['pedidos'] - t['saem']} não saíram"
                e.flags_jogador["municao_faltou"] = {"turno": len(e.historico_turnos), "arma": novo,
                                                     "pedidos": t["pedidos"], "saiu": t["saem"]}
        e.inventario_jogador[i] = novo
        e.registrar_evento(f"munição: {t['item']} -> {novo}")
        turno.atualizacoes_aplicadas.append({"campo": "municao", "valor": novo, "motivo": motivo})
        turno.consertos.append("municao")

    def _conferir_perdas(self, turno: Turno, entrada: str) -> None:
        """
        8. Um item só sai do inventário se a ação o dá, larga ou gasta, ou se a cena diz que ele se foi. Mesa de
        10/10: "pego meu cabo de fibra e MATO Guga" -> o modelo marcou o cabo como perdido, e a narração terminava
        com "você segura o cabo de fibra com força".
        """
        e = self.estado
        for u in [u for u in turno.atualizacoes_aplicadas if u.get("campo") == "inventario_remover"]:
            item = str(u.get("valor") or "")
            if not item or item in e.inventario_jogador or perda_justificada(item, entrada, turno.narrativa_gerada):
                continue
            pos = self._inventario_antes.index(item) if item in self._inventario_antes else len(e.inventario_jogador)
            e.inventario_jogador.insert(min(pos, len(e.inventario_jogador)), item)
            e.registrar_evento(f"item devolvido ao inventário: {item} (a perda não estava na ação nem na cena)")
            turno.atualizacoes_aplicadas.remove(u)
            com_ele = destino_na_narracao(item, turno.narrativa_gerada) == "com_voce"
            if turno.julgamento is not None:
                turno.julgamento.setdefault("descartes", []).append(
                    f"perda de '{item}' recusada: " + ("a cena mostra o item com o personagem" if com_ele
                                                       else "a ação não o dá, não o larga e não o gasta"))
            if "inventario" not in turno.consertos:
                turno.consertos.append("inventario")

    def _depois_do_turno(self, entrada: str, turno: Turno) -> None:
        # (antes da crônica do v3: ela registra "perdeu ou usou X" a partir do que o turno aplicou)
        self._conferir_perdas(turno, entrada)
        self._gastar_municao(turno)
        # 11. quem vai junto: o que a ação diz ("sigo o velho", "deixo Eva na taverna") vale antes do que a cena
        # conta (as duas marcas são aplicadas em _observar, que o v3 chama; a da cena decide)
        n = self.estado.historico_turnos[-1]["n"]
        perto = [p for p in self.pessoas.pessoas if p.ultimo >= n - 1 or p.acompanha]
        self._marcas_da_acao = marcas_da_acao(entrada, self.pessoas.alvos(entrada, self.estado.localizacao_atual, perto),
                                              self.pessoas.acompanhantes())
        super()._depois_do_turno(entrada, turno)
        self.pessoas.seguir(self.estado.localizacao_atual)
        self._guardar()

    def _observar(self, narrativa: str, n: int) -> list[Pessoa]:
        """A leitura do v3, mais quem vai junto com o personagem (11): as marcas da ação e as da narração."""
        lidas: list = []
        vistos = self.pessoas.observar(narrativa, n, self.estado.localizacao_atual, quem_joga=self._quem_joga(),
                                       excluir=self._nao_sao_npcs(), marcas=lidas)
        marcas, self._marcas_da_acao = self._marcas_da_acao + lidas, []
        self.pessoas.registrar_companhia(marcas, n, vistos)
        return vistos

    def _resposta_de_posse(self, objeto: str) -> str | None:
        """
        A ficha responde "quantas balas eu tenho?" com a contagem de cada arma e a munição de reserva (o v2 achava
        só o primeiro item com "balas" no nome: "Sim: você carrega caixa de balas", no roteiro do confronto); e
        explica os tiros que não saíram por falta de bala.
        """
        municao = bool(set(normalizar_texto(objeto).split()) & _PALAVRAS_DE_MUNICAO)
        inventario = self.estado.inventario_jogador
        armas = [i for i in inventario if balas_do_item(i) is not None]
        if municao and armas:
            reserva = municao_avulsa(inventario)
            texto = "Você confere a munição: " + ", ".join(armas) + (f"; de reserva, {reserva[1]}" if reserva else "") + "."
        else:
            texto = super()._resposta_de_posse(objeto)
        faltou = self.estado.flags_jogador.get("municao_faltou")
        recente = isinstance(faltou, dict) and len(self.estado.historico_turnos) - int(faltou.get("turno") or 0) <= 5
        if texto and recente and municao:
            saiu = int(faltou.get("saiu") or 0)
            texto += (f" No turno {faltou.get('turno')} você tentou {faltou.get('pedidos')} disparos, mas só "
                      f"{saiu} {'saiu' if saiu == 1 else 'saíram'}: depois disso, o gatilho só fez clique.")
        return texto

    def _objeto_visivel(self, item: str) -> bool:
        """Durante um saque, o que a pessoa revistada carrega está à vista (é o Mestre quem diz o que é)."""
        return self._saque or super()._objeto_visivel(item)

    def _coerencia_com_dado(self, narrativa: str, sucesso: bool) -> bool | None:
        if not self._ataque:
            return super()._coerencia_com_dado(narrativa, sucesso)
        return coerencia_do_ataque(narrativa, sucesso)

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
        # 9. a frase que só redescreve o ambiente dos turnos anteriores, com outras palavras
        enchimento = frases_de_enchimento(narrativa, anteriores)
        if enchimento:
            frases = frases_com_falas(narrativa)
            novas = ["" if f in enchimento else f for f in frases]
            if len(" ".join(n for n in novas if n)) >= 40:
                narrativa = _reconstruir(narrativa, frases, novas)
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
        if self._ataque and motivos != ["vazio"] and not self.estado.fim_de_jogo:
            self._trecho_cortado = acao_cortada(narrativa)
            if self._trecho_cortado:
                motivos.append("acao_cortada")  # 6. "pronta a atacar o guarda... O que você faz agora?"
        return motivos

    def _correcoes(self, motivos, teste_acao, ausentes, nomes) -> list[str]:
        linhas = super()._correcoes(motivos, teste_acao, ausentes, nomes)
        if "acao_cortada" in motivos:
            linhas.append(CORRECAO_DE_ACAO_CORTADA.format(trecho=_encurtar(self._trecho_cortado, 60)))
        return linhas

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
        if self._repetida and not analise.letal and not self.estado.fim_de_jogo and not self._pergunta:
            linhas.insert(1 if self.estruturar_jornada else 0,
                          INSTRUCAO_DE_CONDUCAO.format(acao=_encurtar(" ".join(self._entrada.split()), 60)))
        if self._pergunta and not analise.letal:
            linhas.append(INSTRUCAO_DE_PERGUNTA)
        if self._saque and not analise.letal:
            linhas.append(INSTRUCAO_DE_SAQUE)
        municao = self._instrucao_de_municao()
        if municao and not analise.letal:
            linhas.append(municao)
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
            return f"está aqui; viaja junto desde o turno {p.acompanha}" if p.acompanha else "está aqui"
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
        juntos = [_minuscula(p.chamada) for p, _ in aqui if p.acompanha]
        if juntos:
            self._presenca["acompanham"] = juntos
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
