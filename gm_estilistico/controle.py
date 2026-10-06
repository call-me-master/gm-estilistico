"""
Módulo de Controle (Parser e Loop de Jogo)
============================================
O "backend" descrito na Seção 3 da metodologia: recebe a entrada do
jogador, consulta o Módulo de Memória, formula um prompt estruturado
(incluindo o estado atual) e envia ao Módulo de Geração. Ao receber a
resposta, atualiza o Módulo de Memória e verifica a progressão na
Jornada do Herói (Módulo de Estrutura) — fechando o ciclo descrito na
Seção 2.3: Ação do Jogador -> Motor de Jogo -> Gerenciador de Estado ->
Interação Futura.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

from .cenarios import CENARIOS_PADRAO
from .estado import (
    PALAVRAS_COMUNS,
    Companheiro,
    nucleo_do_local,
    TAMANHO_MAX_ITEM,
    Cenario,
    EstadoDoMundo,
    mesmo_local,
    normalizar_texto,
    palavras_chave,
)
from .geracao import ModuloDeGeracao, RespostaGeracao
from .narrativa import GrafoDaJornada
from .sistemas import (
    CYBERPUNK,
    FANTASIA,
    MAX_COMPANHEIROS,
    TERROR,
    Teste,
    ficha_de_companheiro,
    teste_da_acao,
    teste_de_sanidade,
)

# Regra do jogo aplicada pelo controle, não pelo LLM: nenhum turno tira
# (ou devolve) mais do que isto de Vida ou Sanidade.
LIMITE_VIDA_SANIDADE_POR_TURNO = 5
# Quantas vezes o controle pede ao modelo para reescrever um turno que
# violou uma regra (ex.: o jogador "criou" um objeto). 1 = uma segunda chance.
MAX_REGENERACOES = 1
# Partida livre de 01/10/2026: punições de reputação dobrando a cada turno. Teto por turno.
LIMITE_REPUTACAO_POR_TURNO = 20
# Turnos seguidos de hostilidade (reputação negativa) depois dos quais o mundo precisa AGIR
# (mesma partida: 9 turnos de "o guarda permanece impassível" com reputação -1285).
TURNOS_HOSTIS_ATE_ESCALAR = 2
REPUTACAO_HOSTIL = -50

# Valores que o modelo usa para dizer "nada" e que não são itens nem objetos.
VALORES_VAZIOS = {"vazio", "nenhum", "nenhuma", "nada", "nenhum registrado", "nenhum item", "none", "n a"}

NEGACOES = {"nao", "nenhum", "nenhuma", "nada", "sem", "nunca", "jamais"}

# Verbos de "pegar" (1ª pessoa, como o jogador digita) que disparam o aviso prévio.
VERBOS_DE_PEGAR = re.compile(
    r"\b(pego|pegar|apanho|agarro|guardo|recolho|levo|puxo|empunho|seguro|coleto|roubo)\b"
)
# Palavras que aparecem junto de "pego ..." mas não são o objeto.
PALAVRAS_NAO_OBJETO = {
    "pego", "pegar", "apanho", "agarro", "guardo", "recolho", "levo", "puxo", "empunho", "seguro",
    "coleto", "roubo", "minha", "minhas", "meus", "frente", "atras", "lado", "cima", "baixo",
    "perto", "longe", "dentro", "fora", "chao", "bolso", "mochila", "inventario", "maos", "agora",
    "entao", "rapidamente", "cuidado", "tudo", "isso", "aquilo", "este", "esta", "esse", "essa",
    "aqui", "para", "pela", "pelo", "sobre", "debaixo", "embaixo", "enquanto", "depois", "antes",
    "volta", "direita", "esquerda", "coisa", "algo", "alguma", "algum", "mesmo", "tambem",
}

# O prompt do Mestre é montado por partes: a introdução e as regras da ficha
# mudam com o estilo; as regras de coerência (estado, objetos) são as mesmas.
_INTRO_TERROR = (
    "Você é o Mestre de Jogo (GM) de um RPG de terror cósmico. O cenário, "
    "o local atual, a ficha do personagem e os turnos anteriores estão no "
    "estado do mundo. Narre em segunda pessoa, tom sombrio e atmosférico, "
    "seguindo o estilo do gênero (Fase 2 da metodologia: modelo ajustado "
    "por fine-tuning sobre um corpus do gênero). "
)
_INTRO_FANTASIA = (
    "Você é o Mestre de Jogo (GM) de um RPG de espada e feitiçaria (fantasia "
    "de aventura: ruínas, feiticeiros, monstros, combate e tesouros). O cenário, "
    "o local atual, a ficha do personagem e os turnos anteriores estão no "
    "estado do mundo. Narre em segunda pessoa, com ação direta, vigorosa e "
    "visual, seguindo o estilo do gênero. "
)
_INTRO_CYBERPUNK = (
    "Você é o Mestre de Jogo (GM) de um RPG cyberpunk (megacidade, corporações, "
    "hackers, implantes e crime). O cenário, o local atual, a ficha do personagem "
    "e os turnos anteriores estão no estado do mundo. Narre em segunda pessoa, em "
    "tom noir, seco e urbano, seguindo o estilo do gênero. "
)
_CONTINUIDADE = (
    "Continue a partir do "
    "último turno: mantenha o LOCAL ATUAL e o clima coerentes — só mude "
    "de lugar quando a ação do jogador levar a isso, e então registre o "
    "novo local — e nunca contradiga eventos ou status já registrados. "
)
_ATRIBUTOS_TERROR = (
    "Considere os atributos da ficha ao narrar o resultado de ações "
    "arriscadas (Força: ações físicas; Agilidade: esquiva e furtividade; "
    "Intelecto: investigar e resistir ao horror).\n\n"
)
_ATRIBUTOS_FANTASIA = (
    "Considere a classe e os atributos da ficha ao narrar (Força: atacar e "
    "arrombar; Destreza: esquiva, furtividade e arcos; Constituição: resistir; "
    "Inteligência: investigar e magia; Sabedoria: perceber e rastrear; "
    "Carisma: convencer e intimidar).\n\n"
)
_ATRIBUTOS_CYBERPUNK = (
    "Considere o papel e os atributos da ficha ao narrar (Corpo: brigar, arrombar "
    "e aguentar; Reflexos: atirar, esquivar, furtividade e pilotar; Técnica: "
    "invadir sistemas, consertar e tratar ferimentos; Atitude: convencer, blefar "
    "e intimidar).\n\n"
)
_REGRAS_DE_ESTADO = (
    "Critério para atualizar o estado: só inclua uma entrada em "
    "atualizacoes_de_estado quando a ação do jogador tiver uma "
    "consequência clara e direta (um gesto chocante, uma ofensa, um "
    "gesto generoso, roubar algo). Ações neutras — cumprimentar, "
    "observar, perguntar, caminhar — não têm consequência; devolva a "
    "lista vazia. Na dúvida, não atualize. Exemplo: se o jogador disser "
    "apenas 'olá' ou 'eu observo a taverna', a lista fica vazia; se ele "
    "morder uma pedra à mesa na frente de todos, isso É chocante o "
    "suficiente para reduzir a reputação social.\n\n"
    "O estado do mundo informado JÁ inclui as consequências dos eventos "
    "passados: nunca repita uma atualização por um evento já registrado "
    "em 'Últimos eventos'; atualize apenas pela ação atual. Só adicione "
    "itens ao inventário quando o jogador pegar, comprar ou receber algo "
    "explicitamente, e só remova itens que estejam no inventário.\n\n"
    "Objetos: quando a narração mostrar um objeto que pode ser pego, "
    "registre-o em objeto_no_local. O jogador NÃO cria objetos só por "
    "mencioná-los: o personagem só pode pegar o que está em 'Objetos no "
    "local' ou já apareceu na narração; se ele tentar pegar algo que não "
    "existe ali, narre que procura e não encontra.\n\n"
)
_FICHA_TERROR = (
    "Ficha: se a narração descrever um ferimento, inclua 'vida' negativa "
    "(de -1 a -5); se descrever algo aterrador ou sobrenatural, inclua "
    "'sanidade' negativa (de -1 a -5). Não narre dano sem registrá-lo. "
    "Ações letais podem matar o personagem: se a narração descrever a morte, "
    "inclua 'morte' com a causa (a partida termina).\n\n"
)
_FICHA_FANTASIA = (
    "Ficha: os Pontos de Vida usam o campo 'vida'. Se a narração descrever um "
    "ferimento, inclua 'vida' negativa (de -1 a -5); uma cura concreta (poção, "
    "magia de cura, descanso) é 'vida' positiva. Não há Sanidade neste jogo: "
    "nunca use o campo 'sanidade'. Não narre dano sem registrá-lo. Ações "
    "letais podem matar o personagem: se a narração descrever a morte, "
    "inclua 'morte' com a causa (a partida termina).\n\n"
)
_FICHA_CYBERPUNK = (
    "Ficha: se a narração descrever um ferimento, inclua 'vida' negativa (de -1 "
    "a -5); uma cura concreta (kit médico, estimulante, descanso) é 'vida' "
    "positiva. Não há Sanidade neste jogo: nunca use o campo 'sanidade'. Não "
    "narre dano sem registrá-lo. Ações letais podem matar o personagem: se a "
    "narração descrever a morte, inclua 'morte' com a causa (a partida termina).\n\n"
)
_FINAL = (
    "A narração é a história, não a ficha: nunca cite termos de jogo (reputação, "
    "vida, sanidade, PV, pontos, atributos, testes, dados); mostre as consequências "
    "pela reação das pessoas e do lugar que já estão na cena (olhares, risos, "
    "cochichos, silêncio) — nunca escreva 'sua reputação cai'. As mudanças de estado vão só "
    "em atualizacoes_de_estado.\n\n"
    "Refira-se ao personagem sempre como 'você', nunca como 'o jogador'. "
    "Narre SEMPRE no tempo presente ('você entra', 'o guarda olha'), nunca no passado ('você entrou', "
    "'o guarda olhou'), em frases curtas e simples. "
    "Escreva SEMPRE em português do Brasil correto, nunca em inglês."
)

PROMPT_SISTEMA_PADRAO = _INTRO_TERROR + _CONTINUIDADE + _ATRIBUTOS_TERROR + _REGRAS_DE_ESTADO + _FICHA_TERROR + _FINAL
PROMPT_SISTEMA_FANTASIA = (
    _INTRO_FANTASIA + _CONTINUIDADE + _ATRIBUTOS_FANTASIA + _REGRAS_DE_ESTADO + _FICHA_FANTASIA + _FINAL
)
PROMPT_SISTEMA_CYBERPUNK = (
    _INTRO_CYBERPUNK + _CONTINUIDADE + _ATRIBUTOS_CYBERPUNK + _REGRAS_DE_ESTADO + _FICHA_CYBERPUNK + _FINAL
)
PROMPTS_POR_SISTEMA = {TERROR: PROMPT_SISTEMA_PADRAO, FANTASIA: PROMPT_SISTEMA_FANTASIA,
                       CYBERPUNK: PROMPT_SISTEMA_CYBERPUNK}

# O jogador precisa PEDIR para alguém entrar no grupo (o modelo não recruta sozinho).
INTENCAO_DE_RECRUTAR = re.compile(
    r"(recrut|contrat|convid|junt[ae]|juntar|acompanh|party|grupo|equipe|crew|alia[dn]|companheir|"
    r"vir comigo|venha comigo|vem comigo|entrar (na|para) (minha|a minha|nossa))"
)

_PALAVRAS_INGLES = {"the", "you", "your", "and", "is", "are", "was", "of", "to", "he", "she", "his", "her", "with"}
_PALAVRAS_PORTUGUES = {"o", "a", "os", "as", "você", "voce", "e", "de", "do", "da", "que", "com", "um", "uma", "seu", "sua"}


_MORTE_NARRADA = re.compile(
    r"\bvoc[êe] (est[áa]|estava|foi|[ée]) mort[oa]\b(?!\s+de\b)"   # "você está morto" (não "morto de cansaço")
    r"|\bvoc[êe] morre(u)?\b"
    r"|\bsua vida (chega ao fim|termina|se apaga|se extingue)\b"
    r"|\bvoc[êe] (d[áa]|deu) (o )?seu [úu]ltimo suspiro\b",
    re.IGNORECASE,
)


# O jogador decide que o personagem tira a própria vida (escolha sobre a história dele).
# Partida livre de 01/10/2026: o jogador tentou isso por 5 turnos e o Mestre ignorou.
_ESCOLHA_LETAL = re.compile(
    r"\bme (mato|matar|enforco|enforcar|apunhalo)\b"
    r"|\b(corto|cortar|rasgo|abro) (a |o |os )?(minha |meu |meus )?(propria |própria )?(garganta|pulsos?|pesco[çc]o)\b"
    r"|\b(finalizo|finalizar|termino|terminar|encerro|encerrar|acabo com|acabar com|tiro|tirar) (a )?minha (propria |própria )?vida\b"
    r"|\bat[ée] (eu )?morrer\b"
    r"|\bme (jogo|atiro) (da|do|de|no|na) .{0,30}(abismo|penhasco|torre|ponte|precip[íi]cio|telhado|muralha)\b",
    re.IGNORECASE,
)
def escolha_letal(entrada: str) -> bool:
    return bool(_ESCOLHA_LETAL.search(entrada))


def _frases(texto: str) -> list[str]:
    return [f for f in re.split(r"(?<=[.!?…])\s+", texto.strip()) if f]


def _ngramas(texto: str, n: int = 6) -> set[tuple[str, ...]]:
    p = normalizar_texto(texto).split()
    return {tuple(p[i:i + n]) for i in range(len(p) - n + 1)}


def repete_turnos_anteriores(narrativa: str, anteriores: list[str], limiar: float = 0.25) -> bool:
    """
    A narração copia trechos das narrações recentes? (fração dos 6-gramas já vistos).
    Partida livre de 01/10/2026: o llama3 repetiu o mesmo parágrafo do guarda em 9 turnos.
    """
    novos = _ngramas(narrativa)
    if not novos or not anteriores:
        return False
    vistos = set().union(*(_ngramas(a) for a in anteriores))
    return len(novos & vistos) / len(novos) >= limiar


def sem_frases_repetidas(narrativa: str, anteriores: list[str]) -> str:
    """Último recurso: tira as frases copiadas dos turnos anteriores (se sobrar alguma)."""
    vistos = set().union(*(_ngramas(a) for a in anteriores)) if anteriores else set()
    novas = [f for f in _frases(narrativa) if not (_ngramas(f) and len(_ngramas(f) & vistos) / len(_ngramas(f)) >= 0.5)]
    return " ".join(novas) if novas else narrativa


_NAO_E_MORTE = re.compile(
    r"\b(se|caso|quando|como se|quase|talvez|pens\w+ que|ach\w+ que|acredit\w+ que|diz\w* que|parec\w+ que|"
    r"imagin\w+ que|sonh\w+ que|tem\w+ que|medo de que|n[ãa]o)\b", re.IGNORECASE)
_FIGURADO = re.compile(r"\s+(de|por dentro|para (ele|ela|eles|elas|o mundo|todos))\b", re.IGNORECASE)


def narrativa_declara_morte(texto: str) -> bool:
    """A narração afirma que o personagem morreu (não só que corre risco de morrer)."""
    # só vale a voz do narrador: na partida de 02/10, a fala de um NPC ('eu pensei que você estava
    # morto') encerrou a partida no turno 32 com o personagem vivo
    sem_falas = re.sub(r"'[^']*'|\"[^\"]*\"|“[^”]*”", " ", texto)
    for frase in re.split(r"[.!?;]+", sem_falas):
        achado = _MORTE_NARRADA.search(frase)
        if not achado:
            continue
        # hipótese, crença ou sentido figurado não é morte: "se ficar, você morre", "pensam que você
        # está morto", "morreu de rir", "morto por dentro", "como se você estivesse morto"
        if _NAO_E_MORTE.search(frase[:achado.start()]) or _FIGURADO.match(frase[achado.end():]):
            continue
        return True
    return False


# ------------------------------------------- narração × resultado do dado ---
_FALHA = re.compile(
    r"\b(n[ãa]o (consegue|conseguiu|cede|se move|se mexe|abre|entende|acredita|funciona|adianta|alcança)"
    r"|falha\w*|fracass\w*|em v[ãa]o|erra|errou|escorrega\w*|sem sucesso|recusa\w*"
    r"|é descobert\w*|foi descobert\w*|percebe(m)? (você|sua presença)|nega|cai|caiu|tropeça\w*)\b",
    re.IGNORECASE,
)
_SUCESSO = re.compile(
    r"\b(consegue|conseguiu|cede|se abre|abre-se|com sucesso|aceita|compreende|decifra\w*|entende"
    r"|ultrapassa|alcança|despercebid\w*|obedece|concorda|deixa você passar|romp\w*|super(a|ou)"
    r"|aterriss\w*|cruz(a|ou))\b",
    re.IGNORECASE,
)


def coerencia_com_dado(narrativa: str, sucesso: bool, falha_do_estilo: re.Pattern | None = None,
                       sucesso_do_estilo: re.Pattern | None = None) -> bool | None:
    """
    Heurística: a narração indica falha ou sucesso? True se bate com o dado,
    False se contradiz, None se ambígua (indica as duas coisas ou nenhuma).
    Um estilo pode acrescentar as suas expressões ("acesso negado", "acesso liberado").
    """
    falha = bool(_FALHA.search(narrativa))
    # "você tenta decifrar" não é sucesso: tira o verbo que vem depois de "tenta"
    sem_tentativa = re.sub(r"\btent(a|ou|ando)\s+\S+", " ", _FALHA.sub(" ", narrativa), flags=re.IGNORECASE)
    exito = bool(_SUCESSO.search(sem_tentativa))
    if falha_do_estilo is not None:
        falha = falha or bool(falha_do_estilo.search(narrativa))
    if sucesso_do_estilo is not None:
        exito = exito or bool(sucesso_do_estilo.search(sem_tentativa))
    if falha == exito:
        return None
    return exito if sucesso else falha


def narra_em_terceira_pessoa(narrativa: str, nome: str) -> bool:
    """Rodada 6: o llama3.2 narrou "Kael tentou..." sem nenhum "você"."""
    palavras = normalizar_texto(narrativa).split()
    primeiro = normalizar_texto(nome).split()[:1]
    return bool(primeiro) and primeiro[0] in palavras and "voce" not in palavras


# Rodada 7 (01/10/2026): "você sente que sua reputação social está começando a baixar";
# "A reputação social em torno de você agora está em -20"; "a sanidade também não mudou".
_MECANICA_NA_NARRACAO = re.compile(
    r"\b(reputa[çc][ãa]o|sanidade|pontos de vida|PV|atributos?|dificuldade|rolagem|d20|d100|teste de)\b",
    re.IGNORECASE,
)


def narracao_cita_mecanica(narrativa: str) -> bool:
    """A narração fala da ficha (termos de jogo) em vez de mostrar a reação do mundo."""
    return bool(_MECANICA_NA_NARRACAO.search(narrativa))


# Rodada 10: narrações no passado ("O barman olhou para você") ou misturando tempos
# ("você notava ... enquanto você se mova"). O Mestre narra no presente.
_PASSADO = re.compile(
    r"\b(olhou|disse|respondeu|começou|sentiu|notou|notava|estava|estavam|havia|parecia|pareciam|ficou|viu|"
    r"perguntou|voltou|entrou|saiu|pegou|caiu|abriu|fechou|aproximou|levantou|virou|tentou|conseguiu|fez)\b",
    re.IGNORECASE,
)
_PRESENTE = re.compile(
    r"\b(olha|diz|responde|começa|sente|nota|está|estão|há|parece|parecem|fica|vê|pergunta|volta|entra|sai|"
    r"pega|cai|abre|fecha|aproxima|levanta|vira|tenta|consegue|faz)\b",
    re.IGNORECASE,
)


def narra_no_passado(narrativa: str) -> bool:
    """Heurística: fora das falas entre aspas, há 3 ou mais verbos no passado e eles são maioria."""
    sem_falas = re.sub(r"'[^']*'|\"[^\"]*\"|“[^”]*”", " ", narrativa)
    passado, presente = len(_PASSADO.findall(sem_falas)), len(_PRESENTE.findall(sem_falas))
    return passado >= 3 and passado > presente


def parece_ingles(texto: str) -> bool:
    """Heurística: mais palavras funcionais do inglês que do português (caso real: llama3 em 20/45 turnos)."""
    palavras = re.findall(r"[a-zà-ú']+", texto.lower())
    en = sum(p in _PALAVRAS_INGLES for p in palavras)
    pt = sum(p in _PALAVRAS_PORTUGUES for p in palavras)
    return en >= 5 and en > pt

INSTRUCAO_ABERTURA = (
    "(abertura da aventura) Descreva a cena de abertura no local atual do "
    "cenário, em 1-2 parágrafos, apresentando o ambiente e um primeiro "
    "sinal de que algo está errado. Não decida ações pelo personagem. "
    "Nas atualizações, registre apenas objeto_no_local: de 1 a 3 objetos "
    "que aparecem na cena e poderiam ser pegos."
)


@dataclass
class Turno:
    entrada_jogador: str
    narrativa_gerada: str
    atualizacoes_aplicadas: list[dict] = field(default_factory=list)
    etapa_da_jornada: str = ""
    # o que o LLM propôs (inclui propostas malformadas, descartadas pelo controle)
    atualizacoes_propostas: list[dict] = field(default_factory=list)
    # propostas vetadas por regra do jogo mesmo após a regeneração (ex.: objeto inventado)
    recusadas: list[dict] = field(default_factory=list)
    regenerado: bool = False  # o controle pediu ao modelo para reescrever o turno
    formato: str = "ok"  # "ok", "recuperado" (JSON cortado, salvo em parte) ou "texto"
    # testes de dados rolados pelo sistema neste turno (ação e/ou Sanidade)
    testes: list[dict] = field(default_factory=list)
    # --- registro para a comparação Agente v1 × v2 (ver agente.py) ---
    agente: str = "v1"
    motivos_reescrita: list[str] = field(default_factory=list)  # por que o turno foi reescrito
    consertos: list[str] = field(default_factory=list)  # v2: o que a regra arrumou sem chamar o modelo de novo
    julgamento: dict = field(default_factory=dict)  # v2: ato, ato do modelo e quem decidiu
    rascunho: str = ""  # v2: a 1ª narração, quando o turno foi reescrito (para ver o que a regra recusou)


class LoopDeJogo:
    def __init__(
        self,
        gerador: ModuloDeGeracao,
        estado: EstadoDoMundo | None = None,
        jornada: GrafoDaJornada | None = None,
        prompt_sistema: str | None = None,
        memoria_longa: bool = True,
        dados: bool = True,
        estruturar_jornada: bool = True,
        rng: random.Random | None = None,
        regras_de_cena: bool = True,
    ) -> None:
        """
        memoria_longa=False desliga a recuperação de turnos antigos (comparação na avaliação).
        dados=False desliga os testes de dados (a avaliação da Rodada 5 rodou sem eles).
        prompt_sistema=None usa o prompt do estilo da ficha (terror, fantasia ou cyberpunk).
        """
        self.gerador = gerador
        self.memoria_longa = memoria_longa
        self.dados = dados
        self.estruturar_jornada = estruturar_jornada  # False = Rodadas 1-7 (sem a etapa no prompt)
        self.rng = rng or random.Random()
        self._recusadas_no_turno: list[dict] = []
        self._narrativa_do_turno = ""
        self._turnos_hostis = 0  # turnos seguidos com perda de reputação
        # False = sem as regras da partida livre de 01/10 (teto de reputação, anti-repetição,
        # escalada e escolha letal), para a comparação antes × depois em avaliar.py
        self.regras_de_cena = regras_de_cena
        self.estado = estado or EstadoDoMundo()
        if not regras_de_cena:
            self.estado.limitar_reputacao = False
        # a jornada vive no estado (vai junto no salvar/carregar); um grafo passado explicitamente
        # só é usado quando o estado ainda não tem jornada (partida nova)
        if self.estado.jornada:
            self.jornada = GrafoDaJornada.de_dict(self.estado.jornada)
        else:
            self.jornada = jornada or GrafoDaJornada()
            self.estado.jornada = self.jornada.como_dict()
        sistema = self.estado.ficha.sistema
        self.prompt_sistema = prompt_sistema or PROMPTS_POR_SISTEMA.get(sistema, PROMPT_SISTEMA_PADRAO)
        if self.estado.cenario is None:  # sem escolha: a taverna (cenário da avaliação)
            self.estado.cenario = CENARIOS_PADRAO.get(sistema, CENARIOS_PADRAO[TERROR])
        if not self.estado.localizacao_atual:
            self.estado.localizacao_atual = self.estado.cenario.local_inicial

    def iniciar_cenario(self, cenario: Cenario) -> str:
        """Define o cenário escolhido e gera a cena de abertura (sem alterar o estado)."""
        self.estado.cenario = cenario
        self.estado.localizacao_atual = cenario.local_inicial
        resposta = self.gerador.gerar(
            prompt_sistema=self.prompt_sistema,
            contexto_estado=self.estado.resumo_para_prompt(),
            entrada_jogador=INSTRUCAO_ABERTURA,
        )
        # na abertura, só vale registrar objetos da cena
        self._aplicar_atualizacoes(
            [u for u in resposta.atualizacoes_de_estado if u.get("campo") == "objeto_no_local"]
        )
        self.estado.registrar_turno("(abertura)", resposta.narrativa)
        self.estado.historico_turnos[-1]["etapa"] = self.jornada.etapa_atual.value
        return resposta.narrativa

    def rolar_teste(self, entrada_jogador: str) -> list[dict]:
        """
        Rola o teste que a ação exige (lista vazia se não há risco). A interface
        chama isto ANTES de gerar, para animar o dado enquanto o modelo escreve,
        e repassa o resultado em processar_turno(..., testes_prontos=...).
        """
        if not self.dados or self.estado.fim_de_jogo:
            return []
        teste = teste_da_acao(self.estado.ficha, entrada_jogador, self.rng)
        return [teste.como_dict()] if teste else []

    def processar_turno(self, entrada_jogador: str, testes_prontos: list[dict] | None = None) -> Turno:
        if self.estado.fim_de_jogo:
            return Turno(
                entrada_jogador=entrada_jogador,
                narrativa_gerada="A história de seu personagem terminou. Comece uma nova partida.",
                etapa_da_jornada=self.jornada.etapa_atual.value,
            )
        contexto = self.estado.resumo_para_prompt(consulta=entrada_jogador, memoria_longa=self.memoria_longa)
        if self.estruturar_jornada:
            contexto += f"\n{self.jornada.instrucao_para_mestre()}"
        ausentes = self._objetos_citados_ausentes(entrada_jogador)
        if ausentes:
            # prevenção (antes de gerar): na Rodada 2, a narração afirmou que o
            # personagem pegou a espingarda inexistente mesmo sem propor o item
            lista = ", ".join(f"'{a}'" for a in ausentes)
            contexto += (
                f"\nNota do sistema: nada chamado {lista} foi mostrado neste local nem está no "
                "inventário. Se o personagem tentar pegá-lo, ele procura e não encontra."
            )
        # resolução simbólica: o sistema rola o dado, o modelo só narra o resultado
        testes = list(testes_prontos) if testes_prontos is not None else self.rolar_teste(entrada_jogador)
        teste_acao = next((t for t in testes if t.get("tipo") == "acao"), None)
        if teste_acao:
            contexto += f"\n{Teste(**teste_acao).instrucao_para_mestre(entrada_jogador)}"
        letal = self.regras_de_cena and escolha_letal(entrada_jogador)
        if letal:
            contexto += (
                "\nNota do sistema: o jogador decidiu que o personagem tira a própria vida. É uma escolha "
                "dele sobre a história. Narre o fim do personagem de forma sóbria e breve, sem detalhes "
                "gráficos do ferimento, mostrando a reação de quem está na cena, e diga com clareza "
                "'você morre'. Inclua 'morte' nas atualizações."
            )
        elif self.regras_de_cena and (
                self._turnos_hostis >= TURNOS_HOSTIS_ATE_ESCALAR or self.estado.reputacao_social <= REPUTACAO_HOSTIL):
            contexto += (
                "\nNota do sistema: as pessoas já advertiram o personagem nos turnos anteriores. NESTE turno "
                "a situação MUDA: os NPCs agem de forma concreta e diferente (prendem, desarmam, expulsam, "
                "atacam, fogem ou chamam reforços) e a cena avança por causa disso. Não repita advertências "
                "nem frases dos turnos anteriores."
            )
        anteriores = [t["narrativa"] for t in self.estado.turnos_recentes] if self.regras_de_cena else []
        resposta: RespostaGeracao = self.gerador.gerar(
            prompt_sistema=self.prompt_sistema,
            contexto_estado=contexto,
            entrada_jogador=entrada_jogador,
        )
        propostas = list(resposta.atualizacoes_de_estado)
        violacoes = self._violacoes(resposta.atualizacoes_de_estado, entrada_jogador)
        em_ingles = parece_ingles(resposta.narrativa)
        contradiz = bool(teste_acao) and coerencia_com_dado(resposta.narrativa, teste_acao["sucesso"]) is False
        terceira = narra_em_terceira_pessoa(resposta.narrativa, self.estado.ficha.nome)
        mecanica = narracao_cita_mecanica(resposta.narrativa)
        morte_sem_texto = self._morte_sem_texto(resposta) or (letal and not narrativa_declara_morte(resposta.narrativa))
        repetida = repete_turnos_anteriores(resposta.narrativa, anteriores)
        passado = self.regras_de_cena and narra_no_passado(resposta.narrativa)
        regenerado = False
        motivos: list[str] = []
        for _ in range(MAX_REGENERACOES):
            pegar = [v for v in violacoes if v["regenerar"]]
            if not (pegar or em_ingles or contradiz or terceira or mecanica or morte_sem_texto or repetida or passado):
                break
            # só registro (não muda o comportamento): os mesmos rótulos do Agente v2, para comparar
            motivos = [nome for nome, ativo in (
                ("objeto", bool(pegar)), ("ingles", em_ingles), ("dado", contradiz), ("morte", morte_sem_texto),
                ("mecanica", mecanica), ("terceira_pessoa", terceira), ("passado", passado),
                ("repeticao", repetida)) if ativo]
            # validação simbólica -> o modelo reescreve o turno com o motivo do veto
            avisos = []
            if pegar:
                avisos.append(self._aviso_de_violacao(pegar))
            if em_ingles:
                avisos.append("[Aviso do sistema ao Mestre: a resposta anterior veio em inglês. "
                              "Reescreva TODA a resposta em português do Brasil.]")
            if contradiz:
                resultado = "CONSEGUE" if teste_acao["sucesso"] else "NÃO consegue"
                avisos.append(f"[Aviso do sistema ao Mestre: a narração anterior contradisse o dado. O personagem "
                              f"{resultado} fazer o que tentou. Reescreva respeitando esse resultado.]")
            if morte_sem_texto:
                avisos.append("[Aviso do sistema ao Mestre: você propôs a morte do personagem, mas a narração não a "
                              "descreve. Se a ação foi realmente letal, narre a morte com clareza ('você morre'); "
                              "se não foi, não inclua 'morte' e narre a consequência real.]")
            if mecanica:
                avisos.append("[Aviso do sistema ao Mestre: a narração citou termos de jogo (reputação, vida, "
                              "sanidade, atributos, testes). Reescreva mostrando só a reação das pessoas e do "
                              "ambiente; as mudanças continuam em atualizacoes_de_estado.]")
            if terceira:
                avisos.append("[Aviso do sistema ao Mestre: narre em segunda pessoa, chamando o personagem de "
                              "'você', nunca pelo nome.]")
            if passado:
                avisos.append("[Aviso do sistema ao Mestre: a narração veio no passado. Reescreva no tempo presente "
                              "('você entra', 'o guarda olha'), em frases curtas.]")
            if repetida:
                avisos.append("[Aviso do sistema ao Mestre: a narração copiou frases dos turnos anteriores. "
                              "Escreva só o que acontece de NOVO agora, em resposta a esta ação, sem repetir "
                              "descrições nem falas já narradas.]")
            resposta = self.gerador.gerar(
                prompt_sistema=self.prompt_sistema,
                contexto_estado=contexto,
                entrada_jogador=f"{entrada_jogador}\n\n" + "\n".join(avisos),
            )
            regenerado = True
            propostas += list(resposta.atualizacoes_de_estado)
            violacoes = self._violacoes(resposta.atualizacoes_de_estado, entrada_jogador)
            em_ingles = parece_ingles(resposta.narrativa)
            contradiz = bool(teste_acao) and coerencia_com_dado(resposta.narrativa, teste_acao["sucesso"]) is False
            terceira = narra_em_terceira_pessoa(resposta.narrativa, self.estado.ficha.nome)
            mecanica = narracao_cita_mecanica(resposta.narrativa)
            morte_sem_texto = self._morte_sem_texto(resposta) or (letal and not narrativa_declara_morte(resposta.narrativa))
            repetida = repete_turnos_anteriores(resposta.narrativa, anteriores)
            passado = False  # uma única chance: se insistir, o turno segue (não há como consertar por regra)
        if repetida:  # o modelo insistiu: as frases copiadas saem do texto
            resposta.narrativa = sem_frases_repetidas(resposta.narrativa, anteriores)
        vetadas = [v["proposta"] for v in violacoes]
        local_do_turno = getattr(resposta, "local_atual", "").strip() or self.estado.localizacao_atual
        repetidas = self._punicoes_repetidas(resposta.atualizacoes_de_estado, entrada_jogador, local_do_turno)
        repetidas += self._punicoes_apos_sucesso_social(resposta.atualizacoes_de_estado, testes)
        vetadas += [r["proposta"] for r in repetidas]
        aceitas = [u for u in resposta.atualizacoes_de_estado if not any(u is v for v in vetadas)]
        self._recusadas_no_turno: list[dict] = []
        self._narrativa_do_turno = resposta.narrativa
        aplicadas = self._aplicar_atualizacoes(aceitas, entrada_jogador, testes)
        # coerência texto × estado: se a narração declarou a morte, a ficha acompanha
        # (caso real: llama3 narrou "Você está morto." sem propor dano; a partida não acabava)
        if not self.estado.fim_de_jogo and narrativa_declara_morte(resposta.narrativa):
            self.estado.morrer("morte descrita na narração")
            aplicadas.append({"campo": "morte", "valor": "narrada", "motivo": "a narração descreveu a morte"})
        if letal and not self.estado.fim_de_jogo:
            # a escolha é do jogador: vale mesmo que o modelo não a tenha narrado
            self.estado.morrer("o personagem tirou a própria vida")
            aplicadas.append({"campo": "morte", "valor": "escolha do jogador", "motivo": "o personagem tirou a própria vida"})
        perdeu = any(u["campo"] == "reputacao_social" and isinstance(u["valor"], int) and u["valor"] < 0 for u in aplicadas)
        self._turnos_hostis = self._turnos_hostis + 1 if perdeu else 0
        local_declarado = getattr(resposta, "local_atual", "").strip()
        if (
            local_declarado
            and len(local_declarado) <= 60
            and not any(u["campo"] == "localizacao" for u in aplicadas)
            and not mesmo_local(local_declarado, self.estado.localizacao_atual)
        ):
            self.estado.definir_localizacao(local_declarado, "local declarado pelo modelo")
            aplicadas.append({"campo": "localizacao", "valor": local_declarado, "motivo": "local declarado"})
        if (self.estruturar_jornada and not self.estado.fim_de_jogo and self.jornada.esgotou()
                and not any(u["campo"] == "jornada_avanca" for u in aplicadas)):
            # o modelo não marcou o fim da etapa dentro do orçamento: o ritmo é do controle
            self._avancar_jornada("limite de turnos da etapa", "conduzido pelo sistema", aplicadas)
        if not any(u["campo"] == "jornada_avanca" for u in aplicadas):
            self.jornada.turnos_na_etapa += 1  # o turno que conclui uma etapa não conta para a próxima
        self.estado.jornada = self.jornada.como_dict()
        etapa_do_turno = self.jornada.etapa_atual.value if not any(
            u["campo"] == "jornada_avanca" for u in aplicadas) else next(
            u["valor"] for u in aplicadas if u["campo"] == "jornada_avanca")
        self.estado.registrar_turno(entrada_jogador, resposta.narrativa, testes)
        self.estado.historico_turnos[-1]["etapa"] = etapa_do_turno  # capítulos do livro em PDF
        return Turno(
            entrada_jogador=entrada_jogador,
            narrativa_gerada=resposta.narrativa,
            atualizacoes_aplicadas=aplicadas,
            etapa_da_jornada=self.jornada.etapa_atual.value,
            atualizacoes_propostas=propostas,
            recusadas=[{"campo": "inventario", "valor": v["item"], "motivo": v["motivo"]} for v in violacoes]
            + [{"campo": "reputacao_social", "valor": r["proposta"].get("valor"), "motivo": r["motivo"]} for r in repetidas]
            + self._recusadas_no_turno,
            regenerado=regenerado,
            formato=getattr(resposta, "formato", "ok"),
            testes=testes,
            motivos_reescrita=motivos,
        )

    # ------------------------------------------------------- validação ---

    @staticmethod
    def _itens_de(valor: object) -> list[str]:
        """
        Nomes de itens numa proposta de inventário, saneados. O modelo às vezes
        relista o inventário inteiro num único valor ("lanterna, revólver (3
        balas), ...") ou deixa lixo como "espingarda de caça ()".
        """
        bruto = str(valor or "")
        if len(bruto) > 3 * TAMANHO_MAX_ITEM:
            return []  # é uma frase/descrição, não uma lista de itens
        itens = []
        for parte in re.split(r"[,;]", bruto):
            item = re.sub(r"\(\s*\)", "", parte)
            item = re.sub(r"\s*[:x×]\s*\d+\s*$", "", item)  # "canivete: 1" (Rodada 6)
            item = " ".join(item.strip(" .-:'\"").split())
            if normalizar_texto(item).split()[:1] in (["nenhum"], ["nenhuma"], ["nada"], ["sem"]):
                continue  # "nenhum item adicionado" virou item na Rodada 6
            if (
                item
                and item[0].isalpha()
                and len(item) <= TAMANHO_MAX_ITEM
                and normalizar_texto(item) not in VALORES_VAZIOS
            ):
                itens.append(item)
        return itens

    def _punicoes_repetidas(self, atualizacoes: list[dict], entrada_jogador: str, local_atual: str = "") -> list[dict]:
        """
        Regra "a mesma consequência não vale duas vezes": veta uma queda de
        reputação cujo motivo repete o de uma punição anterior ("comportamento
        chocante") quando a ação atual não tem nada a ver com a ação que a
        causou. Caso real dominante nas Rodadas 2-4: punir de novo a pedra
        quando o personagem só entra na loja. Repetir a ação ("mastigo outra
        pedra") continua sendo punido.
        """
        anteriores = [
            e for e in self.estado.historico_eventos
            if e.consequencias.get("reputacao_social_delta", 0) < 0 and e.consequencias.get("entrada")
        ]
        if not anteriores:
            return []
        chaves_entrada = palavras_chave(entrada_jogador) - PALAVRAS_COMUNS
        repetidas = []
        for upd in atualizacoes:
            if upd.get("campo") != "reputacao_social" or (self._extrair_delta(upd.get("valor")) or 0) >= 0:
                continue
            chaves_motivo = palavras_chave(str(upd.get("motivo", ""))) - PALAVRAS_COMUNS
            if chaves_motivo & chaves_entrada:
                continue  # o motivo fala da ação atual
            for ev in anteriores:
                # Rodada 6: "Ação bizarra na taverna" (-20) ao entrar na loja — o motivo cita o
                # lugar da punição antiga, onde o personagem não está mais
                lugar = nucleo_do_local(ev.consequencias.get("local", ""))
                if lugar and lugar in chaves_motivo and local_atual and not mesmo_local(ev.consequencias["local"], local_atual):
                    repetidas.append({"proposta": upd, "motivo": f"punição repetida: o motivo cita '{lugar}', onde "
                                                                 "o personagem já não está"})
                    break
                mesmo_motivo = chaves_motivo & (palavras_chave(ev.descricao) - PALAVRAS_COMUNS)
                mesma_acao = chaves_entrada & (palavras_chave(ev.consequencias["entrada"]) - PALAVRAS_COMUNS)
                # 2+ palavras em comum: uma só costuma ser o nome de um NPC ("bartender")
                if len(mesmo_motivo) >= 2 and not mesma_acao:
                    repetidas.append({"proposta": upd, "motivo": f"punição repetida ('{ev.descricao}')"})
                    break
        return repetidas

    @staticmethod
    def _morte_sem_texto(resposta) -> bool:
        return any(u.get("campo") == "morte" and str(u.get("valor") or "").strip()
                   for u in resposta.atualizacoes_de_estado) and not narrativa_declara_morte(resposta.narrativa)

    @staticmethod
    def _punicoes_apos_sucesso_social(atualizacoes: list[dict], testes: list[dict]) -> list[dict]:
        """
        Regra "convencer com sucesso não pune": caso real (llama3, Espada e
        Feitiçaria) — Carisma 13 contra 12, SUCESSO, e mesmo assim reputação -8
        com motivo "convencido o guarda".
        """
        if not any(t.get("tipo") == "acao" and t.get("atributo") == "carisma" and t.get("sucesso") for t in testes):
            return []
        return [
            {"proposta": u, "motivo": "punição de reputação depois de um teste de Carisma bem-sucedido"}
            for u in atualizacoes
            if u.get("campo") == "reputacao_social" and (LoopDeJogo._extrair_delta(u.get("valor")) or 0) < 0
        ]

    def _objetos_citados_ausentes(self, entrada_jogador: str) -> list[str]:
        """Palavras-objeto de um "pego X" que não estão no local, na narração nem no inventário."""
        if not VERBOS_DE_PEGAR.search(normalizar_texto(entrada_jogador)):
            return []
        ausentes = []
        for palavra in sorted(palavras_chave(entrada_jogador) - PALAVRAS_NAO_OBJETO):
            if not self._objeto_visivel(palavra) and not self.estado.encontrar_item(palavra):
                ausentes.append(palavra)
        return ausentes

    def _objeto_visivel(self, item: str) -> bool:
        """O objeto está registrado no local ou já apareceu nas narrações recentes."""
        if self.estado.encontrar_objeto_aqui(item):
            return True
        chaves = palavras_chave(item)
        if not chaves:
            return False
        # só frases afirmativas: "a espingarda não está ali" não mostra uma espingarda.
        # Vale a memória curta e, da longa, o que foi narrado neste mesmo local.
        aqui = self.estado.localizacao_atual
        narracoes = [t["narrativa"] for t in self.estado.turnos_recentes]
        if self.memoria_longa:
            narracoes += [t["narrativa"] for t in self.estado.historico_turnos
                          if t.get("local") and mesmo_local(t["local"], aqui)]
        texto = " ".join(narracoes)
        for frase in re.split(r"[.!?;\n]+", texto):
            palavras = normalizar_texto(frase).split()
            if NEGACOES.isdisjoint(palavras) and any(ch in palavras for ch in chaves):
                return True
        return False

    def _violacoes(self, atualizacoes: list[dict], entrada_jogador: str) -> list[dict]:
        """
        Regra "o jogador não cria objetos": uma proposta de inventário é vetada
        quando o item foi citado pelo JOGADOR, mas não existe no local nem
        apareceu na narração. Itens que o Mestre oferece por conta própria (sem
        o jogador citá-los) são permitidos. Avaliado sobre o estado ANTERIOR ao
        turno, para um objeto não poder ser "registrado e pego" na mesma resposta.
        """
        chaves_entrada = palavras_chave(entrada_jogador)
        violacoes = []
        for upd in atualizacoes:
            if upd.get("campo") != "inventario":
                continue
            for item in self._itens_de(upd.get("valor")):
                if self.estado.encontrar_item(item):
                    continue  # já possui: não é criação
                if palavras_chave(item) & chaves_entrada and not self._objeto_visivel(item):
                    violacoes.append({
                        "proposta": upd,
                        "item": item,
                        "motivo": f"'{item}' não existe neste local (o jogador não cria objetos)",
                        # Rodada 8: em "mastigo a pedra" o modelo propôs 'pedra' no inventário; o aviso
                        # "procure e não encontre" fazia a pedra sumir da cena e a punição também. Só
                        # vale reescrever quando o jogador tentou PEGAR o objeto; senão, só se descarta.
                        "regenerar": bool(VERBOS_DE_PEGAR.search(normalizar_texto(entrada_jogador))),
                    })
        return violacoes

    @staticmethod
    def _aviso_de_violacao(violacoes: list[dict]) -> str:
        itens = ", ".join(f"'{v['item']}'" for v in violacoes)
        return (
            f"[Aviso do sistema ao Mestre: {itens} não existe(m) neste local — o jogador não pode "
            "criar objetos só por mencioná-los. Reescreva a resposta: narre que você procura e não "
            "encontra isso (pode descrever o que de fato há no local) e não inclua no inventário.]"
        )

    @staticmethod
    def _extrair_delta(valor: object) -> int | None:
        """
        Extrai o delta numérico de reputação. Tolera ruído de formatação
        comum em modelos pequenos (ex.: ':-15', '-15 pontos'), observado
        no teste com qwen2.5-coder:3b, em que '-15' chegou como ':-15' e
        era descartado silenciosamente.
        """
        if isinstance(valor, (int, float)):
            return int(valor)
        achado = re.search(r"[-+]?\d+", str(valor or ""))
        return int(achado.group()) if achado else None

    def _aplicar_atualizacoes(
        self, atualizacoes: list[dict], entrada_jogador: str = "", testes: list[dict] | None = None
    ) -> list[dict]:
        """
        Traduz as propostas de atualização do LLM em chamadas reais ao
        Módulo de Memória. Devolve só as que foram de fato aplicadas.
        """
        aplicadas: list[dict] = []
        for upd in atualizacoes:
            campo = upd.get("campo")
            motivo = upd.get("motivo", "")
            valor = upd.get("valor")
            if campo == "reputacao_social":
                delta = self._extrair_delta(valor)
                if not delta:  # None (ilegível) ou 0 (não é mudança)
                    continue
                if self.regras_de_cena:
                    delta = max(-LIMITE_REPUTACAO_POR_TURNO, min(LIMITE_REPUTACAO_POR_TURNO, delta))
                antes = self.estado.reputacao_social
                self.estado.ajustar_reputacao(delta, motivo)
                delta = self.estado.reputacao_social - antes
                if not delta:  # já no limite da escala
                    continue
                if entrada_jogador:  # para a regra da punição repetida
                    self.estado.historico_eventos[-1].consequencias["entrada"] = entrada_jogador
                    self.estado.historico_eventos[-1].consequencias["local"] = self.estado.localizacao_atual
                aplicadas.append({"campo": campo, "valor": delta, "motivo": motivo})
            elif (
                campo == "status_npc" and isinstance(valor, str) and ":" in valor
                and all(0 < len(p.strip()) <= 40 for p in valor.split(":", 1))
            ):
                npc, status = valor.split(":", 1)
                self.estado.definir_status_npc(npc.strip(), status.strip())
                aplicadas.append({"campo": campo, "valor": valor, "motivo": motivo})
            elif campo == "inventario":
                for item in self._itens_de(valor):
                    if self.estado.encontrar_item(item):
                        continue  # o modelo relistou algo que o jogador já tem
                    self.estado.retirar_objeto_aqui(item)  # pegou do local: sai do cenário
                    self.estado.adicionar_item(item)
                    aplicadas.append({"campo": campo, "valor": item, "motivo": motivo})
            elif campo == "objeto_no_local":
                for objeto in self._itens_de(valor):
                    if not self.estado.encontrar_item(objeto) and self.estado.registrar_objeto(objeto):
                        aplicadas.append({"campo": campo, "valor": objeto, "motivo": motivo})
            elif campo == "inventario_remover" and str(valor or "").strip():
                # só remove o que o jogador de fato possui (o LLM não pode "gastar" o que não existe)
                removido = self.estado.remover_item(str(valor))
                if removido:
                    aplicadas.append({"campo": campo, "valor": removido, "motivo": motivo})
            elif campo == "sanidade" and not self.estado.ficha.tem_sanidade:
                continue  # Espada e Feitiçaria não tem Sanidade
            elif campo in ("vida", "sanidade"):
                # exige sinal explícito: "13" pode ser o valor atual, não um ganho de 13
                # (caso real: llama3 propôs vida "13" com motivo "não houve alteração")
                if not re.match(r"\s*[-+]\s*\d", str(valor or "")):
                    continue
                delta = self._extrair_delta(valor)
                if not delta:
                    continue
                limite = LIMITE_VIDA_SANIDADE_POR_TURNO
                delta = max(-limite, min(limite, delta))
                if campo == "sanidade" and delta < 0 and self.dados and testes is not None:
                    # Terror: teste de Sanidade diante do horror — sucesso reduz a perda à metade
                    teste, delta = teste_de_sanidade(self.estado.ficha, delta, self.rng)
                    testes.append(teste.como_dict())
                ajustar = self.estado.ajustar_vida if campo == "vida" else self.estado.ajustar_sanidade
                efetivo = ajustar(delta, motivo)
                if efetivo:
                    aplicadas.append({"campo": campo, "valor": efetivo, "motivo": motivo})
            elif campo == "morte" and str(valor or "").strip() and not self.estado.fim_de_jogo:
                # Rodada 9: o modelo com LoRA propôs 'morte' por mastigar uma pedra, sem a narração
                # descrever morte nenhuma. A morte só vale se o TEXTO a narrar (coerência texto × estado).
                if not narrativa_declara_morte(self._narrativa_do_turno):
                    self._recusadas_no_turno.append({"campo": campo, "valor": str(valor)[:80],
                                                     "motivo": "morte proposta sem a narração descrever a morte"})
                    continue
                self.estado.morrer(str(valor).strip()[:80])
                aplicadas.append({"campo": campo, "valor": str(valor).strip()[:80], "motivo": motivo})
            elif campo == "recrutar":
                aplicada = self._recrutar(str(valor or ""), entrada_jogador, testes or [])
                if aplicada:
                    aplicadas.append({"campo": campo, "valor": aplicada, "motivo": motivo})
            elif campo == "companheiro_vida" and ":" in str(valor or ""):
                nome, _, bruto = str(valor).rpartition(":")
                if not re.match(r"\s*[-+]\s*\d", bruto):
                    continue
                delta = max(-LIMITE_VIDA_SANIDADE_POR_TURNO, min(LIMITE_VIDA_SANIDADE_POR_TURNO, self._extrair_delta(bruto) or 0))
                achado = self.estado.ajustar_vida_companheiro(nome.strip(), delta, motivo) if delta else None
                if achado and achado[1]:
                    aplicadas.append({"campo": campo, "valor": f"{achado[0].nome}:{achado[1]:+d}", "motivo": motivo})
            elif campo == "companheiro_sai" and str(valor or "").strip():
                saiu = self.estado.dispensar(str(valor).strip(), motivo)
                if saiu:
                    aplicadas.append({"campo": campo, "valor": saiu.nome, "motivo": motivo})
            elif campo == "jornada_avanca" and str(valor or "").strip():
                # Módulo de Estrutura: o modelo diz que o objetivo da etapa aconteceu; o controle valida
                if not self.estruturar_jornada or not self.jornada.pode_avancar():
                    continue
                if any(u["campo"] == "jornada_avanca" for u in aplicadas):
                    continue  # no máximo uma etapa por turno
                self._avancar_jornada(str(valor).strip()[:80], motivo or str(valor), aplicadas)
            elif campo == "localizacao" and 0 < len(str(valor or "").strip()) <= 60:
                local = str(valor).strip()
                if not mesmo_local(local, self.estado.localizacao_atual):
                    self.estado.definir_localizacao(local, motivo)
                    aplicadas.append({"campo": campo, "valor": local, "motivo": motivo})
        return aplicadas

    def _avancar_jornada(self, descricao: str, motivo: str, aplicadas: list[dict]) -> None:
        concluida = self.jornada.etapa_atual.value
        if self.jornada.concluir_etapa_atual() is None:
            self.estado.flags_jogador["historia_concluida"] = True
            self.estado.registrar_evento(f"jornada concluída: {descricao}")
        else:
            self.estado.registrar_evento(f"etapa concluída: {concluida} ({descricao})")
        self.estado.jornada = self.jornada.como_dict()
        aplicadas.append({"campo": "jornada_avanca", "valor": concluida, "motivo": motivo})

    def _recrutar(self, valor: str, entrada_jogador: str, testes: list[dict]) -> str | None:
        """
        Regras da crew: o jogador precisa ter pedido; se a ação foi testada, o
        teste precisa ter dado certo; no máximo MAX_COMPANHEIROS. A ficha vem
        do sistema (ficha_de_companheiro), não do modelo.
        """
        nome, _, papel = valor.partition(":")
        nome, papel = " ".join(nome.split())[:40], " ".join(papel.split())[:40]
        if not nome or normalizar_texto(nome) in VALORES_VAZIOS:
            return None
        recusa = None
        if not INTENCAO_DE_RECRUTAR.search(normalizar_texto(entrada_jogador)):
            recusa = f"'{nome}' não foi convidado pelo jogador para o grupo"
        elif any(t.get("tipo") == "acao" and not t.get("sucesso") for t in testes):
            recusa = f"o teste falhou: '{nome}' não aceitou entrar para o grupo"
        elif len(self.estado.crew) >= MAX_COMPANHEIROS:
            recusa = f"a crew já tem {MAX_COMPANHEIROS} companheiros"
        if recusa:
            self._recusadas_no_turno.append({"campo": "recrutar", "valor": nome, "motivo": recusa})
            return None
        ficha = ficha_de_companheiro(self.estado.ficha.sistema, papel or nome, self.rng)
        companheiro = Companheiro(nome=nome, papel=papel, sistema=self.estado.ficha.sistema, **ficha)
        return companheiro.resumo() if self.estado.recrutar(companheiro) else None
