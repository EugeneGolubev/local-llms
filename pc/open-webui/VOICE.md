# Голос: Speaches на CPU (этапы 4–5, 2026-12-06)

> **Текущее состояние (2026-12-11).** Ответы в Open WebUI озвучивает **kokoro-ru**, голос `masha` ([KOKORO.md](KOKORO.md)). Голоса **Piper удалены** из Speaches (`DELETE /v1/models/speaches-ai/piper-ru_RU-<голос>-medium`, ~240 МБ), так что Speaches теперь только распознаёт речь (Whisper, проверено после удаления). Разделы ниже про Piper описывают историю: `voice-test.ps1` (ярлык 4), сравнение (ярлык 10) и откат `set_audio.py … speaches` работают, только если снова скачать голоса (раздел «Установка с нуля», шаг 3, при `SPEACHES_HF_OFFLINE=0`).

Голосовой ввод (Whisper) и озвучка (Piper, русские голоса) работают локально в контейнере **Speaches** рядом с Open WebUI. Всё на процессоре: видеокарта остаётся моделям Ollama.

Почему CPU, а не GPU: 27B/26B модели занимают ~14,8 из 16 ГБ видеопамяти. В голосовом режиме Whisper загружается раньше LLM, и тогда Ollama частично уходит на процессор и отвечает медленнее. i7-12700KF распознаёт фразу ~5 с звука за ~3,75 с — терпимо.

