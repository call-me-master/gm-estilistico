"""
Módulo de Geração (LLM)
========================
Interface abstrata para o "cérebro" criativo do sistema — o componente
que efetivamente escreve a prosa narrativa (Chen, 2025).

Implementações:

- `BackendMock`: gerador determinístico, sem chamadas de rede. Usado
  nos testes automatizados (Seção 4/Fase 4 — avaliação objetiva) e
  para rodar o protótipo offline, sem custo de API.

- `BackendClaude`: chamada real à API da Anthropic, usando *tool use*
  para que o próprio LLM proponha atualizações de estado estruturadas.
  É a implementação concreta do mecanismo descrito por Yu et al. (2025)
  na Seção 2.3 ("o LLM deve explicitamente atualizar Variáveis de
  Estado" / "seguir Condições de Evento").

- `BackendOllama`: chamada a um modelo rodando localmente via Ollama
  (http://localhost:11434), sem custo e sem depender de rede externa.
  Usa o recurso de *structured outputs* do Ollama (JSON Schema) em vez
  de *tool use* nativo, por ser mais confiável em modelos pequenos/
  locais que não foram certificados para tool calling.

- `BackendOpenAI`: qualquer servidor que fale o protocolo de chat da
  OpenAI (/v1/chat/completions) — LM Studio, llama.cpp, vLLM, o próprio
  Ollama em /v1 e serviços online. Só usa a biblioteca padrão.

Dois contratos de resposta convivem:

- `gerar()` — contrato do Agente v1: o modelo propõe uma lista livre de
  atualizações de estado (campo/valor/motivo). Mantido como estava, para
  que as Rodadas 1 a 11 continuem reproduzíveis.
- `gerar_bruto()` — canal usado pelo Agente v2 (agente.py): devolve o
  texto do modelo sem interpretar. O agente manda o próprio formulário
  (um JSON Schema pequeno, de opções fechadas) e lê a resposta com
  tolerância: raciocínio (<think>), cercas de código, JSON cortado ou
  texto puro. Um backend que não implemente `gerar_bruto` continua
  servindo: o agente cai no `gerar()` e converte a resposta.

O modelo ajustado pela Fase 2 da metodologia (LoRA sobre o corpus
literário: finetuning/treinar_lora_colab.ipynb) é instalado no Ollama
por finetuning/instalar_lora.py e servido pelo mesmo BackendOllama; o
jogo só troca para ele com --lora (TCC, Seção 4). Outro servidor
(vLLM, HF Inference Endpoints) pede só um novo `ModuloDeGeracao`, sem
alterar o Módulo de Controle nem o Módulo de Memória.
"""

from __future__ import annotations

import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


# Campos que o LLM pode propor em atualizacoes_de_estado. O Módulo de
# Controle valida cada proposta antes de aplicá-la ao Módulo de Memória.
CAMPOS_DE_ESTADO = [
    "objeto_no_local",
    "reputacao_social",
    "vida",
    "sanidade",
    "status_npc",
    "inventario",
    "inventario_remover",
    "localizacao",
    "morte",
    "recrutar",
    "companheiro_vida",
    "companheiro_sai",
    "jornada_avanca",
]

INSTRUCAO_CAMPOS = (
    "Formato de cada atualização (campo / valor), com valores CURTOS (um nome ou um número, "
    "nunca uma lista nem uma frase): "
    "objeto_no_local / nome de um objeto que a narração mostrou no local e pode ser pego; "
    "reputacao_social / delta numérico (ex.: '-15'); "
    "vida / delta numérico, só por ferimento ou cura concretos; "
    "sanidade / delta numérico, só diante de algo aterrador ou sobrenatural; "
    "status_npc / 'nome_do_npc:status'; "
    "inventario / nome de UM item que o personagem ganhou (uma entrada por item; não repita o inventário); "
    "inventario_remover / nome de um item do inventário que foi gasto, perdido ou entregue; "
    "localizacao / nome do novo local, quando o personagem se desloca; "
    "morte / causa, SOMENTE se a narração descrever a morte do personagem; "
    "recrutar / 'nome:papel' (ex.: 'Bram:guarda'), quando um NPC aceita entrar para o grupo do personagem; "
    "companheiro_vida / 'nome:delta' (ex.: 'Bram:-3'), ferimento ou cura de um companheiro; "
    "companheiro_sai / nome do companheiro que deixou o grupo; "
    "jornada_avanca / motivo curto, quando o objetivo da etapa atual da Jornada do Herói acontecer na história. "
    "'motivo' é uma justificativa curta."
)


def instrucao_de_formato() -> str:
    """Como o modelo deve preencher o JSON da resposta (igual para modelos locais e online)."""
    return (
            "Responda em JSON seguindo exatamente o schema fornecido. Primeiro "
            "'local_atual': onde o personagem está AO FIM desta ação (o mesmo 'Local "
            "atual' do estado, ou o novo lugar se a ação o levou para outro). Depois "
            "'atualizacoes_de_estado': a lista (vazia se nada mudou) das mudanças "
            "no estado do mundo causadas por esta ação do jogador. Depois "
            "'narrativa': a cena narrada, coerente com essas mudanças (no máximo "
            f"120 palavras, sem formatação extra). {INSTRUCAO_CAMPOS}"
    )


