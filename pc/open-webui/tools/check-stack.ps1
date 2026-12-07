<#
.SYNOPSIS
  Быстрая проверка всего стека на ПК (этапы 1–5). Только чтение, ничего не меняет.

.DESCRIPTION
  Печатает OK / WARN / FAIL по пунктам:
   - Ollama: переменные окружения, отвечает ли API, что загружено (ollama ps).
   - Docker: контейнеры open-webui, speaches и kokoro-ru запущены, порты только на 127.0.0.1.
   - Open WebUI: http://127.0.0.1:8080/health.
   - Speaches: http://127.0.0.1:8000/health, скачанные модели.
   - Tailscale: подключен, serve включен, Funnel выключен, HTTPS-адрес отвечает.
   - Botty Home на ПК: задачи «Botty Ollama» и «Botty Status», агент состояния
     http://127.0.0.1:8300/health (только OK / WARN: это не часть стека Local LLM).
   - Видеопамять (nvidia-smi).
  С ключом -WaitUnload ждет 6 минут без запросов и проверяет, что модели
  выгрузились из памяти (Ollama и Speaches).

  Реальные адреса не печатаются; имя ПК в tailnet — только с ключом -ShowAddress.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\check-stack.ps1
  powershell -ExecutionPolicy Bypass -File .\check-stack.ps1 -WaitUnload
#>
param([switch]$WaitUnload, [switch]$ShowAddress)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$script:fails = 0
function Ok($m)   { Write-Host "OK    $m" -ForegroundColor Green }
function Warn($m) { Write-Host "WARN  $m" -ForegroundColor Yellow }
function Fail($m) { Write-Host "FAIL  $m" -ForegroundColor Red; $script:fails++ }
function Http($url) { try { (Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 10).StatusCode } catch { 0 } }

Write-Host "`n== Ollama" -ForegroundColor Cyan
# Ollama запускается задачей «Botty Ollama» с настройками из botty-ollama\ollama.env,
# а не из переменных окружения Windows. Сначала смотрим туда (только чтение).
$ollamaEnvFile = Join-Path $env:USERPROFILE "botty-ollama\ollama.env"
$ollamaEnv = @{}
if (Test-Path $ollamaEnvFile) {
  Get-Content $ollamaEnvFile -Encoding UTF8 | Where-Object { $_ -match '^\s*([A-Z_]+)\s*=(.*)$' } | ForEach-Object { $ollamaEnv[$Matches[1]] = $Matches[2].Trim() }
}
foreach ($pair in @(@("OLLAMA_KEEP_ALIVE","5m"), @("OLLAMA_MAX_LOADED_MODELS","1"), @("OLLAMA_CONTEXT_LENGTH","8192"))) {
  $v = $ollamaEnv[$pair[0]]; $src = "ollama.env"
  if (-not $v) { $v = [Environment]::GetEnvironmentVariable($pair[0], "User"); $src = "User env" }
  if (-not $v) { $v = [Environment]::GetEnvironmentVariable($pair[0], "Machine"); $src = "Machine env" }
  if ($v -eq $pair[1]) { Ok "$($pair[0])=$v ($src)" } else { Warn "$($pair[0])='$v' (ожидалось $($pair[1]))" }
}
if ((Http "http://127.0.0.1:11434/api/version") -eq 200) { Ok "Ollama API отвечает" } else { Fail "Ollama API не отвечает на 127.0.0.1:11434" }
& ollama ps | Out-Host

Write-Host "`n== Docker" -ForegroundColor Cyan
foreach ($name in @("open-webui", "speaches", "kokoro-ru")) {
  $state = & docker inspect -f "{{.State.Status}}" $name 2>$null
  if ($state -eq "running") { Ok "контейнер $name запущен" } else { Fail "контейнер ${name}: '$state'" }
  $ports = & docker port $name 2>$null
  foreach ($p in $ports) {
    if ($p -match "-> 127\.0\.0\.1:") { Ok "$name порт $p" } else { Fail "$name слушает не только localhost: $p" }
  }
}

Write-Host "`n== Open WebUI" -ForegroundColor Cyan
if ((Http "http://127.0.0.1:8080/health") -eq 200) { Ok "Open WebUI /health" } else { Fail "Open WebUI не отвечает на 127.0.0.1:8080" }

Write-Host "`n== Speaches" -ForegroundColor Cyan
if ((Http "http://127.0.0.1:8000/health") -eq 200) {
  Ok "Speaches /health"
  try { (Invoke-RestMethod "http://127.0.0.1:8000/v1/models").data.id | ForEach-Object { "      модель: $_" } | Out-Host } catch { Warn "не удалось получить список моделей" }
} else { Fail "Speaches не отвечает на 127.0.0.1:8000" }

