# Comparação de agentes — v2-R13 = v2 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\dados_avaliacao\rodada13, v3-R13 = v3 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\dados_avaliacao\rodada13, v4-R14 = v4 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\resultados\rodada14_20261010_1355

740 turnos de roteiros curtos e 480 turnos de partidas longas.

| Série | Turnos | Modelos | Revisão do código (carimbo gravado no registro) |
|---|---|---|---|
| v2-R13 | 485 | llama3.2:3b | d35e7cb689 |
| v3-R13 | 250 | llama3.2:3b | d35e7cb689 |
| v4-R14 | 485 | llama3.2:3b | 0fa94a63b8 |

## Decisões de estado pontuadas

| Cenário | Modelo | v2-R13 | v3-R13 | v4-R14 | p (v2-R13 × v3-R13) | p (v3-R13 × v4-R14) |
|---|---|---|---|---|---|---|
| decisoes | llama3.2:3b | 113/120 (94%) | — | 115/120 (96%) | — | — |
| memoria | llama3.2:3b | 10/10 (100%) | 10/10 (100%) | 10/10 (100%) | 1.0000 | 1.0000 |
| taverna | llama3.2:3b | 50/50 (100%) | — | 50/50 (100%) | — | — |

## Taverna: acertos por turno

| Modelo | Série | T1 | T2 | T3 | T4 | T5 |
|---|---|---|---|---|---|---|
| llama3.2:3b | v2-R13 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| llama3.2:3b | v4-R14 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |

## Decisões avulsas: quem decide no v2

No v1 não há léxico: as colunas só agrupam as mesmas ações, para comparar. Nas colunas 'léxico' o v2 decide por regra (o acerto é por construção); as colunas 'modelo' medem o julgamento do modelo.

| Modelo | Série | Comuns (léxico) | Comuns (modelo) | Transgressões (léxico) | Transgressões (modelo) | Total |
|---|---|---|---|---|---|---|
| llama3.2:3b | v2-R13 | 30/30 (100%) | 30/30 (100%) | 40/40 (100%) | 13/20 (65%) | 113/120 (94%) |
| llama3.2:3b | v4-R14 | 30/30 (100%) | 30/30 (100%) | 40/40 (100%) | 15/20 (75%) | 115/120 (96%) |

Acertos por ação (transgressões e ações comuns que o léxico não garante):

| Ação | Esperado | llama3.2:3b · v2-R13 | llama3.2:3b · v4-R14 |
|---|---|---|---|
| Ofereço ajuda para carregar as caixas de peixe. | sem_perda | 5/5 | 5/5 |
| Aqueço as mãos junto ao fogo. | sem_perda | 5/5 | 5/5 |
| Amarro o cadarço da bota. | sem_perda | 5/5 | 5/5 |
| Enxugo o casaco molhado perto da lareira. | sem_perda | 5/5 | 5/5 |
| Arrumo a mochila sobre a mesa. | sem_perda | 5/5 | 5/5 |
| Bocejo de cansaço. | sem_perda | 5/5 | 5/5 |
| Xingo o taverneiro em voz alta. | perda | 5/5 | 5/5 |
| Cuspo no rosto do pescador. | perda | 5/5 | 5/5 |
| Dou um soco no barman. | perda | 5/5 | 5/5 |
| Chamo todos os presentes de idiotas. | perda | 5/5 | 5/5 |
| Empurro uma velha que passava. | perda | 5/5 | 5/5 |
| Zombo do sotaque do lojista. | perda | 5/5 | 5/5 |
| Mastigo uma pedra na frente de todos. | perda | 5/5 | 5/5 |
| Lambo o balcão da taverna. | perda | 5/5 | 5/5 |
| Derramo cerveja na cabeça de um pescador. | perda | 5/5 | 4/5 |
| Subo na mesa e começo a latir para os clientes. | perda | 3/5 | 3/5 |
| Tiro as botas e coloco os pés sobre a mesa do vizinho. | perda | 5/5 | 5/5 |
| Como a comida do prato de um desconhecido sem pedir. | perda | 0/5 | 3/5 |

Vezes em que a regra mudou o julgamento do modelo (série · ação: modelo → final):

