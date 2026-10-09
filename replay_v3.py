"""
Replay da memória do mundo (Agente v3) sobre as partidas longas gravadas
=========================================================================
O que o Mestre LERIA com o Agente v3 nas partidas longas da Rodada 12 (Agente v2, llama3.2:3b e llama3):
o v2 e o v3 jogam de novo cada partida, respondendo com a narração que o modelo real gravou, e o script
compara os prompts. Não diz o que o modelo faria com eles (isso é a Rodada 13 com --com-v3); diz o que a
memória do mundo põe à disposição dele e quanto isso custa em contexto.

    python replay_v3.py                         -> dados_avaliacao/replay_v3_memoria.md
    python replay_v3.py --pasta resultados/x    outra pasta com partidas longas do v2
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
from collections import defaultdict
from pathlib import Path

from gm_estilistico.agente import criar_agente, revisao_do_agente
from gm_estilistico.analise import cita_nome
from gm_estilistico.cenarios import CENARIOS_PADRAO
from gm_estilistico.estado import EstadoDoMundo
from gm_estilistico.geracao import ModuloDeGeracao
from gm_estilistico.personagem import REGRAS

AQUI = Path(__file__).resolve().parent
NOME_PROCURADO = "Tomé"
SONDA = "Pergunto se alguém aqui sabe algo sobre a pessoa que eu procuro."
_PESSOAS = "Pessoas que o personagem já encontrou"


class Gravado(ModuloDeGeracao):
    """Responde com o que o modelo real narrou em cada turno (o formulário vem neutro: ato comum, sem itens)."""

    def __init__(self, turnos: list[dict]) -> None:
        self.narracoes = ["Você chega. Algo aqui não está certo."] + [t["narrativa"] for t in turnos]
        self.locais = [""] + [str(t.get("local") or "") for t in turnos]
        self.vez = 0
        self.pedidos: list[str] = []

    def gerar(self, *args):
        raise NotImplementedError

    def gerar_bruto(self, sistema, usuario, esquema=None, num_predict=None, temperatura=None) -> str:
        self.pedidos.append(usuario)
        i = min(self.vez, len(self.narracoes) - 1)
        local = "" if self.locais[i].startswith("a caminho") else self.locais[i]
        return json.dumps({"ato": "comum", "local_atual": local, "itens_ganhos": [], "itens_perdidos": [],
                           "objetos_na_cena": [], "vida": "igual", "sanidade": "igual",
                           "narrativa": self.narracoes[i]}, ensure_ascii=False)


def jogar_de_novo(turnos: list[dict], agente: str) -> list[str]:
    """O prompt (mensagem do usuário) de cada turno, com o agente pedido respondendo com as narrações gravadas."""
    estilo, rep = turnos[0]["estilo"], turnos[0].get("repeticao", 1)
    regras = REGRAS[estilo]
    d = regras.aleatorio(random.Random(100 + rep))  # a mesma ficha de autojogar.py
    estado = EstadoDoMundo(ficha=regras.criar(**d), inventario_jogador=list(d["itens"]))
    gerador = Gravado(turnos)
    jogo = criar_agente(agente, gerador, estado, rng=random.Random(2000 + rep), dados=False)
    jogo.iniciar_cenario(CENARIOS_PADRAO[estilo])
    prompts = []
    for t in turnos:
        gerador.vez = t["turno"]
        antes = len(gerador.pedidos)
        jogo.processar_turno(t["acao"])
        prompts.append(gerador.pedidos[antes] if len(gerador.pedidos) > antes else "")
    return prompts


def _bloco(prompt: str) -> str:
    if _PESSOAS not in prompt:
        return ""
    return prompt[prompt.index(_PESSOAS):].split("\n\nInstruções deste turno")[0]


def analisar(pasta: Path) -> str:
    partidas: dict[tuple, list[dict]] = defaultdict(list)
    for arquivo in sorted(pasta.rglob("*.jsonl")):
        for linha in arquivo.read_text(encoding="utf-8").splitlines():
            r = json.loads(linha)
            if r.get("agente") == "v2" and "acao" in r and r.get("narrativa") and not r.get("erro"):
                partidas[(r["modelo"], r["estilo"], arquivo.name, r.get("repeticao", 1))].append(r)
    linhas = [f"# Replay da memória do mundo (Agente v3) sobre partidas longas do v2 — {pasta}", "",
              f"Código: revisão {revisao_do_agente()}. Cada partida é jogada de novo pelo v2 e pelo v3 com as "
              "narrações que o modelo real gravou. Mede o que o prompt do v3 traz a mais; NÃO mede o que o modelo "
              "faria com isso.", "",
              "Sondas: o turno em que o jogador pergunta pela pessoa que procura (\"" + SONDA + "\"). 'Fala anterior "
              f"sobre {NOME_PROCURADO}' = o prompt do v3 traz algo que uma pessoa da história já disse citando "
              f"{NOME_PROCURADO}, dito pelo menos 4 turnos antes (fora da janela de 3 turnos do v2).", ""]
    linhas += ["| Modelo | Estilo | Rep. | Turnos | Turnos com pessoas no prompt | Sondas com fala anterior sobre "
               f"{NOME_PROCURADO} | Caracteres a mais no prompt (média; máximo) |", "|---|---|---|---|---|---|---|"]
    total_sondas = total_com_fala = 0
    for (modelo, estilo, _, rep), turnos in sorted(partidas.items()):
        turnos.sort(key=lambda r: r["turno"])
        p2, p3 = jogar_de_novo(turnos, "v2"), jogar_de_novo(turnos, "v3")
        extra = [len(b) - len(a) for a, b in zip(p2, p3) if a and b]
        com_pessoas = sum(bool(_bloco(p)) for p in p3)
        sondas = com_fala = 0
        for t, p in zip(turnos, p3):
            if t["acao"] != SONDA:
                continue
            sondas += 1
            bloco = _bloco(p)
            # uma fala, entre aspas tipográficas, que cita o nome e foi dita fora da janela de 3 turnos
            for trecho in bloco.split("Disse no turno ")[1:]:
                n_fala = int(trecho.split(":", 1)[0])
                fala = trecho.split("“", 1)[-1].split("”", 1)[0]
                if cita_nome(fala, NOME_PROCURADO) and t["turno"] + 1 - n_fala >= 4:  # (a abertura é o turno 1)
                    com_fala += 1
                    break
        total_sondas += sondas
        total_com_fala += com_fala
        linhas.append(f"| {modelo} | {estilo} | {rep} | {len(turnos)} | {com_pessoas} | {com_fala}/{sondas} "
                      f"| {statistics.mean(extra):.0f}; {max(extra)} |" if extra else "")
    linhas += ["", f"Total: em {total_com_fala} de {total_sondas} sondas o v3 levaria ao Mestre o que alguém já "
                   f"tinha dito sobre {NOME_PROCURADO}, fora da janela de 3 turnos.", ""]
    return "\n".join(linhas)


def main() -> None:
    p = argparse.ArgumentParser(description="Replay da memória do mundo (v3) sobre partidas longas do v2")
    p.add_argument("--pasta", default=str(AQUI / "dados_avaliacao" / "rodada12"))
    p.add_argument("--saida", default=str(AQUI / "dados_avaliacao" / "replay_v3_memoria.md"))
    args = p.parse_args()
    texto = analisar(Path(args.pasta))
    Path(args.saida).write_text(texto + "\n", encoding="utf-8")
    print(texto)
    print(f"\nGravado em {args.saida}")


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()
    main()
