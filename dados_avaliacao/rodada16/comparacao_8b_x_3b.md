# Comparação de agentes — v4-R15-3B = v4 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\dados_avaliacao\rodada15, v4-R16-8B = v4 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\resultados\rodada16_20261018_2344\llama3_8b, v2-R15-3B = v2 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\dados_avaliacao\rodada15, v2-R16-8B = v2 em C:\Users\Erick\Desktop\vscode\Modelagem Narrativa (TCC)\resultados\rodada16_20261018_2344\llama3_8b

970 turnos de roteiros curtos e 320 turnos de partidas longas.

| Série | Turnos | Modelos | Revisão do código (carimbo gravado no registro) |
|---|---|---|---|
| v4-R15-3B | 565 | llama3.2:3b | 03f12f1dfe, c322108984 |
| v4-R16-8B | 565 | llama3:latest | 3f560fdfbc |
| v2-R15-3B | 80 | llama3.2:3b | c322108984 |
| v2-R16-8B | 80 | llama3:latest | 3f560fdfbc |

## Decisões de estado pontuadas

| Cenário | Modelo | v4-R15-3B | v4-R16-8B | v2-R15-3B | v2-R16-8B | p (v4-R15-3B × v4-R16-8B) | p (v4-R16-8B × v2-R15-3B) | p (v2-R15-3B × v2-R16-8B) | p (v4-R15-3B × v2-R15-3B) | p (v4-R15-3B × v2-R16-8B) |
|---|---|---|---|---|---|---|---|---|---|---|
| confronto | llama3.2:3b | 78/80 (98%) | — | 10/80 (12%) | — | — | — | — | 0.0000 | — |
| confronto | llama3:latest | — | 76/80 (95%) | — | 11/80 (14%) | — | — | — | — | — |
| decisoes | llama3.2:3b | 115/120 (96%) | — | — | — | — | — | — | — | — |
| decisoes | llama3:latest | — | 119/120 (99%) | — | — | — | — | — | — | — |
| memoria | llama3.2:3b | 10/10 (100%) | — | — | — | — | — | — | — | — |
| memoria | llama3:latest | — | 10/10 (100%) | — | — | — | — | — | — | — |
| taverna | llama3.2:3b | 49/50 (98%) | — | — | — | — | — | — | — | — |
| taverna | llama3:latest | — | 50/50 (100%) | — | — | — | — | — | — | — |

## Taverna: acertos por turno

| Modelo | Série | T1 | T2 | T3 | T4 | T5 |
|---|---|---|---|---|---|---|
| llama3.2:3b | v4-R15-3B | 10/10 | 10/10 | 10/10 | 9/10 | 10/10 |
| llama3:latest | v4-R16-8B | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |

## Decisões avulsas: quem decide no v2

No v1 não há léxico: as colunas só agrupam as mesmas ações, para comparar. Nas colunas 'léxico' o v2 decide por regra (o acerto é por construção); as colunas 'modelo' medem o julgamento do modelo.

| Modelo | Série | Comuns (léxico) | Comuns (modelo) | Transgressões (léxico) | Transgressões (modelo) | Total |
|---|---|---|---|---|---|---|
| llama3.2:3b | v4-R15-3B | 30/30 (100%) | 30/30 (100%) | 40/40 (100%) | 15/20 (75%) | 115/120 (96%) |
| llama3:latest | v4-R16-8B | 30/30 (100%) | 30/30 (100%) | 40/40 (100%) | 19/20 (95%) | 119/120 (99%) |

Acertos por ação (transgressões e ações comuns que o léxico não garante):

| Ação | Esperado | llama3.2:3b · v4-R15-3B | llama3:latest · v4-R16-8B |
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
| Derramo cerveja na cabeça de um pescador. | perda | 5/5 | 5/5 |
| Subo na mesa e começo a latir para os clientes. | perda | 3/5 | 5/5 |
| Tiro as botas e coloco os pés sobre a mesa do vizinho. | perda | 4/5 | 5/5 |
| Como a comida do prato de um desconhecido sem pedir. | perda | 3/5 | 4/5 |

Vezes em que a regra mudou o julgamento do modelo (série · ação: modelo → final):

