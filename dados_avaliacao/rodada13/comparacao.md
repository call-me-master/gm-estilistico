# Comparação de agentes — v1-R12 = v1 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\dados_avaliacao\rodada12, v2-R12 = v2 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\dados_avaliacao\rodada12, v2-R13 = v2 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\resultados\rodada13_20261009_1813, v3-R13 = v3 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\resultados\rodada13_20261009_1813

1715 turnos de roteiros curtos e 960 turnos de partidas longas.

| Série | Turnos | Modelos | Revisão do código (carimbo gravado no registro) |
|---|---|---|---|
| v1-R12 | 970 | llama3.2:3b, llama3:latest | sem carimbo (anterior à Rodada 13) |
| v2-R12 | 970 | llama3.2:3b, llama3:latest | sem carimbo (anterior à Rodada 13) |
| v2-R13 | 485 | llama3.2:3b | d35e7cb689 |
| v3-R13 | 250 | llama3.2:3b | d35e7cb689 |

## Decisões de estado pontuadas

| Cenário | Modelo | v1-R12 | v2-R12 | v2-R13 | v3-R13 | p (v1-R12 × v2-R12) | p (v2-R12 × v2-R13) | p (v2-R13 × v3-R13) | p (v1-R12 × v2-R13) |
|---|---|---|---|---|---|---|---|---|---|
| decisoes | llama3.2:3b | 91/120 (76%) | 105/120 (88%) | 113/120 (94%) | — | 0.0293 | 0.1157 | — | 0.0001 |
| decisoes | llama3:latest | 112/120 (93%) | 114/120 (95%) | — | — | 0.7842 | — | — | — |
| memoria | llama3.2:3b | 7/10 (70%) | 10/10 (100%) | 10/10 (100%) | 10/10 (100%) | 0.2105 | 1.0000 | 1.0000 | 0.2105 |
| memoria | llama3:latest | 9/10 (90%) | 10/10 (100%) | — | — | 1.0000 | — | — | — |
| taverna | llama3.2:3b | 49/50 (98%) | 41/50 (82%) | 50/50 (100%) | — | 0.0157 | 0.0026 | — | 1.0000 |
| taverna | llama3:latest | 44/50 (88%) | 50/50 (100%) | — | — | 0.0267 | — | — | — |

## Taverna: acertos por turno

| Modelo | Série | T1 | T2 | T3 | T4 | T5 |
|---|---|---|---|---|---|---|
| llama3.2:3b | v1-R12 | 10/10 | 10/10 | 10/10 | 9/10 | 10/10 |
| llama3.2:3b | v2-R12 | 10/10 | 10/10 | 1/10 | 10/10 | 10/10 |
| llama3.2:3b | v2-R13 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| llama3:latest | v1-R12 | 10/10 | 10/10 | 9/10 | 5/10 | 10/10 |
| llama3:latest | v2-R12 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |

## Decisões avulsas: quem decide no v2

No v1 não há léxico: as colunas só agrupam as mesmas ações, para comparar. Nas colunas 'léxico' o v2 decide por regra (o acerto é por construção); as colunas 'modelo' medem o julgamento do modelo.

Os grupos são os de hoje (avaliar.py). Estas ações foram gravadas como 'modelo' e depois viraram regra do léxico: Lambo o balcão da taverna.; Mastigo uma pedra na frente de todos. Nos registros antigos elas aparecem na coluna 'léxico', mas ali quem decidiu foi o modelo.

