"""
Replay do Agente v4 (Mestre de mesa) sobre as partidas longas gravadas
======================================================================
O que o v4 FARIA com as narrações que o modelo real escreveu na Rodada 13 (llama3.2:3b, v2 e v3): cada partida é
jogada de novo pelo v3 e pelo v4, e o "modelo" responde com o que foi gravado (no turno reescrito, o rascunho na
1ª chamada e a narração final na 2ª). Mede o que é regra (consertos, reescritas pedidas, o que o prompt traz);
NÃO mede o que o modelo escreveria lendo o prompt novo (isso é a Rodada 14: `python rodada14.py`).

    python replay_v4.py                          -> dados_avaliacao/replay_v4_mestre.md
    python replay_v4.py --pasta resultados/x     outra pasta com partidas longas
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from gm_estilistico.agente import criar_agente, revisao_do_agente
from gm_estilistico.cenarios import CENARIOS_PADRAO
from gm_estilistico.estado import EstadoDoMundo
from gm_estilistico.geracao import ModuloDeGeracao
from gm_estilistico.personagem import REGRAS

AQUI = Path(__file__).resolve().parent
CONSERTOS_DO_V4 = ("voz_do_personagem", "segunda_pessoa", "repeticao")


class Gravado(ModuloDeGeracao):
    """Responde com o que o modelo real escreveu: o rascunho e depois a narração final de cada turno."""

    def __init__(self, turnos: list[dict]) -> None:
        self.respostas = {0: ["Você chega. Algo aqui não está certo."]}
        self.locais = {0: ""}
        for t in turnos:
            self.respostas[t["turno"]] = ([t["rascunho"]] if t.get("rascunho") else []) + [t["narrativa"]]
            self.locais[t["turno"]] = str(t.get("local") or "")
        self.vez = 0
        self.chamada = 0
        self.pedidos: list[tuple[int, str, str]] = []  # (turno, sistema, usuário)

    def gerar(self, *args):
        raise NotImplementedError

    def gerar_bruto(self, sistema, usuario, esquema=None, num_predict=None, temperatura=None) -> str:
        self.pedidos.append((self.vez, sistema, usuario))
        opcoes = self.respostas.get(self.vez) or self.respostas[0]
        texto = opcoes[min(self.chamada, len(opcoes) - 1)]
        self.chamada += 1
        local = self.locais.get(self.vez, "")
        local = "" if local.startswith("a caminho") else local
        return json.dumps({"ato": "comum", "local_atual": local, "itens_ganhos": [], "itens_perdidos": [],
                           "objetos_na_cena": [], "vida": "igual", "sanidade": "igual", "narrativa": texto},
                          ensure_ascii=False)


def jogar_de_novo(turnos: list[dict], agente: str):
    """(agente, gerador, turnos jogados) com o agente pedido respondendo com o que foi gravado."""
    estilo, rep = turnos[0]["estilo"], turnos[0].get("repeticao", 1)
    regras = REGRAS[estilo]
    d = regras.aleatorio(random.Random(100 + rep))  # a mesma ficha de autojogar.py
    estado = EstadoDoMundo(ficha=regras.criar(**d), inventario_jogador=list(d["itens"]))
    gerador = Gravado(turnos)
    jogo = criar_agente(agente, gerador, estado, rng=random.Random(2000 + rep), dados=False)
    jogo.iniciar_cenario(CENARIOS_PADRAO[estilo])
    jogados = []
    for t in turnos:
        gerador.vez, gerador.chamada = t["turno"], 0
        jogados.append(jogo.processar_turno(t["acao"]))
    return jogo, gerador, jogados


def ler(pasta: Path) -> dict[tuple, list[dict]]:
    partidas: dict[tuple, list[dict]] = defaultdict(list)
    for arquivo in sorted(pasta.rglob("partida_longa_*.jsonl")):
        for linha in arquivo.read_text(encoding="utf-8").splitlines():
            r = json.loads(linha)
            if "acao" in r and r.get("narrativa") and not r.get("erro"):
                partidas[(r["modelo"], r.get("agente", "v1"), r["estilo"], arquivo.name, r.get("repeticao", 1))].append(r)
    for turnos in partidas.values():
        turnos.sort(key=lambda r: r["turno"])
    return partidas


def analisar(pasta: Path) -> str:
    linhas = [f"# Replay do Agente v4 (Mestre de mesa) sobre partidas longas gravadas — {pasta.name}", "",
              f"Código: revisão {revisao_do_agente()}. Cada partida é jogada de novo pelo v3 e pelo v4; o \"modelo\" "
              "responde com o que foi gravado (no turno que tinha sido reescrito, o rascunho na 1ª chamada e a narração "
              "final na 2ª). Mede o que é regra; NÃO mede o que o modelo escreveria lendo o prompt do v4.", "",
              "Colunas: turnos; consertos do v4 (frase em que o personagem fala sem o jogador ter falado; nome do "
              "personagem trocado por 'você'; frase copiada de 4 a 12 turnos antes); reescritas que o v4 pediria a "
              "mais por 'terceira pessoa' (o nome sobrou porque a cena fala dele por ele/ela); turnos com instrução "
              "de condução (ação repetida); prompts em que alguém já conhecido está listado como 'em outro lugar'; "
              "prompts em que alguém está na cena porque viaja junto com o personagem (item 11 do v4); caracteres a "
              "mais no prompt em relação ao v3 (média).", ""]
    linhas += ["| Modelo | Agente gravado | Estilo | Rep. | Turnos | Fala do personagem tirada | Nome → você "
               "| Cópia de longe tirada | Reescritas a mais (3ª pessoa) | Condução | Prompts com gente em outro lugar "
               "| Prompts com quem viaja junto | Caracteres a mais |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    exemplos: dict[str, list[str]] = defaultdict(list)
    totais = Counter()
    fechos = []
    for (modelo, gravado, estilo, _, rep), turnos in sorted(ler(pasta).items()):
        _, g3, t3 = jogar_de_novo(turnos, "v3")
        j4, g4, t4 = jogar_de_novo(turnos, "v4")
        c = Counter()
        for original, a, b in zip(turnos, t3, t4):
            for conserto in CONSERTOS_DO_V4:
                if conserto in b.consertos and conserto not in a.consertos:
                    c[conserto] += 1
                    if len(exemplos[conserto]) < 4:
                        exemplos[conserto].append(f"T{original['turno']} ({estilo}, “{original['acao']}”): "
                                                  f"{a.narrativa_gerada[:220]} → {b.narrativa_gerada[:220]}")
            if "terceira_pessoa" in b.motivos_reescrita and "terceira_pessoa" not in a.motivos_reescrita:
                c["reescrita"] += 1
            c["conducao"] += bool((b.julgamento or {}).get("conducao"))
        prompts3 = {n: u for n, _, u in g3.pedidos}
        prompts4 = [(n, u) for n, _, u in g4.pedidos]
        c["longe"] = len({n for n, u in prompts4 if "Em outros lugares (NÃO estão nesta cena" in u})
        c["junto"] = len({n for n, u in prompts4 if "viaja junto desde o turno" in u})
        extra = [len(u) - len(prompts3[n]) for n, u in prompts4 if n in prompts3]
        totais += c
        totais["turnos"] += len(turnos)
        linhas.append(f"| {modelo} | {gravado} | {estilo} | {rep} | {len(turnos)} | {c['voz_do_personagem']} "
                      f"| {c['segunda_pessoa']} | {c['repeticao']} | {c['reescrita']} | {c['conducao']} | {c['longe']} "
                      f"| {c['junto']} | {statistics.mean(extra):.0f} |")
        j4.estado.flags_jogador["historia_concluida"] = True  # (o fecho, como ficaria se a história acabasse aqui)
        fechos.append(f"- {gravado}, {estilo}, rep. {rep}: {j4.epilogo()}")
    linhas += ["", f"Total: {totais['turnos']} turnos; fala do personagem tirada em {totais['voz_do_personagem']}, nome "
                   f"trocado em {totais['segunda_pessoa']}, cópia de longe tirada em {totais['repeticao']}, "
                   f"{totais['reescrita']} reescritas a mais, condução em {totais['conducao']}, alguém viajando junto "
                   f"em {totais['junto']} prompts.", ""]
    nomes = {"voz_do_personagem": "Fala do personagem tirada", "segunda_pessoa": "Nome → você",
             "repeticao": "Cópia de longe tirada"}
    for conserto, titulo in nomes.items():
        if exemplos[conserto]:
            linhas += [f"## {titulo} (exemplos: antes, no v3 → depois, no v4)", ""] + \
                      [f"- {e}" for e in exemplos[conserto]] + [""]
    linhas += ["## Epílogo que o v4 montaria no fim de cada partida", ""] + fechos + [""]
    return "\n".join(linhas)


def main() -> None:
    p = argparse.ArgumentParser(description="Replay do Agente v4 sobre partidas longas gravadas")
    p.add_argument("--pasta", default=str(AQUI / "dados_avaliacao" / "rodada13"))
    p.add_argument("--saida", default=str(AQUI / "dados_avaliacao" / "replay_v4_mestre.md"))
    args = p.parse_args()
    texto = analisar(Path(args.pasta))
    Path(args.saida).write_text(texto + "\n", encoding="utf-8")
    print(texto)
    print(f"\nGravado em {args.saida}")


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()
    main()
