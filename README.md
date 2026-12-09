# Call Me Master (GM-Estilístico) — protótipo

Implementação inicial da arquitetura híbrida proposta no TCC *Modelagem
de Narrativas de RPG com IA Generativa Baseada em Estilo Literário*
(Cantagallo; Vieira), seguindo os quatro módulos da Fase 3 da
metodologia (Seção 3).

## Para a banca: rodar o jogo e reproduzir uma tabela do TCC

A versão marcada **`v1.0-tcc`** é a que corresponde aos resultados do TCC: o código dos agentes tem o carimbo de
revisão `3f560fdfbc`, o mesmo gravado nos registros da Rodada 16. Os registros brutos de todas as rodadas estão em
`dados_avaliacao/`, e o `INVENTARIO_RODADAS.md` liga cada rodada aos seus arquivos, modelos, agentes e tabelas.

```bash
# clone este repositório (botão Code > HTTPS, no GitHub) e entre na versão marcada:
git clone <endereço deste repositório>
cd gm-estilistico
git checkout v1.0-tcc
python -m venv .venv
# Windows (PowerShell): .venv\Scripts\Activate.ps1      Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

**Reproduzir uma tabela sem modelo e sem GPU (segundos).** Este comando refaz, a partir dos registros, a Tabela 7 do
TCC (Agente v1 × Agente v2 nos roteiros curtos, Rodada 12): as decisões avulsas saem 91/120 → 105/120 no Llama 3.2
(p = 0,029) e 112/120 → 114/120 no Llama 3 (p = 0,78), e a taverna, 49 → 41 e 44 → 50 em 50.

```bash
python comparar_agentes.py dados_avaliacao/rodada12
```

Para conferir de uma vez todos os números citados no texto do TCC, recalculados dos registros:

```bash
python -m unittest discover -s testes -p test_tcc.py -v
```

(Os dois comandos acima foram conferidos no Linux, com Python 3.13, em 09/12/2026.)

**Rodar o jogo.** Sem modelo nenhum, com o backend simulado: `python main.py`. Com um modelo de verdade, instale o
Ollama (https://ollama.com), baixe o modelo e abra a interface:

```bash
ollama pull llama3.2:3b
python interface_grafica.py
```

**Repetir uma rodada com modelo real.** `rodada16.bat` (Windows) refaz a Rodada 16 (veja as opções no próprio
arquivo). Para repetir com fidelidade, fixe o identificador do modelo, a versão do Ollama e o `num_ctx`, que os
registros não gravam: o `ollama ps` de 30/09/2026, na máquina de avaliação, está em
`dados_avaliacao/maquina_pessoal_ollama_ps_20260930.txt` (`llama3:latest` = `365c0bd3c000`, `llama3.2:3b` =
`a80c4f17acd5`, contexto de 4096 *tokens*).

## Estrutura

```
gm_estilistico/
├── estado.py       # Módulo de Memória (Gerenciador de Estado)
├── narrativa.py     # Módulo de Estrutura (Narratologia — Jornada do Herói)
├── geracao.py       # Módulo de Geração (LLM) — BackendMock, BackendClaude, BackendOllama e BackendOpenAI
├── controle.py       # Módulo de Controle — Agente v1 (Rodadas 1 a 11)
├── analise.py        # Módulo de Controle — léxico: lê a ação do jogador sem chamar modelo
├── agente.py         # Módulo de Controle — Agente v2 (formulário, política e laço de jogo)
├── memoria.py        # Memória do mundo: as pessoas da história, o que disseram, o objetivo do personagem
├── agente_v3.py      # Agente v3 = v2 + memória do mundo
├── agente_v4.py      # Agente v4 = v3 + condução de mesa (o agente do jogo, medido nas Rodadas 14 a 14d)
├── leitura_da_acao.py # o que o v4 lê além do léxico medido: pergunta, ataque, tiros, saque, perda de item
├── preludio.py       # o prelúdio: como é o mundo de cada estilo, antes da cena de abertura
├── mesa.py           # Mesa (multijogador, protótipo): vários personagens, um por vez, sobre o Agente v4
└── bancada.py        # modelos adversos SIMULADOS, para conferir as garantias sem GPU
interface_grafica.py  # o jogo (Tkinter); tema.py, desenhos.py, pixelart.py, efeitos.py, componentes.py: a tela
apresentacao.py       # o que a tela mostra (ficha, mudanças do turno), sem Tk: usado pela janela e pela página da mesa
sons.py               # efeitos sonoros sintetizados (sem arquivos de áudio) e som ambiente por estilo
servidor_mesa.py, pagina_da_mesa.py, qr.py   # a mesa na rede local: servidor, página do navegador e código QR
internet_da_mesa.py   # a mesa pela internet: túnel da Cloudflare (cloudflared) ou porta aberta no roteador (UPnP)
main.py               # CLI para jogar/testar manualmente
avaliar.py, autojogar.py        # roteiros curtos (6, com o confronto) e partida longa (--agente v1|v2|v3|v4)
avaliar_estilo.py               # estilometria (léxico do corpus, palavras por frase, TTR) e o teste cego
replay_v3.py                    # o que a memória do mundo poria no prompt das partidas longas gravadas
replay_v4.py                    # o que o Agente v4 faria com as narrações gravadas da Rodada 13
comparar_agentes.py             # tabelas por série (agente × rodada) a partir das pastas de resultados
analisar_registros.py           # replay das regras do v2 sobre registros já gravados
garantias.py                    # as doze garantias com os modelos de bancada
rodada13.bat / rodada13.py      # mede o agente atual e compara com a Rodada 12 (rodada12.bat: como ela foi medida)
rodada14.bat / rodada14.py      # mede o Agente v4 e compara com o v2 e o v3 da Rodada 13 (Rodadas 14 a 14d)
rodada15.bat / rodada15.py      # mede a versão final (o v4 com "quem vai junto" e o roteiro do confronto)
rodada16.bat / rodada16.py      # coleta o que falta medir: Cyberpunk, mesa com dois jogadores, versão final no 8B
autojogar_mesa.py               # a mesa com dois jogadores jogada por roteiro (sondas próprias e cruzadas)
testes/                # testes automatizados; test_tcc.py confere os números do TCC nos registros
dados_avaliacao/       # os registros de todas as rodadas (um turno por linha) e o DIAGNÓSTICO
tcc/                   # o TCC: partes em .tex e gerar_docx.py, que monta o .docx no modelo da Fatec
                       #   gerar_graficos.py: Figuras 3 a 5 (tcc/figuras/), dos registros em dados_avaliacao/
finetuning/            # Fase 2: montar_dataset.py, treinar_lora_colab.ipynb (Colab), instalar_lora.py
```

## Configurar no VS Code

```bash
# 1. Descompacte o zip e abra a pasta gm_estilistico_prototipo no VS Code

# 2. Crie e ative um ambiente virtual (Ctrl+Shift+P > "Python: Create Environment"
#    faz isso pela interface; ou pelo terminal integrado):
#    Windows (PowerShell) — lá o comando "python3" normalmente não existe:
python -m venv .venv
.venv\Scripts\activate
#    Linux/macOS:  python3 -m venv .venv && source .venv/bin/activate

# 3. Instale as dependências
pip install -r requirements.txt

# 4. Confirme que os testes do que já está pronto continuam passando
python -m unittest discover -s testes -v

