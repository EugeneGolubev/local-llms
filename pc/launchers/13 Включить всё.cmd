@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Включаю всё обратно: Tailscale, Ollama, Botty Status, Docker Desktop, контейнеры, диспетчер картинок. 1-3 минуты.
powershell -NoProfile -ExecutionPolicy Bypass -File ".\open-webui\tools\stack-power.ps1" -Mode AllOn
pause
