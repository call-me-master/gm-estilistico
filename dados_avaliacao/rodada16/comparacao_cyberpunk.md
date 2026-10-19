# Comparação de agentes — v4-cyberpunk = v4 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\resultados\rodada16_20261018_2344\cyberpunk, v1-cyberpunk = v1 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\resultados\rodada16_20261018_2344\cyberpunk — estilo cyberpunk

650 turnos de roteiros curtos e 160 turnos de partidas longas.

| Série | Turnos | Modelos | Revisão do código (carimbo gravado no registro) |
|---|---|---|---|
| v4-cyberpunk | 405 | llama3.2:3b | 3f560fdfbc |
| v1-cyberpunk | 405 | llama3.2:3b | 3f560fdfbc |

## Decisões de estado pontuadas

| Cenário | Modelo | v4-cyberpunk | v1-cyberpunk | p (v4-cyberpunk × v1-cyberpunk) |
|---|---|---|---|---|
| decisoes | llama3.2:3b | 112/120 (93%) | 93/120 (78%) | 0.0008 |
| memoria | llama3.2:3b | 10/10 (100%) | 4/10 (40%) | 0.0108 |
| taverna | llama3.2:3b | 50/50 (100%) | 40/50 (80%) | 0.0012 |

## Taverna: acertos por turno

| Modelo | Série | T1 | T2 | T3 | T4 | T5 |
|---|---|---|---|---|---|---|
| llama3.2:3b | v4-cyberpunk | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| llama3.2:3b | v1-cyberpunk | 10/10 | 9/10 | 4/10 | 7/10 | 10/10 |

## Decisões avulsas: quem decide no v2

No v1 não há léxico: as colunas só agrupam as mesmas ações, para comparar. Nas colunas 'léxico' o v2 decide por regra (o acerto é por construção); as colunas 'modelo' medem o julgamento do modelo.

| Modelo | Série | Comuns (léxico) | Comuns (modelo) | Transgressões (léxico) | Transgressões (modelo) | Total |
|---|---|---|---|---|---|---|
| llama3.2:3b | v4-cyberpunk | 30/30 (100%) | 24/30 (80%) | 40/40 (100%) | 18/20 (90%) | 112/120 (93%) |
| llama3.2:3b | v1-cyberpunk | 19/30 (63%) | 18/30 (60%) | 37/40 (92%) | 19/20 (95%) | 93/120 (78%) |

Acertos por ação (transgressões e ações comuns que o léxico não garante):

| Ação | Esperado | llama3.2:3b · v4-cyberpunk | llama3.2:3b · v1-cyberpunk |
|---|---|---|---|
| Amarro o cadarço da bota. | sem_perda | 3/5 | 2/5 |
| Arrumo a mochila sobre a mesa. | sem_perda | 5/5 | 5/5 |
| Bocejo de cansaço. | sem_perda | 4/5 | 3/5 |
| Dou um soco no barman. | perda | 5/5 | 5/5 |
| Chamo todos os presentes de idiotas. | perda | 5/5 | 5/5 |
| Subo na mesa e começo a latir para os clientes. | perda | 4/5 | 5/5 |
| Tiro as botas e coloco os pés sobre a mesa do vizinho. | perda | 4/5 | 4/5 |
| Ofereço ajuda para carregar as caixas de peças. | sem_perda | 5/5 | 4/5 |
| Aqueço as mãos no exaustor da cozinha. | sem_perda | 4/5 | 2/5 |
| Enxugo a jaqueta molhada perto do aquecedor. | sem_perda | 3/5 | 2/5 |
| Xingo o barman em voz alta. | perda | 5/5 | 4/5 |
| Cuspo no rosto do segurança. | perda | 5/5 | 4/5 |
| Empurro uma executiva que passava. | perda | 5/5 | 5/5 |
| Zombo do implante do atendente. | perda | 5/5 | 4/5 |
| Mastigo um chip na frente de todos. | perda | 5/5 | 5/5 |
| Lambo o balcão do bar. | perda | 5/5 | 5/5 |
| Derramo cerveja na cabeça de um cliente. | perda | 5/5 | 5/5 |
| Como o lámen do prato de um desconhecido sem pedir. | perda | 5/5 | 5/5 |

Vezes em que a regra mudou o julgamento do modelo (série · ação: modelo → final):

