# Replay da memória do mundo (Agente v3) sobre partidas longas do v2 — /home/claude/gm_estilistico_prototipo/dados_avaliacao/rodada12

Código: revisão 1da79b6a8b. Cada partida é jogada de novo pelo v2 e pelo v3 com as narrações que o modelo real gravou. Mede o que o prompt do v3 traz a mais; NÃO mede o que o modelo faria com isso.

Sondas: o turno em que o jogador pergunta pela pessoa que procura ("Pergunto se alguém aqui sabe algo sobre a pessoa que eu procuro."). 'Fala anterior sobre Tomé' = o prompt do v3 traz algo que uma pessoa da história já disse citando Tomé, dito pelo menos 4 turnos antes (fora da janela de 3 turnos do v2).

| Modelo | Estilo | Rep. | Turnos | Turnos com pessoas no prompt | Sondas com fala anterior sobre Tomé | Caracteres a mais no prompt (média; máximo) |
|---|---|---|---|---|---|---|
| llama3.2:3b | fantasia | 1 | 40 | 33 | 1/3 | 680; 1261 |
| llama3.2:3b | fantasia | 2 | 40 | 34 | 1/3 | 679; 1303 |
| llama3.2:3b | terror | 1 | 40 | 34 | 1/3 | 449; 901 |
| llama3.2:3b | terror | 2 | 40 | 39 | 1/3 | 794; 1313 |
| llama3:latest | fantasia | 1 | 40 | 36 | 0/3 | 607; 1072 |
| llama3:latest | fantasia | 2 | 40 | 39 | 2/3 | 933; 1395 |
| llama3:latest | terror | 1 | 40 | 39 | 2/3 | 785; 1435 |
| llama3:latest | terror | 2 | 40 | 33 | 2/3 | 721; 1384 |

Total: em 10 de 24 sondas o v3 levaria ao Mestre o que alguém já tinha dito sobre Tomé, fora da janela de 3 turnos.

