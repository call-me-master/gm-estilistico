"""
Como o estado do jogo é mostrado ao jogador (funções puras, sem Tk)
====================================================================
A interface gráfica e a página da mesa (multijogador) mostram as mesmas coisas: a ficha, as
mudanças de estado de cada turno, a etapa da jornada. O que é texto e decisão de apresentação
fica aqui, para ser igual nas duas e testável sem abrir janela.
"""

from __future__ import annotations

from gm_estilistico.agente import atitude_do_lugar
from gm_estilistico.estado import EstadoDoMundo
from gm_estilistico.narrativa import ORDEM_CANONICA, GrafoDaJornada
from gm_estilistico.sistemas import (
    CYBERPUNK,
    FANTASIA,
    NOMES_CYBERPUNK,
    NOMES_TERROR,
    SIGLAS_FANTASIA,
    Teste,
    implantes,
)

# O que o Agente v2 arrumou no turno sem pedir outra resposta ao modelo (ver gm_estilistico/agente.py).
CONSERTOS = {
    "memoria": "lembrou o que você já tinha dito",
    "reacao": "fez o mundo reagir",
    "local": "atualizou o lugar",
    "item": "pôs no inventário o que você pegou",
    "morte": "encerrou a história do personagem",
    "grupo": "tirou da cena a fala que o Mestre deu ao personagem de outro jogador",
    "voz_do_personagem": "tirou a fala que o Mestre pôs na boca do seu personagem",
    "segunda_pessoa": "trocou o nome do seu personagem por 'você'",
    "repeticao": "tirou frases que repetiam turnos anteriores",
    "inventario": "manteve no inventário o que a ação não gastou",
    "municao": "contou as balas",
}

MENSAGENS_FIM = {
    "morto": "Seu corpo não resiste. A história de {nome} termina aqui.",
    "enlouquecido": "Algo em sua mente se parte de vez. {nome} não volta a ser quem era.",
    "concluida": "E assim termina a jornada de {nome}. Fim.",
}
# numa mesa (multijogador), a história só acaba quando chega ao fim ou quando não resta ninguém
MENSAGENS_FIM_DA_MESA = {
    "concluida": "E assim termina a jornada do grupo. Fim.",
    "todos": "Não resta ninguém do grupo para seguir adiante. A história termina aqui.",
}


def atitude_curta(reputacao: int) -> str:
    """Como as pessoas veem o personagem, em poucas palavras ('comentado', 'malvisto'...)."""
    texto = atitude_do_lugar(reputacao).split(":")[0]
    return "um forasteiro qualquer" if texto.startswith("um forasteiro") else texto


def dados_da_ficha(estado: EstadoDoMundo, grupo: list[dict] | None = None, titulo_do_grupo: str = "GRUPO") -> dict:
    """
    A ficha no formato que desenhos.desenhar_ficha() espera. `grupo`: os outros personagens da mesa
    (multijogador), mostrados antes dos companheiros recrutados.
    """
    f = estado.ficha
    if f.sistema == FANTASIA:
        formato = "grade"
        atributos = [(SIGLAS_FANTASIA[a], f.atributos[a]) for a in SIGLAS_FANTASIA if a in f.atributos]
    elif f.sistema == CYBERPUNK:
        formato = "barras"
        atributos = [(NOMES_CYBERPUNK[a], f.atributos[a]) for a in NOMES_CYBERPUNK if a in f.atributos]
    else:
        formato = "pontos"
        atributos = [(NOMES_TERROR[a], getattr(f, a)) for a in NOMES_TERROR]
    crew = list(grupo or []) + [
        dict(nome=c.nome, classe=c.nome_da_classe or c.papel, vida=c.vida, vida_max=c.vida_max,
             sanidade=c.sanidade, sanidade_max=c.sanidade_max, atributos=c.linha_de_atributos())
        for c in estado.crew]
    return dict(
        nome=f.nome, conceito=f.conceito, classe=f.nome_da_classe, sistema=f.sistema,
        vida=f.vida, vida_max=f.vida_max, sanidade=f.sanidade, sanidade_max=f.sanidade_max if f.tem_sanidade else 0,
        formato=formato, atributos=atributos, reputacao=estado.reputacao_social,
        atitude=atitude_curta(estado.reputacao_social), julgado=bool(estado.flags_jogador.get("julgado")),
        local=estado.localizacao_atual, inventario=list(estado.inventario_jogador), crew=crew,
        titulo_do_grupo=titulo_do_grupo, implantes=[nome for nome, _ in implantes(f.sistema, f.classe)],
    )


