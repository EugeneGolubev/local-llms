# Голос kokoro-ru (этап 5б, 2026-12-06)

> **Текущее состояние (2026-12-11).** В Open WebUI голос **masha**: владелец сменил его 2026-12-06 → 2026-12-11 со `sveta` после прослушивания. `masha` стоит и по умолчанию в kokoro-ru (`KOKORO_VOICE`), в `set_audio.py kokoro` и в ярлыке 14. Бэкапы до смены: `backups\webui-db-2026-12-11-pre-masha.db`, `backups\docker-compose.yml.2026-12-11-pre-masha`.
> Голоса **Piper удалены** из Speaches (~240 МБ), теперь Speaches занимается только распознаванием речи. Поэтому Piper в сравнении (ярлык 10) и откат на Piper работают, только если снова скачать голоса (см. «Вернуть голос Piper» ниже).

Более живой русский голос для озвучки ответов: [zaakirio/kokoro-ru](https://huggingface.co/zaakirio/kokoro-ru), это порт Kokoro-82M от сообщества (голоса **sveta**, **masha**, **dima**). Работает в своём контейнере `kokoro-ru` рядом со Speaches, только на процессоре, и видеопамять у Ollama не отбирает. Распознавание речи (Whisper) по-прежнему делает Speaches. Голоса Piper после выбора kokoro удалены.

Пути в командах ниже даны от папки проекта на ПК (`AI Projects\Local LLM`). В репозитории сервер лежит в [pc/kokoro-ru](../kokoro-ru), скрипты в [pc/open-webui/tools](tools).

## Как устроено

- `kokoro-ru\` содержит `Dockerfile`, `requirements.txt` и `server.py`. Это небольшой сервер на FastAPI с API как у OpenAI (`POST /v1/audio/speech`), поэтому Open WebUI подключается к нему так же, как к Speaches.
- Текст в фонемы переводит `ru_g2p.py` из репозитория модели: RUAccent расставляет ударения, восстанавливает «ё» и различает омографы, затем espeak-ng (данные `espeak-data` из репозитория модели) выдаёт фонемы. Модель запускается в onnxruntime (ONNX fp32) на CPU.
- Перед синтезом сервер переводит числа в слова (num2words, «23» → «двадцать три»), а `%` в «процентов». Ещё он убирает остатки markdown и ссылки. Длинный текст режется на предложения, каждое не длиннее 500 фонем.
- Модель загружается при первом запросе и выгружается через `KOKORO_TTL` = 300 с простоя.
- Адрес только `127.0.0.1:8880`. Open WebUI ходит к сервису внутри сети Docker: `http://kokoro-ru:8880/v1`.

### Что изменено на ПК

| Где | Что |
|---|---|
| `kokoro-ru\` | новая папка: Dockerfile, requirements.txt, server.py |
| `open-webui\docker-compose.yml` | сервис `kokoro-ru` (сборка из `../kokoro-ru`, образ `local/kokoro-ru:1`), том `kokoro-ru-cache`; у `open-webui` в `depends_on` добавлен `kokoro-ru`. Бэкап: `docker-compose.yml.bak-stage5b` |
| `open-webui\.env` | `KOKORO_HF_OFFLINE=1`, `KOKORO_REVISION=d649c57b239b18c4c384378127cbf01dba039bc1` (коммит модели закреплён) |
| Docker | образ `local/kokoro-ru:1` (906 МБ), том `open-webui_kokoro-ru-cache` (1,19 ГБ: kokoro-ru 635 МБ, RUAccent 501 МБ) |
| Open WebUI → Audio | TTS переключён на kokoro-ru (`set_audio.py kokoro`): голос sveta с 2026-12-06, masha с 2026-12-11; STT без изменений. Бэкап базы: `backups\webui-db-2026-12-06-pre-kokoro.db` |
| `open-webui\tools\` | `tts_compare.py` (сравнение голосов), в `set_audio.py` добавлен режим `kokoro` |
| ярлыки | `10 Сравнить голоса.cmd`, `14 Прочитать текст вслух.cmd` (`tools\read_aloud.py`) |

**Не трогали:** Ollama, Botty Home, брандмауэр, Tailscale, контейнер speaches.

### Настройки сервиса (`environment` в compose)

| Переменная | Значение | Смысл |
|---|---|---|
| `KOKORO_PRECISION` | `fp32` | `q8` даёт файл меньше, но качество хуже; не проверяли |
| `KOKORO_THREADS` | `8` | потоки onnxruntime, по числу производительных ядер, как у Whisper |
| `KOKORO_TTL` | `300` | через сколько секунд простоя выгружать (`0` значит никогда) |
| `KOKORO_VOICE` | `masha` | голос, если клиент прислал неизвестное имя |
| `HF_HUB_OFFLINE` | из `.env` `KOKORO_HF_OFFLINE` | `1` значит в интернет не ходить |

Имена голосов OpenAI тоже принимаются: `alloy`/`nova` → sveta, `shimmer`/`fable` → masha, `echo`/`onyx` → dima.

### Настройки Audio в Open WebUI (применены 2026-12-06)

| Поле | Значение |
|---|---|
| TTS engine | OpenAI |
| TTS URL / ключ | `http://kokoro-ru:8880/v1` / `local` |
| TTS модель | `kokoro-ru` |
| TTS голос | `masha` (или `sveta`, `dima`) |
| STT | без изменений, Speaches (см. [VOICE.md](VOICE.md)) |

## Установка с нуля

1. Положить папку `kokoro-ru\` рядом с `open-webui\`. Добавить сервис и том в `docker-compose.yml`, как в [docker-compose.yml](docker-compose.yml). В `.env` пока не должно быть `KOKORO_HF_OFFLINE=1`.
2. Собрать и запустить (сборка ~1,5 мин):
   ```powershell
   docker compose -f .\open-webui\docker-compose.yml build kokoro-ru
   docker compose -f .\open-webui\docker-compose.yml up -d kokoro-ru
   ```
3. Первый синтез скачает модели (~1,1 ГБ, на установке заняло ~100 с). Затем то же для голоса `dima`: у него своя ONNX-модель.
   ```powershell
   $b=[Text.Encoding]::UTF8.GetBytes('{"input":"Привет!","voice":"sveta","response_format":"wav"}'); Invoke-WebRequest -UseBasicParsing -Method Post http://127.0.0.1:8880/v1/audio/speech -ContentType "application/json" -Body $b -OutFile voice-samples\kokoro-test.wav
   ```
4. Узнать коммит модели (`docker exec kokoro-ru ls /cache/hf/hub/models--zaakirio--kokoro-ru/snapshots`). В `.env` добавить `KOKORO_HF_OFFLINE=1` и `KOKORO_REVISION=<коммит>`, затем `docker compose -f .\open-webui\docker-compose.yml up -d`.
5. Переключить Audio. Сначала бэкап базы, затем руками по таблице выше или скриптом:
   ```powershell
   docker stop open-webui
   docker run --rm -v open-webui_open-webui:/data -v "${PWD}\open-webui\tools:/s:ro" --entrypoint python ghcr.io/open-webui/open-webui:main /s/set_audio.py /data/webui.db kokoro
   docker start open-webui
   ```

## Замеры (i7-12700KF, CPU, 2026-12-06)

10 фраз из `tts_compare.py`, тёплый прогон. Разборчивость проверялась так: озвученный wav распознаёт Whisper (Speaches, `language=ru`), и результат сравнивается с исходным текстом. WER — доля ошибок в словах, CER — в буквах; меньше значит лучше.

| Голос | Синтез 10 фраз, с | Звук, с | RTF | WER % | CER % |
|---|---|---|---|---|---|
| piper:irina | 1,25 | 45,9 | 0,027 | 7,5 | 6,9 |
| piper:dmitri | 0,99 | 33,5 | 0,030 | 6,6 | 6,3 |
| kokoro:sveta | 9,78 | 53,6 | 0,183 | 4,7 | 6,0 |
| kokoro:masha | 10,02 | 54,5 | 0,184 | 4,7 | 6,0 |
| kokoro:dima | 9,51 | 52,6 | 0,181 | 4,7 | 6,0 |

- Все ошибки kokoro приходятся на фразы с числами: Whisper записывает их цифрами («23 декабря в 14.30»). Значит, числа произнесены верно, а других ошибок у kokoro нет.
- Piper во всех случаях сказал «заржавел» неразборчиво (Whisper услышал «заживел», «зажирел»). Ещё были «кратко» вместо «коротко» и «Речи» вместо «Встреча».
- Скорость: kokoro примерно в 6 раз медленнее Piper, но в 5–6 раз быстрее реального времени. Фраза на 6 с звука синтезируется ~1 с. Open WebUI озвучивает ответ по предложениям, поэтому задержка до первого звука около секунды.
- Проверка из Open WebUI (`e2e_audio.py`): озвучка 0,61 с, распознавание верное. Запрос без формата отдаёт настоящий mp3 (`audio/mpeg`).
- Первый вызов после старта контейнера занимает ~6–7 с (загрузка RUAccent и модели), первый вызов голоса dima ~1,4 с.
- RAM контейнера: под нагрузкой 2,3–3,1 ГиБ (одна или обе модели и RUAccent), после выгрузки ~170 МиБ. Без `malloc_trim` память после выгрузки оставалась на 0,9 ГиБ, поэтому сервер теперь вызывает его при выгрузке. Для сравнения, Speaches: 2,9 ГиБ под нагрузкой, 1,7 ГиБ в простое.
- Видеокарта не используется (`DeviceRequests` = `null`).
- Слова латиницей читаются через английский espeak (в логе `language switch`), для русских ответов это нормально.

## Как самому повторить тесты и замеры

### Подготовка

1. Контейнеры `open-webui`, `speaches`, `kokoro-ru` запущены: `docker ps --format "{{.Names}}`t{{.Status}}"`.
2. `curl.exe -s http://127.0.0.1:8880/health` → `OK`.
3. Что сейчас загружено: `curl.exe -s http://127.0.0.1:8880/api/ps` (`loaded`, `idle_s`, `ttl_s`).
4. Закрыть тяжёлые программы: синтез работает на процессоре.

### Сравнение голосов (ярлык `10 Сравнить голоса.cmd`)

Или вручную:
```powershell
docker cp .\open-webui\tools\tts_compare.py open-webui:/tmp/tts_compare.py
docker exec -e PYTHONIOENCODING=utf-8 open-webui python /tmp/tts_compare.py > tts-compare.txt
docker cp open-webui:/tmp/tts-compare .\voice-samples\compare
```
Скрипт озвучивает 10 фраз (бытовые фразы, ударения и омографы «замок/замка», «ё», числа, длинное предложение, вопрос) голосами Piper irina и dmitri и kokoro sveta, masha и dima. Для каждой фразы он печатает время, длину звука, RTF и распознанный Whisper текст, в конце выводит итоговую таблицу. WAV сохраняются в `voice-samples\compare\NN_движок_голос.wav` для прослушивания.

Параметры: `--voices kokoro:sveta,piper:irina` (только эти голоса), `--no-stt` (без Whisper, только скорость).

**Норма:** значения близки к таблице замеров. У kokoro ошибки только в числах, RTF около 0,2.

### Прочитать .txt вслух (ярлык `14 Прочитать текст вслух.cmd`)

Нужно перетащить `.txt` на ярлык или запустить его и ввести путь к файлу. Скрипт `open-webui\tools\read_aloud.py` режет текст на куски по предложениям. Каждый кусок озвучивается и сразу играет, а следующий готовится, пока звучит предыдущий. Весь звук сохраняется в `<имя>.kokoro-<голос>.wav` рядом с текстом. Нужен только Python на Windows (`py -3`), сторонние пакеты не нужны.
```powershell
py -3 .\open-webui\tools\read_aloud.py книга.txt                 # голос masha
py -3 .\open-webui\tools\read_aloud.py книга.txt --voice dima --no-play
```
kokoro понимает только знаки препинания (паузы и интонация). Шёпота, вздохов и эмоций у него нет.

### Одна фраза вручную

```powershell
$b=[Text.Encoding]::UTF8.GetBytes('{"model":"kokoro-ru","input":"Замок на двери старого замка.","voice":"sveta","response_format":"wav"}')
Measure-Command { Invoke-WebRequest -UseBasicParsing -Method Post http://127.0.0.1:8880/v1/audio/speech -ContentType "application/json" -Body $b -OutFile test.wav }
```
Форматы `response_format`: `mp3` (по умолчанию, его просит Open WebUI), `wav`, `flac`, `opus`, `pcm`. Скорость задаётся `"speed": 1.2` (допустимо от 0,5 до 2).

### Open WebUI видит kokoro-ru

```powershell
docker exec open-webui python -c "import urllib.request;print(urllib.request.urlopen('http://kokoro-ru:8880/health').read())"
```
Норма: `b'OK'`. Настройки Audio из базы проверяются через `show_audio.py` (раздел C в [VOICE.md](VOICE.md)).

### Выгрузка из памяти

1. Одна озвучка, затем `curl.exe -s http://127.0.0.1:8880/api/ps` → `loaded: ["base"]`.
2. 5–6 минут без голосовых запросов.
3. `api/ps` → `loaded: []`, в `docker logs kokoro-ru` строка `unloaded after 300 s idle`, `docker stats --no-stream kokoro-ru` показывает, что память упала.

Выгрузить сразу: `curl.exe -s -X POST http://127.0.0.1:8880/api/unload`.

### Офлайн

`docker exec kokoro-ru printenv HF_HUB_OFFLINE` → `1`. Затем `docker restart kokoro-ru` и одна озвучка: работает.

### В самом Open WebUI

Под ответом нажать значок динамика: звучит выбранный голос. В режиме звонка модель отвечает этим же голосом. Если тишина: `docker logs kokoro-ru --tail 50`.

## План отката

PowerShell из папки проекта. Шаги независимы.

### 1. Вернуть голос Piper (Speaches)

Голоса Piper удалены 2026-12-11. Сначала скачать их снова, как в разделе «Новые модели или голоса» [VOICE.md](VOICE.md): временно `SPEACHES_HF_OFFLINE=0`, затем `curl.exe -X POST http://127.0.0.1:8000/v1/models/speaches-ai/piper-ru_RU-irina-medium`, затем вернуть `1`.


Руками: Admin → Settings → Audio → TTS URL `http://speaches:8000/v1`, модель `speaches-ai/piper-ru_RU-irina-medium`, голос `irina`. Или скриптом:
```powershell
docker stop open-webui
docker run --rm -v open-webui_open-webui:/data -v "${PWD}\open-webui\tools:/s:ro" --entrypoint python ghcr.io/open-webui/open-webui:main /s/set_audio.py /data/webui.db speaches
docker start open-webui
```

### 2. Убрать сервис kokoro-ru

```powershell
Copy-Item .\open-webui\docker-compose.yml.bak-stage5b .\open-webui\docker-compose.yml -Force
docker compose -f .\open-webui\docker-compose.yml up -d --remove-orphans
```
Удалить строки `KOKORO_HF_OFFLINE` и `KOKORO_REVISION` из `open-webui\.env`.

### 3. Освободить место (по желанию)

```powershell
docker volume rm open-webui_kokoro-ru-cache
docker image rm local/kokoro-ru:1
```
После этого папку `kokoro-ru\` и ярлыки `10 Сравнить голоса.cmd` и `14 Прочитать текст вслух.cmd` можно удалить.

Крайний случай — вернуть базу из `backups\webui-db-2026-12-06-pre-kokoro.db` тем же способом, что в пункте 4 отката в [VOICE.md](VOICE.md) (чаты после бэкапа пропадут).

После отката: `2 Проверить всё.cmd` и проверка C из [VOICE.md](VOICE.md).

## Обновить модель или пакеты

Офлайн-режим запрещает скачивание. Временно убрать `KOKORO_HF_OFFLINE=1` и поменять `KOKORO_REVISION` в `.env`, затем `docker compose -f .\open-webui\docker-compose.yml up -d kokoro-ru` и одна озвучка каждым голосом. После этого вернуть офлайн. Пакеты закреплены в `requirements.txt`; после их изменения нужен `build kokoro-ru`.

## Замечания

- В `requirements.txt` стоит `phonemizer-fork`, а не `phonemizer`: `ru_g2p.py` нужен `EspeakWrapper.set_data_path`, и `misaki` должен быть не старше 0.9.4. Библиотеку espeak-ng берёт `espeakng-loader`, так что пакет `espeak-ng` из apt в Dockerfile лишний, но безвредный.
- `ru_g2p.py` ищет `espeak-data` рядом со своим настоящим путём, а в кэше Hugging Face это ссылка в `blobs/`. Поэтому сервер передаёт пути явно.
- Модель RUAccent (`ruaccent/accentuator`) не закреплена по коммиту; в кэше лежит `b78ae5ea1e62beaf138bed1865cd8c3b0b5ca855`. В офлайне она не обновится.
- Лицензии: веса kokoro-ru распространяются под OpenRAIL, код под Apache-2.0. Для личного использования ограничений нет.
