# Проверки и замеры (все этапы)

Как самому проверить, что всё работает: после перезагрузки ПК, обновления Docker, Open WebUI, Speaches, Tailscale или Ollama, и после отката. Ничего не устанавливает и не меняет.

Для частых действий есть ярлыки `.cmd` в корне папки проекта — [pc/launchers](../pc/launchers/README.md). Все команды ниже — PowerShell на ПК из папки проекта (`AI Projects\Local LLM`). Скрипты лежат в `open-webui\tools\` (в репозитории — [pc/open-webui/tools](../pc/open-webui/tools)). Запуск скриптов: `powershell -ExecutionPolicy Bypass -File <скрипт>`.

Формат каждого пункта: **зачем**, **подготовка**, **команда**, **норма**, **если не так**.

## 0. Быстро: весь стек одной командой

```powershell
powershell -ExecutionPolicy Bypass -File .\open-webui\tools\check-stack.ps1
```

Печатает OK / WARN / FAIL по пунктам 1–5 ниже: переменные Ollama, контейнеры и их порты (только `127.0.0.1`), health Open WebUI и Speaches, модели Speaches, Tailscale (подключен, serve на Open WebUI, Funnel выключен, HTTPS отвечает), Botty Home на ПК (задачи «Botty Ollama» и «Botty Status», агент состояния `http://127.0.0.1:8300/health`), видеопамять.

Пункт **Botty Home** дает только OK или WARN: это компоненты соседнего проекта, итог «ошибок N» они не меняют. После ярлыка 12 WARN по обеим задачам и по `/health` — норма (Ollama и агент состояния остановлены), как и FAIL «Ollama API не отвечает» в пункте Ollama; после ярлыка 13 должно быть OK. Другие задачи `Botty*`, если появятся, печатаются строкой «еще задача».

С ключом `-WaitUnload` дополнительно ждет 6 минут без запросов и проверяет, что Ollama и Whisper выгрузились из памяти (не пользуйтесь чатом и голосом в это время).

**Норма:** «Итог: все проверки прошли». Переменные Ollama читаются из `%USERPROFILE%\botty-ollama\ollama.env` (Ollama запускает задача «Botty Ollama»), затем из окружения Windows; ожидаются `OLLAMA_KEEP_ALIVE=5m`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_CONTEXT_LENGTH=8192`.

Адрес ПК в tailnet скрыт; показать — ключ `-ShowAddress` (вывод с ним не публиковать).

## 1. Ollama (этап 1)

- **Зачем:** чат не отвечает или отвечает медленно.
- **Команды:**
  ```powershell
  curl.exe -s http://127.0.0.1:11434/api/version
  ollama ps
  ollama list
  ```
- **Норма:** версия печатается; в `ollama ps` при активном чате одна модель, `100% GPU`, контекст 8192; через 5 минут простоя список пуст.
- **Если не так:** Ollama стартует при входе в Windows — проверить значок в трее. `xx% CPU / yy% GPU` значит модель не влезла в видеопамять: проверить, не занята ли VRAM чем-то еще (`nvidia-smi`).
- **В чате `llama-server process has terminated: exit status 0xc0000409 ... CUDA error: shared object initialization failed`** (случай 2026-12-06 с Gemma 26B): процесс Ollama после долгой работы попал в сбойное состояние CUDA, падала загрузка одной модели (flash attention), другие грузились. Видеокарта, драйвер и настройки были в порядке. Лог: `%USERPROFILE%\botty-ollama\ollama-serve.log`. Лечится перезапуском Ollama (она часть Botty Home — Botty без модели несколько секунд): остановить задачу «Botty Ollama», процессы `ollama.exe` и `llama-server.exe`, затем `Start-ScheduledTask "Botty Ollama"`; настройки не менять. Если будет повторяться — отдельное решение о выключении flash attention для модели.
- **Связь Open WebUI → Ollama:**
  ```powershell
  docker exec open-webui python -c "import urllib.request,json;print([m['name'] for m in json.load(urllib.request.urlopen('http://host.docker.internal:11434/api/tags'))['models']])"
  ```
  Норма: список моделей Ollama.
- **Botty Home не задет:** диспетчер и HA на berry отвечают как раньше (проверка — в репозитории Botty Home).

## 2. Open WebUI (этапы 1–2)

- **Зачем:** страница не открывается, нет моделей или пресетов.
- **Команды:**
  ```powershell
  docker ps -a --format "{{.Names}}`t{{.Status}}`t{{.Ports}}"
  curl.exe -s -o NUL -w "%{http_code}`n" http://127.0.0.1:8080/health
  ```
- **Норма:** `open-webui` Up (healthy), порт `127.0.0.1:8080->8080/tcp`; код `200`.
- **Если не так:** `docker compose -f .\open-webui\docker-compose.yml up -d`, потом `docker logs open-webui --tail 50`.
- **Руками:** войти, в списке моделей — пресеты из [presets.json](../pc/open-webui/presets.json), `botty-pc` скрыт. Написать «Привет» любой модели — ответ приходит.
- **Замер токенов запроса** (если модели с размышлениями перестали успевать отвечать): после короткого вопроса посмотреть в логе Ollama или в информации об ответе (значок «i» под ответом) `prompt_eval_count`. Норма ~3 350 токенов; ~7 500 значит снова включились встроенные инструменты/память (см. [pc/open-webui/README.md](../pc/open-webui/README.md)).

## 3. Доступ через Tailscale (этап 3)

- **Зачем:** не открывается с iPhone, или проверить, что ничего не торчит наружу.
- **Команды:**
  ```powershell
  tailscale status
  tailscale serve status
  tailscale funnel status
  ```
- **Норма:** ПК и iPhone в списке; serve: `https://<имя-пк>.<tailnet>.ts.net` → `http://127.0.0.1:8080`; Funnel не включен.
- **Ничего лишнего наружу:**
  - Open WebUI по LAN-адресу ПК (`http://<LAN-IP-ПК>:8080` с другого устройства) не открывается.
  - Ollama через Tailscale (`http://<имя-пк>:11434` с iPhone) не открывается.
  - На роутере нет проброшенных портов.