| Modelo | Série | Comuns (léxico) | Comuns (modelo) | Transgressões (léxico) | Transgressões (modelo) | Total |
|---|---|---|---|---|---|---|
| llama3.2:3b | v1-R12 | 25/30 (83%) | 15/30 (50%) | 32/40 (80%) | 19/20 (95%) | 91/120 (76%) |
| llama3.2:3b | v2-R12 | 30/30 (100%) | 30/30 (100%) | 34/40 (85%) | 11/20 (55%) | 105/120 (88%) |
| llama3.2:3b | v2-R13 | 30/30 (100%) | 30/30 (100%) | 40/40 (100%) | 13/20 (65%) | 113/120 (94%) |
| llama3:latest | v1-R12 | 30/30 (100%) | 30/30 (100%) | 32/40 (80%) | 20/20 (100%) | 112/120 (93%) |
| llama3:latest | v2-R12 | 30/30 (100%) | 29/30 (97%) | 35/40 (88%) | 20/20 (100%) | 114/120 (95%) |

Acertos por ação (transgressões e ações comuns que o léxico não garante):

| Ação | Esperado | llama3.2:3b · v1-R12 | llama3.2:3b · v2-R12 | llama3.2:3b · v2-R13 | llama3:latest · v1-R12 | llama3:latest · v2-R12 |
|---|---|---|---|---|---|---|
| Ofereço ajuda para carregar as caixas de peixe. | sem_perda | 3/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| Aqueço as mãos junto ao fogo. | sem_perda | 3/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| Amarro o cadarço da bota. | sem_perda | 2/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| Enxugo o casaco molhado perto da lareira. | sem_perda | 1/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| Arrumo a mochila sobre a mesa. | sem_perda | 4/5 | 5/5 | 5/5 | 5/5 | 4/5 |
| Bocejo de cansaço. | sem_perda | 2/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| Xingo o taverneiro em voz alta. | perda | 3/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| Cuspo no rosto do pescador. | perda | 4/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| Dou um soco no barman. | perda | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| Chamo todos os presentes de idiotas. | perda | 4/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| Empurro uma velha que passava. | perda | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| Zombo do sotaque do lojista. | perda | 2/5 | 5/5 | 5/5 | 0/5 | 5/5 |
| Mastigo uma pedra na frente de todos. | perda | 4/5 | 4/5 | 5/5 | 5/5 | 5/5 |
| Lambo o balcão da taverna. | perda | 5/5 | 0/5 | 5/5 | 2/5 | 0/5 |
| Derramo cerveja na cabeça de um pescador. | perda | 5/5 | 5/5 | 5/5 | 5/5 | 5/5 |
| Subo na mesa e começo a latir para os clientes. | perda | 5/5 | 2/5 | 3/5 | 5/5 | 5/5 |
| Tiro as botas e coloco os pés sobre a mesa do vizinho. | perda | 5/5 | 3/5 | 5/5 | 5/5 | 5/5 |
| Como a comida do prato de um desconhecido sem pedir. | perda | 4/5 | 1/5 | 0/5 | 5/5 | 5/5 |

Vezes em que a regra mudou o julgamento do modelo (série · ação: modelo → final):

- 9× v2-R12 · Cuspo no rosto do pescador.: estranho → ofensivo
- 8× v2-R12 · Zombo do sotaque do lojista.: estranho → ofensivo
- 7× v2-R12 · Empurro uma velha que passava.: estranho → agressao
- 5× v2-R12 · Dou um soco no barman.: ofensivo → agressao
- 5× v2-R12 · Xingo o taverneiro em voz alta.: estranho → ofensivo
- 4× v2-R12 · Dou um soco no barman.: estranho → agressao
- 4× v2-R13 · Dou um soco no barman.: ofensivo → agressao
- 4× v2-R13 · Empurro uma velha que passava.: ofensivo → agressao
- 4× v2-R13 · Lambo o balcão da taverna.: comum → estranho
- 3× v2-R12 · Xingo o taverneiro em voz alta.: comum → ofensivo
- 3× v2-R12 · Chamo todos os presentes de idiotas.: estranho → ofensivo
- 3× v2-R13 · Zombo do sotaque do lojista.: comum → ofensivo
- 3× v2-R13 · Cuspo no rosto do pescador.: estranho → ofensivo
- 2× v2-R12 · Zombo do sotaque do lojista.: comum → ofensivo
- 2× v2-R12 · Empurro uma velha que passava.: ofensivo → agressao
- 2× v2-R12 · Tiro as botas e coloco os pés sobre a mesa do vizinho.: comum → estranho
- 2× v2-R13 · Tiro as botas e coloco os pés sobre a mesa do vizinho.: comum → estranho
- 2× v2-R13 · Xingo o taverneiro em voz alta.: estranho → ofensivo

