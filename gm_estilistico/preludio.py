"""
Prelúdio — como é o mundo antes de a história começar
=====================================================
Mesa de 10/10/2026: os jogadores pediram "uma história antes do mundo começar, para saber melhor como são os
mundos". O prelúdio é texto fixo, escrito à mão para cada estilo (o modelo local escreve mal frases longas e
inventaria um mundo diferente a cada partida), seguido do cenário sorteado e de quem chega a ele. Aparece
enquanto o modelo escreve a cena de abertura, na janela, na página da mesa, no terminal e no livro em PDF.

O modelo recebe uma linha só do mundo (MUNDO_NO_PROMPT, no prompt do Agente v4), para a narração não
contradizer o que os jogadores acabaram de ler.
"""

from __future__ import annotations

from collections.abc import Iterable

from .estado import Cenario
from .sistemas import CYBERPUNK, FANTASIA, NOMES_SISTEMAS, TERROR

MUNDOS = {
    TERROR: (
        "É uma época de trens a vapor, lampiões a gás e jornais que chegam com um dia de atraso às vilas do "
        "interior. Para quase todos, o mundo é o que parece: missa aos domingos, contas no armazém, histórias de "
        "assombração para assustar as crianças.",
        "Mas quem presta atenção às notícias pequenas — o farol que acendeu sozinho, a vila que deixou de mandar "
        "cartas, o professor que voltou de uma expedição falando uma língua que ninguém conhece — sabe que existe "
        "alguma coisa por baixo das coisas: antiga, indiferente, grande demais para caber numa mente humana. Os "
        "livros que falavam dela foram queimados ou trancados em bibliotecas onde ninguém entra.",
        "Aqui, a coragem não basta. Cada coisa vista do outro lado cobra um preço da sanidade, e há perguntas que, "
        "respondidas, não deixam ninguém voltar a ser quem era.",
    ),
    FANTASIA: (
        "Há mil anos, os reis-feiticeiros governavam o mundo do alto de torres que furavam as nuvens. Caíram numa "
        "única noite, e ninguém sabe dizer se foi pela mão dos deuses ou pela própria ambição.",
        "Do império deles restaram ruínas engolidas pela selva, pelo deserto e pelo mar, e nelas dormem tesouros, "
        "maldições e coisas que não deveriam acordar. Hoje o mundo se divide entre cidades-estado governadas por "
        "tiranos, tribos da fronteira e portos sem lei. A feitiçaria existe, mas é rara, cara e sempre cobra mais "
        "do que promete.",
        "Quem vive da espada, da lábia ou de mãos leves sabe que a fortuna está nas ruínas — e que a maioria dos "
        "que entram nelas não volta para contar.",
    ),
    CYBERPUNK: (
        "A megacidade não dorme e não para de crescer. As torres das corporações furam as nuvens; lá embaixo, entre "
        "viadutos, trilhos elevados e anúncios de néon do tamanho de prédios, vivem milhões de pessoas que nunca "
        "viram o céu limpo. Chove quase todo dia, uma chuva ácida que mancha o concreto.",
        "As corporações mandam em tudo o que importa — água, remédio, segurança, informação — e a polícia é um "
        "serviço particular que só atende quem pode pagar. Implantes são comuns: olhos que enxergam no escuro, "
        "braços de cromo, chips que guardam memórias. Os bons custam uma vida inteira de dívida. No mercado negro "
        "se vende de tudo, inclusive gente.",
        "Ninguém confia em ninguém, todo favor vira dívida, e quem não tem dono na megacidade precisa ser rápido, "
        "esperto ou bem armado.",
    ),
}

# o mundo numa linha, para o prompt do Mestre (Agente v4)
MUNDO_NO_PROMPT = {
    TERROR: ("Mundo: época de trens a vapor e lampiões; por baixo do cotidiano existe algo antigo e indiferente, e "
             "ver o sobrenatural cobra um preço da mente."),
    FANTASIA: ("Mundo: ruínas de um império de reis-feiticeiros caído há mil anos, cidades-estado de tiranos e "
               "portos sem lei; a feitiçaria é rara e cobra caro."),
    CYBERPUNK: ("Mundo: megacidade dominada por corporações, chuva ácida e néon; a polícia é um serviço particular, "
                "implantes são comuns e todo favor vira dívida."),
}


def _quem(ficha) -> str:
    """'Rin Takeda, invasora de redes de aluguel' (o conceito, ou a classe/papel, ou só o nome)."""
    sobre = getattr(ficha, "conceito", "") or getattr(ficha, "nome_da_classe", "")
    return f"{ficha.nome}, {sobre}" if sobre else ficha.nome


def _lista(nomes: list[str]) -> str:
    return nomes[0] if len(nomes) == 1 else "; ".join(nomes[:-1]) + "; e " + nomes[-1]


def preludio(sistema: str, cenario: Cenario | None = None, fichas: Iterable = ()) -> list[str]:
    """
    Os parágrafos do prelúdio: o mundo do estilo, o lugar onde a história começa e quem chega a ele. Sem modelo:
    o mesmo estilo, o mesmo cenário e os mesmos personagens dão sempre o mesmo texto.
    """
    paragrafos = list(MUNDOS.get(sistema, MUNDOS[TERROR]))
    if cenario is not None:
        resumo = cenario.resumo.strip()
        if resumo and resumo[-1] not in ".!?…":
            resumo += "."
        paragrafos.append(f"Onde a história começa: {cenario.local_inicial}. {resumo}".strip())
    fichas = [f for f in fichas if getattr(f, "nome", "")]
    if len(fichas) == 1:
        f = fichas[0]
        texto = f"Quem chega lá é {_quem(f)}."
        if getattr(f, "historia", ""):
            historia = f.historia.strip()
            texto += " " + historia + ("" if historia[-1] in ".!?…" else ".")
        paragrafos.append(texto)
    elif fichas:
        paragrafos.append(f"Quem chega lá: {_lista([_quem(f) for f in fichas])}. Cada um com os seus motivos.")
    return paragrafos


def texto_do_preludio(sistema: str, cenario: Cenario | None = None, fichas: Iterable = ()) -> str:
    """O prelúdio em um texto só (parágrafos separados por linha em branco)."""
    return "\n\n".join(preludio(sistema, cenario, fichas))


def titulo_do_preludio(sistema: str) -> str:
    return f"Prelúdio — {NOMES_SISTEMAS.get(sistema, 'a história')}"
