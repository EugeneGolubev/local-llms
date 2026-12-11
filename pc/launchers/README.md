# Ярлыки для частых действий

Файлы `.cmd` лежат на ПК в корне папки проекта (`AI Projects\Local LLM`), рядом с `open-webui\`. Запуск — двойным щелчком, терминал открывается сам и в конце ждет нажатия клавиши.

| Файл | Что делает | Когда |
|---|---|---|
| `1 Открыть Open WebUI.cmd` | открывает http://localhost:8080 | чат на ПК |
| `2 Проверить всё.cmd` | `check-stack.ps1`: Ollama, контейнеры, порты, Tailscale, задачи Botty Home на ПК, видеопамять (только чтение) | что-то не работает, после перезагрузки или обновлений |
| `3 Выгрузить модели.cmd` | `unload-models.ps1`: выгружает LLM из Ollama, Whisper/голоса из Speaches и kokoro-ru | нужна видеопамять сразу, без 5 минут ожидания |
| `4 Тест голоса.cmd` | `voice-test.ps1`: озвучка 4 голосами + распознавание, замеры | проверить голос, после обновления Speaches |
| `5 Перезапустить Open WebUI и голос.cmd` | `docker compose up -d` + `restart` обоих контейнеров (данные сохраняются) | Open WebUI или голос зависли |
| `6 Перезапустить Ollama.cmd` | с подтверждением: останавливает Ollama и запускает задачу «Botty Ollama» заново, настройки не меняет | в чате `CUDA error` / `llama-server process has terminated`. Botty Home несколько секунд без модели |
| `7 Логи.cmd` | последние 40 строк логов open-webui, speaches и Ollama | понять, что сломалось |
| `8 Освободить видеокарту.cmd` | `comfy_gate.py --release`: выгружает ComfyUI, запущенный диспетчером картинок (ComfyUI Desktop не трогает) | после картинок нужна видеопамять сразу, без 5 минут ожидания |
| `9 Диспетчер картинок (в окне).cmd` | запускает [диспетчер картинок](../images/README.md) в окне с логом; закрыть окно = остановить его и его ComfyUI | проверка этапа 8, пока нет автозапуска |
| `10 Сравнить голоса.cmd` | `tts_compare.py`: 10 фраз голосами Piper и kokoro-ru (Piper — только если голоса снова скачаны), время и разборчивость (через Whisper), wav в `voice-samples\compare\`, итог в `tts-compare.txt` | выбрать голос, проверить после обновления |
| `14 Прочитать текст вслух.cmd` | `read_aloud.py`: перетащить `.txt` на ярлык (или запустить и ввести путь), текст читается голосом kokoro (по умолчанию masha, есть sveta и dima), `.wav` сохраняется рядом с текстом | послушать текст, сделать аудио |

Скрипты, которые они вызывают, — в [pc/open-webui/tools](../open-webui/tools); подробности проверок — [docs/testing.md](../../docs/testing.md).

## Выключить и включить стек (ярлыки 11–13)

Чтобы отдать память и видеопамять играм или другим программам, а потом вернуть всё одной кнопкой. Все три вызывают [stack-power.ps1](../open-webui/tools/stack-power.ps1) и печатают расход памяти до и после.

| Файл | Что делает | Что остается |
|---|---|---|
| `11 Выключить Docker и WSL.cmd` | с подтверждением: `docker desktop stop` (Open WebUI, Speaches, kokoro-ru останавливаются вместе с Docker), `wsl --shutdown` | Ollama, Tailscale, ComfyUI |
| `12 Выгрузить всё.cmd` | с подтверждением: выгружает модели Ollama (`ollama stop`) и останавливает саму Ollama (задачу «Botty Ollama» и процессы `ollama`, `llama-server`, как ярлык 6), останавливает «Botty Status» (задачу и процесс `pythonw … botty_status.py`), освобождает и закрывает диспетчер картинок и его ComfyUI, в открытом ComfyUI Desktop только `/free`, затем Docker и WSL как в 11, затем `tailscale down` и закрывает значок Tailscale в трее | служба Tailscale (~100 МБ), окно ComfyUI Desktop, LM Studio |
| `13 Включить всё.cmd` | Tailscale (значок + `tailscale up`, проверяет `tailscale serve` на `127.0.0.1:8080` и включает, если пропал), Ollama (запускает задачу «Botty Ollama», только если не отвечает), Botty Status (запускает задачу «Botty Status», только если не отвечает `http://127.0.0.1:8300/health`), `docker desktop start`, `docker compose up -d`, диспетчер картинок в фоне (если есть `images\images.env`), в конце `check-stack.ps1` | — |

**Важно:** после 12 Open WebUI недоступен с iPhone (Tailscale выключен), после 11 — тоже (нет контейнеров), до ярлыка 13. После 12 агент «ПК» в HA выдает ошибку, а диспетчер Botty Home на вопросы для ПК отвечает «ПК выключен или на нем не запущена Ollama» — до ярлыка 13. LM Studio (часть Botty Home) не трогается, только показывается предупреждение, если она запущена. «Botty Status» — агент состояния ПК для дашборда HA (Botty Home, этап S12, порт 8300, `%USERPROFILE%\botty-status`): после 12 на дашборде «Состояние» ПК показывается недоступным до ярлыка 13; Raspberry Pi и HA ярлыки не трогают. `wsl --shutdown` останавливает все дистрибутивы WSL (на ПК сейчас один — `docker-desktop`). Ничего не устанавливается, настройки не меняются.

После 11 Docker Desktop можно включить и просто запуском приложения: контейнеры поднимутся сами (`restart: unless-stopped`).

**Без изменений, посмотреть, что будет сделано:**

```powershell
powershell -ExecutionPolicy Bypass -File .\open-webui\tools\stack-power.ps1 -Mode AllOff -DryRun
```

Режимы: `DockerOff` (ярлык 11), `AllOff` (12), `AllOn` (13).

**Как проверить расход памяти.** Блоки «Память: до / после» в выводе: свободная RAM, память ВМ WSL (`vmmemWSL`), видеопамять (`nvidia-smi`), процессы Docker, Ollama, Python, Tailscale. Вручную — Диспетчер задач → Производительность (RAM, GPU → «Выделенная память GPU»), вкладка «Подробности» → `vmmemWSL`, или `nvidia-smi` и `wsl -l -v` (`Stopped` = ВМ выключена). Замер 2026-12-07 на ПК (модели не были загружены): после 13 свободно 18,1 ГБ, ВМ WSL 3,6 ГБ, Docker Desktop ~0,7 ГБ; после 12 свободно 22,4 ГБ, ВМ WSL не запущена. С загруженной LLM разница больше на размер модели в видеопамяти.

**Откат.** Ярлыки только останавливают и запускают то, что уже установлено. Вернуть состояние после 11 или 12 — ярлык 13. Если `tailscale up` не прошел — «Connect» в значке Tailscale в трее; если `tailscale serve` пропал — `tailscale serve --bg http://127.0.0.1:8080`; если Ollama или Botty Status не поднялись — `Start-ScheduledTask "Botty Ollama"` / `Start-ScheduledTask "Botty Status"` (или ярлык 6 для Ollama). Убрать саму возможность — удалить три `.cmd` и `open-webui\tools\stack-power.ps1`, больше ничего не меняется.
