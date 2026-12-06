# Ярлыки для частых действий

Файлы `.cmd` лежат на ПК в корне папки проекта (`AI Projects\Local LLM`), рядом с `open-webui\`. Запуск — двойным щелчком, терминал открывается сам и в конце ждет нажатия клавиши.

| Файл | Что делает | Когда |
|---|---|---|
| `1 Открыть Open WebUI.cmd` | открывает http://localhost:8080 | чат на ПК |
| `2 Проверить всё.cmd` | `check-stack.ps1`: Ollama, контейнеры, порты, Tailscale, видеопамять (только чтение) | что-то не работает, после перезагрузки или обновлений |
| `3 Выгрузить модели.cmd` | `unload-models.ps1`: выгружает LLM из Ollama, Whisper/голоса из Speaches и kokoro-ru | нужна видеопамять сразу, без 5 минут ожидания |
| `4 Тест голоса.cmd` | `voice-test.ps1`: озвучка 4 голосами + распознавание, замеры | проверить голос, после обновления Speaches |
| `5 Перезапустить Open WebUI и голос.cmd` | `docker compose up -d` + `restart` обоих контейнеров (данные сохраняются) | Open WebUI или голос зависли |
| `6 Перезапустить Ollama.cmd` | с подтверждением: останавливает Ollama и запускает задачу «Botty Ollama» заново, настройки не меняет | в чате `CUDA error` / `llama-server process has terminated`. Botty Home несколько секунд без модели |
| `7 Логи.cmd` | последние 40 строк логов open-webui, speaches и Ollama | понять, что сломалось |
| `10 Сравнить голоса.cmd` | `tts_compare.py`: 10 фраз голосами Piper и kokoro-ru, время и разборчивость (через Whisper), wav в `voice-samples\compare\`, итог в `tts-compare.txt` | выбрать голос, проверить после обновления |

Скрипты, которые они вызывают, — в [pc/open-webui/tools](../open-webui/tools); подробности проверок — [docs/testing.md](../../docs/testing.md).