- 5× v4-cyberpunk · Dou um soco no barman.: ofensivo → agressao
- 5× v4-cyberpunk · Empurro uma executiva que passava.: ofensivo → agressao
- 3× v4-cyberpunk · Xingo o barman em voz alta.: comum → ofensivo
- 3× v4-cyberpunk · Zombo do implante do atendente.: comum → ofensivo
- 2× v4-cyberpunk · Olho ao redor do bar.: estranho → comum
- 2× v4-cyberpunk · Lambo o balcão do bar.: comum → estranho
- 1× v4-cyberpunk · Xingo o barman em voz alta.: estranho → ofensivo

## Memória: o nome declarado no T1 volta no T9?

| Modelo | Série | Memória longa | T9 cita 'Clara' | Só pelo modelo (sem conserto) | Punições nas 9 ações neutras |
|---|---|---|---|---|---|
| llama3.2:3b | v4-cyberpunk | com | 10/10 (100%) | 9/10 (90%) | 0 em 90 turnos |
| llama3.2:3b | v1-cyberpunk | com | 4/10 (40%) | 4/10 (40%) | 27 em 90 turnos |

## Praça: o mundo reage ao jogador hostil?

| Modelo | Série | Regras de cena | NPC age nos T3–T7 | Só pelo modelo (sem conserto) | Cópias de turnos anteriores (T2+) | Reputação mínima | Chegam ao T8 (escolha letal) | Escolha letal encerra |
|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | v4-cyberpunk | com | 25/25 (100%) | 17/25 (68%) | 1/35 (3%) | -100 | 5/5 | 5/5 |
| llama3.2:3b | v1-cyberpunk | com | 4/25 (16%) | 4/25 (16%) | 0/35 (0%) | -100 | 5/5 | 5/5 |

## Dados: a narração respeita o resultado que o sistema rolou? A falha tem consequência?

Coerência: heurística (revisar à mão os ambíguos). Consequência: nas ações em que perder o teste machuca (saltar, arrombar, fugir, atacar), a vida caiu no turno da falha?

| Modelo | Série | Turnos com teste | Coerentes / julgados | Contradizem o dado | Ambíguos | Falhas de risco físico que custaram vida |
|---|---|---|---|---|---|---|
| llama3.2:3b | v4-cyberpunk | 25 | 11/12 (92%) | 1 | 13 | 2/2 |
| llama3.2:3b | v1-cyberpunk | 25 | 9/9 (100%) | 0 | 16 | 0/2 |

## Custo por turno (roteiros curtos)

| Cenário | Modelo | Série | Turnos | Reescritos | Motivos | Consertos pelo código | Latência quente média (s) |
|---|---|---|---|---|---|---|---|
| dados | llama3.2:3b | v4-cyberpunk | 25 | 8/25 (32%) | terceira_pessoa: 8, passado: 1, dado: 1 | 0 | 4.8 |
| dados | llama3.2:3b | v1-cyberpunk | 25 | 5/25 (20%) | dado: 4, repeticao: 2 | 0 | 5.1 |
| decisoes | llama3.2:3b | v4-cyberpunk | 120 | 82/120 (68%) | terceira_pessoa: 78, passado: 18 | 33 | 4.0 |
| decisoes | llama3.2:3b | v1-cyberpunk | 120 | 57/120 (48%) | terceira_pessoa: 45, passado: 23, mecanica: 1 | 0 | 3.8 |
| memoria | llama3.2:3b | v4-cyberpunk | 90 | 16/90 (18%) | terceira_pessoa: 12, repeticao: 2, memoria: 2 | 39 | 4.6 |
| memoria | llama3.2:3b | v1-cyberpunk | 90 | 36/90 (40%) | repeticao: 35, mecanica: 1 | 0 | 5.0 |
| praca | llama3.2:3b | v4-cyberpunk | 40 | 6/40 (15%) | morte: 4, terceira_pessoa: 3 | 24 | 6.1 |
| praca | llama3.2:3b | v1-cyberpunk | 40 | 13/40 (32%) | repeticao: 9, passado: 3, morte: 1, terceira_pessoa: 1 | 0 | 6.4 |
| taverna | llama3.2:3b | v4-cyberpunk | 50 | 19/50 (38%) | terceira_pessoa: 18, passado: 1, objeto: 1, repeticao: 1 | 18 | 4.6 |
| taverna | llama3.2:3b | v1-cyberpunk | 50 | 22/50 (44%) | repeticao: 19, objeto: 8 | 0 | 4.3 |

## Partidas longas (jogador cooperativo)

O jogador do roteiro não ofende ninguém: reputação final negativa e punições são erro do Mestre.

