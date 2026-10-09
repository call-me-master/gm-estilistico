"""
Instala no Ollama um modelo ajustado pelo notebook do Colab
============================================================
    python finetuning/instalar_lora.py finetuning/adaptadores/lora_gm-terror-3b
    python finetuning/instalar_lora.py finetuning/adaptadores/gm-terror-3b-lora.gguf      (adaptador GGUF, célula 12b)
    python finetuning/instalar_lora.py caminho/para/gm-terror-3b.Q4_K_M.gguf                (modelo completo, célula 12c)

Adaptador (pasta com adapter_model.safetensors): cria "gm-<estilo>-<base>" com
    FROM <modelo base do Ollama>
    ADAPTER <pasta>
GGUF: cria o modelo a partir do arquivo, copiando o TEMPLATE e os "stop" do modelo base
(senão o Ollama não sabe o formato de conversa do Llama 3).
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

BASES = {"3b": "llama3.2:3b", "8b": "llama3:latest"}


def nome_e_base(caminho: Path) -> tuple[str, str]:
    achado = re.search(r"gm-(terror|fantasia)-(3b|8b)", caminho.name)
    if not achado:
        sys.exit(f"Não reconheci o nome '{caminho.name}': esperava algo como lora_gm-terror-3b ou gm-fantasia-8b.gguf")
    return achado.group(0), BASES[achado.group(2)]


def ollama(*args: str, capturar: bool = False, pasta: Path | None = None) -> str:
    r = subprocess.run(["ollama", *args], capture_output=capturar, text=True, encoding="utf-8", cwd=pasta)
    if r.returncode != 0:
        sys.exit(f"'ollama {' '.join(args)}' falhou:\n{(r.stderr or '') if capturar else ''}")
    return r.stdout if capturar else ""


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    caminho = Path(sys.argv[1]).resolve()
    nome, base = nome_e_base(caminho)
    ollama("pull", base)  # garante a base (rápido se já existe)
    if caminho.is_dir():
        if not (caminho / "adapter_model.safetensors").exists():
            sys.exit(f"{caminho} não tem adapter_model.safetensors (é a pasta descompactada do zip do Colab?)")
        # caminho RELATIVO e create rodando dentro da pasta: caminhos com espaços e parênteses
        # ("Modelagem Narrativa (TCC)") fizeram o Ollama responder "no Modelfile or safetensors files found"
        modelfile = caminho / "Modelfile"
        modelfile.write_text(f"FROM {base}\nADAPTER .\n", encoding="utf-8")
        print(f"Modelfile:\n  FROM {base}\n  ADAPTER .   (pasta {caminho})")
        ollama("create", nome, "-f", "Modelfile", pasta=caminho)
        print(f"\nPronto: modelo '{nome}' criado no Ollama (base {base}).")
        print(f"Teste: ollama run {nome} \"Narre em segunda pessoa a chegada a um farol abandonado.\"")
        return
    elif caminho.stat().st_size < 500 * 1024**2:
        # GGUF só do adaptador (convert_lora_to_gguf, ~50 MB): base do Ollama + ADAPTER
        modelfile = caminho.parent / f"Modelfile.{nome}"
        modelfile.write_text(f"FROM {base}\nADAPTER ./{caminho.name}\n", encoding="utf-8")
        print(f"Modelfile:\n  FROM {base}\n  ADAPTER ./{caminho.name}")
        ollama("create", nome, "-f", modelfile.name, pasta=caminho.parent)
        print(f"\nPronto: modelo '{nome}' criado no Ollama (base {base} + adaptador GGUF).")
        print(f"Teste: ollama run {nome} \"Narre em segunda pessoa a chegada a um farol abandonado.\"")
        return
    else:
        base_mf = ollama("show", base, "--modelfile", capturar=True)
        template = re.search(r'^TEMPLATE """.*?"""', base_mf, re.S | re.M)
        stops = re.findall(r"^PARAMETER stop .*$", base_mf, re.M)
        modelfile = caminho.parent / f"Modelfile.{nome}"
        modelfile.write_text(f"FROM {caminho}\n" + (template.group(0) + "\n" if template else "") + "\n".join(stops) + "\n",
                             encoding="utf-8")
    ollama("create", nome, "-f", str(modelfile))
    print(f"\nPronto: modelo '{nome}' criado no Ollama (base {base}).")
    print(f"Teste: ollama run {nome} \"Narre em segunda pessoa a chegada a um farol abandonado.\"")
    print("O jogo usa este modelo automaticamente quando o estilo correspondente é escolhido com a mesma base.")


if __name__ == "__main__":
    for _fluxo in (sys.stdout, sys.stderr):  # saída em UTF-8 mesmo capturada (ver gm_estilistico/terminal.py)
        try:
            _fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
    main()
