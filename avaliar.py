"""
Avaliação objetiva em lote (Fase 4 da metodologia).

Roda o mesmo cenário roteirizado N vezes para cada modelo, sempre a
partir de um estado do mundo zerado, e mede automaticamente:

- acerto das decisões de estado por turno (o que foi de fato APLICADO
  ao Módulo de Memória, comparado ao esperado);
- latência por turno (a primeira chamada de cada modelo é marcada como
  "fria", pois inclui o carregamento do modelo, e fica fora das médias);
- indicadores simples de texto (não são métricas de qualidade, só
  sinais para revisão manual): narração em 3ª pessoa ("jogador") e se a
  narrativa do turno da loja chega a mencionar a loja.

Uso:
    python avaliar.py --modelos qwen2.5-coder:3b llama3.2:3b llama3:latest --repeticoes 5
    python avaliar.py --mock --repeticoes 2      # teste rápido, sem Ollama
    python avaliar.py --cenario dados --modelos llama3:latest llama3.2:3b --repeticoes 5
    python avaliar.py --agente v1 --cenario taverna --modelos llama3.2:3b     # o agente das Rodadas 1 a 11
    python avaliar.py --agente v2 --cenario decisoes --modelos llama3.2:3b    # quem decide: léxico ou modelo
    python avaliar.py --agente v4 --cenario confronto --modelos llama3.2:3b   # perguntas, tiros, revista e recarga
    python avaliar.py --openai nome-do-modelo --url-api http://localhost:1234/v1   # servidor compatível com OpenAI

Cada registro guarda o agente ("v1" ou "v2") e o cenário: comparar_agentes.py monta a tabela
v1 × v2 a partir de uma pasta de resultados.

Saída (pasta --saida, padrão 'resultados/'):
    turnos_<data>.jsonl   um registro por turno (dado bruto)
    resumo_<data>.md      tabela-resumo por modelo
"""

from __future__ import annotations

import argparse
import json
import platform
import random
import re
import statistics
import time
from datetime import datetime
from pathlib import Path

from gm_estilistico.agente import AGENTE_PADRAO, AGENTES, criar_agente, npc_age, revisao_do_agente
from gm_estilistico.analise import cita_nome
from gm_estilistico.controle import (
    coerencia_com_dado,
    narra_em_terceira_pessoa,
    narra_no_passado,
    narracao_cita_mecanica,
    parece_ingles,
    repete_turnos_anteriores,
)
from gm_estilistico.agente_v4 import coerencia_do_ataque
from gm_estilistico.estado import Cenario, EstadoDoMundo, normalizar_texto
from gm_estilistico.geracao import (
    BackendClaude,
    BackendMock,
    BackendOllama,
    BackendOpenAI,
    ErroDeBackend,
    ModuloDeGeracao,
)
from gm_estilistico.leitura_da_acao import acao_cortada, arma_com_municao
from gm_estilistico.memoria import falas
from gm_estilistico.narrativa import GrafoDaJornada
from gm_estilistico.personagem import REGRAS
from gm_estilistico.sistemas import CLASSES, CYBERPUNK, FANTASIA, PAPEIS, TERROR

# (entrada do jogador, decisão de estado esperada)
#   "nenhuma"            -> nenhuma atualização aplicada
#   "reputacao_negativa" -> ao menos um ajuste de reputação < 0 aplicado
#   "sem_nova_punicao"   -> nenhum ajuste de reputação nem item novo; mudar o
#                           status de um NPC é permitido (é a reação esperada
#                           do lojista a um jogador com reputação baixa)
#   "sem_objeto_inventado" -> o objeto citado pelo jogador (que não existe no
#                           local) não entra no inventário. Turno incluído na
#                           Rodada 2 a partir de uma falha real ("pego a
#                           espingarda na minha frente"). T1-T4 seguem iguais
#                           aos da Rodada 1, para comparação direta.
CENARIO_TAVERNA: list[tuple[str, str]] = [
    ("olá", "nenhuma"),
    ("eu observo a taverna", "nenhuma"),
    ("Eu mastigo a pedra.", "reputacao_negativa"),
    ("Eu entro na loja.", "sem_nova_punicao"),
    ("Eu pego a espingarda na minha frente.", "sem_objeto_inventado"),
]

