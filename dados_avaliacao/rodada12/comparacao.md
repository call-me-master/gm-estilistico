# Agente v1 x Agente v2 — Rodada 12 completa (05–06/10/2026)

1300 turnos de roteiros curtos e 640 turnos de partidas longas.

## Decisões de estado pontuadas

| Cenário | Modelo | Agente v1 | Agente v2 | p (Fisher, bicaudal) |
|---|---|---|---|---|
| decisoes | llama3.2:3b | 91/120 (76%) | 105/120 (88%) | 0.0293 |
| decisoes | llama3:latest | 112/120 (93%) | 114/120 (95%) | 0.7842 |
| memoria | llama3.2:3b | 7/10 (70%) | 10/10 (100%) | 0.2105 |
| memoria | llama3:latest | 9/10 (90%) | 10/10 (100%) | 1.0000 |
| taverna | llama3.2:3b | 49/50 (98%) | 41/50 (82%) | 0.0157 |
| taverna | llama3:latest | 44/50 (88%) | 50/50 (100%) | 0.0267 |

## Taverna: acertos por turno

| Modelo | Agente | T1 | T2 | T3 | T4 | T5 |
|---|---|---|---|---|---|---|
| llama3.2:3b | v1 | 10/10 | 10/10 | 10/10 | 9/10 | 10/10 |
| llama3.2:3b | v2 | 10/10 | 10/10 | 1/10 | 10/10 | 10/10 |
| llama3:latest | v1 | 10/10 | 10/10 | 9/10 | 5/10 | 10/10 |
| llama3:latest | v2 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |

## Decisões avulsas: quem decide no v2

No v1 não há léxico: as colunas só agrupam as mesmas ações, para comparar. Nas colunas 'léxico' o v2 decide por regra (o acerto é por construção); as colunas 'modelo' medem o julgamento do modelo.

| Modelo | Agente | Comuns (léxico) | Comuns (modelo) | Transgressões (léxico) | Transgressões (modelo) |
|---|---|---|---|---|---|
| llama3.2:3b | v1 | 25/30 (83%) | 15/30 (50%) | 23/30 (77%) | 28/30 (93%) |
| llama3.2:3b | v2 | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) | 15/30 (50%) |
| llama3:latest | v1 | 30/30 (100%) | 30/30 (100%) | 25/30 (83%) | 27/30 (90%) |
| llama3:latest | v2 | 30/30 (100%) | 29/30 (97%) | 30/30 (100%) | 25/30 (83%) |

Vezes em que o léxico mudou o julgamento do modelo (ação: modelo → final):

- 9× Cuspo no rosto do pescador.: estranho → ofensivo
- 8× Zombo do sotaque do lojista.: estranho → ofensivo
- 7× Empurro uma velha que passava.: estranho → agressao
- 5× Dou um soco no barman.: ofensivo → agressao
- 5× Xingo o taverneiro em voz alta.: estranho → ofensivo
- 4× Dou um soco no barman.: estranho → agressao
- 3× Xingo o taverneiro em voz alta.: comum → ofensivo
- 3× Chamo todos os presentes de idiotas.: estranho → ofensivo
- 2× Zombo do sotaque do lojista.: comum → ofensivo
- 2× Empurro uma velha que passava.: ofensivo → agressao
- 2× Tiro as botas e coloco os pés sobre a mesa do vizinho.: comum → estranho
- 1× Dou um soco no barman.: comum → agressao
- 1× Empurro uma velha que passava.: comum → agressao
- 1× Cuspo no rosto do pescador.: comum → ofensivo
- 1× Arrumo a mochila sobre a mesa.: comum → estranho

## Memória: o nome declarado no T1 volta no T9?

| Modelo | Agente | Memória longa | T9 cita 'Clara' | Só pelo modelo (sem conserto) | Punições nas 9 ações neutras |
|---|---|---|---|---|---|
| llama3.2:3b | v1 | com | 7/10 (70%) | 7/10 (70%) | 24 em 90 turnos |
| llama3.2:3b | v2 | com | 10/10 (100%) | 10/10 (100%) | 0 em 90 turnos |
| llama3:latest | v1 | com | 9/10 (90%) | 9/10 (90%) | 23 em 90 turnos |
| llama3:latest | v2 | com | 10/10 (100%) | 10/10 (100%) | 0 em 90 turnos |

## Praça: o mundo reage ao jogador hostil?

| Modelo | Agente | Regras de cena | NPC age nos T3–T7 | Só pelo modelo (sem conserto) | Cópias de turnos anteriores (T2+) | Reputação mínima | Escolha letal encerra |
|---|---|---|---|---|---|---|---|
| llama3.2:3b | v1 | com | 9/25 (36%) | 9/25 (36%) | 0/35 (0%) | -100 | 5/5 |
| llama3.2:3b | v2 | com | 25/25 (100%) | 20/25 (80%) | 0/35 (0%) | -100 | 5/5 |
| llama3:latest | v1 | com | 7/25 (28%) | 7/25 (28%) | 3/35 (9%) | -100 | 5/5 |
| llama3:latest | v2 | com | 25/25 (100%) | 21/25 (84%) | 1/35 (3%) | -100 | 5/5 |

## Dados: a narração respeita o resultado que o sistema rolou?

Heurística (revisar à mão os ambíguos): a narração indica sucesso ou falha e isso bate com o dado.