def situacao_da_jornada(jornada: GrafoDaJornada) -> tuple[int, int, str, bool]:
    """(índice da etapa atual, total de etapas, nome da etapa, a história terminou?)"""
    return (ORDEM_CANONICA.index(jornada.etapa_atual), len(ORDEM_CANONICA), jornada.etapa_atual.value,
            jornada.jornada_concluida())


def descrever_mudanca(u: dict) -> tuple[str, str]:
    """
    (texto curto, tom) de uma mudança de estado aplicada no turno. tom: "bom", "ruim", "marco" (a história
    andou) ou "neutro". É o que aparece no registro do jogo no lugar de 'reputacao_social -> -10'.
    """
    campo, valor = u.get("campo"), u.get("valor")
    numero = valor if isinstance(valor, (int, float)) and not isinstance(valor, bool) else None
    if campo == "reputacao_social" and numero is not None:
        return f"Reputação {numero:+d}", "ruim" if numero < 0 else "bom"
    if campo in ("vida", "sanidade") and numero is not None:
        return f"{'Vida' if campo == 'vida' else 'Sanidade'} {numero:+d}", "ruim" if numero < 0 else "bom"
    if campo == "inventario":
        return f"Ganhou: {valor}", "bom"
    if campo == "inventario_remover":
        return f"Perdeu: {valor}", "neutro"
    if campo == "objeto_no_local":
        return f"Na cena: {valor}", "neutro"
    if campo == "localizacao":
        return f"Local: {valor}", "neutro"
    if campo == "jornada_avanca":
        return f"Etapa concluída: {valor}", "marco"
    if campo == "morte":
        return "Morte do personagem", "ruim"
    if campo == "recrutar":
        return f"Entrou no grupo: {str(valor).split(' — ')[0].split(',')[0]}", "bom"
    if campo == "companheiro_vida":
        nome, _, delta = str(valor).rpartition(":")
        return f"{nome}: Vida {delta}", "ruim" if delta.strip().startswith("-") else "bom"
    if campo == "companheiro_sai":
        return f"Deixou o grupo: {valor}", "neutro"
    if campo == "municao":  # (Agente v4) o item com a contagem nova: "pistola (4 balas)"
        return f"Munição: {valor}", "neutro"
    if campo == "personagem_vida":  # (Mesa) o personagem de outro jogador ferido: "Rin Takeda: -2"
        nome, _, delta = str(valor).rpartition(":")
        return f"{nome}: Vida {delta.strip()}", "ruim" if delta.strip().startswith("-") else "bom"
    return f"{campo}: {valor}", "neutro"


def mudancas_do_turno(aplicadas: list[dict], com_motivos: bool = True) -> list[tuple[str, str, str]]:
    """[(texto, tom, motivo)] das mudanças do turno, na ordem em que a regra as aplicou."""
    saida = []
    for u in aplicadas:
        texto, tom = descrever_mudanca(u)
        saida.append((texto, tom, str(u.get("motivo") or "") if com_motivos else ""))
    return saida


def dado_para_mostrar(teste: dict) -> dict:
    """Um teste de dados com a frase pronta (a página da mesa não conhece as regras)."""
    return {"descricao": Teste(**teste).descricao(), "tipo": teste.get("tipo", ""), "sucesso": bool(teste.get("sucesso")),
            "grau": teste.get("grau", ""), "dado": teste.get("dado", ""), "rolagem": teste.get("rolagem")}


def linhas_do_sistema(turno) -> list[str]:
    """O que a camada de regras fez neste turno além de mudar o estado (reescrita, consertos)."""
    linhas = []
    if getattr(turno, "regenerado", False):
        linhas.append("a 1ª resposta violou uma regra do mundo e o modelo reescreveu o turno")
    consertos = [CONSERTOS[c] for c in getattr(turno, "consertos", []) if c in CONSERTOS]
    if consertos:
        linhas.append("a regra completou a cena: " + "; ".join(consertos))
    memoria = (getattr(turno, "julgamento", None) or {}).get("memoria") or {}
    if memoria.get("pessoas"):  # (Agente v3) quem a memória do mundo lembrou ao Mestre neste turno
        linhas.append("a memória lembrou ao Mestre: " + ", ".join(memoria["pessoas"]))
    if memoria.get("longe"):  # (Agente v4) quem ficou em outro lugar
        linhas.append("fora desta cena: " + ", ".join(memoria["longe"]))
    if (getattr(turno, "julgamento", None) or {}).get("conducao"):  # (Agente v4)
        linhas.append("a ação se repetiu: o Mestre foi instruído a fazer algo acontecer")
    return linhas