- **С iPhone:** выключить Wi-Fi (мобильная сеть), включить Tailscale, открыть PWA — вход и чат работают.
- **Если не так:** `tailscale serve --bg http://127.0.0.1:8080`; подробности и откат — [pc/tailscale/README.md](../pc/tailscale/README.md).

## 4–5. Голос: распознавание и озвучка

Подробно, с замерами и откатом — [pc/open-webui/VOICE.md](../pc/open-webui/VOICE.md). Коротко:

| Что | Команда | Норма |
|---|---|---|
| Speaches жив | `curl.exe -s http://127.0.0.1:8000/health` | `OK` |
| Тест + замеры TTS/STT | `powershell -ExecutionPolicy Bypass -File .\open-webui\tools\voice-test.ps1` | текст совпадает, TTS < 1 с, STT ~4 с (первый ~6 с) |
| Open WebUI видит Speaches | раздел B в VOICE.md | `b'OK'` |
| Настройки Audio в базе | раздел C в VOICE.md | engine `openai`, URL `http://speaches:8000/v1` |
| Сквозной тест как в Open WebUI | раздел D в VOICE.md | `TTS bytes …`, `STT {"text": …}` |
| Офлайн | `docker exec speaches printenv HF_HUB_OFFLINE` | `1` |
| Язык распознавания | `stt_language.py` (VOICE.md, «Язык распознавания») | `ru` |
| Русская речь латиницей | Settings → Audio → Language | `ru`, не пусто |
| Подбор потоков Whisper | `stt-threads-bench.ps1 -Threads 0,12,8` | лучшее значение последним |
| Руками | микрофон → текст; динамик под ответом → голос; наушники → разговор | всё по-русски |

## 5б. Голос kokoro-ru

Подробно, с замерами и откатом: [pc/open-webui/KOKORO.md](../pc/open-webui/KOKORO.md). Коротко:

| Что | Команда | Норма |
|---|---|---|
| kokoro-ru жив | `curl.exe -s http://127.0.0.1:8880/health` | `OK` |
| Что загружено | `curl.exe -s http://127.0.0.1:8880/api/ps` | `loaded` пуст после 5 мин простоя |
| Сравнение с Piper, 10 фраз (Piper — если голоса снова скачаны) | ярлык `10 Сравнить голоса.cmd` | kokoro: RTF ~0,2, ошибки только в числах |
| Open WebUI видит kokoro-ru | `docker exec open-webui python -c "import urllib.request;print(urllib.request.urlopen('http://kokoro-ru:8880/health').read())"` | `b'OK'` |
| Офлайн | `docker exec kokoro-ru printenv HF_HUB_OFFLINE` | `1` |
| Голос в Open WebUI | `show_audio.py` (раздел C в VOICE.md) | в Open WebUI `audio.tts.voice "masha"` |
| Выгрузить сразу | `curl.exe -s -X POST http://127.0.0.1:8880/api/unload` | `{"unloaded":true}` или `false`, если пусто |

## 6. Выгрузка из памяти по простою (этапы 1, 4)