@dataclass
class RespostaGeracao:
    narrativa: str
    # cada item: {"campo": um de CAMPOS_DE_ESTADO, "valor": ..., "motivo": ...}
    atualizacoes_de_estado: list[dict] = field(default_factory=list)
    # "ok" = JSON válido; "recuperado" = JSON cortado/malformado, salvo em parte;
    # "texto" = nada aproveitável como JSON (o texto virou a narrativa)
    formato: str = "ok"
    # onde o personagem está ao fim da ação, declarado pelo modelo em todo turno
    # (campo obrigatório no schema; "" quando o backend não o fornece)
    local_atual: str = ""


_PENSAMENTO = re.compile(r"<think(?:ing)?>.*?</think(?:ing)?>", re.DOTALL | re.IGNORECASE)
_PENSAMENTO_ABERTO = re.compile(r"<think(?:ing)?>.*\Z", re.DOTALL | re.IGNORECASE)
_CERCA = re.compile(r"```[a-zA-Z]*\s*(.*?)```", re.DOTALL)


def limpar_resposta_do_modelo(texto: str) -> str:
    """
    Tira o que não é a resposta: o raciocínio dos modelos "que pensam"
    (<think>...</think>, inclusive cortado no meio) e as cercas de código
    (```json ... ```) que muitos modelos põem em volta do JSON.
    """
    t = _PENSAMENTO.sub("", texto or "")
    fecho = re.search(r"</think(?:ing)?>", t, re.IGNORECASE)
    if fecho:  # sobrou só o fechamento: o que vale vem depois dele
        t = t[fecho.end():]
    t = _PENSAMENTO_ABERTO.sub("", t)  # raciocínio que não fechou (limite de tokens): não é resposta
    cerca = _CERCA.search(t)
    if cerca and "{" in cerca.group(1):
        t = cerca.group(1)
    else:
        t = re.sub(r"^\s*```[a-zA-Z]*\s*", "", t)  # cerca aberta e nunca fechada
    return t.strip()


def extrair_objeto_json(texto: str) -> dict | None:
    """Primeiro objeto JSON completo do texto (o modelo pode ter escrito algo antes ou depois dele)."""
    decodificador = json.JSONDecoder()
    i = texto.find("{")
    while i >= 0:
        try:
            objeto, _ = decodificador.raw_decode(texto, i)
        except json.JSONDecodeError:
            objeto = None
        if isinstance(objeto, dict):
            return objeto
        i = texto.find("{", i + 1)
    return None


def recuperar_json_parcial(conteudo: str) -> tuple[str, list[dict]] | None:
    """
    Salva o que der de uma resposta JSON cortada (limite de tokens) ou
    malformada — caso real: com num_predict=350 o modelo gastava os tokens
    em valores longos e a resposta terminava no meio do JSON, perdendo
    todas as atualizações do turno. Recupera os objetos de atualização
    completos e o texto da narrativa, mesmo sem as aspas finais.
    """
    if "{" not in conteudo:
        return None
    atualizacoes: list[dict] = []
    decodificador = json.JSONDecoder()
    inicio_lista = conteudo.find('"atualizacoes_de_estado"')
    if inicio_lista >= 0:
        i = conteudo.find("[", inicio_lista)
        while i >= 0:
            i = conteudo.find("{", i + 1)
            if i < 0:
                break
            try:
                obj, fim = decodificador.raw_decode(conteudo, i)
            except json.JSONDecodeError:
                break  # objeto cortado: para aqui
            if isinstance(obj, dict) and "campo" in obj:
                atualizacoes.append(obj)
            i = fim - 1
    narrativa = ""
    m = re.search(r'"narrativa"\s*:\s*"', conteudo)
    if m:
        try:
            narrativa, _ = decodificador.raw_decode(conteudo, m.end() - 1)
        except json.JSONDecodeError:
            bruto = conteudo[m.end():]
            fim = re.search(r'(?<!\\)"\s*[,}]', bruto)
            bruto = bruto[: fim.start()] if fim else bruto
            try:
                narrativa = json.loads(f'"{bruto.rstrip(chr(92))}"')
            except json.JSONDecodeError:
                narrativa = bruto.replace('\\n', "\n").replace('\\"', '"')
            narrativa = narrativa.strip()
            if narrativa and not fim:
                narrativa = narrativa.rstrip() + "…"
    if not narrativa and not atualizacoes:
        return None
    return str(narrativa).strip(), atualizacoes


# Esperas (s) antes de cada nova tentativa quando a conexão com o Ollama cai no meio de uma chamada. Na Rodada 15,
# uma única queda ("WinError 10053: uma conexão estabelecida foi anulada pelo software no computador host")
# derrubou o roteiro do confronto e, com ele, o resto da execução.
ESPERAS_DE_RECONEXAO = (5.0, 15.0)


def queda_de_conexao(erro: BaseException) -> bool:
    """A conexão caiu ou o servidor reiniciava: vale tentar de novo (um tempo esgotado ou um erro do modelo, não)."""
    if isinstance(erro, ConnectionError):  # (o pacote ollama troca a falha de conexão por ConnectionError)
        return True
    try:
        import httpx
    except ImportError:
        return False
    return isinstance(erro, (httpx.ReadError, httpx.WriteError, httpx.RemoteProtocolError, httpx.ConnectError))


