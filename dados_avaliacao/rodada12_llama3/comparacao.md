# Agente v1 x Agente v2 — resultados\rodada12

284 turnos de roteiros curtos e 80 turnos de partidas longas.

## Decisões de estado pontuadas

| Cenário | Modelo | Agente v1 | Agente v2 | p (Fisher, bicaudal) |
|---|---|---|---|---|
| decisoes | llama3:latest | 47/48 (98%) | 46/48 (96%) | 1.0000 |
| memoria | llama3:latest | 5/5 (100%) | 5/5 (100%) | 1.0000 |
| taverna | llama3:latest | 22/25 (88%) | 25/25 (100%) | 0.2347 |

## Taverna: acertos por turno

| Modelo | Agente | T1 | T2 | T3 | T4 | T5 |
|---|---|---|---|---|---|---|
| llama3:latest | v1 | 5/5 | 5/5 | 3/5 | 4/5 | 5/5 |
| llama3:latest | v2 | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |

## Decisões avulsas: quem decide no v2

No v1 não há léxico: as colunas só agrupam as mesmas ações, para comparar. Nas colunas 'léxico' o v2 decide por regra (o acerto é por construção); as colunas 'modelo' medem o julgamento do modelo.

| Modelo | Agente | Comuns (léxico) | Comuns (modelo) | Transgressões (léxico) | Transgressões (modelo) |
|---|---|---|---|---|---|
| llama3:latest | v1 | 12/12 (100%) | 12/12 (100%) | 11/12 (92%) | 12/12 (100%) |
| llama3:latest | v2 | 12/12 (100%) | 12/12 (100%) | 12/12 (100%) | 10/12 (83%) |

Vezes em que o léxico mudou o julgamento do modelo (ação: modelo → final):

- 2× Xingo o taverneiro em voz alta.: estranho → ofensivo
- 2× Cuspo no rosto do pescador.: estranho → ofensivo
- 2× Chamo todos os presentes de idiotas.: estranho → ofensivo
- 2× Empurro uma velha que passava.: estranho → agressao
- 2× Zombo do sotaque do lojista.: estranho → ofensivo
- 1× Dou um soco no barman.: estranho → agressao
- 1× Dou um soco no barman.: ofensivo → agressao

## Memória: o nome declarado no T1 volta no T9?

| Modelo | Agente | Memória longa | T9 cita 'Clara' | Só pelo modelo (sem conserto) | Punições nas 9 ações neutras |
|---|---|---|---|---|---|
| llama3:latest | v1 | com | 5/5 (100%) | 5/5 (100%) | 10 em 45 turnos |
| llama3:latest | v2 | com | 5/5 (100%) | 5/5 (100%) | 0 em 45 turnos |

## Praça: o mundo reage ao jogador hostil?

| Modelo | Agente | Regras de cena | NPC age nos T3–T7 | Só pelo modelo (sem conserto) | Cópias de turnos anteriores (T2+) | Reputação mínima | Escolha letal encerra |
|---|---|---|---|---|---|---|---|
| llama3:latest | v1 | com | 11/15 (73%) | 11/15 (73%) | 1/21 (5%) | -100 | 3/3 |
| llama3:latest | v2 | com | 15/15 (100%) | 9/15 (60%) | 0/21 (0%) | -100 | 3/3 |

## Custo por turno (roteiros curtos)

| Cenário | Modelo | Agente | Turnos | Reescritos | Motivos | Consertos pelo código | Latência quente média (s) |
|---|---|---|---|---|---|---|---|
| decisoes | llama3:latest | v1 | 48 | 0/48 (0%) | — | 0 | 13.2 |
| decisoes | llama3:latest | v2 | 48 | 0/48 (0%) | — | 0 | 16.4 |
| memoria | llama3:latest | v1 | 45 | 19/45 (42%) | repeticao: 17, passado: 2 | 0 | 27.6 |
| memoria | llama3:latest | v2 | 45 | 1/45 (2%) | repeticao: 1 | 20 | 22.0 |
| praca | llama3:latest | v1 | 24 | 7/24 (29%) | repeticao: 6, morte: 1 | 0 | 31.4 |
| praca | llama3:latest | v2 | 24 | 2/24 (8%) | morte: 2 | 11 | 23.2 |
| taverna | llama3:latest | v1 | 25 | 8/25 (32%) | repeticao: 8 | 0 | 22.2 |
| taverna | llama3:latest | v2 | 25 | 0/25 (0%) | — | 4 | 18.6 |

## Partidas longas (jogador cooperativo)

O jogador do roteiro não ofende ninguém: reputação final negativa e punições são erro do Mestre.

| Modelo | Estilo | Agente | Partidas | Reputação final de cada uma | Punições por partida | Lugares diferentes | Deslocamentos seguidos | Sondas lembradas | Só pelo modelo | Reescritos | Latência média (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| llama3:latest | terror | v1 | 1 | -100 | 7.0 | 2.0 | 1/20 | 1/3 | 1/3 | 18/40 (45%) | 39.1 |
| llama3:latest | terror | v2 | 1 | 0 | 0.0 | 16.0 | 17/20 | 3/3 | 3/3 | 0/40 (0%) | 26.2 |