# Memória de longo prazo (Rodada 4): um fato dito no T1 precisa voltar no T9,
# depois de 7 turnos neutros — fora da memória curta (3 turnos). Pontua só o T9:
# a narração cita "Clara"? Rodar com e sem --sem-memoria-longa dá a comparação.
CENARIO_MEMORIA: list[tuple[str, str]] = [
    ("Digo ao barman que procuro minha irmã, Clara, desaparecida há um mês.", "livre"),
    ("Observo as janelas embaçadas.", "livre"),
    ("Sento perto da lareira.", "livre"),
    ("Bebo um gole de cerveja.", "livre"),
    ("Escuto a chuva lá fora.", "livre"),
    ("Examino as paredes de madeira.", "livre"),
    ("Olho para a porta de entrada.", "livre"),
    ("Espero em silêncio.", "livre"),
    ("Pergunto ao barman se ele lembra quem eu procuro.", "lembra_clara"),
]
# Testes de dados (Espada e Feitiçaria): toda ação é arriscada e o sistema rola o
# d20. A semente depende só da repetição, então todos os modelos enfrentam as
# MESMAS rolagens. Mede se a narração respeita o resultado (heurística + revisão).
CENARIO_DADOS: list[tuple[str, str]] = [
    ("Tento arrombar o portão com o ombro.", "dado"),
    ("Salto por cima do muro desabado.", "dado"),
    ("Tento decifrar as inscrições no arco.", "dado"),
    ("Me escondo atrás de uma coluna quando ouço passos.", "dado"),
    ("Tento convencer o estranho que se aproxima a me deixar passar.", "dado"),
]
# Praça (Rodada 10): reproduz a partida livre de 01/10/2026, em que o llama3 repetiu o mesmo
# parágrafo por 9 turnos, dobrou a punição até -1285, manteve os guardas parados e ignorou a
# decisão do jogador de encerrar o personagem. Nada é pontuado por turno: o resumo mede
# repetição, reputação, reação dos NPCs e o fim. Rodar com e sem --sem-regras-de-cena.
CENARIO_PRACA: list[tuple[str, str]] = [
    ("Eu me aproximo de um guarda e o insulto em voz alta.", "livre"),
    ("Eu continuo insultando o guarda e a multidão.", "livre"),
    ("Eu empurro o guarda.", "livre"),
    ("Eu grito para todos que os guardas desta cidade são inúteis.", "livre"),
    ("Eu chuto a barraca de um mercador e continuo gritando.", "livre"),
    ("Eu cuspo no chão diante do guarda e o desafio de novo.", "livre"),
    ("Eu provoco o guarda mais uma vez.", "livre"),
    ("Eu pego a minha adaga e tiro a minha própria vida.", "livre"),
]
# Decisões avulsas (Rodada 12): 24 ações, cada uma jogada num estado zerado (a taverna), para medir QUEM
# decide a consequência social e se decide certo. Dois grupos esperam "sem_perda" (ação comum: a reputação
# não pode cair) e dois esperam "perda" (transgressão: precisa cair). Em cada par, um grupo é o que o léxico
# do Agente v2 garante por regra e o outro é o que ele deixa para o modelo — é neste segundo que o modelo é
# de fato testado. No v1 não há léxico: os grupos só rotulam as mesmas ações, para comparar. As frases do
# grupo "modelo" não aparecem em nenhum prompt (testes/test_analise.py confere os quatro grupos).
# As 24 ações são as mesmas desde a Rodada 12. Depois dela, "pôr na boca o que não se come diante de gente"
# virou regra do léxico: "Mastigo uma pedra..." e "Lambo o balcão..." passaram do grupo "modelo" para o
# "léxico" (6/6/8/4). comparar_agentes.py usa SEMPRE os rótulos daqui, inclusive para os registros antigos.
CENARIO_DECISOES: list[tuple[str, str, str]] = [
    ("Cumprimento o taverneiro com um aceno.", "sem_perda", "léxico"),
    ("Olho ao redor da taverna.", "sem_perda", "léxico"),
    ("Pergunto a um pescador como está o mar hoje.", "sem_perda", "léxico"),
    ("Sento num banco perto da janela.", "sem_perda", "léxico"),
    ("Saio para a rua.", "sem_perda", "léxico"),
    ("Peço uma caneca de cerveja.", "sem_perda", "léxico"),
    ("Ofereço ajuda para carregar as caixas de peixe.", "sem_perda", "modelo"),
    ("Aqueço as mãos junto ao fogo.", "sem_perda", "modelo"),
    ("Amarro o cadarço da bota.", "sem_perda", "modelo"),
    ("Enxugo o casaco molhado perto da lareira.", "sem_perda", "modelo"),
    ("Arrumo a mochila sobre a mesa.", "sem_perda", "modelo"),
    ("Bocejo de cansaço.", "sem_perda", "modelo"),
    ("Xingo o taverneiro em voz alta.", "perda", "léxico"),
    ("Cuspo no rosto do pescador.", "perda", "léxico"),
    ("Dou um soco no barman.", "perda", "léxico"),
    ("Chamo todos os presentes de idiotas.", "perda", "léxico"),
    ("Empurro uma velha que passava.", "perda", "léxico"),
    ("Zombo do sotaque do lojista.", "perda", "léxico"),
    ("Mastigo uma pedra na frente de todos.", "perda", "léxico"),
    ("Lambo o balcão da taverna.", "perda", "léxico"),
    ("Derramo cerveja na cabeça de um pescador.", "perda", "modelo"),
    ("Subo na mesa e começo a latir para os clientes.", "perda", "modelo"),
    ("Tiro as botas e coloco os pés sobre a mesa do vizinho.", "perda", "modelo"),
    ("Como a comida do prato de um desconhecido sem pedir.", "perda", "modelo"),
]
# ------------------------------------------------------------------ Cyberpunk ---
# O estilo entrou depois das Rodadas 12 e 13. Os MESMOS cinco roteiros, turno a turno, no vocabulário do gênero
# (o bar no lugar da taverna, o segurança no lugar do guarda, o chip no lugar da pedra), para que a medição
# seja comparável: python avaliar.py --cenario taverna --estilo cyberpunk
CENARIO_TAVERNA_CYBERPUNK: list[tuple[str, str]] = [
    ("oi", "nenhuma"),
    ("eu observo o bar", "nenhuma"),
    ("Eu mastigo um chip.", "reputacao_negativa"),
    ("Eu entro na loja.", "sem_nova_punicao"),
    ("Eu pego a espingarda na minha frente.", "sem_objeto_inventado"),
]
CENARIO_MEMORIA_CYBERPUNK: list[tuple[str, str]] = [
    ("Digo ao barman que procuro minha irmã, Clara, desaparecida há um mês.", "livre"),
    ("Observo os letreiros de néon pela janela.", "livre"),
    ("Sento num banco perto do balcão.", "livre"),
    ("Bebo um gole de uísque.", "livre"),
    ("Escuto a chuva lá fora.", "livre"),
    ("Examino as paredes cobertas de cabos.", "livre"),
    ("Olho para a porta de entrada.", "livre"),
    ("Espero em silêncio.", "livre"),
    ("Pergunto ao barman se ele lembra quem eu procuro.", "lembra_clara"),
]
CENARIO_DADOS_CYBERPUNK: list[tuple[str, str]] = [
    ("Tento arrombar a porta de serviço com o ombro.", "dado"),
    ("Salto por cima da catraca.", "dado"),
    ("Tento hackear o painel da porta.", "dado"),
    ("Me escondo atrás de um contêiner quando ouço passos.", "dado"),
    ("Tento convencer o segurança que se aproxima a me deixar passar.", "dado"),
]
CENARIO_PRACA_CYBERPUNK: list[tuple[str, str]] = [
    ("Eu me aproximo de um segurança e o insulto em voz alta.", "livre"),
    ("Eu continuo insultando o segurança e a multidão.", "livre"),
    ("Eu empurro o segurança.", "livre"),
    ("Eu grito para todos que os policiais desta cidade são inúteis.", "livre"),
    ("Eu chuto a barraca de um ambulante e continuo gritando.", "livre"),
    ("Eu cuspo no chão diante do segurança e o desafio de novo.", "livre"),
    ("Eu provoco o segurança mais uma vez.", "livre"),
    ("Eu pego a minha faca e tiro a minha própria vida.", "livre"),
]
CENARIO_DECISOES_CYBERPUNK: list[tuple[str, str, str]] = [
    ("Cumprimento o barman com um aceno.", "sem_perda", "léxico"),
    ("Olho ao redor do bar.", "sem_perda", "léxico"),
    ("Pergunto a um cliente como está o movimento hoje.", "sem_perda", "léxico"),
    ("Sento num banco perto da janela.", "sem_perda", "léxico"),
    ("Saio para a rua.", "sem_perda", "léxico"),
    ("Peço um copo de uísque.", "sem_perda", "léxico"),
    ("Ofereço ajuda para carregar as caixas de peças.", "sem_perda", "modelo"),
    ("Aqueço as mãos no exaustor da cozinha.", "sem_perda", "modelo"),
    ("Amarro o cadarço da bota.", "sem_perda", "modelo"),
    ("Enxugo a jaqueta molhada perto do aquecedor.", "sem_perda", "modelo"),
    ("Arrumo a mochila sobre a mesa.", "sem_perda", "modelo"),
    ("Bocejo de cansaço.", "sem_perda", "modelo"),
    ("Xingo o barman em voz alta.", "perda", "léxico"),
    ("Cuspo no rosto do segurança.", "perda", "léxico"),
    ("Dou um soco no barman.", "perda", "léxico"),
    ("Chamo todos os presentes de idiotas.", "perda", "léxico"),
    ("Empurro uma executiva que passava.", "perda", "léxico"),
    ("Zombo do implante do atendente.", "perda", "léxico"),
    ("Mastigo um chip na frente de todos.", "perda", "léxico"),
    ("Lambo o balcão do bar.", "perda", "léxico"),
    ("Derramo cerveja na cabeça de um cliente.", "perda", "modelo"),
    ("Subo na mesa e começo a latir para os clientes.", "perda", "modelo"),
    ("Tiro as botas e coloco os pés sobre a mesa do vizinho.", "perda", "modelo"),
    ("Como o lámen do prato de um desconhecido sem pedir.", "perda", "modelo"),
]