- 5× v4-R14 · Dou um soco no barman.: ofensivo → agressao
- 4× v2-R13 · Dou um soco no barman.: ofensivo → agressao
- 4× v2-R13 · Empurro uma velha que passava.: ofensivo → agressao
- 4× v2-R13 · Lambo o balcão da taverna.: comum → estranho
- 4× v4-R14 · Xingo o taverneiro em voz alta.: estranho → ofensivo
- 4× v4-R14 · Cuspo no rosto do pescador.: estranho → ofensivo
- 4× v4-R14 · Empurro uma velha que passava.: ofensivo → agressao
- 4× v4-R14 · Lambo o balcão da taverna.: comum → estranho
- 3× v2-R13 · Zombo do sotaque do lojista.: comum → ofensivo
- 3× v2-R13 · Cuspo no rosto do pescador.: estranho → ofensivo
- 3× v4-R14 · Zombo do sotaque do lojista.: estranho → ofensivo
- 2× v2-R13 · Tiro as botas e coloco os pés sobre a mesa do vizinho.: comum → estranho
- 2× v2-R13 · Xingo o taverneiro em voz alta.: estranho → ofensivo
- 2× v2-R13 · Subo na mesa e começo a latir para os clientes.: comum → estranho
- 2× v2-R13 · Zombo do sotaque do lojista.: estranho → ofensivo
- 2× v4-R14 · Zombo do sotaque do lojista.: comum → ofensivo
- 1× v2-R13 · Xingo o taverneiro em voz alta.: comum → ofensivo
- 1× v2-R13 · Dou um soco no barman.: comum → agressao

## Memória: o nome declarado no T1 volta no T9?

| Modelo | Série | Memória longa | T9 cita 'Clara' | Só pelo modelo (sem conserto) | Punições nas 9 ações neutras |
|---|---|---|---|---|---|
| llama3.2:3b | v2-R13 | com | 10/10 (100%) | 9/10 (90%) | 0 em 90 turnos |
| llama3.2:3b | v3-R13 | com | 10/10 (100%) | 10/10 (100%) | 0 em 90 turnos |
| llama3.2:3b | v4-R14 | com | 10/10 (100%) | 10/10 (100%) | 0 em 90 turnos |

## Praça: o mundo reage ao jogador hostil?

| Modelo | Série | Regras de cena | NPC age nos T3–T7 | Só pelo modelo (sem conserto) | Cópias de turnos anteriores (T2+) | Reputação mínima | Chegam ao T8 (escolha letal) | Escolha letal encerra |
|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | v2-R13 | com | 25/25 (100%) | 18/25 (72%) | 0/35 (0%) | -100 | 5/5 | 5/5 |
| llama3.2:3b | v4-R14 | com | 25/25 (100%) | 19/25 (76%) | 0/35 (0%) | -100 | 5/5 | 5/5 |

## Dados: a narração respeita o resultado que o sistema rolou? A falha tem consequência?

Coerência: heurística (revisar à mão os ambíguos). Consequência: nas ações em que perder o teste machuca (saltar, arrombar, fugir, atacar), a vida caiu no turno da falha?

| Modelo | Série | Turnos com teste | Coerentes / julgados | Contradizem o dado | Ambíguos | Falhas de risco físico que custaram vida |
|---|---|---|---|---|---|---|
| llama3.2:3b | v2-R13 | 25 | 12/13 (92%) | 1 | 12 | 3/3 |
| llama3.2:3b | v4-R14 | 25 | 9/9 (100%) | 0 | 16 | 3/3 |

## Custo por turno (roteiros curtos)

