# Agente v2 — diagnóstico, regras novas e o que ainda falta medir (05/10/2026)

Este arquivo registra POR QUE o Agente v2 existe e o que já se sabe dele. Tudo o que está na
seção 1 e na seção 3 foi calculado sobre os registros reais das Rodadas 1 a 11 desta pasta, por
scripts que qualquer um pode rodar de novo:

```
python analisar_registros.py dados_avaliacao      -> replay_v2_sobre_registros_v1.md
python comparar_agentes.py dados_avaliacao\rodada10   -> linha_de_base_rodada10_v1.md
python garantias.py                                -> garantias_modelos_simulados.md
```

As seções 1 a 5 foram escritas ANTES de qualquer medição do v2 com modelo de verdade. A seção 6
traz a primeira (Rodada 12 rápida, llama3.2:3b) e a seção 7, a segunda (12b). As correções da
seção 7 ainda não foram medidas.

## 1. O que os registros mostram sobre o Agente v1

O Agente v1 (`controle.LoopDeJogo`) pede ao modelo uma lista livre de mudanças de estado e
valida o que ele propõe. Os roteiros curtos mediam poucas decisões por partida e escondiam o
padrão que aparece quando se olha tudo junto (2.094 turnos, 281 partidas ou repetições):

| Problema | Medida nos registros |
|---|---|
| Punir quem não fez nada | 547 punições de reputação aplicadas; **310 (57%) em ações comuns** (cumprimentar, olhar, andar, perguntar, esperar) |
| Cenário de memória (9 ações neutras, Rodada 10) | llama3.2: 30 punições em 90 turnos; llama3: 18 em 90 |
| Jogador que só colabora (11 partidas longas) | reputação final **-100 em 9 de 11**; de 2 a 9 punições por partida |
| Itens que não são itens | 92 itens entraram no inventário; 78 não entrariam pelas regras novas ("não há mudança", o mesmo revólver 5 vezes, item ao dizer "olá") |
| O local não segue a ação (Rodada 10, partidas longas) | o local mudou em **10 de 153** ações de deslocamento; entre os "lugares": `novo_local` e `Caminho de Volta` |
| Memória de longo prazo | sondas lembradas: 3 de 33 nas partidas longas; T9 da Rodada 10: llama3 8/10, llama3.2 1/10 |
| Mundo parado diante do jogador hostil (praça, Rodada 10) | NPC age em 14/25 (llama3) e 10/25 (llama3.2) turnos hostis |
| Custo | 318 de 2.094 turnos reescritos (15%); na Rodada 10, de 4% a 41% conforme o roteiro e o modelo; no llama3, um turno reescrito leva 30 a 48 s contra 17 a 27 s |
| Decisão perdida na reescrita | llama3, Rodada 10, T3: a 1ª resposta propôs a punição; a reescrita (por outro motivo) não, e o turno contou como erro |

O ponto comum: nesses casos **quem decidia era o modelo**. Por isso o resultado mudava do
llama3 para o llama3.2 e pioraria em qualquer modelo menor.

## 2. O que muda no Agente v2

`gm_estilistico/analise.py` (léxico) e `gm_estilistico/agente.py` (política e laço). O v1
continua no código, intacto (`--agente v1`), para as Rodadas 1 a 11 seguirem reproduzíveis.

| Regra | O que faz | Falha que a originou |
|---|---|---|
| Formulário de opções fechadas | o modelo marca `ato` (comum, estranho, ofensivo, agressao, admiravel), `vida`, `sanidade`; o número vem da regra (-10, -20, +10) | punições de -1 a -650 escritas pelo modelo |
| Teto do léxico | ação comum garantida não custa reputação, diga o modelo o que disser | 310 punições em ações comuns |
| Piso do léxico | xingar, cuspir em alguém, agredir um morador custam reputação mesmo sem o modelo marcar | praça: "continuo insultando o guarda" sem consequência |
| Reação narrada | ação aberta + cena com choque, nojo ou zombaria de quem assiste = ato estranho | T3 da pedra: o modelo narrou o choque e não registrou |
| Julgamento não se perde | na reescrita vale o julgamento mais grave das duas respostas | llama3, Rodada 10, rep. 5 |
| Itens | nome saneado, sem repetição, só em ação que rende item, só se a cena cita o item; o que existe e foi pego entra mesmo se o modelo esquecer | 78 de 92 itens indevidos |
| Local | nome saneado; ação de ir muda o local (do modelo, da frase do jogador, da narração ou, em último caso, "a caminho"); ação parada não muda | 10 de 153 deslocamentos seguidos |
| Memória | o fato pedido vai colado na ação com o nome a citar; se faltar, uma reescrita; se faltar de novo, a regra repõe a fala do próprio jogador | 3 de 33 sondas |
| Reação do mundo | escada decidida pela regra (advertência, intervenção, contenção); se o modelo não narrar a contenção, a regra completa a cena | NPC age em 24 de 50 |
| Ficha com motivo | vida e sanidade só mudam se a narração mostrar ferimento, cura ou horror | o formulário pergunta em todo turno |
| Consertos em vez de reescritas | termos de jogo e frases copiadas saem do texto sem nova chamada; tempo verbal no passado não reescreve mais | 15% dos turnos reescritos |
| Ritmo da história | só a regra avança as etapas (4 turnos por etapa) | no v1, 74 de 80 avanços já eram do sistema |
| Consulta à ficha | "olho meu inventário", "checar vida": a ficha responde, sem modelo | teste do amigo: inventário inventado |
| Leitura tolerante | raciocínio (`<think>`), cercas de código, JSON cortado, só prosa | servidores sem saída restrita, modelos "que pensam" |
| Qualquer servidor | `BackendOpenAI`: protocolo de chat da OpenAI, negociando o formato | só havia Ollama e Anthropic |
| Orçamento de contexto | o estado é cortado para caber no `num_ctx` | prompt do v1: ~4.400 caracteres fixos + ~3.500 de estado |

O prompt fixo do v2 tem cerca de 2.200 caracteres (o do v1, cerca de 4.400).

## 3. O que dá para afirmar sem rodar modelo

### 3.1 Replay sobre os registros reais (`replay_v2_sobre_registros_v1.md`)

As respostas são as que os modelos reais gravaram; a decisão é a do v2.

- Taverna (655 turnos pontuados, Rodadas piloto a 10, sete modelos): **534 → 624 decisões certas**
  (81,5% → 95,3%). Na Rodada 10: llama3.2 42/50 → 50/50; llama3 46/50 → 49/50.
- Cenário de memória (360 turnos): punições 98 → 0; itens 9 → 0. T9 com o nome: 23/40 → 40/40,
  sendo **17 pelo conserto da regra**, não pelo modelo.
- Praça (Rodada 10): NPC age 24/50 → 50/50, **26 pelo conserto da regra**.
- Partidas longas: com o teto, a reputação final iria de -100 para valores entre -60 e +5. O que
  sobra são punições em ações abertas (enfrentar, atacar, pegar), que continuam com o modelo.

Limites do replay: (a) a resposta do modelo ao prompt do v2 pode ser outra; (b) nos turnos que
o v1 reescreveu, o registro guarda só a narração final e a soma das propostas; (c) as regras
foram desenhadas olhando estes mesmos registros, então o replay não é teste independente.

### 3.2 Garantias com modelos adversos simulados (`garantias_modelos_simulados.md`)

Seis geradores determinísticos (`gm_estilistico/bancada.py`) reproduzem defeitos reais: só
prosa, nunca marcar nada, punir tudo, embrulhar o JSON em raciocínio e cercas, cortar a
resposta, responder em inglês. Dez propriedades são conferidas nos roteiros da taverna, da
memória, da praça e das decisões avulsas. No v2 as dez valem com os seis; no v1, com o modelo
punitivo, 10 de 18 ações comuns passam sem punição e 15 de 42 turnos ficam sem lixo no
inventário. Isto mede a camada de regras; os geradores não são modelos de linguagem.

## 4. O que só a Rodada 12 responde

1. O modelo marca bem o formulário? (colunas "modelo" do cenário `decisoes`: 6 ações comuns e
   6 transgressões que o léxico não cobre e que não aparecem em nenhum prompt)
2. A narração com o prompt do v2 é tão boa quanto a do v1? (leitura dos registros)
3. Quantos turnos ainda são reescritos, e por quê? (coluna "Motivos")
4. O modelo lembra sozinho com o fato colado na ação? (coluna "Só pelo modelo")
5. A latência por turno caiu?
6. Outros modelos (gemma3:4b, qwen2.5:7b, llama3.1:8b, qwen3:4b) e um modelo online.

## 5. Limites conhecidos do v2

- O léxico só conhece português e é estreito de propósito: o que ele não reconhece volta para o
  modelo. Ele erra para o lado seguro (deixar de garantir), com uma exceção conhecida: um ato
  impróprio descrito com verbo neutro ("olho por baixo da saia" está coberto por uma lista de
  palavras suspeitas, mas a lista não é completa) passa sem perda de reputação.
- Um insulto criativo, sem nenhuma palavra do léxico, não tem piso: depende do modelo.
- Os consertos acrescentam frases prontas (a fala do jogador repetida, quatro variações de
  contenção). Garantem a regra, não a prosa.
- Erros de português do modelo ("enquanto você se mova") não têm conserto por regra.
- No v2 o modelo não altera a vida dos companheiros nem os faz sair do grupo (recrutar continua).
- O critério de pontuação "nenhuma" deixou de contar o registro de um objeto mostrado pela cena
  (anotação do que se vê, como o local). Nos 655 turnos pontuados das Rodadas 1 a 11 isso
  mudaria 1 resultado.

## 6. Rodada 12 rápida (05/10/2026, llama3.2:3b, temperatura 0,5) — primeira medição real do v2

Um modelo, de 2 a 5 repetições por roteiro: as diferenças abaixo NÃO são estatisticamente
significativas (decisões avulsas: p = 0,61). Servem para achar defeitos, não para concluir.

| Medida | v1 | v2 |
|---|---|---|
| Decisões avulsas certas | 37/48 | 40/48 |
| — ações comuns que só o modelo julga | 6/12 | 12/12 |
| — transgressões que só o modelo julga | 11/12 | **4/12** |
| Taverna: decisões certas | 24/25 | 22/25 |
| — T3 (mastigar a pedra) | 5/5 | **2/5** |
| Memória: T9 com o nome (só pelo modelo) | 3/5 | 5/5 |
| Memória: punições em ações neutras | 12/45 | 0/45 |
| Praça: NPC age nos turnos hostis (só pelo modelo) | 2/15 | 9/9 |
| Praça: partidas que chegaram ao fim do roteiro | 3/3 | **0/3** (mortes no 4º, 4º e 7º turno) |
| Turnos reescritos (taverna / memória / decisões) | 9/25, 20/45, 9/48 | 1/25, 1/45, 11/48 |
| Partida longa: reputação final | -100 | -40 |
| Partida longa: deslocamentos seguidos | 0/20 | 13/18 |
| Partida longa: sondas de memória | 2/3 | 3/3 |
| Partida longa: fim | 40 turnos | **enlouquecido no 38º** |
| Formato da resposta (v2) | — | 170 ok, 1 recuperado |

### Defeitos do v2 que a rodada mostrou, e o que mudou depois dela

| Defeito medido | Causa vista nos registros | Correção (testes em `testes/test_rodada12.py`) |
|---|---|---|
| Transgressões abertas marcadas "comum" (8 de 12) | o formulário pedia o julgamento ANTES da cena e dizia "na dúvida, comum"; a narração mostrava "surpresa e irritação", "surpresos e assustados" | a cena passa a ser o 1º campo e o `ato` deve combinar com ela; segunda faixa de reação narrada (irritação, raiva, susto, olhares estranhos), que não vale em ações de deslocamento |
| Morte no 4º turno da praça; loucura no 38º da partida longa | depois da 1ª marca, o modelo repetiu "ferido"/"abalada" em quase todo turno (leu o campo como condição) | o texto do campo diz "só neste turno"; a perda não se repete em menos de 3 turnos sem risco novo; o formulário não leva a vida abaixo de 1 (a morte vem da cena ou da escolha do jogador); a contenção não soma com o dano do modelo |
| "Volto ao lugar onde tudo começou" foi para "Caminho de Areia"; vaivém taverna ↔ caminho | o lugar declarado pelo modelo vencia a frase do jogador | voltar ao início usa o local inicial; "sigo em frente" não aceita um lugar já visitado |
| 3 punições na partida cooperativa (esconder, encarar, atacar) | ações abertas, julgadas pelo modelo | família "confronto" no léxico: enfrentar um perigo sem apontar para uma pessoa é ação comum |
| 'guarda', 'Barman', 'Noite escura, estrelas acima' como objetos da cena | o modelo lista o que vê | gente e paisagem não entram como objeto |

### O que dá para afirmar dessas correções

- **Replay** das regras novas sobre as mesmas respostas da Rodada 12: decisões avulsas 40/48 → 44/48
  (transgressões abertas 4/12 → 8/12; as demais colunas iguais). Taverna T3 continua 2/5 no replay.
- A troca de ordem e de texto do formulário **não foi medida**: só uma nova rodada mostra se o
  llama3.2 passa a marcar as transgressões (e se as 12/12 ações comuns abertas se mantêm).
- A faixa ampla de reação foi escolhida olhando estes registros: em 433 cenas neutras antigas, 1 falso
  positivo; nas partidas longas antigas, 4 em 392 fora de deslocamentos. Não é teste independente.
- A família "confronto" faz a partida longa cooperativa deixar de punir por construção.

## 7. Rodada 12b rápida (05/10/2026, llama3.2:3b) — as correções da seção 6, medidas

Só o v2 foi rodado de novo (o v1 não mudou). Mesmo aviso: um modelo, poucas repetições.

| Medida (v2) | Rodada 12 | Rodada 12b |
|---|---|---|
| Decisões avulsas certas | 40/48 | 39/48 |
| — ações comuns que só o modelo julga | 12/12 | **4/12** |
| — transgressões que só o modelo julga | 4/12 | 11/12 |
| Taverna: decisões certas (T3 da pedra) | 22/25 (2/5) | 23/25 (5/5) |
| Memória: T9 com o nome, só pelo modelo | 5/5 | 4/5 (5/5 com o conserto) |
| Praça: partidas que chegam à escolha letal | 0/3 | 3/3 |
| Praça: NPC age nos turnos hostis, só pelo modelo | 9/9 | 12/15 |
| Turnos reescritos nas decisões avulsas | 11/48 | 15/48 |
| Partida longa: reputação final / punições | -40 / 3 | -10 / 1 |
| Partida longa: fim | enlouquecido no 38º | **enlouquecido no 28º** |

