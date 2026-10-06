"""Testes da seleção de modelo (sem Ollama nem GPU reais: cliente e nvidia-smi simulados)."""

from __future__ import annotations

import unittest

from gm_estilistico.selecao_modelo import (
    InfoGPU,
    carregar_modelo,
    descrever_divisao,
    interpretar_nvidia_smi,
    listar_opcoes,
    recomendar,
)

GB = 1024**3


class ClienteFalso:
    """Imita o cliente ollama: list(), ps() e generate(keep_alive=...)."""

    def __init__(self, instalados: dict[str, float], vram_gb: float) -> None:
        self.instalados = instalados  # nome -> tamanho do arquivo em GB
        self.vram_gb = vram_gb
        self.carregados: dict[str, float] = {}  # nome -> memória carregada em GB
        self.chamadas: list[tuple[str, object]] = []

    def list(self):
        return {"models": [{"model": n, "size": int(s * GB)} for n, s in self.instalados.items()]}

    def ps(self):
        return {
            "models": [
                {"model": n, "size": int(m * GB), "size_vram": int(min(m, self.vram_gb) * GB)}
                for n, m in self.carregados.items()
            ]
        }

    def generate(self, model, prompt="", keep_alive=None, options=None):
        self.chamadas.append((model, keep_alive))
        if keep_alive == 0:
            self.carregados.pop(model, None)
        else:
            self.carregados[model] = {"llama3:latest": 5.3, "llama3.2:3b": 2.6}.get(model, 2.0)


INSTALADOS = {"llama3:latest": 4.7, "llama3.2:3b": 2.0, "qwen2.5-coder:3b": 1.9}


class TestSelecaoModelo(unittest.TestCase):
    def test_interpreta_saida_do_nvidia_smi(self) -> None:
        gpu = interpretar_nvidia_smi("NVIDIA GeForce GTX 1660 SUPER, 6144, 512\n")
        self.assertEqual(gpu.nome, "NVIDIA GeForce GTX 1660 SUPER")
        self.assertAlmostEqual(gpu.total_gb, 6.0)
        self.assertIsNone(interpretar_nvidia_smi(""))

    def test_gpu_de_6gb_recomenda_llama3(self) -> None:
        # máquina pessoal: medido 78% na GPU; a estimativa deve ficar próxima e >= 75%
        opcoes = listar_opcoes(ClienteFalso(INSTALADOS, 6.0), InfoGPU("1660S", 6.0, 0.6))
        llama3 = next(o for o in opcoes if o.nome == "llama3:latest")
        self.assertAlmostEqual(llama3.fracao_gpu_estimada, 0.83, delta=0.07)
        self.assertEqual(recomendar(opcoes).nome, "llama3:latest")

    def test_gpu_de_4gb_recomenda_llama32(self) -> None:
        opcoes = listar_opcoes(ClienteFalso(INSTALADOS, 4.0), InfoGPU("1650", 4.0, 0.4))
        self.assertEqual(recomendar(opcoes).nome, "llama3.2:3b")

    def test_sem_gpu_recomenda_o_mais_rapido_e_nunca_o_qwen(self) -> None:
        opcoes = listar_opcoes(ClienteFalso(INSTALADOS, 0.0), None)
        self.assertEqual(recomendar(opcoes).nome, "llama3.2:3b")

    def test_carregar_descarrega_os_outros(self) -> None:
        cliente = ClienteFalso(INSTALADOS, 6.0)
        cliente.carregados = {"qwen2.5-coder:3b": 2.2}
        _, divisao = carregar_modelo(cliente, "llama3.2:3b")
        self.assertIn(("qwen2.5-coder:3b", 0), cliente.chamadas)
        self.assertEqual(list(cliente.carregados), ["llama3.2:3b"])
        self.assertEqual(divisao, "100% GPU")

    def test_descreve_divisao_como_ollama_ps(self) -> None:
        self.assertEqual(descrever_divisao(100, 78), "78% GPU / 22% CPU")
        self.assertEqual(descrever_divisao(100, 0), "100% CPU")


if __name__ == "__main__":
    unittest.main()
