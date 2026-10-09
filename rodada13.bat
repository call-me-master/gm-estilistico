@echo off
REM Rodada 13 - mede o Agente v2 de agora e compara com a Rodada 12 (registros em dados_avaliacao\rodada12).
REM
REM   rodada13.bat                                  llama3.2:3b e llama3:latest, so o v2 (cerca de 4 h 30)
REM   rodada13.bat --modelos llama3.2:3b            um modelo so (cerca de 45 min)
REM   rodada13.bat --rapida --modelos llama3.2:3b   menos repeticoes (cerca de 20 min)
REM   rodada13.bat --modelos gemma3:4b --com-v1     modelo NOVO: roda tambem o Agente v1 nele
REM   rodada13.bat --com-v3 --sem-plateia --modelos llama3.2:3b   v2 e v3 (memoria do mundo) lado a lado
REM   rodada13.bat --api NOME --url-api https://.../v1    modelo online (a chave vai em GM_API_KEY)
REM
REM Cada execucao grava numa pasta nova (resultados\rodada13_DATA_HORA). Pode parar quando quiser:
REM a comparacao e refeita a cada modelo. No fim, compacte a pasta inteira e envie.
python rodada13.py %*
pause
