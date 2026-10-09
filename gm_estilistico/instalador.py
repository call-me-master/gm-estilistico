"""
Configuração inicial: Ollama + modelo
======================================
Prepara a máquina para jogar, sem o jogador abrir um terminal:

1. verifica se o servidor do Ollama responde (http://localhost:11434);
2. se não responder e o Ollama não estiver instalado, instala
   (Windows): primeiro pelo `winget` (id Ollama.Ollama); se o winget não
   existir ou falhar, baixa o instalador oficial (OllamaSetup.exe) e o
   executa em modo silencioso (/SP- /VERYSILENT /NORESTART);
3. inicia o servidor, se preciso;
4. baixa o modelo escolhido pela API do Ollama (/api/pull), informando o
   progresso.

Usa apenas a biblioteca padrão (urllib, subprocess), então funciona
dentro do .exe do PyInstaller. A mesma função pode ser chamada por um
instalador do jogo (ex.: Inno Setup) como passo pós-instalação:
    GM-Estilistico.exe --configurar

Fora do Windows, a instalação automática não é feita: a função explica
o comando oficial (curl -fsSL https://ollama.com/install.sh | sh).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

HOST_PADRAO = "http://localhost:11434"
URL_INSTALADOR_WINDOWS = "https://ollama.com/download/OllamaSetup.exe"
ARGS_INSTALADOR_SILENCIOSO = ["/SP-", "/VERYSILENT", "/NORESTART"]
WINGET_ID = "Ollama.Ollama"

# progresso(etapa, fracao): fracao em [0, 1], ou None quando não há como medir
Progresso = Callable[[str, "float | None"], None]


class ErroDeInstalacao(RuntimeError):
    pass


# O servidor de IA está nesta máquina ou na rede local: as chamadas à API
# do Ollama nunca passam por proxy (um proxy configurado no Windows
# quebraria até o acesso a localhost).
_abrir_api = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def _sem_janela() -> dict:
    """No Windows, evita abrir uma janela de console para cada processo filho."""
    if sys.platform == "win32":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {}


# ------------------------------------------------------------- consultas ---


def servidor_ativo(host: str = HOST_PADRAO, timeout: float = 2.0) -> str | None:
    """Versão do Ollama se o servidor responder, senão None."""
    try:
        with _abrir_api(f"{host}/api/version", timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8")).get("version", "?")
    except (urllib.error.URLError, OSError, ValueError):
        return None


def modelos_instalados(host: str = HOST_PADRAO) -> list[str]:
    try:
        with _abrir_api(f"{host}/api/tags", timeout=5) as r:
            dados = json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError):
        return []
    return [m.get("model") or m.get("name") for m in dados.get("models", []) if m.get("model") or m.get("name")]


def localizar_ollama() -> str | None:
    """Caminho do executável do Ollama, se instalado."""
    achado = shutil.which("ollama")
    if achado:
        return achado
    if sys.platform == "win32":
        padrao = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
        if padrao.is_file():
            return str(padrao)
    return None


# ------------------------------------------------------------- instalação ---


def _instalar_por_winget(progresso: Progresso) -> bool:
    winget = shutil.which("winget")
    if not winget:
        return False
    progresso("Instalando o Ollama pelo winget (pode levar alguns minutos)...", None)
    comando = [
        winget, "install", "--id", WINGET_ID, "-e", "--silent",
        "--accept-package-agreements", "--accept-source-agreements",
    ]
    try:
        r = subprocess.run(comando, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800,
                           **_sem_janela())
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 or localizar_ollama() is not None


def _baixar_arquivo(url: str, destino: Path, progresso: Progresso, rotulo: str) -> None:
    with urllib.request.urlopen(url, timeout=60) as r, destino.open("wb") as saida:
        total = int(r.headers.get("Content-Length") or 0)
        baixado = 0
        while True:
            bloco = r.read(1024 * 1024)
            if not bloco:
                break
            saida.write(bloco)
            baixado += len(bloco)
            fracao = baixado / total if total else None
            progresso(f"{rotulo}: {baixado / 1024**2:.0f} MB" + (f" de {total / 1024**2:.0f} MB" if total else ""), fracao)


def _instalar_por_instalador_oficial(progresso: Progresso) -> None:
    pasta = Path(tempfile.mkdtemp(prefix="gm_estilistico_"))
    instalador = pasta / "OllamaSetup.exe"
    try:
        _baixar_arquivo(URL_INSTALADOR_WINDOWS, instalador, progresso, "Baixando o instalador do Ollama")
    except (urllib.error.URLError, OSError) as erro:
        raise ErroDeInstalacao(f"não consegui baixar o instalador do Ollama: {erro}") from erro
    progresso("Instalando o Ollama...", None)
    try:
        r = subprocess.run([str(instalador), *ARGS_INSTALADOR_SILENCIOSO], timeout=1800)
    except (OSError, subprocess.SubprocessError) as erro:
        raise ErroDeInstalacao(f"o instalador do Ollama falhou: {erro}") from erro
    if r.returncode != 0 and localizar_ollama() is None:
        raise ErroDeInstalacao(f"o instalador do Ollama terminou com código {r.returncode}")


def instalar_ollama(progresso: Progresso) -> None:
    if sys.platform != "win32":
        raise ErroDeInstalacao(
            "a instalação automática só está disponível no Windows. Instale com: "
            "curl -fsSL https://ollama.com/install.sh | sh"
        )
    if not _instalar_por_winget(progresso):
        _instalar_por_instalador_oficial(progresso)
    if localizar_ollama() is None:
        raise ErroDeInstalacao("a instalação terminou, mas o Ollama não foi encontrado")


def iniciar_servidor(progresso: Progresso, host: str = HOST_PADRAO, espera_s: float = 45.0) -> str:
    """Garante o servidor no ar; devolve a versão. O app do Ollama costuma iniciá-lo sozinho."""
    progresso("Iniciando o Ollama...", None)
    limite = time.monotonic() + espera_s
    iniciado = False
    while time.monotonic() < limite:
        versao = servidor_ativo(host)
        if versao:
            return versao
        if not iniciado and time.monotonic() > limite - espera_s + 5:  # 5 s para o app subir sozinho
            executavel = localizar_ollama()
            if executavel is None:
                raise ErroDeInstalacao("o Ollama não está instalado")
            extras = _sem_janela()
            if sys.platform == "win32":
                extras["creationflags"] = extras.get("creationflags", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
            subprocess.Popen([executavel, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **extras)
            iniciado = True
        time.sleep(1)
    raise ErroDeInstalacao("o servidor do Ollama não respondeu; abra o aplicativo do Ollama e tente de novo")


def baixar_modelo(nome: str, progresso: Progresso, host: str = HOST_PADRAO) -> None:
    """Baixa o modelo pela API /api/pull (streaming), relatando o progresso."""
    corpo = json.dumps({"model": nome, "stream": True}).encode("utf-8")
    pedido = urllib.request.Request(
        f"{host}/api/pull", data=corpo, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with _abrir_api(pedido, timeout=60) as r:
            for linha in r:
                if not linha.strip():
                    continue
                evento = json.loads(linha.decode("utf-8"))
                if "error" in evento:
                    raise ErroDeInstalacao(f"o Ollama recusou baixar '{nome}': {evento['error']}")
                status = evento.get("status", "")
                total, feito = evento.get("total"), evento.get("completed")
                if total and feito is not None:
                    progresso(
                        f"Baixando {nome}: {feito / 1024**3:.2f} de {total / 1024**3:.2f} GB", feito / total
                    )
                elif status == "success":
                    progresso(f"{nome} pronto.", 1.0)
                else:
                    progresso(f"{nome}: {status}", None)
    except urllib.error.URLError as erro:
        raise ErroDeInstalacao(f"não consegui falar com o Ollama para baixar '{nome}': {erro}") from erro


def garantir_ambiente(modelo: str, progresso: Progresso, host: str = HOST_PADRAO) -> None:
    """Passo a passo completo: servidor no ar (instalando se preciso) e modelo baixado."""
    if not servidor_ativo(host):
        if host != HOST_PADRAO:
            raise ErroDeInstalacao(f"o servidor de IA em {host} não respondeu")
        if localizar_ollama() is None:
            instalar_ollama(progresso)
        iniciar_servidor(progresso, host)
    if any(m == modelo or m == f"{modelo}:latest" for m in modelos_instalados(host)):
        progresso(f"{modelo} já está instalado.", 1.0)
        return
    baixar_modelo(modelo, progresso, host)
