@echo off
REM Rodada 12 rapida - primeira leitura do Agente v1 x v2 com UM modelo (cerca de 30 a 40 min no llama3.2:3b).
REM Uso:  rodada12_rapida.bat                 (llama3.2:3b)
REM       rodada12_rapida.bat qwen2.5:7b      (outro modelo ja baixado no Ollama)
setlocal
set R=resultados\rodada12
set M=%1
if "%M%"=="" set M=llama3.2:3b
set T=--temperatura 0.5
if not exist %R% mkdir %R%

echo === garantias com modelos simulados (segundos, sem GPU) ===
python garantias.py --saida %R%\garantias.md

for %%A in (v1 v2) do (
  echo === decisoes avulsas - agente %%A ===
  python avaliar.py --agente %%A --cenario decisoes --modelos %M% --repeticoes 2 %T% --saida %R%\decisoes_%%A
  echo === taverna - agente %%A ===
  python avaliar.py --agente %%A --cenario taverna --modelos %M% --repeticoes 5 %T% --saida %R%\taverna_%%A
  echo === memoria - agente %%A ===
  python avaliar.py --agente %%A --cenario memoria --modelos %M% --repeticoes 5 %T% --saida %R%\memoria_%%A
  echo === praca - agente %%A ===
  python avaliar.py --agente %%A --cenario praca --modelos %M% --repeticoes 3 %T% --saida %R%\praca_%%A
)
for %%A in (v1 v2) do (
  echo === partida longa de terror - agente %%A ===
  python autojogar.py --agente %%A --modelo %M% --estilo terror --repeticoes 1 %T% --saida %R%\longa_terror_%%A
)
python comparar_agentes.py %R% --saida %R%\comparacao.md

echo.
echo TERMINOU. A tabela esta em %R%\comparacao.md. Compacte a pasta %R% e envie.
pause