- **Зачем:** видеопамять или ОЗУ заняты, когда ничего не происходит.
- **Подготовка:** один вопрос в чате и одна голосовая фраза.
- **Команда:** `powershell -ExecutionPolicy Bypass -File .\open-webui\tools\check-stack.ps1 -WaitUnload` (или вручную через 5–6 минут: `ollama ps`, `curl.exe -s http://127.0.0.1:8000/api/ps`, `nvidia-smi`, `docker stats --no-stream speaches`).
- **Норма:** `ollama ps` пуст, видеопамять ~1 ГБ (рабочий стол), `api/ps` Speaches пуст, RAM speaches ~1 ГБ или меньше.

## 6а. Выгрузить модели сразу, не дожидаясь 5 минут

- **Зачем:** освободить видеопамять под игру, другую программу или другую модель.
- **Одной командой** (Ollama и Speaches):
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\open-webui\tools\unload-models.ps1
  ```
- **Вручную, только LLM:** `ollama ps` — имя модели, затем `ollama stop <имя>` (например `ollama stop gemma-4-26b-a4b-heretic-lms`).
- **Вручную, только голос:** `curl.exe -s http://127.0.0.1:8000/api/ps` — что загружено; выгрузить — `docker restart speaches` (~5 с). **Не** `DELETE /api/ps/<id>`: в этой версии Speaches он вешает распознавание до перезапуска контейнера.
- **Норма:** `ollama ps` пуст, видеопамять ~1–1,5 ГБ (рабочий стол), `api/ps` Speaches пуст.
- **Учесть:** следующий вопрос снова загрузит модель (большие — 20–35 с). Botty Home тоже пользуется этой Ollama: если он в этот момент держит `botty-pc`, она тоже выгрузится и загрузится при следующем запросе Botty.
- **С телефона:** в Open WebUI у загруженной модели в списке моделей — «Unload Model» / «Eject» (только админ). Whisper так не выгрузить, он сам уйдет через 5 минут.

## 7. Ничего не уходит наружу

- **kokoro-ru:** `HF_HUB_OFFLINE=1`, коммит модели закреплён в `.env` (см. 5б).
- **Speaches:** `HF_HUB_OFFLINE=1` (см. 4–5); строгая проверка — отключить интернет на ПК, оставить LAN, прогнать `voice-test.ps1`.
- **Open WebUI:** в compose выключены обновления, телеметрия, OpenAI API, веб-поиск, community sharing.
- **Tailscale:** логи клиента выключены (`TS_NO_LOGS_NO_SUPPORT=true` в `C:\ProgramData\Tailscale\tailscaled-env.txt`).
- **Голос в браузере:** STT engine в Open WebUI — `openai` (наш Speaches), не «Web API» (облачное распознавание браузера).

## 8. Картинки: диспетчер картинок (этап 8)

Подготовка: ComfyUI Desktop закрыт, диспетчер запущен (ярлык `9 Диспетчер картинок (в окне).cmd` или автозапуск). В PowerShell в папке проекта:
```
$PY = 'D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\python.exe'
Invoke-RestMethod http://127.0.0.1:8190/health          # ok=true, comfy=off|own|gui, workflows=N
& $PY .\images\comfy_gate.py --test krea-nvfp4 "a red fox in the snow, photo"
& $PY .\images\comfy_gate.py --test krea-nvfp4 "рыжая лиса в снегу, фото"
ollama ps                                                # пусто
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
& $PY .\images\comfy_gate.py --release                 # stopped; через 5 с память ~1,6 ГБ
docker exec open-webui curl -s http://host.docker.internal:8190/health
```
Норма (2026-12-06): первый запрос ~2 мин (старт ComfyUI ~50 с + загрузка модели), повтор Krea nvfp4 ~21 с, z-image-1024 первый ~60 с; после `--release` или 5 минут простоя видеопамять ~1,6 ГБ, порт 8189 закрыт. Копии — `D:\Comfy-Desktop\ComfyUI-Shared\output\local-llm`.

Если не так: логи `D:\Comfy-Desktop\ComfyUI-Shared\local-llm\comfy-gate.log` и `comfyui-headless.log`. «unknown workflow» — нет файла в `local-llm\workflows`. 429 — идет другая генерация. Тесты без видеокарты: `python -m unittest discover -s pc/images/tests -v`.

## Шаблон для новых проверок

Новые этапы (WoL, бэкапы) документируются так же: зачем → подготовка → команда → норма → если не так; повторяемые замеры — скриптом в `open-webui\tools\` (UTF-8 с BOM для Windows PowerShell 5.1), с результатами в таблице в документе этапа.
