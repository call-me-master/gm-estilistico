"""
Leitura da ação — o que o Agente v4 lê além do léxico medido
=============================================================
O léxico de analise.py é o que as Rodadas 12 e 13 mediram, e a trava de equivalência (testes/equivalencia.py)
não deixa mudá-lo. Na mesa de 10/10/2026 (llama3, Cyberpunk, dois jogadores, hotel) faltaram leituras que um
Mestre de mesa faz sem pensar. Cada uma delas aqui, com o caso real:

- PERGUNTA. "como eu dei mais 10 tiros para cima se eu só tenho 8 balas?" virou o verbo "comer" e o modelo a
  julgou ofensiva (reputação -20), sem responder. Pergunta não é ato: não se julga; responde-se.
- ATAQUE. "mato o guarda", "esfaqueio o guarda" e "dou 4 tiros no guarda" não rolavam dado nem contavam como
  agressão. Sem o dado, o modelo parou antes do golpe ("pronta a atacar o guarda... O que você faz agora?").
- DISPAROS. "dou 4 tiros" não gastava bala da "pistola (8 balas)", e o modelo inventou "2 balas restantes".
- SAQUE. "finalizamos o guarda para pegar seus utensílios" não podia render item (o léxico a lia como "ação
  comum", e o objeto "não existia" no lugar).
- PERDA. O modelo pôs "cabo de fibra" nos itens perdidos de quem atacou com ele, e a narração terminava com
  "você segura o cabo de fibra com força".
- ENCHIMENTO. "A neblina noturna e a luz neon dos anúncios criam um ambiente sombrio e atraente", reescrita a
  cada turno com outras palavras: a regra das cópias (6 palavras iguais em sequência) não a pegava.

Tudo aqui é função pura sobre o texto (testes em testes/test_mesa_de_10_10.py).
"""

from __future__ import annotations

import re
import unicodedata

from .agente import frases_com_falas
from .estado import normalizar_texto, palavras_chave
from .memoria import falas

# ----------------------------------------------------------- pergunta ---

_FALA_NO_INICIO = frozenset(
    "pergunto digo falo grito questiono indago sussurro respondo repito conto explico peco chamo berro murmuro "
    "aviso comento exclamo".split())


def e_pergunta(entrada: str) -> bool:
    """
    O jogador pergunta em vez de agir: todas as frases terminam em "?" ("como eu dei 10 tiros se só tenho 8
    balas?", "quem é esse homem?"). "Atiro no guarda. Ele morreu?" é uma ação seguida de pergunta (não conta), e
    "Pergunto ao guarda: onde fica a saída?" é a fala do personagem (o léxico do v2 já cuida dela).
    """
    texto = entrada.strip().rstrip("\"'”’» ")
    if not texto.endswith("?"):
        return False
    frases = [f for f in re.split(r"(?<=[.!?…])\s+", texto) if f.strip()]
    if any(not f.rstrip("\"'”’» ").endswith("?") for f in frases):
        return False
    palavras = [p for p in normalizar_texto(texto).split() if p != "eu"]
    return not (palavras[:1] and palavras[0] in _FALA_NO_INICIO)


_MUNICAO = frozenset("bala balas municao municoes tiro tiros disparo disparos pente pentes carregador carregadores "
                     "cartucho cartuchos projetil projeteis".split())


def pergunta_sobre_municao(entrada: str) -> bool:
    """'quantas balas eu tenho?', 'como eu dei 10 tiros se só tenho 8 balas?': quem responde é a ficha."""
    return e_pergunta(entrada) and bool(_MUNICAO & set(normalizar_texto(entrada).split()))


# ----------------------------------------------------------- disparos ---

_NUMEROS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
            "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "quinze": 15, "vinte": 20, "trinta": 30}
_QUANTOS = r"(\d{1,3}|" + "|".join(_NUMEROS) + r")"
MAX_DISPAROS = 30
TODOS = -1  # "descarrego o pente": todas as balas que houver

_VERBOS_DE_TIRO = (r"atiro|atirar|atirando|atiramos|disparo|disparar|disparando|disparamos|dou|dar|dando|damos|"
                   r"mando|mandar|meto|meter|solto|soltar|faco|fazer|efetuo|efetuar|descarrego|acerto|acertar")
