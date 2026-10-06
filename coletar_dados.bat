@echo off
REM Rodada 10 - coleta de dados para o TCC (Agente v1, o das Rodadas 1 a 11). Rode DEPOIS que o autojogar atual terminar.
REM Cada bloco grava numa pasta propria dentro de resultados\rodada10.
REM Ordem: do mais importante/rapido para o mais demorado (pode parar a qualquer momento).
set R=resultados\rodada10

echo === 1/8 praca: antes x depois das regras de cena ===
python avaliar.py --agente v1 --cenario praca --modelos llama3.2:3b llama3:latest --repeticoes 5 --saida %R%\praca_com
python avaliar.py --agente v1 --cenario praca --sem-regras-de-cena --modelos llama3.2:3b llama3:latest --repeticoes 5 --saida %R%\praca_sem

echo === 2/8 taverna com a versao final (10 repeticoes) ===
python avaliar.py --agente v1 --cenario taverna --modelos llama3.2:3b llama3:latest --repeticoes 10 --saida %R%\taverna

echo === 3/8 memoria com e sem memoria longa (10 repeticoes) ===
python avaliar.py --agente v1 --cenario memoria --modelos llama3.2:3b llama3:latest --repeticoes 10 --saida %R%\memoria_com
python avaliar.py --agente v1 --cenario memoria --sem-memoria-longa --modelos llama3.2:3b llama3:latest --repeticoes 10 --saida %R%\memoria_sem

echo === 4/8 dados com a versao final (10 repeticoes) ===
python avaliar.py --agente v1 --cenario dados --modelos llama3.2:3b llama3:latest --repeticoes 10 --saida %R%\dados

echo === 5/8 partida longa, terror e fantasia, llama3 ===
python autojogar.py --agente v1 --modelo llama3:latest --estilo terror --repeticoes 2 --saida %R%\longa_terror_llama3
python autojogar.py --agente v1 --modelo llama3:latest --estilo fantasia --repeticoes 2 --saida %R%\longa_fantasia_llama3

echo === 6/8 partida longa, terror e fantasia, llama3.2 ===
python autojogar.py --agente v1 --modelo llama3.2:3b --estilo terror --repeticoes 2 --saida %R%\longa_terror_llama32
python autojogar.py --agente v1 --modelo llama3.2:3b --estilo fantasia --repeticoes 2 --saida %R%\longa_fantasia_llama32

echo === 7/8 praca com os LoRAs (as regras seguram o modelo ajustado?) ===
python avaliar.py --agente v1 --cenario praca --modelos gm-fantasia-3b:latest --repeticoes 5 --saida %R%\praca_lora

echo === 8/8 taverna com os LoRAs e a regra de morte nova ===
python avaliar.py --agente v1 --cenario taverna --modelos gm-terror-3b:latest gm-fantasia-3b:latest --repeticoes 5 --saida %R%\taverna_lora

echo.
echo TERMINOU. Compacte a pasta resultados\rodada10 e envie.
pause