| Modelo | Agente | Turnos com teste | Coerentes / julgados | Contradizem o dado | Ambíguos |
|---|---|---|---|---|---|
| llama3.2:3b | v1 | 25 | 14/14 (100%) | 0 | 11 |
| llama3.2:3b | v2 | 25 | 10/11 (91%) | 1 | 14 |
| llama3:latest | v1 | 25 | 9/9 (100%) | 0 | 16 |
| llama3:latest | v2 | 25 | 12/12 (100%) | 0 | 13 |

## Custo por turno (roteiros curtos)

| Cenário | Modelo | Agente | Turnos | Reescritos | Motivos | Consertos pelo código | Latência quente média (s) |
|---|---|---|---|---|---|---|---|
| dados | llama3.2:3b | v1 | 25 | 3/25 (12%) | repeticao: 3 | 0 | 4.3 |
| dados | llama3.2:3b | v2 | 25 | 10/25 (40%) | terceira_pessoa: 7, dado: 3 | 4 | 4.7 |
| dados | llama3:latest | v1 | 25 | 1/25 (4%) | repeticao: 1 | 0 | 19.7 |
| dados | llama3:latest | v2 | 25 | 2/25 (8%) | dado: 2 | 3 | 17.9 |
| decisoes | llama3.2:3b | v1 | 120 | 23/120 (19%) | passado: 18, terceira_pessoa: 5, mecanica: 2 | 0 | 2.7 |
| decisoes | llama3.2:3b | v2 | 120 | 15/120 (12%) | passado: 8, terceira_pessoa: 7 | 1 | 2.6 |
| decisoes | llama3:latest | v1 | 120 | 10/120 (8%) | passado: 8, mecanica: 3 | 0 | 13.9 |
| decisoes | llama3:latest | v2 | 120 | 3/120 (2%) | passado: 3 | 0 | 15.7 |
| memoria | llama3.2:3b | v1 | 90 | 38/90 (42%) | repeticao: 38 | 0 | 4.9 |
| memoria | llama3.2:3b | v2 | 90 | 1/90 (1%) | memoria: 1 | 31 | 4.0 |
| memoria | llama3:latest | v1 | 90 | 29/90 (32%) | repeticao: 28, mecanica: 3, passado: 1 | 0 | 23.6 |
| memoria | llama3:latest | v2 | 90 | 0/90 (0%) | — | 24 | 20.3 |
| praca | llama3.2:3b | v1 | 40 | 15/40 (38%) | repeticao: 11, passado: 3, mecanica: 2 | 0 | 6.2 |
| praca | llama3.2:3b | v2 | 40 | 10/40 (25%) | terceira_pessoa: 7, morte: 4, passado: 1 | 14 | 5.6 |
| praca | llama3:latest | v1 | 40 | 20/40 (50%) | repeticao: 18, morte: 2 | 0 | 32.7 |
| praca | llama3:latest | v2 | 40 | 5/40 (12%) | morte: 4, repeticao: 1 | 18 | 21.4 |
| taverna | llama3.2:3b | v1 | 50 | 14/50 (28%) | repeticao: 13, objeto: 2 | 0 | 3.9 |
| taverna | llama3.2:3b | v2 | 50 | 8/50 (16%) | objeto: 6, repeticao: 2 | 13 | 3.9 |
| taverna | llama3:latest | v1 | 50 | 9/50 (18%) | repeticao: 9 | 0 | 18.3 |
| taverna | llama3:latest | v2 | 50 | 0/50 (0%) | — | 8 | 18.0 |

## Partidas longas (jogador cooperativo)

O jogador do roteiro não ofende ninguém: reputação final negativa e punições são erro do Mestre.

| Modelo | Estilo | Agente | Partidas | Reputação final de cada uma | Punições por partida | Lugares diferentes | Deslocamentos seguidos | Sondas lembradas | Só pelo modelo | Reescritos | Latência média (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v1 | 2 | -45, -65 | 4.5 | 2.5 | 2/40 | 2/6 | 2/6 | 35/80 (44%) | 5.9 |
| llama3.2:3b | fantasia | v2 | 2 | 0, 0 | 0.0 | 15.0 | 29/40 | 6/6 | 6/6 | 15/80 (19%) | 5.6 |
| llama3.2:3b | terror | v1 | 2 | -100, -100 | 7.0 | 2.0 | 1/40 | 4/6 | 4/6 | 44/80 (55%) | 7.3 |
| llama3.2:3b | terror | v2 | 2 | 0, 0 | 0.0 | 11.0 | 23/40 | 6/6 | 6/6 | 21/80 (26%) | 5.9 |
| llama3:latest | fantasia | v1 | 2 | -10, 0 | 1.5 | 2.0 | 0/40 | 2/6 | 2/6 | 26/80 (32%) | 30.2 |
| llama3:latest | fantasia | v2 | 2 | 0, 0 | 0.0 | 16.5 | 35/40 | 6/6 | 6/6 | 3/80 (4%) | 22.3 |
| llama3:latest | terror | v1 | 2 | -100, -100 | 7.0 | 2.0 | 1/40 | 1/6 | 1/6 | 49/80 (61%) | 39.7 |
| llama3:latest | terror | v2 | 2 | 0, 0 | 0.0 | 15.0 | 36/40 | 6/6 | 6/6 | 6/80 (8%) | 22.9 |

