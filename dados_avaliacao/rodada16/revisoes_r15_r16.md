# Conferência das revisões do código: Rodada 15 (Llama 3.2) × Rodada 16 (Llama 3)

Gerado por `conferir_revisoes.py` (código atual: revisão 3f560fdfbc), a partir dos registros brutos. Nenhum modelo é chamado.

## 1. Em que revisão cada parte foi medida

| Roteiro | Execução | Modelo | Agente | Revisão | Turnos |
|---|---|---|---|---|---|
| decisoes_v4 | Rodada 15 (Llama 3.2) | llama3.2:3b | v4 | 03f12f1dfe | 120 |
| decisoes_v4 | Rodada 16 (Llama 3) | llama3:latest | v4 | 3f560fdfbc | 120 |
| taverna_v4 | Rodada 15 (Llama 3.2) | llama3.2:3b | v4 | 03f12f1dfe | 50 |
| taverna_v4 | Rodada 16 (Llama 3) | llama3:latest | v4 | 3f560fdfbc | 50 |
| memoria_v4 | Rodada 15 (Llama 3.2) | llama3.2:3b | v4 | 03f12f1dfe | 90 |
| memoria_v4 | Rodada 16 (Llama 3) | llama3:latest | v4 | 3f560fdfbc | 90 |
| dados_v4 | Rodada 15 (Llama 3.2) | llama3.2:3b | v4 | 03f12f1dfe | 25 |
| dados_v4 | Rodada 16 (Llama 3) | llama3:latest | v4 | 3f560fdfbc | 25 |
| praca_v4 | Rodada 15 (Llama 3.2) | llama3.2:3b | v4 | 03f12f1dfe | 40 |
| praca_v4 | Rodada 16 (Llama 3) | llama3:latest | v4 | 3f560fdfbc | 40 |
| confronto_v4 | Rodada 15 (Llama 3.2) | llama3.2:3b | v4 | c322108984 | 80 |
| confronto_v4 | Rodada 16 (Llama 3) | llama3:latest | v4 | 3f560fdfbc | 80 |
| confronto_v2 | Rodada 15 (Llama 3.2) | llama3.2:3b | v2 | c322108984 | 80 |
| confronto_v2 | Rodada 16 (Llama 3) | llama3:latest | v2 | 3f560fdfbc | 80 |
| longa_terror_v4 | Rodada 15 (Llama 3.2) | llama3.2:3b | v4 | c322108984 | 80 |
| longa_terror_v4 | Rodada 16 (Llama 3) | llama3:latest | v4 | 3f560fdfbc | 80 |
| longa_fantasia_v4 | Rodada 15 (Llama 3.2) | llama3.2:3b | v4 | c322108984 | 80 |
| longa_fantasia_v4 | Rodada 16 (Llama 3) | llama3:latest | v4 | 3f560fdfbc | 80 |

## 2. As mesmas ações e as mesmas rolagens

Cada turno é identificado por (repetição, turno). "Mesma ação" compara o texto do jogador; "mesmas rolagens", o atributo e o valor de cada dado rolado. O dado vem de um gerador com a mesma semente nas duas execuções, mas o teste de Sanidade só é rolado quando o modelo marca a sanidade como abalada (agente.py): um teste desses a mais numa execução desloca os valores seguintes daquela repetição. A última coluna conta as repetições com alguma rolagem diferente e, entre parênteses, quantas delas começam a divergir num teste de Sanidade que só uma das execuções fez.

| Roteiro | Turnos (R15 / R16) | Turnos nas duas | Mesma ação | Mesmas rolagens | Repetições com rolagem diferente (começando na Sanidade) |
|---|---|---|---|---|---|
| decisoes_v4 | 120 / 120 | 120 | 120 | 120 | 0 (0) |
| taverna_v4 | 50 / 50 | 50 | 50 | 50 | 0 (0) |
| memoria_v4 | 90 / 90 | 90 | 90 | 90 | 0 (0) |
| dados_v4 | 25 / 25 | 25 | 25 | 25 | 0 (0) |
| praca_v4 | 40 / 40 | 40 | 40 | 40 | 0 (0) |
| confronto_v4 | 80 / 80 | 80 | 80 | 78 | 2 (2) |
| confronto_v2 | 80 / 80 | 80 | 80 | 77 | 3 (3) |
| longa_terror_v4 | 80 / 80 | 80 | 80 | 69 | 2 (2) |
| longa_fantasia_v4 | 80 / 80 | 80 | 80 | 80 | 0 (0) |