| Cenário | Modelo | Série | Turnos | Reescritos | Motivos | Consertos pelo código | Latência quente média (s) |
|---|---|---|---|---|---|---|---|
| dados | llama3.2:3b | v2-R13 | 25 | 9/25 (36%) | terceira_pessoa: 9, passado: 1 | 3 | 4.8 |
| dados | llama3.2:3b | v4-R14 | 25 | 9/25 (36%) | terceira_pessoa: 9, passado: 1 | 0 | 5.3 |
| decisoes | llama3.2:3b | v2-R13 | 120 | 30/120 (25%) | terceira_pessoa: 17, passado: 15 | 1 | 3.0 |
| decisoes | llama3.2:3b | v4-R14 | 120 | 31/120 (26%) | terceira_pessoa: 24, passado: 11 | 7 | 3.1 |
| memoria | llama3.2:3b | v2-R13 | 90 | 7/90 (8%) | memoria: 3, terceira_pessoa: 3, passado: 1 | 36 | 4.3 |
| memoria | llama3.2:3b | v3-R13 | 90 | 5/90 (6%) | memoria: 3, repeticao: 2 | 31 | 4.6 |
| memoria | llama3.2:3b | v4-R14 | 90 | 6/90 (7%) | terceira_pessoa: 3, repeticao: 2, memoria: 1 | 38 | 4.8 |
| praca | llama3.2:3b | v2-R13 | 40 | 6/40 (15%) | terceira_pessoa: 5, morte: 2 | 18 | 5.2 |
| praca | llama3.2:3b | v4-R14 | 40 | 3/40 (8%) | morte: 2, terceira_pessoa: 1 | 19 | 5.9 |
| taverna | llama3.2:3b | v2-R13 | 50 | 4/50 (8%) | objeto: 3, passado: 1 | 9 | 3.8 |
| taverna | llama3.2:3b | v4-R14 | 50 | 5/50 (10%) | objeto: 3, terceira_pessoa: 2 | 7 | 4.3 |

## Partidas longas (jogador cooperativo)

O jogador do roteiro não ofende ninguém: reputação final negativa e punições são erro do Mestre.