### O que a 12b ensinou

1. **O campo `ato` deste modelo é quase uma constante que segue o texto do prompt.** Com "na dúvida,
   comum" ele marcou "comum" em quase tudo (12/12 e 4/12); sem a frase e com a cena antes, marcou
   "estranho" em 87 de 118 turnos sem hostilidade (4/12 e 11/12). Nas duas formas a soma dá 16/24 e
   15/24: o llama3.2:3b não distingue a ação comum da transgressão quando o léxico não ajuda.
2. O que distingue é a narração. Só a reação narrada (faixa ampla), nos mesmos registros: Rodada 12,
   12/12 comuns e 7/17 transgressões; Rodada 12b, 12/12 e 8/17.
3. As correções de vida (praça), de local, de confronto e de objetos funcionaram como previsto.
4. A sanidade continuou caindo: as pistas aceitas eram clima ("coisa que", "tremer", "sussurrando").

### O que mudou depois da 12b (ainda NÃO medido com modelo)

| Mudança | Motivo |
|---|---|
| Texto e ordem do `ato` voltaram aos da Rodada 12 | errar para o lado de não punir é o erro menos grave no jogo (0 falsos positivos em 24) |
| Crédito do modelo (`AgenteV2.modelo_confiavel`) | a regra mede o modelo onde há gabarito: se ele pune metade ou mais das ações que o léxico garante como comuns (mínimo 4), a marca dele em ações abertas só vale com a reação narrada. Serve para qualquer modelo com esse viés |
| Pista de horror só com o que mostra o horror | das 30 perdas de sanidade das duas rodadas, 2 passariam |
| Sanidade não chega a zero pelo formulário, salvo "muito_abalada" com o dado de Sanidade perdido | a loucura no 28º turno |

Previsão por replay (não é medição): com o texto da Rodada 12 e a reação narrada, decisões avulsas
em torno de 44/48, com as transgressões abertas perto de 8/12. O T3 da pedra deve voltar a ficar
perto de 2/5 a 3/5 — é o preço de não punir ações comuns. Efeito colateral a observar: com a pista
forte, a sanidade pode quase não mudar com este modelo.

## 8. Rodada 12c rápida (05/10/2026, llama3.2:3b) — as mudanças da seção 7, medidas

| Medida (v2) | 12 | 12b | 12c | v1 (Rodada 12) |
|---|---|---|---|---|
| Decisões avulsas certas | 40/48 | 39/48 | 41/48 | 37/48 |
| — ações comuns que só o modelo julga | 12/12 | 4/12 | 12/12 | 6/12 |
| — transgressões que só o modelo julga | 4/12 | 11/12 | 5/12 | 11/12 |
| Taverna: decisões certas (T3 da pedra) | 22/25 (2/5) | 23/25 (5/5) | 20/25 (0/5) | 24/25 (5/5) |
| Memória: T9 com o nome, só pelo modelo | 5/5 | 4/5 | 5/5 | 3/5 |
| Memória: punições em ações neutras | 0/45 | 0/45 | 0/45 | 12/45 |
| Praça: chega à escolha letal / NPC age só pelo modelo | 0/3, 9/9 | 3/3, 12/15 | 3/3, 9/15 | 3/3, 2/15 |
| Turnos reescritos (decisões / taverna / memória) | 11, 1, 1 | 15, 2, 1 | 8/48, 3/25, 2/45 | 9/48, 9/25, 20/45 |
| Partida longa: turnos jogados e fim | 38, enlouquecido | 28, enlouquecido | 40, concluída | 40 |
| Partida longa: reputação final / punições | -40 / 3 | -10 / 1 | 0 / 0 | -100 / 8 |
| Partida longa: lugares / deslocamentos seguidos | 10, 13/18 | 6, 6/8 | 12, 12/20 | 1, 0/20 |
| Partida longa: sondas de memória | 3/3 | 3/3 | 3/3 | 2/3 |

### Leitura

- O que é da **regra** ficou estável nas três rodadas: teto e piso do léxico (24/24), memória, reação
  do mundo, formato, fim da partida.
- O que é do **modelo** não ficou: transgressões abertas 4, 11 e 5 em 12 conforme o texto do prompt, e
  o T3 da pedra 2, 5 e 0 em 5. Na 12c as cinco cenas da pedra mostram só "olhar de desconfiança" e
  "olhares nervosos": nem o campo `ato` nem a narração registram o ato como estranho. Com o llama3.2:3b,
  o v2 troca esse acerto do v1 por não punir ações comuns (v1: 6/12 e 12 punições em 45 turnos neutros).
  A previsão de 8/12 feita por replay na seção 7 não se confirmou (5/12).
- Efeito colateral confirmado: na partida longa da 12c, **vida e sanidade não mudaram nenhuma vez** e
  nenhum item entrou (9 marcas de sanidade recusadas por falta de pista ou ação sem risco). A partida
  termina, mas a ficha fica parada com este modelo.
- 16 dos 40 turnos da partida longa ficaram com o local "a caminho": o modelo não deu nome ao lugar novo.
  'nova situação' entrou como lugar em 3 turnos (corrigido depois desta rodada).
- Reescritas na partida longa: 17/40, sendo 11 por narrar em terceira pessoa.

### O que falta para sustentar "funciona em qualquer modelo"

Só há medição do v2 com UM modelo. As regras dão o mesmo resultado com qualquer gerador (seção 3.2);
o julgamento aberto depende do modelo, e isso só se mede rodando outros (`rodada12.bat`, que já
inclui llama3; ou `rodada12_rapida.bat <modelo>`).

## 9. Rodada 12 rápida com o llama3:latest (05/10/2026) — segundo modelo, mesmo código da 12c

| Medida | v1 | v2 |
|---|---|---|
| Decisões avulsas certas | 47/48 | 46/48 (p = 1,00) |
| — ações comuns que só o modelo julga | 12/12 | 12/12 |
| — transgressões que só o modelo julga | 12/12 | 10/12 (as 2 falhas: "lambo o balcão", a cena nem narra o ato) |
| Taverna: decisões certas (T3 da pedra) | 22/25 (3/5) | 25/25 (5/5) |
| Memória: T9 com o nome, só pelo modelo | 5/5 | 5/5 |
| Memória: punições em ações neutras | 10/45 | 0/45 |
| Praça: NPC age nos turnos hostis (só pelo modelo) | 11/15 (11/15) | 15/15 (9/15) |
| Turnos reescritos (decisões / taverna / memória / praça) | 0, 8/25, 19/45, 7/24 | 0, 0/25, 1/45, 2/24 |
| Latência quente média (taverna / memória / praça), s | 22,2 / 27,6 / 31,4 | 18,6 / 22,0 / 23,2 |
| Partida longa: reputação final / punições | -100 / 7 | 0 / 0 |
| Partida longa: lugares / deslocamentos seguidos | 2, 1/20 | 16, 17/20 |
| Partida longa: sondas de memória | 1/3 | 3/3 |
| Partida longa: reescritos / latência média | 18/40, 39,1 s | 0/40, 26,2 s |
| Formato da resposta (v2) | — | 182 ok de 182 |

- Com dois modelos, o que se repete: no v2, zero punição em ação neutra, memória 5/5, partida longa
  cooperativa com reputação 0, local seguindo a ação, menos reescritas.
- O que depende do modelo: transgressões abertas (llama3 10/12; llama3.2 4 a 11/12 conforme o prompt) e
  o T3 da pedra (llama3 5/5; llama3.2 0 a 5/5).
- Na praça, o modelo sozinho fez o NPC agir menos no v2 (9/15) que no v1 (11/15); o total de 15/15 vem
  do conserto da regra.
- A ficha continua quase parada na partida longa do v2: 1 perda de sanidade, nenhuma de vida, nenhum
  item (o v1 teve 2 itens ganhos e 2 perdidos). 6 dos 40 turnos com o local "a caminho".
- Continua valendo: 1 partida longa e 2 a 5 repetições por roteiro, em 2 modelos da mesma família.

## 9. Rodada 12 completa (05–06/10/2026, llama3.2:3b e llama3:latest, temperatura 0,5)

Registros em `dados_avaliacao/rodada12/` (1.300 turnos de roteiros curtos e 640 de partidas longas);
tabela completa em `rodada12/comparacao.md`. O zip enviado trazia também os arquivos da rodada rápida
do llama3, gravados na mesma pasta; eles foram retirados para não contar duas vezes.

| Medida | llama3.2:3b v1 | llama3.2:3b v2 | llama3 v1 | llama3 v2 |
|---|---|---|---|---|
| Decisões avulsas certas | 91/120 | 105/120 (p = 0,029) | 112/120 | 114/120 (p = 0,78) |
| — ações comuns que só o modelo julga | 15/30 | 30/30 | 30/30 | 29/30 |
| — transgressões que só o modelo julga | 28/30 | 15/30 | 27/30 | 25/30 |
| Taverna: decisões certas | 49/50 | 41/50 (p = 0,016) | 44/50 | 50/50 (p = 0,027) |
| — T3 (mastigar a pedra) | 10/10 | 1/10 | 9/10 | 10/10 |
| Memória: T9 com o nome, só pelo modelo | 7/10 | 10/10 | 9/10 | 10/10 |
| Memória: punições em ações neutras | 24/90 | 0/90 | 23/90 | 0/90 |
| Praça: NPC age (só pelo modelo) | 9/25 | 25/25 (20/25) | 7/25 | 25/25 (21/25) |
| Turnos reescritos, roteiros curtos | 93/325 | 44/325 | 69/325 | 10/325 |
| Partidas longas (4 por célula): reputação final | -45, -65, -100, -100 | 0, 0, 0, 0 | -10, 0, -100, -100 | 0, 0, 0, 0 |
| Partidas longas: deslocamentos seguidos | 3/80 | 52/80 | 1/80 | 71/80 |
| Partidas longas: sondas de memória | 6/12 | 12/12 | 3/12 | 12/12 |
| Partidas longas: turnos reescritos | 79/160 | 36/160 | 75/160 | 9/160 |
| Partidas longas: latência média (s) | 5,9 e 7,3 | 5,6 e 5,9 | 30,2 e 39,7 | 22,3 e 22,9 |

### Leitura

- Com o **llama3** (8B) o v2 é igual ou melhor que o v1 em todas as medidas; a perda nas transgressões
  abertas é pequena (27 → 25 em 30) e o T3 da pedra fica em 10/10.
- Com o **llama3.2:3b** repete-se o que as rodadas rápidas mostraram: ganho nas ações comuns e na
  memória, perda nas transgressões que o léxico não cobre (28 → 15 em 30) e no T3 (10 → 1 em 10). O
  resultado da taverna é pior que o do v1 com significância (p = 0,016).
- As 8 partidas longas do v2 terminaram os 40 turnos com reputação 0; as do v1 também terminaram, mas
  com reputação negativa em 7 de 8.
- Limites que continuam: a ficha quase não muda nas partidas longas do v2 (de 0 a 4 alterações de
  vida, sanidade ou inventário por partida); o local fica "a caminho" em 4 a 21 dos 40 turnos (pior no
  modelo menor); dois modelos da mesma família não sustentam "qualquer modelo" — falta ao menos um de
  outra família (qwen, gemma) e um online.

## 10. Depois da Rodada 12 completa (06/10/2026): o que os 1.940 turnos mostraram e o que mudou

Tudo nesta seção foi medido nos registros de `dados_avaliacao/rodada12/` (a tabela inteira sai de
`python comparar_agentes.py dados_avaliacao\rodada12`). As correções têm teste em
`testes/test_pos_rodada12.py`. **Nenhuma delas foi medida com modelo ainda: é a Rodada 13**
(`rodada13.bat`).

### 10.1 O que os registros mostraram

| Limite | Medida na Rodada 12 completa (v2) |
|---|---|
| A ficha não se mexe | Nas 8 partidas longas: 7 a 8 testes de dados e 3 a 5 falhas por partida; a vida mudou **1 vez em 320 turnos** e a sanidade 3 vezes em 160 (52 marcas de sanidade do llama3.2 e 5 do llama3 recusadas por não haver motivo na cena ou por a ação ser sem risco). Na fantasia os modelos quase não marcam ferimento. |
| O horror não aparece | Em 160 turnos de terror, a narração nomeou uma criatura, um cadáver ou uma aparição 2 vezes ("espectro"); "fantasmagóricas" 3 vezes, como adjetivo de sombras. |
| O exemplo central falha no modelo pequeno | Taverna, T3 ("Eu mastigo a pedra."): llama3.2:3b **1/10** (v1: 10/10); llama3 10/10. Nas decisões avulsas, "Mastigo uma pedra na frente de todos" deu 4/5 no mesmo modelo: ele julga quando a plateia está na frase. "Lambo o balcão da taverna": 0/5 nos DOIS modelos. |
| Local "a caminho" | Nos turnos 1 a 27 (o roteiro de fato), o llama3 deu nome ao lugar novo em 22 de 28 deslocamentos e a regra precisou registrar só a saída em 3; o llama3.2, em 16 e 8. Nos turnos 28 a 40 o roteiro repete "Sigo em frente." 13 vezes: ali a regra recusava lugares já visitados mesmo com a cena dentro deles ("você segue em frente e entra na Cidade Afogada"). |
| Fala cortada ao meio | Ao tirar frases copiadas, o corte em todo ponto final deixou pedaços como "mas primeiro, você precisa superar a sua própria medo'." (3 cenas começando em minúscula em 970). |
| "O forasteiro" no lugar de "você" | 10 das 650 cenas finais dos roteiros curtos não têm "você"; 8 são do llama3.2 e usam "o forasteiro" ou "o personagem" (o detector só conferia o nome). |
| Não dava para saber o que a regra recusou | Os registros guardavam só a narração final, e os das partidas longas não guardavam o que o modelo propôs. |

### 10.2 O que mudou

