@echo off
REM Rodada 16 - coleta o que o TCC ainda nao mediu com um modelo de verdade:
REM   1. o estilo Cyberpunk (agente do jogo v4 e linha de base v1): roteiros curtos e partidas longas
REM   2. a mesa com dois jogadores, nos tres estilos
REM   3. a Rodada 15 inteira no modelo maior (llama3:latest, 8B)
REM
REM   rodada16.bat                     tudo (estimativa: 1 h 30 no llama3.2:3b e 4 a 5 h no llama3:latest)
REM   rodada16.bat --sem-grande        so as partes 1 e 2 (cerca de 1 h 30)
REM   rodada16.bat --so-grande         so a parte 3 (4 a 5 h)
REM   rodada16.bat --rapida            menos repeticoes, para uma primeira leitura (cerca de metade do tempo)
REM   rodada16.bat --continuar resultados\rodada16_DATA_HORA   retoma o que parou (repita as mesmas opcoes)
REM
REM Antes: deixe o Ollama aberto com os dois modelos baixados (ollama pull llama3.2:3b e ollama pull llama3).
REM No fim, a pasta vira um .zip (o caminho aparece na tela): envie esse arquivo.
python rodada16.py %*
pause