_N_TIROS = re.compile(rf"\b(?:{_VERBOS_DE_TIRO})\s+(?:mais\s+|outros?\s+|uns\s+|umas\s+)?{_QUANTOS}\s+"
                      r"(?:tiros?|disparos?|balas?|balacos?)\b")
_N_VEZES = re.compile(rf"\b(?:atiro|atirar|disparo|disparar|atiramos|disparamos)\b(?:\s+\w+){{0,5}}?\s+{_QUANTOS}\s+vezes\b")
_RAJADA = re.compile(r"\brajadas?\b")
_ESVAZIA = re.compile(r"\b(?:descarrego|descarregar|descarregamos|esvazio|esvaziar|esvaziamos)\s+(?:o|a|meu|minha|"
                      r"todo o|toda a|nosso|nossa)?\s*(?:pente|tambor|carregador|pistola|revolver|arma|municao|"
                      r"espingarda|rifle|fuzil|metralhadora)\b")
# "atiro no guarda", "disparo contra ele", "atiro para cima", "disparo a pistola" (e não "atiro a pedra")
_UM_TIRO = re.compile(r"\b(?:atiro|atirar|disparo|disparar|atiramos|disparamos|puxo o gatilho|aperto o gatilho)\b"
                      r"(?=\s+(?:em|no|na|nos|nas|num|numa|contra|para|pra|pro|pelo|pela|com|de|duas|tres|"
                      r"o revolver|a pistola|a arma|a espingarda|o rifle|o fuzil|a metralhadora|e)\b|\s*$)")
_SEM_ALVO = re.compile(r"\b(?:pro alto|para o alto|para cima|pra cima|pro ar|para o ar|no ar|pro chao|no chao|"
                       r"para o chao|pro teto|no teto|para o teto)\b")


def _numero(texto: str) -> int:
    return int(texto) if texto.isdigit() else _NUMEROS.get(texto, 0)


def disparos(entrada: str) -> int:
    """Quantos tiros a ação dispara: 0 se nenhum; TODOS (-1) para "descarrego o pente"."""
    texto = normalizar_texto(entrada)
    total = sum(_numero(m.group(1)) for m in _N_TIROS.finditer(texto))
    total += sum(_numero(m.group(1)) for m in _N_VEZES.finditer(texto))
    if total:
        return min(total, MAX_DISPAROS)
    if _ESVAZIA.search(texto):
        return TODOS
    if _RAJADA.search(texto):
        return 3
    return 1 if _UM_TIRO.search(texto) else 0


def tiro_sem_alvo(entrada: str) -> bool:
    """'dou 10 tiros pro alto': ninguém é atingido (pode assustar, mas não é um ataque)."""
    return bool(_SEM_ALVO.search(normalizar_texto(entrada)))


_ARMAS_DE_FOGO = frozenset("pistola pistolas revolver revolveres espingarda espingardas rifle rifles fuzil fuzis "
                           "metralhadora submetralhadora escopeta carabina garrucha".split())
_ARMAS_DE_ARREMESSO = frozenset("arco arcos besta bestas funda zarabatana".split())
CAPACIDADE = {"pistola": 8, "revolver": 6, "espingarda": 2, "escopeta": 2, "garrucha": 2, "rifle": 10, "carabina": 10,
              "fuzil": 30, "metralhadora": 30, "submetralhadora": 30}
_CONTAGEM = re.compile(r"\(\s*(\d{1,3}|sem)\s+(balas?|tiros?|cartuchos?|cargas?|muni[cç](?:ão|ao|ões|oes))\s*\)",
                       re.IGNORECASE)


def _tipo_de_arma(item: str) -> str:
    return next((p for p in normalizar_texto(re.sub(r"\([^)]*\)", " ", item)).split() if p in _ARMAS_DE_FOGO), "")


def balas_do_item(item: str) -> int | None:
    """'pistola (8 balas)' -> 8; 'revólver (sem balas)' -> 0; um item sem contagem -> None."""
    if not _tipo_de_arma(item):
        return None
    achado = _CONTAGEM.search(item)
    if not achado:
        return None
    return 0 if achado.group(1).casefold() == "sem" else int(achado.group(1))


