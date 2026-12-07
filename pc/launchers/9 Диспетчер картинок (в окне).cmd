@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\python.exe"
echo Диспетчер картинок в этом окне (для проверки). Остановить: Ctrl+C или закрыть окно.
echo При остановке свой ComfyUI тоже выгружается.
"%PY%" ".\images\comfy_gate.py"
pause
