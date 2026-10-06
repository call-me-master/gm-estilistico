# Corpus de estilo (Fase 2 — fine-tuning LoRA)

`estilo.jsonl`: um objeto JSON por linha, `{"text": ..., "_origem": "<conto>#<n>"}`.

## Procedência (registrar na metodologia do TCC)

- Originais: contos de H. P. Lovecraft (1890–1937), em domínio público no Brasil
  (Lei 9.610/98: 70 anos após a morte do autor) e nos EUA (publicados antes de 1930).
- Tradução para o português: feita pela equipe com apoio de modelos de linguagem
  (rascunho com llama3 local; revisão com Claude), a partir do texto original.

| Conto (original) | Situação | Palavras |
|---|---|---|
| The Call of Cthulhu (1928) | revisado — em `estilo.jsonl` | ~11.800 |
| The Outsider (1926) — "O Intruso" | retraduzido do original — em `estilo.jsonl` (16 trechos) | ~2.600 |
| Dagon (1919) | **descartado**: o rascunho do llama3 inventou outra história | — |
| The Colour Out of Space (1927) | **descartado**: título, personagens e enredo inventados; ~7% do tamanho | — |

Os descartados devem ser traduzidos de novo a partir do original (não corrigidos).
