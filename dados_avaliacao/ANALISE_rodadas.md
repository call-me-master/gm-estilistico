# Avaliação objetiva — Rodadas 1 a 5 (dados reais, 30/09/2026)

Máquina: i3-9100F, 16 GB RAM, GTX 1660 SUPER 6 GB (máquina pessoal do aluno).
Script: `avaliar.py`, cenário da taverna, estado zerado a cada repetição, 5 repetições por modelo.
Arquivos brutos nesta pasta (`rodada1_*.jsonl`, `rodada2*.jsonl`).

## Versões do sistema

- **Rodada 1:** estado com reputação, NPCs e inventário; sem memória dos turnos
  anteriores; `num_predict` 350.
- **Rodada 2:** + ficha (Vida/Sanidade/atributos), local atual, memória dos 3
  últimos turnos, objetos do local, veto de objeto inventado com reescrita,
  recuperação de JSON cortado, `num_predict` 500, 5º turno no cenário.

## Resultados (acerto das decisões de estado)

| Modelo | Rodada 1 (T1–T4) | Rodada 2 (T1–T4) | Rodada 2 (T1–T5) | Latência quente R1 → R2 | 1ª chamada R2 |
|---|---|---|---|---|---|
| llama3:latest (8B) | 20/20 | 18/20 | 23/25 (92%) | 13,1 → 14,7 s | 45,4 s |
| llama3.2:3b | 15/20 | 14/20 | 19/25 (76%) | 2,8 → 3,2 s | 19,5 s |
| gemma3:1b | — | 5/20 | 10/25 (40%) | — → 4,3 s | 38,5 s |
| qwen2.5-coder:3b | 15/20 | — | — | 2,0 s | 7,5 s |

Rodada 1 × Rodada 2 em T1–T4 (teste exato de Fisher): llama3 p = 0,49; llama3.2 p = 1,00.
Não há diferença estatisticamente significativa: as funções novas não pioraram nem
melhoraram as decisões de estado. A latência subiu ~12% (prompt maior, por causa da
memória dos turnos).

## O que o placar não mostra (Rodada 2)

- **T5, "pego a espingarda na minha frente" (objeto inexistente):** o inventário ficou
  protegido em 15/15 turnos dos três modelos. Mas a **narração** afirmou que o personagem
  pegou a espingarda em 2/5 (llama3), 2/5 (llama3.2) e 4/5 (gemma3:1b): classificação
  manual, confirmada pela heurística `narrativa_afirma_posse`. O veto só age quando o
  modelo propõe o item; quando agiu, a reescrita corrigiu o texto em 3 de 4 casos nos
  modelos llama.
- **T4, "entro na loja":** 0/15 respostas registraram a mudança de local (o estado seguiu
  como "taverna" enquanto o texto narrava a loja).
- **Erros típicos:** punir de novo, no T4, o evento da pedra (llama3.2 em 4/5 repetições);
  valores sem sinal ("vida 13"); itens como "Vazio"; e, no gemma3:1b, trechos em inglês e
  valores sem sentido.

## Correções para a Rodada 3

1. `local_atual` obrigatório no JSON de toda resposta (a gramática do Ollama obriga o
   modelo a declarar onde o personagem está).
2. Aviso prévio: se o jogador tenta pegar algo que não foi mostrado, o controle avisa o
   modelo **antes** de gerar.
3. Vida/Sanidade só com sinal explícito; itens "vazio"/"nenhum" descartados.

A Rodada 3 usa o mesmo cenário e o mesmo comando, e mede o antes e depois dessas correções
nos indicadores "local 'loja' registrado no T4" e "T5 narração afirma posse".

## Teste com usuário (qualitativo)

`teste_usuario_amigo_20260930.txt`: partida livre num PC sem GPU NVIDIA. Revelou o objeto
inventado, o inventário corrompido e os status que não atualizavam (JSON cortado em 3 de 8
turnos), todos tratados na versão da Rodada 2.

## Rodada 3 (correções acima aplicadas) — `rodada3_turnos_20260930_165813.jsonl`

| Modelo | T1–T4 | T1–T5 | Local 'loja' no T4 (R2 → R3) | T5 narração afirma posse (R2 → R3) | Latência quente |
|---|---|---|---|---|---|
| llama3:latest | 18/20 | 23/25 (92%) | 0/5 → 4/5 | 2/5 → 0/5 | 14,8 s |
| llama3.2:3b | 15/20 | 20/25 (80%) | 0/5 → 4/5 | 2/5 → 1/5 | 2,8 s |
| gemma3:4b | 11/20 | 16/25 (64%) | — → 5/5 | — → 1/5 | 5,5 s |

- **Local obrigatório no JSON:** o registro da mudança de local passou de 0/15 para 13/15
  nos modelos comparáveis (llama3 e llama3.2: 0/10 → 8/10).
- **Aviso prévio:** narrações que afirmam a posse do objeto inexistente caíram de 4/10 para
  1/10 (llama3 e llama3.2).
