@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Перезапуск Ollama через задачу "Botty Ollama" (Botty Home несколько секунд без модели).
echo Помогает при "CUDA error" в чате. Настройки не меняются.
choice /c YN /m "Продолжить"
if errorlevel 2 exit /b
powershell -NoProfile -ExecutionPolicy Bypass -Command "Stop-ScheduledTask -TaskName 'Botty Ollama' -ErrorAction SilentlyContinue; Get-Process ollama,'ollama app',llama-server -ErrorAction SilentlyContinue | Stop-Process -Force; Start-Sleep 2; Start-ScheduledTask -TaskName 'Botty Ollama'; Start-Sleep 5; try { 'Ollama ' + (Invoke-RestMethod http://127.0.0.1:11434/api/version).version + ' OK' } catch { 'Ollama не ответила, подождите и запустите 2 Проверить всё' }"
pause
