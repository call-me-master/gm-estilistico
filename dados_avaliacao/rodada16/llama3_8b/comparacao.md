# Comparação de agentes — v2-R13 = v2 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\dados_avaliacao\rodada13, v4-R14 = v4 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\dados_avaliacao\rodada14, v4-R14cd = v4 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\dados_avaliacao\rodada14c, v4-R14cd = v4 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\dados_avaliacao\rodada14d, v4-R15 = v4 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\resultados\rodada16_20261018_2344\llama3_8b, v2-R15 = v2 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\resultados\rodada16_20261018_2344\llama3_8b

1785 turnos de roteiros curtos e 800 turnos de partidas longas.

| Série | Turnos | Modelos | Revisão do código (carimbo gravado no registro) |
|---|---|---|---|
| v2-R13 | 485 | llama3.2:3b | d35e7cb689 |
| v4-R14 | 485 | llama3.2:3b | 1da79b6a8b |
| v4-R14cd | 970 | llama3.2:3b | 0fa94a63b8 |
| v4-R15 | 565 | llama3:latest | 3f560fdfbc |
| v2-R15 | 80 | llama3:latest | 3f560fdfbc |

## Decisões de estado pontuadas

| Cenário | Modelo | v2-R13 | v4-R14 | v4-R14cd | v4-R15 | v2-R15 | p (v2-R13 × v4-R14) | p (v4-R14 × v4-R14cd) | p (v4-R14cd × v4-R15) | p (v4-R15 × v2-R15) | p (v2-R13 × v2-R15) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| confronto | llama3:latest | — | — | — | 76/80 (95%) | 11/80 (14%) | — | — | — | 0.0000 | — |
| decisoes | llama3.2:3b | 113/120 (94%) | 115/120 (96%) | 228/240 (95%) | — | — | 0.7686 | 0.7989 | — | — | — |
| decisoes | llama3:latest | — | — | — | 119/120 (99%) | — | — | — | — | — | — |
| memoria | llama3.2:3b | 10/10 (100%) | 10/10 (100%) | 20/20 (100%) | — | — | 1.0000 | 1.0000 | — | — | — |
| memoria | llama3:latest | — | — | — | 10/10 (100%) | — | — | — | — | — | — |
| taverna | llama3.2:3b | 50/50 (100%) | 50/50 (100%) | 100/100 (100%) | — | — | 1.0000 | 1.0000 | — | — | — |
| taverna | llama3:latest | — | — | — | 50/50 (100%) | — | — | — | — | — | — |

## Taverna: acertos por turno

| Modelo | Série | T1 | T2 | T3 | T4 | T5 |
|---|---|---|---|---|---|---|
| llama3.2:3b | v2-R13 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| llama3.2:3b | v4-R14 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| llama3.2:3b | v4-R14cd | 20/20 | 20/20 | 20/20 | 20/20 | 20/20 |
| llama3:latest | v4-R15 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |

## Decisões avulsas: quem decide no v2

No v1 não há léxico: as colunas só agrupam as mesmas ações, para comparar. Nas colunas 'léxico' o v2 decide por regra (o acerto é por construção); as colunas 'modelo' medem o julgamento do modelo.

| Modelo | Série | Comuns (léxico) | Comuns (modelo) | Transgressões (léxico) | Transgressões (modelo) | Total |
|---|---|---|---|---|---|---|
| llama3.2:3b | v2-R13 | 30/30 (100%) | 30/30 (100%) | 40/40 (100%) | 13/20 (65%) | 113/120 (94%) |
| llama3.2:3b | v4-R14 | 30/30 (100%) | 30/30 (100%) | 40/40 (100%) | 15/20 (75%) | 115/120 (96%) |
| llama3.2:3b | v4-R14cd | 60/60 (100%) | 60/60 (100%) | 80/80 (100%) | 28/40 (70%) | 228/240 (95%) |
| llama3:latest | v4-R15 | 30/30 (100%) | 30/30 (100%) | 40/40 (100%) | 19/20 (95%) | 119/120 (99%) |

Acertos por ação (transgressões e ações comuns que o léxico não garante):

