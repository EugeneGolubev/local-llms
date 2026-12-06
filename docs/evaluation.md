# Оценка Open WebUI и альтернатив

Дата проверки: 2026-12-06. Версии и поведение проверены по документации и релизам проектов (ссылки в конце). Ничего не устанавливалось.

## Итог

**Open WebUI подходит под все 8 требований** и остается лучшим выбором для этой задачи. Условия: голос делается через отдельный локальный сервер речи (Whisper + Piper), облачные функции Open WebUI выключаются конфигурацией, а Wake-on-LAN делается отдельно от Open WebUI на всегда включенном устройстве (Pi или роутер), потому что Open WebUI живет на ПК и при выключенном ПК недоступен.

Альтернативы проигрывают в главном: у AnythingLLM и LobeHub распознавание речи по умолчанию идет через браузер (в Chrome и на Android это облачный сервис Google, что нарушает требование 6), LibreChat тяжелее в развертывании (MongoDB, Meilisearch) и работает с Ollama через OpenAI-совместимый слой, где `keep_alive` и `num_ctx` не настраиваются так прямо.

## Open WebUI по требованиям

| # | Требование | Оценка | Как выполняется и оговорки |
|---|---|---|---|
| 1 | Выбор модели из Ollama, пресеты | Да | Модели Ollama подтягиваются автоматически. Пресеты: Workspace → Models — базовая модель, системный промпт, параметры (`num_ctx`, temperature, top_p, `keep_alive` и т. д.). Системный промпт из Workspace применяется всегда. Важно: если включить `num_ctx` в интерфейсе, он подставляет 2048 — нужно вписать реальное значение (сейчас на сервере `OLLAMA_CONTEXT_LENGTH=8192`). |
| 2 | Телефон и десктоп, PWA | Да | Адаптивный веб-интерфейс, устанавливается как PWA («Добавить на главный экран»). Нужен HTTPS — его дает `tailscale serve` (п. 3). В v0.12 исправлено воспроизведение звука на iPhone/iPad. |
| 3 | Доступ вне дома через Tailscale, без открытых портов | Да | Официальный рецепт: `tailscale serve` проксирует `https://<имя-пк>.<tailnet>.ts.net` на локальный порт Open WebUI. Open WebUI слушает только 127.0.0.1, Ollama остается за текущим правилом брандмауэра (только Pi). Ограничение: на телефоне одновременно работает только одно VPN-приложение — Tailscale и Proton VPN вместе не включить. |
| 4 | Выгрузка модели через 5 мин | Да, уже есть | Ollama на ПК уже настроена: `OLLAMA_KEEP_ALIVE=5m`, `OLLAMA_MAX_LOADED_MODELS=1`. Open WebUI по умолчанию `keep_alive` не передает, значит действует серверные 5 минут; в пресетах можно указать явно. Отдельно: модели Whisper/TTS тоже занимают VRAM — у сервера речи нужна своя выгрузка по простою (см. план, этап 4). |
| 5 | Локальные STT/TTS с русским | Да, с внешним сервером речи | STT: встроенный локальный Whisper (faster-whisper) или OpenAI-совместимый локальный сервер; русский Whisper знает хорошо. TTS: встроенный движок Open WebUI — браузерный или Transformers (без хорошего русского), поэтому нужен локальный OpenAI-совместимый TTS-сервер. Варианты русского голоса — ниже. |
| 6 | Всё локально, без внешних сервисов с модерацией | Да, при настройке | FAQ: Open WebUI не отправляет данные наружу по умолчанию; исходящие вызовы — проверка версии на GitHub и загрузка моделей с Hugging Face, оба выключаются `OFFLINE_MODE=true` (после первичной загрузки моделей). Не включать: STT «web» (браузерное распознавание), Realtime-голос (по умолчанию OpenAI `gpt-realtime`), веб-поиск, подключения OpenAI API, community sharing. В Ollama уже стоит `OLLAMA_NO_CLOUD=1`. Tailscale передает только зашифрованный WireGuard-трафик; координационный сервер Tailscale видит устройства, но не содержимое. |
| 7 | Без платных API | Да | Все компоненты бесплатные. Лицензия Open WebUI требует сохранять брендинг только при >50 пользователях — к личному сервису не относится. |
| 8 | Wake-on-LAN | Не в Open WebUI | Делается отдельно: всегда включенное устройство в Tailscale (один из Pi или роутер) отправляет magic packet. Важно для ПК: Ollama запускается задачей при **входе** в Windows, поэтому после включения из выключенного состояния без входа ничего не стартует. Проще всего будить из сна (S3) — сессия и сервисы уже работают. |

Минусы Open WebUI, которые стоит знать: тяжелый (Python-бэкенд, около 1 ГБ RAM, образ Docker несколько ГБ), частые релизы с изменениями в настройках, новые функции все чаще рассчитаны на облако (их просто не включать).

## Русский голос

