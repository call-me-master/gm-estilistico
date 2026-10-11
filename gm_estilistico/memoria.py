"""
Memória do mundo — o que o Agente v3 acrescenta ao v2
====================================================
O Agente v2 guarda a ficha, o lugar, o inventário, os fatos que o JOGADOR declarou e os últimos 3 turnos.
O que o MESTRE criou na história (as pessoas, o que elas disseram, o que o personagem fez com elas) só
voltava ao prompt enquanto estivesse nesses 3 turnos, ou por coincidência de palavras-chave.

Nas partidas longas da Rodada 12 (llama3, v2, 40 turnos), com o que saiu dessa janela:
- o capitão da vila, que já tinha falado com o personagem no turno 28, o recebe no 36 com "O que você quer
  aqui, forasteiro?";
- o velho que disse no turno 10 que Tomé "foi visto pela última vez próximo ao porto" (e no 12, que podia
  levar o personagem até ele) diz no 20: "O nome é familiar, mas não sei se é o mesmo homem";
- a história termina sem nunca voltar ao que o personagem buscava (o irmão desaparecido).

Este módulo tira das narrações, por regras e sem outro modelo (determinístico e explicável, como o resto
da camada simbólica):
1. PESSOAS: quem aparece, pelo nome ("Professor Jorge") ou pelo papel ("o capitão da vila", "o homem idoso e
   barbudo"); onde e quando; o que disse (as falas entre aspas, atribuídas a quem fala); e o que o
   personagem fez com ela (o julgamento das regras: agrediu, ofendeu, admirou);
2. OBJETIVO: o que o jogador disse que o personagem busca, para a Jornada conduzir a história até isso.
A crônica (por onde ele passou, o que aconteceu de marcante) é montada no agente_v3.py, com as decisões das
regras de cada turno.

Na dúvida, fica de fora: "o homem", sem nada que o distinga, não vira pessoa nova (pode ser qualquer um); "era
um pescador" descreve alguém, não põe ninguém na cena; uma fala só é atribuída quando a frase diz quem fala,
ou quando só uma pessoa apareceu até ali na cena.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field

from .estado import PALAVRAS_COMUNS, normalizar_texto, palavras_chave

# ------------------------------------------------------------------ léxico ---
# Papéis (núcleo do nome de quem aparece), sem acento e no singular: o plural é grupo, não pessoa. Parentesco
# fica de fora ("seu irmão, Tomé" é o irmão que o personagem procura, não alguém na cena).
PAPEIS_GENERICOS = frozenset(
    "homem mulher rapaz moca menino menina garoto garota crianca jovem velho velha idoso idosa senhor senhora "
    "figura sujeito individuo".split())
PAPEIS_ESPECIFICOS = frozenset(
    "guarda soldado sentinela capitao capita sargento tenente comandante barman bartender taverneiro "
    "taverneira taberneiro taberneira estalajadeiro estalajadeira dono dona proprietario proprietaria lojista "
    "vendedor vendedora mercador mercadora comerciante pescador pescadora marinheiro marinheira morador moradora "
    "aldeao aldea campones camponesa padre sacerdote sacerdotisa monge monja freira frade abade abadessa "
    "professor professora medico medica curandeiro curandeira bibliotecario bibliotecaria viajante mendigo "
    "mendiga bardo ferreiro ferreira cozinheiro cozinheira criado criada mago maga feiticeiro feiticeira bruxo "
    "bruxa druida cavaleiro mercenario mercenaria ladrao ladra cacador cacadora erudito erudita estudioso "
    "estudiosa arqueologo arqueologa guardiao guardia prefeito prefeita rei rainha principe princesa nobre "
    "lorde dama xama recepcionista empregado empregada policial hacker atendente motorista informante "
    "traficante executivo executiva mecanico mecanica enfermeiro enfermeira escriba alquimista artesao artesa "
    "coveiro coveira carcereiro carcereira juiz juiza conselheiro conselheira chefe lider aprendiz eremita "
    "peregrino peregrina cigano cigana vidente sabio sabia anciao ancia patrulheiro batedor mensageiro "
    "mensageira cocheiro barqueiro faroleiro faroleira capelao inquisidor detetive inspetor inspetora delegado "
    "delegada contrabandista bandido bandida pirata cultista sectario guerreiro guerreira arqueiro arqueira "
    "clerigo paladino garcom garconete seguranca mordomo governanta".split())
PAPEIS = PAPEIS_GENERICOS | PAPEIS_ESPECIFICOS
# títulos que se escrevem junto do nome ("Professor Jorge", "o capitão Hara", "a senhora Olímpia")
TITULOS = frozenset(
    "capitao capita professor professora padre frei madre irma mestre mestra dona seu senhor senhora doutor "
    "doutora sargento tenente comandante lorde lady sir dom".split())
_ANTES_DO_PAPEL = frozenset(
    "velho velha jovem misterioso misteriosa idoso idosa alto alta magro magra gordo gorda pequeno pequena "
    "corpulento corpulenta estranho estranha pobre".split())
_DEPOIS_DO_PAPEL = frozenset(
    "velho velha idoso idosa jovem barbudo barbuda careca cego cega manco manca alto alta baixo baixa magro "
    "magra gordo gorda corpulento corpulenta encapuzado encapuzada mascarado mascarada ferido ferida palido "
    "palida ruivo ruiva loiro loira moreno morena grisalho grisalha desconfiado desconfiada nervoso nervosa "
    "cansado cansada misterioso misteriosa sentado sentada encostado encostada ajoelhado ajoelhada maltrapilho "
    "maltrapilha armado armada sozinho sozinha solitario solitaria tatuado tatuada robusto robusta franzino "
    "franzina enrugado enrugada sorridente".split())
# o que alguém está fazendo e que o identifica na cena ("o homem bebendo sozinho"); "olhando", "sorrindo"
# mudam a cada frase e não identificam ninguém
_GERUNDIOS_QUE_IDENTIFICAM = frozenset(
    "bebendo fumando dormindo cochilando rezando lendo escrevendo cantando tocando pescando costurando varrendo "
    "limpando afiando cozinhando mendigando tricotando".split())
# postura e o que está fazendo: distinguem "o homem sentado" de outro homem, mas não um barman de outro barman
_POSTURA = frozenset("sentado sentada encostado encostada ajoelhado ajoelhada sozinho sozinha".split()) | \
    _GERUNDIOS_QUE_IDENTIFICAM
# "de ..." que distingue alguém: "de meia-idade", "de capuz", "de barba branca"
_DE_TRACO = frozenset(
    "meia capuz barba bigode cabelo cabelos olhos oculos chapeu manto capa armadura uniforme terno jaleco avental "
    "preto preta branco branca cinza vermelho vermelha azul verde".split())
_DE_TRACO_SEGUNDA = frozenset(
    "idade branca branco grisalha grisalho longa longo azuis verdes escuros claros negra negro ruiva preta preto".split())
# "da/do ..." que diz de onde é: "o capitão da vila", "o dono da taverna", "o guarda do portão"
_DE_LUGAR = frozenset(
    "vila cidade aldeia porto taverna estalagem torre farol templo igreja castelo mercado loja bar portao muralha "
    "cais praca fortaleza mosteiro biblioteca clinica corporacao rua bairro clube banco delegacia prisao "
    "ruinas cripta floresta selva montanha ilha rio lago mar estacao hotel penthouse feira palacio forte acampamento "
    "caravana navio barco cemiterio capela convento universidade escola hospital oficina ferraria cozinha "
    "estabulo moinho ponte fronteira reino tribo seita ordem guilda gangue cartel".split())
# quem vem depois destes está na cena; depois de "do/da" ("a casa do pescador") quase sempre não está
_DETERMINANTES = frozenset("o a um uma ao pelo pela no na num numa este esta esse essa aquele aquela".split())
_SEM_PREPOSICAO = {"ao": "o", "pelo": "o", "no": "o", "num": "um", "pela": "a", "na": "a", "numa": "uma"}
# "era um pescador", "parece ter sido o guardião": descreve alguém, não é uma pessoa nova na cena
_COPULAS = frozenset("é era eram foi foram sou és seja sejam ser sido fosse fossem será serão parece parecem "
                     "pareceu virou tornou-se torna-se vira como".split())

_VERBOS_DE_FALA = frozenset(
    "diz disse dizendo pergunta perguntou perguntando responde respondeu respondendo sussurra sussurrou murmura "
    "murmurou grita gritou fala falou explica explicou continua continuou acrescenta acrescentou completa "
    "completou insiste insistiu avisa avisou adverte advertiu comenta comentou exclama exclamou retruca retrucou "
    "conta contou revela revelou declara declarou anuncia anunciou resmunga resmungou rosna rosnou sibila repete "
    "repetiu implora implorou pede pediu ordena ordenou garante garantiu confessa confessou admite admitiu "
    "alerta alertou interrompe interrompeu grunhe grunhiu concorda concordou sugere sugeriu esclarece "
    "esclareceu acrescentando".split())

# palavras com maiúscula que não são nome de ninguém (começo de fala, interjeições, pronomes, rótulos)
_NAO_E_NOME = frozenset(normalizar_texto(p) for p in (
    "Você Vocês Voce Ele Ela Eles Elas Eu Nós Mas Sim Não Isso Isto Este Esta Esse Essa Aqui Ali Bem Quem Que "
    "Então Agora Ainda Também Porque Por Para Com Sem Sua Seu Meu Minha Nosso Nossa Deus Ninguém Alguém Todos "
    "Talvez Cuidado Socorro Obrigado Obrigada Olá Oi Adeus Pare Espere Venha Vamos Siga Olhe Escute Ouça Rápido "
    "Corra Fuja Saia Entre Claro Certo Nunca Sempre Muito Pouco Nada Tudo Algo Onde Quando Como Qual Quais "
    "Quanto Hoje Ontem Amanhã Noite Dia Investigador Forasteiro Forasteira Mestre Jogador Personagem Uma Um O A "
    "Os As De Do Da E Ou Se "
    # advérbios e conjunções que abrem a frase antes de uma vírgula ("Súbito, a figura se vira": Rodada 14, o
    # "Súbito" virou gente na memória e o modelo o pôs na história como personagem)
    "Súbito Logo Depois Antes Assim Porém Contudo Todavia Entretanto Afinal Enfim Lá Dentro Fora Perto Longe Atrás "
    "Adiante Acima Abaixo Enquanto Embora Apesar Mesmo Já Até Ah Oh Ei Hum Bom Pronto Olha Veja Calma Silêncio "
    "Atenção Rápida Devagar Agora Aí Cá Tarde Cedo Primeiro Finalmente"
).split())

_NOME = r"[A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõçà]{1,20}"
# quem fala dá o próprio nome: "Eu sou o Professor Jorge", "me chamo Lia", "meu nome é João da Silva"
_APRESENTACAO = re.compile(
    rf"\b(?:[Ee]u\s+sou|[Mm]e\s+chamo|[Mm]eu\s+nome\s+é|[Cc]hamam-me|[Pp]ode\s+me\s+chamar\s+de)\s+"
    rf"(?:(?:o|a)\s+)?(?P<nome>{_NOME}(?:\s+(?:de|da|do|dos|das)\s+{_NOME}|\s+{_NOME})?)")
# o narrador dá o nome: "um homem chamado Malakar", "conhecida como Mãe Rosa", "se apresenta como Régis"
_CHAMADO = re.compile(
    rf"\b(?:chamad[oa]|conhecid[oa]\s+como|se\s+apresenta\s+como|apresenta-se\s+como)\s+(?:(?:o|a)\s+)?"
    rf"(?P<nome>{_NOME}(?:\s+{_NOME})?)")
_PALAVRA = re.compile(r"[\wÀ-ÿ]+(?:-[\wÀ-ÿ]+)*|[^\w\s]", re.UNICODE)

MAX_FALAS_POR_PESSOA = 24  # no estado; no prompt vão no máximo 2 (a que mais fala do assunto da ação e a última)
TAMANHO_MAX_FALA = 240
MAX_PESSOAS = 40
# A COMPANHIA: quem a narração (ou a ação) mostra indo junto com o personagem passa a acompanhá-lo; acaba quando
# a cena a deixa para trás, ela se despede ou morre, ou depois de tantos turnos sem a narração a mostrar junto
JANELA_DA_COMPANHIA = 6


# ------------------------------------------------------------ dados ---

@dataclass
class Pessoa:
    id: int
    rotulo: str  # a descrição mais completa que a narração usou: "o homem idoso e barbudo"
    nucleo: str  # o papel, sem acento: "homem", "capitao", "professor" ('' se só se sabe o nome)
    nome: str = ""  # nome próprio, quando a história deu um ("Professor Jorge")
    tracos: list[str] = field(default_factory=list)  # o que a distingue: ["barbudo", "idoso"]
    origem: str = ""  # "da vila", "da taverna"
    locais: list[str] = field(default_factory=list)
    primeiro: int = 0  # turnos em que apareceu (0 = abertura)
    ultimo: int = 0
    falas: list[dict] = field(default_factory=list)  # [{"n": turno, "texto": fala}], na ordem
    atos: list[dict] = field(default_factory=list)  # [{"n", "ato", "acao", "quem"}]: o que o personagem fez com ela
    conhece: list[str] = field(default_factory=list)  # personagens com quem já falou
    onde: str = ""  # onde a narração a mostrou por último (mesmo "a caminho"): é lá que ela ficou
    acompanha: int = 0  # turno em que passou a acompanhar o personagem (0 = não acompanha; ver "A COMPANHIA")
    junto: int = 0  # último turno em que a narração (ou a ação) a mostrou junto dele

    @property
    def chamada(self) -> str:
        """Como o prompt se refere a ela: "João (dono da taverna)", "Professor Jorge", "o capitão da vila"."""
        if not self.nome:
            return self.rotulo
        papel = _sem_artigo(self.rotulo)
        if papel and self.nucleo in PAPEIS_ESPECIFICOS and normalizar_texto(papel) not in normalizar_texto(self.nome) \
                and self.nucleo not in normalizar_texto(self.nome).split():
            return f"{self.nome} ({papel})"
        return self.nome


@dataclass
class Mencao:
    nucleo: str
    tracos: frozenset
    origem: str
    rotulo: str
    nome: str = ""
    inicio: int = 0  # posição (em palavras) no texto lido
    fim: int = 0


def _minusculo_sem_acento(texto: str) -> str:
    """Como normalizar_texto, mas mantendo a pontuação."""
    decomposto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def _sem_artigo(texto: str) -> str:
    return re.sub(r"^(o|a|um|uma|ao|pelo|pela|no|na|num|numa)\s+", "", (texto or "").strip(), flags=re.IGNORECASE)


def _palavras(texto: str) -> list[tuple[str, str]]:
    """[(como está escrito, sem acento e em minúsculas)]; a pontuação vira um item próprio."""
    return [(m.group(0), normalizar_texto(m.group(0)) if m.group(0)[0].isalnum() else m.group(0))
            for m in _PALAVRA.finditer(texto)]


def _parece_nome(bruto: str) -> bool:
    norma = normalizar_texto(bruto)
    # (advérbio em -mente não é nome: "Lentamente, o guarda se vira")
    return bool(re.fullmatch(_NOME, bruto)) and norma not in _NAO_E_NOME and not (len(norma) > 6 and norma.endswith("mente"))


def _sem_pontuacao(ps: list[tuple[str, str]], i: int) -> int:
    """Quantas palavras (sem contar a pontuação) vêm antes da posição i."""
    return sum(1 for bruto, _ in ps[:i] if bruto[:1].isalnum())


def _depois_de_copula(ps: list[tuple[str, str]], i: int) -> bool:
    """'era um pescador', 'parece ser o guardião', 'como um mendigo': descreve alguém, não põe ninguém na cena."""
    return i >= 1 and ps[i - 1][0].casefold() in _COPULAS


def _descricao(ps: list[tuple[str, str]], j: int) -> tuple[list[str], str, int]:
    """Traços e origem depois do papel em ps[j-1]: "idoso e barbudo", "de meia-idade", "da vila". -> (traços, origem, fim)"""
    normas = [n for _, n in ps]
    tracos: list[str] = []
    origem = ""
    k = j
    while k < len(ps):
        n = normas[k]
        if n in _DEPOIS_DO_PAPEL or (n in _GERUNDIOS_QUE_IDENTIFICAM and not tracos):
            tracos.append(n)
            k += 1
        elif n == "e" and ps[k][0] == "e" and k + 1 < len(ps) and normas[k + 1] in _DEPOIS_DO_PAPEL and tracos:
            k += 1
        elif n == "de" and k + 1 < len(ps) and normas[k + 1].split()[0] in _DE_TRACO:
            k2 = k + 2  # ("meia-idade" é uma palavra só, com o hífen)
            while k2 < len(ps) and (normas[k2] in _DE_TRACO_SEGUNDA or normas[k2] in _DE_TRACO) and k2 < k + 4:
                k2 += 1
            tracos.append("de " + " ".join(normas[k + 1:k2]))
            k = k2
        elif n in ("da", "do", "de", "das", "dos") and not origem and k + 1 < len(ps) and normas[k + 1] in _DE_LUGAR:
            origem = f"{n} {normas[k + 1]}"
            k += 2
        else:
            break
    return tracos, origem, k


def mencoes(texto: str, nomes_conhecidos: dict[str, int] | None = None) -> list[Mencao]:
    """
    Pessoas citadas num texto (quem chama deve tirar as falas antes): "o capitão da vila", "um homem idoso e
    barbudo", "o pescador João", "Professor Jorge", "João, o dono da taverna", e os nomes que a história já deu
    (nomes_conhecidos: nome sem acento -> id). Plural fica de fora: é grupo, não pessoa.
    """
    ps = _palavras(texto)
    normas = [n for _, n in ps]
    achadas: list[Mencao] = []
    usados: set[int] = set()
    i = 0
    while i < len(ps):
        bruto, norma = ps[i]
        # "Professor Jorge", "Capitão Hara": título com maiúscula seguido de nome
        if norma in TITULOS and bruto[:1].isupper() and i + 1 < len(ps) and _parece_nome(ps[i + 1][0]) \
                and normas[i + 1] not in TITULOS:
            fim = i + 2
            if fim < len(ps) and _parece_nome(ps[fim][0]) and normas[fim] not in TITULOS:
                fim += 1
            nome = " ".join(b for b, _ in ps[i:fim])
            achadas.append(Mencao(norma, frozenset(), "", nome, nome, i, fim))
            usados.update(range(i, fim))
            i = fim
            continue
        aposto = (i >= 1 and ps[i - 1][0] == "," and any(m.fim == i - 1 for m in achadas)
                  and norma in PAPEIS_ESPECIFICOS)  # "a senhora Olímpia, proprietária da taverna"
        if (norma in _DETERMINANTES and i + 1 < len(ps) and not _depois_de_copula(ps, i)) or aposto:
            j = i if aposto else i + 1
            antes: list[str] = []
            while j + 1 < len(ps) and normas[j] in _ANTES_DO_PAPEL and normas[j + 1] in PAPEIS:
                antes.append(normas[j])
                j += 1
            verbo_guardar = (normas[j:j + 1] == ["guarda"] and i >= 1 and normas[i - 1] == "e"
                             and normas[i] in ("o", "a"))  # "enxuga o copo e o guarda na prateleira"
            if j < len(ps) and normas[j] in PAPEIS and ps[j][0][:1].islower() and not verbo_guardar:
                nucleo = normas[j]
                tracos, origem, k = _descricao(ps, j + 1)
                tracos = antes + tracos
                if nucleo in PAPEIS_ESPECIFICOS:  # "o capitão da vila sentado" é o capitão da vila
                    tracos = [t for t in tracos if t not in _POSTURA]
                nome = ""
                # "o pescador João", "a senhora Olímpia"
                if k < len(ps) and _parece_nome(ps[k][0]):
                    nome = ps[k][0]
                    k += 1
                    if k < len(ps) and _parece_nome(ps[k][0]):
                        nome += " " + ps[k][0]
                        k += 1
                    if nucleo in TITULOS and nucleo in ("professor", "professora", "padre", "frei", "madre",
                                                       "mestre", "mestra", "dona", "doutor", "doutora", "capitao",
                                                       "capita", "sargento", "tenente", "comandante", "lorde", "dom"):
                        nome = f"{ps[j][0].capitalize()} {nome}"
                rotulo = " ".join(b for b, _ in ps[i:k] if b not in nome.split()).strip()
                # "ao barman", "pela velha": a preposição fica de fora do rótulo ("o barman", "a velha")
                rotulo = re.sub(r"^(ao|pelo|no|num|pela|na|numa)\b", lambda x: _SEM_PREPOSICAO[x.group(1).casefold()],
                                rotulo, flags=re.IGNORECASE)
                achadas.append(Mencao(nucleo, frozenset(tracos), origem, rotulo, nome, i, k))
                usados.update(range(i, k))
                i = k
                continue
        i += 1
    # aposto: "João, o dono da taverna" / "O velho pescador, Gabriel," / "o capitão da vila, um homem idoso," /
    # "a senhora Olímpia, proprietária da taverna": duas descrições da mesma pessoa viram uma menção só
    for m in list(achadas):
        if m not in achadas:
            continue
        tem_virgula = m.fim < len(ps) and ps[m.fim][0] == ","
        seguinte = next((o for o in achadas if o.inicio == m.fim + 1), None) if tem_virgula else None
        if seguinte is not None and (bool(m.nome) != bool(seguinte.nome)) and seguinte.nucleo in PAPEIS_ESPECIFICOS \
                and normas[seguinte.inicio] not in ("um", "uma"):
            com_nome, com_papel = (m, seguinte) if m.nome else (seguinte, m)
            m.nome = com_nome.nome
            m.nucleo, m.tracos, m.origem = com_papel.nucleo, frozenset(com_papel.tracos | m.tracos), com_papel.origem
            m.rotulo = com_papel.rotulo if com_papel.rotulo.split()[0].casefold() in ("o", "a") \
                else f"{'a' if com_papel.nucleo.endswith('a') else 'o'} {com_papel.rotulo}"
            m.fim = seguinte.fim
            achadas.remove(seguinte)
            continue
        if m.inicio >= 2 and ps[m.inicio - 1][0] == "," and not m.nome and _parece_nome(ps[m.inicio - 2][0]) \
                and (m.inicio - 2) not in usados:
            m.nome = ps[m.inicio - 2][0]
            continue
        depois = m.fim + 1
        if m.fim < len(ps) and ps[m.fim][0] == ",":
            if not m.nome and depois < len(ps) and _parece_nome(ps[depois][0]) and depois not in usados \
                    and (depois + 1 >= len(ps) or ps[depois + 1][0] in (",", ".", ";", "!", "?")):
                m.nome = ps[depois][0]
                continue
            seguinte = next((o for o in achadas if o.inicio == depois), None)
            if seguinte is not None and not seguinte.nome and normas[seguinte.inicio] in ("um", "uma") \
                    and seguinte.nucleo in PAPEIS_GENERICOS:
                # a segunda descrição é da mesma pessoa: os traços vão para a primeira
                m.tracos = frozenset(m.tracos | seguinte.tracos)
                achadas.remove(seguinte)
    # nomes que a história já deu, citados sozinhos ("Gabriel bebe sua cerveja", "Jorge sorri")
    if nomes_conhecidos:
        for i, (bruto, norma) in enumerate(ps):
            if i in usados or not _parece_nome(bruto):
                continue
            for nome in nomes_conhecidos:
                partes = nome.split()
                if normas[i:i + len(partes)] == partes or norma == partes[-1]:
                    fim = i + len(partes) if normas[i:i + len(partes)] == partes else i + 1
                    achadas.append(Mencao("", frozenset(), "", " ".join(b for b, _ in ps[i:fim]), nome, i, fim))
                    usados.update(range(i, fim))
                    break
    achadas.sort(key=lambda m: m.inicio)
    return achadas


# ---------------------------------------------------------- as falas ---

def falas(frase: str) -> list[tuple[int, int, str]]:
    """Trechos entre aspas de uma frase: [(início, fim, texto sem as aspas)]. Aspa sem par não abre fala."""
    pares = {'"': '"', "“": "”", "‘": "’", "'": "'"}
    saida: list[tuple[int, int, str]] = []
    i = 0
    while i < len(frase):
        c = frase[i]
        if c in pares and (c != "'" or i == 0 or not frase[i - 1].isalnum()):
            fecha = pares[c]
            j = i + 1
            while j < len(frase):
                if frase[j] == fecha and (fecha != "'" or j + 1 == len(frase) or not frase[j + 1].isalnum()):
                    break
                j += 1
            if j < len(frase) and j - i > 2:
                saida.append((i, j + 1, frase[i + 1:j].strip()))
                i = j + 1
                continue
        i += 1
    if not saida and frase.lstrip().startswith(("—", "–")):  # travessão: "— Quem é você? — pergunta o guarda."
        corpo = frase.lstrip()[1:]
        pedaco = re.split(r"\s[—–]\s", corpo, maxsplit=1)[0]
        inicio = len(frase) - len(frase.lstrip()) + 1
        saida.append((inicio - 1, inicio + len(pedaco), pedaco.strip()))
    return saida


def _fora_das_falas(frase: str, trechos: list[tuple[int, int, str]]) -> str:
    partes, inicio = [], 0
    for a, b, _ in trechos:
        partes.append(frase[inicio:a])
        partes.append(" ¶ ")  # marca o lugar da fala
        inicio = b
    partes.append(frase[inicio:])
    return "".join(partes)


# gente que a regra não sabe quem é: depois dela, "ele diz" não se refere a quem já estava em cena. ("outro" só
# conta como gente quando fala ou é o fim da frase: "outro acrescenta"; "o outro lado" e "outro barco" não.)
_GENTE_VAGA = re.compile(r"\b(um|uma) (deles|delas|dos|das)\b|\boutr[oa]s?\b(?= ?(,|$|acrescenta|diz|pergunta|"
                         r"responde|grita|murmura|completa|fala|comenta|retruca|sussurra|concorda))|"
                         r"\balguem\b|\buma voz\b|\b(os|as) (moradores|pessoas|clientes|pescadores|guardas|aldeoes|"
                         r"homens|mulheres|soldados|viajantes|fregueses)\b|\bmultidao\b")
# fala imaginada: "como se estivesse dizendo: '...'" (amostra conferida à mão, Rodada 12, llama3)
_IMAGINADO = re.compile(r"\bcomo se (estivesse|estivessem|quisesse|quisessem) (dizendo|perguntando|falando|dizer)\b|"
                        r"\bcomo se (dissesse|dissessem|perguntasse|falasse)\b")
# o que está entre aspas é algo escrito, não dito: "uma mensagem escrita: 'Siga o farol.'"
_ESCRITO = re.compile(r"\b(escrit[oa]s?|escreve|escreveu|mensage(m|ns)|inscri\w+|placa|bilhete|carta|cartaz|letreiro|"
                     r"pergaminho|gravad[oa]s?|le se|se le|pagina|diario|tela)\b")


# depois destas palavras, a pessoa citada é com quem se fala ou para quem se olha, não quem fala
_ANTES_DE_QUEM_RECEBE = frozenset("para pra a ao com de do da sobre contra pelo pela".split())
# "você" é o sujeito quando abre a oração: no começo, depois de vírgula, de conjunção ou de uma fala
_ANTES_DO_SUJEITO = frozenset(", e mas entao enquanto quando agora logo depois ainda assim ¶".split())
# entre "você" e o verbo de fala, estas palavras põem outro sujeito na oração ("você olha e ele diz", "e alguém grita")
_OUTRO_SUJEITO = frozenset("ele ela eles elas que alguem ninguem voz outro outra todos alguns algumas".split())


def _e_objeto(ps: list[str], m: Mencao) -> bool:
    """"para o guarda", "ao barman", "com a velha": a pessoa recebe a ação, não é quem fala."""
    return ps[m.inicio] in ("ao", "pelo", "pela", "no", "na", "num", "numa") or \
        (m.inicio >= 1 and ps[m.inicio - 1] in _ANTES_DE_QUEM_RECEBE)


def _voce_e_o_sujeito(ps: list[str], v: int, achadas: list[Mencao], brutos: list[str] | None = None) -> bool:
    """
    O verbo de fala na posição v tem "você" como sujeito, longe dele: "Você se aproxima do barman e diz",
    "Você olha para a velha e pergunta". Não vale se outra pessoa entra como sujeito no meio ("e ele diz",
    "o guarda, que responde", "Você olha em volta e o velho pergunta", "Vocês se olham, e Ana pergunta").
    """
    for i in range(v):
        if ps[i] in ("voce", "voces"):
            if i and ps[i - 1] not in _ANTES_DO_SUJEITO:
                return False  # "persuadir você", "vê você": objeto
            meio = ps[i + 1:v]
            sujeitos = [m for m in achadas if i < m.inicio < v and not _e_objeto(ps, m)]
            nomes = [k for k in range(i + 1, v) if brutos and _parece_nome(brutos[k])
                     and ps[k - 1] not in _ANTES_DE_QUEM_RECEBE and brutos[k - 1] not in (".", "!", "?", "¶")]
            return not (set(meio) & _OUTRO_SUJEITO) and not sujeitos and not nomes
    return False


def _quem_fala(fora: str, achadas: list[Mencao]) -> tuple[str, Mencao | None]:
    """
    Quem diz as falas desta frase: ("pessoa", menção) se a frase diz; ("voce", None) se é o personagem;
    ("pronome", None) se é "ele diz", "ela pergunta" (a última pessoa citada antes); ("", menção) se não há
    verbo de fala e só uma pessoa é citada; ("", None) se não dá para saber.
    """
    palavras = _palavras(fora)
    ps, brutos = [n for _, n in palavras], [b for b, _ in palavras]
    if _ESCRITO.search(" ".join(ps)):
        return "desconhecido", None  # o que está entre aspas é algo escrito: a mensagem na porta, a inscrição
    if _IMAGINADO.search(" ".join(ps)):
        return "desconhecido", None  # "olha para você como se estivesse dizendo: '...'": ninguém disse nada
    verbos = [i for i, n in enumerate(ps) if n in _VERBOS_DE_FALA]

    def voce_logo_antes(v: int) -> bool:  # "você diz", "', você responde"; "olha para você e diz" não
        return any(ps[i] in ("voce", "voces") and not (i and ps[i - 1] in _ANTES_DE_QUEM_RECEBE)
                   for i in range(max(0, v - 2), v))

    if verbos and not achadas and not any(voce_logo_antes(v) or (ps[v - 1:v] in (["ele"], ["ela"]))
                                          or ps[v + 1:v + 2] in (["ele"], ["ela"]) for v in verbos):
        # "Você se aproxima do velho e pergunta": o personagem; "Ele olha para você e diz": quem estava em cena;
        # "'Quem é você?', pergunta uma voz": alguém que a regra não sabe quem é
        if _voce_e_o_sujeito(ps, verbos[0], achadas, brutos):
            return "voce", None
        if ps[:1] in (["ele"], ["ela"]):
            return "pronome", None
        return "desconhecido", None
    for v in verbos:
        antes = ps[max(0, v - 2):v]
        if voce_logo_antes(v):
            return "voce", None
        perto_antes = [m for m in achadas if m.fim <= v and v - m.fim <= 6]
        if perto_antes and not _e_objeto(ps, perto_antes[-1]):
            return "pessoa", perto_antes[-1]
        perto_depois = [m for m in achadas if 0 < m.inicio - v <= 2]  # "— diz o guarda", "', diz o velho."
        if perto_depois:
            return "pessoa", perto_depois[0]
        if (antes and antes[-1] in ("ele", "ela")) or ps[v + 1:v + 2] in (["ele"], ["ela"]):
            return "pronome", None
        if perto_antes:
            # a pessoa citada logo antes RECEBE a fala ("olha para o barman e pergunta"): quem fala é o sujeito
            # da oração; se não há outro, fica a leitura antiga (é dela)
            if antes[-1:] != ["que"] and _voce_e_o_sujeito(ps, v, achadas, brutos):
                return "voce", None
            return "pessoa", perto_antes[-1]
    if len(achadas) == 1:
        m = achadas[0]
        objeto = m.inicio >= 1 and ps[m.inicio - 1] in _ANTES_DE_QUEM_RECEBE  # "olha para João e grita"
        if not objeto:
            return "", m
        if verbos and ps[:1] in (["ele"], ["ela"]):
            return "pronome", None  # "Ela olha para João, que está atrás dela, e grita: '...'"
    return "", None


def fala_do_personagem(frase: str) -> bool:
    """
    A frase (com as falas inteiras, como em agente.frases_com_falas) põe palavras na boca do personagem do
    jogador? "'Procuro meu irmão', você diz", "Você se aproxima do barman e pergunta: '...'".
    """
    trechos = falas(frase)
    if not trechos:
        return False
    fora = _fora_das_falas(frase, trechos)
    return _quem_fala(fora, mencoes(fora))[0] == "voce"


# ---------------------------------------------------------- a companhia ---
# Rodada 14b (llama3.2:3b, v4): duas pessoas viajaram com o personagem por quase toda a partida (Eva, numa de
# terror; Marta, a criada da torre, numa de fantasia), e a memória as dava como "ficou em X" a cada lugar novo. Só
# conta o que a frase diz com todas as letras (na dúvida, fica de fora): "Eva o segue", "Marta o puxa pela torre",
# "com Marta ao seu lado", "seguido pelo guarda", "você segue Eva e o médico pela porta", "você e Eva seguem", e as
# falas "me siga", "vamos para a ilha", "você precisa me levar com você". E o que a desfaz: "fica para trás", "se
# despede", "vai embora", "desaparece", "volta para a vila", a morte, e as falas "eu fico aqui", "não posso
# continuar", "adeus". (As marcas foram conferidas à mão nas 24 partidas longas das Rodadas 13 a 14d.)
_ADVERBIOS = (r"(?:(?:ainda|tambem|logo|entao|ja|agora|sempre|silenciosamente|lentamente|rapidamente|calmamente|"
              r"imediatamente|prontamente|apenas|so) )*")
_ANTES_DO_VERBO = _ADVERBIOS + r"(?:se (?:levanta|ergue|vira|volta)(?: e)? )?"
# ("continua a conversar com você" não é ir junto; "continua a caminhar ao seu lado" é)
_MOVIMENTO = (r"(?:(?:segue|seguem|acompanha|acompanham|vai|vem|caminha|anda|avanca|corre|desce|sobe|entra|sai|parte|"
              r"marcha|cavalga|atravessa|nada|rema|navega)|(?:continua|prossegue|segue) a (?:caminhar|andar|seguir|"
              r"avancar|correr|descer|subir|marchar|cavalgar|nadar|remar|navegar))"
              r"(?: (?:lentamente|silenciosamente|devagar|rapidamente|calmamente|tambem|sempre))?")
_VAI_DEPOIS_DO_SUJEITO = re.compile(
    "^" + _ANTES_DO_VERBO + r"(?:"
    r"(?:o|a|te|lhe) (?:segue|seguem|acompanha|acompanham)\b"
    r"|(?:segue|seguem|acompanha|acompanham) voce\b"
    rf"|{_MOVIMENTO} (?:com voce|ao seu lado|a seu lado|ao lado de voce|junto(?: (?:com|de|a) voce)?|"
    r"atras de voce|logo atras|bem atras|em seu encalco)\b"
    r"|(?:(?:o|a|te) (?:leva|conduz|guia|puxa)|(?:leva|conduz|guia) voce)(?: \w+){0,2}? "
    r"(?:em direcao|na direcao|ate|para|pelo|pela|por|rumo)\b)")
_FICA_DEPOIS_DO_SUJEITO = re.compile(
    "^" + _ANTES_DO_VERBO + r"(?:"
    r"(?:fica|ficam|permanece|permanecem) (?:para tras|aqui|ali|la|esperando|de guarda)\b"
    r"|(?:se despede|despede se|vai embora|foi embora|desaparece|desapareceu|some|sumiu|se separa|deixa voce|"
    r"abandona voce)\b"
    r"|(?:volta|retorna) (?:para|ao|a) (?!voce|se\b|\w+r\b)"  # ("volta a servir", "volta para você": não)
    r"|(?:morre|morreu|cai morto|cai morta|tomba morto|tomba morta|esta morto|esta morta|jaz)\b)")
# "você e Eva seguem", "Eva e você descem"
_JUNTOS = re.compile("^" + _ADVERBIOS + r"(?:se )?(?:seguem|caminham|avancam|partem|saem|entram|chegam|descem|sobem|"
                     r"atravessam|continuam|prosseguem|andam|correm|deixam|cruzam|voltam|retornam|vao|vem|dirigem|"
                     r"aproximam|embarcam|navegam|remam|fogem|escapam)\b")
_MOVIMENTO_NA_FRASE = re.compile(r"\b(?:caminh\w*|segue|seguir|avanc\w*|continua|prossegu\w*|anda|andar|corre|desce|sobe|"
                                 r"atravess\w*|entra|sai|parte|chega|cavalga|marcha|nada|rema|navega)\b")
_VAI_NA_FALA = re.compile(
    r"\b(?:vou com voce|irei com voce|vou junto|vou te acompanhar|vou acompanha l[oa]|te acompanho|acompanho voce|"
    r"eu te levo|te levo ate|venha comigo|vem comigo|siga me|me siga|me sigam|me acompanhe|me leve com voce|"
    r"me levar com voce|leve me com voce|vamos juntos|vamos juntas|vamos (?:para|ate|embora|encontrar|procurar)|"
    r"nao (?:posso|vou) (?:deixar|permitir) (?:que )?voce (?:va|ir|siga|seguir) sozinh[oa])\b")
_FICA_NA_FALA = re.compile(
    r"\b(?:fico aqui|eu fico|vou ficar aqui|nao posso ir|nao vou com voce|nao posso (?:te )?acompanhar|"
    r"nao posso continuar|siga sem mim|adeus)\b")


def _janela(ps: list[tuple[str, str]], i: int, n: int = 9) -> str:
    """As palavras depois da posição i, sem a pontuação do meio ("Eva, a criada, o segue"), até o fim da oração."""
    saida: list[str] = []
    for bruto, norma in ps[i:]:
        if bruto in (".", ";", "!", "?", "¶", ":"):
            break
        if bruto[:1].isalnum():
            saida.append(norma)
            if len(saida) >= n:
                break
    return " ".join(saida)


def _companhia_na_frase(palavras: list[tuple[str, str]], pessoas_da_frase: list, falante, trechos: list,
                        ultima_antes) -> list[tuple["Pessoa", str]]:
    """
    O que esta frase diz sobre quem vai junto com o personagem: [(pessoa, "vai" | "fica")]. palavras: a frase fora
    das falas (memoria._palavras); pessoas_da_frase: [(menção, pessoa)]; falante: quem diz as falas (ou None);
    ultima_antes: quem estava em foco antes da frase (para "Ela o segue").
    """
    normas = [n for _, n in palavras]
    marcas: list[tuple[Pessoa, str]] = []

    def depois_do_sujeito(p, fim: int) -> None:
        resto = _janela(palavras, fim)
        if _VAI_DEPOIS_DO_SUJEITO.search(resto):
            marcas.append((p, "vai"))
        elif _FICA_DEPOIS_DO_SUJEITO.search(resto):
            marcas.append((p, "fica"))

    # "Ela o segue", "Ele se despede": quem estava em foco
    primeira = next((i for i, (b, _) in enumerate(palavras) if b[:1].isalnum()), None)
    if primeira is not None and normas[primeira] in ("ele", "ela") and ultima_antes is not None:
        depois_do_sujeito(ultima_antes, primeira + 1)
    brutos = [b for b, _ in palavras]
    achadas = [m for m, _ in pessoas_da_frase]
    seguida = None  # a menção anterior, se a frase a deu como seguida: "você segue Eva e o médico"
    for m, p in pessoas_da_frase:
        antes = [n for b, n in palavras[:m.inicio] if b[:1].isalnum()]
        entre = [n for b, n in palavras[seguida.fim:m.inicio] if b[:1].isalnum()] if seguida is not None else None
        verbo = m.inicio - 1
        # "você segue Eva", "você acompanha o velho" (você é o sujeito: "ela olha para você e segue o guarda", não)
        if entre == ["e"] or (verbo >= 0 and normas[verbo] in ("segue", "acompanha")
                              and _voce_e_o_sujeito(normas, verbo, achadas, brutos)):
            marcas.append((p, "vai"))
            seguida = m
            continue
        seguida = None
        # "você e Eva seguem" / "Eva e você descem"
        if antes[-2:] == ["voce", "e"] and _JUNTOS.search(_janela(palavras, m.fim)):
            marcas.append((p, "vai"))
            continue
        depois = _janela(palavras, m.fim)
        if depois.startswith("e voce ") and _JUNTOS.search(depois[len("e voce "):]):
            marcas.append((p, "vai"))
            continue
        # "com Marta ao seu lado", numa frase em que se caminha; "acompanhado de Eva"
        if antes[-1:] == ["com"] and re.match(r"(?:ao|a) seu lado\b", depois) and \
                _MOVIMENTO_NA_FRASE.search(" ".join(normas)):
            marcas.append((p, "vai"))
            continue
        # "acompanhado de Eva", "seguido pelo guarda" (o personagem, na voz passiva)
        if antes[-2:] in (["acompanhado", "de"], ["acompanhada", "de"], ["acompanhado", "por"], ["acompanhada", "por"],
                          ["seguido", "por"], ["seguida", "por"]) or antes[-1:] in (["seguido"], ["seguida"]):
            marcas.append((p, "vai"))
            seguida = m  # ("seguido pelo feiticeiro e pelo guardião")
            continue
        if not _e_objeto(normas, m):
            depois_do_sujeito(p, m.fim)
    # o que quem fala diz: "me siga", "vamos para a ilha"; "eu fico aqui", "adeus"
    if falante is not None and trechos:
        dito = normalizar_texto(" ".join(t for _, _, t in trechos))
        if _VAI_NA_FALA.search(dito):
            marcas.append((falante, "vai"))
        elif _FICA_NA_FALA.search(dito):
            marcas.append((falante, "fica"))
    return marcas


# ------------------------------------------------------------ registro ---

class RegistroDePessoas:
    """As pessoas da história (ver o texto no topo do arquivo). Vai no estado do mundo, como dicionários."""

    def __init__(self, pessoas: list[Pessoa] | None = None, foco: int = 0, foco_local: str = "") -> None:
        self.pessoas: list[Pessoa] = list(pessoas or [])
        # quem a última narração deixou em cena: é de quem se fala quando a próxima começa com "ele diz" ou
        # com uma fala sem dizer de quem ("'Os riscos? Há muitos riscos.'")
        self.foco, self.foco_local = foco, foco_local

    # ---- persistência
    def como_dict(self) -> dict:
        return {"pessoas": [asdict(p) for p in self.pessoas], "foco": self.foco, "foco_local": self.foco_local}

    @classmethod
    def de_dict(cls, dados: dict | None) -> "RegistroDePessoas":
        dados = dados if isinstance(dados, dict) else {}
        pessoas = []
        for d in dados.get("pessoas") or []:
            if isinstance(d, dict):
                try:
                    pessoas.append(Pessoa(**{k: v for k, v in d.items() if k in Pessoa.__dataclass_fields__}))
                except TypeError:
                    continue
        return cls(pessoas, int(dados.get("foco") or 0), str(dados.get("foco_local") or ""))

    # ---- quem é quem
    def nomes(self) -> dict[str, int]:
        return {normalizar_texto(p.nome): p.id for p in self.pessoas if p.nome}

    def por_id(self, pid: int) -> Pessoa | None:
        return next((p for p in self.pessoas if p.id == pid), None)

    @staticmethod
    def _compativel(p: Pessoa, m: Mencao, local: str = "") -> bool:
        """
        A menção pode ser desta pessoa? Mesmo papel, origem que não contradiz e traços compatíveis. Num papel
        específico, no mesmo lugar, os traços não separam ninguém: "o barman gordo e barbudo" e "o barman idoso
        e barbudo" da mesma taverna são o barman.
        """
        if m.nucleo != p.nucleo:
            return False
        if m.origem and p.origem and m.origem != p.origem:
            return False
        a, b = set(m.tracos), set(p.tracos)
        if not a or not b or a <= b or b <= a:
            return True
        return p.nucleo in PAPEIS_ESPECIFICOS and bool(local) and local in p.locais

    @staticmethod
    def _mesmo_nome(a: str, b: str) -> bool:
        na, nb = normalizar_texto(a).split(), normalizar_texto(b).split()
        return bool(na and nb) and (na == nb or na[-1] == nb[-1])

    def resolver(self, m: Mencao, local: str, n: int, criar: bool = True) -> Pessoa | None:
        """A pessoa desta menção: uma que já existe (mesmo nome; ou mesmo papel e traços compatíveis) ou uma nova."""
        if m.nome:
            for p in self.pessoas:
                if p.nome and self._mesmo_nome(p.nome, m.nome):
                    return p
        if not m.nome and m.nucleo in PAPEIS_GENERICOS and not m.tracos and not m.origem:
            # "o homem", sem mais nada: só pode ser quem a cena mostrou AQUI há pouco, e se for um só
            perto = [p for p in self.pessoas if p.nucleo == m.nucleo and local in p.locais and p.ultimo >= n - 3]
            return perto[0] if len(perto) == 1 else None
        candidatas = [p for p in self.pessoas if m.nucleo and self._compativel(p, m, local)]
        if m.nome:  # o papel que já existia ganhou um nome ("o pescador" -> "o pescador João")
            sem_nome = [p for p in candidatas if not p.nome and local in p.locais]
            if len(sem_nome) == 1:
                sem_nome[0].nome = m.nome
                return sem_nome[0]
            candidatas = []
        if len(candidatas) > 1:
            aqui = [p for p in candidatas if local in p.locais]
            candidatas = aqui or candidatas
        if len(candidatas) > 1 and m.tracos:
            melhor = max(len(set(m.tracos) & set(p.tracos)) for p in candidatas)
            candidatas = [p for p in candidatas if len(set(m.tracos) & set(p.tracos)) == melhor]
        if len(candidatas) > 1:
            recentes = sorted(candidatas, key=lambda p: -p.ultimo)
            if recentes[0].ultimo >= n - 1 > recentes[1].ultimo:
                candidatas = recentes[:1]
        if len(candidatas) == 1:
            p = candidatas[0]
            if len(m.tracos) > len(p.tracos) or (m.origem and not p.origem):  # fica a descrição mais completa
                p.tracos = sorted(set(p.tracos) | set(m.tracos))
                p.origem = p.origem or m.origem
                p.rotulo = m.rotulo or p.rotulo
            return p
        if candidatas or not criar or len(self.pessoas) >= MAX_PESSOAS:
            return None
        if not m.nome and not m.nucleo:
            return None
        p = Pessoa(id=max((q.id for q in self.pessoas), default=0) + 1, rotulo=m.rotulo or m.nome, nucleo=m.nucleo,
                   nome=m.nome, tracos=sorted(m.tracos), origem=m.origem, primeiro=n, ultimo=n)
        self.pessoas.append(p)
        return p

    @staticmethod
    def _visto(p: Pessoa, local: str, n: int) -> None:
        if n >= p.ultimo:
            p.onde = local
        p.ultimo = max(p.ultimo, n)
        if local and not local.startswith("a caminho") and local not in p.locais:
            p.locais.append(local)

    # ---- leitura de uma narração
    def observar(self, narrativa: str, n: int, local: str, quem_joga: str = "",
                 excluir: tuple[str, ...] = (), marcas: list | None = None) -> list[Pessoa]:
        """
        Lê a narração do turno n: quem aparece e o que cada um diz. `excluir`: nomes que não são de NPC (o
        personagem, os companheiros, os personagens dos outros jogadores, lugares e objetos com nome próprio).
        Devolve quem apareceu, na ordem. `marcas` (opcional, Agente v4): recebe o que a narração diz sobre quem
        vai junto com o personagem, [(pessoa, "vai" | "fica")]; a leitura em si não muda com ele.
        """
        from .agente import frases_com_falas  # (import tardio: agente.py não depende deste módulo)

        proibidos = {normalizar_texto(x) for x in excluir if x}
        proibidos |= {p for x in excluir for p in normalizar_texto(x).split() if len(p) > 3}
        vistos: list[Pessoa] = []
        # a última pessoa citada (para "ele diz"); no começo da narração, quem a anterior deixou em cena aqui
        em_cena = self.por_id(self.foco) if self.foco and self.foco_local == local else None
        ultima: Pessoa | None = em_cena

        def ver(p: Pessoa) -> None:
            self._visto(p, local, n)
            if p not in vistos:
                vistos.append(p)

        for frase in frases_com_falas(narrativa):
            trechos = falas(frase)
            fora = _fora_das_falas(frase, trechos)
            ultima_antes = ultima
            falante: Pessoa | None = None
            pessoas_da_frase: list[tuple[Mencao, Pessoa]] = []
            # quem a frase cita por último decide de quem é o "ele diz" seguinte; se é alguém que a regra não
            # sabe quem é ("um deles", "uma voz", "um homem" sem mais nada), fica sem dono
            ultimo_citado, posicao_do_ultimo = None, -1
            palavras_fora = _palavras(fora)
            for m in mencoes(fora, self.nomes()):
                if m.nome and _proibido(m.nome, proibidos):
                    continue
                p = self.resolver(m, local, n)
                if p is not None:
                    ver(p)
                    pessoas_da_frase.append((m, p))
                ultimo_citado, posicao_do_ultimo = p, _sem_pontuacao(palavras_fora, m.inicio)
            baixo = _minusculo_sem_acento(fora)  # (com a pontuação: "outro," é gente; "outro barco", não)
            vagas = [len(re.findall(r"\w+", baixo[:a.start()])) for a in _GENTE_VAGA.finditer(baixo)]
            sujeito_vago = (ultimo_citado is None and posicao_do_ultimo >= 0) or \
                bool(vagas and vagas[-1] > posicao_do_ultimo)
            # o narrador dá o nome: "um homem chamado Malakar"
            for achado in _CHAMADO.finditer(fora):
                nome = achado.group("nome")
                if not _parece_nome(nome.split()[0]) or _proibido(nome, proibidos):
                    continue
                posicao = len(_palavras(fora[:achado.start()]))
                antes = [p for mm, p in pessoas_da_frase if mm.fim <= posicao]
                if antes and not antes[-1].nome:
                    antes[-1].nome = nome
                elif not antes:
                    p = self.resolver(Mencao("", frozenset(), "", nome, nome), local, n)
                    if p is not None:
                        ver(p)
            if trechos:
                tipo, m = _quem_fala(fora, [m for m, _ in pessoas_da_frase])
                if m is not None:
                    falante = next(p for mm, p in pessoas_da_frase if mm is m)
                elif tipo == "pronome":
                    falante = ultima
                elif tipo == "" and not pessoas_da_frase:
                    # fala sem dizer de quem: a única pessoa da cena até aqui (ou a que a narração anterior deixou,
                    # se ninguém mais apareceu no meio)
                    falante = vistos[0] if len(vistos) == 1 and ultima is vistos[0] else (ultima if not vistos else None)
                if tipo not in ("voce", "desconhecido"):
                    for _, _, texto in trechos:
                        nome = _apresentacao(texto, proibidos)
                        if nome:
                            if falante is None:
                                falante = self.resolver(Mencao("", frozenset(), "", nome, nome), local, n)
                            elif not falante.nome:
                                outro = next((q for q in self.pessoas if q is not falante and q.nome
                                              and self._mesmo_nome(q.nome, nome)), None)
                                if outro is None:
                                    falante.nome = nome
                                else:
                                    falante = outro
                        if falante is not None:
                            ver(falante)
                            self._ouvir(falante, n, texto, quem_joga)
                if tipo in ("voce", "desconhecido"):
                    falante = None  # (as falas são do personagem, ou de quem a regra não sabe quem é)
            if marcas is not None:
                marcas += _companhia_na_frase(palavras_fora, pessoas_da_frase, falante, trechos, ultima_antes)
            if sujeito_vago:
                ultima = None  # "ele diz", depois de "um deles se aproxima", não é quem estava em cena antes
            elif ultimo_citado is not None:
                ultima = ultimo_citado
        self.foco, self.foco_local = (ultima.id, local) if ultima is not None else (0, "")
        return vistos

    def _ouvir(self, p: Pessoa, n: int, texto: str, quem_joga: str) -> None:
        """Guarda o que p disse no turno n. Várias falas do mesmo turno viram uma só ("pergunta e resposta")."""
        texto = " ".join(texto.split())
        if len(texto) < 4:
            return
        if quem_joga and quem_joga not in p.conhece:
            p.conhece.append(quem_joga)
        if p.falas and p.falas[-1]["n"] == n:
            if normalizar_texto(texto) in normalizar_texto(p.falas[-1]["texto"]):
                return
            anterior = p.falas[-1]["texto"].rstrip("…").rstrip()
            if anterior and anterior[-1] not in ".!?":
                anterior += "."
            texto = f"{anterior} {texto}"
            p.falas.pop()
        elif any(normalizar_texto(f["texto"]) == normalizar_texto(texto) for f in p.falas):
            return
        if len(texto) > TAMANHO_MAX_FALA:
            texto = texto[:TAMANHO_MAX_FALA].rsplit(" ", 1)[0] + "…"
        p.falas.append({"n": n, "texto": texto})
        if len(p.falas) > MAX_FALAS_POR_PESSOA:
            del p.falas[1]  # fica a primeira (quem é, o que quer) e as mais recentes

    # ---- o que o personagem fez
    def alvos(self, acao: str, local: str, presentes: list[Pessoa]) -> list[Pessoa]:
        """Pessoas que a ação do jogador cita ("ataco o guarda", "pergunto a Jorge"), entre as que estão por perto."""
        saida: list[Pessoa] = []
        for m in mencoes(acao, self.nomes()):
            if m.nome:
                p = next((q for q in self.pessoas if q.nome and self._mesmo_nome(q.nome, m.nome)), None)
            else:
                cands = [q for q in presentes if self._compativel(q, m, local)] or \
                        [q for q in self.pessoas if local in q.locais and self._compativel(q, m, local)]
                if len(cands) > 1:
                    cands = sorted(cands, key=lambda q: -q.ultimo)[:1] if cands[0].ultimo != cands[1].ultimo else []
                p = cands[0] if len(cands) == 1 else None
            if p is not None and p not in saida:
                saida.append(p)
        # "ataco o homem", "pergunto a ele": vale quem a cena acabou de mostrar, se é uma pessoa só
        if not saida and len(presentes) == 1 and re.search(r"\b(ele|ela|lhe|homem|mulher|velho|velha)\b",
                                                         normalizar_texto(acao)):
            saida = list(presentes)
        return saida

    # ---- quem vai junto com o personagem (Agente v4; ver "A COMPANHIA")
    def registrar_companhia(self, marcas: list[tuple[Pessoa, str]], n: int, vistos: list[Pessoa] = ()) -> None:
        """
        Aplica as marcas do turno n (na ordem: a última decide) e encerra a companhia de quem passou
        JANELA_DA_COMPANHIA turnos sem aparecer junto. Quem acompanha e aparece na narração (vistos) segue junto.
        """
        for p, tipo in marcas:
            if tipo == "vai":
                p.acompanha = p.acompanha or n
                p.junto = n
            else:
                p.acompanha = 0
        for p in self.pessoas:
            if p.acompanha and p in vistos:
                p.junto = max(p.junto, n)
            if p.acompanha and n - p.junto > JANELA_DA_COMPANHIA:
                p.acompanha = 0

    def acompanhantes(self) -> list[Pessoa]:
        return [p for p in self.pessoas if p.acompanha]

    def seguir(self, local: str) -> None:
        """Quem acompanha o personagem está onde ele está, mesmo que a narração deste turno não o tenha citado."""
        for p in self.acompanhantes():
            p.onde = local

    @staticmethod
    def registrar_ato(p: Pessoa, n: int, ato: str, acao: str, quem: str) -> None:
        p.atos.append({"n": n, "ato": ato, "acao": " ".join(acao.split())[:90], "quem": quem})
        del p.atos[:-3]

    # ---- o que vai ao prompt
    def relevantes(self, acao: str, local: str, n: int, assunto: set[str], limite: int = 4) -> list[Pessoa]:
        """
        Quem importa neste turno, nesta ordem: quem a ação cita; quem está neste lugar (a mais recente
        primeiro; quem acompanha o personagem está onde ele está); quem já disse algo sobre o assunto da ação
        (`assunto`: palavras-chave da ação e dos fatos que ela retoma), esteja onde estiver.
        """
        perto = [p for p in self.pessoas if (p.ultimo >= n - 2 and local in p.locais) or p.acompanha]
        citadas = self.alvos(acao, local, perto)
        aqui = sorted((p for p in self.pessoas if (local in p.locais or p.acompanha) and p not in citadas),
                      key=lambda p: (not p.acompanha, -p.ultimo))
        sobre: list[Pessoa] = []
        if assunto:
            for p in sorted(self.pessoas, key=lambda p: -p.ultimo):
                if p in citadas or p in aqui[:3]:
                    continue
                if any(assunto & raizes(f["texto"]) for f in p.falas):
                    sobre.append(p)
        return (citadas + aqui[:3] + sobre[:2])[:limite]


def marcas_da_acao(acao: str, alvos: list[Pessoa], acompanhantes: list[Pessoa]) -> list[tuple[Pessoa, str]]:
    """
    O que a ação do jogador diz sobre quem vai junto: "sigo o velho", "levo Eva comigo" -> ("vai"); "deixo Eva na
    taverna", "me despeço do pescador" -> ("fica"); "sigo sozinho" -> todos ficam. Só vale para a pessoa que é o
    objeto do verbo ("levo a carta ao velho" não leva o velho junto). alvos: as pessoas que a ação cita.
    """
    texto = normalizar_texto(acao)
    if re.search(r"\b(?:sigo|vou|continuo) sozinh[oa]\b", texto):
        return [(p, "fica") for p in acompanhantes]
    marcas: list[tuple[Pessoa, str]] = []
    for p in alvos:
        chave = normalizar_texto(p.nome).split()[-1] if p.nome else p.nucleo
        if not chave:
            continue
        objeto = rf"(?:(?:o|a|os|as) )?(?:\w+ )?{re.escape(chave)}\b"
        if re.search(rf"\b(?:deixo|abandono) {objeto}|\bdespeco d[oae]s? (?:\w+ )?{re.escape(chave)}\b|"
                     rf"\bmando {objeto}.*\b(?:embora|voltar|ficar)\b", texto):
            marcas.append((p, "fica"))
        elif re.search(rf"\b(?:sigo|acompanho|levo|trago|guio|conduzo) {objeto}", texto) or (
                re.search(r"\bcomigo\b", texto) and re.search(rf"\b{re.escape(chave)}\b", texto)):
            marcas.append((p, "vai"))
    return marcas


def raizes(texto: str) -> set[str]:
    """As palavras de conteúdo pelo começo ("procuro" e "procurando" -> "procu"): liga uma fala ao assunto da ação."""
    return {p[:5] for p in palavras_chave(texto) - PALAVRAS_COMUNS}


def _proibido(nome: str, proibidos: set[str]) -> bool:
    alvo = normalizar_texto(nome)
    return alvo in proibidos or any(p in proibidos for p in alvo.split() if p not in TITULOS)


def _apresentacao(fala: str, proibidos: set[str]) -> str:
    """O nome que quem fala dá a si mesmo ("Eu sou o Professor Jorge" -> "Professor Jorge"); '' se não dá."""
    achado = _APRESENTACAO.search(fala)
    if not achado:
        return ""
    nome = achado.group("nome").strip()
    primeira = nome.split()[0]
    if not _parece_nome(primeira) and normalizar_texto(primeira) not in TITULOS:
        return ""
    if normalizar_texto(nome) in TITULOS or _proibido(nome, proibidos):
        return ""
    return nome


# ------------------------------------------------------------- objetivo ---

_OBJETIVO = re.compile(
    r"\b(procuro|procurando|busco|buscando|vim (?:atr[áa]s|em busca)|quero encontrar|preciso encontrar|"
    r"minha miss[ãa]o|meu objetivo|jurei|prometi|vingar|vingan[çc]a|resgatar|salvar|encontrar (?:meu|minha))\b",
    re.IGNORECASE)


def objetivo_declarado(fatos: list[dict], historia: str = "") -> str:
    """
    O que o personagem busca, nas palavras do jogador: o primeiro fato declarado que fala disso ("procuro meu
    irmão, Tomé, desaparecido há semanas"), ou a frase da história do personagem que fala disso. '' se o
    jogador não disse.
    """
    for f in fatos:
        texto = str(f.get("texto", ""))
        achado = _OBJETIVO.search(texto)
        if achado:
            return _encurtar(texto[achado.start():].strip().rstrip(".!"), 140)
    for frase in re.split(r"(?<=[.!?])\s+", historia or ""):
        if _OBJETIVO.search(frase):
            return _encurtar(frase.strip().rstrip(".!"), 140)
    return ""


def _encurtar(texto: str, limite: int) -> str:
    return texto if len(texto) <= limite else texto[:limite].rsplit(" ", 1)[0] + "…"
