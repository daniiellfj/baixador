@echo off
chcp 65001 >nul
title Desinstalar - Baixador YouTube
set "APP=%LOCALAPPDATA%\BaixadorYouTube"
echo Isto remove o Baixador YouTube, os atalhos e a inicializacao automatica.
echo Os arquivos que voce baixou ^(Downloads\Baixador YouTube^) continuam onde estao.
echo.
choice /c SN /m "Desinstalar agora"
if errorlevel 2 exit /b 0
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' or Name='python.exe'\" | Where-Object { $_.CommandLine -like '*BaixadorYouTube*.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }" >nul 2>nul
powershell -NoProfile -ExecutionPolicy Bypass -File "%APP%\atalhos.ps1" -App "%APP%" -Remove
echo Desinstalado.
timeout /t 2 >nul
cd /d "%TEMP%" & rd /s /q "%APP%" & exit
