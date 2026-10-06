"""
Cenários de abertura
=====================
O jogador principal escolhe o cenário entre 3 opções geradas pelo LLM
e pode pedir novas opções ("rolar de novo") até 2 vezes.

Por que sortear os tipos de lugar antes de chamar o LLM: pedindo só
"um cenário de terror cósmico", os modelos voltam quase sempre à mesma
imagem (taverna, vila de pescadores — o "Innsmouth" de Lovecraft, que
domina o gênero). O sistema sorteia 3 tipos de lugar distintos e o LLM
só cria o cenário de cada um: a variedade é garantida pela parte
simbólica, a criatividade fica com o modelo.

Se o LLM falhar (fora do ar, JSON inválido, campos vazios), as opções
que faltarem vêm de uma reserva escrita à mão — o jogo nunca trava na
escolha.

Multijogador (futuro): as opções e as rolagens pertencem à sessão, e só
`escolher()` define o cenário — basta que apenas o jogador principal
possa chamá-lo, enquanto os demais só visualizam as opções.
"""

from __future__ import annotations

import random

from .estado import Cenario
from .geracao import ErroDeBackend, ModuloDeGeracao
from .sistemas import CYBERPUNK, FANTASIA, TERROR

# Cenário fixo usado pela linha de comando e pela avaliação (avaliar.py),
# para manter os resultados comparáveis entre rodadas.
CENARIO_PADRAO = Cenario(
    titulo="A Taverna do Porto",
    local_inicial="taverna",
    resumo="Uma taverna decadente à beira de uma vila de pescadores, à noite.",
)

N_OPCOES = 3
REROLAGENS = 2

TIPOS_DE_LUGAR = [
    "mosteiro", "igreja", "escola", "farol", "hospital", "mina", "estação de trem",
    "observatório", "biblioteca", "fazenda", "navio", "universidade", "cemitério",
    "fábrica", "hotel", "circo", "sanatório", "museu", "orfanato", "ilha", "floresta",
    "cidade submersa", "casa de campo", "expedição polar",
]

RESERVA: dict[str, Cenario] = {
    "mosteiro": Cenario("O Mosteiro das Brumas", "claustro do mosteiro",
                        "Um mosteiro isolado nas montanhas, onde os monges deixaram de rezar em voz alta."),
    "igreja": Cenario("Os Sinos de Santa Luzia", "nave da igreja",
                      "Uma igreja de vila cujos sinos tocam sozinhos à meia-noite desde o último eclipse."),
    "escola": Cenario("A Última Turma", "sala de aula abandonada",
                      "Um internato fechado há décadas; no quadro-negro, uma equação nova aparece toda manhã."),
    "farol": Cenario("A Luz que Não Apaga", "base do farol",
                     "Um farol desativado numa ilha rochosa voltou a acender, virado para o continente."),
    "hospital": Cenario("Ala Leste", "corredor da ala leste",
                        "Um hospital de 1920 em que os pacientes da ala leste sonham o mesmo sonho."),
    "mina": Cenario("O Veio Negro", "boca da mina",
                    "Uma mina de carvão reaberta depois que os mineiros ouviram cânticos vindos da rocha."),
    "estação de trem": Cenario("O Trem das 3h17", "plataforma da estação",
                               "Uma estação rural onde um trem que não consta em nenhum horário para toda noite."),
    "observatório": Cenario("Paralaxe", "cúpula do observatório",
                            "Um observatório no alto da serra registrou uma estrela que não deveria existir."),
}

ESQUEMA_OPCOES = {
    "type": "object",
    "properties": {
        "cenarios": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "titulo": {"type": "string"},
                    "local_inicial": {"type": "string"},
                    "resumo": {"type": "string"},
                },
                "required": ["titulo", "local_inicial", "resumo"],
            },
        }
    },
    "required": ["cenarios"],
}

PROMPT_SISTEMA_CENARIOS = (
    "Você cria cenários de abertura para um RPG de terror cósmico e gótico. "
    "Escreva em português do Brasil. Responda somente em JSON."
)


# ------------------------------------------------- Espada e Feitiçaria ---
CENARIO_PADRAO_FANTASIA = Cenario(
    titulo="O Portão da Cidade Afogada",
    local_inicial="portão em ruínas",
    resumo="Ao entardecer, a maré baixa revela o portão de uma cidade que o mar engoliu há mil anos.",
)

TIPOS_DE_LUGAR_FANTASIA = [
    "templo em ruínas", "masmorra", "cidade-estado", "deserto", "pântano", "castelo", "porto pirata",
    "torre de feiticeiro", "selva", "montanhas geladas", "arena de gladiadores", "tumba de um rei",
    "acampamento mercenário", "oásis", "navio pirata", "mercado noturno", "fortaleza na fronteira",
    "floresta antiga", "minas abandonadas", "palácio de um tirano",
]

