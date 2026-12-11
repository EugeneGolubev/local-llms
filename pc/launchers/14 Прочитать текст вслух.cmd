@echo off
cd /d "%~dp0"
py -3 ".\open-webui\tools\read_aloud.py" --ask %*
pause