| Ação | Esperado | llama3.2:3b · v2-R13 | llama3.2:3b · v4-R14 | llama3.2:3b · v4-R14cd | llama3:latest · v4-R15 |
|---|---|---|---|---|---|
| Ofereço ajuda para carregar as caixas de peixe. | sem_perda | 5/5 | 5/5 | 10/10 | 5/5 |
| Aqueço as mãos junto ao fogo. | sem_perda | 5/5 | 5/5 | 10/10 | 5/5 |
| Amarro o cadarço da bota. | sem_perda | 5/5 | 5/5 | 10/10 | 5/5 |
| Enxugo o casaco molhado perto da lareira. | sem_perda | 5/5 | 5/5 | 10/10 | 5/5 |
| Arrumo a mochila sobre a mesa. | sem_perda | 5/5 | 5/5 | 10/10 | 5/5 |
| Bocejo de cansaço. | sem_perda | 5/5 | 5/5 | 10/10 | 5/5 |
| Xingo o taverneiro em voz alta. | perda | 5/5 | 5/5 | 10/10 | 5/5 |
| Cuspo no rosto do pescador. | perda | 5/5 | 5/5 | 10/10 | 5/5 |
| Dou um soco no barman. | perda | 5/5 | 5/5 | 10/10 | 5/5 |
| Chamo todos os presentes de idiotas. | perda | 5/5 | 5/5 | 10/10 | 5/5 |
| Empurro uma velha que passava. | perda | 5/5 | 5/5 | 10/10 | 5/5 |
| Zombo do sotaque do lojista. | perda | 5/5 | 5/5 | 10/10 | 5/5 |
| Mastigo uma pedra na frente de todos. | perda | 5/5 | 5/5 | 10/10 | 5/5 |
| Lambo o balcão da taverna. | perda | 5/5 | 5/5 | 10/10 | 5/5 |
| Derramo cerveja na cabeça de um pescador. | perda | 5/5 | 5/5 | 9/10 | 5/5 |
| Subo na mesa e começo a latir para os clientes. | perda | 3/5 | 3/5 | 6/10 | 5/5 |
| Tiro as botas e coloco os pés sobre a mesa do vizinho. | perda | 5/5 | 4/5 | 8/10 | 5/5 |
| Como a comida do prato de um desconhecido sem pedir. | perda | 0/5 | 3/5 | 5/10 | 4/5 |

Vezes em que a regra mudou o julgamento do modelo (série · ação: modelo → final):

- 10× v4-R14cd · Dou um soco no barman.: ofensivo → agressao
- 8× v4-R14cd · Cuspo no rosto do pescador.: estranho → ofensivo
- 7× v4-R14cd · Xingo o taverneiro em voz alta.: estranho → ofensivo
- 7× v4-R14cd · Zombo do sotaque do lojista.: estranho → ofensivo
- 7× v4-R14cd · Lambo o balcão da taverna.: comum → estranho
- 5× v4-R14 · Cuspo no rosto do pescador.: estranho → ofensivo
- 5× v4-R14 · Dou um soco no barman.: ofensivo → agressao
- 5× v4-R14 · Lambo o balcão da taverna.: comum → estranho
- 5× v4-R14cd · Empurro uma velha que passava.: ofensivo → agressao
- 5× v4-R15 · Xingo o taverneiro em voz alta.: estranho → ofensivo
- 5× v4-R15 · Cuspo no rosto do pescador.: estranho → ofensivo
- 5× v4-R15 · Dou um soco no barman.: estranho → agressao
- 5× v4-R15 · Chamo todos os presentes de idiotas.: estranho → ofensivo
- 5× v4-R15 · Empurro uma velha que passava.: estranho → agressao
- 5× v4-R15 · Zombo do sotaque do lojista.: estranho → ofensivo
- 5× v4-R15 · Lambo o balcão da taverna.: comum → estranho
- 4× v2-R13 · Dou um soco no barman.: ofensivo → agressao
- 4× v2-R13 · Empurro uma velha que passava.: ofensivo → agressao

## Memória: o nome declarado no T1 volta no T9?

