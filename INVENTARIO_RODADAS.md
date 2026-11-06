# Inventário por rodada

Gerado por `inventario_rodadas.py` a partir dos registros brutos (`dados_avaliacao/`) e do texto do TCC (`tcc/partes/`). Um registro é um turno gravado (uma linha de um arquivo `.jsonl`). A revisão é o carimbo do código que cada registro guarda (10 dígitos do SHA-256 dos módulos do agente); os registros das primeiras rodadas são anteriores ao carimbo. As partes interrompidas (`*.jsonl.incompleta`) ficam fora das contagens do TCC e aparecem só na última coluna. As tabelas e figuras são as que citam a rodada no título ou no corpo; o texto do TCC cita outras.

| Rodada | Datas (2026) | Turnos | Modelos | Agentes | Revisão do código (turnos) | Roteiros | Pastas ou arquivos em dados_avaliacao/ | Tabelas e figuras do TCC | Fora da contagem |
|---|---|---|---|---|---|---|---|---|---|
| Partida longa, primeira execução (Seção 5.5) | 01/10 | 64 | llama3:latest (64) | v1 | sem carimbo (64) | partida longa (64) | `partida_longa_antes_terror_llama3_20261001_173005.jsonl` | — | — |
| Piloto (antes da Rodada 1) | 30/09 | 20 | llama3.2:3b (20) | v1 | sem carimbo (20) | taverna (20) | `piloto_turnos_20260930_112808.jsonl` | — | — |
| Rodada 1 | 30/09 | 60 | llama3.2:3b (20); llama3:latest (20); qwen2.5-coder:3b (20) | v1 | sem carimbo (60) | taverna (60) | `rodada1_turnos_20260930_113400.jsonl` | Quadro 2, Tabela 1 | — |
| Rodada 2 | 30/09 | 76 | gemma3:1b (25); gemma3:4b (1); llama3.2:3b (25); llama3:latest (25) | v1 | sem carimbo (76) | taverna (76) | `rodada2_gemma1b_turnos_20260930_160108.jsonl`, `rodada2_turnos_20260930_155207.jsonl` | Quadro 2, Quadro 4, Tabela 1 | — |
| Rodada 3 | 30/09 | 75 | gemma3:4b (25); llama3.2:3b (25); llama3:latest (25) | v1 | sem carimbo (75) | taverna (75) | `rodada3_turnos_20260930_165813.jsonl` | Quadro 2, Quadro 4, Tabela 1 | — |
| Rodada 4 | 30/09 | 115 | llama3.2:3b (45); llama3:latest (70) | v1 | sem carimbo (115) | memoria (90), taverna (25) | `rodada4_memoria_com_turnos_20260930_172446.jsonl`, `rodada4_taverna_llama3_turnos_20260930_174205.jsonl` | Quadro 2, Quadro 4 | — |
| Rodada 5 | 30/09 | 230 | llama3.2:3b (115); llama3:latest (115) | v1 | sem carimbo (230) | memoria (180), taverna (50) | `rodada5_memoria_com_turnos_20260930_180805.jsonl`, `rodada5_memoria_sem_turnos_20260930_182608.jsonl`, `rodada5_taverna_turnos_20260930_175955.jsonl` | Quadro 2, Quadro 4, Tabela 1, Tabela 2, Tabela 5, Tabela 6 | — |
| Rodada 6 | 01/10 | 75 | llama3.2:3b (25); llama3:latest (50) | v1 | sem carimbo (75) | dados (50), taverna (25) | `rodada6_dados_turnos_20261001_011604.jsonl`, `rodada6_taverna_turnos_20261001_012835.jsonl` | Quadro 2, Quadro 4, Tabela 3 | — |
| Rodada 7 | 01/10 | 75 | llama3.2:3b (25); llama3:latest (50) | v1 | sem carimbo (75) | dados (50), taverna (25) | `rodada7_dados_turnos_20261001_015952.jsonl`, `rodada7_taverna_turnos_20261001_020950.jsonl` | Quadro 2, Quadro 4, Tabela 3 | — |
| Rodada 8 | 01/10 | 52 | gm-terror-3b (1); llama3.2:3b (50); lora_gm-fantasia-3b (1) | v1 | sem carimbo (52) | taverna (52) | `rodada8_taverna_llama32_promptv2_turnos_20261001_142118.jsonl`, `rodada8_taverna_llama32_promptv2_turnos_20261001_142421.jsonl` | Quadro 2 | — |
| Rodada 9 | 01/10 | 100 | gm-fantasia-3b (25); gm-terror-3b (25); llama3.2:3b (50) | v1 | sem carimbo (100) | taverna (100) | `rodada9_lora_fantasia_turnos_20261001_162612.jsonl`, `rodada9_lora_terror_turnos_20261001_162058.jsonl` | Quadro 2, Quadro 4, Tabela 5 | — |
| Rodada 10 | 01/10 a 02/10 | 1123 | gm-fantasia-3b:latest (65); gm-terror-3b:latest (25); llama3.2:3b (520); llama3:latest (513) | v1 | sem carimbo (1123) | dados (100), memoria (360), partida longa (313), praca (200), taverna (150) | `rodada10` | Quadro 2, Tabela 6 | — |
| Rodada 11 | — | 32 | llama3:latest (32) | v1 | sem carimbo (32) | partida longa (32) | `rodada11_longa_terror_llama3_temp05.jsonl` | Quadro 2, Quadro 4 | — |
| Rodada 12 | 05/10 a 06/10 | 2304 | llama3.2:3b (970); llama3:latest (1334) | v1, v2 | sem carimbo (2304) | dados (100), decisoes (576), memoria (450), partida longa (720), praca (208), taverna (250) | `rodada12`, `rodada12_llama3` | Quadro 2, Quadro 3, Tabela 7, Figura 4, Tabela 9, Tabela 10 | — |
| Rodada 12 (rápida) | 05/10 | 355 | llama3.2:3b (355) | v1, v2 | sem carimbo (355) | decisoes (97), memoria (90), partida longa (78), praca (39), taverna (51) | `rodada12_rapida` | — | — |
| Rodada 12b (rápida) | 05/10 | 170 | llama3.2:3b (170) | v2 | sem carimbo (170) | decisoes (48), memoria (45), partida longa (28), praca (24), taverna (25) | `rodada12b_rapida` | — | — |
| Rodada 12c (rápida) | 05/10 | 182 | llama3.2:3b (182) | v2 | sem carimbo (182) | decisoes (48), memoria (45), partida longa (40), praca (24), taverna (25) | `rodada12c_rapida` | — | — |
| Rodada 13 | 09/10 | 735 | llama3.2:3b (735) | v2, v3 | d35e7cb689 (735) | dados (25), decisoes (120), memoria (180), partida longa (320), praca (40), taverna (50) | `rodada13` | Quadro 2, Tabela 10, Tabela 11, Figura 5, Figura 6 | — |
| Rodada 14 | 10/10 | 485 | llama3.2:3b (485) | v4 | 1da79b6a8b (485) | dados (25), decisoes (120), memoria (90), partida longa (160), praca (40), taverna (50) | `rodada14` | Quadro 2, Tabela 11, Figura 5, Figura 6 | — |
| Rodada 14 (rápida) | 09/10 a 10/10 | 237 | llama3.2:3b (237) | v4 | 6d3638c616 (237) | dados (15), decisoes (48), memoria (45), partida longa (80), praca (24), taverna (25) | `rodada14_rapida` | — | — |
| Rodada 14b | 10/10 | 485 | llama3.2:3b (485) | v4 | 5ca8b6a588 (485) | dados (25), decisoes (120), memoria (90), partida longa (160), praca (40), taverna (50) | `rodada14b` | Tabela 11, Figura 5, Figura 6 | — |
| Rodada 14c | 10/10 | 485 | llama3.2:3b (485) | v4 | 0fa94a63b8 (485) | dados (25), decisoes (120), memoria (90), partida longa (160), praca (40), taverna (50) | `rodada14c` | Figura 5, Figura 6 | — |
| Rodada 14d | 10/10 | 485 | llama3.2:3b (485) | v4 | 0fa94a63b8 (485) | dados (25), decisoes (120), memoria (90), partida longa (160), praca (40), taverna (50) | `rodada14d` | Figura 5, Figura 6 | — |
| Rodada 15 | 11/10 | 645 | llama3.2:3b (645) | v2, v4 | 03f12f1dfe (325); c322108984 (320) | confronto (160), dados (25), decisoes (120), memoria (90), partida longa (160), praca (40), taverna (50) | `rodada15` | Quadro 2, Tabela 12, Tabela 15, Figura 5, Figura 6 | 11 |
| Rodada 16 | 18/10 a 19/10 | 1695 | llama3.2:3b (1050); llama3:latest (645) | mesa-v4, v1, v2, v4 | 3f560fdfbc (1695) | confronto (160), dados (75), decisoes (360), memoria (270), partida longa (560), praca (120), taverna (150) | `rodada16` | Quadro 2, Tabela 13, Tabela 14, Tabela 15 | — |

Total: 10360 turnos gravados em 172 arquivos.

As rodadas rápidas não têm número próprio no TCC: as três de 05/10 com o Llama 3.2 (12, 12b e 12c, rápidas) são as "três rodadas rápidas" da Tabela 8, e a rápida da Rodada 14 é a "rodada rápida feita antes" citada na seção das Rodadas 13 e 14.

Os scripts que produziram cada rodada estão na pasta do projeto (`avaliar.py`, `autojogar.py`, `autojogar_mesa.py`, `rodada13.py` a `rodada16.py`); os datasets do ajuste fino, em `finetuning/` (`dataset_terror.jsonl`, `dataset_fantasia.jsonl` e as partes de validação) e `corpus/estilo.jsonl`; a conferência das revisões da Tabela 15, em `dados_avaliacao/rodada16/revisoes_r15_r16.md` (`conferir_revisoes.py`).
