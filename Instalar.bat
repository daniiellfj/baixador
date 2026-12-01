@echo off
chcp 65001 >nul
setlocal
title Instalador - Baixador YouTube
set "SRC=%~dp0app"
set "APP=%LOCALAPPDATA%\BaixadorYouTube"

echo.
echo  ==============================================
echo    BAIXADOR YOUTUBE - instalacao
echo  ==============================================
echo.

if not exist "%SRC%\server.py" (
  echo Extraia o ZIP inteiro antes de rodar o instalador.
  pause & exit /b 1
)

echo [1/5] Procurando o Python...
set "PYEXE="
call :findpy
if defined PYEXE goto havepy
echo       Python nao encontrado. Instalando pelo winget ^(pode pedir confirmacao^)...
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PYEXE call :findpy
if defined PYEXE goto havepy
echo.
echo Nao consegui instalar o Python sozinho.
echo Instale em https://www.python.org/downloads/ ^(marque "Add python.exe to PATH"^) e rode este instalador de novo.
pause & exit /b 1

:havepy
echo       OK: %PYEXE%

echo [2/5] Parando versao anterior, se houver...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' or Name='python.exe'\" | Where-Object { $_.CommandLine -like '*BaixadorYouTube*.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>nul

echo [3/5] Copiando arquivos para %APP% ...
if not exist "%APP%" mkdir "%APP%"
copy /y "%SRC%\server.py"       "%APP%\" >nul
copy /y "%SRC%\app.py"          "%APP%\" >nul
copy /y "%SRC%\updater.py"      "%APP%\" >nul
copy /y "%SRC%\version.json"    "%APP%\" >nul
if exist "%APP%\skip_version" del "%APP%\skip_version"
copy /y "%SRC%\index.html"      "%APP%\" >nul
copy /y "%SRC%\icon.ico"        "%APP%\" >nul
copy /y "%SRC%\atalhos.ps1"     "%APP%\" >nul
copy /y "%SRC%\Desinstalar.bat" "%APP%\" >nul

echo [4/5] Instalando yt-dlp, gallery-dl, ffmpeg e a janela do programa ^(1 a 2 minutos na primeira vez^)...
if not exist "%APP%\venv\Scripts\pythonw.exe" "%PYEXE%" -m venv "%APP%\venv"
if not exist "%APP%\venv\Scripts\pythonw.exe" (
  echo Nao consegui criar o ambiente Python.
  pause & exit /b 1
)
"%APP%\venv\Scripts\python.exe" -m pip install --upgrade --quiet --disable-pip-version-check yt-dlp gallery-dl imageio-ffmpeg pywebview pillow
if errorlevel 1 (
  echo Falha ao instalar as dependencias. Verifique a internet e rode de novo.
  pause & exit /b 1
)

echo [5/5] Criando atalhos e inicializacao automatica...
powershell -NoProfile -ExecutionPolicy Bypass -File "%APP%\atalhos.ps1" -App "%APP%"

start "" "%APP%\venv\Scripts\pythonw.exe" "%APP%\app.py"

echo.
echo  Pronto! O Baixador ja esta aberto na janela dele.
echo  - Atalho na Area de Trabalho e no Menu Iniciar: "Baixador YouTube"
echo  - O servidor liga sozinho toda vez que o Windows iniciar
echo  - Arquivos baixados: %USERPROFILE%\Downloads\Baixador YouTube
echo.
pause
exit /b 0

:findpy
for /f "delims=" %%i in ('py -3.12 -c "import sys;print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
if defined PYEXE exit /b 0
for /f "delims=" %%i in ('py -3.13 -c "import sys;print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
if defined PYEXE exit /b 0
for /f "delims=" %%i in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
if defined PYEXE exit /b 0
for /f "delims=" %%i in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "PYEXE=%%i"
exit /b 0