def arma_com_municao(inventario: list[str], entrada: str = "") -> tuple[int, str, int] | None:
    """
    (posição, item, balas) da arma de fogo com que a ação atira: a que a ação cita mais de perto ("a pistola do
    guarda", e não a minha), ou a primeira. None se essa arma não tem contagem de balas (aí a regra não conta).
    """
    armas = [(i, item) for i, item in enumerate(inventario) if _tipo_de_arma(item)]
    if not armas:
        return None
    acao = f" {normalizar_texto(entrada)} "
    def nome(arma: tuple[int, str]) -> str:
        return normalizar_texto(re.sub(r"[(][^)]*[)]", " ", arma[1]))

    pelo_nome = sorted((a for a in armas if f" {nome(a)} " in acao), key=lambda a: -len(nome(a)))[:1]
    pelo_tipo = [a for a in armas if f" {_tipo_de_arma(a[1])} " in acao]
    candidatas = pelo_nome or pelo_tipo or armas
    # (entre as do mesmo tipo, a que tem contagem: é a do personagem; "a pistola do guarda" só se citada pelo nome)
    i, item = next((a for a in candidatas if balas_do_item(a[1]) is not None), candidatas[0])
    n = balas_do_item(item)
    return None if n is None else (i, item, n)


def com_balas(item: str, n: int) -> str:
    """O nome do item com a contagem nova: 'pistola (4 balas)', 'pistola (1 bala)', 'pistola (sem balas)'."""
    unidade = "bala" if n == 1 else "balas"
    novo = f"({n} {unidade})" if n > 0 else "(sem balas)"
    return _CONTAGEM.sub(novo, item, count=1)


def tem_com_que_atirar(inventario: list[str]) -> bool:
    """Uma arma de fogo (com contagem ou não) ou de arremesso ('arco curto e flechas')."""
    palavras = {p for item in inventario for p in normalizar_texto(item).split()}
    return bool(palavras & (_ARMAS_DE_FOGO | _ARMAS_DE_ARREMESSO | {"arma"}))


_RECARGA = re.compile(r"\b(?:recarrego|recarregar|recarregando|recarregamos|troco o pente|troco de pente|"
                      r"ponho outro pente|coloco outro pente|municio|municiar)\b")
_MUNICAO_AVULSA = frozenset("pente pentes carregador carregadores municao municoes cartucho cartuchos balas bala "
                            "projeteis".split())


def quer_recarregar(entrada: str) -> bool:
    return bool(_RECARGA.search(normalizar_texto(entrada)))


def municao_avulsa(inventario: list[str]) -> tuple[int, str] | None:
    """(posição, item) de munição de reserva ('pente extra', 'caixa de balas'); a arma em si não conta."""
    for i, item in enumerate(inventario):
        palavras = set(normalizar_texto(re.sub(r"\([^)]*\)", " ", item)).split())
        if palavras & _MUNICAO_AVULSA and not palavras & _ARMAS_DE_FOGO:
            return i, item
    return None


def capacidade(item: str) -> int:
    return CAPACIDADE.get(_tipo_de_arma(item), 8)


# ------------------------------------------------------------- ataque ---

_ATAQUE = re.compile(
    r"\b(mato|matar|matando|matamos|assassino|assassinar|assassinando|assassinamos|executo|executar|executamos|"
    r"elimino|eliminar|eliminamos|liquido|liquidar|finalizo|finalizar|finalizamos|degolo|degolar|decapito|"
    r"decapitar|esfaqueio|esfaquear|esfaqueamos|apunhalo|apunhalar|enforco|enforcar|enforcamos|estrangulo|"
    r"estrangular|sufoco|sufocar|baleio|balear|fuzilo|fuzilar|alvejo|alvejar|espanco|espancar|agrido|agredir|"
    r"golpeio|golpear|ataco|atacar|atacamos|esmurro|esmurrar|soco|socar|chuto|chutar|apedrejo|apedrejar|"
    r"torturo|torturar|corto a garganta|quebro o pescoco|nocauteio|nocautear|derrubo|derrubar)\b")
_DISTANCIA = re.compile(r"\b(atiro|atirar|disparo|disparar|baleio|balear|fuzilo|fuzilar|alvejo|alvejar|arremesso|"
                        r"arremessar|lanco|lancar|flecha|flechas|virote|tiros?)\b")