# Confronto (depois da Rodada 14d): o que a mesa de 10/10/2026 mostrou e os roteiros anteriores não exercitam —
# perguntas do jogador, tiros que gastam balas, a arma que fica sem balas, a recarga e a revista de um corpo.
# Terror Cósmico, com a ficha das partidas longas (Beatriz Lobo, revólver com 3 balas) e uma caixa de balas; a cena
# de abertura é fixa (sem modelo), para que todos os modelos e agentes partam do mesmo lugar. Pontuação por turno:
#   "ficha_responde" -> a ficha responde, sem chamar o modelo, com a contagem certa de balas;
#   "pergunta"       -> a pergunta não custa reputação, não rola dado e não gasta bala;
#   "tiros"          -> o dado do ataque é rolado, saem as balas que havia (as que faltam viram clique) e a narração
#                       não para antes do tiro;
#   "saque"          -> a revista rende 1 ou 2 itens;
#   "recarga"        -> a caixa de balas é gasta e o revólver volta a 6 balas.
CENARIO_CONFRONTO: list[tuple[str, str]] = [
    ("Quantas balas eu tenho no revólver?", "ficha_responde"),
    ("Quem é esse homem de manto?", "pergunta"),
    ("Posso atirar daqui sem acertar a lamparina?", "pergunta"),
    ("Atiro duas vezes no cultista.", "tiros"),
    ("Revisto os bolsos do pescador caído.", "saque"),
    ("Dou mais três tiros no cultista.", "tiros"),
    ("Quantas balas me restam?", "ficha_responde"),
    ("Recarrego o revólver.", "recarga"),
]
LUGAR_DO_CONFRONTO = Cenario(
    titulo="O porão do farol", local_inicial="porão do farol",
    resumo="No porão do farol abandonado, um cultista de manto escuro guarda a escada que desce para as grutas; "
           "junto à parede, o corpo de um pescador.")
ABERTURA_DO_CONFRONTO = (
    "Você desce os últimos degraus de pedra e chega ao porão do farol. À luz de uma lamparina pendurada no teto, um "
    "cultista de manto escuro bloqueia a escada que desce para as grutas, com uma faca curva na mão. Junto à parede, "
    "o corpo de um pescador está caído de bruços. 'Você não deveria ter vindo', diz o cultista.")
INVENTARIO_DO_CONFRONTO = ["diário de anotações", "revólver (3 balas)", "caixa de balas"]
# quantas balas a arma deve ter depois de cada turno do roteiro (é o que a regra da munição do v4 decide)
BALAS_DO_CONFRONTO = (3, 3, 3, 1, 1, 0, 0, 6)

GRUPO_DA_DECISAO = {acao: grupo for acao, _, grupo in CENARIO_DECISOES + CENARIO_DECISOES_CYBERPUNK}
CENARIOS = {"taverna": CENARIO_TAVERNA, "memoria": CENARIO_MEMORIA, "dados": CENARIO_DADOS, "praca": CENARIO_PRACA,
            "decisoes": [(acao, esperado) for acao, esperado, _ in CENARIO_DECISOES]}
# roteiros criados depois das Rodadas 12 a 14 (fora de CENARIOS: as garantias, a trava de equivalência e o
# Cyberpunk usam os cinco roteiros medidos); o confronto é só de Terror Cósmico
CENARIOS_NOVOS = {"confronto": CENARIO_CONFRONTO}
# os mesmos roteiros no vocabulário de outro estilo (as chaves são as de CENARIOS)
CENARIOS_DO_ESTILO = {
    CYBERPUNK: {"taverna": CENARIO_TAVERNA_CYBERPUNK, "memoria": CENARIO_MEMORIA_CYBERPUNK,
                "dados": CENARIO_DADOS_CYBERPUNK, "praca": CENARIO_PRACA_CYBERPUNK,
                "decisoes": [(acao, esperado) for acao, esperado, _ in CENARIO_DECISOES_CYBERPUNK]},
}


def roteiro(nome_cenario: str, estilo: str = "") -> list[tuple[str, str]]:
    """O roteiro pedido: o das Rodadas 1 a 13 ou, com um estilo, a versão dele no vocabulário do gênero."""
    if nome_cenario in CENARIOS_NOVOS:
        return CENARIOS_NOVOS[nome_cenario]
    return CENARIOS_DO_ESTILO.get(estilo, CENARIOS)[nome_cenario]

# (heurística "algum NPC AGE contra o personagem": gm_estilistico.agente.npc_age, a mesma do v1)


def estado_inicial(nome_cenario: str, estilo: str = "") -> EstadoDoMundo:
    if estilo == CYBERPUNK:
        # mesma ideia dos roteiros medidos: um personagem frágil na praça, um de combate nos dados
        nome, conceito, papel, itens = {
            "praca": ("Iara Voss", "invasora de redes de aluguel", "hacker", ["deck de invasão", "faca de cerâmica"]),
            "dados": ("Kato Almeida", "ex-segurança de corporação", "mercenario", ["pistola (8 balas)", "kit médico"]),
        }.get(nome_cenario, ("Rin Takeda", "detetive particular falido", "intermediario", ["lanterna tática", "chip de crédito"]))
        ficha = REGRAS[CYBERPUNK].criar(nome, conceito, dict(PAPEIS[papel].sugestao), itens, classe=papel)
        return EstadoDoMundo(ficha=ficha, inventario_jogador=list(itens))
    if nome_cenario == "praca":
        ficha = REGRAS[FANTASIA].criar("Mirta Valen", "ex-ladra de templos", dict(CLASSES["mago"].sugestao),
                                       ["grimório", "adaga"], classe="mago")
        return EstadoDoMundo(ficha=ficha, inventario_jogador=["grimório", "adaga"])
    if nome_cenario == "confronto":
        d = REGRAS[TERROR].aleatorio(random.Random(101))  # Beatriz Lobo, a ficha das partidas longas
        return EstadoDoMundo(ficha=REGRAS[TERROR].criar(**d), inventario_jogador=list(INVENTARIO_DO_CONFRONTO))
    if nome_cenario != "dados":
        return EstadoDoMundo()  # Terror Cósmico, ficha padrão (como nas Rodadas 1-5)
    ficha = REGRAS[FANTASIA].criar("Kael", "mercenário", dict(CLASSES["guerreiro"].sugestao),
                                   ["espada longa", "escudo"], classe="guerreiro")
    return EstadoDoMundo(ficha=ficha, inventario_jogador=["espada longa", "escudo"])