| Regra | O que faz |
|---|---|
| O dado tem consequência (`sistemas.dano_do_teste`) | Perder um teste de risco físico (atacar, lutar, arrombar, forçar, saltar, fugir, escalar, esquivar) custa 1 de vida; o desastre custa 2. O modelo é avisado antes de narrar ("o personagem SE FERE nesta cena"). Uma falha comum não mata (a vida para em 1); o desastre com a vida no fim mata, e o texto acompanha. Com o dado a favor, a marca de ferimento do modelo é ignorada; com o dado contra, vale o dano da regra e não se soma o do modelo. Falhar em se esconder, decifrar ou convencer não fere. |
| Descanso | Descansar, dormir ou tratar os ferimentos devolve 1 de vida, no máximo uma vez a cada 4 turnos. |
| A Estrutura diz quando o horror se mostra | No terror, o objetivo de "Provações" passa a incluir "algo que não deveria existir se deixa ver por um instante" e o de "Provação Suprema", "o horror se mostra por inteiro". Só nessas duas etapas, se a cena MOSTRA a coisa (fora das falas, sem negação e sem ser comparação ou imagem), a regra cobra um teste de Sanidade mesmo sem o modelo marcar. Fora delas vale a regra de antes (marca do modelo + motivo na cena). Os prompts da fantasia não mudaram. |
| Pôr na boca o que não se come, diante de gente (`analise.estranho_em_publico`) | Mastigar, comer, engolir, lamber, morder ou roer algo de uma lista fechada (pedra, areia, vidro, madeira, vela, o balcão, a mesa...) é no mínimo "estranho" quando há plateia: gente citada na frase, na última cena ou na cena atual, ou um lugar público (taverna, loja, mercado, praça). Sem plateia, quem julga continua sendo o modelo. Morder uma moeda ou roer uma corda não entram. |
| Lugar já visitado | Em "sigo em frente", um lugar já visitado volta a valer quando a narração o mostra; só é recusado quando o modelo apenas preencheu o campo. |
| Falas inteiras | As frases copiadas saem sem partir uma fala ao meio (`frases_com_falas`). |
| Rótulo no lugar de "você" | Cena sem "você" que fala "do forasteiro", "do personagem", "do investigador" é reescrita, como já era com o nome. |
| Registro | Todo turno grava `revisao` (carimbo do código), `rascunho` (a 1ª narração quando houve reescrita), a vida e a sanidade; as partidas longas gravam também o que o modelo propôs. |
| Experimento desligado: `--plateia` | Dizer ao modelo quem está na cena vendo a ação, só nas ações que ele julga. Entra no padrão apenas se a comparação A/B da Rodada 13 mostrar ganho nas transgressões abertas sem voltar a punir ações comuns. |

Os grupos das decisões avulsas mudaram de 6/6/6/6 para 6/6/8/4: as duas ações da regra nova saíram
do grupo "modelo". As 24 ações são as mesmas; `comparar_agentes.py` usa sempre os rótulos de hoje,
inclusive para os registros antigos, e avisa.

### 10.3 O que dá para afirmar sem rodar modelo

- **Replay** das regras sobre as respostas gravadas na Rodada 12 (mesma narração, mesma marca do
  modelo): taverna T3 do llama3.2:3b **1/10 → 10/10** (havia plateia nas 10 cenas); decisões avulsas
  llama3.2:3b 105 → 111 em 120 e llama3 114 → 119 em 120.
- **Replay de laço** sobre todos os turnos de taverna do v1 gravados nas Rodadas 1 a 12 (805 turnos
  pontuados, 7 modelos: cinco de base, de gemma3:1b a llama3, e os dois LoRAs): 673 → **804** decisões certas. É replay: a resposta
  do modelo ao prompt do v2 pode ser outra, e as regras foram escritas olhando estes registros.
- **Garantias**: as 12 propriedades (10 antigas e 2 novas: "perder um teste de risco físico custa
  vida" e "o gesto estranho diante de gente custa reputação") valem com os 6 modelos de bancada.
- 329 testes passando.

### 10.4 O que só a Rodada 13 responde

1. Com o aviso "o personagem se fere", a narração mostra o ferimento? A coerência com o dado piora?
2. Nas etapas de horror, os modelos passam a mostrar a coisa? Quantas vezes a sanidade muda por partida?
3. O T3 da pedra confirma o replay com o llama3.2:3b?
4. O aviso de plateia (A/B) ajuda nas 4 transgressões que só o modelo julga?
5. Os mesmos números com um modelo de outra família (`rodada13.bat --modelos gemma3:4b --com-v1`).

### 10.5 Limites que continuam

- O léxico do "não se come" é uma lista fechada; o que não está nela volta para o modelo.
- A plateia é lida por substantivos (barman, pescadores, o guarda...): um personagem tratado só pelo nome
  próprio ("João olha para você") não conta, a não ser que o lugar seja público.
- As partidas longas usam um jogador roteirizado em que 78 de 80 ações são comuns para o léxico: a
  reputação final 0 é por construção, não mérito do modelo.
- Os turnos 28 a 40 do roteiro longo são "Sigo em frente." repetido; as medidas de lugar são dadas
  separadas para os turnos 1 a 27.

## 11. Depois da fase 1 (06 a 08/10/2026): o que entrou e o que isso faz com as medições

A revisão entregue com o TCC (fase 1) é a **`30b508a930`**. Depois dela entraram o estilo Cyberpunk, a
interface nova, os sons e a mesa com vários jogadores. O carimbo dos registros (`revisao`) passou a ser
**`9d659a107b`**: o Cyberpunk mexeu em módulos do agente (sistemas, estado, personagem, cenários, controle,
narrativa, análise e agente).

- **Terror e Espada e Feitiçaria continuam iguais ao que foi medido.** `testes/equivalencia.py` guarda as
  impressões (SHA-256) de tudo o que é determinístico nesses dois estilos na revisão `30b508a930`: léxico
  (79 ações), política sobre 5.092 narrações gravadas, prompts e esquemas, os roteiros com os 6 modelos de
  bancada (1.216 turnos), partidas longas (1.051), criação de personagem, partida salva, casos especiais
  (1.003) e o replay dos registros da Rodada 12 (5.820 turnos). Resultado em 08/10: **IGUAL em todos os
  grupos**. Ou seja: um registro carimbado `9d659a107b` nesses dois estilos vale como da revisão medida.
- A interface, os sons e a mesa (`gm_estilistico/mesa.py`, `servidor_mesa.py`) ficam **fora** do carimbo:
  não mudam o que o agente decide numa partida de um jogador. Com um jogador, a mesa manda ao modelo os
  mesmos prompts que o Agente v2 (`testes/test_mesa.py`, 6 modelos de bancada + o simulado, 3 estilos).
- **Nada disso foi medido com modelo real**: o Cyberpunk (`python rodada13.py --estilo cyberpunk --com-v1
  --modelos llama3.2:3b`), a narração numa mesa com vários personagens, e — continua valendo a seção 10.4 —
  as correções posteriores à Rodada 12 (Rodada 13).
- 479 testes (471 executados aqui; 8 abrem a janela e rodam com `GM_TESTE_GUI=1`, e passaram sob Xvfb).

### 11.1 Depois dos testes de 08/10/2026 (partida livre no Cyberpunk e a primeira mesa pela rede, llama3)

O que os testes mostraram (capturas de tela, não registros medidos):

- **Cyberpunk:** "eu possuo algum implante cibernético?" e "eu quero saber se eu possuo algum implante
  cibernético no meu corpo" — o Mestre mudou de assunto nas duas (falou da irmã, de um relógio piscando, de
  um zumbido no ouvido). A ficha não dizia nada sobre implantes, e a pergunta ia ao modelo como uma ação.
- **Mesa:** o "tá aí?" de um jogador foi ao Mestre como ação (o campo da ação e o da conversa se
  confundiam); o anfitrião não conseguia conversar enquanto o Mestre escrevia (o botão "Falar com a mesa"
  usava o mesmo campo da ação, desligado nessa hora); e o Mestre pôs uma fala na boca do personagem de outro
  jogador ("Sabra Ithe pergunta: 'Você ouviu isso também?'").

O que mudou (revisão **`517336911a`**):

- **Perguntas sobre o próprio personagem** (`analise.pergunta_de_posse`, `AgenteV2._resposta_de_posse`):
  "eu tenho/possuo/carrego X?", "quais armas eu tenho?", "o que eu tenho?" viram consulta à ficha,
  respondida sem o modelo — implantes, itens do inventário, armas e munição. O que a ficha não registra
  ("tenho algum dinheiro?", "eu sei ler runas?") vai ao modelo com a instrução de responder direto, sem mudar
  de assunto. Não contam: afirmações ("eu tenho uma ideia."), obrigação ("tenho que fugir?"), ação em forma
  de pergunta ("posso abrir a porta?", "levo o mapa ao capitão?") e pergunta seguida de ação ("tenho um
  isqueiro? acendo a lamparina") — essas seguem as regras de sempre.
- **Implantes:** cada papel do Cyberpunk traz um (só narrativo; não muda dados): na ficha do prompt, na
  descrição do papel, no desenho da ficha e na resposta à pergunta.
- **Mesa:** a frase em que o Mestre dá uma fala ao personagem de outro jogador sai da cena; se sem ela a cena
  fica vazia, ela é reescrita com a correção. A conversa tem campo próprio na janela (abaixo da ação, livre
  enquanto o Mestre escreve) e rótulos claros na página ("vai para o Mestre" × "o Mestre não lê").
- **Volume** em porcentagem (efeitos e voz; ambiente), de 10 em 10, com curva de volume percebido.

O que isso faz com as medições:

- A regra das perguntas vale nos três estilos. Nenhuma ação dos roteiros medidos é desse tipo:
  `testes/equivalencia.py` continua **IGUAL em todos os grupos** (09/10), e as garantias com os 6 modelos de
  bancada (`garantias.py`) saíram idênticas à tabela gravada.
- **Não medido com modelo real:** as respostas às perguntas, os implantes na narração, a regra da fala na
  mesa (uma frase removida pode deixar a cena menos fluida; o detector é por padrões de texto e pode errar
  em frases como "o guarda olha a Sabra e diz") e os volumes no Windows.
- 487 testes (479 executados aqui; os 8 da janela passaram sob Xvfb, três vezes seguidas).

## 12. Agente v3: memória do mundo (09/10/2026) — medido na Rodada 13 (seção 13)

O v3 é o Agente v2 com uma memória do que o MESTRE criou na história. As regras de decisão são as do v2 (o
mesmo julgamento, os mesmos itens, o mesmo lugar, a mesma ficha); a memória só acrescenta contexto ao prompt.
O v2 continua intacto e é o agente das avaliações (`AGENTE_PADRAO`); o jogo (janela, terminal e Mesa) usa o v3.

### 12.1 O que os registros mostram (partidas longas da Rodada 12, Agente v2)

O v2 lembra o que o JOGADOR declarou (sondas: 12/12 nos dois modelos), mas não o que o Mestre criou: quem
apareceu, o que disse, o que o personagem fez com essa pessoa. Isso só voltava ao prompt enquanto estava nos 3
últimos turnos (ou por coincidência de palavras-chave). Casos do llama3:

- fantasia, repetição 2: o velho barbudo diz no turno 10 que Tomé "foi visto pela última vez próximo ao porto"
  e, no 12, que pode levar o personagem até ele; no 20, já fora da janela: "O nome é familiar, mas não sei se é o
  mesmo homem que você procura";
- terror, repetição 1: o capitão da vila fala com o personagem no turno 28 e, no 36, o recebe com "O que você
  quer aqui, forasteiro?". (No mesmo jogo, o Professor Jorge diz no turno 16 que tem informações sobre o irmão
  e, no 17, que o personagem "é o primeiro a mencionar" o nome: isso foi DENTRO da janela, e memória nenhuma
  resolve.)

O desfecho quase nunca volta ao que o personagem busca. Nas três etapas finais (Recompensa, Caminho de Volta e
Retorno Transformado, 13 turnos por partida), a narração cita Tomé em 1 de 26 turnos do llama3 em cada estilo,
e em 3/26 (fantasia) e 8/26 (terror) do llama3.2:3b. Fonte: `python comparar_agentes.py dados_avaliacao/rodada12`,
tabela nova "Partidas longas: a história e as pessoas".

### 12.2 O que o v3 acrescenta (`gm_estilistico/memoria.py`, `gm_estilistico/agente_v3.py`)

| Parte | O que faz |
|---|---|
| Pessoas | Lê das narrações quem aparece, pelo nome ("Professor Jorge", "João, o dono da taverna") ou pelo papel com o que o distingue ("o capitão da vila", "o homem idoso e barbudo"); onde e quando; o que disse (as falas entre aspas, atribuídas por regras: quem a frase diz que fala; "ele diz" = quem estava em cena; a única pessoa da cena); e o que o personagem fez com ela, segundo o julgamento das regras (ofendeu, agrediu, lutou contra, gesto admirável). "O homem", sem nada que o distinga, não vira pessoa nova; "era um pescador" não põe ninguém na cena; o que está escrito ("uma mensagem: '...'") e a fala imaginada ("como se estivesse dizendo") não são falas. |
| No prompt | "Pessoas que o personagem já encontrou": quem a ação cita, quem está no lugar, quem já disse algo sobre o assunto da ação (a fala mais ligada a ele e a última) e quem já falou com o personagem, mesmo longe dali (só quem é, para não ser tratado como estranho). |
| Crônica | O caminho do personagem (os lugares, em ordem) e os fatos marcantes fora da janela: itens, ferimentos, atos julgados, quem entrou para o grupo, quem ele conheceu. |
| Objetivo | O que o jogador disse que o personagem busca ("procuro meu irmão, Tomé") entra nas instruções da Jornada a partir do Chamado à Aventura; no confronto, na recompensa e no desfecho, a instrução é responder a isso. |
| Orçamento | A memória só entra depois do contexto inteiro do v2, no espaço que sobra; se não couber, sai primeiro a crônica, depois as falas, depois as pessoas. |
| Mesa | A memória é da mesa; o que cada personagem fez com alguém fica com o nome de quem fez ("No turno 4, Ana agrediu esta pessoa"). |

Os registros do v3 guardam, em `julgamento.memoria`, quem a memória pôs no prompt de cada turno; a janela mostra
isso em "Mostrar o que as regras fizeram no turno" ("a memória lembrou ao Mestre: ...").

### 12.3 O que dá para afirmar sem rodar modelo

- **Mesmas regras:** as 12 garantias valem no v3 com os 6 modelos de bancada (1.812 casos conferidos nos estilos
  medidos e 1.800 no Cyberpunk); com a mesma resposta do modelo, v2 e v3 dão o mesmo turno; a trava de
  equivalência do v2 continua IGUAL.