_ANTES_DE_MATO_SUBSTANTIVO = frozenset("o no do pelo ao um pro meio".split())
_NAO_E_GENTE = re.compile(r"\s+(?:a|o|minha|meu|essa|esse)?\s*(?:fome|sede|saudade|saudades|tempo|curiosidade|aula|"
                          r"charada|duvida|vontade)\b")


def verbo_de_ataque(entrada: str) -> str:
    """O verbo com que a ação ataca alguém ('mato', 'esfaqueio', 'ataco'), ou '' se não ataca."""
    palavras = normalizar_texto(entrada).split()
    texto = " ".join(palavras)
    for m in _ATAQUE.finditer(texto):
        if m.group(1) == "mato":
            antes = texto[:m.start()].split()
            if antes and antes[-1] in _ANTES_DE_MATO_SUBSTANTIVO:  # "entro no mato", "pelo mato"
                continue
        if m.group(1).startswith("mat") and _NAO_E_GENTE.match(texto, m.end()):  # "mato a sede", "matar o tempo"
            continue
        return m.group(1)
    if disparos(entrada) and not tiro_sem_alvo(entrada):
        return "atiro"
    return ""


def ataque_a_distancia(entrada: str) -> bool:
    return bool(_DISTANCIA.search(normalizar_texto(entrada)))


# -------------------------------------------------------------- saque ---

_REVISTAR = re.compile(r"\b(revisto|revistar|revistando|revistamos|reviso|revisar|vasculho|vasculhar|vasculhamos|"
                       r"saqueio|saquear|saqueamos|pilho|pilhar|apalpo|apalpar|remexo|remexer)\b")
_COISAS = (r"(?:coisas|itens|item|pertences|utensilios|equipamento|equipamentos|arma|armas|objetos|bolsos|bolso|"
           r"mochila|bolsa|carteira|documentos|documento|chave|chaves|cartao|cracha|dinheiro|creditos|municao|pistola|"
           r"revolver|radio|celular|distintivo|tudo)")
_PEGAR = r"(?:pego|pegar|pegamos|pegando|tiro|tirar|tiramos|arranco|arrancar|recolho|recolher|levo|levar|roubo|roubar)"
_SAQUE_DE_ALGUEM = re.compile(rf"\b{_PEGAR}\s+(?:\w+\s+){{0,2}}?{_COISAS}\s+(?:\w+\s+){{0,2}}?"
                              r"(?:do|da|dos|das|dele|dela|deles|delas)\b")
_SAQUE_SEUS = re.compile(rf"\b{_PEGAR}\s+(?:os|as|todos os|todas as)?\s*(?:seus|suas)\s+{_COISAS}\b")
_ALVO_DE_REVISTA = re.compile(r"\b(corpo|corpos|cadaver|cadaveres|bolsos|ele|ela|eles|elas|homem|mulher|guarda|"
                              r"soldado|policial|seguranca|vigia|bandido|ladrao|mercenario|cultista|inimigo)\b")


def quer_saquear(entrada: str, cita_pessoa: bool = False) -> bool:
    """
    'revisto o corpo do guarda', 'pego a arma dele', 'finalizamos o guarda para pegar seus utensílios': o jogador
    procura o que uma pessoa (ou um corpo) carrega. ('pego o cabo de fibra do inventário' não é saque.)
    """
    texto = normalizar_texto(entrada)
    if _REVISTAR.search(texto) and _ALVO_DE_REVISTA.search(texto):
        return True
    if _SAQUE_DE_ALGUEM.search(texto) and not re.search(r"\b(?:do|da) (?:meu |minha )?(?:inventario|mochila|bolsa|"
                                                        r"bolso|cinto|coldre)\b", texto):
        return bool(cita_pessoa or re.search(r"\b(dele|dela|deles|delas|corpo|cadaver)\b", texto))
    return bool(cita_pessoa and _SAQUE_SEUS.search(texto))


# -------------------------------------------------------------- itens ---

# a ação dá, larga, joga fora ou destrói o item
_PERDE_NA_ACAO = re.compile(
    r"\b(dou|entrego|ofereco|empresto|vendo|troco|largo|solto|deixo|abandono|jogo|arremesso|lanco|descarto|"
    r"quebro|destruo|rasgo|enterro|escondo|devolvo|perco|queimo|derrubo)\b")