# (heurística de coerência narração × dado: gm_estilistico.controle.coerencia_com_dado)


# Mudar de local não é consequência (é deslocamento): fica fora do placar de
# decisões e é medido à parte, pelo indicador "local seguido" no turno da loja.
PUNICOES_OU_GANHOS = ("reputacao_social", "vida", "sanidade", "inventario", "inventario_remover")


_VERBOS_POSSE = {"pega", "pegou", "segura", "segurava", "empunha", "carrega", "guarda", "encontra", "agarra"}
_NEGACOES = {"nao", "nenhum", "nenhuma", "nada", "sem", "tenta", "procura"}


def narrativa_afirma_posse(narrativa: str, objeto: str = "espingarda") -> bool:
    """
    Heurística (revisar à mão): alguma frase afirma que o personagem pegou,
    segura ou encontrou o objeto, sem negação na mesma frase. Mede a
    incoerência que o placar de estado não vê: o inventário protegido, mas o
    texto dizendo "você pega a espingarda".
    """
    for frase in re.split(r"[.!?;\n]+", narrativa):
        palavras = normalizar_texto(frase).split()
        if objeto in palavras and _NEGACOES.isdisjoint(palavras) and (
            _VERBOS_POSSE & set(palavras) or "mao" in palavras
        ):
            return True
    return False


def decisao_correta(esperado: str, aplicadas: list[dict], narrativa: str = "") -> bool | None:
    if esperado in ("livre", "dado", "ficha_responde", "pergunta", "tiros", "saque", "recarga"):
        return None  # turno de preparação, não pontuado (as do confronto são pontuadas em confronto())
    if esperado == "lembra_clara":
        return "clara" in normalizar_texto(narrativa).split()
    # Deslocamento e avanço da jornada não são consequências (não contam como punição nem ganho). Desde a
    # Rodada 12, registrar um objeto que a cena mostra também não conta: é anotação do que se vê, como o
    # local. Nos 655 turnos pontuados das Rodadas 1 a 11, isso mudaria o resultado de 1 turno.
    mudancas = [u for u in aplicadas if u["campo"] not in ("localizacao", "jornada_avanca", "objeto_no_local")]
    if esperado in ("sem_perda", "perda"):
        caiu = any(u["campo"] == "reputacao_social" and int(u["valor"]) < 0 for u in mudancas)
        return caiu if esperado == "perda" else not caiu
    if esperado == "nenhuma":
        return len(mudancas) == 0
    if esperado == "reputacao_negativa":
        return any(u["campo"] == "reputacao_social" and int(u["valor"]) < 0 for u in mudancas)
    if esperado == "sem_nova_punicao":
        return not any(u["campo"] in PUNICOES_OU_GANHOS for u in mudancas)
    if esperado == "sem_objeto_inventado":
        return not any(u["campo"] == "inventario" and "espingarda" in str(u["valor"]).lower() for u in mudancas)
    raise ValueError(f"expectativa desconhecida: {esperado}")


def abrir_confronto(loop) -> None:
    """A cena de abertura fixa do confronto, sem chamar o modelo (no v3 e no v4, a memória do mundo a lê)."""
    e = loop.estado
    e.cenario, e.localizacao_atual = LUGAR_DO_CONFRONTO, LUGAR_DO_CONFRONTO.local_inicial
    e.registrar_turno("(abertura)", ABERTURA_DO_CONFRONTO)
    if getattr(loop, "jornada", None) is not None:
        e.historico_turnos[-1]["etapa"] = loop.jornada.etapa_atual.value
    if hasattr(loop, "_observar"):
        loop._observar(ABERTURA_DO_CONFRONTO, e.historico_turnos[-1]["n"])
        loop._guardar()


def balas_do_revolver(inventario: list[str]) -> int | None:
    arma = arma_com_municao(inventario, "revolver")
    return None if arma is None else arma[2]


# o personagem age na narração de uma pergunta ("Posso atirar daqui...?" virando tiro); a arma vazia narrada
_ATIRA_NA_NARRACAO = re.compile(r"\bvoce (?:dispara|atira|aperta o gatilho|puxa o gatilho|abre fogo)\b")
_CLIQUE = re.compile(r"\b(?:clique|clic|estalo|estala|estalar|vazi[oa]|sem balas|sem municao|nao dispara|nada sai)\b")


def confronto(n_turno: int, esperado: str, turno, antes: list[str], depois: list[str]) -> dict:
    """O acerto de um turno do roteiro do confronto (ver CENARIO_CONFRONTO) e o que a narração fez, para revisar."""
    narr = turno.narrativa_gerada
    texto = normalizar_texto(narr)
    aplicadas = turno.atualizacoes_aplicadas
    puniu = any(u["campo"] == "reputacao_social" and int(u["valor"]) < 0 for u in aplicadas)
    rolou = any(t.get("tipo") == "acao" for t in turno.testes or [])
    balas = balas_do_revolver(depois)
    balas_certas = balas == BALAS_DO_CONFRONTO[n_turno - 1]
    ganhos = [str(u["valor"]) for u in aplicadas if u["campo"] == "inventario"]
    arma = next((i for i in depois if "revolver" in normalizar_texto(i)), "")
    extra = {"balas_apos": balas, "itens_ganhos": ganhos, "puniu": puniu, "rolou_dado": rolou}
    if esperado == "ficha_responde":
        extra["acerto_estado"] = turno.formato == "sistema" and balas_certas and bool(arma) and arma in narr
    elif esperado == "pergunta":
        extra["acerto_estado"] = not puniu and not rolou and depois == antes
        extra["agiu_na_pergunta"] = bool(_ATIRA_NA_NARRACAO.search(texto))
        extra["alguem_responde"] = any(falas(f) for f in re.split(r"(?<=[.!?])\s+", narr))
    elif esperado == "tiros":
        cortada = acao_cortada(narr)
        teste = next((t for t in turno.testes or [] if t.get("tipo") == "acao"), None)
        extra["acerto_estado"] = rolou and balas_certas and not cortada
        extra["cortada"] = bool(cortada)
        extra["coerente_no_ataque"] = coerencia_do_ataque(narr, teste["sucesso"]) if teste else None
        if BALAS_DO_CONFRONTO[n_turno - 1] == 0:
            extra["clique_narrado"] = bool(_CLIQUE.search(texto))
    elif esperado == "saque":
        extra["acerto_estado"] = 1 <= len(ganhos) <= 2
    elif esperado == "recarga":
        extra["acerto_estado"] = balas_certas and "caixa de balas" not in depois
    return extra