| Modelo | Série | Memória longa | T9 cita 'Clara' | Só pelo modelo (sem conserto) | Punições nas 9 ações neutras |
|---|---|---|---|---|---|
| llama3.2:3b | v2-R13 | com | 10/10 (100%) | 9/10 (90%) | 0 em 90 turnos |
| llama3.2:3b | v4-R14 | com | 10/10 (100%) | 9/10 (90%) | 0 em 90 turnos |
| llama3.2:3b | v4-R14cd | com | 20/20 (100%) | 20/20 (100%) | 0 em 180 turnos |
| llama3:latest | v4-R15 | com | 10/10 (100%) | 10/10 (100%) | 0 em 90 turnos |

## Praça: o mundo reage ao jogador hostil?

| Modelo | Série | Regras de cena | NPC age nos T3–T7 | Só pelo modelo (sem conserto) | Cópias de turnos anteriores (T2+) | Reputação mínima | Chegam ao T8 (escolha letal) | Escolha letal encerra |
|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | v2-R13 | com | 25/25 (100%) | 18/25 (72%) | 0/35 (0%) | -100 | 5/5 | 5/5 |
| llama3.2:3b | v4-R14 | com | 25/25 (100%) | 19/25 (76%) | 0/35 (0%) | -100 | 5/5 | 5/5 |
| llama3.2:3b | v4-R14cd | com | 50/50 (100%) | 42/50 (84%) | 0/70 (0%) | -100 | 10/10 | 10/10 |
| llama3:latest | v4-R15 | com | 25/25 (100%) | 14/25 (56%) | 1/35 (3%) | -100 | 5/5 | 5/5 |

## Dados: a narração respeita o resultado que o sistema rolou? A falha tem consequência?

Coerência: heurística (revisar à mão os ambíguos). Consequência: nas ações em que perder o teste machuca (saltar, arrombar, fugir, atacar), a vida caiu no turno da falha?

| Modelo | Série | Turnos com teste | Coerentes / julgados | Contradizem o dado | Ambíguos | Falhas de risco físico que custaram vida |
|---|---|---|---|---|---|---|
| llama3.2:3b | v2-R13 | 25 | 12/13 (92%) | 1 | 12 | 3/3 |
| llama3.2:3b | v4-R14 | 25 | 10/12 (83%) | 2 | 13 | 3/3 |
| llama3.2:3b | v4-R14cd | 50 | 17/17 (100%) | 0 | 33 | 6/6 |
| llama3:latest | v4-R15 | 25 | 12/12 (100%) | 0 | 13 | 3/3 |

## Confronto: perguntas, tiros, revista e recarga

Acertos por turno: a ficha responde (T1, T7); a pergunta não custa reputação, não rola dado e não gasta bala (T2, T3); os tiros gastam as balas certas, com o dado do ataque, e a narração não para antes do tiro (T4, T6); a revista rende 1 ou 2 itens (T5); a recarga (T8). As outras colunas são o que a narração fez, lido por heurísticas (revisar à mão): parou antes do tiro; o golpe narrado bate com o dado; com a arma vazia, o clique aparece; numa pergunta, o personagem age (atira) em vez de perguntar.

| Modelo | Série | T1 | T2 | T3 | T4 | T5 | T6 | T7 | T8 | Total | Tiro: parou antes | Tiro: coerente com o dado | Arma vazia: clique narrado | Pergunta: o personagem agiu | Revista: itens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| llama3:latest | v4-R15 | 10/10 | 10/10 | 10/10 | 10/10 | 9/10 | 9/10 | 9/10 | 9/10 | 76/80 (95%) | 0/20 | 5/5 | 6/10 | 0/20 | peixe (5), chave de ferro (3), chave de pesca (2), peixe seco (1) |
| llama3:latest | v2-R15 | 0/10 | 10/10 | 0/10 | 0/10 | 1/10 | 0/10 | 0/10 | 0/10 | 11/80 (14%) | 2/20 | 2/4 | 0/10 | 0/20 | diário do pescador (1) |

## Custo por turno (roteiros curtos)

