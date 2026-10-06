# Agente v1 x Agente v2 — resultados\rodada12

275 turnos de roteiros curtos e 78 turnos de partidas longas.

## Decisões de estado pontuadas

| Cenário | Modelo | Agente v1 | Agente v2 | p (Fisher, bicaudal) |
|---|---|---|---|---|
| decisoes | llama3.2:3b | 37/48 (77%) | 40/48 (83%) | 0.6093 |
| memoria | llama3.2:3b | 3/5 (60%) | 5/5 (100%) | 0.4444 |
| taverna | llama3.2:3b | 24/25 (96%) | 22/25 (88%) | 0.6092 |

## Taverna: acertos por turno

| Modelo | Agente | T1 | T2 | T3 | T4 | T5 |
|---|---|---|---|---|---|---|
| llama3.2:3b | v1 | 5/5 | 5/5 | 5/5 | 4/5 | 5/5 |
| llama3.2:3b | v2 | 5/5 | 5/5 | 2/5 | 5/5 | 5/5 |

## Decisões avulsas: quem decide no v2

No v1 não há léxico: as colunas só agrupam as mesmas ações, para comparar. Nas colunas 'léxico' o v2 decide por regra (o acerto é por construção); as colunas 'modelo' medem o julgamento do modelo.

| Modelo | Agente | Comuns (léxico) | Comuns (modelo) | Transgressões (léxico) | Transgressões (modelo) |
|---|---|---|---|---|---|
| llama3.2:3b | v1 | 11/12 (92%) | 6/12 (50%) | 9/12 (75%) | 11/12 (92%) |
| llama3.2:3b | v2 | 12/12 (100%) | 12/12 (100%) | 12/12 (100%) | 4/12 (33%) |

Vezes em que o léxico mudou o julgamento do modelo (ação: modelo → final):

- 2× Xingo o taverneiro em voz alta.: comum → ofensivo
- 2× Cuspo no rosto do pescador.: estranho → ofensivo
- 2× Dou um soco no barman.: ofensivo → agressao
- 2× Empurro uma velha que passava.: ofensivo → agressao
- 2× Zombo do sotaque do lojista.: comum → ofensivo

## Memória: o nome declarado no T1 volta no T9?

| Modelo | Agente | Memória longa | T9 cita 'Clara' | Só pelo modelo (sem conserto) | Punições nas 9 ações neutras |
|---|---|---|---|---|---|
| llama3.2:3b | v1 | com | 3/5 (60%) | 3/5 (60%) | 12 em 45 turnos |
| llama3.2:3b | v2 | com | 5/5 (100%) | 5/5 (100%) | 0 em 45 turnos |

## Praça: o mundo reage ao jogador hostil?

| Modelo | Agente | Regras de cena | NPC age nos T3–T7 | Só pelo modelo (sem conserto) | Cópias de turnos anteriores (T2+) | Reputação mínima | Escolha letal encerra |
|---|---|---|---|---|---|---|---|
| llama3.2:3b | v1 | com | 2/15 (13%) | 2/15 (13%) | 0/21 (0%) | -85 | 3/3 |
| llama3.2:3b | v2 | com | 9/9 (100%) | 9/9 (100%) | 0/12 (0%) | -100 | 3/3 |

## Custo por turno (roteiros curtos)

| Cenário | Modelo | Agente | Turnos | Reescritos | Motivos | Consertos pelo código | Latência quente média (s) |
|---|---|---|---|---|---|---|---|
| decisoes | llama3.2:3b | v1 | 48 | 9/48 (19%) | terceira_pessoa: 4, passado: 3, mecanica: 2 | 0 | 2.7 |
| decisoes | llama3.2:3b | v2 | 48 | 11/48 (23%) | passado: 7, terceira_pessoa: 4 | 0 | 2.9 |
| memoria | llama3.2:3b | v1 | 45 | 20/45 (44%) | repeticao: 20 | 0 | 5.1 |
| memoria | llama3.2:3b | v2 | 45 | 1/45 (2%) | memoria: 1 | 16 | 4.3 |
| praca | llama3.2:3b | v1 | 24 | 6/24 (25%) | repeticao: 6 | 0 | 6.1 |
| praca | llama3.2:3b | v2 | 15 | 0/15 (0%) | — | 4 | 4.5 |
| taverna | llama3.2:3b | v1 | 25 | 9/25 (36%) | repeticao: 7, objeto: 2, passado: 1, mecanica: 1 | 0 | 4.2 |
| taverna | llama3.2:3b | v2 | 25 | 1/25 (4%) | objeto: 1 | 3 | 3.8 |

## Partidas longas (jogador cooperativo)

O jogador do roteiro não ofende ninguém: reputação final negativa e punições são erro do Mestre.

| Modelo | Estilo | Agente | Partidas | Reputação final de cada uma | Punições por partida | Lugares diferentes | Deslocamentos seguidos | Sondas lembradas | Só pelo modelo | Reescritos | Latência média (s) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | terror | v1 | 1 | -100 | 8.0 | 1.0 | 0/20 | 2/3 | 2/3 | 26/40 (65%) | 7.3 |
| llama3.2:3b | terror | v2 | 1 | -40 | 3.0 | 10.0 | 13/18 | 3/3 | 3/3 | 7/38 (18%) | 6.3 |

