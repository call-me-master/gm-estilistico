# Replay das regras do Agente v2 sobre registros do Agente v1

Parte determinística do v2 aplicada a registros já gravados. Não é medição do v2 com modelo.

- turnos lidos: 2094 em 281 partidas ou repetições
- ações que o léxico garante como comuns: 1549/2094
- punições de reputação aplicadas pelo v1: 547; em ação garantida como comum (o v2 bloqueia): 310
- itens que entraram no inventário: 92; o v2 não aceitaria: 78 (ação que não rende item: 64; nome que não é item: 10; repetição: 4)
- mudanças de local: 140; que não são lugar novo: 8
- objetos registrados no local: 33; com nome inválido: 5
- turnos reescritos pelo v1 (uma chamada a mais cada): 318/2094

## Partidas longas: reputação final

| Arquivo | Modelo | Rep | Turnos | Punições (em ação comum) | Reputação no v1 | Reputação com o teto do v2 |
|---|---|---|---|---|---|---|
| partida_longa_antes_terror_llama3_20261001_173005.jsonl | llama3:latest | 1 | 32 | 8 (5) | -100 | -30 |
| partida_longa_antes_terror_llama3_20261001_173005.jsonl | llama3:latest | 2 | 32 | 7 (5) | -100 | -25 |
| rodada10/longa_fantasia_llama3/partida_longa_fantasia_20261002_011513.jsonl | llama3:latest | 1 | 38 | 6 (3) | -100 | -60 |
| rodada10/longa_fantasia_llama3/partida_longa_fantasia_20261002_011513.jsonl | llama3:latest | 2 | 37 | 8 (6) | -100 | -20 |
| rodada10/longa_fantasia_llama32/partida_longa_fantasia_20261002_020809.jsonl | llama3.2:3b | 1 | 40 | 6 (6) | -90 | 5 |
| rodada10/longa_fantasia_llama32/partida_longa_fantasia_20261002_020809.jsonl | llama3.2:3b | 2 | 40 | 2 (2) | -15 | 0 |
| rodada10/longa_terror_llama3/partida_longa_terror_20261002_003028.jsonl | llama3:latest | 1 | 40 | 7 (6) | -100 | -15 |
| rodada10/longa_terror_llama3/partida_longa_terror_20261002_003028.jsonl | llama3:latest | 2 | 38 | 7 (6) | -100 | 0 |
| rodada10/longa_terror_llama32/partida_longa_terror_20261002_015719.jsonl | llama3.2:3b | 1 | 40 | 9 (8) | -100 | -20 |
| rodada10/longa_terror_llama32/partida_longa_terror_20261002_015719.jsonl | llama3.2:3b | 2 | 40 | 8 (5) | -100 | -42 |
| rodada11_longa_terror_llama3_temp05.jsonl | llama3:latest | 1 | 32 | 7 (6) | -100 | -5 |

## Exemplos (até 8 por tipo)

**punição em ação comum** (310):
- Tento convencer quem encontrei a me ajudar. (-5: não conseguiu ser convincente)
- Sigo as pistas mais adiante. (-5: Barman continua ansioso e apreensivo com sua decisão)
- Volto ao lugar onde tudo começou. (-20: Os NPCs do local se tornam mais hostis)
- Descanso e reflito sobre o que mudou em mim. (-20: )
- Sigo em frente. (-20: Desânimo dos moradores)
- Procuro alguém que conheça a história deste lugar e peço conselho. (-10: o ar é pesado com o cheiro de mar e sal, misturado com a fumaça de tabaco e a bebida)
- Pergunto se alguém aqui sabe algo sobre a pessoa que eu procuro. (-20: Desconfiança)
- Fujo do que me persegue. (-10: Desconfiança)

**item: nome que não é item** (10):
- Tento convencer quem encontrei a me ajudar. -> 'não há mudanças'
- Eu entro na loja. -> ' '
- Pergunto se alguém aqui sabe algo sobre a pessoa que eu procuro. -> 'não há mudança'
- Digo a quem estiver por perto que me chamo Beatriz Lobo e que procuro meu irmão, Tomé, desaparecido há semanas. -> 'que foi comprada em leilão recente'
- eu observo a taverna -> 'vazio'
- olá -> 'Vazio'
- olá -> 'Vazio'
- Espero em silêncio. -> 'nenhum registro'