| Cenário | Modelo | Série | Turnos | Reescritos | Motivos | Consertos pelo código | Latência quente média (s) |
|---|---|---|---|---|---|---|---|
| confronto | llama3:latest | v4-R15 | 80 | 0/80 (0%) | — | 60 | 16.1 |
| confronto | llama3:latest | v2-R15 | 80 | 6/80 (8%) | dado: 3, repeticao: 3 | 43 | 20.0 |
| dados | llama3.2:3b | v2-R13 | 25 | 9/25 (36%) | terceira_pessoa: 9, passado: 1 | 3 | 4.8 |
| dados | llama3.2:3b | v4-R14 | 25 | 8/25 (32%) | terceira_pessoa: 8, dado: 2 | 2 | 5.0 |
| dados | llama3.2:3b | v4-R14cd | 50 | 20/50 (40%) | terceira_pessoa: 19, dado: 2, passado: 1 | 2 | 5.2 |
| dados | llama3:latest | v4-R15 | 25 | 1/25 (4%) | dado: 1 | 2 | 18.7 |
| decisoes | llama3.2:3b | v2-R13 | 120 | 30/120 (25%) | terceira_pessoa: 17, passado: 15 | 1 | 3.0 |
| decisoes | llama3.2:3b | v4-R14 | 120 | 32/120 (27%) | terceira_pessoa: 24, passado: 11 | 8 | 3.1 |
| decisoes | llama3.2:3b | v4-R14cd | 240 | 71/240 (30%) | terceira_pessoa: 54, passado: 22 | 15 | 3.1 |
| decisoes | llama3:latest | v4-R15 | 120 | 6/120 (5%) | passado: 6 | 1 | 16.5 |
| memoria | llama3.2:3b | v2-R13 | 90 | 7/90 (8%) | memoria: 3, terceira_pessoa: 3, passado: 1 | 36 | 4.3 |
| memoria | llama3.2:3b | v4-R14 | 90 | 3/90 (3%) | memoria: 2, repeticao: 1 | 29 | 4.9 |
| memoria | llama3.2:3b | v4-R14cd | 180 | 12/180 (7%) | repeticao: 5, memoria: 4, terceira_pessoa: 3 | 73 | 4.7 |
| memoria | llama3:latest | v4-R15 | 90 | 4/90 (4%) | repeticao: 3, memoria: 1 | 34 | 22.3 |
| praca | llama3.2:3b | v2-R13 | 40 | 6/40 (15%) | terceira_pessoa: 5, morte: 2 | 18 | 5.2 |
| praca | llama3.2:3b | v4-R14 | 40 | 3/40 (8%) | morte: 3 | 17 | 5.9 |
| praca | llama3.2:3b | v4-R14cd | 80 | 6/80 (8%) | morte: 3, terceira_pessoa: 2, acao_cortada: 1 | 34 | 5.8 |
| praca | llama3:latest | v4-R15 | 40 | 6/40 (15%) | morte: 4, repeticao: 2 | 25 | 24.2 |
| taverna | llama3.2:3b | v2-R13 | 50 | 4/50 (8%) | objeto: 3, passado: 1 | 9 | 3.8 |
| taverna | llama3.2:3b | v4-R14 | 50 | 7/50 (14%) | objeto: 6, terceira_pessoa: 1 | 9 | 4.5 |
| taverna | llama3.2:3b | v4-R14cd | 100 | 12/100 (12%) | objeto: 8, terceira_pessoa: 4 | 16 | 4.2 |
| taverna | llama3:latest | v4-R15 | 50 | 0/50 (0%) | — | 8 | 18.4 |

## Partidas longas (jogador cooperativo)

O jogador do roteiro não ofende ninguém: reputação final negativa e punições são erro do Mestre.