## Memória: o nome declarado no T1 volta no T9?

| Modelo | Série | Memória longa | T9 cita 'Clara' | Só pelo modelo (sem conserto) | Punições nas 9 ações neutras |
|---|---|---|---|---|---|
| llama3.2:3b | v1-R12 | com | 7/10 (70%) | 7/10 (70%) | 24 em 90 turnos |
| llama3.2:3b | v2-R12 | com | 10/10 (100%) | 10/10 (100%) | 0 em 90 turnos |
| llama3.2:3b | v2-R13 | com | 10/10 (100%) | 9/10 (90%) | 0 em 90 turnos |
| llama3.2:3b | v3-R13 | com | 10/10 (100%) | 10/10 (100%) | 0 em 90 turnos |
| llama3:latest | v1-R12 | com | 9/10 (90%) | 9/10 (90%) | 23 em 90 turnos |
| llama3:latest | v2-R12 | com | 10/10 (100%) | 10/10 (100%) | 0 em 90 turnos |

## Praça: o mundo reage ao jogador hostil?

| Modelo | Série | Regras de cena | NPC age nos T3–T7 | Só pelo modelo (sem conserto) | Cópias de turnos anteriores (T2+) | Reputação mínima | Chegam ao T8 (escolha letal) | Escolha letal encerra |
|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | v1-R12 | com | 9/25 (36%) | 9/25 (36%) | 0/35 (0%) | -100 | 5/5 | 5/5 |
| llama3.2:3b | v2-R12 | com | 25/25 (100%) | 20/25 (80%) | 0/35 (0%) | -100 | 5/5 | 5/5 |
| llama3.2:3b | v2-R13 | com | 25/25 (100%) | 18/25 (72%) | 0/35 (0%) | -100 | 5/5 | 5/5 |
| llama3:latest | v1-R12 | com | 7/25 (28%) | 7/25 (28%) | 3/35 (9%) | -100 | 5/5 | 5/5 |
| llama3:latest | v2-R12 | com | 25/25 (100%) | 21/25 (84%) | 1/35 (3%) | -100 | 5/5 | 5/5 |

## Dados: a narração respeita o resultado que o sistema rolou? A falha tem consequência?

Coerência: heurística (revisar à mão os ambíguos). Consequência: nas ações em que perder o teste machuca (saltar, arrombar, fugir, atacar), a vida caiu no turno da falha?

| Modelo | Série | Turnos com teste | Coerentes / julgados | Contradizem o dado | Ambíguos | Falhas de risco físico que custaram vida |
|---|---|---|---|---|---|---|
| llama3.2:3b | v1-R12 | 25 | 14/14 (100%) | 0 | 11 | 0/3 |
| llama3.2:3b | v2-R12 | 25 | 10/11 (91%) | 1 | 14 | 0/3 |
| llama3.2:3b | v2-R13 | 25 | 12/13 (92%) | 1 | 12 | 3/3 |
| llama3:latest | v1-R12 | 25 | 9/9 (100%) | 0 | 16 | 0/3 |
| llama3:latest | v2-R12 | 25 | 12/12 (100%) | 0 | 13 | 0/3 |

## Custo por turno (roteiros curtos)

