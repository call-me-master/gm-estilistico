"""
Monta os datasets de fine-tuning (Fase 2) no formato de conversa do jogo
=========================================================================
Cada exemplo vira exatamente a conversa que o jogo manda ao modelo:
  system    = prompt do Mestre do estilo + instrução de formato JSON
  user      = "Estado atual do mundo: ... Ação do jogador: ..."
              (montado pelo próprio EstadoDoMundo.resumo_para_prompt, com
              ficha, cenário, inventário, objetos, turno anterior, teste de
              dados e etapa da Jornada do Herói)
  assistant = o JSON {local_atual, atualizacoes_de_estado, narrativa}

Dois tipos de dado:
  1. JOGO (dados_brutos/<estilo>_*.jsonl): exemplos sintéticos escritos com
     assistência de IA e revisados por regras automáticas abaixo — ensinam o
     estilo DENTRO do formato e das regras do jogo.
  2. TST (só terror, dados_brutos/tst_neutro.jsonl + corpus/estilo.jsonl):
     pares "texto neutro → texto no estilo literário" (Transferência de Estilo
     de Texto; Jin et al., 2022). O lado estilizado é a tradução do conto
     original de Lovecraft (domínio público).

Uso:  python finetuning/montar_dataset.py
Saída: finetuning/dataset_terror.jsonl, finetuning/dataset_fantasia.jsonl
       (+ _val.jsonl com 10% para validação) e um relatório das exclusões.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from gm_estilistico.controle import (  # noqa: E402
    PROMPTS_POR_SISTEMA,
    coerencia_com_dado,
    narra_em_terceira_pessoa,
    narracao_cita_mecanica,
)
from gm_estilistico.estado import Cenario, EstadoDoMundo, palavras_chave  # noqa: E402
from gm_estilistico.geracao import CAMPOS_DE_ESTADO, instrucao_de_formato  # noqa: E402
from gm_estilistico.narrativa import ORDEM_CANONICA, GrafoDaJornada  # noqa: E402
from gm_estilistico.personagem import REGRAS  # noqa: E402
from gm_estilistico.sistemas import CLASSES, FANTASIA, TERROR, Teste, rolar_teste  # noqa: E402

PASTA = Path(__file__).resolve().parent
BRUTOS = PASTA / "dados_brutos"
FRACAO_VALIDACAO = 0.1

PROMPT_TST = (
    "Você é um escritor de terror cósmico. Reescreva o texto do usuário no estilo literário do "
    "gênero (atmosfera opressiva, vocabulário evocativo, ritmo de narrativa de horror), em português "
    "do Brasil, preservando todos os fatos, a ordem dos acontecimentos e a pessoa do narrador."
)


class DadoFixo(random.Random):
    """Rola o valor que faz o teste dar o resultado escrito no exemplo."""

    def __init__(self, valor: int) -> None:
        super().__init__(0)
        self.valor = valor

    def randint(self, a, b):
        return max(a, min(b, self.valor))


def teste_coerente(ficha, atributo: str, sucesso: bool, rng: random.Random) -> dict:
    """Procura uma rolagem com o resultado pedido (o exemplo foi escrito a partir do resultado)."""
    faixa = range(1, 21) if ficha.sistema == FANTASIA else range(1, 101)
    candidatos = [v for v in faixa if rolar_teste(ficha, atributo, DadoFixo(v)).sucesso == sucesso
                  and v not in (1, 20)]
    return rolar_teste(ficha, atributo, DadoFixo(rng.choice(candidatos))).como_dict()


def problemas(ex: dict) -> list[str]:
    r = ex["resposta"]
    narr = r.get("narrativa", "")
    erros = []
    if narracao_cita_mecanica(narr):
        erros.append("narração cita termos de jogo")
    if "o jogador" in narr.lower():
        erros.append("narração chama o personagem de 'o jogador'")
    # (narrações focadas num NPC podem não ter "você": isso é aceito, como no jogo)
    if ex.get("teste") and coerencia_com_dado(narr, ex["teste"]["sucesso"]) is False:
        erros.append("narração contradiz o teste")
    for u in r.get("atualizacoes_de_estado", []):
        if u.get("campo") not in CAMPOS_DE_ESTADO:
            erros.append(f"campo inválido: {u.get('campo')}")
        if ex["estilo"] == FANTASIA and u.get("campo") == "sanidade":
            erros.append("sanidade na fantasia")
        if u.get("campo") == "inventario":
            fontes = " ".join(ex.get("objetos_no_local", []))
            if ex.get("turno_anterior"):
                fontes += " " + ex["turno_anterior"].get("narrativa", "")
            if not (palavras_chave(str(u.get("valor"))) & palavras_chave(fontes)):
                erros.append(f"item criado do nada: {u.get('valor')}")
    return erros


def conversa_de_jogo(ex: dict, i: int) -> dict:
    rng = random.Random(i)
    estilo = ex["estilo"]
    regras = REGRAS[estilo]
    base = regras.aleatorio(rng)
    if estilo == FANTASIA and ex.get("classe") in CLASSES:
        base["classe"], base["atributos"] = ex["classe"], regras.iniciais(ex["classe"])
    base["itens"] = regras.itens[: regras.n_itens]  # a ficha só valida itens da lista; o inventário real vem do exemplo
    ficha = regras.criar(**base)
    c = ex["cenario"]
    estado = EstadoDoMundo(ficha=ficha, inventario_jogador=list(ex.get("inventario", [])),
                           reputacao_social=int(ex.get("reputacao", 0)),
                           cenario=Cenario(c["titulo"], c["local_inicial"], c["resumo"]))
    estado.localizacao_atual = ex["local"]
    for obj in ex.get("objetos_no_local", []):
        estado.registrar_objeto(obj)
    if ex.get("turno_anterior"):
        estado.registrar_turno(ex["turno_anterior"]["acao"], ex["turno_anterior"]["narrativa"])
    contexto = estado.resumo_para_prompt(consulta=ex["acao"])
    jornada = GrafoDaJornada(etapa_atual=ORDEM_CANONICA[rng.randrange(0, 7)], turnos_na_etapa=rng.randrange(0, 4))
    contexto += f"\n{jornada.instrucao_para_mestre()}"
    if ex.get("teste"):
        t = teste_coerente(ficha, ex["teste"]["atributo"], ex["teste"]["sucesso"], rng)
        contexto += f"\n{Teste(**t).instrucao_para_mestre(ex['acao'])}"
    r = ex["resposta"]
    resposta = {"local_atual": r["local_atual"], "atualizacoes_de_estado": r.get("atualizacoes_de_estado", []),
                "narrativa": r["narrativa"]}
    return {"messages": [
        {"role": "system", "content": f"{PROMPTS_POR_SISTEMA[estilo]}\n\n{instrucao_de_formato()}"},
        {"role": "user", "content": f"Estado atual do mundo:\n{contexto}\n\nAção do jogador: {ex['acao']}"},
        {"role": "assistant", "content": json.dumps(resposta, ensure_ascii=False)},
    ], "_tipo": "jogo"}


def pares_tst() -> list[dict]:
    originais = {}
    for linha in (RAIZ / "corpus" / "estilo.jsonl").read_text(encoding="utf-8").splitlines():
        if linha.strip():
            o = json.loads(linha)
            originais[o["_origem"]] = o["text"]
    pares = []
    arq = BRUTOS / "tst_neutro.jsonl"
    if not arq.exists():
        return pares
    for linha in arq.read_text(encoding="utf-8").splitlines():
        if not linha.strip():
            continue
        n = json.loads(linha)
        if n["_origem"] in originais:
            pares.append({"messages": [
                {"role": "system", "content": PROMPT_TST},
                {"role": "user", "content": f"Reescreva no estilo do terror cósmico:\n\n{n['neutro']}"},
                {"role": "assistant", "content": originais[n["_origem"]]},
            ], "_tipo": "tst", "_origem": n["_origem"]})
    return pares


def main() -> None:
    relatorio = []
    for estilo in (TERROR, FANTASIA):
        exemplos, excluidos = [], 0
        for arq in sorted(BRUTOS.glob(f"{estilo}_*.jsonl")):
            for i, linha in enumerate(arq.read_text(encoding="utf-8").splitlines()):
                if not linha.strip():
                    continue
                ex = json.loads(linha)
                erros = problemas(ex)
                if erros:
                    excluidos += 1
                    relatorio.append(f"{arq.name}#{i}: {'; '.join(erros)}")
                    continue
                exemplos.append(conversa_de_jogo(ex, hash((arq.name, i)) % 10_000))
        n_jogo = len(exemplos)
        if estilo == TERROR:
            exemplos += pares_tst()
        random.Random(42).shuffle(exemplos)
        n_val = max(1, int(len(exemplos) * FRACAO_VALIDACAO))
        val, treino = exemplos[:n_val], exemplos[n_val:]
        for nome, dados in ((f"dataset_{estilo}.jsonl", treino), (f"dataset_{estilo}_val.jsonl", val)):
            with (PASTA / nome).open("w", encoding="utf-8") as f:
                for d in dados:
                    f.write(json.dumps(d, ensure_ascii=False) + "\n")
        print(f"{estilo}: {n_jogo} de jogo (+{len(exemplos) - n_jogo} TST), {excluidos} excluídos pelas regras "
              f"→ treino {len(treino)}, validação {len(val)}")
    (PASTA / "relatorio_exclusoes.txt").write_text("\n".join(relatorio) + "\n", encoding="utf-8")
    if relatorio:
        print("exclusões (ver relatorio_exclusoes.txt):\n  " + "\n  ".join(relatorio[:15]))


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
