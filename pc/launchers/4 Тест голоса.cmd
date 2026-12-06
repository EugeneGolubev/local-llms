@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Тест озвучки и распознавания, файлы в voice-samples\ ...
powershell -NoProfile -ExecutionPolicy Bypass -File ".\open-webui\tools\voice-test.ps1"
pause
