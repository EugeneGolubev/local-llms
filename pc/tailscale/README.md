# Tailscale на ПК (этап 3)

Open WebUI доступен с телефона и других своих устройств по HTTPS только внутри tailnet. Наружу ничего не открыто: на роутере нет проброшенных портов, Funnel выключен. Open WebUI по-прежнему слушает только `127.0.0.1:8080`.

## Установка (сделано 2026-12-06)

1. `winget install --id Tailscale.Tailscale -e --source winget` — обычный режим (не unattended): Ollama все равно стартует только при входе в Windows.
2. Выключить отправку клиентских логов в Tailscale: в `C:\ProgramData\Tailscale\tailscaled-env.txt` строка `TS_NO_LOGS_NO_SUPPORT=true`, затем перезапустить службу Tailscale. Цена: поддержка Tailscale не сможет помочь по логам; локальные логи остаются в `C:\ProgramData\Tailscale`.
3. `tailscale up` без маршрутов, exit node и SSH. Вход в аккаунт делает владелец в браузере.
4. В админке tailnet: DNS → MagicDNS включен, **HTTPS Certificates → Enable**.
5. `tailscale serve --bg http://127.0.0.1:8080`. Первый запрос ~40 с — выпуск сертификата Let's Encrypt, дальше быстро.
6. Open WebUI: в `open-webui\.env` (не в git) `WEBUI_URL=https://<имя-пк>.<tailnet>.ts.net`, затем `docker compose up -d`. Значение WebUI URL уже было сохранено в базе (пустым) и перекрывало переменную, поэтому его выставили и в Admin → Settings → General → WebUI URL (бэкап базы перед этим).

На iPhone: приложение Tailscale из App Store, тот же аккаунт. Адрес открывается в Safari, «Поделиться» → «На экран Домой» — PWA. Tailscale и Proton VPN на iPhone одновременно не работают: включается тот, что нужен сейчас.

## Что проверено

- С ПК `https://<имя-пк>.<tailnet>.ts.net` → 200, сертификат валиден; `tailscale funnel status` — выключен.
- Open WebUI по LAN-адресу ПК и по адресу ПК в tailnet (порт 8080) не отвечает — только через `tailscale serve`.
- Адаптер Tailscale в Windows получил профиль Private. Старое правило «Docker Desktop Backend» (все порты) действует только для Public и на это не влияет.
- Ollama через Tailscale недоступна: правило «Botty Ollama (LAN, Pi only)» пропускает только адреса Pi в домашней сети, не изменялось.
- iPhone виден в tailnet, соединение прямое (без ретранслятора).

## Откат

- Выключить доступ: `tailscale serve --https=443 off`.
- Полностью: удалить Tailscale через «Параметры → Приложения», убрать устройство в админке tailnet, убрать `WEBUI_URL` из `.env` и в настройках Open WebUI.

## Перед этим: проверка из домашней сети

Перед Tailscale Open WebUI временно открывали в домашнюю подсеть (второй порт на LAN-адресе ПК + правило брандмауэра «только LocalSubnet, профиль Private»), чтобы проверить работу с iPhone по Wi-Fi. Работало. Оставлять не стали (решение владельца): обычный HTTP без шифрования, без HTTPS на iPhone не работают микрофон и PWA, привязка к IP ПК. Временные файлы и правило удалены.