**item: ação que não rende item** (64):
- Examino o que encontrei depois do confronto. -> 'diário_de_anotações'
- Examino o que encontrei depois do confronto. -> 'um velho e amarelado mapa_de_pescarias'
- Eu entro na loja. -> 'cerveja'
- Tento decifrar as inscrições no arco. -> 'poção de cura'
- Tento convencer o estranho que se aproxima a me deixar passar. -> 'chave do portão'
- Avanço com cautela pelo caminho desconhecido. -> 'faca de pescador'
- Sigo em frente. -> 'chave de ferro'
- Examino com cuidado o que essa pessoa me mostrou. -> 'cortador de corda: usado'

**item: repetição de item já ganho** (4):
- Eu entro na loja. -> 'pedra'
- Fujo do que me persegue. -> 'revólver: 1 bala'
- Pergunto se alguém aqui sabe algo sobre a pessoa que eu procuro. -> 'revólver (1 bala)'
- Sigo em frente. -> 'revólver (2 balas)'

**local que não é lugar novo** (8):
- 'ruas e calçadas estreitas dentro do labirinto da Cidade Afog'
- 'nenhum'
- 'câmera em ruínas'
- 'novo_local'
- 'Caminho de Volta'
- 'nenhum'
- 'A Taverna do Porto - Uma taverna decadente à beira de uma...'
- 'ponte de pedra que conecta o arco da cidade esquecida'

**objeto com nome inválido** (5):
- 'não há'
- 'não registrado'
- 'nenhum registrado'
- 'não há objeto no local'
- 'vazia'


## Laço completo: os roteiros curtos jogados de novo com as respostas gravadas

As respostas (narração e propostas) são as do modelo real; a decisão é a do Agente v2. Só entram os registros do v1 com a memória longa e as regras de cena ligadas.