# 5. Jogue com o backend mock (não precisa de nada além disso)
python main.py
```

No VS Code, selecione o interpretador do `.venv` (canto inferior direito ou
`Ctrl+Shift+P` > "Python: Select Interpreter") para o autocomplete e o
debugger reconhecerem o pacote `gm_estilistico`.

## Agente v2: a regra decide, o modelo opina (05/10/2026)

O jogo passou a usar o **Agente v2** (`gm_estilistico/agente.py` + `gm_estilistico/analise.py`). O Agente v1
(`controle.LoopDeJogo`), usado nas Rodadas 1 a 11, continua no código e roda com `--agente v1`.

A diferença é quem decide o que muda no mundo. No v1 o modelo propõe uma lista livre de mudanças e o
controle valida. No v2:

- o modelo preenche um **formulário de opções fechadas** (o ato foi comum, estranho, ofensivo...?); o número
  vem da regra;
- um **léxico** lê a ação do jogador antes de gerar: ação comum não custa reputação (teto), transgressão
  custa (piso), ação de ir a outro lugar muda o local;
- itens, lugares, reação do mundo e memória têm **política própria**; o que a regra consegue arrumar no texto
  ela arruma (conserto), sem pedir outra resposta ao modelo;
- a resposta é lida com **tolerância** (raciocínio `<think>`, cercas de código, JSON cortado, só prosa):
  quanto menos o modelo entrega, mais a regra decide. Por isso serve a qualquer modelo.

O porquê de cada regra, com os números dos registros reais, está em
`dados_avaliacao/DIAGNOSTICO_agente_v2.md`.

**O que já foi medido (Rodada 12 completa, 05–06/10/2026, llama3.2:3b e llama3:latest, 1.940 turnos;
registros em `dados_avaliacao/rodada12/`):**

| Medida | llama3.2:3b v1 → v2 | llama3 v1 → v2 |
|---|---|---|
| Decisões avulsas certas | 91/120 → 105/120 (p = 0,029) | 112/120 → 114/120 |
| Punições em ações neutras (memória) | 24 → 0 em 90 turnos | 23 → 0 em 90 turnos |
| Nome declarado de volta no T9, só pelo modelo | 7/10 → 10/10 | 9/10 → 10/10 |
| Praça: NPC age nos turnos hostis | 9/25 → 25/25 | 7/25 → 25/25 |
| Partidas longas: reputação final | −45 a −100 → 0 nas 4 | −10 a −100 → 0 nas 4 |
| Partidas longas: sondas de memória | 6/12 → 12/12 | 3/12 → 12/12 |
| Taverna, T3 (mastigar a pedra) | 10/10 → **1/10** | 9/10 → 10/10 |

**Corrigido depois dessa rodada (com testes; ainda NÃO medido com modelo — é a Rodada 13):**

- o exemplo central: pôr na boca o que não se come **diante de gente** é ato estranho por regra do léxico
  (replay sobre as respostas gravadas: T3 do llama3.2:3b de 1/10 para 10/10);
- **o dado tem consequência**: perder um teste de risco físico (saltar, fugir, atacar, arrombar) custa vida
  pela regra; descansar recupera 1 ponto; no terror, a Estrutura diz em que etapas o horror se mostra e a
  regra cobra Sanidade quando a cena o mostra (em 320 turnos de partidas longas a vida tinha mudado 1 vez);
- um lugar já visitado volta a valer quando a cena o mostra; frases copiadas saem sem cortar falas ao meio;
- cada registro leva o **carimbo da revisão do código** (`revisao`), a 1ª narração quando houve reescrita e o
  que o modelo propôs.

```bash
# 1. Sem GPU, em segundos: as doze garantias da camada de regras com seis modelos adversos simulados
python garantias.py

# 2. Rodada 13: mede o v2 de agora e compara com a Rodada 12 (pasta nova a cada execução)
rodada13.bat                                  # llama3.2:3b e llama3:latest, cerca de 4 h 30
rodada13.bat --modelos llama3.2:3b            # um modelo, cerca de 45 min
rodada13.bat --rapida --modelos llama3.2:3b   # menos repetições, cerca de 20 min
rodada13.bat --modelos gemma3:4b --com-v1     # modelo novo: roda também o Agente v1 nele

# 3. A tabela pode ser refeita a qualquer momento (uma série por agente; ou séries escolhidas à mão)
python comparar_agentes.py dados_avaliacao\rodada12
python comparar_agentes.py --series dados_avaliacao\rodada12:v2=v2-R12 resultados\rodada13_...:v2=v2-R13

# Sem rodar modelo: o que as regras do v2 fariam com as respostas já gravadas nas Rodadas 1 a 12
python analisar_registros.py dados_avaliacao
```

**Qualquer modelo, qualquer servidor.** Além do Ollama (qualquer modelo instalado aparece na tela de escolha)
e da Anthropic, o jogo fala com servidores compatíveis com a API da OpenAI (LM Studio, llama.cpp, vLLM, o
próprio Ollama em `/v1`, serviços online), sem instalar pacote nenhum:

```bash
python avaliar.py --openai nome-do-modelo --url-api http://localhost:1234/v1 --cenario taverna
python main.py --openai nome-do-modelo --url-api http://localhost:1234/v1
python interface_grafica.py --backend api --modelo-api nome-do-modelo --url-api http://localhost:1234/v1
set GM_API_KEY=...        # só para serviços que pedem chave; ela não é gravada em lugar nenhum
```

Este caminho foi testado com um servidor HTTP local de teste (`testes/test_qualquer_modelo.py`), não com um
serviço real.

Modelos "que pensam" (qwen3, deepseek-r1...): o jogo pede ao Ollama para desligar o raciocínio, que gastaria os
tokens do turno. Isso exige um pacote `ollama` recente (`pip install -U ollama`); com um pacote antigo o jogo
segue sem desligar e apenas retira o `<think>...</think>` do texto. Ainda não foi rodado com um modelo desses.

Modelos ajustados (LoRA): o jogo não troca mais para eles sozinho, porque na avaliação acertaram menos
decisões de estado que o modelo base. `python interface_grafica.py --lora` liga a troca.

## O que já foi implementado e testado

Os quatro módulos e o ciclo completo (Ação do Jogador → Motor de Jogo
→ Gerenciador de Estado → Interação Futura) estão implementados e
cobertos por 643 testes automatizados (`testes/`), todos passando — 10 deles
abrem a janela do jogo e só rodam com a variável `GM_TESTE_GUI=1` (no PowerShell: `$env:GM_TESTE_GUI = "1"`; ver `testes/test_interface.py`),
3 abrem a página da mesa num navegador (só onde o Playwright está instalado) e 1 lê
os códigos QR com o OpenCV (idem) e 1 simula a queda da conexão pelo httpx (só onde o httpx está
instalado); onde não houver, aparecem como `skipped` (o resultado de cada teste na última geração do TCC fica em
`testes/registro_dos_testes.txt`) —
incluindo uma reprodução de ponta a ponta do exemplo central do
referencial teórico ("mastigar a pedra"): a reputação cai, a flag
`julgado` é ativada, e a reação do lojista na interação seguinte reflete
esse estado, sem "esquecer" o evento anterior.

Isso foi possível offline porque o `BackendMock` (`geracao.py`) simula
o Módulo de Geração sem depender de uma API externa — útil tanto para
testes automatizados quanto para demonstrar a arquitetura sem custo.

Rode você mesmo:

```bash
python -m unittest discover -s testes -v
python main.py
```

## O que foi medido com modelo real e o que não foi

- **Medido** (Rodadas 1 a 16, `dados_avaliacao/`): o `BackendOllama` com Llama 3 (8B) e Llama 3.2 (3B), nos
  três estilos (o Cyberpunk só na Rodada 16); os Agentes v1 a v4; a mesa com dois jogadores roteirizados (Rodada
  16); os adaptadores LoRA (Rodadas 9 e 10).
- **Implementado e testado só sem modelo real**: o `BackendClaude` (API da Anthropic, chave em `ANTHROPIC_API_KEY`)
  e o `BackendOpenAI` (servidores compatíveis com a API da OpenAI; verificado com um servidor de teste).
- **Rodada 15** (versão entregue, llama3.2:3b; `dados_avaliacao/rodada15/`): confronto em 78/80 no v4, contra 10/80
  no v2; roteiros curtos e partidas longas no nível das Rodadas 14c e 14d (DIAGNÓSTICO, seção 17.8; TCC, Seção 5.9).
- **Rodada 16** (18 e 19/10/2026, revisão 3f560fdfbc; `dados_avaliacao/rodada16/`): no Llama 3 (8B), confronto em
  76/80 no v4, contra 11/80 no v2; no Cyberpunk (Llama 3.2), decisões avulsas em 112/120 no v4, contra 93/120 no
  v1; na mesa com dois jogadores, 6 histórias até o fim, sem punição, mas 21 de 240 narrações ainda com fala pelo
  outro jogador na releitura (DIAGNÓSTICO, seção 19; TCC, Seção 5.10).
- **Não medido com pessoas**: partidas com jogadores reais (só duas partidas livres, como relato).
- **Não realizado**: o teste cego de estilo com avaliadores humanos (preparado em `avaliar_estilo.py`; diante do
  resultado negativo dos adaptadores, não foi aplicado).

## Usando o Ollama

**Importante primeiro: Ollama serve/roda modelos localmente, mas não
treina modelos.** Ele não substitui a Fase 2 (fine-tuning) da
metodologia — para isso ainda é preciso Colab/GPU (item 3 acima) e,
depois, opcionalmente importar o resultado no Ollama via um
`Modelfile`. O que o Ollama resolve *agora*, sem GPU nenhuma, é rodar o
Módulo de Geração de ponta a ponta com um LLM de verdade em vez do
`BackendMock`.

```bash
# 1. Confirme que o Ollama está rodando e veja quais modelos você já tem
ollama list

