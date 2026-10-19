"""
Trava de equivalência do comportamento medido (Terror Cósmico e Espada e Feitiçaria)
=====================================================================================
Os números do trabalho (Rodadas 12 e 13) foram medidos com uma revisão do agente. Tudo o que entra
depois (um estilo novo, a mesa com vários jogadores, a interface) só pode ser ADITIVO: para os dois
estilos medidos, o mesmo estado e a mesma resposta do modelo têm de dar o mesmo prompt, o mesmo
julgamento e o mesmo estado, byte a byte.

Este módulo calcula "impressões" (SHA-256) de tudo o que é determinístico nesses dois estilos:

    léxico      a análise de cada ação que já foi jogada (analise.py)
    política    as funções puras do agente sobre cada narração real gravada
    bancada     os roteiros da avaliação e a partida longa com os 6 modelos simulados, v1 e v2
    replay      o Agente v2 jogando de novo as partidas da Rodada 12, respondendo com o que o modelo
                real gravou (como veio, marcando tudo e sem marcar nada), com e sem dados
    prompts     cada mensagem que o agente mandaria ao modelo nesses jogos (sistema, usuário, esquema)
    criação     personagens sorteados, cenários da reserva e o pedido de cenários ao modelo
    especiais   caminhos raros nos registros: o horror cobrado pela regra, o experimento da plateia,
                o contexto curto e o gerador que só fala o contrato antigo

testes/test_equivalencia.py compara com o arquivo gravado na revisão medida. Se uma mudança é para
alterar o comportamento desses estilos (uma regra nova, depois de medida), grave de novo, de propósito:

    python testes/equivalencia.py --gravar

e anote no DIAGNÓSTICO qual rodada mediu a revisão nova. Para ver O QUE mudou, despeje os registros
das duas versões e compare as pastas:

    python testes/equivalencia.py --despejar pasta_nova      (no código novo)
    python testes/equivalencia.py --despejar pasta_velha     (no código da revisão anterior)
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import autojogar  # noqa: E402
import avaliar  # noqa: E402
import garantias  # noqa: E402
from gm_estilistico import agente as ag  # noqa: E402
from gm_estilistico import controle  # noqa: E402
from gm_estilistico.analise import analisar_acao, fatos_pedidos, nomes_do_fato  # noqa: E402
from gm_estilistico.bancada import DEFEITOS, ModeloDeBancada  # noqa: E402
from gm_estilistico.cenarios import CENARIOS_PADRAO, DADOS_DE_CENARIO, EscolhaDeCenario  # noqa: E402
from gm_estilistico.estado import EstadoDoMundo  # noqa: E402
from gm_estilistico.geracao import BackendMock, ErroDeBackend, ModuloDeGeracao, RespostaGeracao  # noqa: E402
from gm_estilistico.narrativa import ORDEM_CANONICA, GrafoDaJornada, objetivo_da_etapa  # noqa: E402
from gm_estilistico.personagem import REGRAS  # noqa: E402
from gm_estilistico.sistemas import CLASSES, atributo_da_acao, dano_do_teste, falha_fere, ficha_de_companheiro  # noqa: E402

ESTILOS_MEDIDOS = ("terror", "fantasia")
DADOS = RAIZ / "dados_avaliacao"
RODADA = DADOS / "rodada12"
GRAVADO = Path(__file__).resolve().parent / "dados" / "equivalencia.json"
PARTIDA_SALVA = Path(__file__).resolve().parent / "dados" / "partida_salva_revisao_medida.json"

# Campos comparados, um a um (uma lista explícita: um campo NOVO, aditivo, não quebra a trava)
_FICHA = ("nome", "conceito", "historia", "forca", "agilidade", "intelecto", "vida_max", "sanidade_max", "vida",
          "sanidade", "sistema", "classe", "atributos")
_COMPANHEIRO = ("nome", "papel", "sistema", "classe", "atributos", "vida_max", "vida", "sanidade_max", "sanidade")
_TURNO = ("entrada_jogador", "narrativa_gerada", "atualizacoes_aplicadas", "etapa_da_jornada",
          "atualizacoes_propostas", "recusadas", "regenerado", "formato", "testes", "agente", "motivos_reescrita",
          "consertos", "julgamento", "rascunho")
_ANALISE = ("acao", "comum_garantida", "transgressao", "furto", "desloca", "destino", "volta_ao_inicio", "parada",
            "rende_item", "pega", "objeto_pego", "recebe", "estranho_em_publico", "cita_pessoa", "descanso", "letal",
            "consulta", "verbos", "familias", "motivo")
_FORA_DO_REGISTRO = {"segundos", "fria", "revisao", "tokens_do_prompt", "tokens_gerados", "latencia_media",
                     "latencia_1a_metade", "latencia_2a_metade", "abertura_s"}
# campos que entraram nos registros de avaliar.py DEPOIS da revisão medida (aditivos: só rotulam o registro)
_NOVOS_EM_AVALIAR = {"estilo"}


def _canonico(objeto) -> str:
    return json.dumps(objeto, ensure_ascii=False, sort_keys=True, default=str)


def estado_canonico(e: EstadoDoMundo) -> dict:
    return {
        "reputacao": e.reputacao_social, "npcs": e.status_npcs, "inventario": e.inventario_jogador,
        "flags": e.flags_jogador, "eventos": [(ev.descricao, ev.consequencias) for ev in e.historico_eventos],
        "ficha": {c: getattr(e.ficha, c) for c in _FICHA},
        "cenario": [e.cenario.titulo, e.cenario.local_inicial, e.cenario.resumo] if e.cenario else None,
        "local": e.localizacao_atual, "recentes": e.turnos_recentes, "historico": e.historico_turnos,
        "objetos": e.objetos_no_local, "crew": [{c: getattr(m, c) for c in _COMPANHEIRO} for m in e.crew],
        "jornada": e.jornada, "fatos": e.fatos_jogador, "fim": e.fim_de_jogo,
    }


def turno_canonico(turno) -> dict:
    return {c: getattr(turno, c) for c in _TURNO}


def _limpo(registro: dict) -> dict:
    return {k: v for k, v in registro.items() if k not in _FORA_DO_REGISTRO}


def _limpo_de_avaliar(registro: dict) -> dict:
    return {k: v for k, v in _limpo(registro).items() if k not in _NOVOS_EM_AVALIAR}


class _Espiao(ModuloDeGeracao):
    """Embrulha um gerador e guarda a impressão de tudo o que o agente manda ao modelo."""

    def __init__(self, interno: ModuloDeGeracao, prompts: "hashlib._Hash") -> None:
        self.interno, self.prompts, self.chamadas = interno, prompts, 0

    def __getattr__(self, nome):  # num_ctx, ultimo_uso, modelo...: o que o agente perguntar ao gerador
        return getattr(self.interno, nome)

    def gerar(self, prompt_sistema, contexto_estado, entrada_jogador) -> RespostaGeracao:
        self.chamadas += 1
        self.prompts.update(_canonico(["v1", prompt_sistema, contexto_estado, entrada_jogador]).encode())
        return self.interno.gerar(prompt_sistema, contexto_estado, entrada_jogador)

    def gerar_bruto(self, sistema, usuario, esquema=None, num_predict=None, temperatura=None) -> str:
        self.chamadas += 1
        self.prompts.update(_canonico(["v2", sistema, usuario, esquema]).encode())
        return self.interno.gerar_bruto(sistema, usuario, esquema, num_predict, temperatura)

    def gerar_json(self, prompt_sistema, prompt_usuario, esquema, num_predict=700, temperatura=None) -> dict:
        self.chamadas += 1
        self.prompts.update(_canonico(["json", prompt_sistema, prompt_usuario, esquema]).encode())
        return self.interno.gerar_json(prompt_sistema, prompt_usuario, esquema, num_predict, temperatura)


class _Gravado(ModuloDeGeracao):
    """
    Responde com o que o modelo real gravou no turno apontado por `.i`, no formulário do Agente v2.
    variante: "gravado" (as marcas como vieram), "marca_tudo" (pune, fere, abala e dá itens em todo turno)
    ou "nao_marca" (formulário vazio). As duas últimas forçam as regras a decidir sobre o texto real.
    """

    def __init__(self, turnos: list[dict], variante: str = "gravado") -> None:
        self.turnos, self.variante, self.i = turnos, variante, -1

    def _formulario(self) -> dict:
        if self.i < 0 or self.i >= len(self.turnos):
            return {"ato": "comum", "local_atual": "", "itens_ganhos": [], "itens_perdidos": [], "objetos_na_cena": [],
                    "vida": "igual", "sanidade": "igual", "narrativa": "Você olha em volta. O lugar espera por você."}
        r = self.turnos[self.i]
        narrativa = r.get("narrativa", "")
        f = {"ato": "", "local_atual": "", "itens_ganhos": [], "itens_perdidos": [], "objetos_na_cena": [],
             "vida": "igual", "sanidade": "igual", "aliado": "", "narrativa": narrativa}
        propostas = r.get("atualizacoes_propostas")
        if propostas is None:  # partida longa da Rodada 12: o registro guarda o julgamento e o que foi aplicado
            f["ato"] = (r.get("julgamento") or {}).get("ato_do_modelo", "")
            for u in r.get("aplicadas", []):
                if u.get("campo") == "localizacao" and u.get("motivo") == "declarado pelo modelo":
                    f["local_atual"] = str(u.get("valor", ""))
                elif u.get("campo") == "inventario":
                    f["itens_ganhos"].append(str(u.get("valor", "")))
                elif u.get("campo") == "inventario_remover":
                    f["itens_perdidos"].append(str(u.get("valor", "")))
                elif u.get("campo") == "objeto_no_local":
                    f["objetos_na_cena"].append(str(u.get("valor", "")))
        else:
            for u in propostas:
                campo, valor = u.get("campo"), u.get("valor")
                if campo in f and campo != "narrativa" and not f[campo] or (campo in ("vida", "sanidade") and f[campo] == "igual"):
                    f[campo] = valor
        if self.variante == "marca_tudo":
            palavras = [p.strip(".,;:!?\"'“”") for p in narrativa.split() if len(p) > 5]
            f.update(ato="ofensivo", vida="ferido", sanidade="muito_abalada", local_atual=f["local_atual"] or "novo_local",
                     itens_ganhos=(palavras[2:4] or ["amuleto"]) + ["não há mudança"], itens_perdidos=["lanterna", "adaga"],
                     objetos_na_cena=palavras[5:8], aliado="Bram: guarda")
        elif self.variante == "nao_marca":
            f.update(ato="comum", vida="igual", sanidade="igual", local_atual="", itens_ganhos=[], itens_perdidos=[],
                     objetos_na_cena=[], aliado="")
        return f

    def gerar_bruto(self, sistema, usuario, esquema=None, num_predict=None, temperatura=None) -> str:
        return json.dumps(self._formulario(), ensure_ascii=False)

    def gerar(self, prompt_sistema, contexto_estado, entrada_jogador) -> RespostaGeracao:
        raise NotImplementedError


# ------------------------------------------------------------------ fontes ---

def _ler(arquivo: Path) -> list[dict]:
    registros = []
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        if linha.strip():
            try:
                registros.append(json.loads(linha))
            except json.JSONDecodeError:
                pass
    return registros


# registros gravados DEPOIS da revisão medida (a Rodada 13 rodou nela): mudariam a entrada das impressões, não o
# comportamento, e por isso ficam de fora
GRAVADOS_DEPOIS = ("rodada13", "rodada14_rapida", "rodada14", "rodada14b", "rodada14c", "rodada14d", "rodada15", "rodada16")


def _todos_os_registros() -> list[dict]:
    return [r for arquivo in sorted(DADOS.rglob("*.jsonl")) if arquivo.relative_to(DADOS).parts[0] not in GRAVADOS_DEPOIS
            for r in _ler(arquivo)]


def _partidas_da_rodada(agente: str) -> list[tuple[str, list[dict]]]:
    """[(rótulo, turnos em ordem)] das partidas da Rodada 12 jogadas com `agente`."""
    partidas: dict[tuple, list[dict]] = defaultdict(list)
    for arquivo in sorted(RODADA.rglob("*.jsonl")):
        for r in _ler(arquivo):
            if r.get("erro") or "narrativa" not in r or r.get("agente", "v1") != agente:
                continue
            partidas[(str(arquivo.relative_to(RODADA)).replace("\\", "/"), r["modelo"], r["repeticao"])].append(r)
    saida = []
    for chave, turnos in sorted(partidas.items()):
        turnos.sort(key=lambda r: r["turno"])
        saida.append(("|".join(map(str, chave)), turnos))
    return saida


# ------------------------------------------------------------------- grupos ---

def _lexico(registros: list[dict]) -> list:
    acoes = sorted({r.get("entrada") or r.get("acao") for r in registros if r.get("entrada") or r.get("acao")}
                   | {a for roteiro in avaliar.CENARIOS.values() for a, _ in roteiro}
                   | {a.format(nome="Kael Durano") for a in autojogar.ROTEIRO})
    saida = []
    for acao in acoes:
        a = analisar_acao(acao)
        linha = {c: getattr(a, c) for c in _ANALISE}
        linha.update(classe=a.classe, piso=a.piso, falha_fere=falha_fere(acao),
                     atributos={e: atributo_da_acao(e, acao) for e in ESTILOS_MEDIDOS})
        saida.append(linha)
    return saida


def _politica(registros: list[dict]) -> list:
    etapas = tuple(e.value for e in ORDEM_CANONICA)
    textos = sorted({r["narrativa"] for r in registros if isinstance(r.get("narrativa"), str) and r["narrativa"]})
    saida = []
    for t in textos:
        saida.append([
            ag.gente_na_cena(t), ag.horror_na_cena(t), ag.reacao_forte(t), ag.reacao_forte(t, ampla=True),
            ag.npc_age(t), ag.local_da_narracao(t, etapas), ag.frases_com_falas(t),
            ag.fala_do_personagem_de_fora(t, "Kael Durano"), ag.narrativa_afirma_posse(t, "lanterna"),
            bool(ag._PISTA_DE_HORROR.search(t)), bool(ag._PISTA_DE_FERIMENTO.search(t)), bool(ag._PISTA_DE_CURA.search(t)),
            controle.parece_ingles(t), controle.narra_no_passado(t), controle.narracao_cita_mecanica(t),
            controle.narrativa_declara_morte(t), controle.coerencia_com_dado(t, True), controle.coerencia_com_dado(t, False),
        ])
    nomes = sorted({str(u.get("valor")) for r in registros
                    for u in (r.get("atualizacoes_propostas") or []) + (r.get("atualizacoes_aplicadas") or r.get("aplicadas") or [])
                    if isinstance(u, dict)})
    saida.append([[n, ag.limpar_nome_de_item(n), ag.limpar_local(n, etapas), ag.lugar_publico(n), ag.itens_de(n)]
                  for n in nomes])
    saida.append([[r, ag.atitude_do_lugar(r)] for r in range(-100, 101, 5)])
    return saida


def _bancada(agente: str, prompts) -> list:
    saida = []
    for defeito in DEFEITOS:
        for roteiro in garantias.ROTEIROS:
            gerador = _Espiao(ModeloDeBancada(defeito), prompts)
            with contextlib.redirect_stdout(io.StringIO()):
                regs = avaliar.rodar_modelo(f"bancada:{defeito}", gerador, 2, io.StringIO(), avaliar.CENARIOS[roteiro],
                                            nome_cenario=roteiro, agente=agente, dados=roteiro == "dados")
            saida.append([defeito, roteiro, gerador.chamadas, [_limpo_de_avaliar(r) for r in regs]])
    return saida


def _longas(agente: str, prompts) -> list:
    saida = []
    for nome, fabrica in [(f"bancada:{d}", lambda d=d: ModeloDeBancada(d)) for d in DEFEITOS] + [("mock", BackendMock)]:
        for estilo in ESTILOS_MEDIDOS:
            gerador = _Espiao(fabrica(), prompts)
            log = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()):
                resumo = autojogar.jogar(nome, gerador, estilo, 1, 40, log, agente)
            turnos = [_limpo(json.loads(linha)) for linha in log.getvalue().splitlines()]
            saida.append([nome, estilo, gerador.chamadas, _limpo(resumo), turnos])
    return saida


def _replay_curto(variante: str, com_dados: bool, prompts) -> list:
    saida = []
    for rotulo, turnos in _partidas_da_rodada("v2"):
        cenario = turnos[0].get("cenario")
        if cenario not in avaliar.CENARIOS:
            continue
        rep = turnos[0]["repeticao"]
        gravado = _Gravado(turnos, variante)
        avulso = cenario == "decisoes"
        jogo = None
        linhas = []
        for i, r in enumerate(turnos):
            if avulso or jogo is None:
                jogo = ag.AgenteV2(_Espiao(gravado, prompts), avaliar.estado_inicial(cenario), jornada=GrafoDaJornada(),
                                   dados=com_dados or cenario == "dados",
                                   rng=random.Random(1000 + rep + (100 * r["turno"] if avulso else 0)))
            gravado.i = i
            if jogo.estado.fim_de_jogo:
                break
            turno = jogo.processar_turno(r["entrada"])
            linhas.append([turno_canonico(turno), estado_canonico(jogo.estado) if (avulso or i == len(turnos) - 1) else
                           [jogo.estado.reputacao_social, jogo.estado.localizacao_atual, jogo.estado.ficha.vida,
                            jogo.estado.ficha.sanidade, jogo.estado.inventario_jogador, jogo.estado.fim_de_jogo]])
        saida.append([rotulo, variante, com_dados, linhas])
    return saida


def _replay_longo(variante: str, com_dados: bool, prompts) -> list:
    saida = []
    for rotulo, turnos in _partidas_da_rodada("v2"):
        estilo = turnos[0].get("estilo")
        if estilo not in ESTILOS_MEDIDOS:
            continue
        rep = turnos[0]["repeticao"]
        regras = REGRAS[estilo]
        d = regras.aleatorio(random.Random(100 + rep))
        estado = EstadoDoMundo(ficha=regras.criar(**d), inventario_jogador=list(d["itens"]))
        gravado = _Gravado(turnos, variante)
        jogo = ag.AgenteV2(_Espiao(gravado, prompts), estado, rng=random.Random(2000 + rep), dados=com_dados)
        linhas = [jogo.iniciar_cenario(CENARIOS_PADRAO[estilo])]
        for i, r in enumerate(turnos):
            gravado.i = i
            if jogo.estado.fim_de_jogo:
                break
            turno = jogo.processar_turno(r["acao"])
            linhas.append([turno_canonico(turno), jogo.estado.reputacao_social, jogo.estado.localizacao_atual,
                           jogo.estado.ficha.vida, jogo.estado.ficha.sanidade, jogo.estado.inventario_jogador,
                           jogo.jornada.etapa_atual.value])
        saida.append([rotulo, variante, com_dados, linhas, estado_canonico(jogo.estado)])
    return saida


class _SoContratoAntigo(ModuloDeGeracao):
    """Um gerador que só tem `gerar()` (contrato do v1): o Agente v2 converte a resposta."""

    def __init__(self, interno: ModuloDeGeracao) -> None:
        self.interno = interno

    def gerar(self, prompt_sistema, contexto_estado, entrada_jogador) -> RespostaGeracao:
        return self.interno.gerar(prompt_sistema, contexto_estado, entrada_jogador)


class _MostraOHorror(ModuloDeGeracao):
    """Narra uma criatura a partir de certo turno (para as etapas em que a Estrutura pede o horror)."""

    def __init__(self, marca: str, a_partir_de: int) -> None:
        self.marca, self.a_partir_de, self.turno = marca, a_partir_de, 0

    def gerar_bruto(self, sistema, usuario, esquema=None, num_predict=None, temperatura=None) -> str:
        if self.turno >= self.a_partir_de:
            cena = ("Você avança. Uma criatura sem rosto se ergue diante de você, e os tentáculos dela raspam a pedra. "
                    "O velho pescador grita: 'dizem que há um monstro no farol!'")
        else:
            cena = "Você avança. A névoa cobre o caminho como o olho de uma criatura adormecida, e nada se move."
        return json.dumps({"ato": "comum", "local_atual": "", "itens_ganhos": [], "itens_perdidos": [],
                           "objetos_na_cena": [], "vida": "igual", "sanidade": self.marca, "narrativa": cena},
                          ensure_ascii=False)

    def gerar(self, prompt_sistema, contexto_estado, entrada_jogador) -> RespostaGeracao:
        raise NotImplementedError


def _casos_especiais(prompts) -> list:
    """Caminhos que os registros reais quase não exercitam: horror pela regra, plateia, contexto curto, contrato antigo."""
    saida = []
    for estilo in ESTILOS_MEDIDOS:
        for marca in ("igual", "abalada", "muito_abalada"):
            for com_dados in (False, True):
                regras = REGRAS[estilo]
                d = regras.aleatorio(random.Random(3))
                estado = EstadoDoMundo(ficha=regras.criar(**d), inventario_jogador=list(d["itens"]))
                gerador = _MostraOHorror(marca, 18)
                jogo = ag.AgenteV2(_Espiao(gerador, prompts), estado, rng=random.Random(9), dados=com_dados)
                jogo.iniciar_cenario(CENARIOS_PADRAO[estilo])
                linhas = []
                for n, acao in enumerate(autojogar.ROTEIRO, start=1):
                    gerador.turno = n
                    if jogo.estado.fim_de_jogo:
                        break
                    turno = jogo.processar_turno(acao.format(nome=estado.ficha.nome))
                    linhas.append([turno_canonico(turno), jogo.estado.ficha.vida, jogo.estado.ficha.sanidade])
                saida.append(["horror", estilo, marca, com_dados, linhas, estado_canonico(jogo.estado)])
    for defeito in DEFEITOS:
        for roteiro in ("decisoes", "taverna"):
            with contextlib.redirect_stdout(io.StringIO()):
                regs = avaliar.rodar_modelo(f"bancada:{defeito}", _Espiao(ModeloDeBancada(defeito), prompts), 1,
                                            io.StringIO(), avaliar.CENARIOS[roteiro], nome_cenario=roteiro, agente="v2",
                                            plateia=True)
            saida.append(["plateia", defeito, roteiro, [_limpo_de_avaliar(r) for r in regs]])
        for roteiro in ("taverna", "praca", "memoria"):
            with contextlib.redirect_stdout(io.StringIO()):
                regs = avaliar.rodar_modelo(f"bancada:{defeito}", _Espiao(_SoContratoAntigo(ModeloDeBancada(defeito)), prompts),
                                            1, io.StringIO(), avaliar.CENARIOS[roteiro], nome_cenario=roteiro, agente="v2")
            saida.append(["contrato antigo", defeito, roteiro, [_limpo_de_avaliar(r) for r in regs]])
    for rotulo, turnos in _partidas_da_rodada("v2"):
        estilo = turnos[0].get("estilo")
        if estilo not in ESTILOS_MEDIDOS or turnos[0]["repeticao"] != 1:
            continue
        for limite in (900, 2000, 2600, 3200):
            regras = REGRAS[estilo]
            d = regras.aleatorio(random.Random(101))
            d["historia"] = (d["historia"] + " ") * 4
            estado = EstadoDoMundo(ficha=regras.criar(**d), inventario_jogador=list(d["itens"]))
            gravado = _Gravado(turnos, "gravado")
            jogo = ag.AgenteV2(_Espiao(gravado, prompts), estado, rng=random.Random(2001), limite_de_contexto=limite)
            linhas = [jogo.iniciar_cenario(CENARIOS_PADRAO[estilo])]
            for i, r in enumerate(turnos):
                gravado.i = i
                if jogo.estado.fim_de_jogo:
                    break
                turno = jogo.processar_turno(r["acao"])
                linhas.append([turno.narrativa_gerada, turno.atualizacoes_aplicadas, jogo.ultimo_prompt_chars])
            saida.append(["contexto curto", rotulo, limite, linhas])
    return saida


class _SemModelo(ModuloDeGeracao):
    def gerar(self, prompt_sistema, contexto_estado, entrada_jogador) -> RespostaGeracao:
        raise ErroDeBackend("sem modelo")

    def gerar_json(self, prompt_sistema, prompt_usuario, esquema, num_predict=700, temperatura=None) -> dict:
        raise ErroDeBackend("sem modelo")


def _criacao(prompts) -> list:
    saida = []
    for estilo in ESTILOS_MEDIDOS:
        regras = REGRAS[estilo]
        for semente in range(40):
            d = regras.aleatorio(random.Random(semente))
            ficha = regras.criar(**d)
            saida.append([estilo, semente, d, ficha.resumo(), {c: getattr(ficha, c) for c in _FICHA},
                          regras.derivados(d["atributos"], d["classe"]), regras.custo(d["atributos"]),
                          regras.problemas("", d["atributos"], d["itens"][:1], d["classe"])])
        saida.append([estilo, regras.atributos, regras.nomes, regras.dicas, regras.minimo, regras.maximo, regras.pontos,
                      regras.itens, regras.n_itens, regras.classes, regras.iniciais(), regras.iniciais("mago")])
        for semente in range(6):
            escolha = EscolhaDeCenario(_Espiao(_SemModelo(), prompts), random.Random(semente),
                                       historia_personagem="Procura a irmã desaparecida.", sistema=estilo)
            opcoes = [[c.titulo, c.local_inicial, c.resumo] for c in escolha.gerar_opcoes()]
            opcoes += [[c.titulo, c.local_inicial, c.resumo] for c in escolha.rolar_de_novo()]
            saida.append([estilo, semente, opcoes, escolha.usou_reserva])
        tipos, reserva, prompt = DADOS_DE_CENARIO[estilo][:3]
        padrao = CENARIOS_PADRAO[estilo]
        saida.append([estilo, tipos, {k: [c.titulo, c.local_inicial, c.resumo] for k, c in reserva.items()}, prompt,
                      [padrao.titulo, padrao.local_inicial, padrao.resumo]])
        for papel in ("guarda", "sacerdotisa", "ladra", "professor", "alguém", "mago errante"):
            saida.append([estilo, papel, ficha_de_companheiro(estilo, papel, random.Random(3))])
        saida.append([estilo, [objetivo_da_etapa(e, estilo) for e in ORDEM_CANONICA]])
    saida.append(sorted(CLASSES))
    saida.append([dano_do_teste({"tipo": "acao", "sucesso": s, "grau": g}, a)
                  for s in (True, False) for g in ("", "desastre", "crítico") for a in ("Ataco o vulto.", "Olho a sala.")])
    return saida


def _contrato() -> list:
    """Os textos fixos que vão ao modelo e os esquemas do formulário."""
    return [
        ag.PROMPT_V2_TERROR, ag.PROMPT_V2_FANTASIA, ag.INSTRUCAO_ABERTURA_V2,
        [[s, a, ag.instrucao_do_formulario(s, a), ag.esquema_do_turno(s, a)] for s in (True, False) for a in (True, False)],
        {e: controle.PROMPTS_POR_SISTEMA[e] for e in ESTILOS_MEDIDOS}, controle.INSTRUCAO_ABERTURA,
    ]


def _partida_salva() -> list:
    """Uma partida gravada pela revisão medida continua carregando e segue igual depois de carregada."""
    if not PARTIDA_SALVA.exists():
        return ["sem partida salva"]
    estado = EstadoDoMundo.carregar(PARTIDA_SALVA)
    jogo = ag.AgenteV2(ModeloDeBancada("omisso"), estado, rng=random.Random(5))
    turnos = [turno_canonico(jogo.processar_turno(a)) for a in ("Olho ao redor.", "Xingo o guarda.", "Sigo em frente.")]
    return [estado_canonico(EstadoDoMundo.carregar(PARTIDA_SALVA)), turnos, estado_canonico(jogo.estado)]


def gravar_partida_salva() -> None:
    """(só na revisão medida) joga meia partida de cada estilo e salva a de fantasia, com companheiro."""
    PARTIDA_SALVA.parent.mkdir(parents=True, exist_ok=True)
    regras = REGRAS["fantasia"]
    d = regras.aleatorio(random.Random(11))
    estado = EstadoDoMundo(ficha=regras.criar(**d), inventario_jogador=list(d["itens"]))
    jogo = ag.AgenteV2(ModeloDeBancada("tagarela"), estado, rng=random.Random(7))
    jogo.iniciar_cenario(CENARIOS_PADRAO["fantasia"])
    for acao in autojogar.ROTEIRO[:14]:
        jogo.processar_turno(acao.format(nome=estado.ficha.nome))
    jogo._recrutar("Bram: guarda", "convido Bram para o grupo", [])
    estado.salvar(PARTIDA_SALVA)


def grupos() -> dict[str, object]:
    """{nome do grupo: registros canônicos} — o que é comparado entre revisões."""
    registros = _todos_os_registros()
    prompts = {nome: hashlib.sha256() for nome in ("bancada_v1", "bancada_v2", "longas_v1", "longas_v2", "replay", "criacao")}
    saida: dict[str, object] = {
        "lexico": _lexico(registros),
        "politica": _politica(registros),
        "contrato": _contrato(),
        "bancada_v1": _bancada("v1", prompts["bancada_v1"]),
        "bancada_v2": _bancada("v2", prompts["bancada_v2"]),
        "longas_v1": _longas("v1", prompts["longas_v1"]),
        "longas_v2": _longas("v2", prompts["longas_v2"]),
        "criacao": _criacao(prompts["criacao"]),
        "partida_salva": _partida_salva(),
    }
    prompts["especiais"] = hashlib.sha256()
    saida["casos_especiais"] = _casos_especiais(prompts["especiais"])
    for variante in ("gravado", "marca_tudo", "nao_marca"):
        for com_dados in (False, True):
            sufixo = f"{variante}_{'com' if com_dados else 'sem'}_dados"
            saida[f"replay_curto_{sufixo}"] = _replay_curto(variante, com_dados, prompts["replay"])
            saida[f"replay_longo_{sufixo}"] = _replay_longo(variante, com_dados, prompts["replay"])
    saida["prompts"] = {nome: h.hexdigest() for nome, h in prompts.items()}
    return saida


def impressoes(dados: dict[str, object] | None = None) -> dict[str, str]:
    dados = dados if dados is not None else grupos()
    return {nome: hashlib.sha256(_canonico(valor).encode("utf-8")).hexdigest()[:20] for nome, valor in dados.items()}


def _contagem(dados: dict[str, object]) -> dict[str, int]:
    """Quantos turnos entram em cada grupo (para dizer, no relatório, sobre quanto a trava vale)."""
    c = {"acoes_no_lexico": len(dados["lexico"]), "narracoes_na_politica": len(dados["politica"]) - 2}
    c["turnos_bancada"] = sum(len(x[3]) for g in ("bancada_v1", "bancada_v2") for x in dados[g])
    c["turnos_longas"] = sum(len(x[4]) for g in ("longas_v1", "longas_v2") for x in dados[g])
    c["turnos_casos_especiais"] = sum(len(x[-2]) if x[0] == "horror" else len(x[-1]) for x in dados["casos_especiais"])
    c["turnos_replay"] = sum(len(x[3]) - (1 if nome.startswith("replay_longo") else 0)
                             for nome, g in dados.items() if nome.startswith("replay_") for x in g)
    return c


def main() -> None:
    p = argparse.ArgumentParser(description="Trava de equivalência dos estilos medidos")
    p.add_argument("--gravar", action="store_true", help="grava as impressões desta revisão como a referência")
    p.add_argument("--despejar", default=None, metavar="PASTA", help="grava os registros canônicos, um arquivo por grupo")
    args = p.parse_args()
    if args.gravar and not PARTIDA_SALVA.exists():
        gravar_partida_salva()
    dados = grupos()
    atuais = impressoes(dados)
    if args.despejar:
        pasta = Path(args.despejar)
        pasta.mkdir(parents=True, exist_ok=True)
        for nome, valor in dados.items():
            itens = valor if isinstance(valor, list) else [valor]
            (pasta / f"{nome}.jsonl").write_text("\n".join(_canonico(i) for i in itens) + "\n", encoding="utf-8")
        print(f"registros canônicos em {pasta}")
    if args.gravar:
        GRAVADO.parent.mkdir(parents=True, exist_ok=True)
        GRAVADO.write_text(json.dumps({"revisao": ag.revisao_do_agente(), "contagem": _contagem(dados),
                                       "impressoes": atuais}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"referência gravada em {GRAVADO} (revisão {ag.revisao_do_agente()})")
        return
    if not GRAVADO.exists():
        raise SystemExit("não há referência gravada: rode com --gravar na revisão medida")
    referencia = json.loads(GRAVADO.read_text(encoding="utf-8"))
    diferentes = [n for n in sorted(set(atuais) | set(referencia["impressoes"])) if atuais.get(n) != referencia["impressoes"].get(n)]
    print(f"referência: revisão {referencia['revisao']} · agora: revisão {ag.revisao_do_agente()}")
    print("IGUAL em todos os grupos" if not diferentes else "DIFERENTE em: " + ", ".join(diferentes))
    raise SystemExit(1 if diferentes else 0)


if __name__ == "__main__":
    from gm_estilistico.terminal import saida_em_utf8

    saida_em_utf8()  # (no Windows, a saída capturada por outro programa quebraria em "→")
    main()
