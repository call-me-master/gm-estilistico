@echo off
REM Rodada 15 - mede a versao final (Agente v4) com o modelo de verdade e compara com as Rodadas 13 e 14
REM (registros em dados_avaliacao). Inclui o roteiro novo do confronto (perguntas, tiros, revista e recarga).
REM
REM   rodada15.bat                       llama3.2:3b (cerca de 1 h 10 min)
REM   rodada15.bat --rapida              menos repeticoes (cerca de 30 min)
REM   rodada15.bat --com-v2              roda tambem o v2 em todos os roteiros curtos
REM   rodada15.bat --modelos llama3:latest   outro modelo
REM   rodada15.bat --continuar resultados\rodada15_DATA_HORA   retoma uma execucao que parou no meio
REM
REM Cada execucao grava numa pasta nova (resultados\rodada15_DATA_HORA). No fim, compacte a pasta inteira e envie.
python rodada15.py %*
pause
