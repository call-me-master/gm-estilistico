@echo off
REM Rodada 14 - mede o Agente v4 (Mestre de mesa) e compara com o v2 e o v3 da Rodada 13
REM (registros em dados_avaliacao\rodada13).
REM
REM   rodada14.bat                       llama3.2:3b, so o v4 (cerca de 1 h)
REM   rodada14.bat --rapida              menos repeticoes (cerca de 25 min)
REM   rodada14.bat --com-v2              roda tambem o v2, na mesma sessao
REM   rodada14.bat --modelos llama3:latest --com-v2   outro modelo
REM
REM Cada execucao grava numa pasta nova (resultados\rodada14_DATA_HORA). No fim, compacte a pasta inteira e envie.
python rodada14.py %*
pause
