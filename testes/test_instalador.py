"""
Testes do instalador contra um servidor HTTP local que imita a API do
Ollama (/api/version, /api/tags, /api/pull em streaming). Não instalam
nada de verdade.
"""

from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from gm_estilistico import instalador
from gm_estilistico.selecao_modelo import InfoGPU, classificar_maquina


class _OllamaFalso(BaseHTTPRequestHandler):
    modelos = ["llama3.2:3b"]
    erro_no_pull = False

    def log_message(self, *a) -> None:  # silencia o log do servidor de teste
        pass

    def _json(self, dados) -> None:
        corpo = json.dumps(dados).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self) -> None:
        if self.path == "/api/version":
            self._json({"version": "0.0-teste"})
        elif self.path == "/api/tags":
            self._json({"models": [{"model": m} for m in self.modelos]})

    def do_POST(self) -> None:
        pedido = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        eventos = [{"status": "pulling manifest"}]
        if self.erro_no_pull:
            eventos.append({"error": "file does not exist"})
        else:
            eventos += [{"status": "pulling abc", "total": 100, "completed": c} for c in (10, 60, 100)]
            eventos.append({"status": "success"})
            _OllamaFalso.modelos.append(pedido["model"])
        for e in eventos:
            self.wfile.write((json.dumps(e) + "\n").encode())


class TestInstalador(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.servidor = HTTPServer(("127.0.0.1", 0), _OllamaFalso)
        cls.host = f"http://127.0.0.1:{cls.servidor.server_port}"
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.servidor.shutdown()
        cls.servidor.server_close()  # (sem isto, a porta fica aberta até o fim e o Python reclama ao sair)

    def setUp(self) -> None:
        _OllamaFalso.modelos = ["llama3.2:3b"]
        _OllamaFalso.erro_no_pull = False
        self.eventos: list[tuple[str, float | None]] = []

    def progresso(self, etapa: str, fracao: float | None) -> None:
        self.eventos.append((etapa, fracao))

    def test_servidor_e_modelos(self) -> None:
        self.assertEqual(instalador.servidor_ativo(self.host), "0.0-teste")
        self.assertEqual(instalador.modelos_instalados(self.host), ["llama3.2:3b"])
        self.assertIsNone(instalador.servidor_ativo("http://127.0.0.1:1", timeout=0.5))

    def test_baixar_modelo_reporta_progresso(self) -> None:
        instalador.baixar_modelo("gemma3:4b", self.progresso, self.host)
        fracoes = [f for _, f in self.eventos if f is not None]
        self.assertEqual(fracoes, [0.1, 0.6, 1.0, 1.0])
        self.assertIn("gemma3:4b", instalador.modelos_instalados(self.host))

    def test_erro_do_ollama_no_download_vira_excecao(self) -> None:
        _OllamaFalso.erro_no_pull = True
        with self.assertRaises(instalador.ErroDeInstalacao):
            instalador.baixar_modelo("modelo-que-nao-existe", self.progresso, self.host)

    def test_garantir_ambiente_nao_baixa_de_novo(self) -> None:
        instalador.garantir_ambiente("llama3.2:3b", self.progresso, self.host)
        self.assertIn("já está instalado", self.eventos[-1][0])

    def test_servidor_remoto_fora_do_ar_nao_tenta_instalar(self) -> None:
        with self.assertRaises(instalador.ErroDeInstalacao) as ctx:
            instalador.garantir_ambiente("llama3.2:3b", self.progresso, "http://127.0.0.1:1")
        self.assertIn("não respondeu", str(ctx.exception))


class TestNiveis(unittest.TestCase):
    def test_classificacao_das_maquinas_do_projeto(self) -> None:
        self.assertEqual(classificar_maquina(InfoGPU("GTX 1650", 4.0, 0.3)).nome, "Baixo")  # apresentação
        self.assertEqual(classificar_maquina(InfoGPU("GTX 1660 SUPER", 5.9, 0.5)).nome, "Médio")  # pessoal
        self.assertEqual(classificar_maquina(None).nome, "Baixo")
        self.assertEqual(classificar_maquina(InfoGPU("RTX 3060", 12.0, 1.0)).nome, "Muito alto")


if __name__ == "__main__":
    unittest.main()
