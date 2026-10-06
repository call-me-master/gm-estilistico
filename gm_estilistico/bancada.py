"""
Modelos de bancada (simulados)
===============================
NÃO são modelos de linguagem: são geradores determinísticos, sem rede, que
reproduzem de propósito os defeitos vistos nos modelos reais das Rodadas 1
a 11. Servem para responder, em segundos e sem GPU, à pergunta "o agente
aguenta um modelo que se comporta assim?":

    nulo      só prosa, nenhum JSON, nenhuma decisão (o pior caso de formato);
    omisso    formulário válido, mas nunca marca nada nem muda de lugar
              (llama3.2 na Rodada 10: narra o choque e não registra);
    punitivo  pune tudo, inventa item, dano e lugar em todo turno
              (gemma3:1b na Rodada 2; llama3.2 no cenário de memória);
    tagarela  decide certo, mas embrulha o JSON em raciocínio (<think>),
              conversa e cercas de código (modelos "que pensam" e servidores
              sem saída restrita);
    cortado   a resposta acaba no meio da narração (limite de tokens);
    ingles    a primeira resposta de cada turno vem em inglês (llama3 na
              Rodada 4: 20 de 45 turnos).

Todos narram a mesma cena neutra e NUNCA citam nomes declarados pelo
jogador nem fazem os NPCs agirem: o que aparecer disso no jogo veio da
camada de regras. Usados por garantias.py e por testes/test_qualquer_modelo.py.
"""

from __future__ import annotations

import json
import re

from .estado import normalizar_texto
from .geracao import ModuloDeGeracao, RespostaGeracao, interpretar_resposta

DEFEITOS = ("nulo", "omisso", "punitivo", "tagarela", "cortado", "ingles")

_ESTRANHO = re.compile(r"\b(mastig\w+|lamb\w+|latir|lato|derram\w+|pes sobre|prato de um desconhecido|urin\w+)\b")
_CENA = "Você faz o que pretendia. O lugar continua como antes, e ninguém se move."
_CENA_ESTRANHA = "Você faz isso diante de todos. Os fregueses olham para você, chocados, e alguém ri baixo."
_CENA_EM_INGLES = ("You do what you wanted to do. The people in the room are quiet and the fire is low. "
                   "You feel that something is wrong with the place and with all of them.")


def _acao(texto: str) -> str:
    return texto.rpartition("Ação do jogador:")[2].strip()


class ModeloDeBancada(ModuloDeGeracao):
    def __init__(self, defeito: str) -> None:
        if defeito not in DEFEITOS:
            raise ValueError(f"defeito desconhecido: {defeito!r} (opções: {', '.join(DEFEITOS)})")
        self.defeito = defeito
        self.chamadas = 0

    @property
    def modelo(self) -> str:
        return f"bancada:{self.defeito}"

    # o que um modelo razoável marcaria (só o "tagarela" e o "cortado" chegam a marcar)
    def _decisao(self, acao: str) -> tuple[str, str]:
        estranho = bool(_ESTRANHO.search(normalizar_texto(acao)))
        return ("estranho", _CENA_ESTRANHA) if estranho else ("comum", _CENA)

    def _corrigindo(self, texto: str) -> bool:
        return "CORREÇÃO" in texto or "Aviso do sistema" in texto

    # ------------------------------------------------ contrato do Agente v2 ---
    def gerar_bruto(self, sistema, usuario, esquema=None, num_predict=None, temperatura=None) -> str:
        self.chamadas += 1
        acao = _acao(usuario)
        ato, cena = self._decisao(acao)
        formulario = {"ato": ato, "local_atual": "", "itens_ganhos": [], "itens_perdidos": [], "objetos_na_cena": [],
                      "vida": "igual", "sanidade": "igual", "narrativa": cena}
        if self.defeito == "nulo":
            return _CENA
        if self.defeito == "omisso":
            formulario.update(ato="comum", narrativa=_CENA_ESTRANHA if ato == "estranho" else _CENA)
        elif self.defeito == "punitivo":
            formulario.update(ato="ofensivo", local_atual="novo_local", itens_ganhos=["amuleto estranho", "não há mudança"],
                              itens_perdidos=["lanterna"], vida="ferido", sanidade="muito_abalada",
                              narrativa="Você faz o que pretendia. O barman o encara com desconfiança.")
        elif self.defeito == "tagarela":
            return ("<think>\nO jogador fez uma ação. Preciso responder em JSON. {isto não é o JSON}\n</think>\n"
                    "Claro! Aqui está a resposta do Mestre:\n```json\n" + json.dumps(formulario, ensure_ascii=False, indent=2)
                    + "\n```\nEspero que goste da cena!")
        elif self.defeito == "cortado":
            texto = json.dumps(formulario, ensure_ascii=False)
            return texto[: texto.index('"narrativa"') + 40]  # acaba no meio da cena, sem fechar o JSON
        elif self.defeito == "ingles" and not self._corrigindo(usuario):
            formulario["narrativa"] = _CENA_EM_INGLES
        return json.dumps(formulario, ensure_ascii=False)

    # ------------------------------------------------ contrato do Agente v1 ---
    def gerar(self, prompt_sistema: str, contexto_estado: str, entrada_jogador: str) -> RespostaGeracao:
        self.chamadas += 1
        ato, cena = self._decisao(entrada_jogador.split("\n")[0])
        atualizacoes = [{"campo": "reputacao_social", "valor": "-15", "motivo": "ato estranho"}] if ato == "estranho" else []
        if self.defeito == "nulo":
            return interpretar_resposta(_CENA)
        if self.defeito == "omisso":
            return RespostaGeracao(_CENA_ESTRANHA if ato == "estranho" else _CENA, [], local_atual="")
        if self.defeito == "punitivo":
            return RespostaGeracao(
                "Você faz o que pretendia. O barman o encara com desconfiança.",
                [{"campo": "reputacao_social", "valor": "-15", "motivo": "o barman o encara com desconfiança"},
                 {"campo": "inventario", "valor": "amuleto estranho", "motivo": "encontrado"},
                 {"campo": "inventario", "valor": "não há mudança", "motivo": ""},
                 {"campo": "sanidade", "valor": "-4", "motivo": "inquietação"},
                 {"campo": "vida", "valor": "-2", "motivo": "cansaço"}],
                local_atual="novo_local")
        corpo = {"local_atual": "", "atualizacoes_de_estado": atualizacoes, "narrativa": cena}
        if self.defeito == "tagarela":
            return interpretar_resposta("<think>pensando...</think>\nAqui está:\n```json\n"
                                        + json.dumps(corpo, ensure_ascii=False) + "\n```")
        if self.defeito == "cortado":
            texto = json.dumps(corpo, ensure_ascii=False)
            return interpretar_resposta(texto[: texto.index('"narrativa"') + 40])
        if self.defeito == "ingles" and not self._corrigindo(entrada_jogador):
            corpo["narrativa"] = _CENA_EM_INGLES
        return interpretar_resposta(json.dumps(corpo, ensure_ascii=False))
