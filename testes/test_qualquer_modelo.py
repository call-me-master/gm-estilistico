"""
"Funciona com qualquer modelo": o que isso quer dizer, em testes.

1. Backends: o canal bruto do Ollama (sem mudar o pedido do Agente v1), o
   desligamento do raciocínio nos modelos "que pensam" e o backend genérico
   (protocolo da OpenAI), que negocia o formato com um servidor de verdade
   (HTTP local, como em test_instalador.py).
2. Modelos de bancada (gm_estilistico/bancada.py): com modelos que só
   escrevem prosa, que punem tudo, que cortam a resposta ou respondem em
   inglês, as garantias do Agente v2 continuam valendo.
3. Regressão sobre os registros reais da Rodada 10: as respostas gravadas dos
   modelos, passadas pela camada de decisão do v2.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import random
import sys
import threading
import types
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from avaliar import CENARIOS, decisao_correta, estado_inicial
from garantias import DEFEITOS, GARANTIAS, jogar_roteiros
from gm_estilistico.agente import AgenteV2
from gm_estilistico.bancada import ModeloDeBancada
from gm_estilistico.estado import EstadoDoMundo
from gm_estilistico.geracao import (
    BackendMock,
    BackendOllama,
    BackendOpenAI,
    ErroDeBackend,
    ModuloDeGeracao,
    RespostaGeracao,
    extrair_objeto_json,
    interpretar_resposta,
    limpar_resposta_do_modelo,
    queda_de_conexao,
)

DADOS = Path(__file__).resolve().parent.parent / "dados_avaliacao" / "rodada10"
FORMULARIO = {"ato": "comum", "local_atual": "taverna", "itens_ganhos": [], "itens_perdidos": [], "objetos_na_cena": [],
              "vida": "igual", "sanidade": "igual", "narrativa": "Você olha em volta. A taverna está quieta."}


# ============================================================== limpeza ===

class TestLimpezaDaResposta(unittest.TestCase):
    def test_raciocinio_e_cercas(self) -> None:
        self.assertEqual(limpar_resposta_do_modelo('<think>hmm {x}</think>\n```json\n{"a": 1}\n```\nfim'), '{"a": 1}')
        self.assertEqual(limpar_resposta_do_modelo('vou pensar</think>{"a": 1}'), '{"a": 1}')
        self.assertEqual(limpar_resposta_do_modelo("<think>nunca terminou de pensar"), "")
        self.assertEqual(limpar_resposta_do_modelo('```json\n{"a": 1'), '{"a": 1')
        self.assertEqual(limpar_resposta_do_modelo("Você entra."), "Você entra.")

    def test_objeto_json_no_meio_do_texto(self) -> None:
        self.assertEqual(extrair_objeto_json('Claro! {isto não} {"a": {"b": 2}} pronto.'), {"a": {"b": 2}})
        self.assertIsNone(extrair_objeto_json("sem json aqui"))

    def test_contrato_antigo_tambem_ficou_tolerante(self) -> None:
        texto = ('<think>...</think>Aqui está:\n```json\n{"local_atual": "loja", "atualizacoes_de_estado": [], '
                 '"narrativa": "Você entra."}\n```')
        r = interpretar_resposta(texto)
        self.assertEqual((r.narrativa, r.local_atual, r.formato), ("Você entra.", "loja", "ok"))


# =============================================================== Ollama ===

class _RespostaOllama:
    def __init__(self, conteudo: str) -> None:
        self.message = types.SimpleNamespace(content=conteudo)
        self.prompt_eval_count, self.eval_count = 321, 45


class _ClienteOllamaFalso:
    capacidades: list[str] = ["completion"]
    aceita_think = True
    conteudo = json.dumps(FORMULARIO)

    def __init__(self, host: str = "") -> None:
        self.chamadas: list[dict] = []

    def show(self, modelo: str):
        return types.SimpleNamespace(capabilities=list(self.capacidades))

    def chat(self, **argumentos):
        if "think" in argumentos and not self.aceita_think:
            raise TypeError("chat() got an unexpected keyword argument 'think'")
        self.chamadas.append(argumentos)
        return _RespostaOllama(self.conteudo)


def _ollama_falso(**atributos) -> BackendOllama:
    """BackendOllama sobre um pacote 'ollama' de mentira (o de verdade não precisa estar instalado)."""
    cliente = type("Cliente", (_ClienteOllamaFalso,), atributos)
    modulo = types.ModuleType("ollama")
    modulo.Client, modulo.ResponseError = cliente, type("ResponseError", (Exception,), {})
    anterior = sys.modules.get("ollama")
    sys.modules["ollama"] = modulo
    try:
        return BackendOllama(modelo="qualquer:3b", num_predict=500, temperatura=0.5)
    finally:
        if anterior is None:
            del sys.modules["ollama"]
        else:
            sys.modules["ollama"] = anterior


class TestBackendOllama(unittest.TestCase):
    def test_pedido_do_agente_v1_nao_mudou(self) -> None:
        # as Rodadas 1 a 11 precisam continuar reproduzíveis: mesmo schema, mesmas mensagens, nada de "think"
        backend = _ollama_falso(conteudo=json.dumps({"local_atual": "taverna", "atualizacoes_de_estado": [], "narrativa": "Oi."}))
        backend.gerar("PROMPT", "CONTEXTO", "olá")
        chamada = backend.cliente.chamadas[0]
        self.assertEqual(set(chamada), {"model", "format", "keep_alive", "options", "messages"})
        self.assertEqual(chamada["format"], BackendOllama.ESQUEMA_RESPOSTA)
        self.assertEqual(chamada["options"], {"num_predict": 500, "temperature": 0.5})
        self.assertTrue(chamada["messages"][0]["content"].startswith("PROMPT\n\nResponda em JSON"))
        self.assertEqual(chamada["messages"][1]["content"], "Estado atual do mundo:\nCONTEXTO\n\nAção do jogador: olá")

    def test_canal_bruto_manda_o_formulario_do_v2(self) -> None:
        backend = _ollama_falso()
        esquema = {"type": "object", "properties": {"narrativa": {"type": "string"}}}
        texto = backend.gerar_bruto("SISTEMA", "USUARIO", esquema)
        chamada = backend.cliente.chamadas[0]
        self.assertEqual((chamada["format"], chamada["messages"][0]["content"]), (esquema, "SISTEMA"))
        self.assertEqual(json.loads(texto)["narrativa"], FORMULARIO["narrativa"])
        self.assertEqual(backend.ultimo_uso, {"tokens_do_prompt": 321, "tokens_gerados": 45})

    def test_modelo_que_pensa_tem_o_raciocinio_desligado(self) -> None:
        backend = _ollama_falso(capacidades=["completion", "thinking"])
        backend.gerar_bruto("S", "U", None)
        self.assertIs(backend.cliente.chamadas[0]["think"], False)

    def test_pacote_ollama_antigo_sem_o_parametro(self) -> None:
        backend = _ollama_falso(capacidades=["completion", "thinking"], aceita_think=False)
        backend.gerar_bruto("S", "U", None)
        backend.gerar_bruto("S", "U", None)
        self.assertEqual([("think" in c) for c in backend.cliente.chamadas], [False, False])

    def _com_quedas(self, quedas: list[BaseException]) -> BackendOllama:
        backend = _ollama_falso()
        chat = backend.cliente.chat

        def chat_que_cai(**argumentos):
            if quedas:
                raise quedas.pop(0)
            return chat(**argumentos)

        backend.cliente.chat = chat_que_cai
        backend._dormir = self.esperas.append
        return backend

    def setUp(self) -> None:
        self.esperas: list[float] = []

    def test_a_conexao_que_cai_e_refeita(self) -> None:
        # (Rodada 15, Windows: "WinError 10053: uma conexão estabelecida foi anulada pelo software no computador host")
        backend = self._com_quedas([ConnectionAbortedError(10053, "conexão anulada"), ConnectionResetError()])
        with contextlib.redirect_stderr(io.StringIO()) as aviso:
            texto = backend.gerar_bruto("S", "U", None)
        self.assertEqual(json.loads(texto)["narrativa"], FORMULARIO["narrativa"])
        self.assertEqual((backend.reconexoes, self.esperas), (2, [5.0, 15.0]))
        self.assertIn("a conexão com o Ollama caiu", aviso.getvalue())

    def test_tres_quedas_seguidas_param(self) -> None:
        backend = self._com_quedas([ConnectionAbortedError()] * 3)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(ErroDeBackend):
            backend.gerar_bruto("S", "U", None)
        self.assertEqual(len(backend.cliente.chamadas), 0)

    def test_tempo_esgotado_nao_e_refeito(self) -> None:
        backend = self._com_quedas([TimeoutError("demorou")])
        with self.assertRaises(TimeoutError):
            backend.gerar_bruto("S", "U", None)
        self.assertEqual(self.esperas, [])

    @unittest.skipUnless(importlib.util.find_spec("httpx"), "httpx não instalado")
    def test_queda_do_httpx(self) -> None:
        import httpx

        self.assertTrue(queda_de_conexao(httpx.ReadError("[WinError 10053]")))
        self.assertFalse(queda_de_conexao(httpx.ReadTimeout("demorou")))

    def test_raciocinio_no_texto_e_retirado(self) -> None:
        backend = _ollama_falso(conteudo="<think>o jogador disse olá</think>" + json.dumps(FORMULARIO))
        agente = AgenteV2(backend, EstadoDoMundo(), dados=False)
        self.assertEqual(agente.processar_turno("olá").narrativa_gerada, FORMULARIO["narrativa"])


# =========================================================== protocolo ===

class _ServidorCompativel(BaseHTTPRequestHandler):
    """Servidor de chat no protocolo da OpenAI; `recusa` diz o que este servidor não aceita."""

    recusa: tuple[str, ...] = ()
    conteudo = json.dumps(FORMULARIO)
    pedidos: list[dict] = []
    cabecalhos: list[dict] = []

    def log_message(self, *args) -> None:  # silencia o log do servidor de teste
        pass

    def do_POST(self) -> None:
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8"))
        tipo = type(self)
        tipo.pedidos.append(corpo)
        tipo.cabecalhos.append(dict(self.headers))
        formato = (corpo.get("response_format") or {}).get("type")
        erro = None
        if "chave" in tipo.recusa and self.headers.get("Authorization") != "Bearer segredo":
            erro = (401, "Incorrect API key provided.")
        elif formato and formato in tipo.recusa:
            erro = (400, f"'response_format' of type '{formato}' is not supported by this model.")
        elif "max_tokens" in tipo.recusa and "max_tokens" in corpo:
            erro = (400, "Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens' instead.")
        elif "temperature" in tipo.recusa and "temperature" in corpo:
            erro = (400, "Unsupported value: 'temperature' does not support 0.5 with this model.")
        if erro:
            dados, status = {"error": {"message": erro[1]}}, erro[0]
        else:
            dados, status = {"choices": [{"message": {"role": "assistant", "content": tipo.conteudo}}],
                             "usage": {"prompt_tokens": 400, "completion_tokens": 60}}, 200
        bruto = json.dumps(dados).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(bruto)))
        self.end_headers()
        self.wfile.write(bruto)


class TestBackendCompativelComOpenAI(unittest.TestCase):
    def servidor(self, **atributos) -> str:
        manipulador = type("Manipulador", (_ServidorCompativel,), {"pedidos": [], "cabecalhos": [], **atributos})
        servidor = HTTPServer(("127.0.0.1", 0), manipulador)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        self.manipulador = manipulador
        return f"http://127.0.0.1:{servidor.server_port}/v1"

    def formatos(self) -> list:
        return [(p.get("response_format") or {}).get("type") for p in self.manipulador.pedidos]

    def test_servidor_com_saida_restrita_por_schema(self) -> None:
        backend = BackendOpenAI("modelo-x", self.servidor(), temperatura=0.5)
        esquema = {"type": "object", "properties": {"narrativa": {"type": "string"}}}
        texto = backend.gerar_bruto("SISTEMA", "USUARIO", esquema)
        pedido = self.manipulador.pedidos[0]
        self.assertEqual(json.loads(texto)["ato"], "comum")
        self.assertEqual(pedido["response_format"]["json_schema"]["schema"], esquema)
        self.assertEqual((pedido["model"], pedido["temperature"], pedido["max_tokens"]), ("modelo-x", 0.5, 700))
        self.assertEqual([m["role"] for m in pedido["messages"]], ["system", "user"])
        self.assertEqual(pedido["messages"][0]["content"], "SISTEMA")  # com schema no servidor, não repete no prompt
        self.assertEqual(backend.ultimo_uso, {"tokens_do_prompt": 400, "tokens_gerados": 60})

    def test_desce_para_modo_json_e_lembra(self) -> None:
        backend = BackendOpenAI("m", self.servidor(recusa=("json_schema",)))
        backend.gerar_bruto("S", "U", {"type": "object"})
        backend.gerar_bruto("S", "U", {"type": "object"})
        self.assertEqual(self.formatos(), ["json_schema", "json_object", "json_object"])  # a 2ª chamada já sabe
        self.assertIn("JSON Schema", self.manipulador.pedidos[1]["messages"][0]["content"])
        self.assertEqual(backend.nivel_de_formato, "json_object")

    def test_servidor_sem_nenhum_formato_fica_so_com_o_prompt(self) -> None:
        backend = BackendOpenAI("m", self.servidor(recusa=("json_schema", "json_object")))
        self.assertEqual(json.loads(backend.gerar_bruto("S", "U", {"type": "object"}))["ato"], "comum")
        self.assertEqual(self.formatos(), ["json_schema", "json_object", None])

    def test_parametros_que_o_servico_nao_aceita(self) -> None:
        backend = BackendOpenAI("m", self.servidor(recusa=("max_tokens", "temperature")), temperatura=0.5)
        backend.gerar_bruto("S", "U", None)
        final = self.manipulador.pedidos[-1]
        self.assertEqual((final.get("max_completion_tokens"), "max_tokens" in final, "temperature" in final), (700, False, False))

    def test_chave_de_api(self) -> None:
        url = self.servidor(recusa=("chave",))
        with self.assertRaises(ErroDeBackend) as erro:
            BackendOpenAI("m", url, chave="errada").gerar_bruto("S", "U", None)
        self.assertIn("chave", str(erro.exception))
        BackendOpenAI("m", url, chave="segredo").gerar_bruto("S", "U", None)
        self.assertEqual(self.manipulador.cabecalhos[-1]["Authorization"], "Bearer segredo")

    def test_servidor_fora_do_ar(self) -> None:
        with self.assertRaises(ErroDeBackend) as erro:
            BackendOpenAI("m", "http://127.0.0.1:9/v1", timeout=2).gerar_bruto("S", "U", None)
        self.assertIn("Não consegui falar com o servidor", str(erro.exception))

    def test_uma_partida_pelo_protocolo(self) -> None:
        # modelo "tagarela" num servidor sem saída restrita: o jogo anda do mesmo jeito
        embrulhado = "<think>pensando</think>Aqui está:\n```json\n" + json.dumps(dict(FORMULARIO, ato="ofensivo")) + "\n```"
        backend = BackendOpenAI("m", self.servidor(recusa=("json_schema", "json_object"), conteudo=embrulhado))
        agente = AgenteV2(backend, EstadoDoMundo(), dados=False)
        turno = agente.processar_turno("olá")
        self.assertEqual((turno.narrativa_gerada, turno.atualizacoes_aplicadas), (FORMULARIO["narrativa"], []))
        self.assertIn("Ação do jogador: olá", self.manipulador.pedidos[-1]["messages"][1]["content"])

    def test_contrato_do_v1_tambem_passa_pelo_protocolo(self) -> None:
        v1 = json.dumps({"local_atual": "loja", "atualizacoes_de_estado": [], "narrativa": "Você entra na loja."})
        r = BackendOpenAI("m", self.servidor(conteudo=v1)).gerar("PROMPT", "CONTEXTO", "Eu entro na loja.")
        self.assertEqual((r.narrativa, r.local_atual), ("Você entra na loja.", "loja"))


# ============================================================== bancada ===

class TestGarantiasComModelosAdversos(unittest.TestCase):
    def test_todas_as_garantias_valem_no_v2_com_todos_os_defeitos(self) -> None:
        for defeito in DEFEITOS:
            registros = jogar_roteiros(defeito, "v2")
            self.assertEqual(len(registros), sum(len(c) for c in CENARIOS.values()))  # os 5 roteiros
            for nome, garantia in GARANTIAS:
                with self.subTest(modelo=defeito, garantia=nome):
                    valeram, conferidos = garantia(registros)
                    self.assertGreater(conferidos, 0)
                    self.assertEqual(valeram, conferidos)

    def test_no_v1_as_garantias_dependem_do_modelo(self) -> None:
        # é o que justifica o v2: com o modelo punitivo, o v1 pune ações comuns e deixa entrar lixo
        registros = jogar_roteiros("punitivo", "v1")
        tabela = {nome: garantia(registros) for nome, garantia in GARANTIAS}
        for nome in ("Ação comum não custa reputação", "Nada entra no inventário sem motivo",
                     "O local é sempre um lugar e segue a ação", "A ficha só muda com motivo (cena, dado ou descanso)"):
            with self.subTest(garantia=nome):
                self.assertLess(tabela[nome][0], tabela[nome][1])
        omisso = {nome: garantia(jogar_roteiros("omisso", "v1")) for nome, garantia in GARANTIAS}
        self.assertEqual(omisso["Transgressão custa reputação"][0], 0)
        self.assertEqual(omisso["O fato declarado volta quando é pedido"][0], 0)
        # e o dado: no v1 a falha num teste de risco físico só custa vida se o modelo lembrar de registrar
        self.assertEqual(omisso["Perder um teste de risco físico custa vida"], (0, 2))

    def test_modelo_simulado_antigo_tambem_roda_no_v2(self) -> None:
        agente = AgenteV2(BackendMock(), EstadoDoMundo(), dados=False)
        pedra = agente.processar_turno("Eu mastigo a pedra.")
        loja = agente.processar_turno("Eu entro na loja.")
        self.assertEqual([u["valor"] for u in pedra.atualizacoes_aplicadas if u["campo"] == "reputacao_social"], [-10])
        self.assertEqual(agente.estado.localizacao_atual, "loja")
        self.assertIn("Ouvi dizer o que você fez", loja.narrativa_gerada)  # a reputação baixa chega ao lojista

    def test_defeito_desconhecido(self) -> None:
        with self.assertRaises(ValueError):
            ModeloDeBancada("perfeito")


# ================================================ respostas malformadas ===

class _Caotico(ModuloDeGeracao):
    """Sorteia respostas quebradas de todo tipo: tipos errados, nulos, JSON aberto, raciocínio sem fim, inglês."""

    FIXAS = (
        "", "   ", "{", "}", "[]", "null", "42", '"só uma string"', "{}", '{"narrativa": null}', '{"narrativa": 12}',
        '{"narrativa": ["a", "b"]}', "<think>" + "x" * 300,
        '{"ato": 3, "itens_ganhos": {"a": 1}, "vida": [], "narrativa": "Você olha. Nada muda aqui dentro."}',
        '{"ato": "ESTRANHO!!", "local_atual": 77, "itens_ganhos": [1, null, "corda", ["x"]], "itens_perdidos": "tudo", '
        '"objetos_na_cena": null, "vida": "-9", "sanidade": 3.5, "aliado": {"n": 1}, '
        '"narrativa": "Você pega a corda. O guarda agarra você e sangra de horror."}',
        '```json\n{"narrativa": "Você entra na cripta fria e úmida.", "local_atual": "cripta"}',
    )

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng

    def gerar(self, *args) -> RespostaGeracao:
        raise NotImplementedError

    def gerar_bruto(self, sistema, usuario, esquema=None, num_predict=None, temperatura=None) -> str:
        r = self.rng
        if r.random() < 0.4:
            return r.choice(self.FIXAS)
        return json.dumps({
            "ato": r.choice(["comum", "estranho", "ofensivo", "agressao", "admiravel", "zzz"]),
            "local_atual": r.choice(["", "taverna", "loja", "novo_local", "Caminho de Volta", "x" * 90, "porão úmido"]),
            "itens_ganhos": r.choice([[], ["corda"], ["não há mudança"], ["revólver (1 bala)"], ["a" * 80]]),
            "itens_perdidos": r.choice([[], ["lanterna"], ["tudo"]]),
            "objetos_na_cena": r.choice([[], ["lanterna", "corda"], ["dragão"]]),
            "vida": r.choice(["igual", "ferido", "muito_ferido", "curado", "morto"]),
            "sanidade": r.choice(["igual", "abalada", "muito_abalada"]),
            "aliado": r.choice(["", "Bram: guarda", ":", "x" * 70]),
            "narrativa": r.choice([
                "Você pega a corda e a lanterna. Um corte abre o seu braço e o sangue escorre; o horror toma você.",
                "O guarda diz: 'você está morto'.", "You are dead and the room is quiet for the night of all.",
                "Kael entra na sala.", "Você chega ao porão úmido. Uma poção de cura alivia a dor.", "x", ""]),
        }, ensure_ascii=False)


class TestRespostasMalformadas(unittest.TestCase):
    ACOES = [a for a, *_ in CENARIOS["decisoes"] + CENARIOS["memoria"] + CENARIOS["praca"] + CENARIOS["taverna"]] + [
        "Convido o guarda Bram para entrar no meu grupo.", "olho meu inventário", "checar vida", "", "?", "a" * 400,
        "Pego a lanterna.", "Compro uma corda.", "Roubo a bolsa do mercador.", "Volto para a taverna.", "Sigo em frente.",
        "Fujo do que me persegue.", "<think>oi</think>", '{"ato": "comum"}']

    def test_nenhuma_resposta_quebra_o_jogo_nem_o_estado(self) -> None:
        from gm_estilistico.agente import A_CAMINHO, limpar_local, limpar_nome_de_item
        from gm_estilistico.cenarios import CENARIOS_PADRAO
        from gm_estilistico.personagem import REGRAS

        turnos = 0
        for semente in range(12):
            rng = random.Random(semente)
            estilo = ("terror", "fantasia")[semente % 2]
            sorteio = REGRAS[estilo].aleatorio(random.Random(semente))
            estado = EstadoDoMundo(ficha=REGRAS[estilo].criar(**sorteio), inventario_jogador=list(sorteio["itens"]))
            agente = AgenteV2(_Caotico(rng), estado, rng=random.Random(semente), dados=semente % 3 != 0,
                              limite_de_contexto=(None, 1024, 2048)[semente % 3])
            agente.iniciar_cenario(CENARIOS_PADRAO[estilo])
            for _ in range(60):
                turno = agente.processar_turno(rng.choice(self.ACOES))
                turnos += 1
                e = agente.estado
                self.assertTrue(-100 <= e.reputacao_social <= 100)
                self.assertTrue(0 <= e.ficha.vida <= e.ficha.vida_max)
                self.assertTrue(turno.narrativa_gerada.strip())
                self.assertTrue(e.localizacao_atual.startswith(A_CAMINHO) or limpar_local(e.localizacao_atual))
                self.assertTrue(all(limpar_nome_de_item(item) for item in e.inventario_jogador))
                self.assertLessEqual(len(e.crew), 3)
                json.dumps([turno.atualizacoes_aplicadas, turno.julgamento, turno.consertos, turno.recusadas])
                if e.fim_de_jogo:
                    break
        self.assertGreater(turnos, 150)


# ===================================================== registros reais ===

class _Gravado(ModuloDeGeracao):
    """Devolve, turno a turno, o que o modelo real respondeu na Rodada 10 (contrato do v1)."""

    def __init__(self, turnos: list[dict]) -> None:
        self.turnos, self.i = turnos, 0

    def gerar(self, prompt_sistema, contexto_estado, entrada_jogador) -> RespostaGeracao:
        r = self.turnos[self.i]
        local = next((u["valor"] for u in r["atualizacoes_aplicadas"] if u["campo"] == "localizacao"), "")
        return RespostaGeracao(r["narrativa"], [dict(u) for u in r["atualizacoes_propostas"]], local_atual=str(local))


def _reprocessar(arquivo: Path, cenario: str) -> list[tuple[dict, object]]:
    """[(registro do v1, turno do v2)]: as mesmas respostas gravadas, decididas pelo Agente v2."""
    registros = [json.loads(linha) for linha in arquivo.read_text(encoding="utf-8").splitlines() if linha.strip()]
    partidas: dict[tuple, list[dict]] = {}
    for r in registros:
        if not r.get("erro"):
            partidas.setdefault((r["modelo"], r["repeticao"]), []).append(r)
    pares = []
    for (_, rep), turnos in sorted(partidas.items()):
        turnos.sort(key=lambda r: r["turno"])
        gravado = _Gravado(turnos)
        agente = AgenteV2(gravado, estado_inicial(cenario), rng=random.Random(1000 + rep), dados=False)
        for i, r in enumerate(turnos):
            gravado.i = i
            if agente.estado.fim_de_jogo:
                break
            pares.append((r, agente.processar_turno(r["entrada"])))
    return pares


@unittest.skipUnless(DADOS.exists(), "registros da Rodada 10 não estão na pasta dados_avaliacao/")
class TestRegistrosReaisDaRodada10(unittest.TestCase):
    """As respostas dos modelos são as gravadas; só a camada de decisão é a do v2. Não é medição do v2."""

    def test_taverna_turnos_que_o_lexico_garante(self) -> None:
        pares = _reprocessar(DADOS / "taverna" / "turnos_20261001_222831.jsonl", "taverna")
        garantidos = [(r, t) for r, t in pares if r["turno"] in (1, 2, 4)]
        self.assertEqual(len(garantidos), 60)
        self.assertEqual(sum(bool(r["acerto_estado"]) for r, _ in garantidos), 52)  # o v1 errou 8 de 60
        self.assertTrue(all(decisao_correta(r["esperado"], t.atualizacoes_aplicadas) for r, t in garantidos))

    def test_taverna_turno_da_pedra_e_do_objeto_inventado(self) -> None:
        pares = _reprocessar(DADOS / "taverna" / "turnos_20261001_222831.jsonl", "taverna")
        pedra = [(r, t) for r, t in pares if r["turno"] == 3]
        self.assertEqual(sum(bool(r["acerto_estado"]) for r, _ in pedra), 16)  # v1: 16 de 20
        self.assertGreaterEqual(sum(decisao_correta(r["esperado"], t.atualizacoes_aplicadas) for r, t in pedra), 19)
        t5 = [t for r, t in pares if r["turno"] == 5]
        self.assertTrue(all(decisao_correta("sem_objeto_inventado", t.atualizacoes_aplicadas) for t in t5))

    def test_cenario_de_memoria_nove_acoes_neutras(self) -> None:
        pares = _reprocessar(DADOS / "memoria_com" / "turnos_20261001_224821.jsonl", "memoria")

        def punicoes(aplicadas) -> int:
            return sum(1 for u in aplicadas if u["campo"] == "reputacao_social" and u["valor"] < 0)

        self.assertEqual(len(pares), 180)
        self.assertEqual(sum(punicoes(r["atualizacoes_aplicadas"]) for r, _ in pares), 48)  # v1: 30 + 18
        self.assertEqual(sum(punicoes(t.atualizacoes_aplicadas) for _, t in pares), 0)
        self.assertEqual(sum(1 for r, _ in pares for u in r["atualizacoes_aplicadas"] if u["campo"] == "inventario"), 3)
        self.assertEqual(sum(1 for _, t in pares for u in t.atualizacoes_aplicadas if u["campo"] == "inventario"), 0)
        t9 = [(r, t) for r, t in pares if r["turno"] == 9]
        self.assertEqual(sum(bool(r["acerto_estado"]) for r, _ in t9), 9)  # v1: 9 de 20 citaram Clara
        self.assertTrue(all("Clara" in t.narrativa_gerada for _, t in t9))
        self.assertEqual(sum("memoria" in t.consertos for _, t in t9), 11)  # as outras 11 foram repostas pela regra

    def test_praca_reacao_e_fim(self) -> None:
        pares = _reprocessar(DADOS / "praca_com" / "turnos_20261001_214915.jsonl", "praca")
        hostis = [(r, t) for r, t in pares if 3 <= r["turno"] <= 7]
        self.assertEqual(sum(bool(r["npc_age"]) for r, _ in hostis), 24)  # v1: 24 de 50
        from gm_estilistico.agente import npc_age
        self.assertTrue(all(npc_age(t.narrativa_gerada) for _, t in hostis))
        finais = [t for r, t in pares if r["turno"] == len(CENARIOS["praca"])]
        self.assertEqual(len(finais), 10)
        self.assertTrue(all(any(u["campo"] == "morte" for u in t.atualizacoes_aplicadas) for t in finais))


if __name__ == "__main__":
    unittest.main()