| Движок | Русский | Качество и оговорки | Вывод |
|---|---|---|---|
| **Whisper** (faster-whisper, large-v3-turbo / medium / small) | Да | Хорошее распознавание русского. На RTX 50 (Blackwell, sm_120) нужен свежий стек: CTranslate2 ≥ 4.5 и CUDA 12.8+; на старых сборках ошибка `CUBLAS_STATUS_NOT_SUPPORTED`. Запасной вариант — CPU (i7-12700KF справится с small/medium). | STT по умолчанию |
| **Piper** | Да: голоса `ru_RU` irina, denis, dmitri, ruslan | Быстрый, работает на CPU, звучит заметно «синтетически». | TTS для первого рабочего результата |
| **Kokoro** (официальный Kokoro-82M) | **Нет** | Официально 5 языков без русского. | Не подходит как есть |
| **kokoro-ru** (сообщество, порт Kokoro-82M) | Да: голоса sveta, masha, dima | Работает с пакетом `kokoro` и ONNX; ~10× реального времени на CPU; в небольшом тесте ошибок распознавания меньше, чем у Piper (2,5% против 4,4%). Есть артефакты на ж/ш/х, ударения в омографах ~94%. Готового OpenAI-совместимого сервера под него нет — понадобится небольшая обертка или проверка совместимости с Kokoro-FastAPI. | Улучшение качества голоса, отдельный этап |
| **Silero** (справочно) | Да | Хороший русский, но лицензия некоммерческая (для личного использования допустимо) и нужна своя обертка. | Запасной вариант |

Сервер речи: **Speaches** — OpenAI-совместимый сервер, STT на faster-whisper, TTS на Piper и Kokoro, модели загружаются по запросу и выгружаются после простоя, есть образы Docker для CUDA и CPU, есть страница интеграции с Open WebUI. Это закрывает требования 4 и 5 одним сервисом.

## Альтернативы

| Критерий | Open WebUI | LibreChat | LobeHub (LobeChat) | AnythingLLM | Свой легкий фронт |
|---|---|---|---|---|---|
| Ollama, автосписок моделей | Нативно | Через OpenAI-совместимый endpoint | Да | Да | Делать самому |
| Пресеты на модель (промпт, контекст, keep_alive) | Да, в Workspace | Пресеты и агенты есть, Ollama-параметры менее прямо | Агенты/персоны | Workspaces | Делать самому |
| Локальный STT | Встроенный Whisper или свой сервер | Через OpenAI-совместимый сервер | По умолчанию браузер/OpenAI; локальный — через совместимый сервер | Только браузерный (облако Google в Chrome/Android) ✗ | Делать самому |
| Локальный TTS с русским | Через OpenAI-совместимый сервер | Через OpenAI-совместимый сервер | Через OpenAI-совместимый сервер | Piper в браузере или совместимый сервер | Делать самому |
| PWA, телефон | Да | Да | Да, лучший мобильный UX | Веб + отдельное Android-приложение | Делать самому |
| Телеметрия | Нет по умолчанию; `OFFLINE_MODE` | Не проверял подробно | Не проверял подробно | **Включена по умолчанию**, выключается `DISABLE_TELEMETRY` | Нет |
| Развертывание | Один контейнер или `pip` | Docker Compose: MongoDB, Meilisearch, RAG API | Контейнер; для серверной истории — PostgreSQL | Контейнер или десктоп | Минимальное, но вся работа своя |
| Вывод | **Рекомендую** | Если важны мульти-провайдеры и агенты | Если важнее мобильный UX, чем простота | Для RAG по документам, не для голоса | Только для страницы Wake-on-LAN |

Свой фронт имеет смысл в одном месте: маленькая страница «Разбудить ПК → открыть чат» на Pi. Весь чат, история, голос и пресеты своими силами — недели работы без выигрыша по требованиям.

## Источники

- Open WebUI: [блог и релизы](https://openwebui.com/blog), [v0.12.0 — голос](https://openwebui.com/blog/v0-12-0-a-voice-that-talks-back-and-a-face-to-go-with-it), [FAQ](https://docs.openwebui.com/faq.md), [офлайн-режим](https://docs.openwebui.com/tutorials/maintenance/offline-mode), [Ollama и параметры](https://docs.openwebui.com/getting-started/quick-start/connect-a-provider/starting-with-ollama), [STT/TTS переменные](https://docs.openwebui.com/features/chat-conversations/audio/speech-to-text/env-variables.md), [HTTPS через Tailscale](https://docs.openwebui.com/reference/https/tailscale), [лицензия](https://docs.openwebui.com/license/)
- Ollama: [FAQ — OLLAMA_NO_CLOUD, keep_alive, OLLAMA_HOST](https://docs.ollama.com/faq)
- Речь: [Speaches](https://speaches.ai/), [установка Speaches](https://speaches.ai/installation/), [Piper ru_RU](https://huggingface.co/rhasspy/piper-voices/tree/v1.0.0/ru/ru_RU), [Kokoro-82M — языки](https://huggingface.co/hexgrad/Kokoro-82M/discussions/10), [kokoro-ru](https://huggingface.co/zaakirio/kokoro-ru), [Whisper на RTX 5070 Ti](https://github.com/pluja/whishper/issues/172)
- Альтернативы: [AnythingLLM README](https://github.com/mintplex-labs/anything-llm), [сравнение 2026](https://amurg-landing-page.pages.dev/blog/self-hosted-ai-chat-ui-comparison-2026/)
- Tailscale и WoL: [Tailscale Serve](https://tailscale.com/kb/1312/serve), [Wake on LAN в Home Assistant](https://www.home-assistant.io/integrations/wake_on_lan), [WoL через Tailscale + UpSnap](https://tailscale.com/blog/wake-on-lan-tailscale-upsnap)