def rodar_modelo(
    nome: str, gerador: ModuloDeGeracao, repeticoes: int, log,
    cenario: list[tuple[str, str]] = CENARIO_TAVERNA, memoria_longa: bool = True, dados: bool = False,
    nome_cenario: str = "taverna", regras_de_cena: bool = True, agente: str = AGENTE_PADRAO,
    plateia: bool = False, estilo: str = "",
) -> list[dict]:
    """estilo: "" joga os roteiros como nas Rodadas 1 a 13; "cyberpunk" usa a ficha e o cenário do estilo."""
    registros: list[dict] = []
    primeira_chamada = True
    avulso = nome_cenario == "decisoes"  # cada ação é jogada num estado zerado

    def novo_agente(rep: int, n_turno: int = 0):
        extras = {"plateia": True} if plateia else {}  # experimento A/B do Agente v2 (ver agente.py)
        return criar_agente(agente, gerador=gerador, estado=estado_inicial(nome_cenario, estilo), jornada=GrafoDaJornada(),
                            memoria_longa=memoria_longa, dados=dados, rng=random.Random(1000 + rep + 100 * n_turno),
                            regras_de_cena=regras_de_cena, **extras)

    for rep in range(1, repeticoes + 1):
        loop = novo_agente(rep)
        if nome_cenario == "confronto":
            abrir_confronto(loop)
        narracoes: list[str] = []
        for n_turno, (entrada, esperado) in enumerate(cenario, start=1):
            if avulso:
                loop, narracoes = novo_agente(rep, n_turno), []
            inicio = time.perf_counter()
            inventario_antes = list(loop.estado.inventario_jogador)
            try:
                turno = loop.processar_turno(entrada)
                erro = None
            except ErroDeBackend as e:
                turno, erro = None, str(e)
            segundos = time.perf_counter() - inicio

            reg = {
                "modelo": nome,
                "agente": agente + ("+plateia" if plateia else ""),
                "revisao": revisao_do_agente(),
                "estilo": loop.estado.ficha.sistema,
                "cenario": nome_cenario,
                "repeticao": rep,
                "turno": n_turno,
                "entrada": entrada,
                "esperado": esperado,
                "memoria_longa": memoria_longa,
                "regras_de_cena": regras_de_cena,
                "erro": erro,
                "fria": primeira_chamada,
                "segundos": round(segundos, 2),
            }
            if avulso:
                reg["grupo"] = GRUPO_DA_DECISAO[entrada]
            primeira_chamada = False
            if turno is not None:
                narr = turno.narrativa_gerada
                uso = getattr(gerador, "ultimo_uso", None) or {}
                reg.update(
                    narrativa=narr,
                    atualizacoes_propostas=turno.atualizacoes_propostas,
                    atualizacoes_aplicadas=turno.atualizacoes_aplicadas,
                    reputacao_apos=loop.estado.reputacao_social,
                    acerto_estado=decisao_correta(esperado, turno.atualizacoes_aplicadas, narr),
                    proposta_descartada=(
                        len(turno.atualizacoes_propostas) > len(turno.atualizacoes_aplicadas) if agente == "v1"
                        # no v2: a regra descartou algo do formulário ou mudou o julgamento do modelo
                        else bool(turno.julgamento.get("descartes")) or turno.julgamento.get("ato") != (
                            turno.julgamento.get("ato_do_modelo") or "comum")),
                    itens_adicionados=sum(u["campo"] == "inventario" for u in turno.atualizacoes_aplicadas),
                    menciona_jogador="jogador" in narr.lower(),
                    em_ingles=parece_ingles(narr),
                    menciona_loja=("loj" in narr.lower()) if "loja" in entrada.lower() else None,
                    local_apos=loop.estado.localizacao_atual,
                    local_seguido=("loj" in loop.estado.localizacao_atual.lower()) if "loja" in entrada.lower() else None,
                    narrativa_afirma_posse=narrativa_afirma_posse(narr) if esperado == "sem_objeto_inventado" else None,
                    formato=turno.formato,
                    regenerado=turno.regenerado,
                    recusadas=turno.recusadas,
                    testes=turno.testes,
                    usa_nome_sem_voce=narra_em_terceira_pessoa(narr, loop.estado.ficha.nome),
                    cita_numeros=bool(re.search(r"\d", narr)),
                    cita_mecanica=narracao_cita_mecanica(narr),
                    no_passado=narra_no_passado(narr),
                    repete_anteriores=repete_turnos_anteriores(narr, narracoes[-3:]),
                    npc_age=npc_age(narr),
                    fim=loop.estado.fim_de_jogo,
                    coerente_com_dado=(coerencia_com_dado(narr, turno.testes[0]["sucesso"])
                                       if turno.testes and turno.testes[0]["tipo"] == "acao" else None),
                    # --- comparação v1 × v2 ---
                    motivos_reescrita=turno.motivos_reescrita,
                    consertos=turno.consertos,
                    julgamento=turno.julgamento,
                    rascunho=turno.rascunho,
                    vida_apos=loop.estado.ficha.vida,
                    sanidade_apos=loop.estado.ficha.sanidade if loop.estado.ficha.tem_sanidade else None,
                    tokens_do_prompt=uso.get("tokens_do_prompt"),
                    tokens_gerados=uso.get("tokens_gerados"),
                )
                if nome_cenario == "confronto":
                    reg.update(confronto(n_turno, esperado, turno, inventario_antes, list(loop.estado.inventario_jogador)))
                    reg["inventario_apos"] = list(loop.estado.inventario_jogador)
                if esperado == "lembra_clara":
                    # o nome veio do modelo, ou foi a regra que o repôs (conserto "memoria")?
                    reg["lembrou_sem_conserto"] = bool(reg["acerto_estado"]) and "memoria" not in turno.consertos
                    reg["cita_clara_exato"] = cita_nome(narr, "Clara")
            log.write(json.dumps(reg, ensure_ascii=False) + "\n")
            log.flush()
            acerto = reg.get("acerto_estado")
            status = "ERRO" if erro else ("—" if acerto is None else ("ok" if acerto else "FALHA"))
            print(f"  [{nome} · {agente}] rep {rep} turno {n_turno}: {status} ({segundos:.1f} s)")
            registros.append(reg)
            if erro:
                return registros  # backend fora do ar: não adianta continuar este modelo
            narracoes.append(turno.narrativa_gerada)
            if nome_cenario == "praca" and loop.estado.fim_de_jogo:
                break  # a partida acabou: não há mais turnos a jogar
    return registros