Write-Host "`n== kokoro-ru (этап 5б)" -ForegroundColor Cyan
if ((Http "http://127.0.0.1:8880/health") -eq 200) {
  Ok "kokoro-ru /health"
  try { $k = Invoke-RestMethod "http://127.0.0.1:8880/api/ps"; "      загружено: $($k.loaded -join ', '); ttl $($k.ttl_s) s; $($k.precision)" | Out-Host } catch {}
  $off = & docker exec kokoro-ru printenv HF_HUB_OFFLINE 2>$null
  if ($off -eq "1") { Ok "kokoro-ru офлайн (HF_HUB_OFFLINE=1)" } else { Warn "kokoro-ru не в офлайне: HF_HUB_OFFLINE='$off'" }
} else { Fail "kokoro-ru не отвечает на 127.0.0.1:8880" }

Write-Host "`n== Tailscale" -ForegroundColor Cyan
$ts = $null
try { $ts = & tailscale status --json | ConvertFrom-Json } catch {}
if ($ts -and $ts.BackendState -eq "Running") {
  Ok "Tailscale подключен"
  $dns = $ts.Self.DNSName.TrimEnd(".")
  $serve = (& tailscale serve status 2>&1) -join "`n"
  if ($serve -match "127\.0\.0\.1:8080") { Ok "tailscale serve -> 127.0.0.1:8080" } else { Fail "tailscale serve не настроен на Open WebUI" }
  if ($serve -match "Funnel on") { Fail "Funnel включен (доступ из интернета)!" } else { Ok "Funnel выключен" }
  $code = Http "https://$dns/health"
  if ($code -eq 200) { $shown = if ($ShowAddress) { $dns } else { "<имя-пк>.<tailnet>.ts.net" }; Ok "HTTPS через tailnet отвечает (https://$shown)" } else { Fail "HTTPS через tailnet: код $code" }
} else { Fail "Tailscale не подключен" }

Write-Host "`n== Botty Home (на ПК)" -ForegroundColor Cyan
$bottyTasks = @(Get-ScheduledTask -TaskName "Botty*" -ErrorAction SilentlyContinue)
foreach ($tn in @("Botty Ollama", "Botty Status")) {
  $t = $bottyTasks | Where-Object TaskName -eq $tn
  if (-not $t) { Warn "задачи «$tn» нет" } elseif ($t.State -eq "Running") { Ok "задача «$tn» запущена" } else { Warn "задача «$tn»: $($t.State) (после ярлыка 12 — норма; запустить — ярлык 13)" }
}
$bottyTasks | Where-Object { $_.TaskName -notin @("Botty Ollama", "Botty Status") } | ForEach-Object { "      еще задача: «$($_.TaskName)» ($($_.State))" } | Out-Host
if ((Http "http://127.0.0.1:8300/health") -eq 200) { Ok "Botty Status /health (127.0.0.1:8300)" } else { Warn "Botty Status не отвечает на 127.0.0.1:8300 (на дашборде HA ПК «недоступен»; запустить — ярлык 13)" }

Write-Host "`n== Видеопамять" -ForegroundColor Cyan
& nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader | Out-Host
& docker stats --no-stream --format "{{.Name}}: RAM {{.MemUsage}}" open-webui speaches kokoro-ru | Out-Host

if ($WaitUnload) {
  Write-Host "`n== Жду 6 минут без запросов (не пользуйтесь чатом)..." -ForegroundColor Cyan
  Start-Sleep -Seconds 360
  $loaded = (& ollama ps | Select-Object -Skip 1 | Where-Object { $_.Trim() })
  if (-not $loaded) { Ok "Ollama выгрузила модель" } else { Fail "Ollama держит модель: $loaded" }
  & nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader | Out-Host
  & docker stats --no-stream --format "{{.Name}}: RAM {{.MemUsage}}" speaches kokoro-ru | Out-Host
  Write-Host "      RAM speaches должна быть заметно меньше, чем сразу после распознавания (Whisper выгружен)."
  try { $k = Invoke-RestMethod "http://127.0.0.1:8880/api/ps"; if (-not $k.loaded) { Ok "kokoro-ru выгрузил модель" } else { Fail "kokoro-ru держит: $($k.loaded -join ', ')" } } catch {}
}

Write-Host ""
if ($script:fails -eq 0) { Write-Host "Итог: все проверки прошли" -ForegroundColor Green } else { Write-Host "Итог: ошибок $script:fails" -ForegroundColor Red }
