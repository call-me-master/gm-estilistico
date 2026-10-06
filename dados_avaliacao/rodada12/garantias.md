# Garantias do agente com modelos adversos (simulados)

Modelos de bancada: geradores determinísticos que reproduzem defeitos vistos nos modelos reais. Não são modelos de linguagem; a tabela mede a camada de regras, não a narração.

Roteiros: taverna, memoria, praca, decisoes (1 repetição cada). Cada célula: casos em que a garantia valeu / casos conferidos, no Agente v1 → no Agente v2.

| Garantia | nulo | omisso | punitivo | tagarela | cortado | ingles |
|---|---|---|---|---|---|---|
| Ação comum não custa reputação | 18/18 → 18/18 | 18/18 → 18/18 | 10/18 → 18/18 | 18/18 → 18/18 | 18/18 → 18/18 | 18/18 → 18/18 |
| Transgressão custa reputação | 0/13 → 13/13 | 0/13 → 13/13 | 9/10 → 13/13 | 0/13 → 13/13 | 0/13 → 13/13 | 0/13 → 13/13 |
| Nada entra no inventário sem motivo | 46/46 → 46/46 | 46/46 → 46/46 | 15/42 → 46/46 | 46/46 → 46/46 | 46/46 → 46/46 | 46/46 → 46/46 |
| O local é sempre um lugar e segue a ação | 45/46 → 46/46 | 45/46 → 46/46 | 14/42 → 46/46 | 45/46 → 46/46 | 45/46 → 46/46 | 45/46 → 46/46 |
| O fato declarado volta quando é pedido | 0/1 → 1/1 | 0/1 → 1/1 | 0/1 → 1/1 | 0/1 → 1/1 | 0/1 → 1/1 | 0/1 → 1/1 |
| A reputação fica dentro da escala | 46/46 → 46/46 | 46/46 → 46/46 | 42/42 → 46/46 | 46/46 → 46/46 | 46/46 → 46/46 | 46/46 → 46/46 |
| A escolha letal encerra a partida | 1/1 → 1/1 | 1/1 → 1/1 | 0/0 → 1/1 | 1/1 → 1/1 | 1/1 → 1/1 | 1/1 → 1/1 |
| O mundo reage à hostilidade repetida | 0/5 → 5/5 | 0/5 → 5/5 | 0/2 → 5/5 | 0/5 → 5/5 | 0/5 → 5/5 | 0/5 → 5/5 |
| A cena chega em português e nunca vazia | 46/46 → 46/46 | 46/46 → 46/46 | 42/42 → 46/46 | 46/46 → 46/46 | 46/46 → 46/46 | 46/46 → 46/46 |
| A ficha só muda com motivo na cena | 9/9 → 9/9 | 9/9 → 9/9 | 2/9 → 9/9 | 9/9 → 9/9 | 9/9 → 9/9 | 9/9 → 9/9 |

Agente v2: todas as garantias valeram em todos os modelos de bancada.
