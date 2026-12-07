@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Выгружаю всё: Ollama (модели и задачу "Botty Ollama"), Botty Status, ComfyUI и диспетчер картинок, Docker Desktop с контейнерами, WSL, Tailscale.
echo ВНИМАНИЕ: после этого Open WebUI недоступен с iPhone (Tailscale выключен) до ярлыка 13.
echo Ollama останавливается: агент "ПК" в HA и большая модель в диспетчере Botty Home недоступны до ярлыка 13.
echo Botty Status (агент состояния ПК для Botty Home) останавливается: на дашборде HA ПК будет "недоступен" до ярлыка 13.
choice /c YN /m "Продолжить"
if errorlevel 2 exit /b
powershell -NoProfile -ExecutionPolicy Bypass -File ".\open-webui\tools\stack-power.ps1" -Mode AllOff
pause