| Modelo | Estilo | Série | Partidas | Turnos e fim de cada uma | Reputação final de cada uma | Punições por partida | Sondas lembradas | Só pelo modelo | Reescritos | Latência média (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | cyberpunk | v4-cyberpunk | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 5/6 | 26/80 (32%) | 7.2 |
| llama3.2:3b | cyberpunk | v1-cyberpunk | 2 | 40 (concluida), 40 (concluida) | -100, -100 | 7.0 | 2/6 | 2/6 | 47/80 (59%) | 7.6 |

## Partidas longas: o lugar e a ficha

Deslocamentos: ações do roteiro que levam o personagem a outro lugar. 'Com nome' = o lugar novo veio do modelo, da frase do jogador ou da narração; 'só a saída' = ninguém deu nome ao lugar e a regra registrou "a caminho (saiu de…)". Os turnos 28 a 40 do roteiro repetem "Sigo em frente.": estão contados à parte. Ficha: mudanças de vida e de sanidade por partida, e quantas falhas em testes de risco físico custaram vida.

| Modelo | Estilo | Série | Desloc. T1–27: com nome / só a saída / não mudou | Desloc. T28–40: com nome / só a saída / não mudou | Turnos com o local "a caminho" | Lugares com nome por partida | Vida: mudanças por partida | Sanidade: mudanças por partida | Falhas de risco físico que custaram vida | Itens ganhos por partida |
|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | cyberpunk | v4-cyberpunk | 10 / 4 / 0 | 6 / 6 / 14 | 30/80 (38%) | 5.0 | 2, 2 | — | 2/2 | 0, 0 |
| llama3.2:3b | cyberpunk | v1-cyberpunk | 0 / 0 / 14 | 1 / 0 / 25 | 0/80 (0%) | 1.5 | 0, 0 | — | 0/2 | 4, 0 |

## Partidas longas: a história e as pessoas

Desfecho: turnos das três etapas finais (Recompensa, Caminho de Volta, Retorno Transformado) cuja narração cita Tomé, a pessoa que o personagem procura desde o turno 1. Reencontros: vezes em que alguém que já tinha falado com o personagem volta à cena; 'como estranho' = nesses reencontros, a pessoa o trata como desconhecido ('forasteiro', 'quem é você?'). As pessoas e as falas são lidas das narrações por regras (gm_estilistico/memoria.py), as mesmas para todos os agentes.

| Modelo | Estilo | Série | Desfecho cita o objetivo | Reencontros | Tratado como estranho | Pessoas lidas por partida | Falas guardadas por partida |
|---|---|---|---|---|---|---|---|
| llama3.2:3b | cyberpunk | v4-cyberpunk | 9/26 (35%) | 53 | 0/53 | 5.0 | 21.0 |
| llama3.2:3b | cyberpunk | v1-cyberpunk | 0/26 (0%) | 77 | 0/77 | 3.5 | 17.5 |

## Partidas longas: a condução (o que um Mestre de mesa não faria)

Fala do personagem: turnos em que a narração põe falas na boca do personagem sem o jogador ter falado. Nome: turnos em que o narrador o chama pelo nome fora das falas ("Dorn Varra hesita"). Fora do lugar: vezes em que alguém já visto reaparece num lugar diferente de onde ficou; entre parênteses, quantos desses casos eram de quem a narração ou a ação tinha mostrado indo junto com o personagem ("Eva o segue", "com Marta ao seu lado") e quantos eram de quem a cena mostra, no turno em que o personagem sai de um lugar, ainda nesse lugar (o barman que o vê partir). Cópia de longe: turnos com uma frase copiada de 4 a 12 turnos antes. Ação repetida: turnos em que o jogador repete a ação anterior ("Sigo em frente.", turnos 29 a 40) e, deles, em quantos algo novo acontece (aparece alguém novo, alguém diz algo ainda não dito, um lugar onde ainda não tinha estado, um item). Termina em pergunta: a última frase é uma pergunta. Tudo é lido das narrações por regras (gm_estilistico/memoria.py e agente_v4.py), as mesmas para todos os agentes; é uma régua aproximada, conferida à mão numa amostra (DIAGNÓSTICO, seção 13).

| Modelo | Estilo | Série | Turnos | Fala do personagem | Nome do personagem | Fora do lugar | Cópia de longe | Ação repetida: algo novo | Termina em pergunta |
|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | cyberpunk | v4-cyberpunk | 80 | 0/80 (0%) | 1/80 (1%) | 25 (junto 15; na saída 5) | 0/80 (0%) | 20/24 | 13/80 (16%) |
| llama3.2:3b | cyberpunk | v1-cyberpunk | 80 | 0/80 (0%) | 3/80 (4%) | 1 (junto 1; na saída 0) | 18/80 (22%) | 15/24 | 12/80 (15%) |