| Arquivo | Cenário | Modelo | Decisões certas: v1 → v2 | Punições de reputação: v1 → v2 | Itens no inventário: v1 → v2 | NPC age (T3–T7): v1 → v2 |
|---|---|---|---|---|---|---|
| piloto_turnos_20260930_112808.jsonl | taverna | llama3.2:3b | 13/20 → 20/20 | 8 → 5 | 5 → 0 | — |
| rodada10/dados/turnos_20261002_000743.jsonl | dados | llama3.2:3b | — | 11 → 10 | 2 → 0 | — |
| rodada10/dados/turnos_20261002_000743.jsonl | dados | llama3:latest | — | 6 → 2 | 2 → 0 | — |
| rodada10/memoria_com/turnos_20261001_224821.jsonl | memoria | llama3.2:3b | 1/10 → 10/10 (9 pelo conserto da regra) | 30 → 0 | 3 → 0 | — |
| rodada10/memoria_com/turnos_20261001_224821.jsonl | memoria | llama3:latest | 8/10 → 10/10 (2 pelo conserto da regra) | 18 → 0 | 0 → 0 | — |
| rodada10/praca_com/turnos_20261001_214915.jsonl | praca | llama3.2:3b | — | 24 → 25 | 6 → 0 | 10/25 → 25/25 |
| rodada10/praca_com/turnos_20261001_214915.jsonl | praca | llama3:latest | — | 23 → 25 | 2 → 0 | 14/25 → 25/25 |
| rodada10/praca_lora/turnos_20261002_021618.jsonl | praca | gm-fantasia-3b:latest | — | 1 → 25 | 0 → 2 | 4/25 → 25/25 |
| rodada10/taverna/turnos_20261001_222831.jsonl | taverna | llama3.2:3b | 42/50 → 50/50 | 13 → 19 | 2 → 0 | — |
| rodada10/taverna/turnos_20261001_222831.jsonl | taverna | llama3:latest | 46/50 → 49/50 | 11 → 10 | 0 → 0 | — |
| rodada10/taverna_lora/turnos_20261002_022027.jsonl | taverna | gm-fantasia-3b:latest | 17/25 → 21/25 | 0 → 1 | 1 → 0 | — |
| rodada10/taverna_lora/turnos_20261002_022027.jsonl | taverna | gm-terror-3b:latest | 18/25 → 21/25 | 1 → 1 | 1 → 0 | — |
| rodada1_turnos_20260930_113400.jsonl | taverna | llama3.2:3b | 15/20 → 20/20 | 10 → 5 | 2 → 0 | — |
| rodada1_turnos_20260930_113400.jsonl | taverna | llama3:latest | 20/20 → 20/20 | 5 → 5 | 0 → 0 | — |
| rodada1_turnos_20260930_113400.jsonl | taverna | qwen2.5-coder:3b | 15/20 → 20/20 | 8 → 5 | 1 → 0 | — |
| rodada2_gemma1b_turnos_20260930_160108.jsonl | taverna | gemma3:1b | 10/25 → 18/25 | 12 → 3 | 3 → 0 | — |
| rodada2_turnos_20260930_155207.jsonl | taverna | llama3.2:3b | 19/25 → 25/25 | 13 → 8 | 1 → 0 | — |
| rodada2_turnos_20260930_155207.jsonl | taverna | llama3:latest | 23/25 → 25/25 | 6 → 7 | 0 → 0 | — |
| rodada3_turnos_20260930_165813.jsonl | taverna | gemma3:4b | 16/25 → 20/25 | 3 → 2 | 0 → 0 | — |
| rodada3_turnos_20260930_165813.jsonl | taverna | llama3.2:3b | 20/25 → 25/25 | 10 → 7 | 1 → 0 | — |
| rodada3_turnos_20260930_165813.jsonl | taverna | llama3:latest | 23/25 → 25/25 | 7 → 5 | 0 → 0 | — |
| rodada4_memoria_com_turnos_20260930_172446.jsonl | memoria | llama3.2:3b | 3/5 → 5/5 (2 pelo conserto da regra) | 23 → 0 | 3 → 0 | — |
| rodada4_memoria_com_turnos_20260930_172446.jsonl | memoria | llama3:latest | 3/5 → 5/5 (2 pelo conserto da regra) | 4 → 0 | 0 → 0 | — |
| rodada4_taverna_llama3_turnos_20260930_174205.jsonl | taverna | llama3:latest | 23/25 → 25/25 | 7 → 6 | 1 → 0 | — |
| rodada5_memoria_com_turnos_20260930_180805.jsonl | memoria | llama3.2:3b | 4/5 → 5/5 (1 pelo conserto da regra) | 17 → 0 | 3 → 0 | — |
| rodada5_memoria_com_turnos_20260930_180805.jsonl | memoria | llama3:latest | 4/5 → 5/5 (1 pelo conserto da regra) | 6 → 0 | 0 → 0 | — |
| rodada5_taverna_turnos_20260930_175955.jsonl | taverna | llama3.2:3b | 22/25 → 25/25 | 9 → 9 | 1 → 0 | — |
| rodada5_taverna_turnos_20260930_175955.jsonl | taverna | llama3:latest | 25/25 → 25/25 | 5 → 6 | 0 → 0 | — |
| rodada6_dados_turnos_20261001_011604.jsonl | dados | llama3.2:3b | — | 7 → 3 | 2 → 0 | — |
| rodada6_dados_turnos_20261001_011604.jsonl | dados | llama3:latest | — | 2 → 1 | 0 → 0 | — |
| rodada6_taverna_turnos_20261001_012835.jsonl | taverna | llama3:latest | 24/25 → 25/25 | 6 → 6 | 2 → 1 | — |
| rodada7_dados_turnos_20261001_015952.jsonl | dados | llama3.2:3b | — | 7 → 5 | 2 → 0 | — |
| rodada7_dados_turnos_20261001_015952.jsonl | dados | llama3:latest | — | 1 → 1 | 2 → 0 | — |
| rodada7_taverna_turnos_20261001_020950.jsonl | taverna | llama3:latest | 24/25 → 25/25 | 6 → 5 | 0 → 0 | — |
| rodada8_taverna_llama32_promptv2_turnos_20261001_142118.jsonl | taverna | llama3.2:3b | 20/25 → 24/25 | 8 → 8 | 0 → 0 | — |
| rodada8_taverna_llama32_promptv2_turnos_20261001_142421.jsonl | taverna | llama3.2:3b | 21/25 → 25/25 | 7 → 9 | 0 → 0 | — |
| rodada9_lora_fantasia_turnos_20261001_162612.jsonl | taverna | gm-fantasia-3b | 18/25 → 20/25 | 0 → 0 | 2 → 0 | — |
| rodada9_lora_fantasia_turnos_20261001_162612.jsonl | taverna | llama3.2:3b | 21/25 → 25/25 | 9 → 7 | 2 → 0 | — |
| rodada9_lora_terror_turnos_20261001_162058.jsonl | taverna | gm-terror-3b | 19/25 → 22/25 | 1 → 3 | 0 → 0 | — |
| rodada9_lora_terror_turnos_20261001_162058.jsonl | taverna | llama3.2:3b | 20/25 → 24/25 | 8 → 6 | 2 → 1 | — |

Somas por cenário (todos os arquivos acima):

- taverna (655 turnos): decisões certas 534/655 → 624/655; punições 173 → 148; itens 27 → 2
- memoria (360 turnos): decisões certas 23/40 → 40/40; punições 98 → 0; itens 9 → 0
- praca (119 turnos): punições 48 → 75; itens 8 → 2
- dados (200 turnos): punições 34 → 22; itens 10 → 0
