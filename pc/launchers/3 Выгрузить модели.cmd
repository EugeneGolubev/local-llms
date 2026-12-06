@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Выгружаю модели Ollama и Speaches из памяти...
powershell -NoProfile -ExecutionPolicy Bypass -File ".\open-webui\tools\unload-models.ps1"
pause