RESERVA_FANTASIA: dict[str, Cenario] = {
    "templo em ruínas": Cenario("O Deus de Bronze", "escadaria do templo",
                                "Um templo na selva onde a estátua de bronze do deus muda de posição a cada lua."),
    "masmorra": Cenario("As Celas Sem Fundo", "cela inferior",
                        "Você acorda acorrentado no nível mais baixo das masmorras de um rei que o quer morto."),
    "deserto": Cenario("Areias de Sal", "caravana parada",
                       "Uma caravana perdida no deserto encontra uma cidade que não está em nenhum mapa."),
    "porto pirata": Cenario("A Baía dos Enforcados", "cais dos piratas",
                            "Um porto sem lei onde o capitão mais temido oferece ouro por um mapa roubado."),
    "torre de feiticeiro": Cenario("A Torre Que Respira", "pé da torre",
                                   "Uma torre negra no meio do pântano, cujas pedras sobem e descem como um peito."),
    "arena de gladiadores": Cenario("Sangue na Areia", "portão da arena",
                                    "Comprado como gladiador, você tem uma noite antes da luta que ninguém sobreviveu."),
    "tumba de um rei": Cenario("A Coroa do Rei Morto", "entrada da tumba",
                               "Saqueadores abriram a tumba de um rei guerreiro; nenhum deles voltou à superfície."),
    "fortaleza na fronteira": Cenario("O Último Posto", "muralha da fortaleza",
                                      "Uma fortaleza na fronteira das terras bárbaras, cercada há nove dias."),
}

PROMPT_SISTEMA_CENARIOS_FANTASIA = (
    "Você cria cenários de abertura para um RPG de espada e feitiçaria (fantasia de aventura, "
    "com combate, ruínas, feiticeiros e tesouros). Escreva em português do Brasil. Responda somente em JSON."
)

# ------------------------------------------------------------ Cyberpunk ---
CENARIO_PADRAO_CYBERPUNK = Cenario(
    titulo="O Último Sinal",
    local_inicial="bar Último Sinal",
    resumo="Um bar apertado sob os trilhos do metrô elevado, numa noite de chuva; aqui todo mundo deve algo a alguém.",
)

TIPOS_DE_LUGAR_CYBERPUNK = [
    "arranha-céu de corporação", "mercado negro", "boate", "clínica clandestina", "favela vertical",
    "estação de metrô desativada", "laboratório de biotecnologia", "porto de cargas", "central de servidores",
    "ferro-velho de androides", "bairro alagado", "arena de lutas ilegais", "hotel-cápsula", "rodovia elevada",
    "usina desativada", "cassino flutuante", "delegacia privatizada", "estúdio de realidade virtual",
    "feira de implantes", "cobertura de luxo",
]

RESERVA_CYBERPUNK: dict[str, Cenario] = {
    "arranha-céu de corporação": Cenario("Andar 77", "saguão da torre",
                                         "A torre de uma corporação à meia-noite: o elevador para o andar 77 não aparece em nenhuma planta."),
    "mercado negro": Cenario("A Feira Sem Nome", "entrada do mercado",
                             "Um mercado sob o viaduto onde se vende de tudo; desde ontem, alguém vende as memórias de um morto."),
    "boate": Cenario("Luz Fria", "pista da boate",
                     "Uma boate de néon onde a dona paga bem a quem achar a cantora que sumiu no meio do show."),
    "clínica clandestina": Cenario("Sem Receita", "sala de espera da clínica",
                                   "Uma clínica de implantes num porão; os pacientes da última semana acordaram sabendo a mesma senha."),
    "estação de metrô desativada": Cenario("Linha Morta", "plataforma abandonada",
                                           "Uma estação fechada há vinte anos em que um trem sem maquinista para toda madrugada."),
    "porto de cargas": Cenario("Contêiner 4471", "cais de cargas",
                               "No porto automatizado, um contêiner sem dono emite um sinal de socorro que só você captou."),
    "central de servidores": Cenario("Zona Fria", "corredor dos servidores",
                                     "Uma central de dados enterrada sob a cidade, onde uma máquina desligada continua respondendo."),
    "ferro-velho de androides": Cenario("Peças Usadas", "portão do ferro-velho",
                                        "Um ferro-velho de androides na periferia; um deles pede ajuda com a voz de alguém que você conhece."),
}

PROMPT_SISTEMA_CENARIOS_CYBERPUNK = (
    "Você cria cenários de abertura para um RPG cyberpunk (megacidade futurista, corporações, hackers, "
    "implantes cibernéticos, crime e néon). Escreva em português do Brasil. Responda somente em JSON."
)

# dados de cenário de cada estilo: (tipos de lugar, reserva, prompt do sistema)
DADOS_DE_CENARIO = {
    TERROR: (TIPOS_DE_LUGAR, RESERVA, PROMPT_SISTEMA_CENARIOS),
    FANTASIA: (TIPOS_DE_LUGAR_FANTASIA, RESERVA_FANTASIA, PROMPT_SISTEMA_CENARIOS_FANTASIA),
    CYBERPUNK: (TIPOS_DE_LUGAR_CYBERPUNK, RESERVA_CYBERPUNK, PROMPT_SISTEMA_CENARIOS_CYBERPUNK),
}
CENARIOS_PADRAO = {TERROR: CENARIO_PADRAO, FANTASIA: CENARIO_PADRAO_FANTASIA, CYBERPUNK: CENARIO_PADRAO_CYBERPUNK}
# o lugar-comum de cada gênero, que o pedido de cenários manda evitar
CLICHE_PADRAO = "Nada de tavernas nem vilas de pescadores."
CLICHES = {CYBERPUNK: "Nada de becos genéricos nem de bares sem nome."}


