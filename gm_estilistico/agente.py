"""
Agente v2 — a camada de controle que não depende do modelo
===========================================================
O Agente v1 (controle.LoopDeJogo) pede ao modelo uma lista livre de
atualizações de estado e VALIDA o que ele propõe. Funciona bem com um
modelo de 8B e pior com um de 3B: quem decide o que muda no mundo ainda
é o modelo. As Rodadas 5 a 11 mostraram onde isso falha:

- o jogador que só colabora termina com reputação -100 (9 de 11 partidas
  longas): o modelo registra o "clima de desconfiança" como punição;
- itens que não são itens ("não há mudança") e o mesmo item várias vezes;
- o local não acompanha a ação (0 a 3 mudanças em 40 turnos);
- o fato declarado pelo jogador some (3 de 33 sondas de memória);
- 14% a 41% dos turnos são reescritos (cada reescrita é outra chamada).

No Agente v2 a decisão muda de lugar:

1. O modelo preenche um FORMULÁRIO de opções fechadas (o ato foi comum,
   estranho, ofensivo...?) em vez de escrever deltas e motivos livres.
2. O que dá para saber sem modelo é decidido antes ou conferido depois,
   por regra: o léxico de analise.py põe TETO nas ações comuns e PISO nas
   transgressões; itens, lugares, reação do mundo e memória têm política
   própria (este arquivo).
3. O que a regra consegue arrumar no texto, ela arruma ("conserto"), sem
   pedir outra geração. Reescrever fica para o que só o modelo resolve
   (resposta em inglês, narração que contradiz o dado...).
4. A resposta do modelo é lida com tolerância (raciocínio, cercas de
   código, JSON cortado, texto puro). Quanto menos o modelo entrega, mais
   a regra decide: com texto puro o jogo continua, só com menos nuance.

Por isso o agente serve a qualquer modelo: nenhuma regra do mundo depende
de o modelo acertar o formato ou o julgamento.

As funções de política (limpar_nome_de_item, limpar_local, julgar...) são
puras: analisar_registros.py as aplica aos registros antigos sem chamar
modelo nenhum.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .analise import Analise, analisar_acao, cita_nome, fatos_pedidos, nomes_do_fato
from .controle import (
    INTENCAO_DE_RECRUTAR,
    LIMITE_VIDA_SANIDADE_POR_TURNO,
    MAX_REGENERACOES,
    PALAVRAS_NAO_OBJETO,
    PROMPTS_POR_SISTEMA,
    PROMPT_SISTEMA_PADRAO,
    REPUTACAO_HOSTIL,
    TURNOS_HOSTIS_ATE_ESCALAR,
    VALORES_VAZIOS,
    LoopDeJogo,
    Turno,
    _frases,
    coerencia_com_dado,
    narra_em_terceira_pessoa,
    narra_no_passado,
    narracao_cita_mecanica,
    narrativa_declara_morte,
    parece_ingles,
    repete_turnos_anteriores,
    sem_frases_repetidas,
)
from .estado import (
    MAX_LEMBRANCAS,
    TAMANHO_MAX_ITEM,
    TAMANHO_MAX_NARRACAO_NO_PROMPT,
    Cenario,
    normalizar_texto,
    palavras_chave,
)
from .geracao import (
    RespostaGeracao,
    extrair_objeto_json,
    interpretar_resposta,
    limpar_resposta_do_modelo,
    recuperar_json_parcial,
)
from .narrativa import ORDEM_CANONICA, TURNOS_ATE_CONDUZIR, EtapaJornada, etapa_de_horror, objetivo_da_etapa
from .sistemas import CYBERPUNK, FANTASIA, Teste, dano_do_teste, implantes, teste_de_sanidade

# =============================================================== política ===

ATOS = ("comum", "estranho", "ofensivo", "agressao", "admiravel")
GRAVIDADE = {"admiravel": -1, "": 0, "comum": 0, "estranho": 1, "ofensivo": 2, "agressao": 3}
# A regra, não o modelo, converte o julgamento em número (no v1 o modelo escreveu de -1 a -650).
DELTA_DE_REPUTACAO = {"comum": 0, "estranho": -10, "ofensivo": -20, "agressao": -20, "admiravel": 10}
DELTA_DE_VIDA = {"igual": 0, "ferido": -2, "muito_ferido": -4, "curado": 2}
DELTA_DE_SANIDADE = {"igual": 0, "abalada": -2, "muito_abalada": -4}
MAX_ITENS_POR_TURNO = 2
# famílias de ação comum em que nada fere nem apavora o personagem (cumprimentar, falar, esperar...)
FAMILIAS_SEM_RISCO = {"cortesia", "fala", "espera", "consumo", "comércio", "estado"}

_ARTIGOS_DE_ITEM = {"um", "uma", "uns", "umas", "o", "a", "os", "as", "meu", "minha", "meus", "minhas", "seu", "sua"}
_NAO_E_ITEM = re.compile(
    r"^(nao|nenhum|nenhuma|nada|sem|que|vazio|vazia|none|null|igual|mesmo|mesmos|idem|inalterad\w*|n a|nd|ninguem"
    r"|yes|no|same|nothing|unchanged|it s|the same)\b")
_LIGACOES = {"de", "do", "da", "dos", "das", "em", "no", "na", "nos", "nas", "com", "e", "a", "o", "os", "as",
             "um", "uma", "para", "por", "ao", "aos"}
_NAO_E_LUGAR = {
    "novo local", "local atual", "mesmo local", "mesmo", "o mesmo", "mesmo lugar", "desconhecido", "nenhum",
    "nao mudou", "igual", "aqui", "la", "indefinido", "none", "null", "n a", "local", "lugar", "nao se aplica",
    "sem mudanca", "inalterado", "nova situacao", "situacao", "nova cena", "cena", "novo lugar", "outro lugar",
    "outro local", "proximo local", "proximo lugar", "destino", "a caminho",
}

# heurística: algum NPC AGE contra o personagem, em vez de só advertir (a mesma de avaliar.py no v1)
_NPC_AGE = re.compile(
    r"\b(prend\w+|agarr\w+|algem\w+|arrast\w+|expuls\w+|atac\w+|golpe\w+|desarm\w+|derrub\w+|imobiliz\w+"
    r"|amarr\w+|cela|pris[ãa]o|masmorra|refor[çc]os?|sac(a|am|ou) (a|as|sua|suas) (espada|l[âa]mina|arma)s?)\b",
    re.IGNORECASE,
)
# Reação forte de quem está na cena: só palavras de JULGAMENTO (choque, nojo, zombaria). Ficaram de fora,
# de propósito, "desconfiança" e "curiosidade" (o clima normal do terror, motivo de 49 punições indevidas na
# Rodada 10) e também "silêncio" e "se afasta": nos registros reais elas apareceram em cenas comuns
# (4 de 9 tentativas de convencer alguém, 3 de 9 "pego o que vim buscar").
_REACAO_FORTE = re.compile(
    r"\b(choque|chocad[oa]s?|horrorizad\w+|horror|nojo|enojad\w+|repuls\w+|repugn\w+|escandaliz\w+|esc[âa]ndalo"
    r"|indignad\w+|indigna[çc][ãa]o|incr[ée]dul\w+|espanto|espantad\w+|estarrecid\w+|at[ôo]nit\w+|perplex\w+"
    r"|boquiabert\w+|gargalh\w+|zomb\w+|desaprova\w+|reprova\w+|riem de voc[êe]|ri de voc[êe]"
    r"|arregal\w+)\b",
    re.IGNORECASE,
)
# Segunda faixa (Rodada 12): com o formulário, o llama3.2 narrou "olha para você com surpresa e irritação" e
# marcou "comum" em 8 de 12 transgressões abertas. Raiva e susto de quem assiste também são julgamento, mas
# aparecem em cenas de perigo; por isso esta faixa não vale em ações de deslocamento (nos registros antigos,
# 18 de 22 falsos positivos eram "sigo em frente" diante de alguém já hostil). "Surpresa" sozinha ficou de
# fora: 7 falsos positivos em 433 cenas neutras.
_REACAO_AMPLA = re.compile(
    _REACAO_FORTE.pattern[:-3] + r"|irrita\w+|raiva|ira|irad\w+|f[úu]ria|furios\w+|assustad[oa]s?(?!r)"
    r"|olhares? estranhos?|ofendid\w+|insultad\w+|desrespeito|zangad\w+)\b",
    re.IGNORECASE,
)
_PREPOSICOES = {"para", "a", "de", "em", "com", "contra", "sobre", "por", "ate", "diante", "ante"}
_QUEM_REAGE = {
    "barman", "bartender", "taverneiro", "taverneira", "garcom", "lojista", "mercador", "mercadores", "guarda",
    "guardas", "cliente", "clientes", "fregues", "fregueses", "pescador", "pescadores", "morador", "moradores",
    "homem", "homens", "mulher", "mulheres", "velho", "velha", "crianca", "criancas", "multidao", "todos",
    "todas", "presentes", "pessoas", "alguns", "outros", "ele", "ela", "eles", "elas", "dono", "dona",
    "proprietario", "olhares", "conversas", "vozes", "sacerdote", "padre", "soldado", "soldados", "estranho",
    "taverna", "sala", "salao", "praca",
}
# ("guarda" ficou de fora: em "o guarda olha para a lanterna" é o vigia, não o verbo)
_VERBOS_DE_POSSE = {"pega", "pegou", "segura", "segurava", "empunha", "carrega", "encontra", "agarra", "apanha",
                    "recolhe", "ergue", "levanta", "arranca", "retira", "toma"}
_NEGACOES_DE_POSSE = {"nao", "nenhum", "nenhuma", "nada", "sem", "tenta", "procura", "falha", "escapa"}
_CHEGADA = re.compile(
    r"\bvoc[êe] (chega|entra|adentra|alcan[çc]a|desce|sobe|sai|emerge|pisa|est[áa] agora|se v[êe]|se encontra) "
    r"(a|ao|à|às|aos|em|na|no|nas|nos|num|numa|para|até|diante de|diante da|diante do|dentro de|dentro da|dentro do) "
    r"((?:o |a |os |as |um |uma )?[^.,;!?\n]{3,50})",
    re.IGNORECASE,
)
# Coerência texto × ficha: o formulário pergunta por vida e sanidade em todo turno, e um modelo pode marcar
# "abalada" só pelo clima. A ficha só muda se a narração mostrar o motivo (o inverso de "não narre dano
# sem registrá-lo").
_PISTA_DE_HORROR = re.compile(
    # Rodada 12b: "coisa que", "tremer", "sussurrando" e "grita" bastaram para 6 perdas e a loucura no 28º
    # turno de um jogador que só colaborava. Ficou só o que mostra o horror, não o clima.
    r"\b(aterr\w+|horr[oí]\w*|pavor\w*|apavor\w+|medonh\w+|sobrenatural|indiz[ií]vel|inomin[áa]vel|inuman\w+"
    r"|monstr\w+|criatura\w*|tent[áa]cul\w+|cad[áa]ver\w*|v[ií]sceras|apari[çc][ãa]o|fantasm\w+|espectr\w+"
    r"|pesadelo\w*|loucura|insan\w+|enlouquec\w+|profan\w+|ritual\w*|entidade\w*|rastej\w+|decomp\w+"
    r"|apodrec\w+|caveira\w*|olhos sem|n[ãa]o deveria existir|n[ãa]o [ée] human\w+)\b", re.IGNORECASE)
# O que a regra aceita como "o horror se mostrou" SEM o modelo marcar nada: a coisa em si, nomeada pelo
# narrador. Adjetivos de clima ficam de fora ("sombras fantasmagóricas" apareceu 3 vezes na Rodada 12
# completa sem fantasma nenhum na cena).
_HORROR_QUE_SE_MOSTRA = re.compile(
    r"\b(criaturas?|monstros?|tent[áa]culos?|cad[áa]ver(?:es)?|apari[çc](?:[ãa]o|[õo]es)|fantasmas?|espectros?"
    r"|abomina[çc](?:[ãa]o|[õo]es)|entidades?|v[ií]sceras|caveiras?|n[ãa]o deveria existir|n[ãa]o [ée] human[oa]s?"
    r"|sem rosto)\b", re.IGNORECASE)
# a coisa comparada, pintada ou contada não está na cena: "como o olho de uma criatura", "imagens de criaturas"
_SO_FIGURA = {"como", "parece", "parecem", "parecia", "lembra", "lembram", "imagem", "imagens", "estatua", "estatuas",
              "pintura", "pinturas", "desenho", "desenhos", "gravura", "gravuras", "retrato", "retratos", "historia",
              "historias", "lenda", "lendas", "livro", "livros", "conto", "contos", "sonho", "sonhos"}
_PISTA_DE_FERIMENTO = re.compile(
    r"\b(ferid\w+|feriment\w+|fere\w*|sangr\w+|sangue|machuc\w+|golpe\w*|corte\w*|cort[ao]\w*|queim\w+|dor\w*"
    r"|d[óo]i|atinge\w*|acert\w+|quebr\w+|fratur\w+|hematoma\w*|arranh\w+|mord\w+|perfur\w+|queda|cai\w*"
    r"|tomb\w+|pancada\w*|soco\w*|chute\w*|l[âa]mina|flecha\w*|garra\w*|rasg\w+|esmag\w+|torc\w+|bate\w*"
    r"|ardor|ard\w+|sufoc\w+|engasg\w+|venen\w+|desmai\w+)\b", re.IGNORECASE)
_PISTA_DE_CURA = re.compile(
    r"\b(cur\w+|po[çc][ãa]o|atadura\w*|bandag\w+|descans\w+|dorm\w+|repous\w+|al[ií]vi\w+|recuper\w+|sar\w+"
    r"|unguento|elixir|rem[ée]dio\w*|trat\w+|cicatriz\w+|ora[çc][ãa]o|ben[çc][ãa]o|aben[çc]o\w+)\b", re.IGNORECASE)

# gente e paisagem não entram como "objeto que poderia ser pego"
_NAO_E_OBJETO = (_QUEM_REAGE - {"sala", "salao", "praca", "taverna", "olhares", "conversas", "vozes"}) | {
    "figura", "vulto", "sombra", "pessoa", "criatura", "noite", "ceu", "estrelas", "lua", "mar", "nevoa",
    "areia", "palmeiras", "arvores", "vento", "chuva", "estrada", "caminho", "rua", "parede", "chao", "teto",
}
# a regra não cobra duas vezes o mesmo susto ou o mesmo ferimento: turnos de intervalo entre duas perdas
INTERVALO_ENTRE_PERDAS = 2
MIN_AMOSTRAS_DE_CREDITO = 4
CURA_DO_DESCANSO = 1  # descansar, dormir ou tratar os ferimentos devolve 1 de vida...
INTERVALO_ENTRE_CURAS = 4  # ...no máximo uma vez a cada 4 turnos

# Quem está na cena (para saber se um ato estranho teve plateia). Só substantivos que não se confundem com
# verbo ou adjetivo: "guarda" precisa do artigo ("ele guarda a chave" não é gente); "velho" e "estranho"
# ficaram de fora ("um barco velho", "algo estranho").
_GENTE_NA_CENA = re.compile(
    r"\b(barman|bartender|taverneir[oa]s?|gar[çc]om|gar[çc]ons|gar[çc]onetes?|estalajadeir[oa]s?|lojistas?"
    r"|vendedor(?:a|es|as)?|mercador(?:es)?|comerciantes?|clientes?|fregu[êe]s(?:es)?|pescador(?:es|a|as)?"
    r"|marinheir[oa]s?|morador(?:es|a|as)?|alde[ãa]o|alde[õo]es|campon[êe]s(?:es|a|as)?|homem|homens"
    r"|mulher(?:es)?|crian[çc]as?|menin[oa]s?|rapaz(?:es)?|mo[çc]as?|soldados?|sentinelas?"
    r"|sacerdot(?:e|es|isa|isas)|padre|monges?|multid[ãa]o|pessoas|viajantes?|mendig[oa]s?|bardos?"
    r"|ferreir[oa]s?|cozinheir[oa]s?|senhor(?:a|es|as)?|(?:o|os|um|uns|ao|aos|do|dos|pelo|pelos) guardas?"
    r"|(?:o|a|os|as|um|uma|do|da|ao) don[oa]s?)\b",
    re.IGNORECASE)
# Lugares em que há gente por definição, diga a cena ou não (a não ser que o nome diga que está vazio)
_LUGAR_PUBLICO = re.compile(r"\b(taverna|estalagem|bar|loja|mercado|feira|pra[çc]a)\b", re.IGNORECASE)
_LUGAR_VAZIO = re.compile(r"\b(abandonad[oa]s?|vazi[oa]s?|desert[oa]s?|ru[ií]nas?|fechad[oa]s?|queimad[oa]s?)\b", re.IGNORECASE)
_NEGA = {"nao", "nenhum", "nenhuma", "ninguem", "sem", "nunca", "nem", "jamais"}
_FALAS = re.compile(r"'[^']{0,400}'|\"[^\"]{0,400}\"|“[^”]{0,400}”|‘[^’]{0,400}’")
# rótulos com que um modelo pequeno fala DO personagem em vez de falar COM ele ("o forasteiro enxuga o casaco")
_ROTULOS_DO_PERSONAGEM = {"personagem", "jogador", "jogadora", "protagonista", "forasteiro", "forasteira",
                          "investigador", "investigadora", "aventureiro", "aventureira", "heroi", "heroina"}

_FRASES_DE_CONTENCAO = (
    "Mãos firmes agarram você pelos braços e o arrastam para longe dali.",
    "Alguém o agarra por trás e o derruba no chão, sem cerimônia.",
    "Dois homens o agarram pelos ombros e o imobilizam antes que possa reagir.",
    "Agarram você pelo colarinho e o expulsam aos empurrões.",
)


# -------------------------------------------------- léxico da cena por estilo ---
# Como em analise.py: o léxico BASE (os padrões acima) é o que as Rodadas 12 e 13 mediram e não muda. Um
# estilo novo acrescenta as suas palavras, e elas só valem nele.

@dataclass(frozen=True)
class LexicoDaCena:
    gente: re.Pattern
    quem_reage: frozenset | set
    lugar_publico: re.Pattern
    lugar_vazio: re.Pattern
    nao_e_objeto: frozenset | set
    ferimento: re.Pattern
    cura: re.Pattern
    mecanica: re.Pattern | None = None  # termos de jogo que só existem no estilo ("d10")
    dado_falha: re.Pattern | None = None  # como a narração do estilo mostra a falha ("acesso negado")
    dado_sucesso: re.Pattern | None = None


_CENA_BASE = LexicoDaCena(_GENTE_NA_CENA, _QUEM_REAGE, _LUGAR_PUBLICO, _LUGAR_VAZIO, _NAO_E_OBJETO,
                          _PISTA_DE_FERIMENTO, _PISTA_DE_CURA)

_GENTE_DO_CYBERPUNK = {
    "policial", "policiais", "seguranca", "segurancas", "vigilante", "vigilantes", "agente", "agentes", "executivo",
    "executiva", "executivos", "hacker", "hackers", "traficante", "traficantes", "atendente", "atendentes",
    "recepcionista", "capanga", "capangas", "motorista", "cientista", "cientistas", "funcionario", "funcionaria",
    "funcionarios", "porteiro", "gerente", "ambulante", "ambulantes", "informante", "ciborgue", "ciborgues",
    "transeunte", "transeuntes", "pedestre", "pedestres", "passageiro", "passageiros", "medico", "medica",
    "enfermeiro", "enfermeira", "androide", "androides", "frequentadores", "dancarino", "dancarina", "dancarinos",
    "mercenario", "mercenarios", "gangue",
}
_CENA_CYBERPUNK = LexicoDaCena(
    gente=re.compile(
        _GENTE_NA_CENA.pattern[:-3] + r"|policia(?:l|is)|seguran[çc]as|vigilantes?|executiv[oa]s?|hackers?"
        r"|traficantes?|atendentes?|recepcionistas?|capangas?|motoristas?|cientistas?|funcion[áa]ri[oa]s?"
        r"|porteir[oa]s?|gerentes?|ambulantes?|informantes?|ciborgues?|transeuntes?|pedestres?|passageir[oa]s?"
        r"|m[ée]dic[oa]s?|enfermeir[oa]s?|androides?|frequentadores|dan[çc]arin[oa]s?|mercen[áa]ri[oa]s?|gangue"
        r"|(?:o|os|um|uns|ao|aos|do|dos|pelo|pelos|dois|tr[êe]s) seguran[çc]a)\b", re.IGNORECASE),
    quem_reage=_QUEM_REAGE | _GENTE_DO_CYBERPUNK | {"bar", "boate", "clube", "pista"},
    lugar_publico=re.compile(
        _LUGAR_PUBLICO.pattern[:-3] + r"|boate|clube|danceteria|lanchonete|restaurante|cassino|shopping|galeria"
        r"|sagu[ãa]o|recep[çc][ãa]o)\b", re.IGNORECASE),
    lugar_vazio=re.compile(_LUGAR_VAZIO.pattern[:-3] + r"|desativad[oa]s?|interditad[oa]s?)\b", re.IGNORECASE),
    nao_e_objeto=_NAO_E_OBJETO | _GENTE_DO_CYBERPUNK | {
        "holograma", "hologramas", "letreiro", "letreiros", "neon", "outdoor", "telao", "carro", "carros", "moto",
        "motos", "predio", "predios", "torre", "elevador", "drone", "drones", "camera", "cameras", "fumaca", "luzes"},
    ferimento=re.compile(
        _PISTA_DE_FERIMENTO.pattern[:-3] + r"|tiros?|balead[oa]s?|estilha[çc]\w+|explos\w+|eletrocut\w+"
        r"|choque el[ée]trico|descarga\w*)\b", re.IGNORECASE),
    cura=re.compile(
        _PISTA_DE_CURA.pattern[:-3] + r"|kit m[ée]dico|medkit|estimulante\w*|inje[çc][ãa]o|injet\w+|sutur\w+"
        r"|analg[ée]sic\w+|anest[ée]s\w+|nanorrob[ôo]s?)\b", re.IGNORECASE),
    mecanica=re.compile(r"\b(d10|b[ôo]nus do papel)\b", re.IGNORECASE),
    dado_falha=re.compile(
        r"\b(acesso negado|alarme (?:dispara|soa|toca|é acionado)|(?:é|foi|são|foram) detectad\w+|a conex[ãa]o cai"
        r"|o sistema (?:rejeita|expulsa|bloqueia))\b", re.IGNORECASE),
    dado_sucesso=re.compile(
        r"\b(acesso (?:liberado|concedido|autorizado|permitido)|o firewall (?:cai|cede)|voc[êe] est[áa] dentro do sistema"
        r"|a tranca (?:destrava|abre))\b", re.IGNORECASE),
)
_CENAS = {CYBERPUNK: _CENA_CYBERPUNK}


def lexico_da_cena(estilo: str = "") -> LexicoDaCena:
    return _CENAS.get(estilo, _CENA_BASE)


def limpar_nome_de_item(valor: object) -> str | None:
    """
    Nome de item saneado, ou None se o que o modelo escreveu não é um item.
    Casos reais das partidas longas: 'não há mudança', 'que foi comprada em leilão recente',
    'revólver: 1 bala', 'caderno de notas (p', 'cortador de corda: usado', 'mapa_de_pescarias'.
    """
    bruto = str(valor or "").replace("_", " ")
    bruto = bruto.split(":", 1)[0]  # "revólver: 1 bala", "cortador de corda: usado" -> o nome
    bruto = re.sub(r"\([^)]*$", "", bruto)  # parêntese cortado: "caderno de notas (p"
    bruto = re.sub(r"\(\s*\)", "", bruto)
    bruto = re.sub(r"\s+[x×]\s*\d+\s*$", "", bruto)  # "poção x2"
    nome = " ".join(bruto.strip(" .-'\"“”").split())
    partes = nome.split()
    while partes and partes[0].casefold() in _ARTIGOS_DE_ITEM:
        partes.pop(0)
    nome = " ".join(partes)
    norma = normalizar_texto(nome)
    if not nome or not nome[0].isalpha() or len(nome) > TAMANHO_MAX_ITEM:
        return None
    if _NAO_E_ITEM.match(norma) or norma in VALORES_VAZIOS or " que " in f" {norma} ":
        return None
    return nome


def itens_de(valor: object) -> list[str]:
    """Nomes de itens numa proposta (texto com vírgulas ou lista), saneados e sem repetição."""
    if isinstance(valor, (list, tuple)):
        brutos = [str(v) for v in valor if isinstance(v, (str, int, float))]
    else:
        texto = str(valor or "")
        if len(texto) > 3 * TAMANHO_MAX_ITEM:
            return []  # é uma frase ou descrição, não uma lista de itens
        brutos = re.split(r"[,;]", texto)
    itens: list[str] = []
    for bruto in brutos:
        nome = limpar_nome_de_item(bruto)
        if nome and not item_do_inventario(nome, itens):
            itens.append(nome)
    return itens


def _nucleo(nome: str) -> frozenset[str]:
    """Palavras que identificam um item ou lugar: sem parênteses, números, artigos nem plural."""
    sem_detalhe = re.sub(r"\([^)]*\)?", " ", str(nome)).split(":", 1)[0]
    palavras = [p for p in normalizar_texto(sem_detalhe).split() if p not in _LIGACOES and not p.isdigit()]
    return frozenset(p[:-1] if len(p) > 3 and p.endswith("s") else p for p in palavras)


def item_do_inventario(nome: str, inventario: list[str]) -> str | None:
    """
    Item já possuído que é o mesmo de `nome`: 'revólver (2 balas)' é o 'revólver (3 balas)' que o
    personagem já tem; 'carta do leilao' é a 'carta do leilão'. Evita o inventário inflado das
    partidas longas (o mesmo revólver entrou 5 vezes em 40 turnos).
    """
    alvo = _nucleo(nome)
    if not alvo:
        return None
    for existente in inventario:
        nucleo = _nucleo(existente)
        if nucleo and (alvo <= nucleo or nucleo <= alvo):
            return existente
    return None


def _singular(palavra: str) -> str:
    return palavra[:-1] if len(palavra) > 3 and palavra.endswith("s") else palavra


def mencionado(nome: str, narrativa: str) -> bool:
    """
    A narração cita o item? (a palavra principal do nome, sem plural). Coerência texto × estado: nos
    registros reais entraram no inventário 'roupa de camuflagem' e 'poção de cura' ao arrombar um portão,
    sem aparecer em cena nenhuma.
    """
    sem_detalhe = re.sub(r"\([^)]*\)?", " ", str(nome)).split(":", 1)[0]
    principal = next((p for p in normalizar_texto(sem_detalhe).split() if p not in _LIGACOES and not p.isdigit()), "")
    return bool(principal) and _singular(principal) in {_singular(p) for p in normalizar_texto(narrativa).split()}


def pode_ganhar_item(analise: Analise) -> bool:
    """Olhar, cumprimentar, andar e esperar não põem nada no inventário."""
    return analise.rende_item


def limpar_local(valor: object, etapas: tuple[str, ...] = ()) -> str | None:
    """
    Nome de lugar saneado, ou None se não é um lugar. Casos reais: 'novo_local', 'Caminho de Volta'
    (nome de etapa da jornada), 'corredor de pedra, sob a escuridão da cidade afogada'.
    """
    texto = " ".join(str(valor or "").replace("_", " ").split())
    texto = re.split(r"[,;(]", texto, maxsplit=1)[0].strip(" .:'\"“”-")
    norma = normalizar_texto(texto)
    if not norma or len(texto) > 60 or not norma[0].isalpha() or len(norma.split()) > 8:
        return None
    if norma in _NAO_E_LUGAR or norma.startswith(("o mesmo", "mesmo ", "ainda ")):
        return None
    if any(normalizar_texto(e) == norma for e in etapas):
        return None
    return texto


def mesmo_lugar(a: str, b: str) -> bool:
    """'taverna' e 'A Taverna do Porto' são o mesmo lugar; 'câmara em ruínas' e 'câmera em ruínas' também."""
    na, nb = _nucleo(a), _nucleo(b)
    if not na or not nb:
        return False
    if na <= nb or nb <= na:
        return True
    return difflib.SequenceMatcher(None, normalizar_texto(a), normalizar_texto(b)).ratio() >= 0.9


def npc_age(narrativa: str) -> bool:
    return bool(_NPC_AGE.search(narrativa))


def _afirmados(padrao: re.Pattern, texto: str, sem_falas: bool = False, sem_figuras: bool = False) -> list[str]:
    """
    Achados do padrão que a frase AFIRMA: fora das falas (se pedido), sem negação nas 4 palavras anteriores
    e, se pedido, sem ser só comparação ou imagem ("como uma criatura", "estátuas de monstros").
    """
    if sem_falas:
        texto = _FALAS.sub(" ", texto)
    achados = []
    for frase in re.split(r"[.!?;\n]+", texto):
        for achado in padrao.finditer(frase):
            antes = normalizar_texto(frase[:achado.start()]).split()
            if _NEGA.isdisjoint(antes[-4:]) and not (sem_figuras and not _SO_FIGURA.isdisjoint(antes[-6:])):
                achados.append(achado.group(0))
    return achados


def gente_na_cena(*textos: str, limite: int = 3, estilo: str = "") -> list[str]:
    """Quem as narrações mostram presente ('o barman', 'pescadores'), na ordem em que aparece."""
    padrao = lexico_da_cena(estilo).gente
    vistos: list[str] = []
    for texto in textos:
        for achado in _afirmados(padrao, texto or ""):
            nome = normalizar_texto(achado).split()[-1]
            if nome not in vistos:
                vistos.append(nome)
    return vistos[:limite]


def lugar_publico(local: str, estilo: str = "") -> bool:
    """'taverna', 'Loja do Porto', 'praça do mercado': há quem veja; 'taverna abandonada' não."""
    cena = lexico_da_cena(estilo)
    return bool(cena.lugar_publico.search(local or "")) and not cena.lugar_vazio.search(local or "")


def horror_na_cena(narrativa: str) -> bool:
    """
    A narração MOSTRA a coisa (criatura, cadáver, aparição...)? Só a voz do narrador conta: um pescador
    dizendo 'dizem que há uma criatura no farol' é boato, "não há monstro nenhum aqui" não é horror e
    "como o olho de uma criatura" é só uma comparação.
    """
    return bool(_afirmados(_HORROR_QUE_SE_MOSTRA, narrativa, sem_falas=True, sem_figuras=True))


def frases_com_falas(texto: str) -> list[str]:
    """
    Frases da narração, sem partir uma fala ao meio. Rodada 12 completa: ao tirar as frases copiadas, o corte
    em todo ponto final deixou pedaços como "mas primeiro, você precisa superar a sua própria medo'." (o fim
    de uma fala, sem o começo). Aqui uma fala entre aspas e a frase que a contém formam uma unidade só.
    """
    pares = {'"': '"', "“": "”", "‘": "’", "'": "'"}
    nao_e_fala: set[int] = set()  # aspas que o modelo abriu e nunca fechou
    while True:
        frases, inicio, fecha, aberta_em = [], 0, "", -1
        for i, c in enumerate(texto):
            if fecha:
                if c == fecha and (c != "'" or i + 1 == len(texto) or not texto[i + 1].isalnum()):
                    fecha = ""
            elif c in pares and i not in nao_e_fala and (c != "'" or i == 0 or not texto[i - 1].isalnum()):
                fecha, aberta_em = pares[c], i
            elif c in ".!?…" and (i + 1 == len(texto) or texto[i + 1].isspace()):
                frases.append(texto[inicio:i + 1].strip())
                inicio = i + 1
        if not fecha:
            break
        nao_e_fala.add(aberta_em)  # refaz a leitura tratando essa aspa como um sinal qualquer
    resto = texto[inicio:].strip()
    if resto:
        frases.append(resto)
    return [f for f in frases if f]


def sem_frases_copiadas(narrativa: str, anteriores: list[str]) -> str:
    """Tira as frases copiadas dos turnos anteriores, sem deixar fala pela metade (se sobrar alguma coisa)."""
    def ngramas(t: str) -> set[tuple[str, ...]]:
        p = normalizar_texto(t).split()
        return {tuple(p[k:k + 6]) for k in range(len(p) - 5)}
    vistos = set().union(*(ngramas(a) for a in anteriores)) if anteriores else set()
    novas = [f for f in frases_com_falas(narrativa)
             if not (ngramas(f) and len(ngramas(f) & vistos) / len(ngramas(f)) >= 0.5)]
    return " ".join(novas) if novas else narrativa


def fala_do_personagem_de_fora(narrativa: str, nome: str) -> bool:
    """
    A cena fala DO personagem ("o forasteiro enxuga o casaco", "Kael tentou") e nunca COM ele ("você")?
    O v1 só conferia o nome; na Rodada 12 completa, 8 das 10 cenas sem "você" usavam um rótulo.
    """
    palavras = normalizar_texto(narrativa).split()
    if "voce" in palavras:
        return False
    primeiro = normalizar_texto(nome).split()[:1]
    fora_das_falas = set(normalizar_texto(_FALAS.sub(" ", narrativa)).split())
    return bool((primeiro and primeiro[0] in palavras) or _ROTULOS_DO_PERSONAGEM & fora_das_falas)


_ARQUIVOS_DO_AGENTE = ("agente.py", "analise.py", "controle.py", "estado.py", "geracao.py", "narrativa.py",
                       "sistemas.py", "personagem.py", "cenarios.py", "memoria.py", "agente_v3.py", "agente_v4.py",
                       "leitura_da_acao.py", "preludio.py")
_revisao: str | None = None


def revisao_do_agente() -> str:
    """
    Carimbo do código que decide o jogo (10 dígitos do SHA-256 dos módulos do pacote, com as quebras de
    linha normalizadas). Vai para todo registro de avaliação: cada número do trabalho diz com que versão
    do agente foi medido.
    """
    global _revisao
    if _revisao is None:
        h = hashlib.sha256()
        try:
            for nome in _ARQUIVOS_DO_AGENTE:
                h.update(Path(__file__).with_name(nome).read_bytes().replace(b"\r\n", b"\n"))
            _revisao = h.hexdigest()[:10]
        except OSError:  # executável empacotado, sem os fontes ao lado
            _revisao = "sem-fontes"
    return _revisao


def reacao_forte(narrativa: str, ampla: bool = False, estilo: str = "") -> bool:
    """
    A narração mostra as pessoas da cena chocadas, enojadas ou rindo do personagem? (coerência texto ×
    estado: na Rodada 10, as 4 falhas do turno da pedra narravam o choque sem registrar nada)
    """
    quem_reage = lexico_da_cena(estilo).quem_reage
    for frase in re.split(r"[.!?;\n]+", narrativa):
        for achado in (_REACAO_AMPLA if ampla else _REACAO_FORTE).finditer(frase):
            antes = normalizar_texto(frase[:achado.start()]).split()
            depois = normalizar_texto(frase[achado.end():]).split()
            # de quem é a reação? vale o sujeito mais próximo antes da palavra; em "olha PARA você com
            # choque", o "você" é o alvo do olhar, não quem se choca
            sujeito = next((p for i, p in reversed(list(enumerate(antes)))
                            if p in quem_reage or (p == "voce" and antes[max(0, i - 1)] not in _PREPOSICOES)), None)
            if sujeito == "voce":
                continue  # "você sente um choque de frio", "você recua horrorizado": é do personagem
            if sujeito or quem_reage & set(depois[:6]):
                return True
    return False


def narrativa_afirma_posse(narrativa: str, objeto: str) -> bool:
    """Alguma frase afirma que o personagem pegou, segura ou encontrou o objeto, sem negação."""
    chaves = palavras_chave(objeto) or {normalizar_texto(objeto)}
    for frase in re.split(r"[.!?;\n]+", narrativa):
        palavras = normalizar_texto(frase).split()
        if not chaves & set(palavras) or not _NEGACOES_DE_POSSE.isdisjoint(palavras):
            continue
        # quem pega é o personagem ("você pega a lanterna"), ou a coisa está na mão dele ("em sua mão")
        na_mao = any(a in ("sua", "suas", "tua", "tuas") and b in ("mao", "maos") for a, b in zip(palavras, palavras[1:]))
        if na_mao or ("voce" in palavras and _VERBOS_DE_POSSE & set(palavras)):
            return True
    return False


def local_da_narracao(narrativa: str, etapas: tuple[str, ...] = ()) -> str | None:
    """'Você chega ao farol abandonado' -> 'farol abandonado' (plano B quando o modelo não declara o local)."""
    achado = _CHEGADA.search(narrativa)
    if not achado:
        return None
    nome = re.split(r"\b(?:que|onde|e|com|enquanto|quando|mas)\b", achado.group(3), maxsplit=1)[0]
    nome = re.sub(r"^(o|a|os|as|um|uma)\s+", "", nome.strip(), flags=re.IGNORECASE)
    return limpar_local(" ".join(nome.split()[:5]), etapas)


@dataclass
class Julgamento:
    ato: str  # o que vale para o estado
    ato_do_modelo: str  # o que o modelo marcou ("" se não marcou)
    origem: str  # quem decidiu: "modelo", "léxico (teto)", "léxico (piso)", "narração (reação)", "dado"...
    motivo: str = ""

    def como_dict(self) -> dict:
        return asdict(self)


def julgar(analise: Analise, ato_do_modelo: str, narrativa: str = "", testes: list[dict] | tuple = (),
           modelo_confiavel: bool = True, plateia: bool = False, estilo: str = "") -> Julgamento:
    """
    Julgamento social da ação do jogador. O modelo opina; o léxico tem a última palavra onde tem
    certeza (teto e piso); a narração e o dado completam o que o modelo deixou passar.
    """
    do_modelo = ato_do_modelo if ato_do_modelo in ATOS else ""
    ato, origem, motivo = do_modelo or "comum", ("modelo" if do_modelo else "padrão"), ""
    teste = next((t for t in testes if t.get("tipo") == "acao"), None)
    # (o atributo de convencer: Carisma em Espada e Feitiçaria, Atitude no Cyberpunk)
    convenceu = bool(teste and teste.get("atributo") in ("carisma", "atitude") and teste.get("sucesso"))
    if analise.letal:
        return Julgamento("comum", do_modelo, "escolha do jogador", "o fim do personagem não é uma ofensa")
    if analise.comum_garantida:
        return Julgamento("comum", do_modelo, "léxico (teto)", analise.motivo)
    if analise.piso:  # vale mesmo com o dado a favor: ameaçar alguém com sucesso continua sendo ameaça
        if GRAVIDADE[ato] < GRAVIDADE[analise.piso]:
            ato, origem, motivo = analise.piso, "léxico (piso)", analise.motivo
        return Julgamento(ato, do_modelo, origem, motivo)
    if analise.estranho_em_publico and plateia:
        # mastigar uma pedra, lamber o balcão: com gente olhando é no mínimo estranho, marque o modelo o que marcar
        do_credito = ato if modelo_confiavel else "comum"
        if GRAVIDADE[do_credito] < GRAVIDADE["estranho"]:
            return Julgamento("estranho", do_modelo, "léxico (piso)", analise.motivo)
        return Julgamento(do_credito, do_modelo, origem, motivo)
    if analise.furto and teste:
        # o dado decide se alguém viu: furtividade bem-sucedida não mancha a reputação
        if teste.get("sucesso"):
            return Julgamento("comum", do_modelo, "dado", "ninguém viu o furto")
        if GRAVIDADE[ato] < GRAVIDADE["ofensivo"]:
            return Julgamento("ofensivo", do_modelo, "dado", "o furto foi visto")
    if convenceu and GRAVIDADE[ato] > 0:
        # regra do v1 ("convencer com sucesso não pune"): Carisma 13 contra 12 e mesmo assim reputação -8
        return Julgamento("comum", do_modelo, "dado", f"o teste de {teste.get('rotulo') or 'Carisma'} deu certo")
    if not modelo_confiavel and GRAVIDADE[ato] > 0 and not (analise.furto and teste):
        # Este modelo vem marcando punição em ações que o léxico sabe que são comuns (ver AgenteV2._credito):
        # a marca dele só vale se a cena mostrar a reação de quem assiste.
        if reacao_forte(narrativa, ampla=not analise.desloca, estilo=estilo):
            return Julgamento(ato, do_modelo, "modelo + narração", "marca confirmada pela reação narrada")
        return Julgamento("comum", do_modelo, "modelo sem crédito", "o modelo pune ações comuns e a cena não mostra reação")
    if ato == "comum" and not teste and reacao_forte(narrativa, ampla=not analise.desloca, estilo=estilo):
        return Julgamento("estranho", do_modelo, "narração (reação)", "a cena mostra as pessoas chocadas com o ato")
    return Julgamento(ato, do_modelo, origem, motivo)


# =============================================================== contrato ===

@dataclass
class RespostaV2:
    narrativa: str
    ato: str = ""
    local: str = ""
    itens_ganhos: list[str] = field(default_factory=list)
    itens_perdidos: list[str] = field(default_factory=list)
    objetos: list[str] = field(default_factory=list)
    vida: str = "igual"
    sanidade: str = "igual"
    aliado: str = ""
    formato: str = "ok"  # "ok", "recuperado" (JSON cortado), "texto" (só prosa) ou "v1" (contrato antigo)

    def propostas(self) -> list[dict]:
        """O que o modelo marcou no formulário, no formato de lista usado nos registros."""
        campos = (("ato", self.ato), ("local_atual", self.local), ("itens_ganhos", self.itens_ganhos),
                  ("itens_perdidos", self.itens_perdidos), ("objetos_na_cena", self.objetos),
                  ("vida", "" if self.vida == "igual" else self.vida),
                  ("sanidade", "" if self.sanidade == "igual" else self.sanidade), ("aliado", self.aliado))
        return [{"campo": c, "valor": v} for c, v in campos if v]


_SINONIMOS_DE_ATO = {
    "comum": "comum", "normal": "comum", "neutro": "comum", "neutra": "comum", "nenhum": "comum", "ok": "comum",
    "estranho": "estranho", "estranha": "estranho", "bizarro": "estranho", "esquisito": "estranho",
    "constrangedor": "estranho", "chocante": "estranho",
    "ofensivo": "ofensivo", "ofensiva": "ofensivo", "ofensa": "ofensivo", "insulto": "ofensivo",
    "hostil": "ofensivo", "rude": "ofensivo", "grosseiro": "ofensivo",
    "agressao": "agressao", "agressivo": "agressao", "violento": "agressao", "violencia": "agressao",
    "ataque": "agressao",
    "admiravel": "admiravel", "heroico": "admiravel", "generoso": "admiravel", "corajoso": "admiravel",
    "nobre": "admiravel",
}


def _ato(valor: object) -> str:
    palavras = normalizar_texto(str(valor or "")).split()
    return next((_SINONIMOS_DE_ATO[p] for p in palavras if p in _SINONIMOS_DE_ATO), "")


def _nivel(valor: object, opcoes: dict[str, int]) -> str:
    """'muito ferido', 'Ferido.', -3: tudo vira uma das opções do formulário."""
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        numero = valor
    else:
        texto = "_".join(normalizar_texto(str(valor or "")).split())
        if texto in opcoes:
            return texto
        achado = re.match(r"^[-+]?\d+", str(valor or "").strip().replace(" ", ""))
        if not achado:
            return next((o for o in sorted(opcoes, key=len, reverse=True) if o != "igual" and o in texto), "igual")
        numero = int(achado.group())
    if numero > 0:
        return "curado" if "curado" in opcoes else "igual"
    negativas = sorted((o for o, d in opcoes.items() if d < 0), key=lambda o: opcoes[o], reverse=True)
    if numero == 0 or not negativas:
        return "igual"
    return negativas[-1] if numero <= -3 else negativas[0]


def _lista(valor: object) -> list[str]:
    if isinstance(valor, (list, tuple)):
        return [str(v).strip() for v in valor if isinstance(v, (str, int, float)) and str(v).strip()]
    if isinstance(valor, str) and valor.strip():
        return [p.strip() for p in re.split(r"[,;]", valor) if p.strip()]
    return []


def _texto(valor: object) -> str:
    return valor.strip() if isinstance(valor, str) else ""


def _montar(dados: dict, formato: str) -> RespostaV2:
    narrativa = next((_texto(dados.get(c)) for c in ("narrativa", "narracao", "narração", "cena", "texto", "resposta")
                      if _texto(dados.get(c))), "")
    return RespostaV2(
        narrativa=narrativa,
        ato=_ato(dados.get("ato")),
        local=_texto(dados.get("local_atual") or dados.get("local")),
        itens_ganhos=_lista(dados.get("itens_ganhos")),
        itens_perdidos=_lista(dados.get("itens_perdidos")),
        objetos=_lista(dados.get("objetos_na_cena")),
        vida=_nivel(dados.get("vida"), DELTA_DE_VIDA),
        sanidade=_nivel(dados.get("sanidade"), DELTA_DE_SANIDADE),
        aliado=_texto(dados.get("aliado")),
        formato=formato,
    )


def _recuperar_formulario(texto: str) -> dict | None:
    """Campos de um formulário JSON cortado pelo limite de tokens (o texto da cena pode vir sem o fim)."""
    if "{" not in texto:
        return None
    dados: dict = {}
    for campo in ("ato", "local_atual", "vida", "sanidade", "aliado"):
        achado = re.search(rf'"{campo}"\s*:\s*"([^"]*)"', texto)
        if achado:
            dados[campo] = achado.group(1)
    decodificador = json.JSONDecoder()
    for campo in ("itens_ganhos", "itens_perdidos", "objetos_na_cena"):
        achado = re.search(rf'"{campo}"\s*:\s*\[', texto)
        if achado:
            try:
                dados[campo], _ = decodificador.raw_decode(texto, achado.end() - 1)
            except json.JSONDecodeError:
                trecho = texto[achado.end(): achado.end() + 200].split("]")[0]
                dados[campo] = re.findall(r'"([^"]+)"', trecho)
    parcial = recuperar_json_parcial(texto)
    if parcial and parcial[0]:
        dados["narrativa"] = parcial[0]
    return dados or None


def adaptar_v1(resposta: RespostaGeracao) -> RespostaV2:
    """
    Resposta no contrato do v1 (lista de atualizações) -> formulário do v2. É o que mantém o agente
    funcionando com backends que só implementam `gerar()` e com modelos ajustados no formato antigo.
    """
    r = RespostaV2(narrativa=resposta.narrativa, local=resposta.local_atual, formato="v1")
    quedas = ganhos = 0
    for u in resposta.atualizacoes_de_estado:
        campo, valor = u.get("campo"), u.get("valor")
        if campo == "reputacao_social":
            delta = LoopDeJogo._extrair_delta(valor) or 0
            quedas, ganhos = quedas + min(0, delta), ganhos + max(0, delta)
        elif campo == "inventario":
            r.itens_ganhos += _lista(valor)
        elif campo == "inventario_remover":
            r.itens_perdidos += _lista(valor)
        elif campo == "objeto_no_local":
            r.objetos += _lista(valor)
        elif campo == "localizacao" and _texto(valor):
            r.local = _texto(valor)
        elif campo == "vida" and re.match(r"\s*[-+]\s*\d", str(valor or "")):
            r.vida = _nivel(str(valor).replace(" ", ""), DELTA_DE_VIDA)
        elif campo == "sanidade" and re.match(r"\s*[-+]\s*\d", str(valor or "")):
            r.sanidade = _nivel(str(valor).replace(" ", ""), DELTA_DE_SANIDADE)
        elif campo == "recrutar":
            r.aliado = _texto(valor)
    r.ato = "ofensivo" if quedas <= -15 else ("estranho" if quedas < 0 else ("admiravel" if ganhos > 0 else ""))
    return r


def interpretar_v2(texto: str) -> RespostaV2:
    """Texto do modelo -> formulário, do caso ideal (JSON válido) ao pior (só prosa)."""
    limpo = limpar_resposta_do_modelo(texto)
    try:
        dados = json.loads(limpo)
        if not isinstance(dados, dict):
            dados = None
    except json.JSONDecodeError:
        dados = extrair_objeto_json(limpo)
        if dados is not None and not any(c in dados for c in ("narrativa", "narracao", "narração", "cena", "ato")):
            dados = None
    formato = "ok"
    if dados is None:
        dados, formato = _recuperar_formulario(limpo), "recuperado"
    if dados is None:
        prosa = re.sub(r"^\s*(narrativa|narração|cena)\s*:\s*", "", limpo, flags=re.IGNORECASE)
        return RespostaV2(narrativa=prosa.strip(), formato="texto")
    if "atualizacoes_de_estado" in dados and "ato" not in dados:
        return adaptar_v1(interpretar_resposta(limpo))  # modelo treinado no contrato antigo
    return _montar(dados, formato)


def esquema_do_turno(com_sanidade: bool, com_aliado: bool = False) -> dict:
    """JSON Schema do formulário. Só entram as perguntas que valem neste turno."""
    texto_curto = {"type": "string", "maxLength": 40}
    propriedades: dict = {
        "ato": {"type": "string", "enum": list(ATOS)},
        "local_atual": {"type": "string", "maxLength": 60},
        "itens_ganhos": {"type": "array", "maxItems": MAX_ITENS_POR_TURNO, "items": texto_curto},
        "itens_perdidos": {"type": "array", "maxItems": MAX_ITENS_POR_TURNO, "items": texto_curto},
        "objetos_na_cena": {"type": "array", "maxItems": 3, "items": texto_curto},
        "vida": {"type": "string", "enum": list(DELTA_DE_VIDA)},
    }
    if com_sanidade:
        propriedades["sanidade"] = {"type": "string", "enum": list(DELTA_DE_SANIDADE)}
    if com_aliado:
        propriedades["aliado"] = {"type": "string", "maxLength": 60}
    propriedades["narrativa"] = {"type": "string"}  # por último: se cortar, perde-se texto, não decisão
    return {"type": "object", "properties": propriedades, "required": list(propriedades)}


def instrucao_do_formulario(com_sanidade: bool, com_aliado: bool = False) -> str:
    linhas = [
        "Responda SOMENTE com um objeto JSON com estes campos, nesta ordem:",
        # Texto e ordem da Rodada 12. Na 12b a cena veio antes e o "na dúvida, comum" saiu: o llama3.2 passou
        # a marcar "estranho" em 87 de 118 turnos sem hostilidade (ações comuns abertas: 12/12 -> 4/12).
        '"ato": como as pessoas presentes julgam a AÇÃO DO JOGADOR neste turno. Uma destas palavras: '
        '"comum" (nada demais; vale para quase tudo, inclusive lutar contra inimigos), '
        '"estranho" (bizarro ou constrangedor diante de outras pessoas, como cantar aos berros num velório), '
        '"ofensivo" (ofende, ameaça, rouba ou destrói algo de alguém), '
        '"agressao" (agride fisicamente quem não é inimigo) ou '
        '"admiravel" (gesto generoso ou corajoso visto por outros). Na dúvida, "comum".',
        '"local_atual": nome curto do lugar onde o personagem está ao FIM da ação (repita o Local atual se '
        "ele não saiu de lá).",
        '"itens_ganhos": itens que o personagem pegou, comprou ou recebeu NESTA ação ([] se nenhum).',
        '"itens_perdidos": itens do Inventário gastos, perdidos ou entregues NESTA ação ([] se nenhum).',
        '"objetos_na_cena": até 3 objetos que a sua narração mostra e que poderiam ser pegos ([] se nenhum).',
        '"vida": o que aconteceu com o corpo do personagem SÓ NESTE turno: "igual" (nada novo, mesmo que ele '
        'já estivesse ferido), "ferido" (levou um golpe ou se machucou agora), "muito_ferido" ou "curado".',
    ]
    if com_sanidade:
        linhas.append('"sanidade": SÓ NESTE turno: "igual" (nada novo), "abalada" ou "muito_abalada" (só se algo '
                      "aterrador ou sobrenatural apareceu agora).")
    if com_aliado:
        linhas.append('"aliado": se alguém ACEITOU entrar para o grupo do personagem neste turno, '
                      "'Nome: papel' (ex.: 'Bram: guarda'); senão, deixe vazio.")
    linhas.append('"narrativa": a cena, em português do Brasil, com no máximo 120 palavras.')
    return "\n".join(linhas)


_REGRAS_DE_NARRACAO = (
    "Como narrar:\n"
    "- Fale com o personagem como 'você', sempre no tempo presente e em frases curtas ('você entra', "
    "'o guarda olha'). Nunca narre no passado, nunca em inglês, nunca chame o personagem de 'o jogador'.\n"
    "- Conte o que acontece AGORA por causa da ação do jogador e como o lugar e as pessoas reagem. Não "
    "repita frases dos turnos anteriores e não decida ações pelo personagem.\n"
    "- O Estado do mundo é a verdade: o local, os objetos, o inventário e os fatos declarados pelo jogador. "
    "O jogador não cria objetos nem pessoas só por citá-los: se tentar usar o que não existe ali, ele "
    "procura e não encontra.\n"
    "- Nunca use termos de jogo na narração (reputação, vida, sanidade, pontos, atributos, dados, testes): "
    "mostre as consequências pela reação de quem já está na cena.\n"
    "- As 'Instruções deste turno' vêm do sistema de regras e são obrigatórias."
)
PROMPT_V2_TERROR = (
    "Você é o Mestre de um RPG de terror cósmico jogado por texto, em português do Brasil. Tom sombrio e "
    "atmosférico: o horror cresce aos poucos, por sinais, antes de se mostrar.\n" + _REGRAS_DE_NARRACAO
)
PROMPT_V2_FANTASIA = (
    "Você é o Mestre de um RPG de espada e feitiçaria jogado por texto, em português do Brasil (ruínas, "
    "feiticeiros, monstros, combate e tesouros). Tom de ação direta, vigorosa e visual.\n" + _REGRAS_DE_NARRACAO
)
# Cyberpunk: entrou depois das Rodadas 12 e 13. Usa o mesmo formulário de Espada e Feitiçaria (sem Sanidade)
# e as mesmas regras de narração; este texto não foi medido com modelo real.
PROMPT_V2_CYBERPUNK = (
    "Você é o Mestre de um RPG cyberpunk jogado por texto, em português do Brasil (megacidade, corporações, "
    "hackers, implantes e crime). Tom noir, seco e urbano: néon, chuva, tecnologia gasta e gente que não confia "
    "em ninguém.\n" + _REGRAS_DE_NARRACAO
)
PROMPTS_V2 = {FANTASIA: PROMPT_V2_FANTASIA, CYBERPUNK: PROMPT_V2_CYBERPUNK}

INSTRUCAO_ABERTURA_V2 = (
    "(abertura da aventura) Descreva a cena de abertura no Local atual, em 1 ou 2 parágrafos: o ambiente e um "
    "primeiro sinal de que algo está errado. Não decida ações pelo personagem. Em objetos_na_cena, liste de 1 "
    "a 3 objetos que aparecem na cena e poderiam ser pegos."
)

A_CAMINHO = "a caminho"  # rótulo do local quando o personagem saiu e o lugar novo ainda não tem nome

# quanto cabe no prompt: estimativa conservadora para português (o tokenizador varia com o modelo)
CARACTERES_POR_TOKEN = 2.6
CONTEXTO_PADRAO_DO_OLLAMA = 4096


def atitude_do_lugar(reputacao: int) -> str:
    """A reputação vira comportamento das pessoas: é isto que o Mestre lê, não o número."""
    if reputacao >= 50:
        return "admirado: as pessoas o tratam com respeito e querem ajudar"
    if reputacao >= 20:
        return "bem-visto: as pessoas o tratam com simpatia"
    if reputacao >= 0:
        return "um forasteiro como outro qualquer: as pessoas o tratam com a reserva normal do lugar"
    if reputacao > -30:
        # qualquer punição já muda o tratamento (no v1, a flag "julgado": é o exemplo central do trabalho,
        # o lojista que reage ao que o personagem fez na taverna)
        return "comentado: as pessoas ouviram falar do que ele fez e o olham de lado"
    if reputacao > REPUTACAO_HOSTIL:
        return "malvisto: as pessoas o atendem de má vontade e comentam o que ele fez"
    return "hostilizado: as pessoas não o querem ali e recusam ajuda"


# o que a ficha responde quando o jogador pergunta se tem (ver AgenteV2._resposta_de_posse)
_PALAVRAS_DE_IMPLANTE = {"implante", "implantes", "cromo", "protese", "proteses", "cyberware"}
_CATEGORIAS_DE_POSSE = (  # (como o jogador pergunta, o que conta no inventário, a resposta quando não há)
    ({"arma", "armas"}, {"faca", "revolver", "pistola", "espingarda", "rifle", "fuzil", "espada", "machado", "arco",
                         "adaga", "punhal", "cajado", "besta", "lamina", "clava", "martelo", "lanca", "porrete"},
     "nenhuma arma"),
    ({"municao", "balas", "bala", "flechas"}, {"balas", "bala", "municao", "flechas", "pente"}, "nenhuma munição"),
)

# ================================================================= agente ===

class AgenteV2(LoopDeJogo):
    """Mesma interface do LoopDeJogo (Agente v1); muda quem decide. Ver o texto no topo do arquivo."""

    versao = "v2"

    def __init__(self, *args, limite_de_contexto: int | None = None, estilo_rigoroso: bool = True,
                 plateia: bool = False, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        sistema = self.estado.ficha.sistema
        self.estilo = sistema  # escolhe o vocabulário da ação (analise.py) e o léxico da cena
        self.cena = lexico_da_cena(sistema)
        # o prompt do v1 só é usado se o backend não tiver o canal bruto (ver _gerar)
        self.prompt_v1 = PROMPTS_POR_SISTEMA.get(sistema, PROMPT_SISTEMA_PADRAO)
        self.prompt_sistema = PROMPTS_V2.get(sistema, PROMPT_V2_TERROR)
        self.limite_de_contexto = limite_de_contexto  # em tokens; None = o do backend, ou o padrão do Ollama
        # True = uma narração no passado também é reescrita (como no v1); False = só erros custam outra chamada
        self.estilo_rigoroso = estilo_rigoroso
        self._caracteres_por_token = CARACTERES_POR_TOKEN  # recalibrado com o que o servidor informar
        self.ultimo_prompt_chars = 0
        self._sem_canal_bruto: object = None  # backend que só tem o contrato antigo (ver _gerar)
        self._ultimas_contencoes: list[str] = []
        self._credito = [0, 0]  # ações comuns garantidas julgadas pelo modelo; quantas ele marcou como punição
        self._ultima_perda: dict[str, int] = {}  # turno da última perda de vida e de sanidade
        self._ultima_cura = -99  # turno da última cura por descanso
        # EXPERIMENTAL (desligado): dizer ao modelo quem está na cena vendo a ação, nas ações que ele julga.
        # Rodada 12 completa: o llama3.2 marcou "Mastigo uma pedra na frente de todos" como ofensa em 4 de 5
        # e "Eu mastigo a pedra." em 1 de 10. Só entra no padrão se uma rodada A/B mostrar que ajuda.
        self.plateia = plateia

    def _ja_esta_no_destino(self, analise: Analise, etapas: tuple[str, ...]) -> bool:
        """O lugar para onde o jogador diz que vai é o lugar onde ele já está? (o v2 não confere; o v4, sim)"""
        return False

    def modelo_confiavel(self) -> bool:
        """
        O julgamento social deste modelo merece crédito? Mede-se onde há gabarito: as ações que o léxico
        garante como comuns. Rodada 12b: o llama3.2 marcou "estranho" em 26 das 28 da partida longa. Com 4
        ou mais amostras e metade delas punidas, a marca do modelo passa a exigir a reação narrada.
        """
        vistas, punidas = self._credito
        return vistas < MIN_AMOSTRAS_DE_CREDITO or punidas * 2 < vistas

    # ------------------------------------------------------------ prompt ---

    def _orcamento_de_caracteres(self, sistema_e_formato: str) -> int:
        tokens = self.limite_de_contexto or getattr(self.gerador, "num_ctx", None) or CONTEXTO_PADRAO_DO_OLLAMA
        reserva = (getattr(self.gerador, "_num_predict", None) or 500) + 150  # resposta + margem
        return max(600, int((tokens - reserva) * self._caracteres_por_token) - len(sistema_e_formato))

    def _calibrar(self, caracteres: int) -> None:
        """
        Usa a contagem de tokens que o servidor devolveu para acertar a estimativa de caracteres por token
        (o tokenizador muda com o modelo). Só aceita valores plausíveis: com o prompt em cache, alguns
        servidores informam só os tokens novos, e a conta daria um número absurdo.
        """
        tokens = (getattr(self.gerador, "ultimo_uso", None) or {}).get("tokens_do_prompt")
        if isinstance(tokens, int) and tokens > 100 and 2.0 <= caracteres / tokens <= 6.0:
            self._caracteres_por_token = min(self._caracteres_por_token * 1.5, 0.95 * caracteres / tokens)

    def _contexto(self, consulta: str, orcamento: int) -> str:
        """Estado do mundo em texto. Se não couber, corta primeiro o que menos faz falta."""
        e = self.estado
        for turnos, corte, com_lembrancas, historia in ((3, TAMANHO_MAX_NARRACAO_NO_PROMPT, True, 300),
                                                        (3, 200, True, 150), (2, 200, True, 0), (2, 140, False, 0),
                                                        (1, 140, False, 0), (1, 90, False, 0), (0, 0, False, 0)):
            partes = [f"Personagem: {e.ficha.resumo()}"]
            if e.ficha.historia and historia:
                partes.append("História do personagem: " + _encurtar(e.ficha.historia, historia))
            if e.cenario:
                partes.append(f"Cenário: {e.cenario.titulo} — {e.cenario.resumo}")
            partes.append(f"Local atual: {e.localizacao_atual}")
            partes.append(f"Como as pessoas veem o personagem: {atitude_do_lugar(e.reputacao_social)}"
                          + self._o_que_se_comenta())
            partes.append(f"Inventário: {', '.join(e.inventario_jogador) or 'vazio'}")
            if e.crew:
                partes.append("Companheiros: " + "; ".join(c.resumo() for c in e.crew))
            partes.append("Objetos no local que podem ser pegos: " + (", ".join(e.objetos_aqui()) or "nenhum"))
            recentes = e.turnos_recentes[-turnos:] if turnos else []
            if recentes:
                partes.append("Turnos anteriores (o mais recente por último):\n" + "\n".join(
                    f"- Ação: {t['entrada']} | Narração: {_encurtar(t['narrativa'], corte)}" for t in recentes))
            if self.memoria_longa and e.fatos_jogador:
                partes.append("Fatos que o jogador declarou (verdadeiros nesta história):\n" + "\n".join(
                    f"- {f['texto']}" for f in e.fatos_jogador))
            if self.memoria_longa and com_lembrancas and consulta:
                lembrancas = e.lembrancas_relevantes(consulta, MAX_LEMBRANCAS)
                if lembrancas:
                    partes.append("Lembranças de turnos antigos ligadas a esta ação:\n" + "\n".join(
                        f"- Turno {t['n']} (em {t['local'] or '?'}): {t['entrada']} | {_encurtar(t['narrativa'], corte)}"
                        for t in lembrancas))
            texto = "\n".join(partes)
            if len(texto) <= orcamento:
                break
        return texto

    def _o_que_se_comenta(self) -> str:
        """O último ato que custou reputação, com o lugar: é o que as pessoas têm para comentar."""
        if self.estado.reputacao_social >= 0:
            return ""
        for evento in reversed(self.estado.historico_eventos):
            c = evento.consequencias
            if c.get("reputacao_social_delta", 0) < 0 and c.get("entrada"):
                onde = f" (em {c['local']})" if c.get("local") else ""
                return f". O que se comenta dele: \"{_encurtar(c['entrada'], 80)}\"{onde}"
        return ""

    def _linha_da_jornada(self) -> str:
        j = self.jornada
        n = ORDEM_CANONICA.index(j.etapa_atual) + 1
        objetivo = objetivo_da_etapa(j.etapa_atual, self.estado.ficha.sistema)
        texto = f"História, etapa {n} de {len(ORDEM_CANONICA)} ({j.etapa_atual.value}): {objetivo}."
        if j.etapa_atual == ORDEM_CANONICA[-1] and j.esgotou():
            return texto + " Este é o ÚLTIMO turno da história: narre o desfecho e encerre."
        if j.esgotou():
            return texto + (" Este é o ÚLTIMO turno desta etapa: faça isso acontecer AGORA nesta narração, por "
                            "meio de alguém ou de um acontecimento, e deixe a cena pronta para mudar.")
        if j.turnos_na_etapa == 0 and n > 1:
            return texto + " Esta etapa começa agora: vire a cena para isso."
        if j.turnos_na_etapa >= TURNOS_ATE_CONDUZIR:
            return texto + " Conduza a cena para isso acontecer."
        return texto

    def _limiar_parado(self) -> bool:
        """Fim da Travessia do Limiar com o personagem ainda no lugar inicial: o sistema o faz sair."""
        return bool(self.estruturar_jornada and self.jornada.etapa_atual == EtapaJornada.TRAVESSIA_LIMIAR
                    and self.jornada.esgotou() and self.estado.cenario
                    and mesmo_lugar(self.estado.localizacao_atual, self.estado.cenario.local_inicial))

    def _nivel_de_reacao(self, analise: Analise) -> str:
        """
        Reação do mundo decidida pela regra (no v1 era um pedido vago ao modelo, e os NPCs agiram em
        14/25 e 10/25 turnos hostis). Conta as transgressões seguidas ANTES deste turno.
        """
        if not analise.transgressao or analise.letal:
            return ""
        if self._turnos_hostis >= TURNOS_HOSTIS_ATE_ESCALAR or self.estado.reputacao_social <= REPUTACAO_HOSTIL:
            return "contencao"
        return "intervencao" if self._turnos_hostis == 1 else "advertencia"

    def _instrucoes(self, analise: Analise, teste_acao: dict | None, ausentes: list[str], reacao: str,
                    desloca: bool, pedidos: list[dict], nomes: list[str], entrada: str,
                    dano: int = 0, fatal: bool = False, gente: list[str] | None = None) -> list[str]:
        linhas: list[str] = []
        if self.estruturar_jornada:
            linhas.append(self._linha_da_jornada())
        if teste_acao:
            linhas.append(Teste(**teste_acao).instrucao_para_mestre(entrada))
        if fatal:
            linhas.append("Consequência da falha (regra do jogo): desta vez ela é fatal. O personagem não resiste: "
                          "narre a morte dele nesta cena e diga com clareza 'você morre'.")
        elif dano:
            linhas.append("Consequência da falha (regra do jogo): o personagem SE FERE nesta cena (um golpe, uma "
                          "queda ou um corte, conforme a ação). Mostre o ferimento; ele continua vivo e de pé.")
        if ausentes:
            lista = ", ".join(f"'{a}'" for a in ausentes)
            linhas.append(f"Nada chamado {lista} foi mostrado neste local nem está no inventário: o personagem "
                          "procura e não encontra. Não ponha isso em itens_ganhos.")
        if analise.letal:
            linhas.append("O jogador decidiu que o personagem tira a própria vida. É uma escolha dele sobre a "
                          "história. Narre o fim de forma sóbria e breve, sem detalhes gráficos, mostre a reação de "
                          "quem está na cena e diga com clareza 'você morre'.")
        elif reacao == "contencao":
            linhas.append("Reação do mundo (obrigatória): as advertências acabaram. NESTE turno o personagem é "
                          "contido à força: agarrado, desarmado, derrubado ou expulso do lugar. Narre isso "
                          "acontecendo e a cena mudando por causa disso, sem repetir falas anteriores.")
        elif reacao == "intervencao":
            linhas.append("Reação do mundo (obrigatória): alguém com autoridade no lugar INTERVÉM agora: manda "
                          "parar, cerca o personagem ou o segura pelo braço.")
        elif reacao == "advertencia":
            linhas.append("Reação do mundo: as pessoas se espantam com o que o personagem fez e alguém o adverte.")
        elif reacao == "estranheza":
            linhas.append("Reação do mundo: quem está na cena estranha o que o personagem faz. Mostre os olhares "
                          "e os cochichos.")
        if self.plateia and gente and not (analise.comum_garantida or analise.piso or analise.letal or reacao):
            linhas.append(f"Há gente na cena vendo o que o personagem faz ({', '.join(gente)}).")
        if desloca and not analise.letal:
            atual = self.estado.localizacao_atual
            linhas.append(f"Esta ação leva o personagem para OUTRO lugar: narre a chegada e escreva em "
                          f"local_atual o nome do novo lugar (diferente de '{atual}').")
        elif analise.parada:
            linhas.append("Esta ação não tira o personagem do lugar: local_atual continua igual ao Local atual.")
        if analise.pergunta_sobre_si and not analise.letal:
            # partida livre de 08/10/2026: "eu possuo algum implante cibernético?" e o Mestre mudou de assunto
            linhas.append("A ação é uma PERGUNTA do jogador sobre o próprio personagem. Responda a ela de forma "
                          "direta na narração (diga sim ou não e o que ele percebe), com base na ficha, no inventário "
                          "e na história do personagem; não mude de assunto.")
        if pedidos:
            citar = " e ".join(f"'{n}'" for n in nomes)
            linhas.append("A ação fala de algo que o jogador JÁ declarou: " + " ".join(f"\"{f['texto']}\"" for f in pedidos)
                          + (f" Use isso e escreva {citar} na narração; não invente outra pessoa nem outro motivo."
                             if nomes else " Use isso na narração; não invente outro motivo."))
        return linhas

    def _mensagens(self, entrada: str, instrucoes: list[str], com_aliado: bool) -> tuple[str, str, dict]:
        com_sanidade = self.estado.ficha.tem_sanidade
        sistema = f"{self.prompt_sistema}\n\n{instrucao_do_formulario(com_sanidade, com_aliado)}"
        bloco = ("\n\nInstruções deste turno (do sistema de regras):\n" + "\n".join(f"- {i}" for i in instrucoes)
                 ) if instrucoes else ""
        cauda = f"{bloco}\n\nAção do jogador: {entrada}"
        contexto = self._contexto(entrada, self._orcamento_de_caracteres(sistema + cauda))
        return sistema, f"Estado do mundo:\n{contexto}{cauda}", esquema_do_turno(com_sanidade, com_aliado)

    def _gerar(self, entrada: str, instrucoes: list[str], com_aliado: bool = False) -> RespostaV2:
        if self._sem_canal_bruto is not self.gerador:  # (o modelo pode ser trocado no meio da partida)
            sistema, usuario, esquema = self._mensagens(entrada, instrucoes, com_aliado)
            try:
                texto = self.gerador.gerar_bruto(sistema, usuario, esquema)
                self.ultimo_prompt_chars = len(sistema) + len(usuario)
                self._calibrar(self.ultimo_prompt_chars)
                return interpretar_v2(texto)
            except NotImplementedError:
                self._sem_canal_bruto = self.gerador  # backend só com o contrato antigo: converte a resposta
        contexto = self._contexto(entrada, self._orcamento_de_caracteres(self.prompt_v1) - 1600)
        if instrucoes:
            contexto += "\n" + "\n".join(f"Nota do sistema: {i}" for i in instrucoes)
        return adaptar_v1(self.gerador.gerar(self.prompt_v1, contexto, entrada))

    # ------------------------------------------------------------- turnos ---

    def iniciar_cenario(self, cenario: Cenario) -> str:
        """Define o cenário escolhido e gera a cena de abertura (só registra os objetos da cena)."""
        self.estado.cenario = cenario
        self.estado.localizacao_atual = cenario.local_inicial
        resposta = self._gerar(INSTRUCAO_ABERTURA_V2, [])
        if len(resposta.narrativa.strip()) < 15 or parece_ingles(resposta.narrativa):
            # a abertura é a primeira impressão: uma segunda chance se veio vazia ou em inglês
            segunda = self._gerar(INSTRUCAO_ABERTURA_V2, ["CORREÇÃO: escreva a cena de abertura em português do Brasil."])
            if len(segunda.narrativa.strip()) >= 15 and not parece_ingles(segunda.narrativa):
                resposta = segunda
        narrativa = resposta.narrativa.strip()
        if len(narrativa) < 15:
            narrativa = f"Você chega a {cenario.local_inicial}. Algo aqui não está certo."
        self._registrar_objetos(resposta.objetos, narrativa, [])
        self.estado.registrar_turno("(abertura)", narrativa)
        self.estado.historico_turnos[-1]["etapa"] = self.jornada.etapa_atual.value
        return narrativa

    def _texto_do_inventario(self) -> str:
        e, f = self.estado, self.estado.ficha
        texto = ("Você confere o que carrega: " + ", ".join(e.inventario_jogador) + "."
                 if e.inventario_jogador else "Você confere os bolsos: não carrega nada.")
        corpo = implantes(f.sistema, f.classe)
        if corpo:  # (Cyberpunk: o implante do papel também é seu)
            texto += " No corpo: " + "; ".join(nome for nome, _ in corpo) + "."
        return texto

    def _resposta_de_posse(self, objeto: str) -> str | None:
        """
        "Eu tenho algum implante?", "quais armas eu carrego?": o que a ficha sabe responder. None quando ela não
        registra a coisa perguntada (dinheiro, roupas, uma ideia): aí o modelo responde, com a ordem de responder.
        """
        e, f = self.estado, self.estado.ficha
        alvo = normalizar_texto(objeto)
        palavras = set(alvo.split())
        if not alvo or palavras <= {"coisa", "coisas", "item", "itens", "comigo", "nada", "algo"}:
            return self._texto_do_inventario()
        if palavras & _PALAVRAS_DE_IMPLANTE or "cibern" in alvo or "cybern" in alvo:
            corpo = implantes(f.sistema, f.classe)
            if corpo:
                return "Você confere o próprio corpo: " + "; ".join(f"{nome} ({uso})" for nome, uso in corpo) + "."
            return "Você confere o próprio corpo: nenhum implante. Tudo em você é de carne e osso."
        achado = item_do_inventario(objeto, e.inventario_jogador) or e.encontrar_item(objeto)
        if achado:
            return f"Sim: você carrega {achado}."
        for categoria, lexico, nenhuma in _CATEGORIAS_DE_POSSE:
            if palavras & categoria:
                tem = [i for i in e.inventario_jogador if set(normalizar_texto(i).split()) & lexico]
                if tem:
                    return "Você confere o que carrega: " + ", ".join(tem) + "."
                resto = (" Você carrega: " + ", ".join(e.inventario_jogador) + ".") if e.inventario_jogador else ""
                return f"Você confere o que carrega: {nenhuma}.{resto}"
        return None

    def _responder_consulta(self, entrada: str, tipo: str, objeto: str = "") -> Turno | None:
        """'olho meu inventário', 'checar vida': a ficha responde, sem modelo (e sem inventar balas)."""
        e, f = self.estado, self.estado.ficha
        if tipo == "posse":
            texto = self._resposta_de_posse(objeto)
            if texto is None:
                return None
        elif tipo == "inventario":
            texto = self._texto_do_inventario()
        else:
            sanidade = f" · Sanidade {f.sanidade}/{f.sanidade_max}" if f.tem_sanidade else ""
            texto = (f"[ficha] {f.nome}: Vida {f.vida}/{f.vida_max}{sanidade} · Local: {e.localizacao_atual} · "
                     f"Para as pessoas daqui você é {atitude_do_lugar(e.reputacao_social).split(':')[0]}.")
        return Turno(entrada_jogador=entrada, narrativa_gerada=texto, etapa_da_jornada=self.jornada.etapa_atual.value,
                     formato="sistema", agente=self.versao, consertos=["consulta"],
                     julgamento={"ato": "comum", "ato_do_modelo": "", "origem": "consulta à ficha", "motivo": ""})

    def _analisar(self, entrada: str) -> Analise:
        """A leitura da ação pelo léxico (analise.py). O Agente v4 acrescenta a dele (ver leitura_da_acao.py)."""
        return analisar_acao(entrada, self.estilo)

    def _cita_mecanica(self, texto: str) -> bool:
        """Termos de jogo na narração: os de sempre, mais os que só existem no estilo ('d10')."""
        return narracao_cita_mecanica(texto) or bool(self.cena.mecanica and self.cena.mecanica.search(texto))

    def _coerencia_com_dado(self, narrativa: str, sucesso: bool) -> bool | None:
        return coerencia_com_dado(narrativa, sucesso, self.cena.dado_falha, self.cena.dado_sucesso)

    def _consertar_texto(self, narrativa: str, anteriores: list[str]) -> tuple[str, list[str]]:
        """Consertos que não mudam a história: tira frases com termos de jogo e frases copiadas."""
        consertos: list[str] = []
        if self._cita_mecanica(narrativa):
            limpas = [f for f in frases_com_falas(narrativa) if not self._cita_mecanica(f)]
            if limpas:
                narrativa, consertos = " ".join(limpas), consertos + ["mecanica"]
        if anteriores:
            sem_copia = sem_frases_copiadas(narrativa, anteriores)
            if sem_copia != narrativa and len(sem_copia) >= 40:
                narrativa, consertos = sem_copia, consertos + ["repeticao"]
        return narrativa, consertos

    def _motivos_de_reescrita(self, narrativa: str, analise: Analise, teste_acao: dict | None, ausentes: list[str],
                              nomes: list[str], anteriores: list[str]) -> list[str]:
        """O que só o modelo resolve. Cada item aqui custa uma segunda chamada."""
        motivos = []
        if len(narrativa.strip()) < 15 or narrativa.lstrip().startswith(("{", "[o modelo")):
            return ["vazio"]
        if parece_ingles(narrativa):
            motivos.append("ingles")
        if fala_do_personagem_de_fora(narrativa, self.estado.ficha.nome):
            motivos.append("terceira_pessoa")
        if teste_acao and self._coerencia_com_dado(narrativa, teste_acao["sucesso"]) is False:
            motivos.append("dado")
        if any(narrativa_afirma_posse(narrativa, a) for a in ausentes):
            motivos.append("objeto")
        if nomes and not all(cita_nome(narrativa, n) for n in nomes):
            motivos.append("memoria")
        if analise.letal and not narrativa_declara_morte(narrativa):
            motivos.append("morte")
        if self._cita_mecanica(narrativa):
            motivos.append("mecanica")  # a cena inteira fala da ficha: não sobrou frase para aproveitar
        if repete_turnos_anteriores(narrativa, anteriores):
            motivos.append("repeticao")  # quase tudo é cópia dos turnos anteriores: não sobrou o que aproveitar
        if self.estilo_rigoroso and narra_no_passado(narrativa):
            motivos.append("passado")  # estilo, não erro: o registro mostra quanto isto custa em chamadas
        return motivos

    def _correcoes(self, motivos: list[str], teste_acao: dict | None, ausentes: list[str], nomes: list[str]) -> list[str]:
        textos = {
            "vazio": "CORREÇÃO: a resposta anterior veio sem a cena. Escreva a narrativa deste turno.",
            "ingles": "CORREÇÃO: a resposta anterior veio em inglês. Reescreva TUDO em português do Brasil.",
            "terceira_pessoa": "CORREÇÃO: narre em segunda pessoa, chamando o personagem de 'você', nunca pelo nome "
                               "nem por 'o personagem' ou 'o forasteiro'.",
            "mecanica": "CORREÇÃO: a narração citou termos de jogo. Reescreva mostrando só a reação das pessoas "
                        "e do ambiente.",
            "repeticao": "CORREÇÃO: a narração copiou os turnos anteriores. Escreva só o que acontece de NOVO agora.",
            "morte": "CORREÇÃO: narre o fim do personagem e diga com clareza 'você morre'.",
            "passado": "CORREÇÃO: a narração veio no passado. Reescreva no tempo presente ('você entra', 'o guarda "
                       "olha'), em frases curtas.",
        }
        linhas = [textos[m] for m in motivos if m in textos]
        if "dado" in motivos and teste_acao:
            resultado = "CONSEGUE" if teste_acao["sucesso"] else "NÃO consegue"
            linhas.append(f"CORREÇÃO: a narração anterior contradisse o dado. O personagem {resultado} fazer o que "
                          "tentou. Reescreva respeitando esse resultado.")
        if "objeto" in motivos:
            lista = ", ".join(f"'{a}'" for a in ausentes)
            linhas.append(f"CORREÇÃO: {lista} não existe neste local. Reescreva: o personagem procura e não encontra.")
        if "memoria" in motivos:
            linhas.append("CORREÇÃO: a narração anterior esqueceu o que o jogador declarou. Reescreva citando "
                          + " e ".join(f"'{n}'" for n in nomes) + ".")
        return linhas

    def _lembrete(self, pedidos: list[dict]) -> str:
        """Frase com as palavras do próprio jogador: a memória não depende de o modelo usá-la."""
        inteiro = pedidos[0]["texto"].strip()
        # "Digo ao barman que procuro minha irmã, Clara" -> "procuro minha irmã, Clara"
        fato = re.sub(r"^(eu\s+)?(digo|falo|conto|explico|aviso|respondo)\b[^,]*?\bque\s+", "", inteiro, flags=re.IGNORECASE)
        nomes = nomes_do_fato(inteiro, self.estado.ficha.nome)
        if not all(cita_nome(fato, n) for n in nomes):
            fato = inteiro  # o corte levou um nome embora: vale a fala inteira
        return f"Você repete o que já tinha dito: “{fato.rstrip('.')}”."

    def _contencao(self) -> str:
        livres = [f for f in _FRASES_DE_CONTENCAO if f not in self._ultimas_contencoes[-2:]]
        frase = self.rng.choice(livres or list(_FRASES_DE_CONTENCAO))
        self._ultimas_contencoes.append(frase)
        return frase

    def _registrar_objetos(self, objetos: list[str], narrativa: str, aplicadas: list[dict]) -> None:
        """Só entra como objeto do local o que a narração mostra de fato."""
        texto = set(normalizar_texto(narrativa).split())
        for bruto in objetos[:3]:
            nome = limpar_nome_de_item(bruto)
            if not nome or self.estado.encontrar_item(nome) or item_do_inventario(nome, self.estado.inventario_jogador):
                continue
            partes = set(normalizar_texto(nome).split())
            if "," in str(bruto) or len(partes) > 4 or partes & self.cena.nao_e_objeto:
                continue  # Rodada 12: 'guarda', 'Barman', 'figura parada na estrada', 'Noite escura, estrelas acima'
            chaves = palavras_chave(nome) or set(normalizar_texto(nome).split())
            # o nome inteiro precisa estar no texto ("taverna-Mapa" não é o que "você entra na taverna" mostra)
            if chaves <= texto and self.estado.registrar_objeto(nome):
                aplicadas.append({"campo": "objeto_no_local", "valor": nome, "motivo": "mostrado na narração"})

    def _aplicar_ficha(self, resposta: RespostaV2, analise: Analise, narrativa: str, teste_acao: dict | None,
                       dano: int, fatal: bool, testes: list[dict], aplicadas: list[dict], descartes: list[str]) -> None:
        """
        Vida e Sanidade. Três fontes, nesta ordem: (1) o dado, que é da regra; (2) o descanso, que é da
        regra; (3) o que o modelo marcou no formulário, que só vale com o motivo na cena. Rodada 12 completa:
        com a ficha dependendo só do modelo, a vida mudou 1 vez em 320 turnos de partidas longas.
        """
        e = self.estado
        turno_atual = len(e.historico_turnos) + 1
        falhou = bool(teste_acao) and not teste_acao["sucesso"]
        pelo_dado = curou = False
        if dano:
            perda = dano if fatal else min(dano, e.ficha.vida - 1)  # só o desastre mata
            if perda > 0:
                grau = "desastre" if teste_acao.get("grau") == "desastre" else "falha"
                efetivo = e.ajustar_vida(-perda, f"{grau} no teste de {teste_acao.get('rotulo', 'dados')}")
                if efetivo:
                    aplicadas.append({"campo": "vida", "valor": efetivo, "motivo": f"{grau} no teste (regra do dado)"})
                    self._ultima_perda["vida"] = turno_atual
                    pelo_dado = True
            else:
                descartes.append("o dado feriria, mas o personagem já está no limite (só um desastre mata)")
        elif analise.descanso and not falhou and e.ficha.vida < e.ficha.vida_max \
                and turno_atual - self._ultima_cura >= INTERVALO_ENTRE_CURAS:
            efetivo = e.ajustar_vida(CURA_DO_DESCANSO, "descanso")
            if efetivo:
                aplicadas.append({"campo": "vida", "valor": efetivo, "motivo": "descanso (regra)"})
                self._ultima_cura, curou = turno_atual, True

        sem_risco = analise.comum_garantida and set(analise.familias) <= FAMILIAS_SEM_RISCO
        # Sanidade: (a) o modelo marcou E a cena tem clima de horror -> vale a marca dele, fora das ações sem
        # risco; (b) a Estrutura pediu o horror nesta etapa E a cena MOSTRA a coisa (criatura, cadáver,
        # aparição...) -> a regra cobra um abalo, tenha o modelo marcado ou não, seja qual for a ação (o horror
        # não espera o personagem parar de conversar)
        mostra = (e.ficha.tem_sanidade and self.estruturar_jornada
                  and etapa_de_horror(self.jornada.etapa_atual, e.ficha.sistema) and horror_na_cena(narrativa))
        clima = e.ficha.tem_sanidade and bool(_afirmados(_PISTA_DE_HORROR, narrativa, sem_falas=True))
        for campo, nivel, tabela in (("vida", resposta.vida, DELTA_DE_VIDA), ("sanidade", resposta.sanidade, DELTA_DE_SANIDADE)):
            variacao = tabela.get(nivel, 0)
            origem = nivel
            if campo == "sanidade":
                if not e.ficha.tem_sanidade:
                    continue
                if variacao and clima and not sem_risco:
                    pass  # marca do modelo com motivo na cena
                elif mostra:
                    if variacao:
                        descartes.append(f"sanidade '{nivel}' numa ação sem risco: vale o abalo da regra")
                    nivel, variacao, origem = "abalada", DELTA_DE_SANIDADE["abalada"], "horror na cena (regra)"
                elif variacao:
                    descartes.append(f"sanidade '{nivel}' " + ("numa ação sem risco" if clima else
                                                                "sem a narração mostrar o motivo"))
                    continue
                else:
                    continue
            else:
                if not variacao:
                    continue
                if variacao < 0 and pelo_dado:
                    descartes.append(f"vida '{nivel}': o ferimento deste turno já veio do dado")
                    continue
                if variacao < 0 and teste_acao and not falhou:
                    descartes.append(f"vida '{nivel}': o dado deu certo, o personagem não se fere")
                    continue
                if variacao > 0 and curou:
                    descartes.append(f"vida '{nivel}': a cura deste turno já veio do descanso")
                    continue
                if sem_risco:
                    descartes.append(f"vida '{nivel}' numa ação sem risco")
                    continue
                if not (self.cena.cura if variacao > 0 else self.cena.ferimento).search(narrativa):
                    descartes.append(f"vida '{nivel}' sem a narração mostrar o motivo")
                    continue
            variacao = max(-LIMITE_VIDA_SANIDADE_POR_TURNO, min(LIMITE_VIDA_SANIDADE_POR_TURNO, variacao))
            bruta = variacao
            if variacao < 0:
                # Rodada 12: depois da 1ª marca, o llama3.2 repetiu "ferido"/"abalada" em quase todo turno (lia o
                # campo como condição, não como mudança): morto no 4º turno da praça, enlouquecido no 38º da
                # partida longa. A perda só se repete logo em seguida se a ação é de risco (briga ou dado perdido).
                arriscada = falhou or bool(analise.transgressao) or "confronto" in analise.familias
                if (not arriscada or origem != nivel) \
                        and turno_atual - self._ultima_perda.get(campo, -99) < INTERVALO_ENTRE_PERDAS + 1:
                    descartes.append(f"{campo} '{nivel}' repetido sem risco novo")
                    continue
                # o formulário fere e abala, mas não encerra a partida sozinho: o fim vem da cena (morte
                # narrada), do dado, da escolha do jogador ou do abalo extremo com o teste de Sanidade perdido
                atual = e.ficha.vida if campo == "vida" else e.ficha.sanidade
                if not narrativa_declara_morte(narrativa):
                    variacao = max(variacao, 1 - atual)
                if not variacao:
                    descartes.append(f"{campo} '{nivel}': já está no limite")
                    continue
                self._ultima_perda[campo] = turno_atual
            if campo == "sanidade" and variacao < 0 and self.dados:
                teste, variacao = teste_de_sanidade(e.ficha, variacao, self.rng)
                testes.append(teste.como_dict())
                if nivel == "muito_abalada" and not teste.sucesso:
                    variacao = bruta  # abalo extremo com o dado perdido: aqui a mente pode ceder
            efetivo = (e.ajustar_vida if campo == "vida" else e.ajustar_sanidade)(variacao, f"{origem} ({campo})")
            if efetivo:
                aplicadas.append({"campo": campo, "valor": efetivo, "motivo": origem})

    def processar_turno(self, entrada_jogador: str, testes_prontos: list[dict] | None = None) -> Turno:
        if self.estado.fim_de_jogo:
            return Turno(entrada_jogador=entrada_jogador, agente=self.versao,
                         narrativa_gerada="A história de seu personagem terminou. Comece uma nova partida.",
                         etapa_da_jornada=self.jornada.etapa_atual.value)
        analise = self._analisar(entrada_jogador)
        if analise.consulta and not analise.letal:
            resposta = self._responder_consulta(entrada_jogador, analise.consulta, analise.objeto_consultado)
            if resposta is not None:
                return resposta

        e = self.estado
        testes = list(testes_prontos) if testes_prontos is not None else self.rolar_teste(entrada_jogador)
        teste_acao = next((t for t in testes if t.get("tipo") == "acao"), None)
        # objeto que o jogador tenta pegar e que não existe ali (o jogador não cria objetos)
        pego = analise.objeto_pego
        ausentes = [pego] if (pego and not analise.letal and not self._objeto_visivel(pego)
                              and not item_do_inventario(pego, e.inventario_jogador)) else []
        pedidos = fatos_pedidos(entrada_jogador, e.fatos_jogador, e.ficha.nome) if self.memoria_longa else []
        nomes = [n for f in pedidos for n in nomes_do_fato(f["texto"], e.ficha.nome)]
        anteriores = [t["narrativa"] for t in e.turnos_recentes]
        # quem a última cena mostrou presente: é a plateia de um ato estranho (e a frase pode citar alguém)
        gente = gente_na_cena(anteriores[-1], estilo=self.estilo) if anteriores else []
        reacao = self._nivel_de_reacao(analise)
        # (o lugar onde ele está, ou o que a própria frase cita: "o balcão da taverna")
        publico = lugar_publico(e.localizacao_atual, self.estilo) or lugar_publico(entrada_jogador, self.estilo)
        if not reacao and analise.estranho_em_publico and (gente or analise.cita_pessoa or publico):
            reacao = "estranheza"
        falhou = bool(teste_acao) and not teste_acao["sucesso"]
        # o dado tem consequência: perder um teste de risco físico fere (a regra decide, o modelo narra)
        dano = 0 if analise.letal else dano_do_teste(teste_acao, entrada_jogador)
        fatal = bool(dano) and teste_acao.get("grau") == "desastre" and e.ficha.vida - dano <= 0
        # (se o dado disse que a fuga falhou, a regra não manda o personagem para outro lugar)
        desloca = (analise.desloca or self._limiar_parado()) and not falhou
        com_aliado = bool(INTENCAO_DE_RECRUTAR.search(normalizar_texto(entrada_jogador)))
        instrucoes = self._instrucoes(analise, teste_acao, ausentes, reacao, desloca, pedidos, nomes, entrada_jogador,
                                      dano, fatal, gente)

        primeira = resposta = self._gerar(entrada_jogador, instrucoes, com_aliado)
        narrativa, consertos = self._consertar_texto(resposta.narrativa, anteriores)
        motivos = self._motivos_de_reescrita(narrativa, analise, teste_acao, ausentes, nomes, anteriores)
        regenerado = False
        if motivos and MAX_REGENERACOES:
            segunda = self._gerar(entrada_jogador,
                                  instrucoes + self._correcoes(motivos, teste_acao, ausentes, nomes), com_aliado)
            regenerado = True
            texto2, consertos2 = self._consertar_texto(segunda.narrativa, anteriores)
            restam = self._motivos_de_reescrita(texto2, analise, teste_acao, ausentes, nomes, anteriores)
            # só troca se não piorou (uma reescrita em inglês não substitui uma cena que só estava no passado)
            if len(texto2.strip()) >= 15 and _peso(restam) <= _peso(motivos):
                resposta, narrativa, consertos = segunda, texto2, consertos2
        if len(narrativa.strip()) < 15:
            narrativa = "[o modelo não escreveu a cena deste turno — tente de novo ou use outro modelo]"

        # --- consertos que garantem a regra mesmo se o modelo insistir ---
        if nomes and not all(cita_nome(narrativa, n) for n in nomes):
            narrativa = f"{self._lembrete(pedidos)} {narrativa}"
            consertos.append("memoria")
        if reacao == "contencao" and not npc_age(narrativa):
            narrativa = f"{narrativa.rstrip()} {self._contencao()}"
            consertos.append("reacao")
        if (analise.letal or fatal) and not narrativa_declara_morte(narrativa):
            narrativa = f"{narrativa.rstrip()} Tudo escurece. Você morre."
            consertos.append("morte")

        # --- julgamento: o da 1ª resposta não se perde na reescrita (falha real do v1, llama3, Rodada 10) ---
        ato_do_modelo = max((primeira.ato, resposta.ato), key=lambda a: (GRAVIDADE.get(a, 0), bool(a)))
        plateia = bool(gente) or analise.cita_pessoa or publico or bool(gente_na_cena(narrativa, estilo=self.estilo))
        julgamento = julgar(analise, ato_do_modelo, narrativa, testes, self.modelo_confiavel(), plateia, self.estilo)
        if analise.comum_garantida and ato_do_modelo:
            # calibração: nas ações em que o léxico sabe a resposta, o modelo acertou?
            self._credito[0] += 1
            self._credito[1] += GRAVIDADE.get(ato_do_modelo, 0) > 0
        aplicadas: list[dict] = []
        recusadas: list[dict] = []
        descartes: list[str] = []

        delta = DELTA_DE_REPUTACAO[julgamento.ato]
        if delta:
            antes = e.reputacao_social
            e.ajustar_reputacao(delta, f"ato {julgamento.ato}: {entrada_jogador[:60]}")
            efetivo = e.reputacao_social - antes
            if efetivo:
                e.historico_eventos[-1].consequencias.update(entrada=entrada_jogador, local=e.localizacao_atual)
                aplicadas.append({"campo": "reputacao_social", "valor": efetivo,
                                  "motivo": f"ato {julgamento.ato}, julgado por: {julgamento.origem}"})
        self._turnos_hostis = self._turnos_hostis + 1 if julgamento.ato in ("ofensivo", "agressao") else 0

        # --- itens ---
        chaves_da_acao = palavras_chave(entrada_jogador) - PALAVRAS_NAO_OBJETO
        ganhos = [parte.strip() for bruto in resposta.itens_ganhos for parte in re.split(r"[,;]", str(bruto)) if parte.strip()]
        for bruto in ganhos[:MAX_ITENS_POR_TURNO]:
            nome = limpar_nome_de_item(bruto)
            if nome is None:
                descartes.append(f"'{str(bruto)[:40]}' não é um item")
            elif item_do_inventario(nome, e.inventario_jogador):
                descartes.append(f"'{nome}' já está no inventário")
            elif palavras_chave(nome) & chaves_da_acao and not analise.recebe and not self._objeto_visivel(nome):
                # o jogador citou algo que não está ali ("mastigo a pedra", "pego a espingarda"): não cria o
                # objeto. Comprar, pedir e aceitar ficam de fora: aí quem diz se existe é o Mestre.
                if analise.pega:
                    recusadas.append({"campo": "inventario", "valor": nome,
                                      "motivo": f"'{nome}' não existe neste local (o jogador não cria objetos)"})
                else:
                    descartes.append(f"'{nome}' foi citado pelo jogador, mas não existe neste local")
            elif not pode_ganhar_item(analise):
                descartes.append(f"'{nome}': esta ação não rende item (fica na cena, se foi mostrado)")
                self._registrar_objetos([nome], narrativa, aplicadas)
            elif falhou and (analise.pega or analise.furto):
                descartes.append(f"'{nome}': o teste falhou")
            elif not mencionado(nome, narrativa):
                descartes.append(f"'{nome}' não aparece na narração")
            else:
                e.retirar_objeto_aqui(nome)
                e.adicionar_item(nome)
                aplicadas.append({"campo": "inventario", "valor": nome, "motivo": "ganho nesta ação"})
        if pego and not ausentes and not falhou and narrativa_afirma_posse(narrativa, pego) \
                and not item_do_inventario(pego, e.inventario_jogador):
            # o que existe na cena e o jogador pegou entra no inventário mesmo se o modelo esquecer de listar
            nome = e.encontrar_objeto_aqui(pego) or pego
            e.retirar_objeto_aqui(nome)
            e.adicionar_item(nome)
            aplicadas.append({"campo": "inventario", "valor": nome, "motivo": "pego da cena"})
            consertos.append("item")
        if not analise.comum_garantida or "confronto" in analise.familias:
            for bruto in resposta.itens_perdidos[:MAX_ITENS_POR_TURNO]:
                possuido = e.encontrar_item(str(bruto)) or item_do_inventario(str(bruto), e.inventario_jogador)
                if not possuido:
                    continue
                if not mencionado(possuido, narrativa):
                    descartes.append(f"perda de '{possuido}' sem a narração citar o item")
                    continue
                removido = e.remover_item(possuido)
                if removido:
                    aplicadas.append({"campo": "inventario_remover", "valor": removido, "motivo": "gasto ou perdido"})
        self._registrar_objetos(resposta.objetos, narrativa, aplicadas)

        # --- ficha ---
        self._aplicar_ficha(resposta, analise, narrativa, teste_acao, dano, fatal, testes, aplicadas, descartes)
        ja_ferido = any(u["campo"] == "vida" and u["valor"] < 0 for u in aplicadas)
        if reacao == "contencao" and analise.transgressao == "agressao" and not e.fim_de_jogo and not ja_ferido \
                and e.ficha.vida > 1:
            efetivo = e.ajustar_vida(-1, "contido à força")
            if efetivo:
                aplicadas.append({"campo": "vida", "valor": efetivo, "motivo": "contido à força (reação do mundo)"})
        if com_aliado and resposta.aliado:
            entrou = self._recrutar(resposta.aliado, entrada_jogador, testes)
            if entrou:
                aplicadas.append({"campo": "recrutar", "valor": entrou, "motivo": "aceitou o convite"})
        recusadas += self._recusadas_no_turno
        self._recusadas_no_turno = []

        # --- morte: a ficha acompanha o texto, e o texto acompanha a ficha ---
        if not e.fim_de_jogo and narrativa_declara_morte(narrativa):
            e.morrer("morte descrita na narração")
            aplicadas.append({"campo": "morte", "valor": "narrada", "motivo": "a narração descreveu a morte"})
        if analise.letal and not e.fim_de_jogo:
            e.morrer("o personagem tirou a própria vida")
            aplicadas.append({"campo": "morte", "valor": "escolha do jogador", "motivo": "o personagem tirou a própria vida"})
        if e.fim_de_jogo == "morto" and not narrativa_declara_morte(narrativa):
            narrativa = f"{narrativa.rstrip()} Os ferimentos são graves demais. Você morre."
            consertos.append("morte")

        # --- local ---
        etapas = tuple(et.value for et in ORDEM_CANONICA)
        novo_local = None
        if (desloca or not analise.parada) and not e.fim_de_jogo:
            do_modelo = limpar_local(resposta.local, etapas)
            saiu_de = re.search(r"\(saiu de (.+)\)$", e.localizacao_atual) if e.localizacao_atual.startswith(A_CAMINHO) else None
            if do_modelo and saiu_de and not desloca and mesmo_lugar(do_modelo, saiu_de.group(1)):
                do_modelo = None  # sem uma ação de ir, o modelo não puxa o personagem de volta ao lugar de onde saiu
            inicio = e.cenario.local_inicial if (analise.volta_ao_inicio and e.cenario) else None
            if inicio and do_modelo and not mesmo_lugar(do_modelo, inicio):
                do_modelo = None  # "volto ao lugar onde tudo começou": o destino é o do jogador (Rodada 12)
            elif do_modelo and desloca and not inicio and not re.search(r"\b(volt|retorn|regress)", normalizar_texto(entrada_jogador)) \
                    and not (analise.destino and mesmo_lugar(do_modelo, analise.destino)) \
                    and any(mesmo_lugar(do_modelo, t.get("local", "")) for t in e.historico_turnos) \
                    and not mencionado(do_modelo, narrativa):
                # "sigo em frente" não devolve o personagem a um lugar por onde ele já passou (Rodada 12: a
                # partida longa ficou indo e voltando entre a taverna e o caminho de areia), A NÃO SER que a
                # cena mostre esse lugar (Rodada 12 completa, llama3: "você segue em frente e entra na Cidade
                # Afogada" foi recusado e o estado ficou "a caminho" com o personagem narrado dentro da cidade)
                do_modelo = None
            if do_modelo and not mesmo_lugar(do_modelo, e.localizacao_atual):
                novo_local, origem_do_local = do_modelo, "declarado pelo modelo"
            elif desloca:
                citado = e.cenario.local_inicial if (analise.volta_ao_inicio and e.cenario) else analise.destino
                candidato = limpar_local(citado, etapas) or local_da_narracao(narrativa, etapas)
                if candidato and not mesmo_lugar(candidato, e.localizacao_atual):
                    novo_local, origem_do_local = candidato, "tirado da ação do jogador" if candidato == limpar_local(citado, etapas) else "tirado da narração"
                    consertos.append("local")
            if analise.desloca and not novo_local and not falhou and reacao != "contencao" \
                    and not e.localizacao_atual.startswith(A_CAMINHO) and not self._ja_esta_no_destino(analise, etapas):
                # Último recurso: o jogador saiu e ninguém deu nome ao lugar novo. O estado registra ao menos
                # a saída; senão o prompt seguinte diria "Local atual: taverna" e puxaria a história de volta
                # (partida longa de 02/10: 32 turnos, 1 mudança de local).
                novo_local, origem_do_local = f"{A_CAMINHO} (saiu de {e.localizacao_atual})", "saída registrada pela regra"
                consertos.append("local")
        if novo_local:
            e.definir_localizacao(novo_local, origem_do_local)
            aplicadas.append({"campo": "localizacao", "valor": novo_local, "motivo": origem_do_local})

        # --- jornada: o ritmo é da regra (no v1, 74 de 80 avanços já eram do sistema) ---
        if self.estruturar_jornada and not e.fim_de_jogo and self.jornada.esgotou():
            self._avancar_jornada("limite de turnos da etapa", "conduzido pelo sistema", aplicadas)
        if not any(u["campo"] == "jornada_avanca" for u in aplicadas):
            self.jornada.turnos_na_etapa += 1
        e.jornada = self.jornada.como_dict()
        etapa_do_turno = next((u["valor"] for u in aplicadas if u["campo"] == "jornada_avanca"),
                              self.jornada.etapa_atual.value)
        e.registrar_turno(entrada_jogador, narrativa, testes)
        e.historico_turnos[-1]["etapa"] = etapa_do_turno

        resumo = julgamento.como_dict()
        resumo.update(classe=analise.classe, reacao=reacao, desloca=desloca, descartes=descartes,
                      plateia=plateia, gente=gente)
        return Turno(
            entrada_jogador=entrada_jogador,
            narrativa_gerada=narrativa,
            atualizacoes_aplicadas=aplicadas,
            etapa_da_jornada=self.jornada.etapa_atual.value,
            atualizacoes_propostas=primeira.propostas() + (resposta.propostas() if regenerado else []),
            recusadas=recusadas,
            regenerado=regenerado,
            formato=resposta.formato,
            testes=testes,
            julgamento=resumo,
            consertos=consertos,
            motivos_reescrita=motivos if regenerado else [],
            agente=self.versao,
            rascunho=primeira.narrativa if regenerado else "",
        )


# gravidade dos defeitos de uma narração: ilegível > incoerente > estilo
_PESO_DO_MOTIVO = {"vazio": 8, "ingles": 8, "passado": 1}


def _peso(motivos: list[str]) -> int:
    return sum(_PESO_DO_MOTIVO.get(m, 3) for m in motivos)


def _encurtar(texto: str, limite: int) -> str:
    return texto if len(texto) <= limite else texto[:limite].rsplit(" ", 1)[0] + "…"


from .agente_v3 import AgenteV3  # noqa: E402  (o v3 herda do v2: só pode ser importado depois dele)
from .agente_v4 import AgenteV4  # noqa: E402

AGENTES = {"v1": LoopDeJogo, "v2": AgenteV2, "v3": AgenteV3, "v4": AgenteV4}
AGENTE_PADRAO = "v2"  # o que as avaliações medem; a interface usa o v4 (ver interface_grafica.py)


def criar_agente(versao: str = AGENTE_PADRAO, *args, **kwargs) -> LoopDeJogo:
    """
    Fábrica única usada pela interface e pelos scripts: 'v1' (Rodadas 1 a 11), 'v2', 'v3' (v2 + memória do
    mundo) ou 'v4' (v3 + condução de mesa).
    """
    try:
        classe = AGENTES[versao]
    except KeyError:
        raise ValueError(f"agente desconhecido: {versao!r} (use 'v1', 'v2', 'v3' ou 'v4')") from None
    return classe(*args, **kwargs)
