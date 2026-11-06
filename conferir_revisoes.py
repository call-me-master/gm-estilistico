"""
Conferência da Tabela 15 (pedida na revisão de 03/11/2026): o Llama 3 foi medido na Rodada 16 e o Llama 3.2 na
Rodada 15, em revisões diferentes do código. Este script lê os registros brutos das duas execuções e o código
atual e responde, para cada roteiro de um jogador:

  1. em que revisão do código cada parte foi medida;
  2. se as ações do roteiro e as rolagens de dados foram as mesmas nas duas execuções;
  3. em quantos turnos a única regra de jogo que mudou entre as revisões poderia ter agido: no Agente v4, a saída
     registrada pela regra ("a caminho (saiu de ...)") deixou de valer quando o jogador diz que vai a um lugar e o
     personagem já está nele. A regra nova só muda alguma coisa nesses turnos.

As outras mudanças entre as revisões não mudam o jogo de um jogador: a nova tentativa quando a conexão com o
Ollama cai (geracao.py, no meio da Rodada 15) e os fatos do colega na mesa (mesa.py, que avaliar.py e
autojogar.py não carregam; o item 4 do relatório confere).

    python conferir_revisoes.py      (grava dados_avaliacao/rodada16/revisoes_r15_r16.md)
"""

from __future__ import annotations

import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import autojogar  # noqa: E402,F401  (só para conferir que o roteiro da partida longa não carrega a mesa)
from avaliar import abrir_confronto, estado_inicial  # noqa: E402
from gm_estilistico.agente import A_CAMINHO, ORDEM_CANONICA, criar_agente, revisao_do_agente  # noqa: E402
from gm_estilistico.cenarios import CENARIOS_PADRAO  # noqa: E402
from gm_estilistico.estado import EstadoDoMundo  # noqa: E402
from gm_estilistico.narrativa import GrafoDaJornada  # noqa: E402
from gm_estilistico.personagem import REGRAS  # noqa: E402

MESA_CARREGADA = "gm_estilistico.mesa" in sys.modules

DADOS = AQUI / "dados_avaliacao"
EXECUCOES = {"Rodada 15 (Llama 3.2)": DADOS / "rodada15", "Rodada 16 (Llama 3)": DADOS / "rodada16" / "llama3_8b"}
ROTEIROS = ("decisoes_v4", "taverna_v4", "memoria_v4", "dados_v4", "praca_v4", "confronto_v4", "confronto_v2",
            "longa_terror_v4", "longa_fantasia_v4")
SAIDA = DADOS / "rodada16" / "revisoes_r15_r16.md"
ETAPAS = tuple(et.value for et in ORDEM_CANONICA)


class SemModelo:
    """Nenhuma chamada ao modelo acontece aqui: só a leitura da ação e a regra do local."""

    def __getattr__(self, nome):
        raise RuntimeError(f"o modelo não deveria ser chamado ({nome})")


def ler(pasta: Path) -> list[dict]:
    """Os turnos gravados (*.jsonl; as partes interrompidas, *.jsonl.incompleta, ficaram fora da comparação)."""
    turnos = []
    for arquivo in sorted(pasta.glob("*.jsonl")):
        for linha in arquivo.read_text(encoding="utf-8").splitlines():
            if linha.strip():
                r = json.loads(linha)
                r["_arquivo"] = arquivo.name
                turnos.append(r)
    return turnos


def acao(r: dict) -> str:
    return r.get("entrada") or r.get("acao") or ""


def local_depois(r: dict) -> str:
    return str(r.get("local_apos") if "local_apos" in r else r.get("local") or "")


def rolagens(r: dict) -> tuple:
    return tuple((t.get("atributo"), t.get("rolagem")) for t in (r.get("testes") or []) if isinstance(t, dict))


def novo_jogo(r: dict):
    """O agente montado como na execução (avaliar.py para os roteiros curtos, autojogar.py para as longas)."""
    rep = r.get("repeticao", 1)
    if r.get("cenario"):
        jogo = criar_agente("v4", gerador=SemModelo(), estado=estado_inicial(r["cenario"], ""), jornada=GrafoDaJornada(),
                            memoria_longa=True, dados=False, rng=random.Random(1000 + rep), regras_de_cena=True)
        if r["cenario"] == "confronto":
            abrir_confronto(jogo)
        return jogo
    regras = REGRAS[r["estilo"]]
    d = regras.aleatorio(random.Random(100 + rep))
    estado = EstadoDoMundo(ficha=regras.criar(**d), inventario_jogador=list(d["itens"]))
    jogo = criar_agente("v4", SemModelo(), estado, rng=random.Random(2000 + rep), dados=False)
    # (sem a narração de abertura, que chamaria o modelo: o lugar de partida é o do cenário)
    jogo.estado.cenario = CENARIOS_PADRAO[r["estilo"]]
    jogo.estado.localizacao_atual = jogo.estado.cenario.local_inicial
    return jogo


