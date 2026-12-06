@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ===== open-webui =====
docker logs open-webui --tail 40 2>&1
echo.
echo ===== speaches =====
docker logs speaches --tail 40 2>&1
echo.
echo ===== ollama =====
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-Content -Tail 40 -Encoding UTF8 (Join-Path $env:USERPROFILE 'botty-ollama\ollama-serve.log')"
pause
