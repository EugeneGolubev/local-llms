@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Выгружаю всё: модели Ollama, Botty Status, ComfyUI и диспетчер картинок, Docker Desktop с контейнерами, WSL, Tailscale.
echo ВНИМАНИЕ: после этого Open WebUI недоступен с iPhone (Tailscale выключен) до ярлыка 13.
echo Ollama остается запущенной для Botty Home, при следующем запросе модель загрузится заново.
echo Botty Status (агент состояния ПК для Botty Home) останавливается: на дашборде HA ПК будет "недоступен" до ярлыка 13.
choice /c YN /m "Продолжить"
if errorlevel 2 exit /b
powershell -NoProfile -ExecutionPolicy Bypass -File ".\open-webui\tools\stack-power.ps1" -Mode AllOff
pause
