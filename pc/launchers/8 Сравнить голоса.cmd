@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Сравнение голосов: Piper и kokoro-ru, 10 фраз, файлы в voice-samples\compare\ ...
echo Нужны контейнеры open-webui, speaches и kokoro-ru. Занимает 2-4 минуты.
docker cp ".\open-webui\tools\tts_compare.py" open-webui:/tmp/tts_compare.py
docker exec -e PYTHONIOENCODING=utf-8 open-webui python /tmp/tts_compare.py > tts-compare.txt
type tts-compare.txt
if exist voice-samples\compare rmdir /s /q voice-samples\compare
docker cp open-webui:/tmp/tts-compare ".\voice-samples\compare"
echo.
echo Результат: tts-compare.txt, файлы для прослушивания: voice-samples\compare
pause