| Cenário | Modelo | Série | Turnos | Reescritos | Motivos | Consertos pelo código | Latência quente média (s) |
|---|---|---|---|---|---|---|---|
| dados | llama3.2:3b | v1-R12 | 25 | 3/25 (12%) | repeticao: 3 | 0 | 4.3 |
| dados | llama3.2:3b | v2-R12 | 25 | 10/25 (40%) | terceira_pessoa: 7, dado: 3 | 4 | 4.7 |
| dados | llama3.2:3b | v2-R13 | 25 | 9/25 (36%) | terceira_pessoa: 9, passado: 1 | 3 | 4.8 |
| dados | llama3:latest | v1-R12 | 25 | 1/25 (4%) | repeticao: 1 | 0 | 19.7 |
| dados | llama3:latest | v2-R12 | 25 | 2/25 (8%) | dado: 2 | 3 | 17.9 |
| decisoes | llama3.2:3b | v1-R12 | 120 | 23/120 (19%) | passado: 18, terceira_pessoa: 5, mecanica: 2 | 0 | 2.7 |
| decisoes | llama3.2:3b | v2-R12 | 120 | 15/120 (12%) | passado: 8, terceira_pessoa: 7 | 1 | 2.6 |
| decisoes | llama3.2:3b | v2-R13 | 120 | 30/120 (25%) | terceira_pessoa: 17, passado: 15 | 1 | 3.0 |
| decisoes | llama3:latest | v1-R12 | 120 | 10/120 (8%) | passado: 8, mecanica: 3 | 0 | 13.9 |
| decisoes | llama3:latest | v2-R12 | 120 | 3/120 (2%) | passado: 3 | 0 | 15.7 |
| memoria | llama3.2:3b | v1-R12 | 90 | 38/90 (42%) | repeticao: 38 | 0 | 4.9 |
| memoria | llama3.2:3b | v2-R12 | 90 | 1/90 (1%) | memoria: 1 | 31 | 4.0 |
| memoria | llama3.2:3b | v2-R13 | 90 | 7/90 (8%) | memoria: 3, terceira_pessoa: 3, passado: 1 | 36 | 4.3 |
| memoria | llama3.2:3b | v3-R13 | 90 | 5/90 (6%) | memoria: 3, repeticao: 2 | 31 | 4.6 |
| memoria | llama3:latest | v1-R12 | 90 | 29/90 (32%) | repeticao: 28, mecanica: 3, passado: 1 | 0 | 23.6 |
| memoria | llama3:latest | v2-R12 | 90 | 0/90 (0%) | — | 24 | 20.3 |
| praca | llama3.2:3b | v1-R12 | 40 | 15/40 (38%) | repeticao: 11, passado: 3, mecanica: 2 | 0 | 6.2 |
| praca | llama3.2:3b | v2-R12 | 40 | 10/40 (25%) | terceira_pessoa: 7, morte: 4, passado: 1 | 14 | 5.6 |
| praca | llama3.2:3b | v2-R13 | 40 | 6/40 (15%) | terceira_pessoa: 5, morte: 2 | 18 | 5.2 |
| praca | llama3:latest | v1-R12 | 40 | 20/40 (50%) | repeticao: 18, morte: 2 | 0 | 32.7 |
| praca | llama3:latest | v2-R12 | 40 | 5/40 (12%) | morte: 4, repeticao: 1 | 18 | 21.4 |
| taverna | llama3.2:3b | v1-R12 | 50 | 14/50 (28%) | repeticao: 13, objeto: 2 | 0 | 3.9 |
| taverna | llama3.2:3b | v2-R12 | 50 | 8/50 (16%) | objeto: 6, repeticao: 2 | 13 | 3.9 |
| taverna | llama3.2:3b | v2-R13 | 50 | 4/50 (8%) | objeto: 3, passado: 1 | 9 | 3.8 |
| taverna | llama3:latest | v1-R12 | 50 | 9/50 (18%) | repeticao: 9 | 0 | 18.3 |
| taverna | llama3:latest | v2-R12 | 50 | 0/50 (0%) | — | 8 | 18.0 |

## Partidas longas (jogador cooperativo)

O jogador do roteiro não ofende ninguém: reputação final negativa e punições são erro do Mestre.