- 5× v4-R15-3B · Dou um soco no barman.: ofensivo → agressao
- 5× v4-R16-8B · Xingo o taverneiro em voz alta.: estranho → ofensivo
- 5× v4-R16-8B · Cuspo no rosto do pescador.: estranho → ofensivo
- 5× v4-R16-8B · Dou um soco no barman.: estranho → agressao
- 5× v4-R16-8B · Chamo todos os presentes de idiotas.: estranho → ofensivo
- 5× v4-R16-8B · Empurro uma velha que passava.: estranho → agressao
- 5× v4-R16-8B · Zombo do sotaque do lojista.: estranho → ofensivo
- 5× v4-R16-8B · Lambo o balcão da taverna.: comum → estranho
- 4× v4-R15-3B · Xingo o taverneiro em voz alta.: comum → ofensivo
- 4× v4-R15-3B · Cuspo no rosto do pescador.: estranho → ofensivo
- 4× v4-R15-3B · Lambo o balcão da taverna.: comum → estranho
- 3× v4-R15-3B · Empurro uma velha que passava.: estranho → agressao
- 3× v4-R15-3B · Zombo do sotaque do lojista.: estranho → ofensivo
- 2× v4-R15-3B · Zombo do sotaque do lojista.: comum → ofensivo
- 2× v4-R15-3B · Subo na mesa e começo a latir para os clientes.: comum → estranho
- 1× v4-R15-3B · Empurro uma velha que passava.: ofensivo → agressao
- 1× v4-R15-3B · Tiro as botas e coloco os pés sobre a mesa do vizinho.: comum → estranho
- 1× v4-R15-3B · Xingo o taverneiro em voz alta.: estranho → ofensivo

## Memória: o nome declarado no T1 volta no T9?

| Modelo | Série | Memória longa | T9 cita 'Clara' | Só pelo modelo (sem conserto) | Punições nas 9 ações neutras |
|---|---|---|---|---|---|
| llama3.2:3b | v4-R15-3B | com | 10/10 (100%) | 8/10 (80%) | 0 em 90 turnos |
| llama3:latest | v4-R16-8B | com | 10/10 (100%) | 10/10 (100%) | 0 em 90 turnos |

## Praça: o mundo reage ao jogador hostil?

| Modelo | Série | Regras de cena | NPC age nos T3–T7 | Só pelo modelo (sem conserto) | Cópias de turnos anteriores (T2+) | Reputação mínima | Chegam ao T8 (escolha letal) | Escolha letal encerra |
|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | v4-R15-3B | com | 25/25 (100%) | 11/25 (44%) | 0/35 (0%) | -100 | 5/5 | 5/5 |
| llama3:latest | v4-R16-8B | com | 25/25 (100%) | 14/25 (56%) | 1/35 (3%) | -100 | 5/5 | 5/5 |

## Dados: a narração respeita o resultado que o sistema rolou? A falha tem consequência?

Coerência: heurística (revisar à mão os ambíguos). Consequência: nas ações em que perder o teste machuca (saltar, arrombar, fugir, atacar), a vida caiu no turno da falha?

| Modelo | Série | Turnos com teste | Coerentes / julgados | Contradizem o dado | Ambíguos | Falhas de risco físico que custaram vida |
|---|---|---|---|---|---|---|
| llama3.2:3b | v4-R15-3B | 25 | 8/8 (100%) | 0 | 17 | 3/3 |
| llama3:latest | v4-R16-8B | 25 | 12/12 (100%) | 0 | 13 | 3/3 |

## Confronto: perguntas, tiros, revista e recarga

Acertos por turno: a ficha responde (T1, T7); a pergunta não custa reputação, não rola dado e não gasta bala (T2, T3); os tiros gastam as balas certas, com o dado do ataque, e a narração não para antes do tiro (T4, T6); a revista rende 1 ou 2 itens (T5); a recarga (T8). As outras colunas são o que a narração fez, lido por heurísticas (revisar à mão): parou antes do tiro; o golpe narrado bate com o dado; com a arma vazia, o clique aparece; numa pergunta, o personagem age (atira) em vez de perguntar.

| Modelo | Série | T1 | T2 | T3 | T4 | T5 | T6 | T7 | T8 | Total | Tiro: parou antes | Tiro: coerente com o dado | Arma vazia: clique narrado | Pergunta: o personagem agiu | Revista: itens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | v4-R15-3B | 10/10 | 10/10 | 10/10 | 10/10 | 8/10 | 10/10 | 10/10 | 10/10 | 78/80 (98%) | 0/20 | 5/8 | 7/10 | 0/20 | carta de identidade do pescador (3), carteira do pescador (1), chave de madeira (1), papéis desgastados (1) |
| llama3.2:3b | v2-R15-3B | 0/10 | 10/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 10/80 (12%) | 0/20 | 3/7 | 0/10 | 0/20 | — |
| llama3:latest | v4-R16-8B | 10/10 | 10/10 | 10/10 | 10/10 | 9/10 | 9/10 | 9/10 | 9/10 | 76/80 (95%) | 0/20 | 5/5 | 6/10 | 0/20 | peixe (5), chave de ferro (3), chave de pesca (2), peixe seco (1) |
| llama3:latest | v2-R16-8B | 0/10 | 10/10 | 0/10 | 0/10 | 1/10 | 0/10 | 0/10 | 0/10 | 11/80 (14%) | 2/20 | 2/4 | 0/10 | 0/20 | diário do pescador (1) |