def regra_do_destino(turnos: list[dict]) -> Counter:
    """
    Para cada turno: o local antes dele (o do turno anterior da mesma partida; no roteiro de decisões avulsas,
    cada ação começa num estado zerado), a leitura da ação pelo Agente v4 atual e o teste da regra nova.
    """
    c = Counter()
    partidas: dict[tuple, list[dict]] = defaultdict(list)
    for r in turnos:
        partidas[(r["_arquivo"], r.get("repeticao", 1))].append(r)
    for chave, lista in partidas.items():
        lista.sort(key=lambda r: r["turno"])
        jogo = novo_jogo(lista[0])
        inicial = jogo.estado.localizacao_atual
        antes = inicial
        for r in lista:
            if r.get("cenario") == "decisoes":
                antes = inicial
            c["turnos"] += 1
            analise = jogo._analisar(acao(r))
            jogo.estado.localizacao_atual = antes
            depois = local_depois(r)
            saida_pela_regra = depois.startswith(f"{A_CAMINHO} (saiu de") and not antes.startswith(A_CAMINHO)
            if analise.desloca:
                c["ação de ir"] += 1
                if jogo._ja_esta_no_destino(analise, ETAPAS):
                    c["destino = lugar atual"] += 1
                    if saida_pela_regra:
                        c["destino = lugar atual e saída pela regra"] += 1
            if saida_pela_regra:
                c["saída pela regra"] += 1
            antes = depois or antes
    return c