Пути в командах ниже — от папки проекта на ПК (`AI Projects\Local LLM`). В репозитории те же файлы лежат в `pc/open-webui/` (`tools\` → [pc/open-webui/tools](tools)). Быстрая проверка всего стека — [docs/testing.md](../../docs/testing.md).

## Что изменено

| Где | Что |
|---|---|
| `open-webui\docker-compose.yml` | новый сервис `speaches` (образ `ghcr.io/speaches-ai/speaches:latest-cpu`, порт `127.0.0.1:8000`, том `hf-hub-cache`); у `open-webui` добавлен `depends_on: speaches` |
| `open-webui\.env` | добавлена строка `SPEACHES_HF_OFFLINE=1` (Speaches больше не ходит в Hugging Face) |
| Docker | образ speaches (~3 ГБ), том `open-webui_hf-hub-cache` (модели), контейнер `speaches` |
| Open WebUI → Admin → Settings → Audio | STT и TTS переключены на Speaches (записано в `webui.db`, таблица `config`) |
| `open-webui\tools\` | `set_audio.py` — выставить/откатить Audio; `show_audio.py` — показать Audio из базы; `e2e_audio.py` — сквозной тест изнутри Open WebUI; `voice-test.ps1` — тест и замеры; `stt-threads-bench.ps1` — подбор потоков Whisper; `check-stack.ps1` — проверка всего стека; `unload-models.ps1` — выгрузить модели сразу; `stt_language.py` — язык распознавания пользователя; `stt_lang_test.py` — тест языка на коротких фразах |
| `voice-samples\` | тестовые wav (в `.gitignore`) |

**Не трогали:** Ollama, Botty Home, botty-pc, задачу «Botty Ollama», брандмауэр, Tailscale. `OFFLINE_MODE` в Open WebUI не включён (отдельное решение: он также запрещает Open WebUI скачивать свои модели, например для RAG).

### Настройки Audio в Open WebUI

| Поле | Значение |
|---|---|
| STT engine | OpenAI (не «Web API»: это облачное распознавание браузера) |
| STT URL / ключ | `http://speaches:8000/v1` / `local` (любой непустой) |
| STT модель | `deepdml/faster-whisper-large-v3-turbo-ct2` |
| TTS engine | OpenAI |
| TTS URL / ключ | `http://speaches:8000/v1` / `local` |
| TTS модель | `speaches-ai/piper-ru_RU-irina-medium` |
| TTS голос | `irina` (для Piper голос задаётся моделью; имя голоса может быть любым) |

### Язык распознавания: русский по умолчанию, переключается вручную

Без явного языка Whisper угадывает его по звуку. На коротких фразах с микрофона iPhone он ошибался (`en`, `sk`, `is`) и писал русскую речь латиницей — видно в `docker logs speaches` по строкам `Detected language '…'`.

- Язык — **настройка пользователя** Open WebUI: **Settings → Audio → STT Settings → Language**. Общая для телефона и ПК; Open WebUI отправляет её в Speaches как `language=…` и при диктовке, и в режиме звонка.
- 2026-12-06 записано `ru` (в `webui.db`, таблица `user`, `settings.ui.audio.stt.language`) скриптом `tools\stt_language.py`. Бэкап до изменения: `backups\webui-db-2026-12-06-pre-stt-lang.db`.
- **Переключить на английский:** Settings → Audio → Language → `en`, сохранить. Вернуть: `ru`. Пустое поле — снова угадывать. Если на телефоне поле пустое — перезапустить PWA.
- **Не задавать** `WHISPER_LANGUAGE` в `docker-compose.yml`: перекрывает настройку пользователя, переключение перестанет работать. Админ-настройки языка STT для движка OpenAI в этой версии нет.

Посмотреть текущее значение:
```powershell
docker cp .\open-webui\tools\stt_language.py open-webui:/tmp/stt_language.py
docker exec open-webui python /tmp/stt_language.py /app/backend/data/webui.db
```

Тест коротких фраз (с языком и без):
```powershell
docker cp .\open-webui\tools\stt_lang_test.py open-webui:/tmp/stt_lang_test.py
docker exec -e PYTHONIOENCODING=utf-8 open-webui python /tmp/stt_lang_test.py
```
Синтезированный голос распознаётся верно в обоих вариантах; ошибка была только на живом микрофоне, поэтому окончательная проверка — фраза с телефона.

**Откат:** очистить Settings → Audio → Language. Или: `docker stop open-webui`, `docker run --rm -v open-webui_open-webui:/data -v "${PWD}\open-webui\tools:/s:ro" --entrypoint python ghcr.io/open-webui/open-webui:main /s/stt_language.py /data/webui.db ""`, `docker start open-webui`.

### Выгрузить модели сразу

- **Ollama из интерфейса:** у загруженной модели в списке моделей Open WebUI есть «Unload Model» / «Eject model» (видно «Unloads …»). Только для админа, работает и с телефона.
- **На ПК:** ярлык `3 Выгрузить модели.cmd` или `tools\unload-models.ps1` — `ollama stop` для загруженных моделей и `docker restart speaches` (~5 с), если в Speaches что-то загружено (`GET http://127.0.0.1:8000/api/ps` → `{"models":[...]}`).
- **Не использовать `DELETE /api/ps/<id>` и `POST /api/ps/<id>` в Speaches.** В этой версии DELETE для Whisper зависает навсегда (`unload_model` держит нереентерабельный lock, а колбэк выгрузки берёт его ещё раз), после чего любое распознавание висит до `docker restart speaches`. POST для голоса Piper пытается загрузить его как Whisper, падает с 500 и оставляет «мёртвую» запись в `/api/ps`.

Более живой голос kokoro-ru (этап 5б) описан в [KOKORO.md](KOKORO.md).

Другие голоса: в поле TTS модели указать `speaches-ai/piper-ru_RU-dmitri-medium`, `-denis-medium` или `-ruslan-medium`.

## Модели в Speaches

- STT: `deepdml/faster-whisper-large-v3-turbo-ct2` (Whisper large-v3-turbo, CTranslate2, int8 на CPU), ~1,6 ГБ.
- TTS: `speaches-ai/piper-ru_RU-irina-medium`, `-dmitri-medium`, `-denis-medium`, `-ruslan-medium`, по ~60 МБ.
- VAD: отдельная модель не нужна (Silero VAD уже в образе).

Whisper выгружается из памяти через 300 с простоя (`WHISPER__TTL`). Голоса Piper и VAD выгружаются по встроенному таймауту Speaches. Переменных `STT_MODEL_TTL`, `TTS_MODEL_TTL`, `VAD_MODEL_TTL` из документации на speaches.ai в этой версии нет — они молча игнорируются.

Whisper работает в 8 потоках (`WHISPER__CPU_THREADS: "8"`), см. «Подбор числа потоков».

## Установка с нуля

1. Добавить сервис `speaches` и том `hf-hub-cache` в `docker-compose.yml` (как в [docker-compose.yml](docker-compose.yml)), в `.env` пока `SPEACHES_HF_OFFLINE=0` или без строки.
2. `docker compose -f .\open-webui\docker-compose.yml pull speaches` и `... up -d`.
3. Скачать модели (Whisper ~6,5 мин, голоса по 10–16 с):
   ```powershell
   foreach ($id in "deepdml/faster-whisper-large-v3-turbo-ct2","speaches-ai/piper-ru_RU-irina-medium","speaches-ai/piper-ru_RU-dmitri-medium","speaches-ai/piper-ru_RU-denis-medium","speaches-ai/piper-ru_RU-ruslan-medium") { curl.exe -s -X POST "http://127.0.0.1:8000/v1/models/$id"; "" }
   ```
4. В `.env` поставить `SPEACHES_HF_OFFLINE=1`, `docker compose -f .\open-webui\docker-compose.yml up -d`.
5. Бэкап базы (как в этапе 1), затем Audio — руками в Admin → Settings → Audio по таблице выше или скриптом (без входа в админку):
   ```powershell
   docker stop open-webui
   docker run --rm -v open-webui_open-webui:/data -v "${PWD}\open-webui\tools:/s:ro" --entrypoint python ghcr.io/open-webui/open-webui:main /s/set_audio.py /data/webui.db speaches
   docker start open-webui
   ```
6. Проверки — разделы ниже.

## Замеры (i7-12700KF, CPU, 2026-12-06)

| Что | Время / память |
|---|---|
| TTS, фраза ~5 с звука | 0,6–0,9 с на любой голос |
| STT, первый вызов (с загрузкой модели) | 5,6–7,1 с |
| STT, повторный вызов | ~4,8 с при потоках по умолчанию → **~3,75 с при 8 потоках** |
| Текст | «Привет! Это проверка голосового режима на локальном компьютере.» — без ошибок; в одном прогоне «поверка» |
| RAM контейнера | простой 0,3 ГБ → после TTS 0,9 ГБ → с Whisper 2,5 ГБ |
| GPU | не используется (контейнер без `--gpus`) |
| Выгрузка Whisper | через ~295 с: `api/ps` пуст, RAM 2,5 → 0,95 ГБ (до 0,3 ГБ не опускается — это нормально) |
| Из контейнера Open WebUI с настройками из базы | TTS 0,1 с, STT 4,7 с, текст верный |

## Как самому повторить тесты и замеры

### Подготовка

1. Docker Desktop запущен, оба контейнера работают:
   ```powershell
   docker ps --format "{{.Names}}`t{{.Status}}"
   ```
   Должны быть `open-webui` (healthy) и `speaches` (Up). Если нет: `docker compose -f .\open-webui\docker-compose.yml up -d`.
2. Speaches отвечает (ожидается `OK`): `curl.exe -s http://127.0.0.1:8000/health`
3. Модели на месте (Whisper и 4 голоса):
   ```powershell
   (Invoke-RestMethod http://127.0.0.1:8000/v1/models).data | Select id, task
   ```
4. Для честного «холодного» замера Whisper не должен быть в памяти: `curl.exe -s http://127.0.0.1:8000/api/ps` — пустой список. Иначе подождать 5 минут или `docker restart speaches`.
5. Закрыть тяжёлые программы: TTS и STT работают на процессоре.

### Автоматический тест (рекомендуется)

```powershell
powershell -ExecutionPolicy Bypass -File .\open-webui\tools\voice-test.ps1
```

Скрипт:
1. Проверяет health и показывает, какие модели сейчас в памяти.
2. Озвучивает фразу каждым из 4 голосов в `voice-samples\<голос>.wav` и показывает время.
3. Распознаёт `voice-samples\irina.wav` дважды: первый вызов (с загрузкой Whisper) и повторный.
4. Показывает RAM контейнера в начале, после TTS и после STT.
5. Проверяет, что к speaches не подключена видеокарта (`null`) и что офлайн-режим включён (`1`).

Параметры: `-Text "Своя фраза" -Voices dmitri,ruslan`.

**Норма:** распознанный текст совпадает с фразой (мелочи вроде пунктуации или одной буквы допустимы); время примерно как в таблице замеров (если в разы хуже — `docker stats speaches`, загрузка CPU); wav прослушиваются, голос русский и внятный.

### Вручную, по одной команде

Озвучка:
```powershell
$b = [Text.Encoding]::UTF8.GetBytes('{"model":"speaches-ai/piper-ru_RU-irina-medium","input":"Привет!","voice":"irina","response_format":"wav"}'); Invoke-WebRequest -UseBasicParsing -Method Post http://127.0.0.1:8000/v1/audio/speech -ContentType "application/json" -Body $b -OutFile test.wav
```

Распознавание файла (свой голос тоже подойдёт: wav, mp3, m4a, ogg, webm):
```powershell
curl.exe -s http://127.0.0.1:8000/v1/audio/transcriptions -F "file=@test.wav" -F "model=deepdml/faster-whisper-large-v3-turbo-ct2" -F "language=ru" -o stt.json; [IO.File]::ReadAllText("$PWD\stt.json", [Text.Encoding]::UTF8)
```

Замер времени: `$sw=[Diagnostics.Stopwatch]::StartNew(); <команда>; $sw.Elapsed.TotalSeconds`.

Память: `docker stats --no-stream speaches`. Видеокарта: `docker inspect speaches --format "{{json .HostConfig.DeviceRequests}}"` → `null`, в `nvidia-smi` нет процессов speaches.

### Выгрузка Whisper (TTL 300 с)

1. Одно распознавание; `curl.exe -s http://127.0.0.1:8000/api/ps` покажет Whisper.
2. 5–6 минут без голосовых запросов.
3. `api/ps` пуст, `docker stats --no-stream speaches` — память упала.

### В самом Open WebUI (руками, с ПК или iPhone)

1. Войти в Open WebUI.
2. Admin → Settings → Audio: значения как в таблице «Настройки Audio».
3. Новый чат, микрофон, сказать фразу по-русски, остановить запись — текст в поле ввода. Первый раз ~6 с, дальше ~4 с.
4. Отправить сообщение, под ответом нажать значок динамика — звучит голос Ирины.
5. Режим звонка (значок наушников): говорите, модель отвечает голосом.
6. Если не работает: `docker logs speaches --tail 50`, `docker logs open-webui --tail 50`.

Микрофон в браузере работает только по HTTPS или на `localhost`; через `tailscale serve` (HTTPS) всё в порядке.

## Другие проверки голоса

Из папки проекта в PowerShell. Общие проверки всех этапов — [docs/testing.md](../../docs/testing.md).

### B. Open WebUI видит Speaches по внутренней сети Docker

- **Зачем:** голос в Open WebUI не работает, а тест Speaches с ПК проходит.
- **Команда:**
  ```powershell
  docker exec open-webui python -c "import urllib.request;print(urllib.request.urlopen('http://speaches:8000/health').read())"
  ```
- **Норма:** `b'OK'`.
- **Если не так:** оба контейнера должны быть в сети `open-webui_default`:
  ```powershell
  docker inspect open-webui speaches --format '{{.Name}} {{range $k,$v := .NetworkSettings.Networks}}{{$k}}{{end}}'
  ```
  Если сети разные — `docker compose -f .\open-webui\docker-compose.yml up -d --force-recreate`.

### C. Настройки Audio в базе (без входа в админку)

```powershell
docker cp .\open-webui\tools\show_audio.py open-webui:/tmp/show_audio.py
docker exec open-webui python /tmp/show_audio.py
```
**Норма:** `audio.stt.engine "openai"`, `audio.tts.engine "openai"`, оба `..._base_url "http://speaches:8000/v1"`, модели и голос как в таблице, ключи скрыты (`***`).

### D. Сквозной тест «как это делает Open WebUI»

Та же цепочка (адрес, ключ, модель и голос из базы), без браузера. Сначала должен проходить B.
```powershell
docker cp .\open-webui\tools\e2e_audio.py open-webui:/tmp/e2e_audio.py
docker exec -e PYTHONIOENCODING=utf-8 open-webui python /tmp/e2e_audio.py > e2e.txt; [IO.File]::ReadAllText("$PWD\e2e.txt", [Text.Encoding]::UTF8)
```
**Норма:** `TTS bytes ...` (десятки КБ, доли секунды) и `STT {"text":"Проверка озвучки из Open WebUI."}`, ~5–7 с.

### E. Офлайн-режим Speaches

`docker exec speaches printenv HF_HUB_OFFLINE` → `1`; затем `docker restart speaches` и автоматический тест — работает. Строгая проверка (по желанию): отключить интернет на ПК, перезапустить speaches, прогнать тест, включить интернет обратно.

### H. После отката

Повторить `check-stack.ps1` и C. После отката Audio в C: `audio.stt.engine ""` и `audio.tts.engine ""`.

## Подбор числа потоков Whisper

Фраза ~5 с звука, `voice-test.ps1`, i7-12700KF (8 производительных + 4 энергоэффективных ядра, 20 потоков), int8:

| `WHISPER__CPU_THREADS` | STT, первый вызов | STT, повторный |
|---|---|---|
| 0 (по умолчанию = 4) | 6,7 с | 4,45–4,55 с |
| **8 (выбрано)** | 5,6–5,7 с | **3,73–3,83 с** |
| 12 | 6,8 с | 4,55–4,70 с |
| 16 | 6,6 с | 4,53–4,60 с |

Больше 8 хуже: энергоэффективные ядра тормозят общий расчёт. Качество одинаковое.

Повторить:
```powershell
powershell -ExecutionPolicy Bypass -File .\open-webui\tools\stt-threads-bench.ps1 -Threads 0,12,8
```
Скрипт ставит каждое значение в `docker-compose.yml`, перезапускает только `speaches`, дважды прогоняет `voice-test.ps1`. **В compose остаётся последнее значение из списка** — ставьте лучшее последним или поправьте строку вручную и `docker compose -f .\open-webui\docker-compose.yml up -d speaches`.

## Замечания

- В логе Speaches при старте красная строка onnxruntime про `libonnxruntime_providers_cuda.so` / `libcublasLt.so.12` — безвредно: в CPU-образе нет CUDA.
- Настройки Audio при установке записаны прямо в базу (при остановленном Open WebUI). В Admin → Settings → Audio их можно смотреть и менять как обычно.

## Бэкапы (на ПК, вне git)

- `backups\webui-db-2026-12-06-pre-speaches.db` — база до этапа.
- `backups\webui-db-2026-12-06-pre-audio.db` — база перед изменением Audio.
- `open-webui\docker-compose.yml.bak-stage3` — compose до этапа.

## План отката

PowerShell из папки проекта. Шаги независимы: можно остановиться на любом.

### 1. Вернуть настройки Audio (чаты не теряются)

```powershell
docker stop open-webui
docker run --rm -v open-webui_open-webui:/data -v "${PWD}\open-webui\tools:/s:ro" --entrypoint python ghcr.io/open-webui/open-webui:main /s/set_audio.py /data/webui.db revert
docker start open-webui
```
Или вручную: Admin → Settings → Audio, STT и TTS на значения по умолчанию.

### 2. Убрать Speaches

```powershell
Copy-Item .\open-webui\docker-compose.yml.bak-stage3 .\open-webui\docker-compose.yml -Force
```
Удалить строку `SPEACHES_HF_OFFLINE=1` из `open-webui\.env`, затем:
```powershell
docker compose -f .\open-webui\docker-compose.yml up -d --remove-orphans
```

### 3. Освободить место (по желанию)

Модели удалятся, при повторной установке их придётся скачивать заново.
```powershell
docker volume rm open-webui_hf-hub-cache
docker image rm ghcr.io/speaches-ai/speaches:latest-cpu
```

### 4. Полный откат базы (крайний случай)

Чаты и настройки, изменённые после бэкапа, пропадут.
```powershell
docker stop open-webui
docker run --rm -v open-webui_open-webui:/data -v "${PWD}\backups:/b:ro" --entrypoint sh ghcr.io/open-webui/open-webui:main -c "cp /b/webui-db-2026-12-06-pre-speaches.db /data/webui.db && rm -f /data/webui.db-wal /data/webui.db-shm"
docker start open-webui
```

После отката — проверка H.

## Новые модели или голоса

Офлайн-режим запрещает скачивание. Временно `SPEACHES_HF_OFFLINE=0` в `.env`, `docker compose -f .\open-webui\docker-compose.yml up -d`, скачать (`curl.exe -X POST http://127.0.0.1:8000/v1/models/<id>`), вернуть `1` и снова `up -d`.