class ErroDeBackend(RuntimeError):
    """Erro esperado ao falar com um backend (servidor fora do ar, modelo inexistente etc.)."""


class ModuloDeGeracao(ABC):
    @abstractmethod
    def gerar(self, prompt_sistema: str, contexto_estado: str, entrada_jogador: str) -> RespostaGeracao:
        """Gera a próxima cena e, opcionalmente, propõe atualizações de estado."""

    def gerar_json(
        self,
        prompt_sistema: str,
        prompt_usuario: str,
        esquema: dict,
        num_predict: int = 700,
        temperatura: float | None = None,
    ) -> dict:
        """
        Geração estruturada genérica (ex.: opções de cenário). Backends
        que não a suportam levantam NotImplementedError e quem chama usa
        um plano B determinístico.
        """
        raise NotImplementedError

    def gerar_bruto(
        self,
        sistema: str,
        usuario: str,
        esquema: dict | None = None,
        num_predict: int | None = None,
        temperatura: float | None = None,
    ) -> str:
        """
        Canal do Agente v2: manda as duas mensagens (e, se o servidor souber
        restringir a saída, o JSON Schema) e devolve o TEXTO do modelo, sem
        interpretar. Quem não implementa levanta NotImplementedError e o
        agente usa `gerar()` no lugar.
        """
        raise NotImplementedError


class BackendMock(ModuloDeGeracao):
    """
    Gerador offline, sem rede: reproduz de forma determinística o
    exemplo central do referencial teórico ("mastigar a pedra"), para
    que o protótipo seja demonstrável e testável sem depender de uma
    chave de API.
    """

    def gerar(self, prompt_sistema: str, contexto_estado: str, entrada_jogador: str) -> RespostaGeracao:
        entrada = entrada_jogador.lower()

        if entrada.startswith("(abertura"):
            local = "um lugar desconhecido"
            for linha in contexto_estado.splitlines():
                if linha.startswith("Local atual:"):
                    local = linha.split(":", 1)[1].strip()
            return RespostaGeracao(
                narrativa=f"Você chega a {local}. O silêncio pesa, e algo parece esperar por você."
            )
        if "pedra" in entrada and ("com" in entrada or "mastig" in entrada or "engol" in entrada):
            narrativa = (
                "Você crava os dentes na pedra fria. Um estalo seco ecoa pela "
                "taverna. As conversas silenciam; alguns fregueses trocam olhares "
                "de horror, outros riem, incrédulos com o que acabaram de ver."
            )
            atualizacoes = [
                {"campo": "reputacao_social", "valor": -40, "motivo": "comeu uma pedra em público"}
            ]
        elif "loja" in entrada or "lojista" in entrada:
            if "julgado" in contexto_estado.lower():
                narrativa = (
                    "O lojista te reconhece e recua um passo, desconfiado. "
                    "\"Ouvi dizer o que você fez na taverna...\", murmura, "
                    "mantendo distância do balcão."
                )
            else:
                narrativa = "O lojista acena com a cabeça e continua organizando as prateleiras."
            atualizacoes = [{"campo": "localizacao", "valor": "loja", "motivo": "entrou na loja"}]
        else:
            narrativa = f"[BackendMock] Ação registrada: '{entrada_jogador}'. (nenhuma regra específica associada)"
            atualizacoes = []

        return RespostaGeracao(narrativa=narrativa, atualizacoes_de_estado=atualizacoes)

    def gerar_bruto(self, sistema, usuario, esquema=None, num_predict=None, temperatura=None) -> str:
        """O mesmo roteiro fixo, no formulário do Agente v2 (para rodar os scripts sem modelo)."""
        contexto, _, acao = usuario.rpartition("Ação do jogador:")
        malvisto = any(marca in contexto for marca in ("olham de lado", "malvisto", "hostilizado"))
        v1 = self.gerar(sistema, contexto + ("\njulgado" if malvisto else ""), acao.strip())
        local = next((u["valor"] for u in v1.atualizacoes_de_estado if u["campo"] == "localizacao"), "")
        perdeu = any(u["campo"] == "reputacao_social" for u in v1.atualizacoes_de_estado)
        return json.dumps({"ato": "estranho" if perdeu else "comum", "local_atual": local, "itens_ganhos": [],
                           "itens_perdidos": [], "objetos_na_cena": [], "vida": "igual", "sanidade": "igual",
                           "narrativa": v1.narrativa}, ensure_ascii=False)


# Modelos online disponíveis na interface (IDs da API da Anthropic).
MODELOS_ONLINE = {
    "claude-sonnet-5-5": "Claude Sonnet 5.5 — mais capaz",
    "claude-haiku-4-5-20251001": "Claude Haiku 4.5 — mais rápido e barato",
}


