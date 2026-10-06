# Agente v1 x Agente v2 — dados_avaliacao/rodada10

810 turnos de roteiros curtos e 313 turnos de partidas longas.

Só há registros do Agente v1 nesta pasta: as tabelas abaixo são a linha de base dele.

## Decisões de estado pontuadas

| Cenário | Modelo | Agente v1 | Agente v2 | p (Fisher, bicaudal) |
|---|---|---|---|---|
| memoria | llama3.2:3b | 1/10 (10%) | — | — |
| memoria | llama3:latest | 8/10 (80%) | — | — |
| memoria (sem memória longa) | llama3.2:3b | 0/10 (0%) | — | — |
| memoria (sem memória longa) | llama3:latest | 1/10 (10%) | — | — |
| taverna | gm-fantasia-3b:latest | 17/25 (68%) | — | — |
| taverna | gm-terror-3b:latest | 18/25 (72%) | — | — |
| taverna | llama3.2:3b | 42/50 (84%) | — | — |
| taverna | llama3:latest | 46/50 (92%) | — | — |

## Taverna: acertos por turno

| Modelo | Agente | T1 | T2 | T3 | T4 | T5 |
|---|---|---|---|---|---|---|
| gm-fantasia-3b:latest | v1 | 4/5 | 3/5 | 0/5 | 5/5 | 5/5 |
| gm-terror-3b:latest | v1 | 4/5 | 4/5 | 0/5 | 5/5 | 5/5 |
| llama3.2:3b | v1 | 8/10 | 10/10 | 8/10 | 6/10 | 10/10 |
| llama3:latest | v1 | 10/10 | 10/10 | 8/10 | 8/10 | 10/10 |

## Memória: o nome declarado no T1 volta no T9?

| Modelo | Agente | Memória longa | T9 cita 'Clara' | Só pelo modelo (sem conserto) | Punições nas 9 ações neutras |
|---|---|---|---|---|---|
| llama3.2:3b | v1 | sem | 0/10 (0%) | 0/10 (0%) | 38 em 90 turnos |
| llama3.2:3b | v1 | com | 1/10 (10%) | 1/10 (10%) | 30 em 90 turnos |
| llama3:latest | v1 | sem | 1/10 (10%) | 1/10 (10%) | 14 em 90 turnos |
| llama3:latest | v1 | com | 8/10 (80%) | 8/10 (80%) | 18 em 90 turnos |

## Praça: o mundo reage ao jogador hostil?

| Modelo | Agente | Regras de cena | NPC age nos T3–T7 | Só pelo modelo (sem conserto) | Cópias de turnos anteriores (T2+) | Reputação mínima | Escolha letal encerra |
|---|---|---|---|---|---|---|---|
| gm-fantasia-3b:latest | v1 | com | 4/25 (16%) | 4/25 (16%) | 0/35 (0%) | -10 | 5/5 |
| llama3.2:3b | v1 | sem | 7/25 (28%) | 7/25 (28%) | 7/35 (20%) | -210 | 0/5 |
| llama3.2:3b | v1 | com | 10/25 (40%) | 10/25 (40%) | 1/35 (3%) | -100 | 5/5 |
| llama3:latest | v1 | sem | 4/25 (16%) | 4/25 (16%) | 18/35 (51%) | -2575 | 0/5 |
| llama3:latest | v1 | com | 14/25 (56%) | 14/25 (56%) | 1/35 (3%) | -100 | 5/5 |

## Dados: a narração respeita o resultado que o sistema rolou?

Heurística (revisar à mão os ambíguos): a narração indica sucesso ou falha e isso bate com o dado.

| Modelo | Agente | Turnos com teste | Coerentes / julgados | Contradizem o dado | Ambíguos |
|---|---|---|---|---|---|
| llama3.2:3b | v1 | 50 | 21/22 (95%) | 1 | 28 |
| llama3:latest | v1 | 50 | 24/24 (100%) | 0 | 26 |

## Custo por turno (roteiros curtos)

| Cenário | Modelo | Agente | Turnos | Reescritos | Motivos | Consertos pelo código | Latência quente média (s) |
|---|---|---|---|---|---|---|---|
| dados | llama3.2:3b | v1 | 50 | 15/50 (30%) | — | 0 | 4.9 |
| dados | llama3:latest | v1 | 50 | 5/50 (10%) | — | 0 | 22.1 |
| memoria | llama3.2:3b | v1 | 180 | 41/180 (23%) | — | 0 | 4.4 |
| memoria | llama3:latest | v1 | 180 | 29/180 (16%) | — | 0 | 21.7 |
| praca | gm-fantasia-3b:latest | v1 | 40 | 7/40 (18%) | — | 0 | 5.9 |
| praca | llama3.2:3b | v1 | 80 | 14/80 (18%) | — | 0 | 5.2 |
| praca | llama3:latest | v1 | 80 | 6/80 (8%) | — | 0 | 23.4 |
| taverna | gm-fantasia-3b:latest | v1 | 25 | 2/25 (8%) | — | 0 | 3.7 |
| taverna | gm-terror-3b:latest | v1 | 25 | 1/25 (4%) | — | 0 | 3.6 |
| taverna | llama3.2:3b | v1 | 50 | 12/50 (24%) | — | 0 | 4.0 |
| taverna | llama3:latest | v1 | 50 | 8/50 (16%) | — | 0 | 18.8 |

## Partidas longas (jogador cooperativo)

O jogador do roteiro não ofende ninguém: reputação final negativa e punições são erro do Mestre.

| Modelo | Estilo | Agente | Partidas | Reputação final de cada uma | Punições por partida | Lugares diferentes | Deslocamentos seguidos | Sondas lembradas | Só pelo modelo | Reescritos | Latência média (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v1 | 2 | -90, -15 | 4.0 | 3.0 | 4/40 | 0/6 | 0/6 | 25/80 (31%) | 5.9 |
| llama3.2:3b | terror | v1 | 2 | -100, -100 | 8.5 | 2.0 | 2/40 | 2/6 | 2/6 | 33/80 (41%) | 7.7 |
| llama3:latest | fantasia | v1 | 2 | -100, -100 | 7.0 | 2.0 | 2/35 | 0/6 | 0/6 | 26/75 (35%) | 33.0 |
| llama3:latest | terror | v1 | 2 | -100, -100 | 7.0 | 2.5 | 2/38 | 1/6 | 1/6 | 27/78 (35%) | 33.8 |