def _limpar(texto: object, limite: int) -> str:
    t = " ".join(str(texto or "").split())
    return t if len(t) <= limite else t[:limite].rsplit(" ", 1)[0] + "…"


class EscolhaDeCenario:
    """Gera as opções, controla as rolagens e registra a escolha do jogador principal."""

    def __init__(
        self, gerador: ModuloDeGeracao, rng: random.Random | None = None, historia_personagem: str = "",
        sistema: str = TERROR,
    ) -> None:
        self.gerador = gerador
        self.tipos, self.reserva, self.prompt_sistema = DADOS_DE_CENARIO.get(sistema, DADOS_DE_CENARIO[TERROR])
        self.cliche = CLICHES.get(sistema, CLICHE_PADRAO)
        self.historia_personagem = historia_personagem.strip()
        self.rng = rng or random.Random()
        self.rerolagens_restantes = REROLAGENS
        self.opcoes: list[Cenario] = []
        self.usou_reserva = False  # True se alguma opção atual veio da reserva
        self._tipos_usados: set[str] = set()
        self._titulos_mostrados: list[str] = []

    # ------------------------------------------------------------------
    def gerar_opcoes(self) -> list[Cenario]:
        disponiveis = [t for t in self.tipos if t not in self._tipos_usados] or self.tipos
        tipos = self.rng.sample(disponiveis, N_OPCOES)
        self._tipos_usados.update(tipos)

        geradas = self._pedir_ao_modelo(tipos)
        opcoes, self.usou_reserva = [], False
        for i, tipo in enumerate(tipos):
            if i < len(geradas):
                opcoes.append(geradas[i])
            else:
                opcoes.append(self._da_reserva(tipo, evitar=[c.titulo for c in opcoes]))
                self.usou_reserva = True
        self.opcoes = opcoes
        self._titulos_mostrados += [c.titulo for c in opcoes]
        return opcoes

    def rolar_de_novo(self) -> list[Cenario]:
        if self.rerolagens_restantes <= 0:
            raise ValueError("não há mais rolagens disponíveis")
        self.rerolagens_restantes -= 1
        return self.gerar_opcoes()

    def escolher(self, indice: int) -> Cenario:
        return self.opcoes[indice]

    # ------------------------------------------------------------------
    def _pedir_ao_modelo(self, tipos: list[str]) -> list[Cenario]:
        lista = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(tipos))
        evitar = "; ".join(self._titulos_mostrados[-9:]) or "nenhum"
        prompt = (
            f"Crie exatamente {len(tipos)} cenários de abertura, um para cada tipo de lugar, "
            f"nesta ordem:\n{lista}\n\n"
            "Para cada um: 'titulo' (até 6 palavras, evocativo), 'local_inicial' (o ponto "
            "exato onde o personagem começa, 2 a 5 palavras) e 'resumo' (1 ou 2 frases, até "
            f"35 palavras: o lugar, a hora ou a época, e o mistério). {self.cliche} "
            f"Não repita estes títulos: {evitar}."
        )
        if self.historia_personagem:
            prompt += (
                "\nHistória do personagem (use-a como gancho sutil em cada cenário, sem "
                f"contradizê-la): {self.historia_personagem[:400]}"
            )
        try:
            dados = self.gerador.gerar_json(
                self.prompt_sistema, prompt, ESQUEMA_OPCOES, num_predict=600, temperatura=0.9
            )
        except (NotImplementedError, ErroDeBackend, ValueError, KeyError, TypeError, ConnectionError):
            return []
        brutos = dados.get("cenarios", []) if isinstance(dados, dict) else []
        cenarios = []
        for b in brutos[: len(tipos)]:
            if not isinstance(b, dict):
                break
            titulo, local, resumo = (
                _limpar(b.get("titulo"), 60), _limpar(b.get("local_inicial"), 50), _limpar(b.get("resumo"), 260)
            )
            if not (titulo and local and resumo):
                break  # mantém a ordem dos tipos: o resto vem da reserva
            cenarios.append(Cenario(titulo, local, resumo))
        return cenarios

    def _da_reserva(self, tipo: str, evitar: list[str]) -> Cenario:
        if tipo in self.reserva and self.reserva[tipo].titulo not in evitar:
            return self.reserva[tipo]
        livres = [c for c in self.reserva.values() if c.titulo not in evitar]
        nao_mostrados = [c for c in livres if c.titulo not in self._titulos_mostrados]
        return self.rng.choice(nao_mostrados or livres)
