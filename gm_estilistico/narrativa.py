"""
Módulo de Estrutura (Narratologia Computacional)
=================================================
Implementa uma máquina de estados simples baseada nos arquétipos da
Jornada do Herói (Campbell), conforme discutido na Seção 2.5 com base
em Kabashkin, Zervina e Misnevs (2025): a IA não "entende" uma
história, apenas prevê o próximo token — por isso a progressão de
início, meio e fim precisa ser garantida por uma estrutura externa,
não deixada a cargo do LLM.

O grafo abaixo é a implementação concreta do "Relatório Geral" descrito
no referencial teórico: um resumo de quais etapas da jornada o jogador
já completou.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class EtapaJornada(str, Enum):
    MUNDO_COMUM = "Mundo Comum"
    CHAMADO_AVENTURA = "Chamado à Aventura"
    RECUSA_CHAMADO = "Recusa do Chamado"
    ENCONTRO_MENTOR = "Encontro com o Mentor"
    TRAVESSIA_LIMIAR = "Travessia do Primeiro Limiar"
    PROVACOES = "Provações, Aliados e Inimigos"
    PROVACAO_SUPREMA = "Provação Suprema"
    RECOMPENSA = "Recompensa"
    CAMINHO_DE_VOLTA = "Caminho de Volta"
    RETORNO_TRANSFORMADO = "Retorno Transformado"


# Ordem canônica simplificada (Campbell, na leitura de Vogler).
ORDEM_CANONICA: tuple[EtapaJornada, ...] = tuple(EtapaJornada)

# O que precisa ACONTECER na história para cada etapa ser concluída. O Mestre
# recebe o objetivo da etapa atual; quando ele acontece, propõe "jornada_avanca"
# e o controle valida (no máximo uma etapa por turno, mínimo de turnos por etapa).
OBJETIVOS: dict[EtapaJornada, str] = {
    EtapaJornada.MUNDO_COMUM: "apresentar o personagem e o lugar, com um primeiro sinal de que algo está errado",
    EtapaJornada.CHAMADO_AVENTURA: "um acontecimento, pedido ou descoberta chama o personagem para um mistério ou missão",
    EtapaJornada.RECUSA_CHAMADO: "o personagem hesita, ou o perigo e o custo da missão ficam claros",
    EtapaJornada.ENCONTRO_MENTOR: "alguém ou algo (um NPC, um livro, um aliado) dá conselho, ajuda ou um item importante",
    EtapaJornada.TRAVESSIA_LIMIAR: "o personagem deixa o lugar seguro e entra no território desconhecido",
    EtapaJornada.PROVACOES: "desafios, aliados e inimigos aparecem no caminho",
    EtapaJornada.PROVACAO_SUPREMA: "o confronto com o maior perigo ou com a verdade central da história",
    EtapaJornada.RECOMPENSA: "o personagem obtém o que buscava (um objeto, um conhecimento, um resgate)",
    EtapaJornada.CAMINHO_DE_VOLTA: "a fuga ou o retorno, com uma última ameaça",
    EtapaJornada.RETORNO_TRANSFORMADO: "o desfecho: o personagem volta transformado e a história se encerra",
}
# Objetivos que mudam com o estilo (só o Agente v2 usa; o que não está aqui vale o objetivo geral).
# Terror: na Rodada 12 completa, em 4 partidas de 40 turnos a narração nomeou uma criatura, um cadáver ou uma
# aparição 2 vezes. O prompt pede que o horror "cresça aos poucos, por sinais, antes de se mostrar", e ninguém
# dizia QUANDO ele se mostra. Quem diz é a Estrutura: na metade da história ele se deixa ver, no auge aparece.
OBJETIVOS_DO_ESTILO: dict[str, dict[EtapaJornada, str]] = {
    "terror": {
        EtapaJornada.PROVACOES: "desafios, aliados e inimigos aparecem no caminho, e algo que não deveria "
                                "existir se deixa ver por um instante",
        EtapaJornada.PROVACAO_SUPREMA: "o horror se mostra por inteiro: o personagem fica frente a frente com a "
                                       "criatura ou a força que está por trás de tudo (descreva o que ele vê) e "
                                       "com a verdade central da história",
    },
    # Cyberpunk (entrou depois das Rodadas 12 e 13; não medido com modelo real)
    "cyberpunk": {
        EtapaJornada.CHAMADO_AVENTURA: "um contato, uma mensagem ou um contrato chama o personagem para um serviço "
                                       "ou um mistério",
        EtapaJornada.ENCONTRO_MENTOR: "alguém ou algo (um contato, um veterano das ruas, uma inteligência "
                                      "artificial, um arquivo) dá uma pista, um acesso ou um equipamento importante",
        EtapaJornada.PROVACAO_SUPREMA: "o confronto com quem está por trás de tudo (uma corporação, uma "
                                       "inteligência artificial, um traidor) ou com a verdade central da história",
        EtapaJornada.RECOMPENSA: "o personagem obtém o que buscava (um arquivo, um pagamento, uma prova, um resgate)",
    },
}


# Etapas em que a Estrutura PEDE que o horror apareça. Só nelas a regra cobra Sanidade pelo que a cena mostra
# sem o modelo marcar nada: fora delas, um replay sobre as Rodadas 1 a 11 achou "criatura" em comparações
# ("cintilante como o olho de uma criatura sombria") e em enfeites ("imagens de deuses e criaturas").
ETAPAS_DE_HORROR: dict[str, frozenset[EtapaJornada]] = {
    "terror": frozenset({EtapaJornada.PROVACOES, EtapaJornada.PROVACAO_SUPREMA}),
}


def etapa_de_horror(etapa: EtapaJornada, estilo: str = "") -> bool:
    return etapa in ETAPAS_DE_HORROR.get(estilo, frozenset())


def objetivo_da_etapa(etapa: EtapaJornada, estilo: str = "") -> str:
    return OBJETIVOS_DO_ESTILO.get(estilo, {}).get(etapa) or OBJETIVOS[etapa]


MIN_TURNOS_POR_ETAPA = 2  # uma etapa não pode ser "pulada" no mesmo turno em que começou
# Partida longa de 01/10/2026 (llama3, 2 × 32 turnos): com a instrução de conduzir só depois de 6
# turnos e o avanço dependendo do modelo, a história fez 1 avanço em 32 turnos nas duas partidas.
# O ritmo passa a ser da camada simbólica: cada etapa tem um orçamento de turnos.
TURNOS_ATE_CONDUZIR = 2  # depois disso, o Mestre é instruído a conduzir a trama para o objetivo
TURNOS_MAX_POR_ETAPA = 4  # no último turno do orçamento, o controle conclui a etapa por conta própria


@dataclass
class GrafoDaJornada:
    """Rastreia em que ponto da jornada o jogador está e o que já concluiu."""

    etapas_concluidas: list[EtapaJornada] = field(default_factory=list)
    etapa_atual: EtapaJornada = EtapaJornada.MUNDO_COMUM
    turnos_na_etapa: int = 0

    # ---------- persistência (o estado da jornada vai junto com a partida salva) ----------
    def como_dict(self) -> dict:
        return {"atual": self.etapa_atual.value, "concluidas": [e.value for e in self.etapas_concluidas],
                "turnos_na_etapa": self.turnos_na_etapa}

    @classmethod
    def de_dict(cls, dados: dict | None) -> "GrafoDaJornada":
        if not dados:
            return cls()
        por_valor = {e.value: e for e in EtapaJornada}
        return cls([por_valor[v] for v in dados.get("concluidas", []) if v in por_valor],
                   por_valor.get(dados.get("atual"), EtapaJornada.MUNDO_COMUM), int(dados.get("turnos_na_etapa", 0)))

    def instrucao_para_mestre(self) -> str:
        """Linha que entra no prompt: em que ponto da história estamos e o que deve acontecer."""
        n = ORDEM_CANONICA.index(self.etapa_atual) + 1
        texto = (f"Jornada do Herói — etapa {n}/{len(ORDEM_CANONICA)}: {self.etapa_atual.value}. "
                 f"Objetivo desta etapa: {OBJETIVOS[self.etapa_atual]}. Quando isso acontecer na história, "
                 "inclua 'jornada_avanca' com o motivo.")
        if self.etapa_atual == ORDEM_CANONICA[-1]:
            texto += " Esta é a última etapa: ao narrar o desfecho, inclua 'jornada_avanca' para encerrar a história."
        if self.esgotou():
            texto += (" Este é o ÚLTIMO turno desta etapa: faça o objetivo acontecer AGORA, nesta narração, "
                      "por meio de NPCs ou acontecimentos, e mude a cena.")
        elif self.turnos_na_etapa >= TURNOS_ATE_CONDUZIR:
            texto += (" A história está parada nesta etapa: conduza a cena, por meio de NPCs ou acontecimentos, "
                      "para que o objetivo aconteça agora.")
        return texto

    def esgotou(self) -> bool:
        """O turno atual é o último do orçamento da etapa (o controle avança sozinho ao fim dele)."""
        return self.turnos_na_etapa + 1 >= TURNOS_MAX_POR_ETAPA and not self.jornada_concluida()

    def pode_avancar(self) -> bool:
        """Chamado durante um turno: conta o turno atual (turnos_na_etapa só sobe no fim dele)."""
        return self.turnos_na_etapa + 1 >= MIN_TURNOS_POR_ETAPA and not self.jornada_concluida()

    def concluir_etapa_atual(self) -> EtapaJornada | None:
        """Marca a etapa atual como concluída e avança para a próxima.

        Retorna a nova etapa atual, ou None se a jornada já chegou ao fim
        (condição de término consultada pelo Módulo de Controle).
        """
        if self.etapa_atual not in self.etapas_concluidas:
            self.etapas_concluidas.append(self.etapa_atual)
        idx = ORDEM_CANONICA.index(self.etapa_atual)
        if idx + 1 < len(ORDEM_CANONICA):
            self.etapa_atual = ORDEM_CANONICA[idx + 1]
            self.turnos_na_etapa = 0
            return self.etapa_atual
        return None  # já estava na última etapa: jornada permanece concluída

    def jornada_concluida(self) -> bool:
        return (
            self.etapa_atual == ORDEM_CANONICA[-1]
            and self.etapa_atual in self.etapas_concluidas
        )

    def relatorio_geral(self) -> str:
        """O "Relatório Geral" descrito na Seção 2.5 do referencial teórico."""
        linhas = [f"Etapa atual: {self.etapa_atual.value}", "Etapas concluídas:"]
        linhas += [f"  - {e.value}" for e in self.etapas_concluidas] or ["  (nenhuma ainda)"]
        return "\n".join(linhas)
