# Диспетчер картинок (этап 8)

`comfy_gate.py` — маленький сервис на ПК между Open WebUI и ComfyUI. Проект и выбор варианта — [docs/images.md](../../docs/images.md).

Что делает на каждый запрос: выгружает модели Ollama → берет ComfyUI Desktop, если он открыт (и никогда его не закрывает), иначе сам запускает ComfyUI без окна на порту 8189 → подставляет промпт в workflow из папки → отдает картинку. Через 5 минут простоя (`IDLE_TTL`) освобождает видеопамять и закрывает свой ComfyUI. Промпт идет в ComfyUI как есть, без LLM. Ставить ничего не нужно: работает на Python из ComfyUI, только стандартная библиотека.

## Файлы на ПК

| Где | Что |
|---|---|
| `AI Projects\Local LLM\images\comfy_gate.py` | сервис (копия из репозитория) |
| `AI Projects\Local LLM\images\images.env` | настройки и токен (не в git), образец — [images.env.example](images.env.example) |
| `D:\Comfy-Desktop\ComfyUI-Shared\local-llm\workflows\` | workflow = «модели» в Open WebUI |
| `D:\Comfy-Desktop\ComfyUI-Shared\local-llm\comfy-gate.log`, `comfyui-headless.log` | логи (без текста промптов в логе сервиса) |
| `D:\Comfy-Desktop\ComfyUI-Shared\output\local-llm\` | копии всех картинок |
| `8 Освободить видеокарту.cmd` | выгрузить свой ComfyUI сразу, не ждать 5 минут |
| `9 Диспетчер картинок (в окне).cmd` | запустить сервис в окне (проверка, логи на экране) |

Папка проекта в OneDrive, поэтому картинки, workflow и логи лежат на диске D:, а не рядом со скриптом.

## Workflow

Любой файл в папке `workflows` становится вариантом в списке, имя файла = id:
- `*.json` — workflow в API-формате (в ComfyUI: Workflow → Export (API));
- `*.png`, сделанный ComfyUI, — workflow берется из метаданных картинки. Понравилась картинка — положи ее в папку, и такой вариант появится.

Промпт: если в workflow есть строки `{{prompt}}`, `{{seed}}`, `{{width}}`, `{{height}}` — подставляются туда. Иначе сервис сам находит текстовый узел, подключенный к `positive` сэмплера, и сид сэмплера; размер — из самого workflow (`USE_CLIENT_SIZE=0`). Негативный промпт остается из workflow.

Сейчас в папке 4 варианта, извлечены из PNG владельца (старый промпт заменен на `{{prompt}}`):

| id | Модель | Размер |
|---|---|---|
| `krea-nvfp4` | Krea 2 turbo nvfp4 (7,7 ГБ), cfg 1.3 | 1024×1344 |
| `krea-fp8` | Krea 2 turbo fp8 (13,1 ГБ), cfg 1.3 | 1024×1344 |
| `z-image-1024` | Z-Image turbo bf16 | 1024×1024 |
| `z-image-2048` | Z-Image turbo bf16 | 2048×2048 |

## API

| Запрос | Что |
|---|---|
| `GET /health` | без токена: `comfy` = off / own / gui, `busy`, число workflow |
| `GET /v1/models` | список workflow |
| `POST /v1/images/generations` | `{"model", "prompt", "n", "size"}` → `{"data": [{"b64_json"}]}` (как OpenAI) |
| `POST /release` | освободить видеопамять сейчас |

Все, кроме `/health`, — с `Authorization: Bearer <GATE_TOKEN>`. Одна генерация за раз (вторая получает 429). Слушает только `127.0.0.1:8190`; Open WebUI ходит через `http://host.docker.internal:8190/v1`.

## Команды

```
set PY=D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI\.venv\Scripts\python.exe
%PY% images\comfy_gate.py                              запустить
%PY% images\comfy_gate.py --test krea-nvfp4 "a red fox in the snow"   одна картинка с замером времени
%PY% images\comfy_gate.py --release                    освободить видеокарту
```

## Тесты без видеокарты

```
python -m unittest discover -s pc/images/tests -v
```
Поддельные Ollama и ComfyUI: запуск своего ComfyUI, выгрузка Ollama, подстановка промпта/сида/размера, PNG-workflow, ошибки ComfyUI, занятость, выгрузка по простою, «ComfyUI Desktop открыт — не трогать».

## Откат

Остановить сервис (закрыть окно ярлыка 9 или завершить процесс `python … comfy_gate.py`), удалить `images\`, ярлыки 8–9 и `D:\Comfy-Desktop\ComfyUI-Shared\local-llm\`. ComfyUI Desktop, модели, Ollama и Botty Home не менялись.