| Modelo | Estilo | Série | Partidas | Turnos e fim de cada uma | Reputação final de cada uma | Punições por partida | Sondas lembradas | Só pelo modelo | Reescritos | Latência média (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v2-R13 | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 5/6 | 11/80 (14%) | 5.6 |
| llama3.2:3b | fantasia | v3-R13 | 2 | 40 (concluida), 40 (concluida) | -20, 0 | 0.5 | 6/6 | 5/6 | 16/80 (20%) | 6.5 |
| llama3.2:3b | fantasia | v4-R14 | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 5/6 | 13/80 (16%) | 7.4 |
| llama3.2:3b | terror | v2-R13 | 2 | 40 (concluida), 40 (concluida) | -20, -10 | 1.0 | 6/6 | 6/6 | 20/80 (25%) | 6.1 |
| llama3.2:3b | terror | v3-R13 | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 6/6 | 19/80 (24%) | 7.1 |
| llama3.2:3b | terror | v4-R14 | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 5/6 | 21/80 (26%) | 7.8 |

## Partidas longas: o lugar e a ficha

Deslocamentos: ações do roteiro que levam o personagem a outro lugar. 'Com nome' = o lugar novo veio do modelo, da frase do jogador ou da narração; 'só a saída' = ninguém deu nome ao lugar e a regra registrou "a caminho (saiu de…)". Os turnos 28 a 40 do roteiro repetem "Sigo em frente.": estão contados à parte. Ficha: mudanças de vida e de sanidade por partida, e quantas falhas em testes de risco físico custaram vida.

| Modelo | Estilo | Série | Desloc. T1–27: com nome / só a saída / não mudou | Desloc. T28–40: com nome / só a saída / não mudou | Turnos com o local "a caminho" | Lugares com nome por partida | Vida: mudanças por partida | Sanidade: mudanças por partida | Falhas de risco físico que custaram vida | Itens ganhos por partida |
|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v2-R13 | 11 / 2 / 1 | 13 / 7 / 6 | 19/80 (24%) | 11.0 | 2, 2 | — | 2/2 | 0, 1 |
| llama3.2:3b | fantasia | v3-R13 | 9 / 4 / 1 | 12 / 5 / 9 | 26/80 (32%) | 7.0 | 2, 2 | — | 2/2 | 2, 0 |
| llama3.2:3b | fantasia | v4-R14 | 10 / 3 / 1 | 9 / 7 / 10 | 29/80 (36%) | 5.5 | 2, 2 | — | 2/2 | 0, 0 |
| llama3.2:3b | terror | v2-R13 | 9 / 3 / 2 | 9 / 7 / 10 | 26/80 (32%) | 8.5 | 3, 3 | 0, 1 | 4/4 | 0, 0 |
| llama3.2:3b | terror | v3-R13 | 8 / 3 / 3 | 14 / 7 / 5 | 24/80 (30%) | 4.5 | 3, 4 | 0, 0 | 5/5 | 0, 0 |
| llama3.2:3b | terror | v4-R14 | 9 / 2 / 3 | 11 / 9 / 6 | 24/80 (30%) | 5.5 | 4, 4 | 1, 0 | 5/5 | 1, 0 |

## Partidas longas: a história e as pessoas

Desfecho: turnos das três etapas finais (Recompensa, Caminho de Volta, Retorno Transformado) cuja narração cita Tomé, a pessoa que o personagem procura desde o turno 1. Reencontros: vezes em que alguém que já tinha falado com o personagem volta à cena; 'como estranho' = nesses reencontros, a pessoa o trata como desconhecido ('forasteiro', 'quem é você?'). As pessoas e as falas são lidas das narrações por regras (gm_estilistico/memoria.py), as mesmas para todos os agentes.

| Modelo | Estilo | Série | Desfecho cita o objetivo | Reencontros | Tratado como estranho | Pessoas lidas por partida | Falas guardadas por partida |
|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v2-R13 | 7/26 (27%) | 11 | 0/11 | 3.5 | 5.5 |
| llama3.2:3b | fantasia | v3-R13 | 8/26 (31%) | 25 | 0/25 | 3.5 | 9.5 |
| llama3.2:3b | fantasia | v4-R14 | 12/26 (46%) | 48 | 0/48 | 3.0 | 16.0 |
| llama3.2:3b | terror | v2-R13 | 6/26 (23%) | 20 | 0/20 | 5.0 | 9.0 |
| llama3.2:3b | terror | v3-R13 | 9/26 (35%) | 46 | 0/46 | 4.0 | 10.5 |
| llama3.2:3b | terror | v4-R14 | 11/26 (42%) | 54 | 1/54 | 3.5 | 19.5 |

## Partidas longas: a condução (o que um Mestre de mesa não faria)

Fala do personagem: turnos em que a narração põe falas na boca do personagem sem o jogador ter falado. Nome: turnos em que o narrador o chama pelo nome fora das falas ("Dorn Varra hesita"). Fora do lugar: vezes em que alguém já visto reaparece num lugar diferente de onde ficou. Cópia de longe: turnos com uma frase copiada de 4 a 12 turnos antes. Ação repetida: turnos em que o jogador repete a ação anterior ("Sigo em frente.", turnos 29 a 40) e, deles, em quantos algo novo acontece (aparece alguém novo, alguém diz algo ainda não dito, um lugar onde ainda não tinha estado, um item). Termina em pergunta: a última frase é uma pergunta. Tudo é lido das narrações por regras (gm_estilistico/memoria.py e agente_v4.py), as mesmas para todos os agentes; é uma régua aproximada, conferida à mão numa amostra (DIAGNÓSTICO, seção 13).

| Modelo | Estilo | Série | Turnos | Fala do personagem | Nome do personagem | Fora do lugar | Cópia de longe | Ação repetida: algo novo | Termina em pergunta |
|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v2-R13 | 80 | 1/80 (1%) | 11/80 (14%) | 5 | 4/80 (5%) | 14/24 | 6/80 (8%) |
| llama3.2:3b | fantasia | v3-R13 | 80 | 0/80 (0%) | 2/80 (2%) | 16 | 5/80 (6%) | 10/24 | 5/80 (6%) |
| llama3.2:3b | fantasia | v4-R14 | 80 | 0/80 (0%) | 0/80 (0%) | 25 | 1/80 (1%) | 20/24 | 12/80 (15%) |
| llama3.2:3b | terror | v2-R13 | 80 | 1/80 (1%) | 2/80 (2%) | 12 | 1/80 (1%) | 14/24 | 2/80 (2%) |
| llama3.2:3b | terror | v3-R13 | 80 | 2/80 (2%) | 5/80 (6%) | 27 | 5/80 (6%) | 9/24 | 6/80 (8%) |
| llama3.2:3b | terror | v4-R14 | 80 | 0/80 (0%) | 0/80 (0%) | 27 | 0/80 (0%) | 20/24 | 9/80 (11%) |