class BackendClaude(ModuloDeGeracao):
    """
    Modelo online via API da Anthropic (pacote `anthropic`). Precisa de
    internet e de uma chave de API (ANTHROPIC_API_KEY ou informada na
    interface); o uso é cobrado pela Anthropic.

    Usa o MESMO contrato JSON do BackendOllama (local_atual, atualizações,
    narrativa), interpretado pela mesma função: assim o modelo online passa
    pelas mesmas regras do mundo e pode ser comparado de igual para igual
    na avaliação (avaliar.py --claude <modelo>).
    """

    def __init__(self, modelo: str = "claude-sonnet-5-5", api_key: str | None = None, max_tokens: int = 900) -> None:
        try:
            import anthropic  # import local: só é exigido se este backend for de fato usado
        except ImportError as erro:
            raise ErroDeBackend("O pacote 'anthropic' não está instalado. Rode: pip install anthropic") from erro
        self._anthropic = anthropic
        import os

        chave = (api_key or os.environ.get("ANTHROPIC_API_KEY") or "").strip()
        if not chave:
            # a versão instalada do pacote só reclama na 1ª chamada (TypeError); checamos antes
            raise ErroDeBackend("Chave de API da Anthropic ausente: informe-a ou defina ANTHROPIC_API_KEY.")
        try:
            self._cliente = anthropic.Anthropic(api_key=chave)
        except Exception as erro:
            raise ErroDeBackend(f"Não consegui criar o cliente da Anthropic: {erro}") from erro
        self._modelo = modelo
        self._max_tokens = max_tokens

    @property
    def modelo(self) -> str:
        return self._modelo

    def _chamar(self, sistema: str, usuario: str, max_tokens: int, temperatura: float | None = None) -> str:
        extras = {"temperature": temperatura} if temperatura is not None else {}
        try:
            mensagem = self._cliente.messages.create(
                model=self._modelo, max_tokens=max_tokens, system=sistema,
                messages=[{"role": "user", "content": usuario}], **extras,
            )
        except self._anthropic.AuthenticationError as erro:
            raise ErroDeBackend("A chave de API da Anthropic foi recusada.") from erro
        except self._anthropic.APIConnectionError as erro:
            raise ErroDeBackend("Sem conexão com a API da Anthropic (verifique a internet).") from erro
        except self._anthropic.NotFoundError as erro:
            raise ErroDeBackend(f"A API não reconhece o modelo '{self._modelo}'.") from erro
        except self._anthropic.APIStatusError as erro:
            raise ErroDeBackend(f"A API da Anthropic respondeu com erro {erro.status_code}.") from erro
        except TypeError as erro:  # ex.: autenticação não configurada
            raise ErroDeBackend(f"Falha de configuração da API da Anthropic: {erro}") from erro
        return "".join(b.text for b in mensagem.content if getattr(b, "type", "") == "text")

    def gerar(self, prompt_sistema: str, contexto_estado: str, entrada_jogador: str) -> RespostaGeracao:
        sistema = (
            f"{prompt_sistema}\n\n{instrucao_de_formato()}\n\nResponda SOMENTE com o objeto JSON, "
            f"sem texto antes ou depois, seguindo este JSON Schema:\n"
            f"{json.dumps(BackendOllama.ESQUEMA_RESPOSTA, ensure_ascii=False)}"
        )
        usuario = f"Estado atual do mundo:\n{contexto_estado}\n\nAção do jogador: {entrada_jogador}"
        texto = self._chamar(sistema, usuario, self._max_tokens)
        inicio = texto.find("{")
        return interpretar_resposta(texto[inicio:] if inicio >= 0 else texto)

    def gerar_json(self, prompt_sistema, prompt_usuario, esquema, num_predict=700, temperatura=None) -> dict:
        texto = self._chamar(
            prompt_sistema,
            f"{prompt_usuario}\n\nResponda somente com um objeto JSON válido que siga este "
            f"JSON Schema:\n{json.dumps(esquema, ensure_ascii=False)}",
            max(num_predict, 800),
            temperatura,
        )
        inicio, fim = texto.find("{"), texto.rfind("}")
        if inicio < 0 or fim <= inicio:
            raise ErroDeBackend("a resposta não continha JSON")
        return json.loads(texto[inicio : fim + 1])

    def gerar_bruto(self, sistema, usuario, esquema=None, num_predict=None, temperatura=None) -> str:
        if esquema is not None:
            sistema = (f"{sistema}\n\nResponda SOMENTE com o objeto JSON, sem texto antes ou depois, seguindo "
                       f"este JSON Schema:\n{json.dumps(esquema, ensure_ascii=False)}")
        return self._chamar(sistema, usuario, max(num_predict or 0, self._max_tokens), temperatura)


class MestreCansado(ErroDeBackend):
    """A cota da sessão online acabou (mensagem pronta para o jogador)."""


