@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\python.exe"
echo Освобождаю видеокарту: выгружаю ComfyUI, запущенный диспетчером картинок...
echo (ComfyUI Desktop, если открыт, не трогается)
"%PY%" ".\images\comfy_gate.py" --release
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
pause
