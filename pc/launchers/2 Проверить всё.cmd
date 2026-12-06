@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Проверка всего стека (только чтение)...
powershell -NoProfile -ExecutionPolicy Bypass -File ".\open-webui\tools\check-stack.ps1"
pause