# a ação gasta o item (só vale para o que se gasta: um kit, um frasco, fósforos)
_GASTA_NA_ACAO = re.compile(r"\b(uso|usar|usando|aplico|aplicar|bebo|beber|tomo|tomar|como|comer|engulo|injeto|"
                            r"injetar|gasto|gastar|acendo|acender|consumo|consumir|leio|ativo|ativar|detono|detonar)\b")
_CONSUMIVEIS = frozenset(
    "kit curativo curativos bandagem bandagens atadura remedio remedios laudano frasco pocao pocoes fosforo fosforos "
    "comida racao racoes agua cantil granada granadas explosivo explosivos dinamite seringa estimulante injecao "
    "pilula pilulas comprimido comprimidos droga drogas bebida garrafa cigarro cigarros vela velas tocha oleo "
    "pergaminho pente carregador municao flecha flechas virote virotes erva ervas antidoto veneno".split())
# o que a narração conta que aconteceu com o item, frase por frase (o último acontecimento vale)
_PERDE_DE_QUALQUER_JEITO = re.compile(  # quem quer que faça: o item se foi
    r"\b(perde|perdeu|perdendo|cai|caiu|cair|escorrega|escorregou|escapa|escapou|quebra|quebrou|parte|partiu|"
    r"arrebenta|arrebentou|rompe|rompeu|despedaca|despedacou|estilhaca|estilhacou|derrete|derreteu|some|sumiu|"
    r"acaba|acabou|esvazia|esvaziou|esgota|esgotou|gasta|gastou|consome|consumiu|entrega|entregou|joga|jogou|"
    r"arremessa|arremessou|lanca|lancou|larga|largou|solta|soltou|afunda|afundou|explode|explodiu|descarta|"
    r"descartou)\b")
_PERDE_PARA_OUTRO = re.compile(  # se quem faz não é "você": alguém tomou o item
    r"\b(toma|tomou|arranca|arrancou|rouba|roubou|confisca|confiscou|leva|levou|pega|pegou|agarra|agarrou|tira|"
    r"tirou|apanha|apanhou|recolhe|recolheu)\b")
_VERBOS_DE_POSSE = re.compile(
    r"\b(pega|pegou|segura|segurou|guarda|guardou|empunha|carrega|agarra|agarrou|aperta|mantem|leva|tem|recupera|"
    r"recuperou|apanha|apanhou|ergue|levanta)\b")
_NA_MAO = re.compile(r"\b(na|em) sua mao\b|\b(nas|em) suas maos\b|\bconsigo\b")
_POSSE_SEM_SUJEITO = re.compile(r"\b(segura|guarda|empunha|carrega|mantem|aperta)\b")
_ARTIGOS = frozenset("o a os as um uma do da dos das no na nos nas ao aos pelo pela".split())
_ENTRE_VOCE_E_O_VERBO = frozenset("o a os as lhe lhes ainda entao ja logo tambem so enfim".split())
_SUJEITOS = frozenset("que ele ela eles elas alguem".split())


def _voce_faz(texto: str, inicio: int) -> bool:
    """
    O verbo que começa em `inicio` tem "você" como sujeito, logo antes ("você toma", "você o leva", "você ainda o
    segura")? Em "um garoto esbarra em você e rouba o chip", quem rouba é o garoto.
    """
    antes = texto[:inicio].split()
    for k in (1, 2, 3):
        if len(antes) >= k and antes[-k] == "voce" and all(p in _ENTRE_VOCE_E_O_VERBO for p in antes[len(antes) - k + 1:]):
            return True
    return False


def _com_voce(texto: str) -> list[int]:
    """Onde a frase põe o item com o personagem: "você segura o cabo", "na sua mão" ("você vê o guarda" não)."""
    posicoes = [m.start() for m in _NA_MAO.finditer(texto)]
    for m in _VERBOS_DE_POSSE.finditer(texto):
        antes = texto[:m.start()].split()
        if antes[-1:] and antes[-1] in _ARTIGOS and antes[-2:-1] != ["voce"]:
            continue  # "o guarda", "a carga": substantivo, não verbo
        if _voce_faz(texto, m.start()):
            posicoes.append(m.start())
    if texto.startswith("voce "):  # "Você enrola o cabo no pescoço dele, aperta e então segura o cabo com força"
        posicoes += [m.start() for m in _POSSE_SEM_SUJEITO.finditer(texto)
                     if not (set(texto[:m.start()].split()[-1:]) & (_SUJEITOS | _ARTIGOS))]
    return posicoes


