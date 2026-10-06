@echo off
REM Rodada 12 - Agente v1 x Agente v2, nos mesmos modelos, roteiros e temperatura (0,5, a do jogo).
REM (Roteiro com que a Rodada 12 completa foi medida, em 05-06/10/2026. O v2 de hoje ja tem as correcoes
REM posteriores: para medir a versao atual e comparar com aquela rodada, use rodada13.bat.)
REM Uso:  rodada12.bat                          (llama3.2:3b e llama3:latest)
REM       rodada12.bat gemma3:4b qwen2.5:7b     (outros modelos ja baixados no Ollama)
REM Roda um modelo inteiro de cada vez (o primeiro termina antes de o segundo comecar): pode parar
REM quando quiser e mandar o que ja saiu. Tudo fica em resultados\rodada12.
setlocal
set R=resultados\rodada12
set MODELOS=%*
if "%MODELOS%"=="" set MODELOS=llama3.2:3b llama3:latest
set T=--temperatura 0.5
if not exist %R% mkdir %R%

echo === garantias com modelos simulados (segundos, sem GPU) ===
python garantias.py --saida %R%\garantias.md

for %%M in (%MODELOS%) do (
  echo.
  echo ############ MODELO %%M ############
  for %%A in (v1 v2) do (
    echo === %%M - decisoes avulsas - agente %%A ===
    python avaliar.py --agente %%A --cenario decisoes --modelos %%M --repeticoes 5 %T% --saida %R%\decisoes_%%A
    echo === %%M - taverna - agente %%A ===
    python avaliar.py --agente %%A --cenario taverna --modelos %%M --repeticoes 10 %T% --saida %R%\taverna_%%A
    echo === %%M - memoria - agente %%A ===
    python avaliar.py --agente %%A --cenario memoria --modelos %%M --repeticoes 10 %T% --saida %R%\memoria_%%A
    echo === %%M - praca - agente %%A ===
    python avaliar.py --agente %%A --cenario praca --modelos %%M --repeticoes 5 %T% --saida %R%\praca_%%A
    echo === %%M - dados - agente %%A ===
    python avaliar.py --agente %%A --cenario dados --modelos %%M --repeticoes 5 %T% --saida %R%\dados_%%A
  )
  for %%A in (v1 v2) do (
    echo === %%M - partida longa de terror - agente %%A ===
    python autojogar.py --agente %%A --modelo %%M --estilo terror --repeticoes 2 %T% --saida %R%\longa_terror_%%A
    echo === %%M - partida longa de fantasia - agente %%A ===
    python autojogar.py --agente %%A --modelo %%M --estilo fantasia --repeticoes 2 %T% --saida %R%\longa_fantasia_%%A
  )
  python comparar_agentes.py %R% --saida %R%\comparacao.md
)

echo.
echo TERMINOU. A tabela esta em %R%\comparacao.md. Compacte a pasta %R% e envie.
pause