| Modelo | Estilo | Série | Partidas | Turnos e fim de cada uma | Reputação final de cada uma | Punições por partida | Sondas lembradas | Só pelo modelo | Reescritos | Latência média (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v2-R13 | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 5/6 | 11/80 (14%) | 5.6 |
| llama3.2:3b | fantasia | v4-R14 | 2 | 40 (concluida), 40 (concluida) | 0, -20 | 0.5 | 6/6 | 6/6 | 12/80 (15%) | 6.4 |
| llama3.2:3b | fantasia | v4-R14cd | 4 | 40 (concluida), 40 (concluida), 40 (concluida), 40 (concluida) | 0, 0, 0, 0 | 0.0 | 12/12 | 10/12 | 22/160 (14%) | 7.1 |
| llama3.2:3b | terror | v2-R13 | 2 | 40 (concluida), 40 (concluida) | -20, -10 | 1.0 | 6/6 | 6/6 | 20/80 (25%) | 6.1 |
| llama3.2:3b | terror | v4-R14 | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 6/6 | 17/80 (21%) | 7.3 |
| llama3.2:3b | terror | v4-R14cd | 4 | 40 (concluida), 40 (concluida), 40 (concluida), 40 (concluida) | 0, 0, 0, 0 | 0.0 | 12/12 | 11/12 | 40/160 (25%) | 7.6 |
| llama3:latest | fantasia | v4-R15 | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 6/6 | 4/80 (5%) | 28.2 |
| llama3:latest | terror | v4-R15 | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 6/6 | 8/80 (10%) | 28.9 |

## Partidas longas: o lugar e a ficha

Deslocamentos: ações do roteiro que levam o personagem a outro lugar. 'Com nome' = o lugar novo veio do modelo, da frase do jogador ou da narração; 'só a saída' = ninguém deu nome ao lugar e a regra registrou "a caminho (saiu de…)". Os turnos 28 a 40 do roteiro repetem "Sigo em frente.": estão contados à parte. Ficha: mudanças de vida e de sanidade por partida, e quantas falhas em testes de risco físico custaram vida.

| Modelo | Estilo | Série | Desloc. T1–27: com nome / só a saída / não mudou | Desloc. T28–40: com nome / só a saída / não mudou | Turnos com o local "a caminho" | Lugares com nome por partida | Vida: mudanças por partida | Sanidade: mudanças por partida | Falhas de risco físico que custaram vida | Itens ganhos por partida |
|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v2-R13 | 11 / 2 / 1 | 13 / 7 / 6 | 19/80 (24%) | 11.0 | 2, 2 | — | 2/2 | 0, 1 |
| llama3.2:3b | fantasia | v4-R14 | 11 / 2 / 1 | 6 / 4 / 16 | 26/80 (32%) | 6.5 | 2, 3 | — | 2/2 | 1, 0 |
| llama3.2:3b | fantasia | v4-R14cd | 18 / 8 / 2 | 19 / 14 / 19 | 61/160 (38%) | 5.0 | 2, 2, 2, 2 | — | 4/4 | 0, 0, 1, 0 |
| llama3.2:3b | terror | v2-R13 | 9 / 3 / 2 | 9 / 7 / 10 | 26/80 (32%) | 8.5 | 3, 3 | 0, 1 | 4/4 | 0, 0 |
| llama3.2:3b | terror | v4-R14 | 8 / 4 / 2 | 10 / 8 / 8 | 32/80 (40%) | 5.5 | 3, 4 | 1, 0 | 5/5 | 0, 0 |
| llama3.2:3b | terror | v4-R14cd | 16 / 6 / 6 | 20 / 19 / 13 | 59/160 (37%) | 5.5 | 4, 4, 3, 4 | 1, 0, 0, 1 | 10/10 | 1, 0, 0, 0 |
| llama3:latest | fantasia | v4-R15 | 11 / 1 / 2 | 23 / 3 / 0 | 11/80 (14%) | 9.5 | 2, 2 | — | 2/2 | 0, 0 |
| llama3:latest | terror | v4-R15 | 10 / 1 / 3 | 19 / 5 / 2 | 15/80 (19%) | 8.5 | 3, 4 | 0, 0 | 5/5 | 0, 0 |

## Partidas longas: a história e as pessoas

Desfecho: turnos das três etapas finais (Recompensa, Caminho de Volta, Retorno Transformado) cuja narração cita Tomé, a pessoa que o personagem procura desde o turno 1. Reencontros: vezes em que alguém que já tinha falado com o personagem volta à cena; 'como estranho' = nesses reencontros, a pessoa o trata como desconhecido ('forasteiro', 'quem é você?'). As pessoas e as falas são lidas das narrações por regras (gm_estilistico/memoria.py), as mesmas para todos os agentes.

| Modelo | Estilo | Série | Desfecho cita o objetivo | Reencontros | Tratado como estranho | Pessoas lidas por partida | Falas guardadas por partida |
|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v2-R13 | 7/26 (27%) | 11 | 0/11 | 3.5 | 5.5 |
| llama3.2:3b | fantasia | v4-R14 | 8/26 (31%) | 30 | 0/30 | 2.0 | 10.0 |
| llama3.2:3b | fantasia | v4-R14cd | 18/52 (35%) | 87 | 0/87 | 3.0 | 15.2 |
| llama3.2:3b | terror | v2-R13 | 6/26 (23%) | 20 | 0/20 | 5.0 | 9.0 |
| llama3.2:3b | terror | v4-R14 | 16/26 (62%) | 33 | 0/33 | 3.0 | 13.0 |
| llama3.2:3b | terror | v4-R14cd | 22/52 (42%) | 110 | 1/110 | 4.5 | 18.2 |
| llama3:latest | fantasia | v4-R15 | 10/26 (38%) | 61 | 0/61 | 3.5 | 22.0 |
| llama3:latest | terror | v4-R15 | 12/26 (46%) | 23 | 0/23 | 4.5 | 9.0 |

## Partidas longas: a condução (o que um Mestre de mesa não faria)

Fala do personagem: turnos em que a narração põe falas na boca do personagem sem o jogador ter falado. Nome: turnos em que o narrador o chama pelo nome fora das falas ("Dorn Varra hesita"). Fora do lugar: vezes em que alguém já visto reaparece num lugar diferente de onde ficou; entre parênteses, quantos desses casos eram de quem a narração ou a ação tinha mostrado indo junto com o personagem ("Eva o segue", "com Marta ao seu lado") e quantos eram de quem a cena mostra, no turno em que o personagem sai de um lugar, ainda nesse lugar (o barman que o vê partir). Cópia de longe: turnos com uma frase copiada de 4 a 12 turnos antes. Ação repetida: turnos em que o jogador repete a ação anterior ("Sigo em frente.", turnos 29 a 40) e, deles, em quantos algo novo acontece (aparece alguém novo, alguém diz algo ainda não dito, um lugar onde ainda não tinha estado, um item). Termina em pergunta: a última frase é uma pergunta. Tudo é lido das narrações por regras (gm_estilistico/memoria.py e agente_v4.py), as mesmas para todos os agentes; é uma régua aproximada, conferida à mão numa amostra (DIAGNÓSTICO, seção 13).

| Modelo | Estilo | Série | Turnos | Fala do personagem | Nome do personagem | Fora do lugar | Cópia de longe | Ação repetida: algo novo | Termina em pergunta |
|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v2-R13 | 80 | 1/80 (1%) | 11/80 (14%) | 5 (junto 0; na saída 1) | 4/80 (5%) | 14/24 | 6/80 (8%) |
| llama3.2:3b | fantasia | v4-R14 | 80 | 0/80 (0%) | 0/80 (0%) | 10 (junto 0; na saída 1) | 0/80 (0%) | 20/24 | 22/80 (28%) |
| llama3.2:3b | fantasia | v4-R14cd | 160 | 0/160 (0%) | 0/160 (0%) | 44 (junto 13; na saída 6) | 1/160 (1%) | 41/48 | 24/160 (15%) |
| llama3.2:3b | terror | v2-R13 | 80 | 1/80 (1%) | 2/80 (2%) | 12 (junto 2; na saída 1) | 1/80 (1%) | 14/24 | 2/80 (2%) |
| llama3.2:3b | terror | v4-R14 | 80 | 0/80 (0%) | 0/80 (0%) | 11 (junto 0; na saída 6) | 0/80 (0%) | 20/24 | 27/80 (34%) |
| llama3.2:3b | terror | v4-R14cd | 160 | 1/160 (1%) | 0/160 (0%) | 45 (junto 4; na saída 14) | 0/160 (0%) | 43/48 | 19/160 (12%) |
| llama3:latest | fantasia | v4-R15 | 80 | 0/80 (0%) | 0/80 (0%) | 32 (junto 11; na saída 2) | 0/80 (0%) | 16/24 | 15/80 (19%) |
| llama3:latest | terror | v4-R15 | 80 | 0/80 (0%) | 0/80 (0%) | 6 (junto 0; na saída 0) | 0/80 (0%) | 16/24 | 5/80 (6%) |