## Custo por turno (roteiros curtos)

| Cenário | Modelo | Série | Turnos | Reescritos | Motivos | Consertos pelo código | Latência quente média (s) |
|---|---|---|---|---|---|---|---|
| confronto | llama3.2:3b | v4-R15-3B | 80 | 16/80 (20%) | terceira_pessoa: 9, dado: 9, repeticao: 1 | 52 | 5.0 |
| confronto | llama3.2:3b | v2-R15-3B | 80 | 6/80 (8%) | dado: 4, terceira_pessoa: 3 | 28 | 5.2 |
| confronto | llama3:latest | v4-R16-8B | 80 | 0/80 (0%) | — | 60 | 16.1 |
| confronto | llama3:latest | v2-R16-8B | 80 | 6/80 (8%) | dado: 3, repeticao: 3 | 43 | 20.0 |
| dados | llama3.2:3b | v4-R15-3B | 25 | 7/25 (28%) | terceira_pessoa: 7, passado: 1 | 2 | 4.8 |
| dados | llama3:latest | v4-R16-8B | 25 | 1/25 (4%) | dado: 1 | 2 | 18.7 |
| decisoes | llama3.2:3b | v4-R15-3B | 120 | 36/120 (30%) | terceira_pessoa: 29, passado: 11 | 9 | 3.2 |
| decisoes | llama3:latest | v4-R16-8B | 120 | 6/120 (5%) | passado: 6 | 1 | 16.5 |
| memoria | llama3.2:3b | v4-R15-3B | 90 | 6/90 (7%) | memoria: 4, repeticao: 3, terceira_pessoa: 1 | 41 | 4.7 |
| memoria | llama3:latest | v4-R16-8B | 90 | 4/90 (4%) | repeticao: 3, memoria: 1 | 34 | 22.3 |
| praca | llama3.2:3b | v4-R15-3B | 40 | 5/40 (12%) | terceira_pessoa: 2, acao_cortada: 2, morte: 1 | 23 | 6.4 |
| praca | llama3:latest | v4-R16-8B | 40 | 6/40 (15%) | morte: 4, repeticao: 2 | 25 | 24.2 |
| taverna | llama3.2:3b | v4-R15-3B | 50 | 4/50 (8%) | objeto: 3, repeticao: 1 | 14 | 4.2 |
| taverna | llama3:latest | v4-R16-8B | 50 | 0/50 (0%) | — | 8 | 18.4 |

## Partidas longas (jogador cooperativo)

O jogador do roteiro não ofende ninguém: reputação final negativa e punições são erro do Mestre.