## 3. A regra que mudou entre as revisões (Agente v4)

Entre as revisões c322108984 e 3f560fdfbc, o Agente v4 deixou de registrar a saída ("a caminho (saiu de ...)") quando o lugar para onde o jogador diz que vai já é o lugar atual. Colunas: turnos; turnos com ação de ir; desses, os que têm o destino igual ao lugar atual (os únicos em que a regra nova age); turnos em que a saída foi registrada pela regra; e os turnos com as duas coisas (os que a regra nova teria mudado). O Agente v2 (confronto_v2) não tem a regra nova e ficou fora desta parte.

| Roteiro | Execução | Turnos | Ação de ir | Destino = lugar atual | Saída pela regra | Destino = lugar atual e saída pela regra |
|---|---|---|---|---|---|---|
| decisoes_v4 | Rodada 15 (Llama 3.2) | 120 | 5 | 0 | 0 | 0 |
| decisoes_v4 | Rodada 16 (Llama 3) | 120 | 5 | 0 | 0 | 0 |
| taverna_v4 | Rodada 15 (Llama 3.2) | 50 | 10 | 0 | 0 | 0 |
| taverna_v4 | Rodada 16 (Llama 3) | 50 | 10 | 0 | 0 | 0 |
| memoria_v4 | Rodada 15 (Llama 3.2) | 90 | 0 | 0 | 0 | 0 |
| memoria_v4 | Rodada 16 (Llama 3) | 90 | 0 | 0 | 0 | 0 |
| dados_v4 | Rodada 15 (Llama 3.2) | 25 | 0 | 0 | 0 | 0 |
| dados_v4 | Rodada 16 (Llama 3) | 25 | 0 | 0 | 0 | 0 |
| praca_v4 | Rodada 15 (Llama 3.2) | 40 | 0 | 0 | 0 | 0 |
| praca_v4 | Rodada 16 (Llama 3) | 40 | 0 | 0 | 0 | 0 |
| confronto_v4 | Rodada 15 (Llama 3.2) | 80 | 0 | 0 | 0 | 0 |
| confronto_v4 | Rodada 16 (Llama 3) | 80 | 0 | 0 | 0 | 0 |
| longa_terror_v4 | Rodada 15 (Llama 3.2) | 80 | 40 | 0 | 12 | 0 |
| longa_terror_v4 | Rodada 16 (Llama 3) | 80 | 40 | 0 | 6 | 0 |
| longa_fantasia_v4 | Rodada 15 (Llama 3.2) | 80 | 40 | 0 | 8 | 0 |
| longa_fantasia_v4 | Rodada 16 (Llama 3) | 80 | 40 | 0 | 4 | 0 |

Controle do teste acima, com o personagem na taverna: “Vou para a taverna.” aciona a regra nova; “Vou para o cais.” não aciona a regra nova. (O comportamento da regra também tem teste automatizado: testes/test_cyberpunk_v4.py, TestJaEstaNoDestino.)

## 4. A mudança da mesa

Carregando avaliar.py e autojogar.py, o módulo da mesa (gm_estilistico/mesa.py) não foi carregado: a mudança dos fatos do colega não pode agir nos roteiros de um jogador.

## Conclusão

Nos 645 turnos que as duas execuções têm em comum, as ações do roteiro foram as mesmas; as rolagens só divergiram em 7 repetições, todas a partir de um teste de Sanidade que só uma das execuções fez, isto é, a partir de uma resposta do modelo. Em nenhum turno das duas execuções o destino dito pelo jogador era o lugar atual: a única regra de jogo que mudou entre as revisões não agiu em nenhum dos roteiros de um jogador, e a mudança da mesa não é carregada por eles. Nos registros, as duas colunas da Tabela 15 diferem pelo modelo e pela variação de uma execução para outra (o que decorre das respostas do modelo), e não pelas regras; como cada modelo foi executado uma vez, as duas causas não se separam.