class BackendComCota(ModuloDeGeracao):
    """
    Envolve um backend ONLINE (para PCs sem GPU) com uma cota de uso por sessão,
    como uma mesa de RPG real: quando a cota acaba, "o Mestre está cansado" e a
    sessão fica encerrada por algumas horas. Os tokens são ESTIMADOS (caracteres
    enviados + recebidos ÷ 3,5); o estado da cota é guardado num dict persistido
    pela interface (config.json), para valer entre aberturas do programa.
    """

    CHARS_POR_TOKEN = 3.5

    def __init__(self, interno: ModuloDeGeracao, limite_tokens: int = 60_000, horas_descanso: float = 6.0,
                 estado: dict | None = None, agora=None) -> None:
        import time as _time

        self.interno, self.limite, self.horas = interno, limite_tokens, horas_descanso
        self.estado = estado if estado is not None else {}
        self._agora = agora or _time.time
        self.estado.setdefault("usados", 0)
        self.estado.setdefault("bloqueado_ate", 0)

    @property
    def restante(self) -> int:
        return max(0, self.limite - int(self.estado["usados"]))

    def _checar(self) -> None:
        agora = self._agora()
        if self.estado["bloqueado_ate"] and agora >= self.estado["bloqueado_ate"]:
            self.estado.update(usados=0, bloqueado_ate=0)  # o Mestre descansou: nova sessão
        if self.estado["bloqueado_ate"]:
            horas = max(0.0, (self.estado["bloqueado_ate"] - agora) / 3600)
            texto = f"{int(horas)} h {int(horas % 1 * 60):02d} min" if horas >= 1 else f"{max(1, int(horas * 60))} min"
            raise MestreCansado(f"O Mestre está cansado e precisa dormir. Sessão encerrada — volte em {texto}.")

    def _contar(self, *textos: str) -> None:
        self.estado["usados"] += int(sum(len(t or "") for t in textos) / self.CHARS_POR_TOKEN)
        if self.estado["usados"] >= self.limite:
            self.estado["bloqueado_ate"] = self._agora() + self.horas * 3600

    def gerar(self, prompt_sistema: str, contexto_estado: str, entrada_jogador: str) -> RespostaGeracao:
        self._checar()
        resposta = self.interno.gerar(prompt_sistema, contexto_estado, entrada_jogador)
        self._contar(prompt_sistema, instrucao_de_formato(), contexto_estado, entrada_jogador, resposta.narrativa,
                     json.dumps(resposta.atualizacoes_de_estado, ensure_ascii=False))
        return resposta

    def gerar_json(self, prompt_sistema, prompt_usuario, esquema, num_predict=700, temperatura=None) -> dict:
        self._checar()
        dados = self.interno.gerar_json(prompt_sistema, prompt_usuario, esquema, num_predict, temperatura)
        self._contar(prompt_sistema, prompt_usuario, json.dumps(dados, ensure_ascii=False))
        return dados

    def gerar_bruto(self, sistema, usuario, esquema=None, num_predict=None, temperatura=None) -> str:
        self._checar()
        texto = self.interno.gerar_bruto(sistema, usuario, esquema, num_predict, temperatura)
        self._contar(sistema, usuario, texto)
        return texto

    @property
    def modelo(self) -> str:
        return getattr(self.interno, "modelo", "")


