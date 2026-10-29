@echo off
REM Gera o executavel do jogo: dist\CallMeMaster.exe (a interface inteira num arquivo so).
REM Rode no Windows, na pasta do projeto ja extraida do .zip (dois cliques neste arquivo).
REM
REM O .exe leva o jogo, nao o Ollama nem o modelo: a maquina que abrir o jogo precisa do Ollama
REM instalado e do modelo baixado (ollama pull llama3.2:3b). O proprio jogo tambem oferece instalar os dois.
REM A primeira geracao leva alguns minutos.
cd /d "%~dp0"
if not exist "requirements.txt" goto fora
if not exist "interface_grafica.py" goto fora
if exist ".venv\Scripts\python.exe" (set "PY=.venv\Scripts\python.exe") else (set "PY=python")
"%PY%" -m pip install --upgrade pyinstaller -r requirements.txt
if errorlevel 1 goto erro
"%PY%" -m PyInstaller --noconfirm --clean --onefile --windowed --name CallMeMaster --icon icone.ico interface_grafica.py
if errorlevel 1 goto erro
echo.
echo Pronto: %CD%\dist\CallMeMaster.exe
pause
exit /b 0
:fora
echo [erro] Esta pasta nao tem os arquivos do projeto (requirements.txt e interface_grafica.py):
echo   %CD%
echo Se o gerar_exe.bat foi aberto de dentro do .zip, o Windows copiou so ele para uma pasta temporaria.
echo Extraia o zip antes (botao direito no gm_estilistico_prototipo.zip ^> Extrair tudo) e de dois
echo cliques no gerar_exe.bat da pasta extraida, a mesma que tem o requirements.txt.
pause
exit /b 1
:erro
echo.
echo [erro] A geracao parou. Copie as ultimas linhas acima e mande na conversa.
pause
exit /b 1