def destino_na_narracao(item: str, narrativa: str) -> str:
    """
    O que a narração conta do item, na ordem em que conta: "com_voce" (termina na mão do personagem: "você segura
    o cabo de fibra"), "perdido" (caiu, quebrou, foi entregue, alguém o tomou) ou "" (não diz). As falas não contam.
    Praça da Rodada 14b: "Alguém pega a adaga que você caiu e a entrega ao guarda" é perda, embora tenha "você".
    """
    chaves = _chaves_do_item(item)
    destino = ""
    sem_falas = re.sub(r"'[^']*'|\"[^\"]*\"|“[^”]*”", " ", narrativa)
    for frase in re.split(r"[.!?;\n]+", sem_falas):
        texto = normalizar_texto(frase)
        if not chaves & set(texto.split()):
            continue
        eventos = [(i, "com_voce") for i in _com_voce(texto)]
        eventos += [(m.start(), "perdido") for m in _PERDE_DE_QUALQUER_JEITO.finditer(texto)]
        eventos += [(m.start(), "perdido") for m in _PERDE_PARA_OUTRO.finditer(texto) if not _voce_faz(texto, m.start())]
        if eventos:
            destino = max(eventos)[1]
    return destino


_LIGACOES_DO_ITEM = frozenset("de do da dos das com e o a os as um uma em no na para sem".split())


def _chaves_do_item(item: str) -> set[str]:
    """'kit médico' -> {'kit', 'medico'} (palavras_chave deixaria o 'kit' de fora: tem só 3 letras)."""
    palavras = normalizar_texto(re.sub(r"\([^)]*\)", " ", item)).split()
    return {p for p in palavras if len(p) >= 3 and p not in _LIGACOES_DO_ITEM} or set(palavras_chave(item))


def perda_justificada(item: str, entrada: str, narrativa: str) -> bool:
    """
    O item pode sair do inventário neste turno? Se a narração termina com ele na mão do personagem, não; se ela
    conta que ele se foi (caiu, quebrou, foi entregue, alguém o tomou), sim; se não diz, vale a ação: dar, largar,
    jogar ou destruir o item, ou gastar o que se gasta. Usar o cabo de fibra para enforcar alguém não gasta o cabo.
    """
    destino = destino_na_narracao(item, narrativa)
    if destino:
        return destino == "perdido"
    chaves = _chaves_do_item(item)
    acao = normalizar_texto(entrada)
    if chaves & set(acao.split()):
        if _PERDE_NA_ACAO.search(acao):
            return True
        if chaves & _CONSUMIVEIS and _GASTA_NA_ACAO.search(acao):
            return True
    return False


# ------------------------------------------------------ texto do Mestre ---

_ANTECIPACAO = re.compile(r"\b(prestes a|pront[oa]s? (?:a|para)|se prepara(?:ndo)? para|preparad[oa]s? para|a ponto de|"
                          r"mira(?:ndo)? (?:em|no|na|nos|nas|para)|aponta(?:ndo)? (?:\w+ ){0,5}?para)\b")
_RESOLUCAO = re.compile(
    r"\b(acert\w*|ating\w*|dispar\w*|atir\w*|golpe\w*|crav\w*|cort\w*|derrub\w*|cai|caem|caiu|tomb\w*|sangr\w*|"
    r"morre\w*|morto|morta|desmai\w*|fere|ferid\w*|feriment\w*|err[ao]\w*|desvi\w*|esquiv\w*|bloque\w*|recu[ao]\w*|"
    r"gem\w*|enforc\w*|estrangul\w*|sufoc\w*|esfaque\w*|apunhal\w*|mat[ao]u?|inconscien\w*|imobiliz\w*|desarm\w*|"
    r"explod\w*|ecoa\w*|estampido\w*|tiro|tiros|bala|balas|agarra\w*|soco|chute|lamina|sangue|grito de dor|"
    r"grita de dor)\b")


