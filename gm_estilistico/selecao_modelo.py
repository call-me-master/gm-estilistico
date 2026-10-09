"""
Seleção de modelo e uso da GPU
===============================
Apoia a escolha do modelo local (Ollama) de acordo com a máquina:

- detecta a GPU NVIDIA via `nvidia-smi` (instalado junto com o driver);
- estima quanto de cada modelo caberá na memória de vídeo;
- recomenda um modelo com base na avaliação real (Rodada 1);
- carrega o modelo escolhido antes do primeiro turno (evita a espera
  de ~50 s na frente da banca) e descarrega os outros, para não
  disputarem a memória de vídeo;
- informa a divisão real GPU/CPU depois de carregado (o mesmo dado do
  `ollama ps`).

Sobre CUDA: o próprio Ollama já usa a GPU NVIDIA (CUDA) automaticamente
quando o driver está instalado — não há nada a ativar no código. O que
não couber na memória de vídeo é executado no processador, o que deixa
cada turno mais lento. Forçar o modelo inteiro na GPU quando ele não
cabe não funciona (falta memória), por isso a escolha do modelo é o que
de fato controla o uso da GPU.
"""

from __future__ import annotations

import subprocess
import sys
import time
from dataclasses import dataclass

# Dados medidos na Rodada 5 da avaliação (avaliar.py, 5 repetições do
# cenário da taverna com 5 turnos, 30/09/2026) na máquina i3-9100F +
# GTX 1660 SUPER 6 GB. memoria_gb = tamanho carregado informado pelo
# `ollama ps` (contexto 4096); 0 = não medido (estimado pelo tamanho do arquivo).
MAQUINA_DA_MEDICAO = "i3-9100F + GTX 1660 SUPER (6 GB), Rodada 5, 5 repetições"


@dataclass(frozen=True)
class InfoModelo:
    rotulo: str
    acerto_estado: float  # fração de decisões de estado corretas na Rodada 1
    acerto_texto: str
    latencia_s: float  # latência média por turno, modelo já carregado
    memoria_gb: float
    resumo: str
    recomendavel: bool = True


CATALOGO: dict[str, InfoModelo] = {
    "llama3:latest": InfoModelo(
        rotulo="Llama 3 — 8B",
        acerto_estado=1.00,
        acerto_texto="25/25 (100%)",
        latencia_s=15.6,
        memoria_gb=5.3,
        resumo=(
            "Melhor coerência e narração mais rica; nunca puniu 'olá' nem "
            "'observar'. Mais lento; não cabe inteiro em GPUs de até 6 GB."
        ),
    ),
    "llama3.2:3b": InfoModelo(
        rotulo="Llama 3.2 — 3B",
        acerto_estado=0.88,
        acerto_texto="22/25 (88%)",
        latencia_s=3.2,
        memoria_gb=2.6,
        resumo=(
            "Rápido e cabe em GPUs de 4 GB. Às vezes pune ações neutras "
            "(ex.: 'olá') e inventa itens. Texto coerente, menos detalhado."
        ),
    ),
    "qwen2.5-coder:3b": InfoModelo(
        rotulo="Qwen 2.5 Coder — 3B",
        acerto_estado=0.75,
        acerto_texto="15/20 (75%, Rodada 1)",
        latencia_s=2.0,
        memoria_gb=2.2,
        resumo=(
            "Especializado em código, não em narrativa: texto às vezes "
            "incoerente e cita a mecânica do jogo dentro da cena."
        ),
        recomendavel=False,
    ),
    "gemma3:4b": InfoModelo(
        rotulo="Gemma 3 — 4B",
        acerto_estado=0.64,
        acerto_texto="16/25 (64%, Rodada 3)",
        latencia_s=5.5,
        memoria_gb=0,
        resumo=(
            "Boa prosa e sempre registra o local, mas trata a pedra como dano à "
            "Sanidade em vez de reputação e pune de novo ao entrar na loja."
        ),
        recomendavel=False,
    ),
    "gemma3:1b": InfoModelo(
        rotulo="Gemma 3 — 1B",
        acerto_estado=0.40,
        acerto_texto="10/25 (40%, Rodada 2)",
        latencia_s=4.3,
        memoria_gb=0,
        resumo=(
            "Pequeno demais para o papel de Mestre: pune ações neutras, inventa "
            "dano, mistura inglês e escreve valores sem sentido nas atualizações."
        ),
        recomendavel=False,
    ),
}