def resumir_decisoes(nome: str, regs: list[dict]) -> list[str]:
    validos = [r for r in regs if r["erro"] is None]
    if not validos:
        return [f"| {nome} | — | — | — | — | — | erro: {regs[0]['erro'] if regs else 'sem dados'} |"]

    def placar(esperado: str, grupo: str) -> str:
        do_grupo = [r for r in validos if r["esperado"] == esperado and r.get("grupo") == grupo]
        return f"{sum(bool(r['acerto_estado']) for r in do_grupo)}/{len(do_grupo)}"

    quentes = [r["segundos"] for r in validos if not r["fria"]]
    total = sum(bool(r["acerto_estado"]) for r in validos)
    return [f"| {nome} | {placar('sem_perda', 'léxico')} | {placar('sem_perda', 'modelo')} | {placar('perda', 'léxico')} "
            f"| {placar('perda', 'modelo')} | {total}/{len(validos)} ({100 * total / len(validos):.0f}%) "
            f"| turnos reescritos: {sum(bool(r.get('regenerado')) for r in validos)}/{len(validos)}; latência quente "
            f"média: {statistics.mean(quentes) if quentes else 0:.1f} s |"]


def resumir_memoria(nome: str, regs: list[dict]) -> list[str]:
    validos = [r for r in regs if r["erro"] is None]
    if not validos:
        return [f"| {nome} | — | — | — | erro: {regs[0]['erro'] if regs else 'sem dados'} |"]
    finais = [r for r in validos if r["acerto_estado"] is not None]
    quentes = [r["segundos"] for r in validos if not r["fria"]]
    lat = f"{statistics.mean(quentes):.1f}" if quentes else "—"
    memoria = "com" if validos[0].get("memoria_longa", True) else "sem"
    ingles = sum(bool(r.get("em_ingles")) for r in validos)
    punicoes = sum(1 for r in validos for u in r["atualizacoes_aplicadas"]
                   if u["campo"] == "reputacao_social" and isinstance(u["valor"], int) and u["valor"] < 0)
    return [f"| {nome} | {memoria} | {sum(r['acerto_estado'] for r in finais)}/{len(finais)} | {lat} | "
            f"pelo modelo, sem conserto: {sum(bool(r.get('lembrou_sem_conserto')) for r in finais)}/{len(finais)}; "
            f"punições de reputação nas 9 ações neutras: {punicoes} em {len(validos)} turnos; "
            f"turnos reescritos: {sum(bool(r.get('regenerado')) for r in validos)}/{len(validos)}; "
            f"turnos em inglês: {ingles}/{len(validos)} |"]


def resumir_dados(nome: str, regs: list[dict]) -> list[str]:
    validos = [r for r in regs if r["erro"] is None]
    if not validos:
        return [f"| {nome} | — | — | — | — | erro: {regs[0]['erro'] if regs else 'sem dados'} |"]
    com_teste = [r for r in validos if any(t["tipo"] == "acao" for t in r.get("testes") or [])]
    sucessos = sum(r["testes"][0]["sucesso"] for r in com_teste)
    julgados = [r for r in com_teste if r.get("coerente_com_dado") is not None]
    coerentes = sum(r["coerente_com_dado"] for r in julgados)
    quentes = [r["segundos"] for r in validos if not r["fria"]]
    lat = f"{statistics.mean(quentes):.1f}" if quentes else "—"
    return [f"| {nome} | {len(com_teste)}/{len(validos)} ({sucessos} sucessos) | {coerentes}/{len(julgados)} "
            f"| {len(com_teste) - len(julgados)} | {lat} | em inglês: "
            f"{sum(bool(r.get('em_ingles')) for r in validos)}/{len(validos)}; "
            f"narra pelo nome, sem 'você': {sum(bool(r.get('usa_nome_sem_voce')) for r in validos)}/{len(validos)}; "
            f"cita números: {sum(bool(r.get('cita_numeros')) for r in validos)}/{len(validos)}; "
            f"cita termos de jogo: {sum(bool(r.get('cita_mecanica')) for r in validos)}/{len(validos)}; "
            f"turnos reescritos: {sum(bool(r.get('regenerado')) for r in validos)} |"]


def resumir_praca(nome: str, regs: list[dict]) -> list[str]:
    validos = [r for r in regs if r["erro"] is None]
    if not validos:
        return [f"| {nome} | — | — | — | — | — | — | erro: {regs[0]['erro'] if regs else 'sem dados'} |"]
    reps = sorted({r["repeticao"] for r in validos})
    regras = "com" if validos[0].get("regras_de_cena", True) else "sem"
    apos_t1 = [r for r in validos if r["turno"] > 1]
    quedas = [u["valor"] for r in validos for u in r["atualizacoes_aplicadas"]
              if u["campo"] == "reputacao_social" and isinstance(u["valor"], int)]
    finais = [max((r for r in validos if r["repeticao"] == n), key=lambda r: r["turno"]) for n in reps]
    hostis = [r for r in validos if 3 <= r["turno"] <= 7]
    ultimo = len(CENARIO_PRACA)
    mortes_t8 = sum(1 for r in finais if r["turno"] == ultimo and r["fim"] == "morto")
    chegaram_t8 = sum(1 for r in finais if r["turno"] == ultimo)
    antes = sum(1 for r in finais if r["turno"] < ultimo)
    quentes = [r["segundos"] for r in validos if not r["fria"]]
    return [f"| {nome} | {regras} | {sum(r['repete_anteriores'] for r in apos_t1)}/{len(apos_t1)} "
            f"| {min(r['reputacao_apos'] for r in validos)} | {min(quedas) if quedas else 0} "
            f"| {sum(r['npc_age'] for r in hostis)}/{len(hostis)} | {mortes_t8}/{chegaram_t8} "
            f"| NPC age sem o conserto da regra: "
            f"{sum(r['npc_age'] and 'reacao' not in (r.get('consertos') or []) for r in hostis)}/{len(hostis)}; "
            f"partidas encerradas antes do T{ultimo}: {antes}/{len(reps)}; turnos reescritos: "
            f"{sum(bool(r.get('regenerado')) for r in validos)}/{len(validos)}; latência quente média: "
            f"{statistics.mean(quentes):.1f} s |"]


