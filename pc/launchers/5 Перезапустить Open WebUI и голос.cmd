@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Перезапуск контейнеров open-webui и speaches (чаты и настройки сохраняются)...
docker compose -f ".\open-webui\docker-compose.yml" up -d
docker compose -f ".\open-webui\docker-compose.yml" restart
docker ps --format "{{.Names}}  {{.Status}}"
pause
