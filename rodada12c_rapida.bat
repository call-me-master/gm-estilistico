@echo off
REM Rodada 12c rapida - mede SO o Agente v2 depois das correcoes da Rodada 12b (cerca de 15 a 20 min no llama3.2:3b).
REM O v1 nao mudou: os resultados dele sao copiados de resultados\rodada12 para a comparacao.
REM Uso:  rodada12c_rapida.bat                (llama3.2:3b)
REM       rodada12c_rapida.bat qwen2.5:7b     (outro modelo: ai rode antes o rodada12_rapida.bat com ele)
setlocal
set R=resultados\rodada12c
set V1=resultados\rodada12
set M=%1
if "%M%"=="" set M=llama3.2:3b
set T=--temperatura 0.5
if not exist %R% mkdir %R%

for %%C in (decisoes taverna memoria praca longa_terror) do (
  if exist %V1%\%%C_v1 xcopy /E /I /Y /Q %V1%\%%C_v1 %R%\%%C_v1 >nul
)
python garantias.py --saida %R%\garantias.md
echo === decisoes avulsas - agente v2 ===
python avaliar.py --agente v2 --cenario decisoes --modelos %M% --repeticoes 2 %T% --saida %R%\decisoes_v2
echo === taverna - agente v2 ===
python avaliar.py --agente v2 --cenario taverna --modelos %M% --repeticoes 5 %T% --saida %R%\taverna_v2
echo === memoria - agente v2 ===
python avaliar.py --agente v2 --cenario memoria --modelos %M% --repeticoes 5 %T% --saida %R%\memoria_v2
echo === praca - agente v2 ===
python avaliar.py --agente v2 --cenario praca --modelos %M% --repeticoes 3 %T% --saida %R%\praca_v2
echo === partida longa de terror - agente v2 ===
python autojogar.py --agente v2 --modelo %M% --estilo terror --repeticoes 1 %T% --saida %R%\longa_terror_v2
python comparar_agentes.py %R% --saida %R%\comparacao.md
echo.
echo Pronto. Compacte a pasta %R% e envie.
endlocal