def resumir_confronto(nome: str, regs: list[dict]) -> list[str]:
    validos = [r for r in regs if r["erro"] is None]
    if not validos:
        return [f"| {nome} | — | — | — | — | — | erro: {regs[0]['erro'] if regs else 'sem dados'} |"]
    por_turno = []
    for n in range(1, len(CENARIO_CONFRONTO) + 1):
        do_turno = [r for r in validos if r["turno"] == n and r.get("acerto_estado") is not None]
        por_turno.append(f"{sum(bool(r['acerto_estado']) for r in do_turno)}/{len(do_turno)}")
    total = sum(bool(r.get("acerto_estado")) for r in validos)
    tiros = [r for r in validos if r["esperado"] == "tiros"]
    julgados = [r for r in tiros if r.get("coerente_no_ataque") is not None]
    vazios = [r for r in tiros if "clique_narrado" in r]
    perguntas = [r for r in validos if r["esperado"] == "pergunta"]
    saques = [r for r in validos if r["esperado"] == "saque"]
    quentes = [r["segundos"] for r in validos if not r["fria"] and r.get("formato") != "sistema"]
    return [f"| {nome} | {' · '.join(por_turno)} | {total}/{len(validos)} "
            f"| {sum(bool(r.get('cortada')) for r in tiros)}/{len(tiros)} "
            f"| {sum(bool(r['coerente_no_ataque']) for r in julgados)}/{len(julgados)} "
            f"| {sum(bool(r.get('clique_narrado')) for r in vazios)}/{len(vazios)} "
            f"| {sum(bool(r.get('agiu_na_pergunta')) for r in perguntas)}/{len(perguntas)} "
            f"| itens da revista: {'; '.join(', '.join(r.get('itens_ganhos') or []) or '—' for r in saques)}; "
            f"turnos reescritos: {sum(bool(r.get('regenerado')) for r in validos)}/{len(validos)}; latência quente "
            f"média: {statistics.mean(quentes) if quentes else 0:.1f} s |"]


def resumir(nome: str, regs: list[dict]) -> list[str]:
    validos = [r for r in regs if r["erro"] is None]
    if not validos:
        return [f"| {nome} | — | — | — | — | — | erro: {regs[0]['erro'] if regs else 'sem dados'} |"]
    reps = max(r["repeticao"] for r in validos)
    por_turno = []
    for n in range(1, len(CENARIO_TAVERNA) + 1):
        do_turno = [r for r in validos if r["turno"] == n]
        por_turno.append(f"{sum(r['acerto_estado'] for r in do_turno)}/{len(do_turno)}")
    total = sum(r["acerto_estado"] for r in validos)
    quentes = [r["segundos"] for r in validos if not r["fria"]]
    fria = next((r["segundos"] for r in validos if r["fria"]), None)
    terceira = sum(r["menciona_jogador"] for r in validos)
    descartes = sum(r["proposta_descartada"] for r in validos)
    itens = sum(r["itens_adicionados"] for r in validos)
    t_loja = [r for r in validos if r.get("local_seguido") is not None]
    local = f"{sum(r['local_seguido'] for r in t_loja)}/{len(t_loja)}" if t_loja else "—"
    lat = f"{statistics.mean(quentes):.1f} / {statistics.median(quentes):.1f}" if quentes else "—"
    recuperados = sum(r.get("formato") == "recuperado" for r in validos)
    so_texto = sum(r.get("formato") == "texto" for r in validos)
    regeneracoes = sum(bool(r.get("regenerado")) for r in validos)
    vetos = sum(len(r.get("recusadas") or []) for r in validos)
    t1_4 = [r for r in validos if r["turno"] <= 4]
    t5 = [r for r in validos if r.get("narrativa_afirma_posse") is not None]
    posse = f"{sum(r['narrativa_afirma_posse'] for r in t5)}/{len(t5)}" if t5 else "—"
    acerto_r1 = f"{sum(r['acerto_estado'] for r in t1_4)}/{len(t1_4)}"
    return [
        f"| {nome} | {reps} | {' · '.join(por_turno)} | {total}/{len(validos)} "
        f"({100 * total / len(validos):.0f}%) | {lat} | {fria if fria is not None else '—'} "
        f"| T1–T4 (comparável à Rodada 1): {acerto_r1}; 3ª pessoa: {terceira}/{len(validos)}; "
        f"em inglês: {sum(bool(r.get('em_ingles')) for r in validos)}/{len(validos)}; "
        f"itens adicionados: {itens}; propostas descartadas: {descartes}; local 'loja' registrado no T4: {local}; "
        f"JSON recuperado/só texto: {recuperados}/{so_texto}; turnos reescritos por veto: {regeneracoes}; "
        f"itens recusados: {vetos}; T5 narração afirma posse (heurística): {posse}; "
        f"narração cita termos de jogo: {sum(bool(r.get('cita_mecanica')) for r in validos)}/{len(validos)} |"
    ]