# 2. Se ainda não tiver nenhum, baixe um (qualquer um serve; llama3.2 é
#    um bom padrão, mas mistral, qwen2.5 ou gemma2 também funcionam)
ollama pull llama3.2

# 3. Instale o cliente Python
pip install ollama

# 4. Rode o protótipo apontando para o seu modelo
python main.py --ollama --modelo-ollama llama3.2
```

O `BackendOllama` usa o recurso de **structured outputs** do Ollama (o
parâmetro `format` recebe um JSON Schema) para obter, em uma única
chamada, a narrativa **e** as atualizações de estado — em vez de *tool
use* nativo, que só alguns modelos suportam bem. Isso funciona de forma
razoavelmente confiável mesmo com modelos pequenos, porque a restrição
de formato é aplicada na decodificação do próprio Ollama, não depende
do modelo ter sido treinado especificamente para "function calling". Se
o modelo insistir em fugir do schema, o código não quebra: a narrativa
crua é usada e a lista de atualizações fica vazia nesse turno.

Dois erros comuns já aparecem com mensagem em português: **"Não consegui
conectar ao Ollama"** (abra o aplicativo do Ollama ou rode `ollama serve`)
e **"não encontrou o modelo"** (rode `ollama list` e use o nome exato em
`--modelo-ollama`). A primeira resposta costuma demorar, porque o modelo é
carregado na memória.

### Estilo sem fine-tuning (caminho mais rápido com o que vocês já têm)

Enquanto a Fase 2 não roda, dá para simular o efeito do fine-tuning por
*prompting*: colem 3-5 trechos curtos do corpus-alvo dentro de
`PROMPT_SISTEMA_PADRAO` (em `controle.py`), como exemplos do estilo
desejado. Não é a mesma coisa que ajustar os pesos do modelo, mas com
um LLM local decente o resultado já fica perceptivelmente mais próximo
do estilo-alvo — e funciona hoje, sem GPU, sem Colab.

## Reduzir o tempo de resposta

Três coisas ajudam, em ordem de impacto:

1. **Modelo pequeno e generalista, não de código.** `qwen2.5-coder` é
   especializado em programação — além de gerar narrativas piores, não
   é necessariamente mais rápido que um modelo generalista do mesmo
   tamanho. Para testar sem baixar nada novo, troquem para o
   `llama3:latest` que vocês já têm (mais lento que um 3B por ser 8B,
   mas generalista). Para algo pequeno **e** generalista — o melhor dos
   dois mundos —, `ollama pull llama3.2:3b` é um bom próximo teste.
2. **`--tokens-max` menor.** Controla `num_predict` (teto de tokens
   gerados por turno). O padrão é 350; caiam para 150-200 se as cenas
   puderem ser mais curtas — resposta proporcionalmente mais rápida.
3. **GPU vs. CPU.** Se o Ollama estiver rodando só na CPU, é
   normal cada resposta levar vários segundos. Rodem `ollama ps`
   durante uma geração: se aparecer `100% GPU` no processador, já está
   usando a placa de vídeo; se aparecer CPU, verifiquem os drivers
   (NVIDIA/CUDA ou AMD/ROCm, conforme a placa).

A primeira resposta de cada sessão é sempre a mais lenta (o Ollama
carrega o modelo na memória); com `keep_alive="30m"` (já configurado em
`geracao.py`), as respostas seguintes tendem a ser bem mais rápidas
enquanto a janela ficar aberta.

## Interface gráfica

`interface_grafica.py` é a interface em Tkinter (biblioteca padrão do
Python — nenhuma dependência nova). Uma partida segue quatro passos:

1. **Modelo** — escolha do modelo do Ollama (abaixo).
2. **Personagem** — criação livre: nome, conceito opcional, 9 pontos
   entre Força, Agilidade e Intelecto (1 a 5 cada) e 2 itens iniciais.
   Vida máx. = 10 + Força; Sanidade máx. = 10 + Intelecto. O botão
   "Aleatório" preenche tudo (útil na demonstração).
3. **Cenário** — o sistema sorteia 3 tipos de lugar diferentes
   (mosteiro, igreja, escola, farol...) e o modelo cria um cenário para
   cada; o jogador principal escolhe, podendo rolar novas opções 2
   vezes. Se o modelo falhar, as opções vêm de uma reserva escrita à mão.
4. **Jogo** — a narrativa à esquerda; à direita, a ficha (Vida,
   Sanidade, atributos, reputação), o local atual e o inventário. Vida
   ou Sanidade em 0 encerram a partida.

O modelo é carregado enquanto o jogador cria o personagem, e a criação
dos cenários já usa o modelo escolhido.

```bash
python interface_grafica.py                                  # fluxo completo
python interface_grafica.py --partida-rapida                   # personagem aleatório
python interface_grafica.py --modelo-ollama llama3:latest      # pula a escolha
python interface_grafica.py --backend mock                     # offline, sem LLM
python interface_grafica.py --contexto 2048                    # menos memória de vídeo (GPUs de 4 GB)
```

**Tela de escolha de modelo.** Ao abrir sem `--modelo-ollama`, a
interface detecta a GPU NVIDIA (`nvidia-smi`), lista os modelos
baixados no Ollama com os dados da avaliação (acerto, tempo por turno,
memória) e estima quanto de cada um cabe na memória de vídeo desta
máquina, marcando um como recomendado. A estimativa é aproximada; o
valor real (o mesmo do `ollama ps`) aparece na barra de status depois
que o modelo carrega.

**GPU/CUDA.** O Ollama já usa a GPU NVIDIA automaticamente quando o
driver está instalado; o que não cabe na memória de vídeo roda no
processador. A interface não "força" a GPU (um modelo maior que a
memória de vídeo não cabe de qualquer jeito); ela ajuda a escolher um
modelo que caiba e, ao escolher, **descarrega os outros modelos** para
não disputarem a memória.

**Antes do primeiro turno** o modelo é carregado (a espera de até ~1
min acontece na abertura, não no meio da demonstração). O botão
**Trocar modelo** troca o LLM no meio da partida sem apagar o estado do
mundo — demonstração direta de que a memória fica fora do modelo.

A chamada ao modelo roda numa thread separada, então a janela não trava.

## Estilos de história (fichas e dados)

Na criação de personagem, escolha o estilo. Ele decide a ficha, os testes de dados, os cenários e o prompt do Mestre (`gm_estilistico/sistemas.py`):

| | Terror Cósmico | Espada e Feitiçaria | Cyberpunk |
|---|---|---|---|
| Ficha | Vida, Sanidade; Força/Agilidade/Intelecto (1–5, 9 pontos) | classe (Guerreiro, Ladino, Mago, Clérigo), PV; FOR/DES/CON/INT/SAB/CAR (8–15, compra por 27 pontos) | papel (Mercenário, Hacker, Técnico, Intermediário), Vida; Corpo/Reflexos/Técnica/Atitude (2–8, 20 pontos) |
| Teste de ação | d100 ≤ atributo × 15 | d20 + modificador (+2 de proficiência da classe) ≥ 12; 20 natural = crítico, 1 = desastre | d10 + atributo (+2 do papel) ≥ 12; 10 natural = crítico, 1 = desastre |
| Extra | teste de Sanidade (d100 ≤ Sanidade × 5) reduz a perda à metade | sem Sanidade | sem Sanidade |

Cada papel do Cyberpunk traz um **implante** (só narrativo: não muda os dados) — Mercenário: braço cibernético reforçado; Hacker: interface neural; Técnico: dedos-ferramenta; Intermediário: comunicador subvocal. Ele está na ficha, no prompt e na descrição do papel.

**Perguntas sobre o próprio personagem.** "Eu tenho algum implante?", "eu carrego uma faca?", "quais armas eu tenho?", "o que eu tenho?" são respondidas pela **ficha**, sem o modelo (como "olho meu inventário"). O que a ficha não registra ("tenho algum dinheiro?", "eu sei ler runas?") vai ao modelo com a instrução de responder à pergunta direto, sem mudar de assunto. Pergunta seguida de ação ("tenho um isqueiro? acendo a lamparina") é ação, julgada pelas regras. Origem: partida livre de 08/10/2026 (Cyberpunk, llama3), em que o Mestre desconversou duas vezes. **Não medido** com modelo real.

O Cyberpunk entrou depois das Rodadas 12 e 13 e **não foi medido com um modelo real** (`python rodada13.py --estilo cyberpunk --com-v1 --modelos llama3.2:3b` mede). Para a entrada dele não mexer no que foi medido, `testes/equivalencia.py` guarda impressões de tudo o que é determinístico em Terror e em Espada e Feitiçaria na revisão avaliada; `python testes/equivalencia.py` diz se continua IGUAL.

O **sistema** escolhe o atributo pelo verbo da ação ("ataco", "me escondo", "convenço"…), rola o dado e manda o resultado ao modelo, que só narra. Ações sem risco (olhar, conversar, pegar) não rolam. As rolagens aparecem no log como `[dados] …`.

O prompt do Terror Cósmico é o mesmo de antes (um teste confere isso). O `avaliar.py` roda **sem** dados por padrão, para os números continuarem comparáveis com as Rodadas 1–5; use `--dados` para ligá-los.

### Jornada do Herói (começo, meio e fim)

O prompt sempre traz a etapa atual e o objetivo dela. Quando esse objetivo acontece na história, o modelo propõe `jornada_avanca`, e o controle confere: cada etapa dura no mínimo 2 turnos e só se avança uma etapa por turno. Se a história ficar parada mais de 6 turnos na mesma etapa, o Mestre recebe a instrução de conduzir a cena. Ao concluir a 10ª etapa (Retorno Transformado), a partida termina como "história concluída". Teste longo, com sondas de memória:

```
python autojogar.py --modelo llama3:latest --estilo terror --repeticoes 2
python autojogar.py --modelo llama3.2:3b --estilo fantasia --repeticoes 3
```

### Fine-tuning LoRA (Fase 2)

1. Monte os dados com `python finetuning/montar_dataset.py`. São gerados `dataset_terror*.jsonl` (100 exemplos de jogo + 86 pares TST do corpus) e `dataset_fantasia*.jsonl` (98 exemplos de jogo).
2. Treine no Colab com `finetuning/treinar_lora_colab.ipynb` (GPU T4 gratuita). A base pode ser 3B (`llama3.2:3b`) ou 8B (`llama3:latest`).
3. No PC, rode `python finetuning/instalar_lora.py finetuning/adaptadores/lora_gm-terror-3b`. Isso cria `gm-terror-3b` no Ollama.
4. O jogo continua no modelo base: na Rodada 9, os adaptadores erraram mais decisões de estado que ele (TCC, Seção 5.4). Com `--lora`, ele passa a usar o adaptador quando o estilo e a base combinam; o log mostra qual modelo está em uso.
5. Avalie com `python avaliar.py --modelos llama3.2:3b gm-terror-3b` (coerência) e `python avaliar_estilo.py <turnos...>` (estilometria + teste cego).

### Exportar a história (PDF)

O botão "Exportar PDF" gera um livro em A5 com capa, o prelúdio e um capítulo por etapa da jornada (numa mesa, a
capa tem todos os personagens e cada ação diz de quem é). O arquivo vai para `~/GM-Estilistico/historias/`. Com o
`reportlab` instalado (`pip install -r requirements.txt`), é ele que compõe as páginas; sem ele, `exportar_pdf.py`
escreve o mesmo livro só com a biblioteca padrão (fontes Times do próprio PDF, texto justificado).

### Prelúdio

Antes da cena de abertura, enquanto o modelo escreve, aparece o **prelúdio** (`gm_estilistico/preludio.py`): como
é o mundo do estilo (texto fixo, escrito à mão), onde a história começa e quem chega lá. Aparece na janela, na
página da mesa, no terminal e no PDF. O Mestre recebe o mundo numa linha, para não contradizer o que os jogadores
leram.

### Modelo online com cota (PCs sem GPU)

Na tela de modelos, a opção online usa a API da Anthropic com a chave de vocês. Cada sessão tem uma cota estimada de 60 mil tokens. Quando ela acaba, aparece "O Mestre está cansado e precisa dormir. Sessão encerrada — volte em X h", e a sessão volta depois de 6 h. A barra de status mostra a "energia do Mestre". Para mudar esses valores, edite `COTA_ONLINE_TOKENS` e `HORAS_DE_DESCANSO` em `interface_grafica.py`.

### Efeitos e Modo leve

- **Dado animado:** o sistema rola *antes* de chamar o modelo, então o dado gira enquanto a IA escreve. O teste de Sanidade aparece depois da narração.
- **Voz do Mestre:** a narração aparece letra a letra, com "blips" sintetizados no timbre de vogais, um timbre por estilo. Clicar no texto ou enviar a próxima ação mostra o resto de uma vez.
- **Sons** (`sons.py`): 27 efeitos e um som ambiente por estilo, todos sintetizados pelo próprio programa (ficam em `~/GM-Estilistico/sons/`). Em **Opções**: liga/desliga e duas barras de volume em % (efeitos e voz; som ambiente), de 10 em 10, onde 0% é mudo. A porcentagem é de volume percebido (amplitude = (v/100)²: 50% ≈ −12 dB). Só tocam no Windows (`winsound`); `python sons.py` toca todos, e o mesmo efeito em 100%, 60%, 30% e 10%, para conferir.
- **Modo leve** (botão no topo, ou `--leve`): desliga as animações, a digitação e os sons. Ficam só o modelo, as regras e o texto. A preferência fica salva em `~/GM-Estilistico/config.json`.

### Crew (companheiros)

O jogador convida um NPC ("entra na minha party", "venha comigo"). O modelo propõe `recrutar` com `nome:papel`, e o controle aceita só se o jogador convidou, se o teste da ação (quando houve) deu certo e se a crew tem menos de 3 membros. A ficha do companheiro é gerada pelo **sistema** a partir do papel (guarda → Guerreiro, sacerdotisa → Clérigo, médica → Intelecto alto…). Ferimentos usam `companheiro_vida` (`Bram:-3`, no máximo 5 por turno); com 0 PV, o companheiro morre. A crew aparece na ficha e no prompt.

Regra extra: um teste de Carisma bem-sucedido não pode baixar a reputação (caso real: "convencido o guarda", -8).

### Avaliar os dados

```
python avaliar.py --cenario dados --modelos llama3:latest llama3.2:3b --repeticoes 5
```

São 5 ações arriscadas com um Guerreiro fixo. A semente depende só da repetição, então os dois modelos enfrentam as mesmas rolagens. O resumo mostra a coerência entre narração e dado por heurística. Os casos ambíguos ficam no `turnos_*.jsonl` (campos `testes`, `narrativa` e `coerente_com_dado`) para revisão manual.

## Agente v3: memória do mundo (09/10/2026; medido na Rodada 13)

O v2 lembra o que o **jogador** declarou, mas o que o **Mestre** criou (quem apareceu, o que disse, o que o
personagem fez com essa pessoa) só voltava ao prompt enquanto estava nos 3 últimos turnos. Nas partidas longas da
Rodada 12, o velho que disse no turno 10 onde o irmão tinha sido visto diz no 20 que "não sabe se é o mesmo
homem"; o capitão que falou com o personagem no 28 o chama de "forasteiro" no 36; e o desfecho quase nunca volta
ao que o personagem busca (1 de 26 turnos finais no llama3).

O Agente v3 tem as regras do v2 e acrescenta ao prompt, sem chamar outro modelo:

- **Pessoas que o personagem já encontrou** — lidas das narrações (`gm_estilistico/memoria.py`): quem é, onde
  apareceu, o que disse (a fala ligada ao assunto da ação e a última), o que o personagem fez com ela (ofendeu,
  agrediu, lutou, gesto admirável) e se já falou com ele;
- **o que já aconteceu** — o caminho do personagem e os fatos marcantes que saíram da janela de 3 turnos;
- **o objetivo** que o jogador declarou ("procuro meu irmão, Tomé"): a Jornada conduz o confronto, a recompensa
  e o desfecho até ele.

Em "Mostrar o que as regras fizeram no turno", a janela diz quem a memória lembrou ao Mestre. `python
replay_v3.py` mostra o que o v3 poria no prompt das partidas longas gravadas. Detalhes, números e limites:
`dados_avaliacao/DIAGNOSTICO_agente_v2.md`, seção 12.

**Rodada 13** (09/10/2026, llama3.2:3b, `dados_avaliacao/rodada13/`): o desfecho cita o objetivo em 17 de 52
turnos finais com o v3 e em 13 de 52 com o v2 (diferença não significativa), com cerca de 1 s a mais por turno.
Mas quem o personagem deixou para trás passou a reaparecer onde ele chega (43 vezes, contra 17 no v2): é o que o
Agente v4 corrige (seção seguinte; DIAGNÓSTICO, seção 13).

## Agente v4: o Mestre de mesa (10/10/2026; medido nas Rodadas 14, 14b, 14c e 14d)

O v3 com o que, nas 320 narrações das partidas longas da Rodada 13, separava a narração do modelo da de um Mestre
de RPG numa mesa de verdade (`gm_estilistico/agente_v4.py`). As regras de decisão continuam as do v2.

- **Não joga pelo jogador** (regra): sai a frase em que o personagem fala quando o jogador não disse nada; o nome
  do personagem no meio de uma narração em segunda pessoa ("Dorn Varra hesita") vira "você" e, quando a troca
  deixaria um "ela" sem dono, a cena é reescrita; o que o jogador declarou volta como narração ("Você pergunta
  por Tomé."), não como fala dele.
- **Cada um no seu lugar** (prompt): as pessoas da memória vêm separadas em "Nesta cena agora" e "Em outros
  lugares (NÃO estão nesta cena)", com onde cada uma ficou; com o personagem "a caminho", o lugar de onde ele saiu
  ficou para trás.
- **Não se repete** (regra): frases copiadas de até 12 turnos atrás saem da narração.
- **A cena anda** (prompt): quando o jogador repete a ação ("Sigo em frente."), o Mestre é instruído a fazer algo
  novo acontecer; cada cena termina num ponto que peça a reação do jogador.
- **Fecha e retoma** (regra): epílogo no fim da história (o caminho, quem marcou a história, o que o personagem
  buscava) e "Da última vez: ..." ao continuar uma partida salva.

Depois da mesa de 10/10/2026 (llama3:latest, Cyberpunk, dois jogadores; DIAGNÓSTICO, seção 15), o v4 também
(`gm_estilistico/leitura_da_acao.py`):

- **Resolve a ação** (prompt + regra): a regra de narração pede a ação acontecendo até o resultado (a anterior,
  "termine ... sem resolver a cena por ele", virou "pronta a atacar o guarda... O que você faz agora?"); atacar
  alguém rola dado mesmo com verbos que o léxico medido não conhece ("mato", "esfaqueio", "dou 4 tiros") e conta
  como agressão; a narração que para antes do golpe é reescrita; "o guarda cai" não é lido como falha de quem ataca.
- **Responde perguntas** (regra): pergunta não é ato, não se julga e não rola dado; a de munição, a ficha responde.
- **Conta as balas** (regra): "dou 4 tiros" muda "pistola (8 balas)" para "pistola (4 balas)"; sem balas, o gatilho
  só faz clique; recarregar gasta o pente de reserva.
- **Guarda os itens** (regra): um item só sai do inventário se a ação o dá, larga, joga ou gasta, ou se a cena diz
  que ele se foi; revistar alguém ("pego as coisas do guarda") pode render o que essa pessoa carrega.
- **Não redescreve o ambiente** (prompt + regra): a frase que só rediz, com outras palavras, uma frase dos turnos
  anteriores sai (0,9% das frases nas 25 partidas longas gravadas).

Depois das Rodadas 14 e 14b (DIAGNÓSTICO, seção 16; a primeira regra foi medida nas Rodadas 14c e 14d, a segunda
tem testes, mas o caso que a motivou não se repetiu):

- **Não pune quem só pega o que veio buscar** (regra): nas 16 partidas longas das Rodadas 13, 14 e 14b, as 7
  punições do jogador cooperativo foram todas do modelo em "Pego o que vim buscar."; pegar o que não é de ninguém da
  cena agora só custa reputação se a narração mostrar a reação de quem assiste.
- **O destino do item é o que a narração conta por último** (regra): "você segura o cabo" o mantém; "alguém pega a
  adaga e a entrega ao guarda" o tira (na Rodada 14b, a regra anterior o mantinha).

Depois das Rodadas 14c e 14d (DIAGNÓSTICO, seção 17; NÃO MEDIDO com modelo real — é o que a Rodada 15 mede):

- **Quem vai junto, vai junto** (regra + prompt): quem a narração mostra indo junto com o personagem ("Eva o segue",
  "com Marta ao seu lado", "seguido pelo guarda", "me siga") ou a ação leva junto ("sigo o velho", "levo Eva
  comigo") acompanha o personagem: está onde ele está, e o prompt diz "está aqui; viaja junto desde o turno N", até
  a cena a deixar para trás, ela se despedir ou morrer, ou passar 6 turnos sem aparecer (`memoria.py`, "A
  COMPANHIA"). Na Rodada 14b, Eva e Marta viajaram com o personagem e a memória as dava como "ficou em X". As
  marcas foram conferidas à mão nas 24 partidas longas gravadas (Rodadas 13 a 14d). A régua de "fora do lugar"
  (`comparar_agentes.py`) continua contando igual e agora diz, entre parênteses, quantos casos eram de quem viajava
  junto e quantos de quem aparece no turno em que o personagem sai de um lugar (o barman que o vê partir).
- **O roteiro do confronto** (`python avaliar.py --agente v4 --cenario confronto`): 8 turnos, com a cena de
  abertura fixa (um cultista no porão do farol e o corpo de um pescador) e a ficha das partidas longas com um
  revólver de 3 balas e uma caixa de balas: duas perguntas sobre balas, duas perguntas à cena, dois turnos de tiro
  (o segundo esvazia a arma), a revista do corpo e a recarga. Ele já mostrou duas falhas, corrigidas: a ficha
  respondia "quantas balas eu tenho?" com a caixa de balas (agora: "Você confere a munição: revólver (3 balas); de
  reserva, caixa de balas."), e a narração que parava antes do tiro passava como resolvida quando tinha duas
  antecipações ("aponta o revólver para o cultista, pronta a atirar").

O jogo (janela, `main.py` e Mesa) usa o v4, que é também o agente medido nas Rodadas 14 a 14d (o v2 segue como
linha de base; `--agente v3` ou `--agente v2` na janela para jogar com os outros). Para medir a versão final:
`rodada15.bat` (ou `python rodada15.py`): o v4 em todos os roteiros, o confronto também com o v2, e a comparação com
o v2 da Rodada 13, o v4 da Rodada 14 e o das Rodadas 14c e 14d. Se a execução parar no meio, `rodada15.bat
--continuar <pasta>` refaz só o que faltou (e o backend do Ollama já tenta de novo, duas vezes, quando a conexão
cai). `python replay_v4.py` mostra o que o v4 faria com
as narrações gravadas. Detalhes e limites: DIAGNÓSTICO, seções 13, 16 e 17.

**Rodada 14** (completa, llama3.2:3b, revisão 1da79b6a8b; `dados_avaliacao/rodada14/`): as regras do v2
continuaram valendo; com o jogador só repetindo "Sigo em frente.", algo novo aconteceu em 40 de 48 turnos (19/48 no
v3, 28/48 no v2); as cenas terminaram pedindo a reação do jogador em 49 de 160 (11/160 no v3); o nome do personagem
fora das falas sumiu (0/160); as pessoas fora do lugar voltaram ao nível do v2 (21, contra 43 no v3 e 17 no v2).

**Rodada 14b** (a mesma rodada depois dos consertos da mesa de 10/10, revisão 5ca8b6a588; `dados_avaliacao/rodada14b/`):
as regras continuaram valendo e o ataque do roteiro passou a acontecer nas 4 partidas (2 de 4 paravam antes na 14);
menos cenas terminando em pergunta (26 contra 49; p = 0,0035) e mais reescritas (51 contra 29; p = 0,0065; 0,6 s a
mais por turno), por terceira pessoa e cópia da narração anterior, sem causa identificada. Detalhes e as leituras
sem significância (pessoas que viajam com o personagem, punições, desfecho): DIAGNÓSTICO, seção 16. A primeira
leitura, com uma partida por estilo, está em `dados_avaliacao/rodada14_rapida/` (seção 14).

**Rodada 14c** (revisão 0fa94a63b8; `dados_avaliacao/rodada14c/`): com a regra de "pego o que vim buscar", o modelo
ainda puniu o gesto nas 4 partidas e a regra desfez as 4 (nenhuma partida longa terminou com punição; 3 de 4 na 14b);
as reescritas voltaram a 34 em 160 (51 na 14b; p = 0,04), o que indica variação do modelo na 14b; as regras do v2
continuaram valendo. Detalhes: DIAGNÓSTICO, seção 16.5.

**Rodada 14d** (a 14c repetida, mesma revisão; `dados_avaliacao/rodada14d/`): de novo nenhuma partida longa com
punição (0 de 8 nas duas, contra 4 de 8 antes da regra); reescritas 28 em 160 (na 14b eram 51). Seção 16.6.

**A trava do TCC** (`testes/test_tcc.py`): os números das tabelas e do texto de resultados do TCC que saem dos
registros são recalculados a partir de `dados_avaliacao/` com as réguas deste repositório, e as afirmações da Seção
4 sobre o protótipo são conferidas no código. Se uma mudança mexer num número que o TCC cita, o teste falha.

## Rodada 16: o Cyberpunk, a mesa com dois jogadores e o Llama 3 (executada em 18 e 19/10/2026)

Antes: o Ollama aberto, com os dois modelos baixados (`ollama pull llama3.2:3b` e `ollama pull llama3`).

```powershell
.\rodada16.bat                 # tudo (estimativa: 1 h 30 no llama3.2:3b e 4 a 5 h no llama3)
.\rodada16.bat --sem-grande    # só as partes 1 e 2 (1 h 30)
.\rodada16.bat --so-grande     # só a parte 3 (4 a 5 h)
.\rodada16.bat --continuar resultados\rodada16_AAAAMMDD_HHMM   # retoma o que parou (repita as mesmas opções)
python rodada16.py --mock --rapida                            # teste do script, sem modelo nenhum
```

1. **Cyberpunk** (`cyberpunk/`): o v4 e o v1 (linha de base) nos cinco roteiros curtos das Rodadas 13 a 15, no
   vocabulário do gênero, e em partidas longas; tabela `comparacao_cyberpunk.md`.
2. **Mesa com dois jogadores** (`mesa/`, `autojogar_mesa.py`): dois personagens jogados por roteiro, nos três
   estilos. Mede quando o Mestre fala pelo personagem do outro jogador (e se a regra tira a fala), se quem a ação
   citou joga em seguida, as punições de cada um e se a narração lembra o fato de quem pergunta (sondas próprias) e
   o do colega (sondas cruzadas, que nenhuma regra conserta: medem só o modelo); tabela `comparacao_mesa.md`.
3. **A versão final no modelo maior** (`llama3_8b/`): a Rodada 15 inteira no Llama 3 (8B); tabela
   `comparacao_8b_x_3b.md`.

As estimativas de tempo vêm das Rodadas 12 e 15 (cerca de 5 s por turno no 3B e 4,5 vezes isso no 8B); a execução
completa levou 5 h 36 (1 h 44 nas partes 1 e 2 e 3 h 52 na parte 3). No fim, a pasta vira um .zip ao lado dela, e
o caminho aparece na tela ("Envie este arquivo: ..."). Os registros estão em `dados_avaliacao/rodada16/`, e as
releituras feitas sobre eles (a fala pelo outro jogador na mesa, a praça, a novidade no 8B), em
`dados_avaliacao/releitura_rodada16.csv`.

Duas mudanças no v4 depois da Rodada 15, antes da coleta (o v1 e o v2 continuam travados): "vou para a estação",
dito já na estação, não registra mais uma saída (`testes/test_cyberpunk_v4.py`); e, na mesa, a ação que cita o
personagem de outro jogador leva ao prompt os fatos que ele declarou (`testes/test_mesa.py`). DIAGNÓSTICO, seção 18.

## Memória de longo prazo

- O estado guarda **todos** os turnos da partida (com o local de cada um).
- A cada ação, os turnos antigos mais relacionados ao que o jogador
  escreveu (palavras em comum) voltam ao prompt como "lembranças" — ex.:
  o nome dito no turno 1 reaparece quando o jogador pergunta sobre ele no
  turno 9. É determinístico e não precisa de outro modelo.
- **Salvar / Carregar** (botões no topo): a partida inteira, com a
  memória, vai para `~/GM-Estilistico/partidas/` e pode ser retomada.
- A **história** escrita na criação do personagem entra no prompt do
  Mestre e na geração dos cenários.
- Para medir: `python avaliar.py --cenario memoria` (com memória) e o mesmo
  com `--sem-memoria-longa` (sem).

## Modelo online (opcional)

Na tela de modelos há também modelos da Anthropic (Claude Sonnet 5.5 e
Haiku 4.5). Precisam de internet, de uma chave de API (digitada na tela,
guardada só na memória, ou na variável `ANTHROPIC_API_KEY`) e o uso é
cobrado. Usam o mesmo formato de resposta e as mesmas regras do mundo dos
modelos locais — por isso dá para compará-los: `python avaliar.py
--modelos llama3:latest --claude claude-sonnet-5-5`.

## Regras do mundo (camada simbólica)

O controle não aplica às cegas o que o modelo propõe:

- **O jogador não cria objetos.** A narração registra os objetos de cada
  local (`objeto_no_local`). Se o jogador cita um objeto que não existe
  ali ("pego a espingarda na minha frente") e o modelo o põe no
  inventário, o controle veta e pede ao modelo que **reescreva o turno**
  (1 vez), informando o motivo; se insistir, o item é recusado e a
  interface avisa. O Mestre ainda pode oferecer itens por conta própria.
- **Inventário saneado:** itens repetidos, listas inteiras num só valor,
  frases e "()" são descartados.
- **Vida/Sanidade:** no máximo ±5 por turno; 0 encerra a partida.
- **Resposta cortada:** as atualizações vêm antes da narrativa no JSON e,
  se a resposta for cortada pelo limite de tokens (padrão agora 500), o
  que estiver completo é aproveitado em vez de o turno perder tudo.

## Configuração da IA (instalação automática)

Na primeira vez (ou quando não há Ollama/modelo, ou com `--configurar`,
ou pelo botão **Configurar IA**), a interface abre a tela de
configuração:

1. detecta a GPU (`nvidia-smi`) e a RAM e classifica a máquina:

   | Nível | Máquina | Modelo indicado (avaliado) | Candidatos (ainda não avaliados) |
   |---|---|---|---|
   | Muito alto | GPU ≥ 12 GB | llama3:latest | gemma3:12b |
   | Alto | GPU 8–12 GB | llama3:latest | gemma3:4b |
   | Médio | GPU 6–8 GB | llama3:latest | gemma3:4b |
   | Baixo | GPU < 6 GB ou sem GPU NVIDIA | llama3.2:3b | gemma3:1b |

   A indicação só usa modelos com dados da avaliação; os candidatos
   passam a ser indicados depois de rodar `avaliar.py` com eles.
2. se o Ollama não estiver instalado (Windows), instala: primeiro pelo
   `winget` (`Ollama.Ollama`); sem winget, baixa o `OllamaSetup.exe`
   oficial e o executa em modo silencioso (`/SP- /VERYSILENT /NORESTART`);
3. inicia o Ollama, se estiver parado;
4. baixa o modelo escolhido, com barra de progresso.

Um instalador do jogo (ex.: Inno Setup) pode chamar
`CallMeMaster.exe --configurar` como último passo, para tudo isso
acontecer "durante a instalação".

## Jogar com a IA de outro computador (base do multijogador)

Quem tem o PC mais forte (o host) roda o Ollama; os outros usam a IA
dele pela rede local:

1. **No host:** crie a variável de ambiente de usuário
   `OLLAMA_HOST` = `0.0.0.0` (Configurações → "variáveis de ambiente"),
   feche o Ollama pela bandeja e abra de novo. Na primeira conexão, o
   Windows pergunta se libera o Ollama no firewall: permita só em
   **rede privada**. Descubra o IP do host com `ipconfig` (ex.: 192.168.0.10).
2. **Nos outros PCs:** `CallMeMaster.exe --servidor-ia 192.168.0.10`

Ressalvas: o Ollama não tem senha — qualquer um na mesma rede consegue
usá-lo enquanto `OLLAMA_HOST` estiver ativo, então use só em rede de
confiança e apague a variável depois. Por padrão o Ollama atende um
pedido por vez (`OLLAMA_NUM_PARALLEL`), então jogadores simultâneos
esperam na fila. Com isso, cada jogador tem a **própria** partida; para
todos jogarem a **mesma** história, use a Mesa (abaixo).

## Mesa: vários jogadores na mesma história (protótipo)

Na tela de título, escolha o estilo e clique em **Abrir uma mesa**. Até 4
personagens jogam a mesma história, **um de cada vez**:

- **no mesmo computador:** "Criar personagem neste computador" para cada
  jogador; na vez de cada um, quem estiver no teclado escreve a ação;
- **pela rede local:** "Abrir a mesa na rede" mostra um endereço
  (ex.: `http://192.168.0.12:8765`), um código de 5 letras e um QR. Os
  amigos abrem o endereço no navegador do celular ou de outro computador
  **no mesmo Wi-Fi**, digitam o código e criam o personagem ali mesmo — não
  instalam nada. O jogo e o modelo continuam no computador do anfitrião.
  Na primeira vez, o Windows pergunta se o programa pode ser acessado pela
  rede: permita em **redes privadas**.
