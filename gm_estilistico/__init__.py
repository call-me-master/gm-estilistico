"""
GM-Estilístico — protótipo da arquitetura híbrida proposta no TCC
"Modelagem de Narrativas de RPG com IA Generativa Baseada em Estilo
Literário" (Cantagallo; Vieira, orient. Silva).

Quatro módulos, conforme a Seção 3 da metodologia:
    estado.py     -> Módulo de Memória (Gerenciador de Estado)
    narrativa.py  -> Módulo de Estrutura (Narratologia)
    geracao.py    -> Módulo de Geração (LLM)
    controle.py   -> Módulo de Controle (Parser e Loop de Jogo) — Agente v1, o das Rodadas 1 a 11
    analise.py    -> Módulo de Controle: léxico que lê a ação do jogador sem chamar modelo
    agente.py     -> Módulo de Controle: Agente v2 (formulário de opções fechadas + política + laço)
    memoria.py, agente_v3.py -> Agente v3: o v2 com a memória do mundo (pessoas, falas, crônica, objetivo)
    agente_v4.py  -> Agente v4: o v3 com a condução de mesa (o agente do jogo)
"""

# O agente.py registra os Agentes v3 e v4 no fim do arquivo, e eles herdam do v2 que está nele: carregá-lo
# primeiro deixa importar qualquer módulo do pacote sozinho ("from gm_estilistico.agente_v4 import ...").
from . import agente as _agente  # noqa: E402,F401