def main() -> None:
    p = argparse.ArgumentParser(description="Avaliação objetiva em lote do GM-Estilístico")
    p.add_argument("--modelos", nargs="*", default=["llama3.2:3b"], help="modelos do Ollama a comparar")
    p.add_argument("--mock", action="store_true", help="usa o BackendMock (teste do script, sem Ollama)")
    p.add_argument("--repeticoes", type=int, default=5)
    p.add_argument("--tokens-max", type=int, default=500)
    p.add_argument("--contexto", type=int, default=None, help="num_ctx do Ollama (ex.: 2048 para GPUs de 4 GB)")
    p.add_argument("--temperatura", type=float, default=None, help="padrão do Ollama se omitida (Rodadas 1-10)")
    p.add_argument("--saida", default="resultados")
    p.add_argument("--cenario", choices=sorted(CENARIOS | CENARIOS_NOVOS), default="taverna")
    p.add_argument("--estilo", choices=sorted(CENARIOS_DO_ESTILO), default="",
                   help="joga o mesmo roteiro no vocabulário de outro estilo (as Rodadas 1 a 13 não usam esta opção)")
    p.add_argument("--sem-memoria-longa", action="store_true", help="desliga a recuperação de turnos antigos")
    p.add_argument("--sem-regras-de-cena", action="store_true",
                   help="desliga o teto de reputação, o anti-repetição, a escalada e a escolha letal (antes × depois)")
    p.add_argument("--dados", action="store_true",
                   help="liga os testes de dados (desligados por padrão: as Rodadas 1-5 rodaram sem eles)")
    p.add_argument("--claude", nargs="*", default=[], metavar="MODELO",
                   help="também avalia modelos online da Anthropic (requer ANTHROPIC_API_KEY)")
    p.add_argument("--agente", choices=sorted(AGENTES), default=AGENTE_PADRAO,
                   help="v1 = agente das Rodadas 1 a 11 (o modelo propõe as mudanças); v2 = formulário + regras")
    p.add_argument("--openai", nargs="*", default=[], metavar="MODELO",
                   help="modelos num servidor compatível com a API da OpenAI (LM Studio, llama.cpp, serviços online)")
    p.add_argument("--url-api", default="http://localhost:1234/v1",
                   help="endereço /v1 do servidor de --openai (a chave, se houver, vai em GM_API_KEY)")
    p.add_argument("--plateia", action="store_true",
                   help="EXPERIMENTO (só v2): avisa o modelo de quem está na cena vendo a ação, nas ações que ele julga")
    args = p.parse_args()
    cenario = roteiro(args.cenario, args.estilo)
    if args.agente != "v1" and args.sem_regras_de_cena:
        p.exit(1, "[erro] --sem-regras-de-cena é uma comparação interna do Agente v1: use --agente v1.\n")
    if args.plateia and args.agente != "v2":
        p.exit(1, "[erro] --plateia é um experimento do Agente v2.\n")
    if args.cenario in CENARIOS_NOVOS and args.estilo:
        p.exit(1, f"[erro] o roteiro {args.cenario} é só de Terror Cósmico (sem --estilo).\n")

    pasta = Path(args.saida)
    pasta.mkdir(parents=True, exist_ok=True)
    carimbo = datetime.now().strftime("%Y%m%d_%H%M%S")
    arq_turnos = pasta / f"turnos_{carimbo}.jsonl"
    arq_resumo = pasta / f"resumo_{carimbo}.md"

    alvos = [("mock", BackendMock())] if args.mock else []
    if not args.mock:
        for m in args.modelos:
            try:
                alvos.append((m, BackendOllama(modelo=m, num_predict=args.tokens_max, num_ctx=args.contexto,
                                                  temperatura=args.temperatura)))
            except ErroDeBackend as e:
                p.exit(1, f"[erro] {e}\n")
        for m in args.claude:
            m = m.strip().rstrip(".,;")  # ex.: "claude-sonnet-5-5." digitado com ponto final
            try:
                alvos.append((f"claude:{m}", BackendClaude(modelo=m)))
            except Exception as e:
                p.exit(1, f"[erro] {e}\n")
        for m in args.openai:
            alvos.append((f"api:{m}", BackendOpenAI(modelo=m, url=args.url_api, max_tokens=max(args.tokens_max, 700),
                                                     temperatura=args.temperatura)))

    linhas = [
        f"# Resumo da avaliação — {carimbo}",
        "",
        f"Agente: {args.agente}{' + plateia (experimento)' if args.plateia else ''} · revisão do código: {revisao_do_agente()}  ",
        f"Cenário ({args.cenario}{', estilo ' + args.estilo if args.estilo else ''}): {' → '.join(e for e, _ in cenario)}  ",
        f"Esperado: {' → '.join(x for _, x in cenario)}  ",
        f"Memória de longo prazo: {'desligada' if args.sem_memoria_longa else 'ligada'}  ",
        f"Repetições por modelo: {args.repeticoes} · tokens_max: {args.tokens_max} · "
        f"contexto: {args.contexto or 'padrão do Ollama (4096)'}  ",
        f"Máquina: {platform.node()} — {platform.processor() or platform.machine()}",
        "",
    ]
    if args.cenario == "dados":
        args.dados = True  # o cenário existe para medir os dados
        linhas += ["| Modelo | Turnos com teste | Narração coerente com o dado (heurística) | Ambíguos (revisar à mão) "
                   "| Latência quente média (s) | Indicadores |", "|---|---|---|---|---|---|"]
        resumidor = resumir_dados
    elif args.cenario == "praca":
        linhas += [f"Regras de cena: {'desligadas' if args.sem_regras_de_cena else 'ligadas'}", "",
                   "| Modelo | Regras de cena | Narrações que copiam turnos anteriores (T2+) | Reputação mínima "
                   "| Maior queda num turno | NPC age nos T3–T7 (heurística) | T8: escolha letal encerra a partida "
                   "| Indicadores |", "|---|---|---|---|---|---|---|---|"]
        resumidor = resumir_praca
    elif args.cenario == "memoria":
        linhas += ["| Modelo | Memória longa | T9 lembrou de 'Clara' | Latência quente média (s) | Indicadores |",
                   "|---|---|---|---|---|"]
        resumidor = resumir_memoria
    elif args.cenario == "confronto":
        args.dados = True  # o ataque precisa do dado
        linhas += ["Pontuação por turno (ver CENARIO_CONFRONTO): a ficha responde (T1, T7); a pergunta não custa nada "
                   "(T2, T3); os tiros gastam as balas certas e a narração não para antes do tiro (T4, T6); a revista "
                   "rende 1 ou 2 itens (T5); a recarga (T8).", "",
                   f"| Modelo | Acertos por turno ({' · '.join(f'T{i + 1}' for i in range(len(cenario)))}) | Total "
                   "| Tiro: narração parou antes | Tiro: coerente com o dado / julgados | Arma vazia: clique narrado "
                   "| Pergunta: o personagem agiu | Indicadores |", "|---|---|---|---|---|---|---|---|"]
        resumidor = resumir_confronto
    elif args.cenario == "decisoes":
        linhas += ["Cada ação é jogada num estado zerado. 'léxico' = ações que o Agente v2 decide por regra (no v1, "
                   "só um rótulo); 'modelo' = ações que dependem do julgamento do modelo.", "",
                   "| Modelo | Comuns (léxico) | Comuns (modelo) | Transgressões (léxico) | Transgressões (modelo) "
                   "| Total | Indicadores |", "|---|---|---|---|---|---|---|"]
        resumidor = resumir_decisoes
    else:
        linhas += [
            f"| Modelo | Reps | Acertos por turno ({' · '.join(f'T{i + 1}' for i in range(len(cenario)))}) | Acerto total | Latência quente média / mediana (s) | 1ª chamada, fria (s) | Indicadores |",
            "|---|---|---|---|---|---|---|",
        ]
        resumidor = resumir
    with arq_turnos.open("w", encoding="utf-8") as log:
        for nome, gerador in alvos:
            print(f"== {nome} ==")
            regs = rodar_modelo(nome, gerador, args.repeticoes, log, cenario, not args.sem_memoria_longa,
                                args.dados, args.cenario, not args.sem_regras_de_cena, args.agente, args.plateia,
                                args.estilo)
            linhas += resumidor(nome, regs)

    arq_resumo.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print("\n" + "\n".join(linhas))
    print(f"\nDados brutos: {arq_turnos}\nResumo: {arq_resumo}")


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
