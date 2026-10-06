"""BackendClaude com um módulo 'anthropic' falso (sem rede nem chave real)."""

from __future__ import annotations

import sys
import types
import unittest
from unittest import mock

from gm_estilistico.geracao import BackendClaude, ErroDeBackend


def _anthropic_falso(texto_resposta: str = "", erro: str | None = None):
    mod = types.ModuleType("anthropic")

    class APIStatusError(Exception):
        status_code = 500

    class AuthenticationError(APIStatusError):
        status_code = 401

    class NotFoundError(APIStatusError):
        status_code = 404

    class APIConnectionError(Exception):
        pass

    for c in (APIStatusError, AuthenticationError, NotFoundError, APIConnectionError):
        setattr(mod, c.__name__, c)

    class Mensagens:
        def __init__(self) -> None:
            self.chamadas = []

        def create(self, **kw):
            self.chamadas.append(kw)
            if erro:
                raise getattr(mod, erro)("falha")
            return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text=texto_resposta)])

    class Anthropic:
        def __init__(self, api_key=None) -> None:
            if api_key is None:
                raise Exception("api_key ausente")
            self.messages = Mensagens()

    mod.Anthropic = Anthropic
    return mod


class TestBackendOnline(unittest.TestCase):
    def test_resposta_com_cercas_de_codigo_e_interpretada(self) -> None:
        texto = '```json\n{"local_atual": "loja", "atualizacoes_de_estado": [{"campo": "vida", "valor": "-1", "motivo": "corte"}], "narrativa": "Você entra."}\n```'
        with mock.patch.dict(sys.modules, {"anthropic": _anthropic_falso(texto)}):
            backend = BackendClaude(modelo="claude-haiku-4-5-20251001", api_key="sk-teste")
            r = backend.gerar("sistema", "estado", "entro na loja")
            chamada = backend._cliente.messages.chamadas[0]
        self.assertEqual((r.local_atual, r.narrativa), ("loja", "Você entra."))
        self.assertEqual(r.atualizacoes_de_estado[0]["campo"], "vida")
        self.assertIn("local_atual", chamada["system"])  # mesmo contrato do modelo local
        self.assertEqual(chamada["model"], "claude-haiku-4-5-20251001")

    def test_sem_chave_da_erro_claro(self) -> None:
        with mock.patch.dict(sys.modules, {"anthropic": _anthropic_falso()}), mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(ErroDeBackend):
                BackendClaude(api_key=None)

    def test_pacote_que_so_falha_na_chamada_tambem_da_erro_claro(self) -> None:
        # caso real: anthropic 1.8.0 aceita criar o cliente sem chave e lança TypeError na 1ª chamada
        mod = _anthropic_falso()
        mod.Anthropic = lambda api_key=None: types.SimpleNamespace(messages=None)
        with mock.patch.dict(sys.modules, {"anthropic": mod}), mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(ErroDeBackend):
                BackendClaude(api_key="")

    def test_chave_recusada_vira_erro_de_backend(self) -> None:
        with mock.patch.dict(sys.modules, {"anthropic": _anthropic_falso(erro="AuthenticationError")}):
            backend = BackendClaude(api_key="sk-errada")
            with self.assertRaises(ErroDeBackend) as ctx:
                backend.gerar("s", "e", "olá")
        self.assertIn("recusada", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