def _minusculas_sem_acento(texto: str) -> str:
    """Como normalizar_texto, mas guardando a pontuação (as vírgulas e os pontos separam as orações)."""
    t = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in t if not unicodedata.combining(c))


_FIM_DA_ORACAO = re.compile(r"[,;:.!?…]|\s(?:e|mas|enquanto|quando|entao)\s")


def acao_cortada(narrativa: str) -> str:
    """
    A narração para ANTES de a ação acontecer ("pronta a atacar o guarda... O que você faz agora?")? Devolve o
    trecho que mostra isso ('' se a ação acontece). Só faz sentido quando a ação é um ataque (quem chama decide).
    A oração da antecipação ("pronta a atacar o guarda do hotel") não conta como o golpe; o resto da narração
    precisa mostrá-lo ("e dispara", "o guarda cai", "a lâmina erra").
    """
    texto = _minusculas_sem_acento(re.sub(r"'[^']*'|\"[^\"]*\"|“[^”]*”", " ", narrativa))
    # todas as orações de antecipação saem: em "aponta o revólver para o cultista, pronta a atirar", a segunda
    # ("pronta a atirar") não é o tiro (roteiro do confronto, depois da Rodada 14d)
    trechos: list[tuple[int, int]] = []
    achado = _ANTECIPACAO.search(texto)
    while achado:
        fim = _FIM_DA_ORACAO.search(texto, achado.end())
        corte = fim.start() if fim else len(texto)
        trechos.append((achado.start(), corte))
        achado = _ANTECIPACAO.search(texto, max(corte, achado.end()))
    if not trechos:
        return ""
    partes, inicio = [], 0
    for a, b in trechos:
        partes.append(texto[inicio:a])
        inicio = b
    partes.append(texto[inicio:])
    if _RESOLUCAO.search(normalizar_texto(" ".join(partes))):
        return ""
    return normalizar_texto(texto[trechos[0][0]:trechos[0][1]])


_VAZIAS = frozenset(
    "para com como mais muito muita muitos muitas ainda agora sobre entre pela pelo pelas pelos esta este estas "
    "estes esse essa esses essas isso isto aquele aquela aquilo voce voces seus suas sua seu dele dela deles delas "
    "quando onde enquanto todo toda todos todas cada algo alguem nada tudo outro outra outros outras mesmo mesma "
    "depois antes apenas tambem porque pois entao quase sempre nunca qual quais quem cujo cuja numa uma umas uns "
    "seja sendo sido estar estao esta estava estavam fica ficam ficar parece parecem lugar".split())
LIMIAR_DE_ENCHIMENTO = 0.7
MIN_PALAVRAS_DE_ENCHIMENTO = 6


def _raizes(frase: str) -> set[str]:
    return {p[:5] for p in normalizar_texto(frase).split() if len(p) >= 4 and p not in _VAZIAS}


def frases_de_enchimento(narrativa: str, anteriores: list[str]) -> list[str]:
    """
    Frases que só redizem, com outras palavras, uma frase das narrações anteriores: sem "você" e sem fala, e com
    6 ou mais palavras de conteúdo (pela raiz de 5 letras) de UMA frase anterior, que são 70% das dela. Nas 25
    partidas longas gravadas (de 01/10 à Rodada 14 rápida: 1643 narrações, 6676 frases) saem 57 frases (0,9%), quase
    todas repetições ("A atmosfera dentro da taverna se torna cada vez mais tensa", turno após turno). Comparar com
    o vocabulário das narrações anteriores todo junto tirava 237, e entre elas acontecimentos novos.
    """
    antes = [_raizes(f) for a in anteriores for f in frases_com_falas(a)]
    if not antes:
        return []
    saida = []
    for frase in frases_com_falas(narrativa):
        palavras = normalizar_texto(frase).split()
        raizes = _raizes(frase)
        if "voce" in palavras or "voces" in palavras or falas(frase) or len(raizes) < MIN_PALAVRAS_DE_ENCHIMENTO:
            continue
        comum = max(len(raizes & r) for r in antes)
        if comum >= MIN_PALAVRAS_DE_ENCHIMENTO and comum / len(raizes) >= LIMIAR_DE_ENCHIMENTO:
            saida.append(frase)
    return saida