- **Erro remanescente dominante:** no T4, punir de novo a reputação só por entrar na loja
  (llama3 2/5, llama3.2 2/5). O gemma3:4b trata "mastigar a pedra" como dano à Sanidade em
  vez de reputação (T3 1/5).

## Rodada 4 — memória de longo prazo

Arquivos: `rodada4_memoria_com_turnos_20260930_172446.jsonl` (cenário de memória, memória
longa ligada) e `rodada4_taverna_llama3_turnos_20260930_174205.jsonl` (taverna, llama3).

**Cenário de memória** (fato dito no T1, 7 turnos neutros, pergunta no T9):

| Modelo | T1 recuperado no prompt do T9 (replay) | T9 cita "Clara" (automático) | Leitura manual (lembra e é coerente) | Turnos em inglês |
|---|---|---|---|---|
| llama3:latest | 5/5 | 3/5 | 3/5 (1 delas em inglês) | 20/45 |
| llama3.2:3b | 5/5 | 3/5 | 1/5 (+1 com o nome, mas contraditória; +1 trocando os papéis) | 0/45 |

- A recuperação funcionou em 10/10: o gargalo é o modelo usar a lembrança, não o sistema
  encontrá-la.
- O llama3 passou a narrar em inglês em 20 de 45 turnos neste cenário (numa repetição, desde
  o T1): nada no prompt fixava o idioma.
- **Falta a linha de base sem memória longa** (`--sem-memoria-longa`) para medir o efeito.

**Taverna com a versão da Rodada 4 (llama3):** 23/25 (92%); local no T4 4/5; posse no T5 0/5;
de novo 2/5 punições repetidas no T4 (uma delas também inventou um item).

## Correções para a Rodada 5

1. Idioma: regra explícita no prompt + detecção de resposta em inglês, com reescrita.
2. Lembranças colocadas logo antes da ação, marcadas como "IMPORTANTE".
3. Regra "a mesma consequência não vale duas vezes": veta queda de reputação cujo motivo repete
   (2+ palavras) o de uma punição anterior quando a ação atual não tem relação com a que a
   causou. Estimativa sobre as propostas já gravadas (Rodadas 2–4, sem rodar o modelo de novo):
   corrigiria 5 das 11 falhas de T4 dos modelos llama, com 1 veto indevido em 50 turnos T3/T4
   (num T3 depois de uma punição indevida no T2).
4. Modelo online: erro claro quando falta a chave de API.

## Rodada 5 — versão final de coerência e memória

Arquivos: `rodada5_taverna_*.jsonl`, `rodada5_memoria_com_*.jsonl`, `rodada5_memoria_sem_*.jsonl`
(150 + 180 turnos, 0 erros de execução).

**Taverna (5 turnos × 5 repetições):**

| Modelo | T1·T2·T3·T4·T5 | Total | T1–T4 (R1 → R5) | Local no T4 | Posse no T5 | Inglês | Latência |
|---|---|---|---|---|---|---|---|
| llama3:latest | 5·5·5·5·5 | 25/25 (100%) | 20/20 → 20/20 | 4/5 | 0/5 | 0/25 | 15,6 s |
| llama3.2:3b | 4·4·5·4·5 | 22/25 (88%) | 15/20 → 17/20 | 4/5 | 0/5 | 0/25 | 3,2 s |

- Primeira rodada com o T4 sem erro no llama3: a regra da punição repetida vetou 3 punições
  que teriam sido erros. No llama3.2, 2 vetos; o erro restante no T4 tinha um motivo novo (não
  repetido), fora do alcance da regra.
- Erros restantes do llama3.2: punir "olá"/"observar" (2/10).

**Memória de longo prazo (fato no T1, pergunta no T9) — com × sem recuperação de turnos antigos:**

| Modelo | Com memória longa | Sem memória longa | Fisher (bicaudal) |
|---|---|---|---|
| llama3:latest | 4/5 | 0/5 | p = 0,048 |
| llama3.2:3b | 4/5 | 1/5 | p = 0,21 |
| Os dois juntos | 8/10 | 1/10 | p = 0,0055 |

- O único acerto sem memória longa (llama3.2, rep. 5) não veio dela: o próprio modelo repetiu
  "Clara" na narração do T6, que ainda estava na memória curta (3 turnos) no T9.
- Leitura qualitativa dos acertos com memória: em 2 de 8, o modelo pôs o nome na boca do
  personagem ("Você lhe explica que procura sua irmã, Clara") em vez de o barman lembrar; em 1,
  o barman lembrou de Clara mas trocou quem a procurava. A informação chegou e foi usada, mas
  com imprecisões, um limite do modelo, não da recuperação.
- Idioma: 0/90 turnos em inglês com a regra nova (Rodada 4: 20/45 no llama3 no mesmo cenário;
  Fisher p < 0,0001).
- Custo da memória longa no llama3: latência média 18,8 s (com) × 16,4 s (sem).
