@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Выключаю Docker Desktop (Open WebUI, голос) и WSL, чтобы освободить память.
echo Open WebUI будет недоступен, в том числе с iPhone. Обратно: ярлык 13 или просто запустить Docker Desktop.
choice /c YN /m "Продолжить"
if errorlevel 2 exit /b
powershell -NoProfile -ExecutionPolicy Bypass -File ".\open-webui\tools\stack-power.ps1" -Mode DockerOff
pause
