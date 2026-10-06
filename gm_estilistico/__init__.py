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
"""