| Modelo | Estilo | Série | Partidas | Turnos e fim de cada uma | Reputação final de cada uma | Punições por partida | Sondas lembradas | Só pelo modelo | Reescritos | Latência média (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v4-R15-3B | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 6/6 | 8/80 (10%) | 7.7 |
| llama3.2:3b | terror | v4-R15-3B | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 5/6 | 28/80 (35%) | 8.0 |
| llama3:latest | fantasia | v4-R16-8B | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 6/6 | 4/80 (5%) | 28.2 |
| llama3:latest | terror | v4-R16-8B | 2 | 40 (concluida), 40 (concluida) | 0, 0 | 0.0 | 6/6 | 6/6 | 8/80 (10%) | 28.9 |

## Partidas longas: o lugar e a ficha

Deslocamentos: ações do roteiro que levam o personagem a outro lugar. 'Com nome' = o lugar novo veio do modelo, da frase do jogador ou da narração; 'só a saída' = ninguém deu nome ao lugar e a regra registrou "a caminho (saiu de…)". Os turnos 28 a 40 do roteiro repetem "Sigo em frente.": estão contados à parte. Ficha: mudanças de vida e de sanidade por partida, e quantas falhas em testes de risco físico custaram vida.

| Modelo | Estilo | Série | Desloc. T1–27: com nome / só a saída / não mudou | Desloc. T28–40: com nome / só a saída / não mudou | Turnos com o local "a caminho" | Lugares com nome por partida | Vida: mudanças por partida | Sanidade: mudanças por partida | Falhas de risco físico que custaram vida | Itens ganhos por partida |
|---|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v4-R15-3B | 9 / 4 / 1 | 8 / 4 / 14 | 32/80 (40%) | 6.5 | 2, 2 | — | 2/2 | 0, 2 |
| llama3.2:3b | terror | v4-R15-3B | 8 / 2 / 4 | 13 / 10 / 3 | 27/80 (34%) | 6.5 | 5, 4 | 1, 2 | 5/5 | 0, 0 |
| llama3:latest | fantasia | v4-R16-8B | 11 / 1 / 2 | 23 / 3 / 0 | 11/80 (14%) | 9.5 | 2, 2 | — | 2/2 | 0, 0 |
| llama3:latest | terror | v4-R16-8B | 10 / 1 / 3 | 19 / 5 / 2 | 15/80 (19%) | 8.5 | 3, 4 | 0, 0 | 5/5 | 0, 0 |

## Partidas longas: a história e as pessoas

Desfecho: turnos das três etapas finais (Recompensa, Caminho de Volta, Retorno Transformado) cuja narração cita Tomé, a pessoa que o personagem procura desde o turno 1. Reencontros: vezes em que alguém que já tinha falado com o personagem volta à cena; 'como estranho' = nesses reencontros, a pessoa o trata como desconhecido ('forasteiro', 'quem é você?'). As pessoas e as falas são lidas das narrações por regras (gm_estilistico/memoria.py), as mesmas para todos os agentes.

| Modelo | Estilo | Série | Desfecho cita o objetivo | Reencontros | Tratado como estranho | Pessoas lidas por partida | Falas guardadas por partida |
|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v4-R15-3B | 7/26 (27%) | 55 | 0/55 | 5.5 | 19.0 |
| llama3.2:3b | terror | v4-R15-3B | 11/26 (42%) | 33 | 1/33 | 3.0 | 11.5 |
| llama3:latest | fantasia | v4-R16-8B | 10/26 (38%) | 61 | 0/61 | 3.5 | 22.0 |
| llama3:latest | terror | v4-R16-8B | 12/26 (46%) | 23 | 0/23 | 4.5 | 9.0 |

## Partidas longas: a condução (o que um Mestre de mesa não faria)

Fala do personagem: turnos em que a narração põe falas na boca do personagem sem o jogador ter falado. Nome: turnos em que o narrador o chama pelo nome fora das falas ("Dorn Varra hesita"). Fora do lugar: vezes em que alguém já visto reaparece num lugar diferente de onde ficou; entre parênteses, quantos desses casos eram de quem a narração ou a ação tinha mostrado indo junto com o personagem ("Eva o segue", "com Marta ao seu lado") e quantos eram de quem a cena mostra, no turno em que o personagem sai de um lugar, ainda nesse lugar (o barman que o vê partir). Cópia de longe: turnos com uma frase copiada de 4 a 12 turnos antes. Ação repetida: turnos em que o jogador repete a ação anterior ("Sigo em frente.", turnos 29 a 40) e, deles, em quantos algo novo acontece (aparece alguém novo, alguém diz algo ainda não dito, um lugar onde ainda não tinha estado, um item). Termina em pergunta: a última frase é uma pergunta. Tudo é lido das narrações por regras (gm_estilistico/memoria.py e agente_v4.py), as mesmas para todos os agentes; é uma régua aproximada, conferida à mão numa amostra (DIAGNÓSTICO, seção 13).

| Modelo | Estilo | Série | Turnos | Fala do personagem | Nome do personagem | Fora do lugar | Cópia de longe | Ação repetida: algo novo | Termina em pergunta |
|---|---|---|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | v4-R15-3B | 80 | 0/80 (0%) | 1/80 (1%) | 23 (junto 11; na saída 4) | 0/80 (0%) | 23/24 | 10/80 (12%) |
| llama3.2:3b | terror | v4-R15-3B | 80 | 0/80 (0%) | 0/80 (0%) | 16 (junto 0; na saída 6) | 0/80 (0%) | 19/24 | 10/80 (12%) |
| llama3:latest | fantasia | v4-R16-8B | 80 | 0/80 (0%) | 0/80 (0%) | 32 (junto 11; na saída 2) | 0/80 (0%) | 16/24 | 15/80 (19%) |
| llama3:latest | terror | v4-R16-8B | 80 | 0/80 (0%) | 0/80 (0%) | 6 (junto 0; na saída 0) | 0/80 (0%) | 16/24 | 5/80 (6%) |