# Margem que o Ollama deixa livre na GPU (buffers de computação, contexto).
# Calibrada com a medição real: llama3 (5,3 GB) numa GPU de 6 GB ficou 78% na GPU.
MARGEM_GPU_GB = 1.0
# Modelo "melhor" só é recomendado se ao menos esta fração couber na GPU.
FRACAO_MINIMA_RECOMENDADA = 0.75


def normalizar_nome(nome: str) -> str:
    return nome if ":" in nome else f"{nome}:latest"


def _campo(obj, nome: str, padrao=None):
    """Lê um campo de resposta do cliente ollama (objeto pydantic ou dict)."""
    if isinstance(obj, dict):
        return obj.get(nome, padrao)
    return getattr(obj, nome, padrao)


# ------------------------------------------------------------------ GPU ---


@dataclass(frozen=True)
class InfoGPU:
    nome: str
    total_gb: float
    usada_gb: float

    @property
    def livre_gb(self) -> float:
        return max(0.0, self.total_gb - self.usada_gb)


def interpretar_nvidia_smi(saida: str) -> InfoGPU | None:
    """Interpreta 'nome, total_MiB, usada_MiB' (primeira GPU)."""
    for linha in saida.strip().splitlines():
        partes = [p.strip() for p in linha.split(",")]
        if len(partes) >= 3:
            try:
                return InfoGPU(partes[0], float(partes[1]) / 1024, float(partes[2]) / 1024)
            except ValueError:
                continue
    return None