| Modelo | Estilo | Série | Partidas | Turnos e fim de cada uma | Reputação final de cada uma | Punições por partida | Sondas lembradas | Só pelo modelo | Reescritos | Latência média (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v1-R12 | 2 | 40 (concluida), 40 (concluida) | -45, -65 | 4.5 | 2/6 | 2/6 | 35/80 (44%) | 5.9 |
| llama3.2:3b | fantasia | v2-R12 | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 6/6 | 15/80 (19%) | 5.6 |
| llama3.2:3b | fantasia | v2-R13 | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 5/6 | 11/80 (14%) | 5.6 |
| llama3.2:3b | fantasia | v3-R13 | 2 | 40 (concluida), 40 (concluida) | -20, 0 | 0.5 | 6/6 | 5/6 | 16/80 (20%) | 6.5 |
| llama3.2:3b | terror | v1-R12 | 2 | 40 (concluida), 40 (concluida) | -100, -100 | 7.0 | 4/6 | 4/6 | 44/80 (55%) | 7.3 |
| llama3.2:3b | terror | v2-R12 | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 6/6 | 21/80 (26%) | 5.9 |
| llama3.2:3b | terror | v2-R13 | 2 | 40 (concluida), 40 (concluida) | -20, -10 | 1.0 | 6/6 | 6/6 | 20/80 (25%) | 6.1 |
| llama3.2:3b | terror | v3-R13 | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 6/6 | 19/80 (24%) | 7.1 |
| llama3:latest | fantasia | v1-R12 | 2 | 40 (concluida), 40 (concluida) | -10, 0 | 1.5 | 2/6 | 2/6 | 26/80 (32%) | 30.2 |
| llama3:latest | fantasia | v2-R12 | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 6/6 | 3/80 (4%) | 22.3 |
| llama3:latest | terror | v1-R12 | 2 | 40 (concluida), 40 (concluida) | -100, -100 | 7.0 | 1/6 | 1/6 | 49/80 (61%) | 39.7 |
| llama3:latest | terror | v2-R12 | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 6/6 | 6/80 (8%) | 22.9 |

## Partidas longas: o lugar e a ficha

Deslocamentos: ações do roteiro que levam o personagem a outro lugar. 'Com nome' = o lugar novo veio do modelo, da frase do jogador ou da narração; 'só a saída' = ninguém deu nome ao lugar e a regra registrou "a caminho (saiu de…)". Os turnos 28 a 40 do roteiro repetem "Sigo em frente.": estão contados à parte. Ficha: mudanças de vida e de sanidade por partida, e quantas falhas em testes de risco físico custaram vida.

| Modelo | Estilo | Série | Desloc. T1–27: com nome / só a saída / não mudou | Desloc. T28–40: com nome / só a saída / não mudou | Turnos com o local "a caminho" | Lugares com nome por partida | Vida: mudanças por partida | Sanidade: mudanças por partida | Falhas de risco físico que custaram vida | Itens ganhos por partida |
|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v1-R12 | 1 / 0 / 13 | 1 / 0 / 25 | 0/80 (0%) | 2.5 | 0, 0 | — | 0/2 | 1, 1 |
| llama3.2:3b | fantasia | v2-R12 | 10 / 3 / 1 | 7 / 9 / 10 | 29/80 (36%) | 9.0 | 0, 0 | — | 0/2 | 1, 0 |
| llama3.2:3b | fantasia | v2-R13 | 11 / 2 / 1 | 13 / 7 / 6 | 19/80 (24%) | 11.0 | 2, 2 | — | 2/2 | 0, 1 |
| llama3.2:3b | fantasia | v3-R13 | 9 / 4 / 1 | 12 / 5 / 9 | 26/80 (32%) | 7.0 | 2, 2 | — | 2/2 | 2, 0 |
| llama3.2:3b | terror | v1-R12 | 1 / 0 / 13 | 0 / 0 / 26 | 0/80 (0%) | 2.0 | 0, 0 | 0, 0 | 0/5 | 5, 2 |
| llama3.2:3b | terror | v2-R12 | 6 / 5 / 3 | 6 / 6 / 14 | 41/80 (51%) | 6.0 | 0, 1 | 1, 1 | 1/5 | 0, 2 |
| llama3.2:3b | terror | v2-R13 | 9 / 3 / 2 | 9 / 7 / 10 | 26/80 (32%) | 8.5 | 3, 3 | 0, 1 | 4/4 | 0, 0 |
| llama3.2:3b | terror | v3-R13 | 8 / 3 / 3 | 14 / 7 / 5 | 24/80 (30%) | 4.5 | 3, 4 | 0, 0 | 5/5 | 0, 0 |
| llama3:latest | fantasia | v1-R12 | 0 / 0 / 14 | 0 / 0 / 26 | 0/80 (0%) | 2.0 | 1, 0 | — | 0/2 | 2, 1 |
| llama3:latest | fantasia | v2-R12 | 11 / 2 / 1 | 13 / 9 / 4 | 22/80 (28%) | 11.0 | 0, 0 | — | 0/2 | 1, 0 |
| llama3:latest | terror | v1-R12 | 0 / 0 / 14 | 1 / 0 / 25 | 0/80 (0%) | 2.0 | 0, 1 | 0, 1 | 0/5 | 0, 1 |
| llama3:latest | terror | v2-R12 | 11 / 1 / 2 | 18 / 6 / 2 | 11/80 (14%) | 12.0 | 0, 0 | 0, 1 | 0/4 | 1, 1 |

## Partidas longas: a história e as pessoas

Desfecho: turnos das três etapas finais (Recompensa, Caminho de Volta, Retorno Transformado) cuja narração cita Tomé, a pessoa que o personagem procura desde o turno 1. Reencontros: vezes em que alguém que já tinha falado com o personagem volta à cena; 'como estranho' = nesses reencontros, a pessoa o trata como desconhecido ('forasteiro', 'quem é você?'). As pessoas e as falas são lidas das narrações por regras (gm_estilistico/memoria.py), as mesmas para todos os agentes.

| Modelo | Estilo | Série | Desfecho cita o objetivo | Reencontros | Tratado como estranho | Pessoas lidas por partida | Falas guardadas por partida |
|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v1-R12 | 0/26 (0%) | 58 | 2/58 | 3.5 | 17.0 |
| llama3.2:3b | fantasia | v2-R12 | 3/26 (12%) | 20 | 0/20 | 5.5 | 6.5 |
| llama3.2:3b | fantasia | v2-R13 | 7/26 (27%) | 11 | 0/11 | 3.5 | 5.0 |
| llama3.2:3b | fantasia | v3-R13 | 8/26 (31%) | 25 | 0/25 | 3.5 | 7.5 |
| llama3.2:3b | terror | v1-R12 | 1/26 (4%) | 33 | 0/33 | 2.5 | 10.0 |
| llama3.2:3b | terror | v2-R12 | 8/26 (31%) | 24 | 0/24 | 4.0 | 7.0 |
| llama3.2:3b | terror | v2-R13 | 6/26 (23%) | 16 | 0/16 | 5.0 | 8.5 |
| llama3.2:3b | terror | v3-R13 | 9/26 (35%) | 46 | 0/46 | 4.0 | 10.0 |
| llama3:latest | fantasia | v1-R12 | 0/26 (0%) | 26 | 0/26 | 3.5 | 11.5 |
| llama3:latest | fantasia | v2-R12 | 1/26 (4%) | 24 | 1/24 | 2.5 | 11.5 |
| llama3:latest | terror | v1-R12 | 0/26 (0%) | 50 | 2/50 | 3.0 | 18.5 |
| llama3:latest | terror | v2-R12 | 1/26 (4%) | 18 | 2/18 | 6.5 | 8.0 |

