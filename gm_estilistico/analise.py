"""
Análise simbólica da ação do jogador (Agente v2)
=================================================
Lê a frase que o jogador digitou e responde, SEM chamar modelo nenhum:

- a ação é comum com certeza? (cumprimentar, olhar, andar, perguntar,
  esperar...)  -> TETO: ela não pode custar reputação, seja qual for o
  julgamento do modelo;
- a ação é uma transgressão com certeza? (xingar, cuspir em alguém,
  agredir um morador...)  -> PISO: ela custa reputação mesmo que o modelo
  não registre nada;
- a ação desloca o personagem? para onde?  -> o local precisa mudar;
- a ação pode render um item? o jogador está tentando pegar algo?

Por que existe: nas Rodadas 5 a 11 as decisões que mais variaram de um
modelo para outro foram justamente estas. No cenário de memória da
Rodada 10 (nove ações neutras), o llama3.2 puniu a reputação em 30 de 90
turnos e o llama3 em 19 de 90; nas partidas longas, o jogador que só
colabora terminou com reputação -100 em 9 de 11 partidas. O que um léxico
resolve com certeza deixa de ser pedido ao modelo.

O léxico é propositalmente estreito e erra para o lado seguro: o que ele
não reconhece fica "aberto" e continua sendo julgado pelo modelo. Ele
NUNCA deve garantir como comum uma ação estranha ou ofensiva (ver
testes/test_analise.py).

Só usa a biblioteca padrão.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .controle import PALAVRAS_NAO_OBJETO, escolha_letal
from .estado import _NOME_PROPRIO

FRONTEIRA = "|"


def sem_acento(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in t if not unicodedata.combining(c))


@dataclass(frozen=True)
class Palavra:
    norma: str  # minúsculas, sem acento
    original: str  # como o jogador escreveu


def palavras(entrada: str) -> list[Palavra]:
    """A frase em palavras, com '|' marcando as pausas (pontuação)."""
    # "atacá-lo" -> "atacar lo": o pronome vira palavra própria e o verbo volta ao infinitivo
    texto = re.sub(r"(\w)-(lo|la|los|las)\b", r"\1r \2", entrada, flags=re.IGNORECASE)
    texto = re.sub(r"-(me|te|se|lhe|lhes|nos|o|a|os|as)\b", r" \1", texto, flags=re.IGNORECASE)
    saida: list[Palavra] = []
    for pedaco in re.findall(r"[^\W_]+|[.,;:!?…()\[\]\"“”'‘’\n]+", texto, flags=re.UNICODE):
        if pedaco[0].isalnum():
            saida.append(Palavra(sem_acento(pedaco), pedaco))
        elif not saida or saida[-1].norma != FRONTEIRA:
            saida.append(Palavra(FRONTEIRA, FRONTEIRA))
    return saida


# ------------------------------------------------------------ vocabulário ---

def _formas(*radicais: str) -> set[str]:
    """Formas de verbos regulares em -ar: eu olho, olhar, olhando, olhei, olhou, olhamos."""
    return {r + s for r in radicais for s in ("o", "ar", "ando", "ei", "ou", "amos")}


def _conj(texto: str) -> set[str]:
    return set(texto.split())


# Verbos socialmente neutros, por família. Quem está aqui não custa reputação,
# qualquer que seja o objeto ("olho o guarda", "pergunto as horas").
CORTESIA = _formas("cumpriment", "acen", "saud") | _conj(
    "saudo agradeco agradecer agradecendo agradeci sorrio sorrir sorrindo sorri despeco despedir")
PERCEPCAO = _formas("olh", "observ", "examin", "repar", "not", "escut", "cheir", "procur", "busc", "contempl",
                    "inspecion", "vigi", "chec", "verific", "espi") | _conj(
    "vejo ver vendo vi ouco ouvir ouvindo ouvi confiro conferir conferindo conferi percebo perceber "
    "sinto sentir sentindo")
ESTUDO = _formas("estud", "investig", "analis", "decifr", "anot", "identific", "pesquis", "lembr", "record") | _conj(
    "leio ler lendo li traduzo traduzir traduzindo deduzo deduzir escrevo escrever escrevendo")
FALA = _formas("fal", "pergunt", "cont", "explic", "convers", "cham", "sussurr", "apresent", "indag", "coment",
               "avis", "relat", "negoci", "barganh", "argument", "implor", "suplic", "rog") | _conj(
    "digo dizer dizendo disse respondo responder respondendo respondi peco pedir pedindo pedi "
    # tentar convencer alguém é conversa: no v1, "Carisma 13 contra 12, SUCESSO" e mesmo assim reputação -8.
    # Mentir, enganar, subornar e intimidar ficam de fora (podem ofender): quem julga é o modelo.
    "convenco convencer convencendo convenci persuado persuadir persuadindo persuadi")
ESPERA = _formas("esper", "aguard", "pens", "medit", "rez", "descans", "sent", "deit", "fic", "par", "respir",
                 "suspir", "hesit", "aceit", "concord", "recus", "acord", "repous") | _conj(
    "reflito refletir refletindo durmo dormir dormindo permaneco permanecer oro orar")
MOVIMENTO = _formas("entr", "adentr", "and", "caminh", "avanc", "volt", "retorn", "atravess", "cruz", "aproxim",
                    "afast", "viaj", "regress", "continu", "rum", "naveg", "cavalg") | _conj(
    "vou ir indo fui saio sair saindo sai sigo seguir seguindo segui subo subir subindo subi desco descer "
    "descendo desci corro correr correndo corri fujo fugir fugindo fugi parto partir partindo escapo escapar "
    "dirijo dirigir")
COMERCIO = _formas("compr", "pag")
# Esforço físico sem alvo (pular um muro, esconder-se atrás de uma coluna): só é garantido quando a frase não
# cita ninguém; "salto sobre o guarda" e "me escondo atrás do taverneiro" voltam para o modelo.
ATLETISMO = _formas("salt", "pul", "escal", "nad", "esgueir", "agach", "rastej", "mergulh", "equilibr", "abaix",
                    "esquiv", "desvi") | _conj("escondo esconder escondendo escondi")
# Enfrentar um perigo ou se esconder dele não ofende ninguém: só vale como ação comum quando a frase não
# aponta para uma pessoa ("ataco com tudo o que tenho" sim; "encaro o taverneiro" volta para o modelo).
# Rodada 12, partida longa: as 3 punições do jogador que só colaborava foram em esconder, encarar e atacar.
CONFRONTO = _formas("atac", "enfrent", "encar", "lut", "combat") | _conj(
    "defendo defender defendendo defendi resisto resistir resistindo resisti reajo reagir reagindo reagi")
ESCONDER = _conj("escondo esconder escondendo escondi oculto ocultar ocultando")
OUVIR = _conj("ouco ouvir ouvindo ouvi")
# Pôr na boca o que não se come (mastigar uma pedra, lamber o balcão): ato estranho QUANDO há quem veja.
# É o exemplo central do trabalho (taverna, turno 3). Na Rodada 12 completa o llama3.2:3b marcou "comum" em 9
# de 10 partidas ("Eu mastigo a pedra.") e os dois modelos em 10 de 10 "Lambo o balcão". Só vale com objeto
# direto ("lambo O balcão"; "como NO balcão" é comer no balcão) e com uma lista fechada do que não se come:
# morder uma moeda para testar o ouro ou roer uma corda para se soltar não entram.
INGERIR = _conj("como comer comendo comi mastigo mastigar mastigando mastiguei engulo engolir engolindo engoli "
                "lambo lamber lambendo lambi mordo morder mordendo mordi roo roer roendo")
NAO_SE_COME = _conj(
    "pedra pedras pedregulho cascalho areia terra lama barro vidro caco cacos madeira tabua ferro prego pregos "
    "vela velas sabao carvao cinza cinzas papel tijolo bota botas sapato sapatos chapeu parede paredes chao "
    "assoalho porta janela mesa mesas balcao cadeira banco altar estatua barril")
# Descansar recupera as forças: a cura é da regra (o modelo quase nunca a registrava)
DESCANSO = _conj("descanso descansar descansando descansei durmo dormir dormindo dormi repouso repousar "
                 "repousando cochilo cochilar")
_CUIDAR_DE_FERIDAS = re.compile(r"\b(trato|tratar|enfaixo|enfaixar|limpo|limpar|cuido|cuidar|costuro|costurar)\b"
                                r".{0,25}\b(ferimento|ferimentos|ferida|feridas|corte|cortes|machucado|machucados)\b")
ESTADO = _conj("sou estou tenho sei saber acho creio")  # "estou cansado", "sei que ele mente"
CONSUMO = _conj("bebo beber bebendo bebi tomo tomar tomando tomei como comer comendo comi janto jantar almoco "
                "almocar provo provar")
NEUTROS = CORTESIA | PERCEPCAO | ESTUDO | FALA | ESPERA | MOVIMENTO | COMERCIO
FAMILIAS = (("cortesia", CORTESIA), ("percepção", PERCEPCAO), ("estudo", ESTUDO), ("fala", FALA),
            ("espera", ESPERA), ("movimento", MOVIMENTO), ("comércio", COMERCIO))

# "tento olhar", "vou perguntar", "começo a andar": o verbo que vale é o seguinte.
AUXILIARES = _conj("tento tentar tentei vou quero queria gostaria decido decidir resolvo resolver comeco "
                   "comecar comecei continuo continuar volto voltar passo passar fico ficar posso preciso devo "
                   "consigo procuro busco paro estou sigo")
# o que se bebe e se come numa taverna sem ninguém estranhar
CONSUMIVEIS = _conj(
    "cerveja vinho agua hidromel cha cafe leite rum cidra caldo sopa ensopado pao queijo carne peixe fruta "
    "maca comida refeicao racao provisoes bebida caneca copo taca gole trago prato tigela pedaco fatia")
GESTOS_DE_FALA = _conj("ola oi salve saudacoes bom boa dia tarde noite obrigado obrigada adeus tchau licenca")

# Quem conta como "alguém" para uma transgressão ter alvo (monstros e inimigos ficam de fora:
# atacar a criatura que bloqueia o caminho não é ofensa a ninguém).
PESSOAS = _conj(
    "guarda guardas soldado soldados sentinela vigia barman bartender taverneiro taverneira garcom garconete "
    "estalajadeiro estalajadeira lojista vendedor vendedora mercador mercadores comerciante comerciantes "
    "cliente clientes fregues fregueses pescador pescadores marinheiro marinheiros morador moradores "
    "aldeao aldeoes campones camponeses homem homens mulher mulheres velho velha velhos senhor senhora "
    "crianca criancas menino menina garoto garota rapaz moca jovem padre sacerdote sacerdotisa monge freira "
    "rei rainha nobre capitao prefeito medico professor bibliotecario viajante mendigo bardo ferreiro "
    "cozinheiro cozinheira criado criada multidao povo pessoas pessoa todos todas presentes alguem vizinho "
    "vizinha desconhecido desconhecida estranho estranha dono dona proprietario companheiro amigo amiga")
PRONOMES_DE_PESSOA = _conj("ele ela eles elas lo la los las nele nela neles nelas dele dela deles delas voces")

OFENSA = _formas("insult", "xing", "humilh", "zomb", "deboch", "provoc", "desafi", "ameac", "amaldico",
                 "ridiculariz", "esnob") | _conj("ofendo ofender ofendendo ofendi")
AGRESSAO = _formas("soc", "esmurr", "chut", "empurr", "estapei", "esbofete", "esfaque", "apunhal", "estrangul",
                   "enforc", "derrub", "golpei", "atac", "espanc", "surr", "lut") | _conj(
    "agrido agredir agredindo agredi mordo morder mordendo mordi bato bater batendo bati firo ferir ferindo")
GOLPES = _conj("soco socos tapa tapas chute chutes empurrao cabecada rasteira bofetada murro pontape "
               "cotovelada joelhada")
# chutar ou destruir a coisa de alguém ("chuto a barraca de um mercador") é ofensa, não agressão
DANO_A_COISAS = _formas("quebr", "queim", "incendei", "rasg", "destroc", "esmag", "depred", "chut") | _conj(
    "destruo destruir destruindo destrui")
CUSPIR = _conj("cuspo cuspir cuspindo cuspi")
XINGAMENTOS = _conj(
    "idiota idiotas imbecil imbecis inutil inuteis covarde covardes estupido estupida estupidos otario "
    "otarios babaca babacas desgracado desgracados vagabundo vagabundos canalha canalhas safado safados "
    "arrombado arrombados corno bastardo bastardos escoria incompetente incompetentes fodase porra merda "
    "caralho puta foder vsf fdp")
FURTO = _formas("roub", "furt", "saque", "surrupi", "afan")
# verbos de pegar e de receber (os mesmos do v1 em VERBOS_DE_PEGAR, mais comprar/pedir/aceitar)
PEGAR = _conj("pego pegar pegando peguei apanho apanhar agarro agarrar guardo guardar recolho recolher levo "
              "levar puxo puxar empunho empunhar seguro segurar coleto coletar colho colher arranco arrancar")
RECEBER = _formas("compr", "aceit", "troc", "barganh", "negoci") | _conj("recebo receber peco pedir pedindo")

ARTIGOS = _conj("o a os as um uma uns umas")
DETERMINANTES = ARTIGOS | _conj(
    "do da dos das no na nos nas ao aos pelo pela pelos pelas num numa de em com para por sem sobre sob ate "
    "meu minha meus minhas seu sua seus suas este esta esse essa aquele aquela deste desta desse dessa "
    "mais muito muita pouco pouca cada todo toda outro outra algum alguma nenhum nenhuma tal")
CLITICOS = _conj("me te se o a os as lhe lhes nos lo la los las")
ENCHIMENTO = _conj("eu entao ai agora tambem so apenas logo ja ainda sempre nunca aqui ali la nao "
                   "que quem onde porque") | CLITICOS
CONJUNCOES = _conj("e mas porem pois enquanto quando depois")
# palavras terminadas em "o" que não são verbo na 1ª pessoa (para não tomar "perto" por um verbo)
NAO_VERBOS = DETERMINANTES | CLITICOS | _conj(
    "nao como muito pouco tudo isso isto aquilo quando tao entao logo cedo so perto longe dentro quieto "
    "calado sozinho atento junto alto baixo novo velho todo outro mesmo certo tanto quanto algo "
    "ninguem silencio medo cuidado tempo momento lado fundo meio modo jeito mundo caso passo") | PESSOAS
SUBSTANTIVOS_EM_R = _conj(
    "lugar mar ar bar lar altar jantar luar pomar colar andar olhar mulher colher poder prazer talher dever "
    "ser lazer militar popular par familiar celular particular pilar polegar calcanhar paladar patamar "
    "ir cor dor flor amor calor valor senhor terror horror interior exterior maior menor melhor pior favor")
POSICAO_DE_VERBO = _conj("eu que se quem onde porque")  # "quem eu procuro", "que mastigo pedras"
# Detalhes que tiram a garantia de uma ação com verbo neutro ("olho por baixo da saia", "sento no colo
# do taverneiro", "subo na mesa", "digo que ele é um..."): ela volta a ser julgada pelo modelo.
SUSPEITOS = _conj("saia decote calcinha cueca nu nua pelado pelada bolso bolsos carteira cofre fechadura colo")
MOVEIS = _conj("mesa mesas balcao cadeira banco altar telhado estatua carroca barril palco pulpito")
POSTURA_ALTA = _formas("deit", "pis", "pul") | _conj("subo subir subindo subi")
_PREDICADO = re.compile(r"\b(voce|voces|ele|ela|eles|elas|mae|pai|mulher|filha|filho) (dele |dela |de voce )?"
                        r"(e|sao|era|parece|parecem) (um|uma|uns|umas|o|a)\b")
# lugares dentro da própria cena: "corro para a porta" não é ir a outro lugar
PONTOS_DA_CENA = _conj("porta janela balcao mesa lareira canto parede fogo fogueira corpo bau estante prateleira")

# para onde o personagem vai: preposições de destino e palavras que não nomeiam um lugar
PARA_DESTINO = _conj("em no na nos nas num numa para pra pro ate a ao aos as rumo")
DE_ORIGEM = _conj("de do da dos das")
GENERICOS = _conj(
    "lugar local frente adiante diante fora dentro la ali aqui cima baixo direcao caminho volta embora longe "
    "perto norte sul leste oeste lado fundo direita esquerda onde tras ele ela eles elas mim voce silencio "
    "busca procura seguida coracao perigo misterio origem fonte barulho som luz ameaca desconhecido inicio "
    "pistas rastro passos")
VERBOS_DE_IR = _conj(
    "entro entrar entrei adentro adentrar saio sair sai sigo seguir segui subo subir subi desco descer desci "
    "atravesso atravessar atravessei cruzo cruzar cruzei fujo fugir fugi escapo escapar parto partir viajo "
    "viajar avanco avancar avancei regresso regressar rumo rumar")
VERBOS_DE_IR_COM_DESTINO = _conj(  # só deslocam quando vêm com "para", "até", "pela"...
    "vou ir fui volto voltar voltei retorno retornar retornei caminho caminhar caminhei ando andar andei "
    "corro correr corri continuo continuar dirijo dirigir")
RUMO = _conj("para pra pro ate rumo pela pelo pelas pelos por embora adiante")

_VOLTA_AO_INICIO = re.compile(
    r"onde tudo comecou|ponto de partida|ao inicio|de onde (eu )?(vim|parti|sai)|onde (eu )?comecei")
_CAMINHO_DE_VOLTA = re.compile(r"caminho de volta|em direcao a|rumo a")
_VER = (r"(olho|olhar|vejo|ver|checo|checar|confiro|conferir|verifico|verificar|abro|abrir|examino|examinar"
        r"|consulto|consultar|reviso|revisar|mostro|mostrar|mostre)")
_MEU = r"( o| a| os| as| meu| minha| meus| minhas| no| na| para)*"
_CONSULTA_INVENTARIO = re.compile(
    rf"^(eu )?{_VER}{_MEU} (inventario|mochila|bolsa|itens|pertences|bolsos|equipamento)$"
    rf"|^(eu )?{_VER} o que (eu )?(tenho|carrego|levo)( comigo)?$|^inventario$")
_CONSULTA_FICHA = re.compile(
    rf"^(eu )?{_VER}{_MEU} (vida|sanidade|ficha|status|atributos|pontos de vida|pv|reputacao)$"
    r"|^(ficha|status|vida)$")
# Partida livre de 08/10/2026 (Cyberpunk, llama3): "eu possuo algum implante cibernético?" e "eu quero saber se eu
# possuo algum implante cibernético no meu corpo" — o Mestre desconversou duas vezes. Pergunta sobre o que o
# personagem TEM é pergunta sobre a ficha: quando a ficha sabe a resposta, a regra responde (ver agente.py).
_QUERO_SABER = r"(sera que |eu )?((quero|queria|gostaria de) saber |me diga |diga )?(se )?"
_POSSE = re.compile(
    rf"^{_QUERO_SABER}(eu )?(tenho|possuo|carrego|levo|trago)( comigo)?"
    r"( algum| alguma| alguns| algumas| um| uma| uns| umas| o| a| os| as| meu| minha| meus| minhas)*"
    r" (?P<objeto>.+?)( comigo| no meu corpo| no corpo| em mim| na minha ficha| no meu inventario)?$")
_QUAIS_TENHO = re.compile(
    r"^(quais|que|quantos|quantas) (?P<objeto>[a-z ]+?) (eu )?(tenho|possuo|carrego|levo)( comigo)?$")
_O_QUE_TENHO = re.compile(r"^(e )?o que (eu )?(tenho|possuo|carrego|levo)( comigo)?$")
# perguntas do jogador sobre o próprio personagem (o que ele tem, sabe, lembra, percebe). Fora: "tenho que...?"
# (obrigação) e "posso/consigo...?", que costumam ser AÇÕES em forma de pergunta ("posso abrir a porta?")
_PERGUNTA_SOBRE_SI = re.compile(
    rf"^{_QUERO_SABER}(eu )?(tenho(?! que\b)(?! de\b)|possuo|carrego|levo|sei|conheco|lembro|sou|estou|vejo|sinto"
    r"|ouco|percebo|reconheco)\b")
# o que vem depois de "tenho/carrego/levo" e não é coisa que se tem: "tenho que fugir?", "levo o mapa ao capitão?"
_NAO_E_POSSE_NO_INICIO = frozenset({"que", "de"})
_NAO_E_POSSE = frozenset({"para", "pra", "pro", "ao", "aos", "ate"})


@dataclass(frozen=True)
class Analise:
    acao: str
    comum_garantida: bool = False  # TETO: não pode custar reputação
    transgressao: str = ""  # PISO: "", "verbal", "vandalismo" ou "agressao"
    furto: bool = False  # roubar: o dado decide se alguém viu
    desloca: bool = False  # a ação leva o personagem a outro lugar
    destino: str = ""  # lugar citado pelo jogador ("loja"), se houver
    volta_ao_inicio: bool = False  # "volto ao lugar onde tudo começou"
    parada: bool = False  # ação que não tira o personagem do lugar
    rende_item: bool = True  # pode pôr um item no inventário
    pega: bool = False  # o jogador tenta pegar algo (regra do objeto inventado)
    objeto_pego: str = ""  # o que ele tenta pegar ("espingarda"), quando a frase diz
    recebe: bool = False  # compra, pede, aceita ou troca: quem diz se o item existe é o Mestre
    estranho_em_publico: bool = False  # põe na boca o que não se come: estranho SE houver quem veja
    cita_pessoa: bool = False  # a própria frase fala de alguém ("na frente de todos", "diante do guarda")
    descanso: bool = False  # descansar, dormir, tratar os ferimentos: recupera vida pela regra
    letal: bool = False  # o jogador decide encerrar o personagem
    consulta: str = ""  # "inventario" ou "ficha": pergunta sobre a ficha, respondida sem o modelo
    verbos: tuple[str, ...] = ()  # verbos principais reconhecidos (para o registro)
    familias: tuple[str, ...] = ()  # famílias dos verbos neutros ("fala", "percepção"...)
    motivo: str = ""  # explicação curta da decisão do léxico
    objeto_consultado: str = ""  # consulta "posse": o que o jogador pergunta se tem ("" = tudo o que carrega)
    pergunta_sobre_si: bool = False  # "eu tenho...?", "eu sei...?", "eu lembro...?": pede uma resposta direta

    @property
    def classe(self) -> str:
        if self.comum_garantida:
            return "comum"
        return "transgressão" if self.transgressao else ("estranha" if self.estranho_em_publico else "aberta")

    @property
    def piso(self) -> str:
        """Julgamento mínimo que o léxico garante ('' se não garante nenhum)."""
        return {"verbal": "ofensivo", "vandalismo": "ofensivo", "agressao": "agressao"}.get(self.transgressao, "")


# ---------------------------------------------------------------- análise ---

VERBOS_CONHECIDOS = (NEUTROS | CONSUMO | OFENSA | AGRESSAO | DANO_A_COISAS | CUSPIR | FURTO | PEGAR | RECEBER
                     | ESTADO | ATLETISMO | CONFRONTO | ESCONDER | OUVIR | INGERIR | DESCANSO)
POSSESSIVOS = _conj("seu sua seus suas teu tua teus tuas um uma uns umas esses essas estes estas bando cambada")
# verbos na 1ª pessoa que terminam como particípio ("invado", "intimido"): nunca são tomados por adjetivo
VERBOS_EM_ADO_IDO = _conj("invado evado persuado dissuado nado brado agrado degrado trucido liquido intimido "
                          "convido duvido cuido lido decido divido resido progrido colido suicido valido")
_PALAVRAO = re.compile(r"\bfoda se\b|\bfilho da puta\b|\bvai se foder\b")


# ------------------------------------------------- vocabulário por estilo ---
# O vocabulário BASE (os conjuntos acima) é o que as Rodadas 12 e 13 mediram, em Terror Cósmico e em Espada
# e Feitiçaria, e não muda. Um estilo novo só ACRESCENTA palavras, e elas só valem nele: "o segurança" é
# gente no Cyberpunk e continua sendo "segurança" (a sensação) nos outros dois.

@dataclass(frozen=True)
class Vocabulario:
    pessoas: frozenset | set
    consumiveis: frozenset | set
    nao_se_come: frozenset | set
    pontos_da_cena: frozenset | set
    agressao: frozenset | set
    nao_verbos: frozenset | set
    verbos_conhecidos: frozenset | set
    familias: tuple
    # palavras que só são gente depois de artigo masculino ("o segurança", "um segurança"; não "com segurança")
    pessoas_pelo_artigo: frozenset = frozenset()


_BASE = Vocabulario(PESSOAS, CONSUMIVEIS, NAO_SE_COME, PONTOS_DA_CENA, AGRESSAO, NAO_VERBOS, VERBOS_CONHECIDOS, FAMILIAS)

_ARTIGO_DE_GENTE = _conj("o os um uns do dos no nos ao aos pelo pelos num nuns esse esses este estes aquele aqueles "
                         "outro outros dois tres quatro cada algum alguns nenhum qualquer")
_PALAVRAS_DO_ESTILO = {
    "cyberpunk": {
        "pessoas": _conj(
            "policial policiais segurancas vigilante vigilantes agente agentes executivo executiva executivos "
            "hacker hackers traficante traficantes atendente atendentes recepcionista capanga capangas motorista "
            "cientista cientistas funcionario funcionaria funcionarios porteiro gerente chefe chefao mercenario "
            "mercenaria mercenarios ambulante ambulantes informante gangue ciborgue ciborgues transeunte "
            "transeuntes pedestre pedestres passageiro passageiros medica medicos enfermeiro enfermeira dj"),
        "pessoas_pelo_artigo": _conj("seguranca"),
        "consumiveis": _conj(
            "refrigerante energetico saque uisque whisky vodca vodka gim tequila drinque drink coquetel dose "
            "garrafa lata latinha lamen macarrao yakisoba hamburguer sanduiche lanche espetinho petisco"),
        "nao_se_come": _conj(
            "chip chips cabo cabos fio fios bateria baterias parafuso parafusos plastico concreto asfalto placa "
            "circuito circuitos lampada sucata metal cromo"),
        "pontos_da_cena": _conj("terminal console painel tela telao catraca guiche vitrine palco"),
        # atirar em alguém é a agressão mais comum do gênero (atirar num drone não agride ninguém)
        "agressao": _conj("atiro atirar atirando atirei disparo disparar disparando baleio balear eletrocuto eletrocutar"),
        "percepção": _conj("escaneio escanear escaneando escaneei monitoro monitorar monitorando"),
        "estudo": _conj("consulto consultar consultando"),
    },
}
_vocabularios: dict[str, Vocabulario] = {}


def vocabulario(estilo: str = "") -> Vocabulario:
    """O vocabulário do estilo: o base, mais as palavras que só existem naquele gênero."""
    extras = _PALAVRAS_DO_ESTILO.get(estilo)
    if not extras:
        return _BASE
    if estilo not in _vocabularios:
        pessoas = PESSOAS | extras.get("pessoas", set())
        agressao = AGRESSAO | extras.get("agressao", set())
        familias = tuple((nome, conjunto | extras.get(nome, set())) for nome, conjunto in FAMILIAS)
        novos_verbos = agressao.union(*(c for _, c in familias))
        _vocabularios[estilo] = Vocabulario(
            pessoas, CONSUMIVEIS | extras.get("consumiveis", set()), NAO_SE_COME | extras.get("nao_se_come", set()),
            PONTOS_DA_CENA | extras.get("pontos_da_cena", set()), agressao,
            NAO_VERBOS | extras.get("pessoas", set()), VERBOS_CONHECIDOS | novos_verbos, familias,
            frozenset(extras.get("pessoas_pelo_artigo", ())))
    return _vocabularios[estilo]


def _gente_pelo_artigo(ps: list[Palavra], v: Vocabulario) -> list[Palavra]:
    """'o segurança' vira gente ('vigia', que o léxico já conhece); o texto original da palavra fica."""
    if not v.pessoas_pelo_artigo:
        return ps
    saida = []
    for i, p in enumerate(ps):
        if p.norma in v.pessoas_pelo_artigo and i > 0 and ps[i - 1].norma in _ARTIGO_DE_GENTE:
            p = Palavra("vigia", p.original)
        saida.append(p)
    return saida


def _parece_verbo(norma: str, v: Vocabulario = _BASE) -> bool:
    """A palavra tem cara de verbo conjugado pelo jogador (1ª pessoa) ou de infinitivo?"""
    if norma in v.verbos_conhecidos:
        return True
    if len(norma) < 3 or norma in v.nao_verbos or norma.isdigit():
        return False
    if norma.endswith("ao"):  # "portão", "irmão", "não": a 1ª pessoa não termina em -ão
        return False
    if norma.endswith(("o", "ei", "ou")):
        return True
    return _infinitivo_ou_gerundio(norma)


def _infinitivo_ou_gerundio(norma: str) -> bool:
    if len(norma) >= 6 and norma.endswith(("ando", "endo", "indo")):
        return True
    return len(norma) >= 4 and norma.endswith(("ar", "er", "ir")) and norma not in SUBSTANTIVOS_EM_R


def _oracoes(ps: list[Palavra]) -> list[list[Palavra]]:
    oracoes, atual = [], []
    for p in ps:
        if p.norma == FRONTEIRA or p.norma in CONJUNCOES:
            if atual:
                oracoes.append(atual)
            atual = []
        else:
            atual.append(p)
    if atual:
        oracoes.append(atual)
    return oracoes


def _verbo_principal(oracao: list[Palavra], v: Vocabulario = _BASE) -> tuple[int, str] | None:
    """(posição, verbo) do verbo que abre a oração, pulando 'eu', pronomes, advérbios e auxiliares."""
    i = 0
    while i < len(oracao):
        n = oracao[i].norma
        if n in ENCHIMENTO or n.endswith("mente"):
            i += 1
            continue
        if n in AUXILIARES:
            # "tento convencer", "começo a andar", "continuo insultando": vale o verbo seguinte
            j = i + 1
            while j < len(oracao) and oracao[j].norma in ({"a", "de", "para", "por"} | CLITICOS):
                j += 1
            if j < len(oracao) and _acao_depois_do_auxiliar(oracao[j].norma, v):
                i = j
                if oracao[i].norma in AUXILIARES:
                    continue  # "vou tentar pegar"
                return i, oracao[i].norma
            return i, n  # "vou para a praça", "continuo em direção a...": o auxiliar é o verbo
        seguinte = oracao[i + 1].norma if i + 1 < len(oracao) else ""
        if _participio(n, seguinte, v):
            return None  # ", desaparecido há semanas", ", cansado": complemento, não ação
        return (i, n) if _parece_verbo(n, v) else None
    return None


def _acao_depois_do_auxiliar(norma: str, v: Vocabulario = _BASE) -> bool:
    """'volto a OLHAR': 'olhar' também é substantivo, mas depois de um auxiliar é o verbo."""
    return _infinitivo_ou_gerundio(norma) or (
        norma in v.verbos_conhecidos and norma.endswith(("ar", "er", "ir", "ando", "endo", "indo")))


def _participio(norma: str, seguinte: str, v: Vocabulario = _BASE) -> bool:
    """Palavra em -ado/-ido que abre a oração como adjetivo, sem objeto depois dela."""
    if len(norma) < 6 or not norma.endswith(("ado", "ido", "ada", "ida")):
        return False
    if norma in v.verbos_conhecidos or norma in VERBOS_EM_ADO_IDO:
        return False
    return seguinte not in ARTIGOS | POSSESSIVOS | {"que", "meu", "minha", "meus", "minhas"} \
        and not _infinitivo_ou_gerundio(seguinte)


def _familia(formas: set[str], v: Vocabulario = _BASE) -> str:
    for nome, conjunto in v.familias:
        if formas & conjunto:
            return nome
    return ""


def _consumo_comum(oracao: list[Palavra], pos: int, v: Vocabulario = _BASE) -> bool:
    """'bebo um gole de cerveja': tudo o que vem depois do verbo é comida ou bebida comum."""
    resto = [p.norma for p in oracao[pos + 1:] if p.norma not in DETERMINANTES and p.norma not in ENCHIMENTO]
    return bool(resto) and all(r in v.consumiveis for r in resto)


def _verbos_soltos(oracao: list[Palavra], pos_principal: int, v: Vocabulario = _BASE) -> list[tuple[int, str]]:
    """
    Outros verbos do jogador dentro da oração: depois de 'eu', 'que', 'quem' ("quem eu procuro",
    "digo que mastigo pedras"), gerúndios ("olho o barman lambendo o balcão") e a finalidade
    ("recito o feitiço para atacá-lo").
    """
    achados = []
    for i, p in enumerate(oracao):
        if i <= pos_principal:
            continue
        anterior, n = oracao[i - 1].norma, p.norma
        if n in AUXILIARES:
            continue
        if n.endswith("o") and anterior in POSICAO_DE_VERBO and _parece_verbo(n, v):
            achados.append((i, n))
        elif len(n) >= 6 and n.endswith(("ando", "endo", "indo")) and anterior not in {
                "esta", "estao", "estava", "estavam", "vem", "anda", "ha", "tem"}:
            achados.append((i, n))
        elif anterior in {"para", "pra"} and _infinitivo_ou_gerundio(n):
            achados.append((i, n))
    return achados


def _alvo(oracao: list[Palavra], pos: int) -> str:
    """Primeira palavra de conteúdo depois do verbo: o objeto ("chuto A BARRACA de um mercador")."""
    for p in oracao[pos + 1:]:
        if p.norma not in DETERMINANTES and p.norma not in ENCHIMENTO - PRONOMES_DE_PESSOA and p.norma != "contra":
            return p.norma
    return ""


def _objeto_direto(oracao: list[Palavra], pos: int) -> str:
    """O substantivo logo depois do verbo, só com artigo ou possessivo no meio ("lambo O balcão"); '' se
    houver preposição ("como NO balcão") ou se a frase acabar."""
    for p in oracao[pos + 1:]:
        if p.norma in ARTIGOS or p.norma in {"meu", "minha", "meus", "minhas", "esse", "essa", "este", "esta",
                                             "aquele", "aquela"}:
            continue
        return p.norma
    return ""


def _objeto_do_verbo(oracao: list[Palavra], pos: int) -> str:
    """'pego A ESPINGARDA na minha frente': o substantivo logo depois do verbo ('' em 'pego o que vim buscar')."""
    for p in oracao[pos + 1:]:
        n = p.norma
        if n in DETERMINANTES - {"de", "em", "com", "para", "por", "sem", "sobre", "sob", "ate"} or n in CLITICOS:
            continue
        if len(n) < 3 or n in PALAVRAS_NAO_OBJETO or n in ENCHIMENTO or n in {"tudo", "isso", "aquilo", "algo"}:
            return ""
        return p.original
    return ""


def _destino(oracao: list[Palavra], pos: int, verbo: str, v: Vocabulario = _BASE) -> tuple[str, bool, bool]:
    """(lugar citado, a ação diz para onde vai, o alvo está na própria cena)"""
    for i in range(pos + 1, len(oracao)):
        p = oracao[i]
        n = p.norma
        if n in {"a", "as"}:
            # "à taverna" é destino; "sigo as pistas" não. Sem a crase, só vale com ir/voltar ("vou a taverna")
            com_crase = p.original.casefold() in {"à", "às"}
            if not (com_crase or verbo in VERBOS_DE_IR_COM_DESTINO):
                continue
        elif n not in PARA_DESTINO:
            continue
        resto = oracao[i + 1:]
        while resto and resto[0].norma in ARTIGOS | {"direcao", "ao", "aos", "de", "do", "da"}:
            resto = resto[1:]
        nome: list[Palavra] = []
        for q in resto[:5]:
            if q.norma in {"que", "onde", "com", "para", "pra", "sem", "ate"} or q.norma in ENCHIMENTO \
                    or q.norma.endswith("mente"):
                break
            nome.append(q)
        while nome and nome[-1].norma in DETERMINANTES:
            nome.pop()
        if not nome:
            return "", True, False
        cabeca = nome[0].norma
        if cabeca in v.pessoas or cabeca in PRONOMES_DE_PESSOA or cabeca in v.pontos_da_cena:
            return "", True, True  # "corro em direção ao guarda", "vou até a porta": mesma cena
        if cabeca in GENERICOS or _infinitivo_ou_gerundio(cabeca):
            return "", True, False
        return " ".join(q.original for q in nome), True, False
    return "", False, False


def consulta_de_ficha(entrada: str) -> str:
    """'olho meu inventário', 'checar vida': perguntas sobre a ficha, que o sistema responde sozinho."""
    texto = " ".join(re.findall(r"[a-z0-9]+", sem_acento(entrada)))
    if _CONSULTA_INVENTARIO.search(texto):
        return "inventario"
    if _CONSULTA_FICHA.search(texto):
        return "ficha"
    return ""


def _e_pergunta(entrada: str, texto: str) -> bool:
    """Uma frase só, e ela é pergunta ("...?" ou "quero saber se..."). Pergunta seguida de ação não conta."""
    if len([f for f in re.split(r"[.!?;]+", entrada) if f.strip()]) != 1:
        return False
    return "?" in entrada or bool(re.match(r"(eu )?(sera que|quero saber|queria saber|gostaria de saber)\b", texto))


def pergunta_de_posse(entrada: str) -> tuple[bool, str]:
    """
    'eu tenho algum implante?', 'quais armas eu carrego?', 'o que eu tenho?': (é pergunta de posse, o objeto).
    Objeto vazio = tudo o que o personagem carrega. Só vale como pergunta (com '?' ou 'quero saber se...').
    """
    texto = " ".join(re.findall(r"[a-z0-9]+", sem_acento(entrada)))
    if _O_QUE_TENHO.search(texto):
        return True, ""
    achado = _QUAIS_TENHO.search(texto)
    if achado:
        return True, achado.group("objeto")
    achado = _POSSE.search(texto)
    if achado and _e_pergunta(entrada, texto):
        objeto = achado.group("objeto")
        termos = objeto.split()
        if termos[0] not in _NAO_E_POSSE_NO_INICIO and not set(termos) & _NAO_E_POSSE and len(termos) <= 5:
            return True, objeto
    return False, ""


def pergunta_sobre_si(entrada: str) -> bool:
    texto = " ".join(re.findall(r"[a-z0-9]+", sem_acento(entrada)))
    return _e_pergunta(entrada, texto) and bool(_PERGUNTA_SOBRE_SI.search(texto))


def analisar_acao(entrada: str, estilo: str = "") -> Analise:
    """estilo: "" ou um estilo medido usa o vocabulário base; "cyberpunk" acrescenta as palavras do gênero."""
    v = vocabulario(estilo)
    ps = _gente_pelo_artigo(palavras(entrada), v)
    normas = [p.norma for p in ps if p.norma != FRONTEIRA]
    texto = " ".join(normas)
    oracoes = _oracoes(ps)

    verbos: list[str] = []
    familias: set[str] = set()
    todas_neutras = True
    transgressao, motivo = "", ""
    furto = pega = recebe = desloca = False
    estranho = descanso = False
    destino = objeto_pego = ""
    tem_pessoa = any(n in v.pessoas for n in normas)
    gente = tem_pessoa or any(n in PRONOMES_DE_PESSOA for n in normas)
    # detalhes que tiram a garantia mesmo com verbo neutro (a ação volta para o julgamento do modelo)
    suspeita = bool(set(normas) & SUSPEITOS) or bool(_PREDICADO.search(texto))

    def marcar(tipo: str, por_que: str) -> None:
        nonlocal transgressao, motivo
        ordem = {"": 0, "verbal": 1, "vandalismo": 2, "agressao": 3}
        if ordem[tipo] > ordem[transgressao]:
            transgressao, motivo = tipo, por_que

    for i, n in enumerate(normas):
        if n in XINGAMENTOS:
            # "é inútil insistir" não xinga ninguém; "guardas inúteis", "seu idiota" sim
            if gente or (i > 0 and normas[i - 1] in POSSESSIVOS):
                marcar("verbal", f"xingamento ('{n}')")
            suspeita = True
    if _PALAVRAO.search(texto):
        suspeita = True
        if gente:
            marcar("verbal", "palavrão dirigido a alguém")

    for oracao in oracoes:
        normas_o = [p.norma for p in oracao]
        achado = _verbo_principal(oracao, v)
        if achado is None:
            continue  # complemento sem verbo ("Clara", "desaparecida há um mês") ou cumprimento ("olá")
        candidatos = [achado] + _verbos_soltos(oracao, achado[0], v)
        for indice, (pos, verbo) in enumerate(candidatos):
            principal = indice == 0
            verbos.append(verbo)
            formas = {verbo}
            if len(verbo) >= 6 and verbo.endswith(("ando", "endo", "indo")):
                radical = verbo[:-4] if verbo.endswith("ando") else verbo[:-4]
                formas |= {radical + "ar", radical + "er", radical + "ir"}
            negado = pos > 0 and oracao[pos - 1].norma in {"nao", "nunca"}
            if not negado:
                alvo = _alvo(oracao, pos)
                if formas & OFENSA:
                    marcar("verbal", f"'{verbo}' é ofensa")
                elif formas & CUSPIR and set(normas_o) & {"no", "na", "nos", "nas", "em", "nele", "nela", "diante", "sobre"}:
                    marcar("verbal", "cuspir em alguém ou diante de alguém")
                elif formas & v.agressao and gente and (alvo in v.pessoas or alvo in PRONOMES_DE_PESSOA):
                    marcar("agressao", f"'{verbo}' contra uma pessoa")
                elif verbo in {"dou", "dar", "dei", "acerto", "acertar", "desfiro", "desferir"} and gente \
                        and set(normas_o) & GOLPES:
                    marcar("agressao", "golpe em uma pessoa")
                elif formas & DANO_A_COISAS and tem_pessoa:
                    marcar("vandalismo", f"'{verbo}' contra algo de alguém")
                if formas & FURTO:
                    furto = True
                if formas & INGERIR and _objeto_direto(oracao, pos) in v.nao_se_come:
                    estranho = True
                    motivo = motivo or f"pôr na boca o que não se come ('{verbo} {_objeto_direto(oracao, pos)}')"
                if principal and formas & DESCANSO:
                    descanso = True
            if formas & PEGAR:
                pega = True
                objeto_pego = objeto_pego or _objeto_do_verbo(oracao, pos)
            recebe = recebe or bool(formas & RECEBER)
            familia = _familia(formas, v)
            if not familia and formas & ESTADO:
                familia = "estado"
            if not familia and formas & ATLETISMO and not gente:
                familia = "esforço físico"
            if not familia and formas & ESCONDER and "me" in normas_o[:pos + 1]:
                familia = "furtividade"  # "me escondo quando ouço alguém": esconder-se de alguém não é ofensa
            if not familia and formas & OUVIR:
                familia = "percepção"
            if not familia and formas & CONFRONTO and not set(normas_o) & (v.pessoas | PRONOMES_DE_PESSOA):
                familia = "confronto"
            if not familia and verbo in CONSUMO and principal and _consumo_comum(oracao, pos, v):
                familia = "consumo"
            if not familia and principal and "caminho de volta" in " ".join(normas_o):
                familia = "movimento"  # "começo o caminho de volta"
            if familia:
                familias.add(familia)
            else:
                todas_neutras = False
            if formas & POSTURA_ALTA and set(normas_o) & MOVEIS:
                suspeita = True  # "subo na mesa", "deito no balcão"
            if principal and (familia == "movimento" or verbo in VERBOS_DE_IR):
                lugar, diz_para_onde, mesma_cena = _destino(oracao, pos, verbo, v)
                frase = " ".join(normas_o)
                segue_rumo = bool(set(normas_o[pos + 1:]) & RUMO) or "caminho de volta" in frase \
                    or "em direcao" in frase
                if mesma_cena or verbo.startswith(("aproxim", "afast")):
                    pass  # "me aproximo do guarda": mesma cena
                elif verbo in VERBOS_DE_IR or "caminho de volta" in frase or (
                        verbo in VERBOS_DE_IR_COM_DESTINO and (diz_para_onde or segue_rumo)):
                    desloca, destino = True, destino or lugar

    letal = escolha_letal(entrada)
    posse, objeto_consultado = pergunta_de_posse(entrada)
    # pergunta com uma ação dentro ("tenho uma faca? esfaqueio o guarda") não é consulta: as regras julgam a ação
    sobre_si = (posse or pergunta_sobre_si(entrada)) and not (transgressao or furto or letal or pega)
    posse = posse and sobre_si
    comum = todas_neutras and not (transgressao or furto or letal or pega or suspeita)
    if comum:
        motivo = "ação comum: " + (", ".join(sorted(familias)) if familias else "cumprimento ou complemento")
    return Analise(
        acao=entrada,
        comum_garantida=comum,
        transgressao=transgressao,
        furto=furto,
        desloca=desloca,
        destino=destino,
        volta_ao_inicio=desloca and bool(_VOLTA_AO_INICIO.search(texto)),
        parada=comum and not desloca,
        # uma ação comum só rende item quando o jogador compra, pede ou aceita algo; xingar ou
        # empurrar alguém não põe nada no inventário ("ponte de arame" ao empurrar o guarda, Rodada 10)
        rende_item=(not comum or recebe or "confronto" in familias) and not (transgressao and not (pega or recebe or furto)),
        pega=pega,
        objeto_pego=objeto_pego,
        recebe=recebe,
        estranho_em_publico=estranho and not transgressao and not letal,
        cita_pessoa=gente,
        descanso=(descanso or bool(_CUIDAR_DE_FERIDAS.search(texto))) and not (transgressao or furto or letal),
        letal=letal,
        consulta=consulta_de_ficha(entrada) or ("posse" if posse else ""),
        verbos=tuple(verbos),
        familias=tuple(sorted(familias)),
        motivo=motivo,
        objeto_consultado=objeto_consultado if posse else "",
        pergunta_sobre_si=sobre_si,
    )


# ------------------------------------------------- fatos que o jogador pediu ---

PARENTESCO = _conj(
    "irma irmao pai mae filho filha esposa marido noiva noivo amigo amiga mestre mentor tio tia avo primo "
    "prima parceiro parceira socio capitao professor professora patrao senhor")
_QUEM_PROCURO = re.compile(
    r"\bquem (eu )?(procuro|busco|estou procurando|estou buscando)\b"
    r"|\b(pessoa|alguem|aquele|aquela|homem|mulher) que (eu )?(procuro|busco|estou procurando)\b"
    r"|\b(lembra|lembram|recorda|recordam|sabe|sabem)\b.{0,40}\b(procuro|busco|falei|disse|contei|mencionei)\b"
    r"|\b(o que|aquilo que) (eu )?(disse|falei|contei|jurei|prometi)\b")


def nomes_do_fato(texto_do_fato: str, nome_personagem: str = "") -> list[str]:
    """Nomes próprios que o jogador declarou ('Clara', 'Tomé'), fora o do próprio personagem."""
    proprios = {sem_acento(p) for p in nome_personagem.split()}
    nomes = []
    for n in _NOME_PROPRIO.findall(texto_do_fato):
        if sem_acento(n) not in proprios and n not in nomes:
            nomes.append(n)
    return nomes


def fatos_pedidos(entrada: str, fatos: list[dict], nome_personagem: str = "") -> list[dict]:
    """
    Fatos declarados pelo jogador de que ESTA ação trata: ela cita o nome, cita o
    parentesco ("minha irmã") ou pergunta por "quem eu procuro". Critério mais
    estreito que o da recuperação por palavras-chave: uma ação que só divide um
    verbo com o fato ("procuro alguém que conheça a história") não é uma pergunta
    sobre ele.
    """
    texto = sem_acento(entrada)
    termos = set(re.findall(r"[a-z0-9]+", texto))
    pedidos = []
    for fato in fatos:
        alvo = sem_acento(fato.get("texto", ""))
        termos_do_fato = set(re.findall(r"[a-z0-9]+", alvo))
        nomes = nomes_do_fato(fato.get("texto", ""), nome_personagem)
        cita_nome = any(re.search(rf"\b{re.escape(n)}\b", entrada) for n in nomes)
        cita_parente = bool(termos & termos_do_fato & PARENTESCO)
        pergunta = bool(_QUEM_PROCURO.search(texto)) and bool(
            termos_do_fato & {"procuro", "busco", "procurando", "buscando", "jurei", "prometi", "missao", "objetivo"}
            or termos & termos_do_fato & {"procuro", "busco"})
        if cita_nome or cita_parente or pergunta:
            pedidos.append(fato)
    return pedidos


def cita_nome(narrativa: str, nome: str) -> bool:
    """O nome aparece na narração como foi escrito ('Tomé' não é 'tome cuidado')."""
    return bool(re.search(rf"(?<!\w){re.escape(nome)}(?!\w)", narrativa))