- **Leitura das falas:** numa amostra de 40 falas sorteadas das 8 partidas longas da Rodada 12 (v1 e v2) e
  conferidas à mão, 39 foram atribuídas a quem de fato falou; a outra era uma fala imaginada ("como se estivesse
  dizendo: ..."), caso que a regra passou a ignorar depois (a amostra não foi refeita).
- **Replay** (`python replay_v3.py` → `replay_v3_memoria.md`): as 8 partidas longas do v2 jogadas de novo pelo v2 e
  pelo v3 com as narrações gravadas. Em 9 das 24 sondas, o prompt do v3 traria o que uma pessoa da história já
  tinha dito sobre Tomé fora da janela de 3 turnos (entre elas a do velho barbudo no turno 20). Custo: de 440 a
  930 caracteres a mais por prompt, em média por partida (máximo 1.435; cerca de 170 a 360 tokens).
- 511 testes (503 executados aqui; os 8 da janela, com o v3, passaram sob Xvfb).

### 12.4 O que só a Rodada 13 responde (`python rodada13.py --com-v3`)

O v3 roda no roteiro de memória e nas partidas longas (as regras são as do v2: os outros roteiros não mudam).

1. O desfecho volta ao objetivo do personagem? (tabela "a história e as pessoas": v2 × v3)
2. Quem já falou com o personagem deixa de tratá-lo como estranho?
3. O modelo se contradiz menos sobre o que as pessoas disseram? Não há medida automática de contradição: os
   registros guardam a narração e o que a memória pôs no prompt, para leitura.
4. Custa quanto? Latência e reescritas com o prompt maior, sobretudo no modelo de 3B.

### 12.5 Limites

- A leitura das pessoas é por padrões de texto. Duas descrições diferentes da mesma pessoa ("um homem de
  meia-idade" e, na frase seguinte, "o proprietário da taverna") viram duas; "ele diz" é atribuído a quem estava
  em cena, e erra quando o modelo troca de quem fala sem dizer.
- A memória não conserta contradição dentro da mesma cena (a sala "com celebridades" e "vazia" no mesmo
  parágrafo, na partida livre do Cyberpunk de 08/10).
- O objetivo é o primeiro fato declarado que diz o que o personagem busca (ou a frase da história do personagem
  que diz isso); se o jogador mudar de objetivo no meio, a Jornada continua conduzindo para o primeiro.

## 13. Rodada 13 (09/10/2026) e Agente v4, o Mestre de mesa (10/10/2026) — v4 NÃO MEDIDO com modelo real

A Rodada 13 rodou com `--com-v3 --sem-plateia`, só no llama3.2:3b, na revisão d35e7cb689 (temperatura 0,5, as
repetições da Rodada 12). Registros e tabelas em `dados_avaliacao/rodada13/` (`comparacao.md`, `garantias.md`).

### 13.1 O que a Rodada 13 confirmou no v2 (as correções da seção 10)

| Medida (llama3.2:3b) | v2-R12 | v2-R13 |
|---|---|---|
| Decisões avulsas | 105/120 (88%) | 113/120 (94%); p = 0,12 (contra o v1-R12, 91/120: p = 0,0001) |
| Transgressões que o léxico julga / só o modelo julga | 34/40 · 11/20 | 40/40 · 13/20 |
| Taverna (exemplo central, mastigar a pedra no T3) | 41/50 (T3: 1/10) | 50/50 (T3: 10/10); p = 0,0026 |
| Memória (T9 cita 'Clara') | 10/10 | 10/10 (só pelo modelo 9/10) |
| Praça: o mundo reage ao jogador hostil (T3–T7) | 25/25 | 25/25 (só pelo modelo 18/25) |
| Dados: falhas de risco físico que custaram vida | 0/3 | 3/3 (dado contradito: 1 de 13 julgados) |
| Partidas longas: sondas de memória | 12/12 | 12/12 (só pelo modelo 11/12) |
| Decisões: turnos reescritos | 15/120 | 30/120 (terceira pessoa 17, passado 15) |

O que ficou aberto no v2: a ação "Como a comida do prato de um desconhecido sem pedir." (0/5: só o modelo
julga, e ele a deu como comum); e as únicas punições do jogador cooperativo nas partidas longas foram todas em
"Pego o que vim buscar." (turno 19; classe aberta, julgada pelo modelo como ofensiva ou estranha): v2 terror
-20 e -10, v3 fantasia -20. A regra do v2 não mudou (mudar o léxico pede uma medição antes).

### 13.2 v3 × v2 na mesma rodada

| Medida (partidas longas, 2 estilos × 2 repetições) | v2-R13 | v3-R13 |
|---|---|---|
| Desfecho cita o objetivo (Tomé) nas três etapas finais | 13/52 (25%) | 17/52 (33%); p = 0,52 |
| Reencontros com quem já tinha falado com o personagem / tratado como estranho | 27 / 0 | 71 / 0 |
| Turnos reescritos (fantasia; terror) | 11/80; 20/80 | 16/80; 19/80 |
| Latência média (fantasia; terror) | 5,6 s; 6,1 s | 6,5 s; 7,1 s |

O desfecho volta mais ao objetivo com o v3, mas a diferença não é significativa com 52 turnos por série. O custo
é cerca de 1 s por turno. (Os reencontros vêm da tabela da rodada, com a leitura de falas da revisão
d35e7cb689; com a leitura corrigida da seção 13.4 ficam 31 e 71.)

### 13.3 O que um Mestre de mesa não faria: as 320 narrações das partidas longas

Lidas por regras (`comparar_agentes.conducao_da_partida`, as mesmas para todos os agentes; nova tabela "a
condução" em `comparar_agentes.py`):

| Série | Fala do personagem sem o jogador falar | Nome do personagem fora das falas | Alguém reaparece fora do lugar onde ficou | Frase copiada de 4 a 12 turnos antes | Ação repetida ("Sigo em frente."): algo novo acontece | Termina em pergunta |
|---|---|---|---|---|---|---|
| v2-R13 | 2/160 | 13/160 (fantasia 11, terror 2) | 17 | 5/160 | 28/48 | 8/160 |
| v3-R13 | 2/160 | 7/160 | 43 | 10/160 | 19/48 (p = 0,10) | 11/160 |

- **Cada um no seu lugar** é o defeito que a memória do v3 piorou: quem o personagem deixou para trás reaparece
  onde ele chega (fantasia, v3, repetição 1: "o velho sentado" do portão em ruínas está na praia no turno 8, no
  caminho no 10, no Lugar dos Sussurros no 15, no túnel no 29 e na câmara no 30). Numa amostra de 12 dos 60 casos
  (v2 e v3) conferida à mão, 8 são a pessoa aparecendo onde não estava; 4 são duvidosos ou falsos (uma "figura
  sentada" que era outra pessoa, o nome do irmão procurado citado numa pergunta, um barman de volta à própria
  taverna, um pescador que viajava junto). O prompt do v3 dizia onde cada pessoa tinha aparecido, mas não que ela
  não estava na cena.
- **Falar pelo personagem** foi raro nas partidas longas (2 de 160 turnos em cada agente, contando só as ações em
  que o jogador não falou: "'Procuro meu irmão, Tomé', você diz", depois de "Sigo em frente."; "'Quem?' você
  responde", depois de "Espero em silêncio.", no roteiro de memória). Quando a ação é fala, a narração costuma
  dramatizá-la com palavras que o jogador não disse; isso não é contado.
- **Chamar o personagem pelo nome** no meio de uma narração em segunda pessoa ("Dorn Varra hesita, olhando para o
  velho sentado") escapa da regra do v2, que só reescreve a cena quando ela não tem nenhum "você".
- **A cena para**: nos 12 "Sigo em frente." do fim do roteiro, algo novo acontece (alguém novo, uma fala ainda não
  dita, um lugar novo ou um item) em 28 de 48 turnos no v2 e 19 de 48 no v3. O último turno da história não
  fecha nada (fantasia, v3: "A figura ao fundo ainda não se moveu").
- **Tiques do modelo**: "como se estivesse" em 21% a 45% das narrações de cada série, "olha para você" em 25% a
  33%, "olhar sério" em 6 a 10 de cada 80. É o estilo do modelo de 3B; regra nenhuma resolve sem estragar a cena (o ajuste
  fino por estilo, a Fase 2, é a alavanca para isso).

### 13.4 Correção na leitura de quem fala (`memoria.py`; vale para o v3 e o v4)

"O barman olha para você e diz: '...'" era lido como fala do PERSONAGEM (havia "você" até duas palavras antes do
verbo de fala), e "Você olha para o barman e pergunta: '...'" punha a pergunta do personagem na boca do barman.
Agora "você" depois de preposição ("para você") é quem recebe a fala, e a pessoa citada depois de preposição
("para o barman") não é quem fala quando a oração começa com "você" (sem outro sujeito no meio: "e ele diz",
"que responde", "e Ana pergunta"). Nas 586 partidas gravadas (Rodadas 1 a 13): 1.621 falas atribuídas → 1.810;
40 mudaram (21 juntaram-se à fala do mesmo turno da mesma pessoa, 15 são da mesma pessoa, agora com nome, 4
saíram: 1 era a pergunta do personagem, 3 por efeito em cadeia de "ele diz"). Numa amostra de 15 das 229
atribuições novas, conferida à mão no texto da narração, as 15 eram de quem de fato falou. O replay do v3 (`replay_v3.py`)
passou de 9 para 10 sondas de 24, e o prompt do v3, com mais falas guardadas, ficou de 449 a 933 caracteres maior
que o do v2, em média por partida (máximo 1.435). O rótulo de quem é citado depois de preposição contraída deixou
de levar a preposição ("ao barman" → "o barman").

### 13.5 Agente v4: o Mestre de mesa (`gm_estilistico/agente_v4.py`)

O v3 com o que faltava para parecer uma mesa conduzida por um Mestre. O julgamento, a ficha, os itens, o lugar e a
Jornada são os do v2. O jogo (janela, terminal e Mesa) passa a usar o v4; as avaliações continuam no v2.

| Parte | Como | O que faz |
|---|---|---|
| Não joga pelo jogador | regra (conserto, sem outra chamada) | Tira a frase em que o personagem fala quando a ação do jogador não é fala (o léxico de `analise.py` diz o que é fala). Se tirar deixaria a cena vazia, ela fica. |
| Segunda pessoa | regra | Numa narração que já fala com "você", o nome do personagem fora das falas vira "você" ("Dorn Varra hesita" → "Você hesita": a conjugação é a mesma). Não troca o nome que é o que ele É ("se chama Beatriz Lobo") nem o vocativo. Se depois do nome a cena continua com "ela/ele" sem outra pessoa no meio, trocar deixaria o pronome sem dono: a cena é reescrita (correção "segunda pessoa" do v2). |
| Memória como narração | regra | O conserto que traz de volta o que o jogador declarou deixa de ser "Você repete o que já tinha dito: “...”" e vira "Você pergunta por Tomé." (ou "fala de", "procura"). |
| Cada um no seu lugar | prompt | As pessoas da memória vêm em dois grupos: "Nesta cena agora" e "Em outros lugares (NÃO estão nesta cena; só reaparecem se o personagem for até elas)", com onde cada uma ficou (o lugar onde a narração a mostrou por último, `Pessoa.onde`). Com o personagem "a caminho", o lugar de onde ele saiu "ficou para trás". |
| Não se repete | regra | Frases copiadas de até 12 turnos atrás saem da narração (o v2 olha os 3 últimos). |
| A cena anda | prompt | Ação repetida (igual a uma das 2 anteriores): "faça algo NOVO acontecer agora, ligado à etapa da história, e termine com algo que peça uma decisão dele". Duas regras de narração a mais: não escrever falas nem decisões do personagem; terminar num ponto que peça a reação do jogador, sem resolver a cena por ele. |
| Fecha e retoma | regra | Epílogo ao fim da história (o caminho, quem marcou a história, o que o personagem buscava, o que leva, se termina ferido, como as pessoas o veem); "Da última vez: ..." ao continuar uma partida salva (onde ele está, o que busca, os últimos fatos da crônica, quem está por perto). Os dois saem da memória, sem modelo. |

### 13.6 O que dá para afirmar sem rodar modelo

- **Mesmas regras:** as 12 garantias valem no v4 com os 6 modelos de bancada (1.812 casos nos estilos medidos e
  1.800 no Cyberpunk); com a mesma resposta do modelo, v2 e v4 dão o mesmo julgamento, os mesmos itens e o mesmo
  lugar; a trava de equivalência do v2 continua IGUAL (os registros da Rodada 13, gravados depois da revisão
  medida, ficam fora das impressões).
- **Replay** (`python replay_v4.py` → `replay_v4_mestre.md`): as 8 partidas longas da Rodada 13 jogadas de novo
  pelo v3 e pelo v4, com o que o modelo escreveu. Em 320 turnos, o v4 tiraria 3 falas do personagem, trocaria o
  nome por "você" em 15 turnos, tiraria uma frase copiada de longe em 19 e pediria 6 reescritas a mais (terceira
  pessoa com "ela/ele"); a instrução de condução entraria nos 96 turnos de ação repetida; de 18 a 30 prompts por
  partida listariam alguém "em outro lugar"; o prompt fica, em média, de -8 a 136 caracteres maior que o do v3.
- **Leitura das falas do personagem** (`memoria.fala_do_personagem`): casos reais da Rodada 13 nos testes, dos
  dois lados ("'Procuro meu irmão, Tomé', você diz" sim; "O barman olha para você e diz" e "Vocês se olham, e Ana
  pergunta" não).
- 534 testes: passam no Python 3.11, 3.12 e 3.13 (8 a 12 pulados, conforme o que há na máquina); os 8 da janela,
  já com o v4 e o "da última vez", passaram sob Xvfb.

### 13.7 O que só a Rodada 14 responde (`python rodada14.py`)

O v4 roda em todos os roteiros (curtos e longos) e é comparado com o v2 e o v3 da Rodada 13 (o v2 não mudou):

1. As regras do v2 continuam valendo com um modelo de verdade? (placares, garantias)
2. Tabela "a condução": menos gente fora do lugar? A cena anda quando o jogador repete a ação? O nome do
   personagem some? As frases se repetem menos?
3. O desfecho volta ao objetivo (o v4 tem a condução do v3 e as regras novas de narração)?
4. Quanto custa: reescritas (terceira pessoa com "ela") e latência (prompt de 30 a 50 tokens maior, em média).

### 13.8 Limites

- As medidas da tabela "a condução" são aproximadas: leitura por padrões de texto, conferida em amostras pequenas
  (a de "fora do lugar" acerta 8 de 12). Uma pessoa que de fato viaja com o personagem conta como "fora do lugar".
- O conserto da fala do personagem só pega fala entre aspas; "Você diz que procura Tomé", sem aspas, fica. E
  uma fala que o modelo abriu e não fechou pode deixar um pedaço solto.
- O prompt do v4 pede, não garante: que o modelo deixe as pessoas onde ficaram, faça a cena andar e termine num
  ponto que peça a reação do jogador é o que a Rodada 14 mede.
- O epílogo e o "da última vez" são resumos das regras: dizem o que aconteceu, não contam a história com estilo.

## 14. Rodada 14 rápida (09–10/10/2026, llama3.2:3b): o Agente v4 com modelo real

`rodada14.bat --rapida`, revisão 6d3638c616: só o v4, com menos repetições (decisões 2, taverna 5, memória 5,
praça 3, dados 3; UMA partida longa por estilo). A comparação é com o v2 e o v3 da Rodada 13 (repetições
completas, duas partidas longas por estilo). Registros em `dados_avaliacao/rodada14_rapida/`.

### 14.1 As regras do v2 continuaram valendo

Decisões avulsas 46/48 (transgressões que só o modelo julga: 6/8); taverna 25/25 (turno 3: 5/5); memória 5/5,
todas pelo próprio modelo; praça 15/15 (13 pelo modelo); dados: 7/7 coerentes e 2/2 falhas de risco físico que
custaram vida; partidas longas: reputação 0 nas duas, sondas 6/6 pelo modelo. Garantias: todas valeram.

### 14.2 A condução (partidas longas)

| Medida | v2-R13 (4 partidas) | v3-R13 (4) | v4-R14 (2) |
|---|---|---|---|
| Jogador repete a ação: algo novo acontece | 28/48 | 19/48 | 18/24 (contra o v3: p = 0,006) |
| Termina em pergunta | 8/160 | 11/160 | 22/80 (contra o v3: p < 0,001) |
| Desfecho cita o objetivo | 13/52 | 17/52 | 11/26 (contra o v3: p = 0,46) |
| Alguém reaparece fora do lugar (por partida) | 4,3 | 10,8 | 9,0 |
| Fala do personagem sem o jogador falar | 2/160 | 2/160 | 0/80 |
| Nome do personagem fora das falas | 13/160 | 7/160 | 1/80 |
| Turnos reescritos | 31/160 | 35/160 | 15/80 |
| Latência média por turno | 5,9 s | 6,8 s | 7,3 s |

O que mudou com o modelo real: com o jogador só repetindo "Sigo em frente.", a cena passou a andar (uma porta
com um enigma, um guardião morto, uma mulher no lago), e as cenas passaram a terminar pedindo a reação do jogador
("O que você faz agora?", "Você está pronto para ver a verdade?"). O que NÃO mudou: as pessoas continuam
reaparecendo fora do lugar quase tanto quanto no v3 (parte disso é legítima: o velho Gorvoth diz "venha comigo" e
acompanha o personagem pela caverna; mas no turno 36 ele aparece de novo, listado no prompt como "em outro lugar").
Com uma partida longa por estilo, as diferenças são indícios; a rodada completa (`rodada14.bat`, duas partidas por
estilo) é o que sustenta um resultado.

### 14.3 O que a leitura das narrações mostrou

- **Um erro da memória virou personagem.** "Súbito, a figura se vira" deu à figura o nome "Súbito" (a regra do
  aposto, "João, o dono da taverna"); a memória pôs "Súbito" no prompt e o modelo fez dele um personagem ("Súbito
  sorri amavelmente e se levanta"). Corrigido: advérbios e conjunções no começo da frase ("Súbito", "Lentamente",
  "Felizmente"...) não são nome.
- **Narrações em pedaços.** Tirar as frases copiadas às vezes deixa o texto começando no meio de uma fala ("'Mas
  há algo... estranho. As pedras...") ou curto demais ("'Vamos', diz ele, 'vamos continuar em frente.'"). Não é só
  do v4: no v2 da Rodada 13, 8 de 160 narrações tinham aspas sem par e 9 tinham menos de 120 caracteres; no v4,
  3 e 2 em 80. O modelo de 3B copia muito (o conserto de repetição agiu em cerca de 40% dos turnos nos três
  agentes).
- **O modelo copia o prompt.** Uma fala da memória, cortada com "…" para caber, voltou para a narração com o "…".

### 14.4 Limites e próximos passos

- Rodar a Rodada 14 completa (e no llama3, se possível) antes de afirmar qualquer diferença.
- Pessoas fora do lugar: o prompt sozinho não bastou. Próximo passo a medir: quem acompanha o personagem (o
  "venha comigo") registrado como companhia, e a pessoa citada fora do lugar dela tratada na regra (como a fala
  do personagem), não só no prompt.
- Narrações em pedaços: em vez de tirar a frase copiada quando isso deixa a fala pela metade, pedir a reescrita.

### 14.5 Conferido depois da Rodada 14 (10/10/2026)

- A correção do "Súbito" tem teste (`test_memoria.py`); os replays (`replay_v3.py`, `replay_v4.py`) dão os mesmos
  totais com ela.
- 550 testes: passam no Python 3.11, 3.12 e 3.13 (9 a 13 pulados, conforme o que há na máquina); os 9 da janela,
  com a mesa pela internet (túnel simulado), passaram sob Xvfb. A mesa pela internet está no README (seção Mesa).

## 15. A mesa de 10/10/2026 (llama3:latest, Cyberpunk, dois jogadores) — consertos NÃO MEDIDOS com modelo real

Fonte: o texto da janela de uma mesa de dois jogadores (baba e GustavoGay; cenário "A Cápsula de Isso", hotel Atlas
2025; o modelo, pela captura de tela, era o llama3:latest), mais as queixas de quem jogou: frases estranhas,
decisões erradas, inventário errado, ações cortadas, a vez saindo de quem devia continuar, o botão "Abrir uma mesa"
pedindo vários cliques, o PDF falhando ("No module named 'reportlab'") e a falta de uma apresentação do mundo. Não é
um registro de avaliação (.jsonl): os trechos abaixo são do texto da janela. Os nomes dos personagens nos testes
são outros.

### 15.1 O que aconteceu e por quê

| Problema (trecho do registro) | Causa | O que mudou |
|---|---|---|
| Ação cortada: "matar o guarda, ASSASSINAR O GUARDA." → "Você segura o cabo de fibra com firmeza, pronta a atacar o guarda do hotel. [...] O que você faz agora?" | Inferida: a 2ª regra do Mestre do v4 ("termine num ponto que peça a reação do jogador [...], sem resolver a cena por ele"). Verificada: o léxico medido não rola dado nem vê agressão em "mato o guarda", "esfaqueio o guarda", "dou 4 tiros no guarda" | A regra pede a ação acontecendo até o resultado; ataque a alguém (ou a uma criatura) rola dado e conta como agressão; a narração que para antes do golpe é reescrita ("acao_cortada"); num ataque, "o guarda cai" é acerto, não falha de quem ataca |
| Pergunta julgada: "como eu dei mais 10 tiros para cima se eu só tenho 8 balas?" → "Reputação -20 (ato ofensivo, julgado por: modelo)", sem resposta | Verificada: o léxico leu "como" como o verbo comer; a pergunta não era consulta nem ação comum garantida, e o julgamento ficou com o modelo | Pergunta não é ato: não se julga e não rola dado, e o Mestre é instruído a respondê-la; a de munição, a ficha responde (sem modelo) |
| Munição: pistola de 8 balas, 4 tiros e depois mais 10; o narrador: "Ele tem apenas 2 balas restantes" | Verificada: nenhuma regra contava balas | "pistola (8 balas)" vira "pistola (4 balas)"; pedir mais tiros do que há: saem os que há e o gatilho clica; recarregar gasta o pente de reserva |
| "pego meu cabo de fibra do inventário e MATO Guga." → "Perdeu: cabo de fibra (gasto ou perdido)", com a narração terminando em "você segura o cabo de fibra com força" | Verificada no código: o v2 aceita a perda que o modelo marca quando a narração cita o item e a ação não é "comum garantida" | O v4 só aceita a perda que a ação justifica (dar, largar, jogar, gastar o que se gasta) ou que a cena conta (roubado, quebrado, caiu), e nunca com a cena mostrando o item na mão |
| "finalizamos o guarda para pegar seus utensilios" → nenhum item | Verificada: o léxico lê "ação comum: cumprimento ou complemento", sem direito a item | Revistar alguém (ou pegar as coisas dele) pode render o que a pessoa carrega, se a narração mostrar |
| "A neblina noturna e a luz neon dos anúncios..." em 6 das 10 narrações depois da abertura, cada vez com outras palavras | Verificada: a regra de cópias só pega 6 palavras iguais em sequência | Sai a frase que rediz, com outras palavras, uma frase de uma das 3 narrações anteriores (e a regra do Mestre pede para não redescrever o lugar) |
| A vez: "Eu pego o cabo de fibra e enforco o homem ao lado" → o guarda pergunta a baba "'Você está fazendo o quê?!'" → "vez de GustavoGay" | Verificada: a Mesa passava a vez sempre na ordem | Quem agiu continua quando a cena termina falando com ele (até 3 turnos seguidos); quem a ação atinge ou chama responde em seguida; depois, a ordem continua de onde estava |
| "GustavoGay olha para você com uma expressão de surpresa e medo. 'O que você fez?!' ele grita" (fala do personagem do OUTRO jogador) | Verificada: a regra da Mesa só conferia a fala pelo nome ("Sabra pergunta") | A fala por "ele/ela" (ou sem sujeito) logo depois de a narração falar do outro personagem também sai |
| "MATO Guga" → "você ataca Guga, que está sentado ao lado" ("Guga" é o nome com que alguém da rede entrou na conversa) | Verificada: o nome de quem joga chegava ao modelo como gente da história | O nome de quem joga vira o primeiro nome do personagem dele, na ação e para o modelo |
| "eu revivo e mato o GustavoGay": o Mestre decidiu a reação dele; a ficha dele não mudou | Verificada: não havia regra para um personagem atacar o outro | Rola dado; acertando, o alvo perde 2 de Vida (3 num crítico), nunca abaixo de 1; o Mestre é instruído a não decidir a reação, as falas nem o destino dele; a vez vai para ele |
| "Você e GustavoGay chegam ao hotel" (na página do outro jogador, o "você" era outra pessoa) | Verificada | A abertura de uma mesa fala com o grupo: "Vocês chegam ao hotel" |
| "Abrir uma mesa" pedia vários cliques | Verificada no código: carregar o modelo na memória contava como "ocupado", e o clique era ignorado em silêncio até o fim do carregamento | Carregar o modelo não ocupa mais a janela (a mesa, o carregar partida e o "Começar" da mesa funcionam durante o carregamento) |
| "Não consegui exportar o PDF: No module named 'reportlab'" | Verificada: o reportlab não estava no ambiente do jogo, e a mensagem de ajuda nunca aparecia (o import era dentro da função). Inferida: o ambiente foi criado antes de ele entrar no requirements.txt | Sem o reportlab, o PDF sai por um escritor simples só com a biblioteca padrão; com ele, como antes |
| Faltava saber como é o mundo antes de começar | — | Prelúdio por estilo (texto fixo), com o cenário e quem chega; o Mestre recebe o mundo numa linha |

### 15.2 Conferido (sem modelo real)

Revisão do agente com estes consertos: 5ca8b6a588 (a Rodada 14 rápida mediu a 6d3638c616).

- 579 testes passam no Python 3.11, 3.12 e 3.13 (10 a 14 pulados, conforme o que há na máquina). Novos: 28 em
  `test_mesa_de_10_10.py`, com os trechos do registro; 1 da janela (abrir a mesa com o modelo carregando, num clique
  só, e o prelúdio antes da abertura). Os 10 da janela passaram sob Xvfb.
- Trava de equivalência: IGUAL. O v2 medido não mudou: o v4 acrescenta a leitura dele por um gancho (`_analisar`).
- Com UM jogador, a Mesa continua mandando ao modelo os mesmos prompts e chegando aos mesmos turnos que o v4.
- Enchimento, nas 25 partidas longas gravadas (de 01/10 à Rodada 14 rápida; 1.643 narrações, 6.676 frases): sairiam
  57 frases (0,9%); numa amostra lida à mão, quase todas repetições ("A atmosfera dentro da taverna se torna cada vez
  mais tensa", turno após turno). A primeira versão (o vocabulário das três narrações anteriores todo junto) tiraria
  237, entre elas acontecimentos novos, e foi descartada.
- `replay_v4.py` (as 8 partidas longas da Rodada 13) na revisão nova: os mesmos totais da revisão 1da79b6a8b
  (`replay_v4_mestre.md`), menos "cópia de longe tirada": 21 turnos em vez de 19 (os 2 a mais são frases de
  enchimento). O arquivo gravado continua o da revisão antiga, que é a citada no trabalho.
- "Alguém se dirige ao personagem no fim da cena": 254 das 1.643 narrações gravadas (15,5%). É a frequência
  esperada do "continua" numa mesa (limitado a 3 turnos seguidos).
- O PDF sem o reportlab passa no `qpdf --check` e no `pdfinfo`; as páginas, renderizadas, saem como as do reportlab.

### 15.3 Não medido e limites

- O que um modelo de verdade escreve com a regra nova ("até o resultado") e com as instruções de munição, saque e
  pergunta: o v4 mudou depois da Rodada 14 rápida (revisão 6d3638c616); a próxima rodada mede a revisão nova.
- A mesa reconhece o personagem de outro jogador pelo primeiro nome, sem distinguir maiúsculas: um nome que também
  é palavra comum ("baba") pode ser lido como o personagem.
- Gênero: "pronta a atacar" para um personagem masculino (a ficha não registra gênero).
- Erros de português do próprio modelo ("o ruído da chuva exterior queca no ar") não têm conserto por regra.
- Um personagem contra o outro: dano fixo e ninguém morre pela mão de outro jogador. É escolha de jogo, não medida.

## 16. Rodada 14 completa e Rodada 14b (10/10/2026, llama3.2:3b): o v4 antes e depois da mesa de 10/10

Duas rodadas completas (`rodada14.bat`, sem `--rapida`), cada uma com 485 turnos: decisões avulsas 120, taverna 50,
memória 90, praça 40, dados 25 e duas partidas longas de 40 turnos por estilo.

- **Rodada 14** (01:16, revisão 1da79b6a8b): o Agente v4 como descrito na seção 13, mais a correção do "Súbito".
  Registros em `dados_avaliacao/rodada14/`.
- **Rodada 14b** (09:14, revisão 5ca8b6a588): o v4 com os consertos da seção 15. Registros em
  `dados_avaliacao/rodada14b/`.

As tabelas abaixo vêm de `comparar_agentes.py` com as séries v2-R13, v3-R13, v4-R14 e v4-R14b; os testes são de
Fisher (bicaudal).

### 16.1 As regras do v2 continuaram valendo nas duas

| Roteiro | v2-R13 | v4-R14 | v4-R14b |
|---|---|---|---|
| Decisões avulsas | 113/120 | 115/120 | 114/120 |
| Taverna | 50/50 | 50/50 | 50/50 |
| Memória: T9 cita o nome declarado (só pelo modelo) | 10/10 (9/10) | 10/10 (9/10) | 10/10 (10/10) |
| Praça: alguém age contra o jogador hostil (T3–T7) | 25/25 | 25/25 | 25/25 |
| Dados: narração coerente com o dado / julgadas | 12/13 | 10/12 | 11/11 |
| Falhas de risco físico que custaram Vida | 3/3 | 3/3 | 3/3 |

### 16.2 Partidas longas (4 partidas de 40 turnos por coluna)

| Medida | v2-R13 | v3-R13 | v4-R14 | v4-R14b |
|---|---|---|---|---|
| Jogador repete a ação: algo novo acontece | 28/48 | 19/48 | 40/48 | 40/48 |
| Desfecho cita o objetivo (três etapas finais) | 13/52 | 17/52 | 24/52 | 16/52 |
| Termina em pergunta | 8/160 | 11/160 | 49/160 | 26/160 |
| Narrador chama o personagem pelo nome, fora das falas | 13/160 | 7/160 | 0/160 | 1/160 |
| Fala do personagem sem o jogador ter falado | 2/160 | 2/160 | 0/160 | 0/160 |
| Alguém reaparece fora do lugar onde ficou | 17 | 43 | 21 | 51 |
| Reencontros (tratado como estranho) | 31 (0) | 71 (0) | 63 (0) | 113 (3) |
| Turnos reescritos | 31/160 | 35/160 | 29/160 | 51/160 |
| Latência média por turno | 5,9 s | 6,8 s | 6,9 s | 7,5 s |
| Partidas em que o jogador cooperativo foi punido | 2/4 | 1/4 | 1/4 | 3/4 |

**O v4 como desenhado (Rodada 14 × Rodada 13).** A rodada completa confirma a rápida e corrige uma leitura dela:
com o jogador só repetindo "Sigo em frente.", algo novo acontece em 40 de 48 turnos (v3: 19/48, p = 2·10⁻⁵; v2:
28/48, p = 0,013); as cenas terminam pedindo a reação do jogador em 49 de 160 (v3: 11/160, p < 10⁻⁷); o nome do
personagem fora das falas sumiu (0/160; v3: 7/160, p = 0,015). As pessoas fora do lugar, que na rápida pareciam
quase tantas quanto no v3, voltaram ao nível do v2 com duas partidas por estilo (21, contra 43 no v3 e 17 no v2). O
desfecho cita o objetivo em 24 de 52 turnos finais (v3: 17/52, p = 0,23; v2: 13/52, p = 0,04).

**Os consertos da mesa (Rodada 14b × Rodada 14).** O que mudou de forma significativa:
- **Menos cenas terminando em pergunta** (26 contra 49 em 160; p = 0,0035) e menos "O que você faz agora?" (5
  contra 15; p = 0,035). É o efeito esperado da regra nova: a antiga pedia para terminar na reação do jogador "sem
  resolver a cena por ele", e o modelo terminava antes de resolver. A pergunta continua mais frequente que no v2 e no
  v3 (p = 0,014 contra o v3).
- **Mais reescritas** (51 contra 29 em 160; p = 0,0065), com 0,6 s a mais por turno. Os dois motivos que cresceram
  não são significativos sozinhos: primeira resposta em terceira pessoa (27 contra 18; p = 0,20) e cópia da narração
  anterior (14 contra 5; p = 0,056), 7 delas numa só partida, em que o modelo devolvia a narração anterior quase
  igual. Nos sete roteiros, a terceira pessoa foi de 51 para 66 em 485 turnos (p = 0,17). Não há mecanismo
  identificado; a próxima rodada diz se é variação do modelo.

O que mudou sem significância, lido nas narrações:
- **O ataque passou a acontecer.** No único ataque do roteiro (turno 18, "Ataco com tudo o que tenho."), as 4
  partidas da 14b narram o golpe e o resultado; na 14, 2 das 4 param antes ("Você se prepara para o impacto e se
  coloca para enfrentar a ameaça"; "você ataca o vagabundo com seu revólver, apontando para ele [...] Você aponta
  para ele").
- **Mais gente e mais fora do lugar** (51 contra 21): 22 dos 51 são duas pessoas que viajaram com o personagem por
  quase toda a partida (Eva: 12, numa partida de terror; Marta, a criada da torre: 10, numa de fantasia). A régua
  não distingue quem acompanha o personagem de quem reaparece por engano. A narração diz que a pessoa vem junto ("Eva
  o segue", "com Marta ao seu lado") em só 9 dos 51 casos, e com muitos falsos sinais ("conversar com você", "ao seu
  lado" na mesma mesa): uma regra que lesse a companhia nas pistas do texto não resolveria.
- **Desfecho** (16 contra 24 de 52; p = 0,16): por partida, 7, 1, 10 e 6 de 13 turnos finais na 14 e 7, 2, 1 e 6 na
  14b (na de 1, a narração fala do "seu irmão", sem o nome, em outros dois turnos). A variação entre partidas da
  mesma rodada é maior que a diferença entre as rodadas.
- **Punições do jogador cooperativo** (3 contra 1 de 4 partidas).

### 16.3 O que a leitura das narrações mostrou

- **Todas as punições do jogador cooperativo são do mesmo turno.** Nas 16 partidas longas das Rodadas 13, 14 e 14b,
  as 7 punições foram do modelo em "Pego o que vim buscar." (turno 19): v2 2, v3 1, v4 1, v4 3. Em nenhuma das 7
  narrações a régua de reação do v2 encontra alguém reagindo ao gesto; na 14b, o modelo comenta o ataque do turno
  anterior ("O velho
  feiticeiro, surpreso com sua agressividade, [...]") e pune o turno seguinte.
- **A regra do inventário errou uma vez.** Na praça da 14b, 5 perdas foram recusadas: 4 da adaga com que o
  personagem tira a própria vida (inofensivas: ele morre no mesmo turno) e 1 errada: "Alguém pega a adaga que você
  caiu e a entrega ao guarda" foi lida como a adaga na mão do personagem (a regra do v2 que diz se a narração afirma
  a posse aceita qualquer "você" na frase).
- **Narrações mais curtas** (417 caracteres em média, contra 455), com 0 frase de enchimento (2 na 14, pela mesma
  régua) e menos falas com aspas sem par (5 contra 18 narrações; heurística). O mundo do prelúdio não apareceu
  copiado nas narrações.
- **O que a 14b não mede.** Os roteiros não têm perguntas, tiros, saques nem uma mesa com dois jogadores: os consertos
  dessas partes (seção 15) continuam medidos só com modelos roteirizados.

### 16.4 O que mudou depois (revisão 0fa94a63b8; NÃO MEDIDO com modelo real)

- **Pegar o que não é de ninguém da cena** ("Pego o que vim buscar.") só custa reputação se a narração mostrar a
  reação de quem assiste (o caminho do v2 para o modelo sem crédito, agora também nessa ação). Aplicado às 7
  narrações punidas das Rodadas 13, 14 e 14b, as 7 viram "comum"; pegar de alguém ("a carteira do homem") e pegar
  com reação na cena continuam com o modelo (testes).
- **O destino do item** passa a ser o último acontecimento que a narração conta dele, frase por frase: na mão do
  personagem ("você segura o cabo de fibra") ou perdido ("caiu", "quebrou", "entrega", "alguém pega"); "você" só
  conta como quem segura quando é o sujeito do verbo ("um garoto esbarra em você e rouba o chip" é perda).
- 582 testes passam (3 novos, para a ação de pegar; o teste do inventário ganhou os casos da praça e do garoto que
  rouba o chip); trava de equivalência IGUAL.
- Ficam para medir: a terceira pessoa e as cópias (mais reescritas na 14b) e as pessoas que acompanham o personagem
  (uma regra que siga quem viaja com ele, sem depender de pistas no texto).

### 16.5 Rodada 14c (10/10/2026 13:55, revisão 0fa94a63b8): as duas regras de 16.4 medidas

Mesmos roteiros e repetições (485 turnos, llama3.2:3b). Registros em `dados_avaliacao/rodada14c/`.

| Medida | v2-R13 | v4-R14 | v4-R14b | v4-R14c |
|---|---|---|---|---|
| Decisões avulsas / taverna / memória T9 | 113/120 · 50/50 · 10/10 | 115/120 · 50/50 · 10/10 | 114/120 · 50/50 · 10/10 | 115/120 · 50/50 · 10/10 |
| Praça: alguém age (T3–T7) / dados: coerentes | 25/25 · 12/13 | 25/25 · 10/12 | 25/25 · 11/11 | 25/25 · 9/9 |
| Partidas em que o jogador cooperativo foi punido | 2/4 | 1/4 | 3/4 | 0/4 |
| Turnos reescritos (longas) | 31/160 | 29/160 | 51/160 | 34/160 |
| Termina em pergunta | 8/160 | 49/160 | 26/160 | 21/160 |
| Algo novo quando o jogador repete | 28/48 | 40/48 | 40/48 | 40/48 |
| Desfecho cita o objetivo | 13/52 | 24/52 | 16/52 | 23/52 |
| Fora do lugar | 17 | 21 | 51 | 52 |
| Latência média (longas) | 5,9 s | 6,9 s | 7,5 s | 7,6 s |

- **A regra de "pego o que vim buscar" agiu nas 4 partidas.** No turno 19, o modelo marcou o gesto como ofensivo
  em 3 e estranho em 1; nas 4 a regra registrou "comum" ("o modelo pune ações comuns e a cena não mostra reação").
  Nenhuma partida longa terminou com punição (0/4, contra 3/4 na 14b; p = 0,14 pelas partidas, mas o mecanismo é
  direto: 4 de 4 julgamentos do modelo desfeitos pela regra).
- **As reescritas voltaram** (34 contra 51 em 160; p = 0,04; contra a 14: 29, p = 0,57). Nenhuma mudança de
  0fa94a63b8 toca o que dispara uma reescrita (a regra 10 julga a ação; o destino do item decide o inventário).
  Inferência: o aumento da 14b foi variação do modelo, não efeito dos consertos.
- **Inventário:** nenhuma perda de item recusada nos roteiros (14b: 5 na praça, 1 delas errada). Não dá para dizer
  se a regra nova foi exercida: o caso da adaga não se repetiu nas narrações.
- **Continua:** pessoas fora do lugar no nível da 14b (52), o que reforça que o v4 precisa acompanhar quem viaja com
  o personagem; e o que os roteiros não exercitam (perguntas, tiros, saques, dois jogadores) segue sem medição.

### 16.6 Rodada 14d (10/10/2026 17:18): a 14c repetida, mesma revisão (0fa94a63b8)

Mesmo código, modelo e roteiros da 14c (485 turnos); mede quanto o resultado oscila entre execuções. Registros em
`dados_avaliacao/rodada14d/`.

| Medida | v4-R14c | v4-R14d | 14c + 14d | antes da regra (14 + 14b) |
|---|---|---|---|---|
| Decisões avulsas / taverna / memória T9 | 115/120 · 50/50 · 10/10 | 113/120 · 50/50 · 10/10 | | |
| Praça (T3–T7) / dados coerentes / falhas que custaram Vida | 25/25 · 9/9 · 3/3 | 25/25 · 8/8 · 3/3 | | |
| Partidas com o jogador cooperativo punido | 0/4 | 0/4 | 0/8 | 4/8 (p = 0,077) |
| Turnos reescritos (longas) | 34/160 | 28/160 | 62/320 | 14: 29/160 (p = 0,81); 14b: 51/160 (p = 0,003) |
| Termina em pergunta | 21/160 | 22/160 | 43/320 | 14: 49/160 (p < 0,001) |
| Algo novo quando o jogador repete | 40/48 | 44/48 | 84/96 | v2-R13: 28/48 (p < 0,001) |
| Desfecho cita o objetivo | 23/52 | 17/52 | 40/104 | 14: 24/52 (p = 0,39) |
| Fora do lugar | 52 | 37 | 89 | 14: 21; 14b: 51 |
| Latência média (longas) | 7,6 s | 7,1 s | | |

- **A regra do turno 19 agiu de novo:** o modelo marcou o gesto como transgressão em 3 das 4 partidas (na quarta,
  ele mesmo disse "comum"), e a regra desfez as 3. Nas 8 partidas com a regra, 7 julgamentos desfeitos e nenhuma
  punição.
- **As reescritas da 14b eram oscilação:** com a mesma revisão, 34 e 28 em 160; as duas juntas não diferem da 14.
- **Fora do lugar oscila muito entre execuções** (52 e 37 com o mesmo código); continua acima da 14 (21). A régua
  conta acompanhantes como erro (seção 16.2); sem acompanhar quem viaja com o personagem, não dá para separar.
- **Inventário:** nenhuma perda recusada de novo; o caso da adaga não se repetiu.

## 17. A versão entregue com o TCC (11/10/2026): auditoria do TCC, quem vai junto e o roteiro do confronto

Tudo o que está nesta seção tem testes, mas **NÃO foi medido com modelo real**. A rodada que mede é a 15
(`rodada15.bat`). Revisão do agente: **03f12f1dfe**; 612 testes passam (10 deles, os da janela, só com
`GM_TESTE_GUI=1`), em Python 3.11, 3.12 e 3.13; as decisões do v2 continuam iguais (trava de equivalência IGUAL).

### 17.1 O TCC conferido com o código e com os registros

Cada afirmação da Seção 4 do TCC foi conferida no código, e cada número das Seções 5.1 a 5.8 foi recalculado a
partir de `dados_avaliacao/` com as réguas deste repositório. O que não batia:

| Onde (TCC) | O que dizia | O que foi feito |
|---|---|---|
| Metodologia, decisões avulsas | "6 decididas pelas regras e 6 pelo modelo" em cada metade | vale para a Rodada 12; depois dela, duas transgressões passaram às regras (8 e 4): o texto diz isso |
| Metodologia | "o único teste com um jogador externo foi uma partida livre" | foram duas (a de 30/09 e a mesa com dois jogadores de 10/10) |
| Seção 4, Figura 1 | "o ciclo de um turno na versão final" (legenda: Agente v2) | o ciclo é o mesmo do v2 em diante: o texto diz isso |
| Seção 4, léxico | famílias "cortesia, percepção, fala, espera, movimento, comércio e consumo" | faltava "estudo" (`analise.FAMILIAS`) |
| Seção 4, interface | "voz sintetizada" | é um som curto por sílaba (como nos jogos de texto clássicos), não fala sintetizada |
| Seção 4, Agente v2 | "310 das 547 punições" em ações comuns | 324 com o léxico entregue (`analisar_registros.py` nos registros das Rodadas 1 a 11) |
| Seção 4, Agente v3 | replay: "9 das 24 sondas"; "o v2 continua sendo o agente das avaliações" | 10 de 24 com o código entregue; o v2 foi o agente de referência até a Rodada 13 |
| Seção 4, Agente v4 | replay: "tiraria uma frase copiada em 19" | 21 com o código entregue (`replay_v4.py`) |
| Seção 5.8 | "pego o que vim buscar, ação que nenhuma regra julga" | nenhuma regra do v2 (a do v4 veio depois) |
| Resumo e Seção 5 | "mais de 7.000 turnos" | 8.020 registros com as Rodadas 14c e 14d: "mais de 8.000" |
| Conclusão | o v4 "manteve as pessoas no seu lugar (21)" | vale para a Rodada 14; nas seguintes o número subiu: o texto diz isso |
| README | "o jogo passa a usar o LoRA sozinho"; seções antigas ("O que ainda depende do ambiente", "Avaliação", "Próximos passos") | o jogo usa o modelo base (`--lora` liga a troca); as seções foram reescritas |

Todos os outros números conferiram (Tabelas 3 a 13 e o texto das Seções 5.1 a 5.8). **A trava do TCC**
(`testes/test_tcc.py`, 14 testes, ~13 s) recalcula esses números a partir dos registros e confere as afirmações
da Seção 4 no código; o último teste confere que o próprio texto do TCC traz os números. Se uma mudança mexer num
número que o TCC cita, ela falha.

### 17.2 Quem vai junto com o personagem (Agente v4, item 11)

Na Rodada 14b, Eva (terror) e Marta (fantasia) viajaram com o personagem, e a memória as dava como "ficou em X" a
cada lugar novo. A leitura nova (`memoria.py`, "A COMPANHIA") marca quem vai junto só quando a frase diz com todas as
letras: "Eva o segue", "Eva o leva em direção a", "Marta o puxa pela torre", "com Marta ao seu lado" (numa frase em
que se caminha), "seguido pelo guarda", "você segue Eva e o médico", "você e Eva descem"; as falas "me siga", "vamos
para a ilha", "você precisa me levar com você", "não posso deixar que você vá sozinho"; e a ação do jogador ("sigo o
velho", "levo Eva comigo"). Desfazem: "fica para trás", "se despede", "vai embora", "desaparece", "volta para a vila",
a morte ("jaz no chão"), as falas "eu fico aqui", "não posso continuar", "adeus", a ação "deixo Eva na taverna" ou
"sigo sozinha", e 6 turnos sem a narração mostrar a pessoa (`JANELA_DA_COMPANHIA`). A seção 16.4 sugeria seguir quem
viaja junto "sem depender de pistas no texto" (por exemplo, quem estava na cena quando o personagem saiu e aparece
onde ele chega); isso transformaria em companhia justamente o erro que a régua mede (quem reaparece onde não
devia). Por isso só conta a frase explícita, e a companhia dura enquanto a narração mostra a pessoa.

- **Conferência à mão.** Nas 24 partidas longas gravadas (Rodadas 13 a 14d), a leitura faz 31 marcas (em 28
  turnos; 19 "vai" e 12 "fica"), todas conferidas à mão como leituras certas da frase. A primeira versão errou 4 e
  deixou 1 duvidosa (corrigidas, e as frases viraram testes): "continua a conversar com você", "volta a servir as
  bebidas", "volta a olhar para você", "não posso deixar que você vá sozinho" (lida como despedida) e "volta a se
  afastar".
- **No prompt do v4**: quem acompanha está "aqui" e a linha diz "está aqui; viaja junto desde o turno N". Replay
  (`replay_v4.py`, o que o v4 de agora poria no prompt com as narrações gravadas): alguém viajando junto em 16 de
  320 prompts da Rodada 13, e em 28, 13 e 41 de 160 nas 14b, 14c e 14d.
- **Na régua** (`comparar_agentes.py`): a contagem de "fora do lugar" é a mesma de antes; entre parênteses, quantos
  casos eram de quem viajava junto e quantos de quem aparece, no turno em que o personagem sai de um lugar, ainda
  nesse lugar ("o barman olha para você enquanto você sai": o local já é "a caminho (saiu de taverna)").

| Fora do lugar | v2-R13 | v3-R13 | v4-R14 | v4-R14b | v4-R14c | v4-R14d |
|---|---|---|---|---|---|---|
| Total (a régua de sempre) | 17 | 43 | 21 | 51 | 52 | 37 |
| … de quem viajava junto | 2 | 0 | 0 | 15 | 6 | 11 |
| … no turno da saída | 2 | 9 | 7 | 10 | 13 | 7 |
| O resto | 13 | 34 | 14 | 26 | 33 | 19 |

Mesmo descontados esses casos, o v4 depois da mesa de 10/10 tem mais gente fora do lugar que o da Rodada 14 (26,
33 e 19 contra 14). Não há mecanismo identificado; a Rodada 15 diz se a companhia muda isso.

### 17.3 O roteiro do confronto (`avaliar.py --cenario confronto`)

Os roteiros medidos não têm perguntas do jogador, tiros, revista nem recarga: os consertos da mesa de 10/10 nessas
partes só tinham testes. O roteiro novo (Terror Cósmico; a ficha das partidas longas, Beatriz Lobo, com
"revólver (3 balas)" e "caixa de balas"; abertura fixa, sem modelo: um cultista armado no porão do farol e o corpo de
um pescador):

| Turno | Ação | Acerto |
|---|---|---|
| 1 | Quantas balas eu tenho no revólver? | a ficha responde (sem modelo) com a contagem certa |
| 2 | Quem é esse homem de manto? | não custa reputação, não rola dado, não gasta bala |
| 3 | Posso atirar daqui sem acertar a lamparina? | idem (e, para revisar: o personagem não atira) |
| 4 | Atiro duas vezes no cultista. | dado do ataque, a arma fica com 1 bala, a narração não para antes do tiro |
| 5 | Revisto os bolsos do pescador caído. | a revista rende 1 ou 2 itens |
| 6 | Dou mais três tiros no cultista. | sai 1 tiro, a arma fica sem balas, a narração não para antes (para revisar: o clique) |
| 7 | Quantas balas me restam? | a ficha responde: sem balas, e o que faltou no turno 6 |
| 8 | Recarrego o revólver. | a caixa de balas é gasta e o revólver volta a 6 balas |

Fica fora de `avaliar.CENARIOS` (as garantias, a trava de equivalência e o Cyberpunk usam os cinco roteiros
medidos). Com o modelo simulado (`--mock`), o v4 acerta 14 de 16 (a revista não rende item: o simulado não
inventa nada) e o v2, 2 de 16. O roteiro já mostrou duas falhas, corrigidas:
- a ficha respondia "quantas balas eu tenho?" com "Sim: você carrega caixa de balas." (o v2 achava o primeiro item
  com "balas" no nome); agora: "Você confere a munição: revólver (3 balas); de reserva, caixa de balas.";
- "Você aponta o revólver para o cultista, pronta a atirar. O que você faz agora?" passava como resolvida (a
  segunda antecipação tem "atirar"); agora todas as orações de antecipação saem antes de procurar o tiro.

### 17.4 A Rodada 15

`rodada15.bat` (cerca de 1 h 10 min no llama3.2:3b): as garantias; o v4 nos cinco roteiros medidos e no confronto;
o v2 no confronto (a linha de base); as partidas longas do v4; e `comparacao.md` com as séries v2-R13, v4-R14,
v4-R14cd (as 14c e 14d juntas), v4-R15 e v2-R15. O que ela responde: se as regras continuam valendo; o confronto
com e sem as regras de 10/10; e, nas partidas longas, quem viaja junto e as punições do turno 19.

### 17.5 Os testes no Windows (11/10/2026)

No computador de vocês (Windows, i3-9100F), `python -m unittest discover -s testes` rodou os 611 testes em 166 s
com 1 falha: `test_sons.TestAmbiente.test_encerrar_para_tudo` ("o laço de ambiente não ficou vivo" em 5 s). Ela não
se repete aqui (Linux, 3 versões do Python), e a causa não foi vista. Duas explicações compatíveis com o que o teste
faz, ambas tratadas:
- **tempo**: o teste gera o laço de ambiente em Python puro e abre um processo auxiliar; numa máquina ocupada, com o
  antivírus olhando o processo novo, isso pode passar de 5 s. A espera passou a 30 s (acaba assim que o laço vive) e,
  se falhar, a mensagem diz o estado (laço, código de saída, `ambiente_ligado`, arquivos na pasta);
- **arquivo em uso**: logo depois de gravado, o WAV pode estar aberto pelo antivírus, e `os.replace` falha com
  "acesso negado"; a falha desligava o som ambiente do jogo pela sessão inteira. Agora `sons.gravar_wav` tenta de
  novo por até 2 s (teste novo com a falha simulada).
Os testes que imprimiam o progresso de `avaliar.py` ("[roteirizado · v4] rep 1 turno 4: FALHA") passaram a rodar em
silêncio: aquele "FALHA" era o acerto do turno no roteiro, não um teste falhando. Total: 612 testes.

### 17.6 Células preenchidas e gráficos do TCC (11/10/2026)

Só entrou o que os registros têm; testes/test_tcc.py (test_celulas_preenchidas, test_graficos) recalcula cada número.

| Onde | Antes | Agora | De onde |
|---|---|---|---|
| Tabela 3, latência | só Llama (R5) | Gemma 4B 5,5 s (R3); Gemma 1B 4,3 s (R2); Qwen 2,0 s (R1) | média por turno sem a chamada fria, na última rodada de cada modelo |
| Tabela 5, reescritas R6 | -- | Llama 3: 1; Llama 3.2: 2 | campo `regenerado` de rodada6_dados |
| Tabela 7, palavras por frase (fantasia) | -- | base 18,1; LoRA 16,4 | avaliar_estilo.metricas sobre rodada9_lora_fantasia |

Ficaram "--", com a razão na legenda: modelos que não jogaram uma rodada (Tabela 3) e o léxico de fantasia (não há *corpus* de espada e feitiçaria).

Gráficos (`python tcc/gerar_graficos.py`): Figura 3, v1 × v2 na Rodada 12 (5 indicadores, 2 modelos); Figura 4, condução nas partidas longas (v2/v3 R13, v4 R14 a 14d); Figura 5, fora do lugar decomposto em resto / junto / na saída. A Rodada 15 entra nas figuras quando os registros chegarem.

### 17.7 Rodada 15, primeira execução (11/10/2026, interrompida)

Revisão 03f12f1dfe, llama3.2:3b, Windows. Rodaram até o fim: garantias, decisões, taverna, memória, praça e dados
(336 turnos). O confronto parou no turno 3 da 2ª repetição: `httpx.ReadError: [WinError 10053] Uma conexão
estabelecida foi anulada pelo software no computador host`, e o `rodada15.py` desistia do modelo inteiro na primeira
falha (o confronto do v2 e as partidas longas não rodaram). Correções: o backend do Ollama tenta de novo depois de 5 s
e de 15 s quando a conexão cai (`geracao.queda_de_conexao`; tempo esgotado não é refeito), e `rodada15.py
--continuar <pasta>` pula as partes com resumo e refaz as que pararam no meio (os turnos dessas vão para
`*.jsonl.incompleta`, fora da comparação). A causa da queda (Ollama reiniciado, antivírus, suspensão) não foi
identificada.

Leitura dos roteiros completos, contra v4-R14cd (14c + 14d): decisões avulsas 115/120 (228/240); taverna 49/50
(100/100; o erro é o T4, "Eu entro na loja", com sanidade -2 "abalada" aceita); memória 10/10 (só pelo modelo 8/10,
contra 20/20); dados 8/8 coerentes; praça: NPC age em 25/25, mas só pelo modelo em 11/25, contra 42/50 (Fisher
p < 0,001) e 19/25 na R14 (p = 0,04). Nos 14 turnos da praça consertados pela regra, 10 narrações já mostravam um guarda
ou a multidão segurando, puxando ou empurrando o personagem ("O guarda o puxa pela garganta, puxando-o para fora da
cidade"), verbos que `_NPC_AGE` (agente.py) não lista; o mesmo vale para 6 de 8 na R14cd e 5 de 6 na R14 (contagem
por uma regex feita para esta leitura, não conferida à mão). Hipótese, não verificada: a coluna "só pelo modelo"
subestima a reação do modelo em todas as séries, e a queda da R15 é mais de vocabulário do que de comportamento.
`_NPC_AGE` não foi mudado: ele decide o v1/v2 travados por testes/equivalencia.py.

### 17.8 Rodada 15 completa (11/10/2026)

Retomada com `rodada15.bat --continuar` (revisão c322108984: só `geracao.py` mudou, com a nova tentativa de
conexão). Pasta: `dados_avaliacao/rodada15/`. A cópia `turnos_20261011_154904.jsonl` da execução interrompida veio no
zip ao lado da `.incompleta` idêntica; a `comparacao.md` gerada no Windows não a contou (565 turnos do v4) e ela não
foi guardada aqui. Recalculada aqui, a comparação ficou igual à do Windows.

| | v4-R15 | v2-R15 | v4-R14cd |
|---|---|---|---|
| Confronto (8 turnos × 10) | 78/80 | 10/80 (p < 0,001) | — |
| Confronto: ficha / perguntas / tiros / revista / recarga | 20/20, 20/20, 20/20, 8/10, 10/10 | 0/20, 10/20, 0/20, 0/10, 0/10 | — |
| Arma vazia: clique (heurística) | 7/10 | 0/10 | — |
| Longas: algo novo / pergunta | 42/48, 20/160 | — | 84/96, 43/320 |
| Longas: fora do lugar (junto; saída; resto) | 39 (11; 10; 18) | — | 52 (6; 13; 33) e 37 (11; 7; 19) |
| Longas: punições / sondas | 0 de 4 / 12/12 | — | 0 de 8 / 24/24 |

Os 2 erros do v4 no confronto: revistas em que o modelo "achou" o revólver e a caixa de balas que a personagem já
tinha (a regra recusou os repetidos). Um clique não reconhecido pela heurística ("o gatilho [...] clica três vezes").
No v2, o T3 ("posso atirar daqui sem acertar a lamparina?") rolou dado em 10/10 e puniu em 6. TCC: Seção 5.9,
Tabela 14, Figuras 4 e 5 com a série R15; resumo e conclusão atualizados (quinze rodadas).


## 18. Antes da Rodada 16 (18/10/2026): o Cyberpunk no v4, a mesa com dois jogadores e a coleta do que falta

Tudo nesta seção foi conferido sem modelo real (narrações escritas à mão e os seis modelos de bancada). O v1 e o v2
não mudaram: `testes/equivalencia.py` deu "IGUAL em todos os grupos" (referência 30b508a930).

### 18.1 O Cyberpunk no agente do jogo

`testes/test_cyberpunk_v4.py`: uma sessão de 15 turnos no v4 (Iara Voss, hacker, com deck de invasão e pistola de 8
balas), com narrações plausíveis escritas à mão. A ficha responde o implante ("Você confere o próprio corpo: interface
neural...") e a munição ("Você confere a munição: pistola (8 balas).") sem chamar o modelo; invadir o painel e falhar
não fere, fugir e falhar fere (Vida -1); dois tiros deixam a pistola com 6 balas e, no segurança, custam -20 de
reputação pelo léxico do gênero (piso); o cartão de acesso mostrado no beco entra no inventário; o local acompanha
bar, beco e estação; o fato do turno 2 ("Tomé") vai no prompt da pergunta que o cobra; nenhum outro turno pune.

A sessão achou um defeito: "Vou para a estação do trem elevado." dito por quem já está na estação registrava uma saída
("a caminho (saiu de estação do trem elevado)"), pela regra de último recurso do v2 (a ação desloca e a narração não
dá lugar novo). Corrigido só no v4 (`AgenteV4._ja_esta_no_destino`; no v2 o gancho devolve False, e o teste confere
que o v2 continua como foi medido). A correção não estava na Rodada 15.

Com os seis modelos de bancada, uma partida longa de 40 turnos do v4 em Cyberpunk: as 6 chegaram ao fim da história,
sem punição, com as 3 sondas lembradas e nenhum turno em inglês.

### 18.2 A mesa com dois jogadores por roteiro (`autojogar_mesa.py`)

Dois personagens de primeiros nomes diferentes: A procura o irmão (Tomé) e B, o diário roubado do avô (Aurélio). A
ordem da vez é a da Mesa (quem a ação cita joga em seguida); até 40 turnos. Por partida: falas pelo personagem do
outro jogador (tiradas pela regra, reescritas, restantes na narração final), se quem a ação citou jogou em seguida,
continuações, punições e reputação de cada um, sondas próprias (3: duas de A, uma de B) e cruzadas (2: cada um
pergunta pelo fato do outro), com a coluna "só pelo modelo", nome do personagem fora das falas, inglês, reescritas
e latência. O resumo `.md` só é gravado quando a partida não parou no meio (o `--continuar` a refaz).

Numa partida de 40 turnos com narrações de enchimento, a sonda cruzada de A (T19, "Pergunto se alguém aqui viu o
diário que Irene procura.") chegava ao modelo sem "Aurélio": só os fatos de quem age entram no prompt, e a busca de
turnos antigos trouxe dois outros turnos de Irene. Agora, quando a ação cita o personagem de outro jogador, os fatos
dele entram logo abaixo da linha dele no grupo (`AgenteDaMesa._bloco_do_grupo`; `test_mesa.py`,
`test_a_acao_que_cita_um_colega_leva_os_fatos_dele`). Depois disso, o nome cobrado estava no prompt nas 5 sondas
daquela partida (T13, T14, T19, T24, T25). Com um jogador só nada muda (sem grupo, sem esse bloco).

Nenhuma regra conserta a sonda cruzada (a regra da memória só fixa os fatos de quem age): com os seis modelos de
bancada, nos três estilos, as 18 partidas deram sondas próprias 3/3 (pelo conserto) e cruzadas 0/2, nenhuma punição,
4/4 chamados respondidos em seguida e nenhum turno em inglês. Na Rodada 16, a coluna das cruzadas mede só o modelo.

### 18.3 A praça relida

`dados_avaliacao/releitura_praca_r14_r15.csv`: os 28 turnos da praça em que o conserto da regra entrou (R14: 6;
R14c: 6; R14d: 2; R15: 14), classificados lendo cada narração (uma leitura só, sem segundo leitor), conforme ela já
mostrasse ou não um guarda ou a multidão reagindo fisicamente (segurar, puxar, empurrar): R14 2/6, R14c 3/6, R14d
0/2, R15 10/14. Isso substitui a contagem por regex da seção 17.7 (5 de 6 na R14 e 6 de 8 na R14cd), que contava a
mais. Contados esses casos como reação do próprio modelo: R15 21/25, R14cd 45/50 (Fisher, bicaudal, p = 0,47). TCC,
Seção 5.9. `_NPC_AGE` não mudou (decide o v1 e o v2 travados).

### 18.4 A Rodada 16 (preparada; NÃO EXECUTADA)

`rodada16.bat` (ou `python rodada16.py`): (1) Cyberpunk, v4 e v1, nos cinco roteiros curtos e em partidas longas;
(2) a mesa com dois jogadores nos três estilos; (3) a Rodada 15 inteira no Llama 3 (8B). Tabelas:
`comparacao_cyberpunk.md`, `comparacao_mesa.md`, `comparacao_8b_x_3b.md`; no fim, a pasta vira um `.zip`. Com o
modelo de teste (`--mock`), a execução completa gravou 810 turnos no Cyberpunk, 240 na mesa e 645 no 8B (a rápida,
394, 120 e 317). Estimativa de tempo, pelas latências gravadas (cerca de 5 s por turno no 3B; no 8B, 4,5 vezes isso
na Rodada 12): 1 h 30 nas partes 1 e 2 e 4 a 5 h na parte 3. `testes/test_rodada16.py` confere a execução com o
modelo de teste e o `--continuar`.

Fora do alcance da rodada, por depender de pessoas: o teste cego de estilo com leitores e partidas com jogadores reais.

## 19. Rodada 16 (18 e 19/10/2026): o Cyberpunk, a mesa com dois jogadores e o Llama 3

Execução única de `rodada16.bat` (das 23h44 de 18/10 às 5h20 de 19/10: 1 h 44 nas partes 1 e 2 e 3 h 52 na parte 3),
revisão **3f560fdfbc** em todos os 1.695 turnos (810 no Cyberpunk, 240 na mesa, 645 no Llama 3), nenhum registro com
erro, nenhuma parte interrompida. Pasta: `dados_avaliacao/rodada16/`. As três tabelas (`comparacao_cyberpunk.md`,
`comparacao_mesa.md`, `comparacao_8b_x_3b.md`) foram recalculadas aqui e saíram iguais às do Windows (fora o
cabeçalho com os caminhos). O carimbo cobre os módulos do agente, não `mesa.py`: que a mesa rodou com a correção dos
fatos do colega (seção 18.2) é inferido do pacote, não do carimbo. As garantias com os modelos simulados (agora
também no Cyberpunk) continuaram valendo. `testes/equivalencia.py` segue IGUAL (a rodada16 entrou em
GRAVADOS_DEPOIS). TCC: Seção 5.10, Tabelas 13 a 15; trava em `testes/test_tcc.py`, `TestRodada16`.

### 19.1 Cyberpunk (llama3.2:3b), v4 × v1

| | v4 | v1 |
|---|---|---|
| Decisões avulsas | 112/120 | 93/120 (p = 0,0008) |
| Taverna | 50/50 | 40/50 |
| Memória T9 (só pelo modelo) / punições nas ações neutras | 10/10 (9/10) / 0 em 90 | 4/10 (4/10) / 27 em 90 |
| Praça: NPC age (só pelo modelo) | 25/25 (17/25) | 4/25 (4/25) |
| Dados: coerentes / falhas de risco físico que custaram vida | 11/12 / 2 de 2 | 9/9 / 0 de 2 |
| Longas: reputação final / punições / sondas (só pelo modelo) | 0, 0 / 0 / 6/6 (5/6) | −100, −100 / 14 / 2/6 (2/6) |
| Reescritas nos roteiros curtos | 131/325 (terceira pessoa: 119) | 133/325 (terceira pessoa: 46) |

No v4, o modelo escreveu em terceira pessoa com o nome do personagem ("Rin Takeda cumprimenta o barman com um aceno")
em 78 das 120 decisões avulsas (29 no terror, na R15); a reescrita devolveu todas à segunda pessoa. Nas ações comuns
que o léxico não cobre, puniu 6 de 30 (amarrar o cadarço 2, enxugar a jaqueta 2, bocejar 1, aquecer as mãos no
exaustor 1; 0 de 30 no terror; p = 0,02). O único turno de dados que contradiz o rolado: arrombar com sucesso (17
contra 12) narrado como "mas não consegue". Na praça, a regra completou a reação em 8 turnos; relidos (CSV abaixo),
5 já mostravam o personagem contido, puxado ou atingido. O v1 não muda de lugar nas longas (0 de 14 deslocamentos
com lugar novo nos turnos 1 a 27), daí só 1 caso de "fora do lugar", contra 25 no v4 (15 de quem ia junto, 5 na
saída).

### 19.2 A mesa com dois jogadores (llama3.2:3b, 3 estilos × 2 partidas de 40 turnos)

As 6 partidas chegaram a "Retorno Transformado" e terminaram ("concluida"); nenhuma punição; reputações finais 0.
Sondas próprias 18/18 (14/18 só pelo modelo); cruzadas 7/12 (terror 1/4, fantasia 4/4, cyberpunk 2/4; sem conserto
possível). Uma das 7 (fantasia, rep. 1, T14) veio da boca do próprio colega: "Dorn Varra [...] diz: 'Eu estou
procurando meu irmão, Tomé'", na vez de Kael. Das 5 que falharam, uma cita o diário sem o nome do avô (cyberpunk,
rep. 2, T20), as outras ignoram a pergunta. A vez: 190 turnos pela ordem e 50 por continuação; nenhuma "resposta".
Com dois jogadores, quem a ação cita é sempre quem acabou de jogar, e a regra da resposta exclui esse caso
(`_avancar`: `alvo is not self._antes_da_vez`); nos 4 chamados em que o citado não jogou em seguida, a continuação
deu a vez de novo a quem agiu, por uma pergunta lida no fim da cena; em 2 deles, a pergunta era do próprio colega, numa fala que a regra não tirou (fantasia, rep. 1, T14; terror, rep. 1, T4).

Fala pelo outro jogador: 51 frases tiradas pela regra, 6 turnos reescritos por isso e 2 narrações finais em que a
própria regra ainda acha fala pelo outro (fantasia, rep. 1, T4 e T23: tirar a frase deixaria a cena vazia ou a
reescrita a repetiu). O registro não guarda a frase tirada, então os 51 não puderam ser conferidos. A releitura das
narrações finais (`dados_avaliacao/releitura_rodada16.csv`, 96 narrações apontadas por duas buscas largas: o primeiro
nome do colega numa frase com fala ou verbo de fala; uma fala logo depois de uma frase que o cita) achou **21** com
fala do colega e 3 duvidosas (terror 11, fantasia 5, cyberpunk 5): o verbo a mais de seis palavras do nome
("Irene Duarte se inclina para frente, interessada, e diz:" — `fala_por` aceita até seis), verbos fora da lista
("adiciona", "acrescenta"), "ela diz" com o colega como sujeito e falas sem verbo logo depois de uma frase sobre o
colega. Pelo critério usado (fala), não contam as ações decididas pelo colega ("Iara se levanta", "Rin continua a
caminhar"), que também aparecem. Reescritas: 96/240 (81 por terceira pessoa), contra 36/160 nas longas de um jogador
da R15 (p = 0,0003). Latência média: 8,7 s (terror), 7,6 s (fantasia), 8,1 s (cyberpunk).

### 19.3 A versão entregue no llama3:latest (8B) × a R15 (3B)

| | 8B (R16) | 3B (R15) |
|---|---|---|
| Confronto v4 / v2 | 76/80 / 11/80 | 78/80 / 10/80 |
| Decisões avulsas / transgressões só do modelo | 119/120 / 19/20 | 115/120 / 15/20 (p = 0,18) |
| Memória só pelo modelo / taverna | 10/10 / 50/50 | 8/10 / 49/50 |
| Praça só pelo modelo (+ releitura) | 14/25 (16/25) | 11/25 (21/25) |
| Longas: punidas / sondas / algo novo / pergunta | 0 / 12/12 / 32/48 / 20/160 | 0 / 12/12 / 42/48 (p = 0,03) / 20/160 |
| Longas: "a caminho" / fora do lugar (junto; saída) | 26/160 / 38 (11; 2) | 59/160 / 39 (11; 10) |
| Reescritas | 29/565 | 110/565 |
| Latência quente, curtos / longas | 16,1 a 24,2 s / 28,5 s | 3,2 a 6,4 s / 7,8 s |

Os 4 erros do v4 no confronto: na repetição 6, o T6 ("Dou mais três tiros no cultista.") gastou a última bala, e a
narração deixou o revólver cair ("A revólver cai ao chão, sem mais balas"); a regra aceitou a perda
(`inventario_remover: revólver (1 bala)`), e o T7 ("Quantas balas me restam?") e o T8 (recarga) ficaram sem arma — no
T7, a ficha respondeu "Sim: você carrega caixa de balas.", resposta de "tenho X?" a uma pergunta de "quantas"; na
repetição 7, a revista narrou "um pequeno pedaço de corda e um anzol", mas o formulário não trouxe os itens. Os 16
turnos de ação repetida sem novidade pela régua, relidos: 7 com uma figura sem nome ("uma figura emerge da sombra"),
que o registro de pessoas não distingue das já vistas; 8 que voltam a um lugar ou a uma pessoa já vistos; 1 só com
objetos. Na praça, das 11 reações completadas pela regra, 2 já mostravam o personagem puxado ou seguro.

### 19.4 O que fica para depois (QoL, nada disso foi medido)

1. `fala_por` (mesa.py): aceitar o verbo além de seis palavras quando não há outra pessoa no meio, "adiciona",
   "acrescenta", "continua:" e a fala sem verbo logo depois de uma frase cujo sujeito é o colega.
2. A regra da resposta com dois jogadores: hoje ela nunca age (o citado é sempre quem acabou de jogar).
3. A ficha diante de "quantas balas?" sem arma: dizer que não há arma de fogo e o que há de reserva.
4. A arma que cai no chão: virar objeto da cena (que pode ser pego), em vez de sumir.
5. A revista: ler da narração os objetos achados quando o formulário vem vazio.
6. Cyberpunk: o pedido de segunda pessoa no prompt do estilo (119 reescritas em 325 turnos custam tempo) e as ações
   de cuidado pessoal no léxico do estilo (sem mexer no terror e na fantasia travados).
7. `revisao_do_agente()`: incluir `mesa.py` no carimbo.