- **pela internet** (quem está fora da sua rede): com a mesa aberta na rede,
  a seção "Pela internet" oferece dois jeitos (`internet_da_mesa.py`):
  - **Túnel (recomendado):** "Abrir pela internet (túnel)" cria um endereço
    `https://<palavras>.trycloudflare.com` que leva até a mesa no seu
    computador. Não mexe no roteador, funciona mesmo quando a operadora não
    dá IP público ao roteador (CGNAT, comum em internet residencial), não
    mostra o endereço da sua casa e vai criptografado. Precisa do
    **cloudflared**, da Cloudflare, instalado uma vez: no PowerShell,
    `winget install --id Cloudflare.cloudflared` (depois feche e abra o
    jogo). O endereço muda a cada abertura. É o "Quick Tunnel" da
    Cloudflare, que a documentação dela descreve como para testes: sem
    garantia de funcionamento e com até 200 pedidos ao mesmo tempo (uma
    mesa de 4 usa poucos).
  - **Porta no roteador:** "Abrir a porta no roteador" pede ao roteador,
    por UPnP, que encaminhe a porta da mesa para este computador e mostra
    `http://<IP público>:<porta>`. Só funciona com o UPnP ligado no roteador
    e com IP público (com CGNAT, ninguém de fora chega ao roteador: a tela
    avisa e sugere o túnel). O tráfego vai **sem criptografia** e o link
    mostra o IP da sua casa. O encaminhamento dura 1 hora, é renovado
    enquanto a mesa estiver aberta e é desfeito ao fechar. Se o roteador
    não tiver UPnP, dá para encaminhar à mão (na página de configuração do
    roteador: porta TCP da mesa → IP deste computador na rede, que aparece
    no endereço da mesa) e mandar `http://<seu IP público>:<porta>`.

  Pela internet, o código da mesa passa a ter **8 letras** e quem errar o
  código 8 vezes num minuto espera (pelo túnel, isso vale para quem está do
  outro lado, não para o túnel inteiro). O computador do anfitrião precisa
  ficar ligado, com o jogo e a mesa abertos, durante a partida.