def main() -> None:
    linhas = ["# Conferência das revisões do código: Rodada 15 (Llama 3.2) × Rodada 16 (Llama 3)", "",
              f"Gerado por `conferir_revisoes.py` (código atual: revisão {revisao_do_agente()}), a partir dos "
              "registros brutos. Nenhum modelo é chamado.", ""]

    # 1. revisões
    linhas += ["## 1. Em que revisão cada parte foi medida", "",
               "| Roteiro | Execução | Modelo | Agente | Revisão | Turnos |", "|---|---|---|---|---|---|"]
    dados: dict[tuple[str, str], list[dict]] = {}
    for roteiro in ROTEIROS:
        for nome, pasta in EXECUCOES.items():
            turnos = ler(pasta / roteiro)
            dados[(roteiro, nome)] = turnos
            grupos = Counter((r.get("modelo"), r.get("agente"), r.get("revisao")) for r in turnos)
            for (modelo, agente, revisao), n in sorted(grupos.items()):
                linhas.append(f"| {roteiro} | {nome} | {modelo} | {agente} | {revisao} | {n} |")
    linhas.append("")

    # 2. as mesmas entradas
    r15, r16 = EXECUCOES
    linhas += ["## 2. As mesmas ações e as mesmas rolagens", "",
               "Cada turno é identificado por (repetição, turno). \"Mesma ação\" compara o texto do jogador; "
               "\"mesmas rolagens\", o atributo e o valor de cada dado rolado. O dado vem de um gerador com a mesma "
               "semente nas duas execuções, mas o teste de Sanidade só é rolado quando o modelo marca a sanidade como "
               "abalada (agente.py): um teste desses a mais numa execução desloca os valores seguintes daquela "
               "repetição. A última coluna conta as repetições com alguma rolagem diferente e, entre parênteses, "
               "quantas delas começam a divergir num teste de Sanidade que só uma das execuções fez.", "",
               "| Roteiro | Turnos (R15 / R16) | Turnos nas duas | Mesma ação | Mesmas rolagens "
               "| Repetições com rolagem diferente (começando na Sanidade) |", "|---|---|---|---|---|---|"]
    total_comuns = acoes_iguais = reps_divergentes = reps_pela_sanidade = 0
    for roteiro in ROTEIROS:
        a = {(r.get("repeticao", 1), r["turno"]): r for r in dados[(roteiro, r15)]}
        b = {(r.get("repeticao", 1), r["turno"]): r for r in dados[(roteiro, r16)]}
        comuns = sorted(set(a) & set(b))
        mesma_acao = sum(acao(a[k]) == acao(b[k]) for k in comuns)
        mesmas_rolagens = sum(rolagens(a[k]) == rolagens(b[k]) for k in comuns)
        divergentes = pela_sanidade = 0
        for rep in sorted({k[0] for k in comuns}):
            primeiro = next((k for k in comuns if k[0] == rep and rolagens(a[k]) != rolagens(b[k])), None)
            if primeiro is None:
                continue
            divergentes += 1
            sem_sanidade = [tuple(x for x in rolagens(t[primeiro]) if x[0] != "sanidade") for t in (a, b)]
            pela_sanidade += sem_sanidade[0] == sem_sanidade[1]
        total_comuns += len(comuns)
        acoes_iguais += mesma_acao
        reps_divergentes += divergentes
        reps_pela_sanidade += pela_sanidade
        linhas.append(f"| {roteiro} | {len(a)} / {len(b)} | {len(comuns)} | {mesma_acao} | {mesmas_rolagens} "
                      f"| {divergentes} ({pela_sanidade}) |")
    linhas.append("")

    # 3. a regra que mudou
    linhas += ["## 3. A regra que mudou entre as revisões (Agente v4)", "",
               "Entre as revisões c322108984 e 3f560fdfbc, o Agente v4 deixou de registrar a saída "
               "(\"a caminho (saiu de ...)\") quando o lugar para onde o jogador diz que vai já é o lugar atual. "
               "Colunas: turnos; turnos com ação de ir; desses, os que têm o destino igual ao lugar atual (os "
               "únicos em que a regra nova age); turnos em que a saída foi registrada pela regra; e os turnos com as "
               "duas coisas (os que a regra nova teria mudado). O Agente v2 (confronto_v2) não tem a regra nova e "
               "ficou fora desta parte.", "",
               "| Roteiro | Execução | Turnos | Ação de ir | Destino = lugar atual | Saída pela regra "
               "| Destino = lugar atual e saída pela regra |", "|---|---|---|---|---|---|---|"]
    afetados = Counter()
    for roteiro in ROTEIROS:
        if roteiro.endswith("_v2"):
            continue
        for nome in EXECUCOES:
            c = regra_do_destino(dados[(roteiro, nome)])
            afetados[nome] += c["destino = lugar atual"]
            linhas.append(f"| {roteiro} | {nome} | {c['turnos']} | {c['ação de ir']} | {c['destino = lugar atual']} "
                          f"| {c['saída pela regra']} | {c['destino = lugar atual e saída pela regra']} |")
    controle = novo_jogo({"estilo": "terror", "repeticao": 1})
    resultado = {}
    for frase in ("Vou para a taverna.", "Vou para o cais."):
        controle.estado.localizacao_atual = "taverna"
        analise = controle._analisar(frase)
        resultado[frase] = bool(analise.desloca and controle._ja_esta_no_destino(analise, ETAPAS))
    linhas += ["", "Controle do teste acima, com o personagem na taverna: "
               + "; ".join(f"“{frase}” {'aciona' if v else 'não aciona'} a regra nova" for frase, v in resultado.items())
               + ". (O comportamento da regra também tem teste automatizado: testes/test_cyberpunk_v4.py, "
               "TestJaEstaNoDestino.)", ""]

    # 4. a mesa
    linhas += ["## 4. A mudança da mesa", "",
               f"Carregando avaliar.py e autojogar.py, o módulo da mesa (gm_estilistico/mesa.py) "
               f"{'FOI' if MESA_CARREGADA else 'não foi'} carregado: a mudança dos fatos do colega "
               f"{'pode' if MESA_CARREGADA else 'não pode'} agir nos roteiros de um jogador.", ""]

    # conclusão, calculada
    linhas += ["## Conclusão", ""]
    if acoes_iguais == total_comuns and reps_pela_sanidade == reps_divergentes and not any(afetados.values()) \
            and not MESA_CARREGADA:
        linhas.append(f"Nos {total_comuns} turnos que as duas execuções têm em comum, as ações do roteiro foram as "
                      f"mesmas; as rolagens só divergiram em {reps_divergentes} repetições, todas a partir de um teste "
                      "de Sanidade que só uma das execuções fez, isto é, a partir de uma resposta do modelo. Em nenhum "
                      "turno das duas execuções o destino dito pelo jogador era o lugar atual: a única regra de jogo "
                      "que mudou entre as revisões não agiu em nenhum dos roteiros de um jogador, e a mudança da mesa "
                      "não é carregada por eles. Nos registros, as duas colunas da Tabela 15 diferem pelo modelo e pela "
                      "variação de uma execução para outra (o que decorre das respostas do modelo), e não pelas regras; "
                      "como cada modelo foi executado uma vez, as duas causas não se separam.")
    else:
        linhas.append(f"Turnos em comum com a mesma ação: {acoes_iguais} de {total_comuns}; repetições com rolagem "
                      f"diferente: {reps_divergentes} ({reps_pela_sanidade} começando num teste de Sanidade); turnos em "
                      f"que a regra nova poderia agir: {dict(afetados)}; mesa carregada: {MESA_CARREGADA}. As "
                      "diferenças da Tabela 15 não podem ser atribuídas só ao modelo nos roteiros em que a regra "
                      "poderia agir.")
    SAIDA.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    print("\n".join(linhas))


if __name__ == "__main__":
    main()