def detectar_gpu() -> InfoGPU | None:
    """Detecta a GPU NVIDIA pelo nvidia-smi. Devolve None se não houver."""
    comando = [
        "nvidia-smi",
        "--query-gpu=name,memory.total,memory.used",
        "--format=csv,noheader,nounits",
    ]
    extras = {}
    if sys.platform == "win32":  # evita piscar uma janela de console no .exe
        extras["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        saida = subprocess.run(comando, capture_output=True, text=True, errors="replace", timeout=5, **extras).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return interpretar_nvidia_smi(saida)


# --------------------------------------------------------------- Ollama ---


@dataclass(frozen=True)
class OpcaoModelo:
    nome: str
    info: InfoModelo | None
    memoria_gb: float
    fracao_gpu_estimada: float  # 0..1


def memoria_estimada_gb(nome: str, tamanho_arquivo_bytes: int | None) -> float:
    info = CATALOGO.get(normalizar_nome(nome))
    if info and info.memoria_gb > 0:
        return info.memoria_gb
    # modelo fora do catálogo: arquivo + ~15% + contexto
    return (tamanho_arquivo_bytes or 0) / 1024**3 * 1.15 + 0.3


def estimar_fracao_gpu(memoria_gb: float, gpu: InfoGPU | None, vram_liberavel_gb: float = 0.0) -> float:
    """
    vram_liberavel_gb: memória de vídeo hoje ocupada por modelos do Ollama
    que serão descarregados antes de carregar o escolhido.
    """
    if gpu is None or memoria_gb <= 0:
        return 0.0
    disponivel = gpu.livre_gb + vram_liberavel_gb - MARGEM_GPU_GB
    return max(0.0, min(1.0, disponivel / memoria_gb))


def modelos_carregados(cliente) -> list[tuple[str, int, int]]:
    """[(nome, tamanho_bytes, tamanho_na_vram_bytes)] — equivalente ao `ollama ps`."""
    resposta = cliente.ps()
    saida = []
    for m in _campo(resposta, "models", []) or []:
        nome = _campo(m, "model") or _campo(m, "name") or ""
        saida.append((nome, int(_campo(m, "size", 0) or 0), int(_campo(m, "size_vram", 0) or 0)))
    return saida


def listar_opcoes(cliente, gpu: InfoGPU | None) -> list[OpcaoModelo]:
    carregados = modelos_carregados(cliente)
    vram_ollama_gb = sum(v for _, _, v in carregados) / 1024**3
    opcoes = []
    for m in _campo(cliente.list(), "models", []) or []:
        nome = _campo(m, "model") or _campo(m, "name") or ""
        if not nome:
            continue
        memoria = memoria_estimada_gb(nome, _campo(m, "size"))
        opcoes.append(
            OpcaoModelo(
                nome=nome,
                info=CATALOGO.get(normalizar_nome(nome)),
                memoria_gb=memoria,
                fracao_gpu_estimada=estimar_fracao_gpu(memoria, gpu, vram_ollama_gb),
            )
        )
    # avaliados primeiro (melhor acerto), depois os demais por nome
    opcoes.sort(key=lambda o: (o.info is None, -(o.info.acerto_estado if o.info else 0), o.nome))
    return opcoes


def recomendar(opcoes: list[OpcaoModelo]) -> OpcaoModelo | None:
    """
    Regra: o modelo avaliado de maior acerto que caiba ao menos 75% na GPU;
    se nenhum couber, o avaliado que mais cabe (menor perda de velocidade).
    """
    avaliados = [o for o in opcoes if o.info and o.info.recomendavel]
    if not avaliados:
        return opcoes[0] if opcoes else None
    for o in sorted(avaliados, key=lambda o: (-o.info.acerto_estado, o.info.latencia_s)):
        if o.fracao_gpu_estimada >= FRACAO_MINIMA_RECOMENDADA:
            return o
    # nenhum cabe o suficiente (ou não há GPU): o que mais cabe; empate -> o mais rápido
    return max(avaliados, key=lambda o: (o.fracao_gpu_estimada, -o.info.latencia_s))


def descrever_divisao(tamanho: int, na_vram: int) -> str:
    if tamanho <= 0:
        return "divisão GPU/CPU desconhecida"
    gpu = round(100 * na_vram / tamanho)
    return "100% GPU" if gpu >= 100 else ("100% CPU" if gpu <= 0 else f"{gpu}% GPU / {100 - gpu}% CPU")


def carregar_modelo(
    cliente, nome: str, keep_alive: str = "30m", num_ctx: int | None = None
) -> tuple[float, str]:
    """
    Descarrega os outros modelos do Ollama, carrega `nome` na memória e
    devolve (segundos gastos, divisão GPU/CPU real). `num_ctx` precisa ser
    o mesmo usado nos turnos: se mudar, o Ollama recarrega o modelo.
    """
    alvo = normalizar_nome(nome)
    for outro, _, _ in modelos_carregados(cliente):
        if normalizar_nome(outro) != alvo:
            cliente.generate(model=outro, prompt="", keep_alive=0)  # keep_alive=0 descarrega
    inicio = time.perf_counter()
    opcoes = {"num_ctx": num_ctx} if num_ctx else None
    cliente.generate(model=nome, prompt="", keep_alive=keep_alive, options=opcoes)  # prompt vazio só carrega
    segundos = time.perf_counter() - inicio
    for carregado, tamanho, na_vram in modelos_carregados(cliente):
        if normalizar_nome(carregado) == alvo:
            return segundos, descrever_divisao(tamanho, na_vram)
    return segundos, "divisão GPU/CPU desconhecida"


# ------------------------------------------------------ níveis de máquina ---
#
# O nível é definido pela memória da GPU NVIDIA (o que mais pesa na
# velocidade). Em cada nível, o modelo indicado é o de melhor resultado
# NA AVALIAÇÃO que cabe naquela faixa; os "candidatos" são modelos
# promissores ainda não avaliados (rode avaliar.py com eles para que
# passem a ter dados e possam virar a indicação do nível).


@dataclass(frozen=True)
class NivelMaquina:
    nome: str  # "Baixo", "Médio", "Alto", "Muito alto"
    vram_min_gb: float
    descricao: str
    modelo_indicado: str
    candidatos: tuple[str, ...] = ()


# tamanhos de download (ollama.com/library, set/2026) dos modelos fora do CATALOGO
DOWNLOAD_GB = {
    "llama3.2:3b": 2.0,
    "llama3:latest": 4.7,
    "gemma3:1b": 0.8,
    "gemma3:4b": 3.3,
    "gemma3:12b": 8.1,
    "qwen2.5-coder:3b": 1.9,
}

NIVEIS: tuple[NivelMaquina, ...] = (
    NivelMaquina("Muito alto", 12.0, "GPU com 12 GB ou mais", "llama3:latest", ("gemma3:12b",)),
    NivelMaquina("Alto", 8.0, "GPU com 8 a 12 GB", "llama3:latest", ("gemma3:4b",)),
    NivelMaquina("Médio", 6.0, "GPU com 6 a 8 GB", "llama3:latest", ("gemma3:4b",)),
    NivelMaquina("Baixo", 0.0, "GPU com menos de 6 GB, ou sem GPU NVIDIA", "llama3.2:3b", ("gemma3:1b",)),
    # gemma3:1b foi avaliado na Rodada 2 (40%) e fica listado como alternativa NÃO recomendada
)

# Tolerância: placas vendidas como "6 GB" aparecem como ~5,9 GB no nvidia-smi.
_TOLERANCIA_VRAM_GB = 0.3


def classificar_maquina(gpu: InfoGPU | None) -> NivelMaquina:
    if gpu is None:
        return NIVEIS[-1]
    for nivel in NIVEIS:
        if gpu.total_gb + _TOLERANCIA_VRAM_GB >= nivel.vram_min_gb:
            return nivel
    return NIVEIS[-1]


def memoria_ram_gb() -> float | None:
    """RAM total da máquina, sem dependências externas (Windows e Linux)."""
    try:
        if sys.platform == "win32":
            import ctypes

            class _Status(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            status = _Status()
            status.dwLength = ctypes.sizeof(_Status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return status.ullTotalPhys / 1024**3
        import os

        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
    except Exception:
        return None


def descrever_modelo(nome: str) -> str:
    """Linha curta para listas: rótulo, avaliação e tamanho do download."""
    info = CATALOGO.get(normalizar_nome(nome))
    tamanho = DOWNLOAD_GB.get(normalizar_nome(nome))
    download = f" · download {tamanho:.1f} GB" if tamanho else ""
    if info:
        aviso = "" if info.recomendavel else " · NÃO recomendado"
        return f"{info.rotulo} ({nome}) — avaliado: acerto {info.acerto_texto}{download}{aviso}"
    return f"{nome} — ainda não avaliado{download}"


# ------------------------------------------------- modelos ajustados (LoRA) ---
# Fase 2: um adaptador por estilo e por modelo base, criado pelo notebook do Colab e
# instalado com finetuning/instalar_lora.py. O jogo troca para ele ao escolher o estilo.
SUFIXO_DA_BASE = {"llama3.2:3b": "3b", "llama3:latest": "8b", "llama3:8b": "8b"}


def nome_do_lora(estilo: str, base: str) -> str | None:
    sufixo = SUFIXO_DA_BASE.get(normalizar_nome(base))
    return f"gm-{estilo}-{sufixo}:latest" if sufixo else None


def lora_instalado(cliente, estilo: str, base: str) -> str | None:
    """Nome do modelo ajustado para (estilo, base), se estiver instalado no Ollama."""
    alvo = nome_do_lora(estilo, base)
    if not alvo:
        return None
    try:
        nomes = {normalizar_nome(_campo(m, "model") or _campo(m, "name") or "") for m in _campo(cliente.list(), "models", []) or []}
    except Exception:
        return None
    return alvo if alvo in nomes else None