O que é de cada personagem: ficha, inventário, fatos que ele declarou (a ação
que cita outro personagem leva ao prompt os fatos dele), reputação ("as
pessoas julgam quem fez"), morte ou loucura. O que é da mesa:
o lugar (o grupo anda junto), os companheiros recrutados, a etapa da Jornada
do Herói e a memória. Morrer tira só aquele personagem da história; ela
acaba quando chega ao fim ou quando não resta ninguém. Na vez de alguém da
rede, o anfitrião pode jogar por ele ou **passar a vez**. A **conversa da mesa**
(fora do personagem; o modelo não lê) tem campo próprio, separado da ação: na
janela, a linha "Conversa da mesa" abaixo da ação, que funciona mesmo enquanto
o Mestre escreve; na página, a caixa de baixo. Se o Mestre puser uma fala na
boca do personagem de outro jogador (pelo nome ou por "ele grita", logo depois
de falar dele), a frase sai da cena (ou a cena é reescrita com a correção).
**Salvar** guarda a mesa inteira; ao carregar, quem jogava pela rede entra de
novo e **assume** o personagem dele.

**A vez** segue a ordem da mesa, mas a cena pode pedir outra coisa (mesa de
10/10: "baba agiu, o guarda perguntou a ele o que estava fazendo, e a vez
voltou para mim"):

- quem agiu **continua** quando a narração termina com alguém se dirigindo a
  ele ("'Você está fazendo o quê?!', ele pergunta"), até 3 turnos seguidos;
- quem a ação de um jogador **atinge ou chama** (o personagem de outro
  jogador, pelo primeiro nome ou pelo nome de quem o joga: "MATO Guga" vira
  "MATO baba") **responde** em seguida; depois a ordem continua de onde estava;
- atacar o personagem de outro jogador rola dado e, acertando, fere (Vida −2,
  −3 num crítico), mas não mata nem desmaia ninguém: o que acontece com ele
  depois quem decide é o jogador dele.

A abertura fala com o grupo ("Você e Rin chegam" vira "Vocês chegam").

```bash
python interface_grafica.py --backend mock --partida-rapida --estilo terror --mesa 3   # mesa sorteada, sem modelo
python servidor_mesa.py --estilo cyberpunk     # só a página da mesa, com o modelo simulado (http://localhost:8765)
python servidor_mesa.py --internet tunel       # a mesma página de teste, também pela internet (precisa do cloudflared)
```

Garantido por testes (`test_mesa.py`, `test_mesa_de_10_10.py`, `test_servidor_mesa.py`, `test_pagina_da_mesa.py`,
`test_interface.py`): com **um** jogador, a mesa manda ao modelo os mesmos prompts e
chega aos mesmos turnos que o Agente v4, o do jogo (seis modelos de bancada e o simulado, nos
três estilos); com vários, as regras valem por personagem; o texto de um jogador chega
ao modelo numa linha só e com no máximo 400 caracteres, e a página nunca o trata como
HTML. Pela internet (`test_internet_da_mesa.py`): o túnel com um programa que imita a
saída do cloudflared, o UPnP com um roteador simulado (porta ocupada, roteador que só
aceita encaminhamento sem prazo, CGNAT) e o limite de códigos errados por quem está do
outro lado do túnel. **Não medido:** a narração de um modelo de verdade com vários
personagens na cena, celulares de verdade (a página foi conferida no Chromium), o aviso
do firewall do Windows, um túnel de verdade (depende da Cloudflare e da conexão) e um
roteador de verdade (muitos vêm com o UPnP desligado).

## Gerar um .exe (Windows)

Dá para empacotar a interface gráfica num único `.exe`, sem precisar
instalar Python na máquina de quem for abrir — útil para levar para a
apresentação. Duas ressalvas importantes: o `.exe` empacota **o app**,
não o Ollama nem o modelo — quem for rodar o `.exe` ainda precisa do
Ollama instalado e rodando à parte; e não testei o build aqui (o
PyInstaller gera um `.exe` só quando rodado *dentro* do Windows, não
dá para gerar de fora).

Com dois cliques em `gerar_exe.bat` (no Windows, na pasta do projeto já extraída do `.zip`: aberto de dentro
do `.zip`, o Windows copia só o `.bat` para uma pasta temporária, sem o `requirements.txt`), ou à mão:

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name CallMeMaster --icon icone.ico interface_grafica.py
```

O executável aparece em `dist\CallMeMaster.exe`; aberto com dois cliques, mostra a tela de escolha de modelo. `--windowed` evita
abrir um console atrás da janela; tirem essa opção numa primeira
tentativa se quiserem ver mensagens de erro do próprio Python enquanto
ajustam o build. Se o `.exe` reclamar de módulo faltando, rodem
`pyinstaller --onefile --windowed --hidden-import <nome_do_módulo> ...`
com o nome que aparecer no erro.

## Onde buscar o corpus

O `corpus/estilo.jsonl` (para o fine-tuning real) e os exemplos de
estilo por *prompting* (acima) precisam de texto de domínio público no
gênero-alvo. Duas opções:

- **Em português — recomendado, já que o GM narra em português:**
  *Noite na Taverna* (1855), de Álvares de Azevedo. É uma obra
  fundadora do gótico/terror na literatura brasileira — cinco homens
  reunidos numa taverna contam histórias macabras — e está em domínio
  público (o autor morreu em 1852). Procurem "Noite na Taverna Álvares
  de Azevedo texto completo" no [Domínio Público](
  http://www.dominiopublico.gov.br) (portal do governo federal) ou na
  Wikisource em português. É tematicamente bem próximo do exemplo que
  já usamos no TCC (a cena da taverna), mas é terror gótico, não
  "cósmico" no sentido lovecraftiano estrito — vale decidir se topam
  ampliar a definição do gênero-alvo para isso.
- **Em inglês — mais fiel ao "terror cósmico" citado no TCC:** contos
  de H. P. Lovecraft anteriores a 1929, em domínio público nos EUA, via
  [Project Gutenberg](https://www.gutenberg.org). Atenção: o
  fine-tuning (ou os exemplos de estilo) ficam em inglês — para um GM
  que narra em português, isso significa transferir o estilo em um
  idioma e gerar no outro, o que é uma limitação a mais para discutir
  no texto do TCC (traduções de Lovecraft já publicadas normalmente têm
  copyright próprio, então não podem ser usadas como corpus).

## Avaliação (Fase 4)

- **Roteiros curtos** (`avaliar.py`): taverna, memória, dados, praça, decisões avulsas e, depois da Rodada 14, o
  confronto; cada um com N repetições por modelo, um registro por turno em `resultados/` (`.jsonl`) e um resumo
  (`.md`). **Partida longa** (`autojogar.py`): 40 turnos com um jogador roteirizado.
- **Comparação** (`comparar_agentes.py`): tabelas por série (agente × rodada), com o teste exato de Fisher.
- **Rodadas**: `rodada13.bat`, `rodada14.bat` e `rodada15.bat` rodam tudo e comparam com as rodadas anteriores;
  `rodada16.bat` coleta o que falta (Cyberpunk, mesa com dois jogadores, versão final no 8B).
- **Sem modelo**: `garantias.py` (as doze garantias com os seis modelos simulados), os *replays*
  (`analisar_registros.py`, `replay_v3.py`, `replay_v4.py`) e os testes (`testes/`, com a trava de equivalência e a
  trava do TCC).
- **Estilo** (`avaliar_estilo.py`): estilometria; o teste cego com avaliadores humanos não foi aplicado.

## Próximos passos sugeridos

1. Ampliar os verbos de reação que `_NPC_AGE` reconhece (puxar, segurar, empurrar; Rodada 15, praça) num agente
   novo, sem mexer no v1/v2 travados, e medir de novo.
2. Repetir as medições em modelos de outras famílias.
3. Avaliar a narração com jogadores reais, em partidas livres (a Rodada 16 mediu a mesa e o Cyberpunk só com
   jogadores roteirizados).
4. Ampliar a leitura da fala pelo personagem de outro jogador na mesa (verbo a mais de seis palavras do nome,
   "acrescenta", "adiciona", falas sem verbo depois de uma frase sobre o colega; Rodada 16) e medir de novo.
5. Ampliar o *corpus* de Espada e Feitiçaria (contos de Robert E. Howard em domínio público) e treinar de novo os
   adaptadores, usando-os só na redação da cena.