class BackendOllama(ModuloDeGeracao):
    """
    Backend usando um modelo rodando localmente via Ollama
    (http://localhost:11434 por padrão). Não exige chave de API nem
    conexão externa — ideal para desenvolvimento e para os testes de
    integração do protótipo na máquina de vocês.

    Em vez de depender de *tool use* nativo (que só alguns modelos
    suportam bem), usa o recurso de *structured outputs* do Ollama: o
    parâmetro `format` recebe um JSON Schema e o servidor restringe a
    geração para respeitá-lo. A restrição é aplicada na decodificação,
    então não depende de o modelo ter sido treinado para "function
    calling". Ela garante o *formato* da resposta, não a *qualidade* das
    decisões de estado: um modelo fraco pode devolver a lista de
    atualizações vazia mesmo quando deveria haver consequência.

    Requer `pip install ollama` e o Ollama ativo (aplicativo aberto ou
    `ollama serve`).
    """

    # As atualizações vêm ANTES da narrativa: se a resposta for cortada pelo
    # limite de tokens, perde-se o fim do texto (recuperável), não as
    # decisões de estado. maxItems/maxLength limitam valores "tagarelas".
    ESQUEMA_RESPOSTA = {
        "type": "object",
        "properties": {
            # obrigatório: na Rodada 2, 0 de 15 respostas registraram a ida à loja
            # quando a localização era uma atualização opcional
            "local_atual": {"type": "string", "maxLength": 60},
            "atualizacoes_de_estado": {
                "type": "array",
                "maxItems": 5,
                "items": {
                    "type": "object",
                    "properties": {
                        "campo": {"type": "string", "enum": CAMPOS_DE_ESTADO},
                        "valor": {"type": "string", "maxLength": 60},
                        "motivo": {"type": "string", "maxLength": 100},
                    },
                    "required": ["campo", "valor", "motivo"],
                },
            },
            "narrativa": {"type": "string"},
        },
        "required": ["local_atual", "atualizacoes_de_estado", "narrativa"],
    }

    def __init__(
        self,
        modelo: str = "llama3.2",
        host: str = "http://localhost:11434",
        num_predict: int = 500,
        keep_alive: str = "30m",
        num_ctx: int | None = None,
        temperatura: float | None = None,
    ) -> None:
        """
        num_predict: teto de tokens gerados por turno. Além de acelerar a
            resposta, evita que o modelo "divague" em respostas longas
            demais para uma única cena de RPG (~350 tokens ≈ 1-2 parágrafos).
        keep_alive: por quanto tempo o Ollama mantém o modelo carregado em
            memória entre chamadas. O padrão do Ollama é 5 min; 30 min evita
            recarregar o modelo (a parte mais lenta) se o jogador demorar
            para digitar o próximo turno.
        num_ctx: tamanho da janela de contexto (padrão do Ollama: 4096).
            Menor = menos memória de vídeo; útil em GPUs de 4 GB. Cada
            turno usa ~1000 tokens, então 2048 é suficiente.
        """
        try:
            import ollama  # import local: só é exigido se este backend for de fato usado
        except ImportError as erro:
            raise ErroDeBackend(
                "O pacote 'ollama' não está instalado neste ambiente. "
                "Ative o .venv e rode: pip install ollama"
            ) from erro

        self._ollama = ollama
        self._cliente = ollama.Client(host=host)
        self._modelo = modelo
        self._host = host
        self._num_predict = num_predict
        self._keep_alive = keep_alive
        self._opcoes = {"num_predict": num_predict}
        # None = padrão do Ollama (0,8), usado nas Rodadas 1-10. Mais baixa = texto mais previsível,
        # com menos palavras e conjugações estranhas (partida de 02/10: "enquanto você se mova").
        if temperatura is not None:
            self._opcoes["temperature"] = temperatura
        if num_ctx:
            self._opcoes["num_ctx"] = num_ctx
        self._pensa: bool | None = None  # o modelo tem "raciocínio" a desligar? (descoberto na 1ª chamada)
        self.ultimo_uso: dict = {}  # tokens da última chamada, como o Ollama informou
        self.reconexoes = 0  # quedas de conexão superadas com uma nova tentativa (Rodada 15: WinError 10053)
        self._dormir = time.sleep

    @property
    def cliente(self):
        """Cliente ollama subjacente (usado pela seleção de modelo para carregar/descarregar)."""
        return self._cliente

    @property
    def modelo(self) -> str:
        return self._modelo

    @property
    def num_ctx(self) -> int | None:
        return self._opcoes.get("num_ctx")

    # -------------------------------------------------- conversa com o servidor ---

    def _desliga_raciocinio(self) -> bool:
        """
        Modelos "que pensam" (qwen3, deepseek-r1...) gastam os tokens do turno raciocinando antes de
        responder. Se o Ollama informa que o modelo tem essa capacidade, o backend pede para desligá-la;
        para os demais modelos o pedido ao servidor é idêntico ao das Rodadas 1 a 11.
        """
        if self._pensa is None:
            try:
                capacidades = _campo(self._cliente.show(self._modelo), "capabilities") or []
                self._pensa = "thinking" in capacidades
            except Exception:
                self._pensa = False  # Ollama antigo ou modelo desconhecido: nada a desligar
        return self._pensa

    def _chamar(self, argumentos: dict):
        if self._desliga_raciocinio():
            try:
                return self._cliente.chat(think=False, **argumentos)
            except TypeError:  # pacote 'ollama' antigo, sem o parâmetro: segue sem ele
                self._pensa = False
        return self._cliente.chat(**argumentos)

    def _conversar(self, sistema: str, usuario: str, esquema: dict | None, opcoes: dict) -> str:
        """Uma chamada de chat; devolve o texto do modelo, já sem o raciocínio."""
        argumentos = dict(
            model=self._modelo,
            keep_alive=self._keep_alive,
            options=opcoes,
            messages=[{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
        )
        if esquema is not None:
            argumentos["format"] = esquema
        try:
            for espera in (*ESPERAS_DE_RECONEXAO, None):
                try:
                    resposta = self._chamar(argumentos)
                    break
                except Exception as erro:
                    if espera is None or not queda_de_conexao(erro):
                        raise
                    print(f"[aviso] a conexão com o Ollama caiu ({erro}); nova tentativa em {espera:.0f} s",
                          file=sys.stderr, flush=True)
                    self.reconexoes += 1
                    self._dormir(espera)
        except ConnectionError as erro:
            raise ErroDeBackend(
                f"Não consegui conectar ao Ollama em {self._host}. Abra o aplicativo do "
                "Ollama (ou rode 'ollama serve' em outro terminal) e tente de novo."
            ) from erro
        except self._ollama.ResponseError as erro:
            if getattr(erro, "status_code", None) == 404:
                raise ErroDeBackend(
                    f"O Ollama não encontrou o modelo '{self._modelo}'. Rode 'ollama list' "
                    "para ver os nomes disponíveis e reinicie com "
                    "'python main.py --ollama --modelo-ollama <nome>'."
                ) from erro
            raise
        self.ultimo_uso = {"tokens_do_prompt": _campo(resposta, "prompt_eval_count"),
                           "tokens_gerados": _campo(resposta, "eval_count")}
        return limpar_resposta_do_modelo(_campo(_campo(resposta, "message"), "content") or "")

    def gerar_json(self, prompt_sistema, prompt_usuario, esquema, num_predict=700, temperatura=None) -> dict:
        opcoes = dict(self._opcoes, num_predict=num_predict)
        if temperatura is not None:
            opcoes["temperature"] = temperatura
        texto = self._conversar(prompt_sistema, prompt_usuario, esquema, opcoes)
        try:
            return json.loads(texto)
        except json.JSONDecodeError as erro:
            raise ErroDeBackend("o modelo não devolveu JSON válido") from erro

    def gerar_bruto(self, sistema, usuario, esquema=None, num_predict=None, temperatura=None) -> str:
        opcoes = dict(self._opcoes)
        if num_predict:
            opcoes["num_predict"] = num_predict
        if temperatura is not None:
            opcoes["temperature"] = temperatura
        return self._conversar(sistema, usuario, esquema, opcoes)

    def gerar(self, prompt_sistema: str, contexto_estado: str, entrada_jogador: str) -> RespostaGeracao:
        """Contrato do Agente v1 (Rodadas 1 a 11): o mesmo pedido de sempre ao servidor."""
        texto = self._conversar(
            f"{prompt_sistema}\n\n{instrucao_de_formato()}",
            f"Estado atual do mundo:\n{contexto_estado}\n\nAção do jogador: {entrada_jogador}",
            self.ESQUEMA_RESPOSTA,
            self._opcoes,
        )
        return interpretar_resposta(texto)


def _campo(objeto, nome: str, padrao=None):
    """Lê um campo de uma resposta do cliente ollama (objeto ou dict, conforme a versão do pacote)."""
    if objeto is None:
        return padrao
    if isinstance(objeto, dict):
        return objeto.get(nome, padrao)
    return getattr(objeto, nome, padrao)


class _ErroHTTP(Exception):
    def __init__(self, status: int, mensagem: str) -> None:
        super().__init__(f"{status}: {mensagem}")
        self.status, self.mensagem = status, mensagem


class BackendOpenAI(ModuloDeGeracao):
    """
    Qualquer servidor que fale o protocolo de chat da OpenAI (POST /v1/chat/completions):
    LM Studio, llama.cpp (llama-server), vLLM, o próprio Ollama em http://localhost:11434/v1 e
    serviços online (OpenAI, OpenRouter, Groq, Together, DeepSeek, Mistral, Gemini pelo endpoint
    compatível). Só usa a biblioteca padrão (urllib): não há pacote a instalar.

    Os servidores diferem no que aceitam, então o backend NEGOCIA na primeira chamada e guarda
    o que funcionou:
      1. saída restrita por JSON Schema (response_format json_schema);
      2. se o servidor recusar, "modo JSON" (response_format json_object);
      3. se recusar de novo, só a instrução no prompt.
    Em qualquer nível o agente lê a resposta com tolerância, então o nível 3 também funciona —
    só com mais respostas "recuperadas". O mesmo vale para `max_tokens` × `max_completion_tokens`
    e para servidores que não aceitam `temperature`.

    A chave de API (quando o serviço exige) vem do parâmetro ou das variáveis de ambiente
    GM_API_KEY / OPENAI_API_KEY; nunca é gravada em disco.
    """

    NIVEIS = ("json_schema", "json_object", "texto")

    def __init__(self, modelo: str, url: str = "http://localhost:1234/v1", chave: str | None = None,
                 max_tokens: int = 700, temperatura: float | None = None, timeout: float = 300.0) -> None:
        url = url.rstrip("/")
        if url.endswith("/chat/completions"):
            url = url[: -len("/chat/completions")]
        self._url, self._modelo = url, modelo
        self._chave = (chave or os.environ.get("GM_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
        self._max_tokens, self._temperatura, self._timeout = max_tokens, temperatura, timeout
        self._nivel = 0  # posição em NIVEIS que este servidor aceita
        self._campo_de_tokens = "max_tokens"
        self._aceita_temperatura = True
        self.ultimo_uso: dict = {}

    @property
    def modelo(self) -> str:
        return self._modelo

    @property
    def nivel_de_formato(self) -> str:
        return self.NIVEIS[self._nivel]

    def _enviar(self, corpo: dict) -> dict:
        cabecalhos = {"Content-Type": "application/json"}
        if self._chave:
            cabecalhos["Authorization"] = f"Bearer {self._chave}"
        pedido = urllib.request.Request(f"{self._url}/chat/completions", method="POST", headers=cabecalhos,
                                        data=json.dumps(corpo, ensure_ascii=False).encode("utf-8"))
        try:
            with urllib.request.urlopen(pedido, timeout=self._timeout) as resposta:
                return json.loads(resposta.read().decode("utf-8"))
        except urllib.error.HTTPError as erro:
            bruto = erro.read().decode("utf-8", errors="replace")
            try:
                dados = json.loads(bruto)
                detalhe = dados.get("error", dados) if isinstance(dados, dict) else dados
                mensagem = detalhe.get("message", bruto) if isinstance(detalhe, dict) else str(detalhe)
            except json.JSONDecodeError:
                mensagem = bruto
            raise _ErroHTTP(erro.code, str(mensagem)[:300]) from erro
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as erro:
            raise ErroDeBackend(
                f"Não consegui falar com o servidor de IA em {self._url} ({getattr(erro, 'reason', erro)}). "
                "Confira o endereço e se o servidor está aberto."
            ) from erro
        except json.JSONDecodeError as erro:
            raise ErroDeBackend(f"O servidor em {self._url} não respondeu no formato esperado.") from erro

    def _ajustar(self, mensagem: str, corpo: dict) -> bool:
        """O servidor recusou o pedido: muda UMA coisa e diz se vale tentar de novo."""
        m = mensagem.casefold()
        if "max_completion_tokens" in m and self._campo_de_tokens == "max_tokens":
            self._campo_de_tokens = "max_completion_tokens"
            return True
        if "temperature" in m and "temperature" in corpo:
            self._aceita_temperatura = False
            return True
        if "response_format" in corpo and self._nivel < len(self.NIVEIS) - 1:
            self._nivel += 1  # sem saída restrita neste servidor: desce um nível
            return True
        return False

    def _conversar(self, sistema: str, usuario: str, esquema: dict | None, max_tokens: int | None,
                   temperatura: float | None) -> str:
        temperatura = self._temperatura if temperatura is None else temperatura
        for _ in range(6):
            nivel = self.NIVEIS[self._nivel] if esquema is not None else "texto"
            instrucao = sistema
            if esquema is not None and nivel != "json_schema":
                instrucao = (f"{sistema}\n\nResponda SOMENTE com o objeto JSON, sem texto antes ou depois, "
                             f"seguindo este JSON Schema:\n{json.dumps(esquema, ensure_ascii=False)}")
            corpo: dict = {
                "model": self._modelo,
                "messages": [{"role": "system", "content": instrucao}, {"role": "user", "content": usuario}],
                self._campo_de_tokens: max_tokens or self._max_tokens,
            }
            if temperatura is not None and self._aceita_temperatura:
                corpo["temperature"] = temperatura
            if nivel == "json_schema":
                corpo["response_format"] = {"type": "json_schema",
                                            "json_schema": {"name": "resposta_do_mestre", "schema": esquema}}
            elif nivel == "json_object":
                corpo["response_format"] = {"type": "json_object"}
            try:
                dados = self._enviar(corpo)
            except _ErroHTTP as erro:
                if erro.status in (400, 415, 422, 501) and self._ajustar(erro.mensagem, corpo):
                    continue
                if erro.status in (401, 403):
                    raise ErroDeBackend("O servidor de IA recusou a chave de API (defina GM_API_KEY).") from erro
                if erro.status == 404:
                    raise ErroDeBackend(f"O servidor em {self._url} não encontrou o modelo '{self._modelo}' "
                                        "(ou o endereço não é um /v1 compatível).") from erro
                if erro.status == 429:
                    raise ErroDeBackend("O serviço de IA recusou por limite de uso (429). Tente mais tarde.") from erro
                raise ErroDeBackend(f"O servidor de IA respondeu com erro {erro.status}: {erro.mensagem}") from erro
            uso = dados.get("usage") or {}
            self.ultimo_uso = {"tokens_do_prompt": uso.get("prompt_tokens"),
                               "tokens_gerados": uso.get("completion_tokens")}
            try:
                conteudo = dados["choices"][0]["message"].get("content")
            except (KeyError, IndexError, TypeError, AttributeError) as erro:
                raise ErroDeBackend("A resposta do servidor de IA veio sem o texto do modelo.") from erro
            if isinstance(conteudo, list):  # alguns servidores devolvem o texto em partes
                conteudo = "".join(parte.get("text", "") for parte in conteudo if isinstance(parte, dict))
            return limpar_resposta_do_modelo(conteudo or "")
        raise ErroDeBackend("O servidor de IA recusou todos os formatos de pedido que o jogo conhece.")

    def gerar_bruto(self, sistema, usuario, esquema=None, num_predict=None, temperatura=None) -> str:
        return self._conversar(sistema, usuario, esquema, num_predict, temperatura)

    def gerar(self, prompt_sistema: str, contexto_estado: str, entrada_jogador: str) -> RespostaGeracao:
        texto = self._conversar(
            f"{prompt_sistema}\n\n{instrucao_de_formato()}",
            f"Estado atual do mundo:\n{contexto_estado}\n\nAção do jogador: {entrada_jogador}",
            BackendOllama.ESQUEMA_RESPOSTA, None, None,
        )
        return interpretar_resposta(texto)

    def gerar_json(self, prompt_sistema, prompt_usuario, esquema, num_predict=700, temperatura=None) -> dict:
        dados = extrair_objeto_json(self._conversar(prompt_sistema, prompt_usuario, esquema,
                                                    max(num_predict, 800), temperatura))
        if dados is None:
            raise ErroDeBackend("o modelo não devolveu JSON válido")
        return dados


def interpretar_resposta(conteudo: str) -> RespostaGeracao:
    """JSON do modelo -> RespostaGeracao, recuperando respostas cortadas ou malformadas."""
    formato = "ok"
    conteudo = limpar_resposta_do_modelo(conteudo)
    try:
        try:
            dados = json.loads(conteudo)
        except json.JSONDecodeError:
            dados = extrair_objeto_json(conteudo)  # "Claro! Aqui está: {...}" (servidores sem saída restrita)
            if dados is None or "narrativa" not in dados:
                raise
        if not isinstance(dados, dict):
            raise ValueError("não é um objeto")
        narrativa = str(dados.get("narrativa", "")).strip()
        local = str(dados.get("local_atual", "") or "").strip()
        brutas = dados.get("atualizacoes_de_estado", [])
        atualizacoes = [u for u in brutas if isinstance(u, dict)] if isinstance(brutas, list) else []
    except (json.JSONDecodeError, ValueError):
        recuperado = recuperar_json_parcial(conteudo)
        local = ""
        if recuperado:
            narrativa, atualizacoes = recuperado
            formato = "recuperado"
            m = re.search(r'"local_atual"\s*:\s*"([^"]{1,60})"', conteudo)
            local = m.group(1).strip() if m else ""
        else:
            # nada aproveitável como JSON: o texto vira a narrativa, sem atualizações
            narrativa, atualizacoes, formato = conteudo.strip(), [], "texto"
    if not narrativa:
        narrativa = "[o modelo não escreveu a cena deste turno — tente de novo ou use outro modelo]"
    return RespostaGeracao(
        narrativa=narrativa, atualizacoes_de_estado=atualizacoes, formato=formato, local_atual=local
    )
