<#
.SYNOPSIS
  Выключить / включить стек Local LLM на ПК целиком или частями (ярлыки 11, 12, 13).

.DESCRIPTION
  -Mode DockerOff  Docker Desktop (с контейнерами) и WSL: `docker desktop stop`, `wsl --shutdown`.
                   Контейнеры при следующем запуске Docker поднимутся сами (restart: unless-stopped).
  -Mode AllOff     Всё, что держит память:
                     1. Ollama целиком: выгрузить модели (`ollama stop`), остановить задачу
                        «Botty Ollama» и закрыть процессы ollama / llama-server (как ярлык 6).
                        До «Включить всё» агент «ПК» в HA выдает ошибку, а диспетчер Botty Home
                        отвечает «ПК выключен или на нем не запущена Ollama»;
                     1а. «Botty Status» — агент состояния ПК для дашборда HA (Botty Home, порт 8300):
                        остановить задачу и процесс pythonw с botty_status.py. На дашборде ПК
                        будет «недоступен» до «Включить всё»;
                     2. диспетчер картинок и его собственный ComfyUI (освободить + закрыть процесс);
                        ComfyUI Desktop, если открыт, не закрывается: только /free (выгрузить модели);
                     3. Docker Desktop и WSL, как DockerOff;
                     4. Tailscale: `tailscale down` и закрыть значок в трее (служба остается).
                        Доступ с iPhone пропадает до «Включить всё».
                   LM Studio (часть Botty Home) не трогается: только показывается, если запущена.
  -Mode AllOn      Обратно: Tailscale (+ проверка serve), Ollama (задача «Botty Ollama», если не
                   отвечает), Botty Status (задача «Botty Status», если не отвечает /health на
                   127.0.0.1:8300), Docker Desktop, контейнеры (`docker compose up -d`), диспетчер картинок
                   (в фоне, если есть images\images.env), в конце check-stack.ps1.

  До и после печатается расход памяти: свободная RAM, память ВМ WSL (vmmemWSL), видеопамять.
  Ничего не устанавливает и не меняет настройки. Адреса tailnet не печатаются.
  -DryRun: только показать, что было бы сделано.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\open-webui\tools\stack-power.ps1 -Mode AllOff
#>
param(
  [Parameter(Mandatory)][ValidateSet("DockerOff", "AllOff", "AllOn")][string]$Mode,
  [switch]$DryRun
)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = "Continue"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path        # папка проекта на ПК
$Compose = Join-Path $Root "open-webui\docker-compose.yml"
$GateDir = Join-Path $Root "images"
$ComfyDir = "D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI"
$TsIpn = "C:\Program Files\Tailscale\tailscale-ipn.exe"
$BottyStatusTask = "Botty Status"                                    # агент состояния ПК (Botty Home, S12)
$BottyStatusUrl = "http://127.0.0.1:8300/health"

function Head($m) { Write-Host "`n== $m" -ForegroundColor Cyan }
function Say($m)  { Write-Host "  $m" }
function Warn($m) { Write-Host "  WARN $m" -ForegroundColor Yellow }
function Act($desc, [scriptblock]$do) {
  if ($DryRun) { Write-Host "  [dry-run] $desc" -ForegroundColor DarkGray; return }
  Say $desc; & $do
}
function Alive($url, $sec = 3) { try { $null = Invoke-WebRequest $url -UseBasicParsing -TimeoutSec $sec; $true } catch { $false } }
function DockerUp { & docker info --format "{{.ServerVersion}}" 2>$null | Out-Null; $LASTEXITCODE -eq 0 }
function WaitFor([scriptblock]$cond, $sec) { for ($i = 0; $i -lt $sec; $i++) { if (& $cond) { return $true }; Start-Sleep 1 }; & $cond }

function Show-Memory($title) {
  Head "Память: $title"
  $os = Get-CimInstance Win32_OperatingSystem
  $free = [math]::Round($os.FreePhysicalMemory / 1MB, 1); $total = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
  Say "RAM свободно: $free из $total ГБ"
  $vm = Get-Process vmmemWSL, vmmem -ErrorAction SilentlyContinue
  if ($vm) { $vm | ForEach-Object { Say ("ВМ WSL ({0}): {1:N1} ГБ" -f $_.ProcessName, ($_.WorkingSet64 / 1GB)) } } else { Say "ВМ WSL: не запущена" }
  $gpu = & nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader 2>$null
  if ($gpu) { Say "Видеопамять: $gpu" }
  $names = "ollama", "llama-server", "python", "pythonw", "Docker Desktop", "com.docker.backend", "tailscaled", "tailscale-ipn", "LM Studio", "ComfyUI"
  Get-Process -Name $names -ErrorAction SilentlyContinue | Group-Object ProcessName |
    ForEach-Object { [pscustomobject]@{ Name = $_.Name; MB = [int](($_.Group | Measure-Object WorkingSet64 -Sum).Sum / 1MB) } } |
    Sort-Object MB -Descending | ForEach-Object { Say ("{0,-20} {1,6} МБ" -f $_.Name, $_.MB) }
}

# ---------------------------------------------------------------- выключение

function Stop-OllamaModels {
  Head "Ollama: выгрузить модели"
  if (-not (Alive "http://127.0.0.1:11434/api/version")) { Say "Ollama не отвечает, пропускаю"; return }
  $loaded = & ollama ps | Select-Object -Skip 1 | Where-Object { $_.Trim() } | ForEach-Object { ($_ -split '\s+')[0] }
  if (-not $loaded) { Say "ничего не загружено"; return }
  foreach ($m in $loaded) { Act "ollama stop $m" { & ollama stop $m } }
}

function Stop-Ollama {
  Head "Ollama: остановить задачу «Botty Ollama» и процессы"
  # Сначала задача: иначе Планировщик перезапустит Ollama после закрытия процесса (перезапуск при сбое).
  $task = Get-ScheduledTask -TaskName "Botty Ollama" -ErrorAction SilentlyContinue
  if (-not $task) { Say "задачи «Botty Ollama» нет" }
  elseif ($task.State -eq "Running") { Act "остановить задачу «Botty Ollama»" { Stop-ScheduledTask -TaskName "Botty Ollama" } }
  else { Say "задача «Botty Ollama» не запущена ($($task.State))" }
  if (-not $DryRun) { Start-Sleep 2 }
  $procs = @(Get-Process ollama, "ollama app", llama-server -ErrorAction SilentlyContinue)
  $procs += @(Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match 'start_ollama\.pyw' } | ForEach-Object { Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue })
  foreach ($p in $procs) { Act "закрыть $($p.ProcessName) (PID $($p.Id))" { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } }
  if (-not $DryRun) {
    if (Alive "http://127.0.0.1:11434/api/version" 2) { Warn "Ollama еще отвечает на 127.0.0.1:11434" }
    else { Say "остановлена: агент «ПК» в HA и большая модель в диспетчере Botty Home недоступны до ярлыка 13" }
  }
}

function Stop-BottyStatus {
  Head "Botty Status (агент состояния ПК для дашборда HA)"
  $task = Get-ScheduledTask -TaskName $BottyStatusTask -ErrorAction SilentlyContinue
  if (-not $task) { Say "задачи «$BottyStatusTask» нет" }
  elseif ($task.State -eq "Running") { Act "остановить задачу «$BottyStatusTask»" { Stop-ScheduledTask -TaskName $BottyStatusTask } }
  else { Say "задача «$BottyStatusTask» не запущена ($($task.State))" }
  if (-not $DryRun) { Start-Sleep 1 }
  # Процесс, оставшийся без задачи (например, запущенный вручную).
  $agent = Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
    Where-Object { $_.CommandLine -match 'botty_status\.py' -and $_.ProcessId -ne $PID }
  foreach ($p in $agent) { Act "закрыть процесс botty_status.py (PID $($p.ProcessId))" { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue } }
  if (-not $DryRun) {
    if (Alive $BottyStatusUrl 2) { Warn "127.0.0.1:8300 еще отвечает" }
    else { Say "остановлен: на дашборде HA ПК будет «недоступен» до ярлыка 13" }
  }
}

function Stop-Comfy {
  Head "ComfyUI и диспетчер картинок"
  $py = Join-Path $ComfyDir ".venv\Scripts\python.exe"
  if (Alive "http://127.0.0.1:8190/health") {
    if (Test-Path $py) { Act "диспетчер: освободить видеопамять (--release)" { & $py (Join-Path $GateDir "comfy_gate.py") --release } }
  } else { Say "диспетчер картинок не запущен" }
  # Процесс диспетчера (python.exe из venv — лаунчер, настоящий процесс дочерний: закрываем деревом).
  $gate = Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
    Where-Object { $_.CommandLine -match 'comfy_gate\.py' -and $_.CommandLine -notmatch '--release|--test' -and $_.ProcessId -ne $PID }
  foreach ($p in $gate) { Act "закрыть диспетчер (PID $($p.ProcessId))" { & taskkill /PID $p.ProcessId /T /F 2>$null | Out-Null } }
  # Свой ComfyUI диспетчера на 8189, если остался без диспетчера.
  $own = Get-NetTCPConnection -State Listen -LocalPort 8189 -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($own) { Act "закрыть свой ComfyUI диспетчера (порт 8189, PID $($own.OwningProcess))" { & taskkill /PID $own.OwningProcess /T /F 2>$null | Out-Null } }
  # ComfyUI Desktop не закрываем: только просим выгрузить модели.
  if (Alive "http://127.0.0.1:8188/system_stats") {
    Act "ComfyUI Desktop открыт: выгрузить модели (/free), само окно не закрываю" {
      try { Invoke-RestMethod -Method Post http://127.0.0.1:8188/free -ContentType "application/json" -Body '{"unload_models":true,"free_memory":true}' -TimeoutSec 15 | Out-Null } catch { Warn "/free: $($_.Exception.Message)" }
    }
  }
  if (Get-Process "LM Studio" -ErrorAction SilentlyContinue) { Warn "LM Studio запущена (часть Botty Home) — не трогаю; выгрузить можно в самой LM Studio" }
}

function Stop-DockerWsl {
  Head "Docker Desktop"
  if (DockerUp) {
    Act "docker desktop stop (контейнеры останавливаются вместе с Docker)" { & docker desktop stop --timeout 120 }
  } else { Say "Docker не запущен" }
  $dd = Get-Process "Docker Desktop" -ErrorAction SilentlyContinue
  if ($dd -and -not $DryRun) { Start-Sleep 3; $dd = Get-Process "Docker Desktop" -ErrorAction SilentlyContinue }
  if ($dd) { Act "окно Docker Desktop еще открыто — закрываю процесс" { $dd | Stop-Process -Force } }
  Head "WSL"
  Act "wsl --shutdown (останавливает ВМ WSL и отдает ее память)" { & wsl --shutdown }
}

function Stop-Tailscale {
  Head "Tailscale"
  Act "tailscale down (доступ с iPhone пропадает)" { & tailscale down }
  $ipn = Get-Process tailscale-ipn -ErrorAction SilentlyContinue
  if ($ipn) { Act "закрыть значок Tailscale в трее" { $ipn | Stop-Process -Force } }
  Say "служба Tailscale остается (это служба Windows, ~100 МБ; выключается только от администратора)"
}

# ---------------------------------------------------------------- включение

function Start-Tailscale {
  Head "Tailscale"
  if (-not (Get-Process tailscale-ipn -ErrorAction SilentlyContinue) -and (Test-Path $TsIpn)) { Act "значок в трее" { Start-Process $TsIpn } }
  $st = $null; try { $st = (& tailscale status --json | ConvertFrom-Json).BackendState } catch {}
  if ($st -ne "Running") {
    Act "tailscale up" { & tailscale up; if ($LASTEXITCODE -ne 0) { Warn "tailscale up не прошел: нажмите Connect в значке Tailscale в трее" } }
    if (-not $DryRun) { $null = WaitFor { try { (& tailscale status --json | ConvertFrom-Json).BackendState -eq "Running" } catch { $false } } 30 }
  } else { Say "уже подключен" }
  $serve = (& tailscale serve status 2>&1) -join "`n"
  if ($serve -match "127\.0\.0\.1:8080") { Say "tailscale serve -> 127.0.0.1:8080 на месте" }
  else { Act "tailscale serve --bg http://127.0.0.1:8080 (только tailnet, без funnel)" { & tailscale serve --bg http://127.0.0.1:8080 } }
}

function Start-Ollama {
  Head "Ollama"
  if (Alive "http://127.0.0.1:11434/api/version") { Say "отвечает"; return }
  Act "запустить задачу «Botty Ollama»" { Start-ScheduledTask -TaskName "Botty Ollama" }
  if (-not $DryRun) { if (WaitFor { Alive "http://127.0.0.1:11434/api/version" } 30) { Say "Ollama отвечает" } else { Warn "Ollama не ответила за 30 с" } }
}

function Start-BottyStatus {
  Head "Botty Status (агент состояния ПК для дашборда HA)"
  if (Alive $BottyStatusUrl) { Say "отвечает"; return }
  $task = Get-ScheduledTask -TaskName $BottyStatusTask -ErrorAction SilentlyContinue
  if (-not $task) { Warn "задачи «$BottyStatusTask» нет — пропускаю (ставится в Botty Home, этап S12)"; return }
  if ($task.State -eq "Running") {
    Act "задача «$BottyStatusTask» запущена, но не отвечает — останавливаю перед запуском" { Stop-ScheduledTask -TaskName $BottyStatusTask; Start-Sleep 2 }
  }
  Act "запустить задачу «$BottyStatusTask»" { Start-ScheduledTask -TaskName $BottyStatusTask }
  if (-not $DryRun) { if (WaitFor { Alive $BottyStatusUrl } 15) { Say "отвечает на 127.0.0.1:8300" } else { Warn "Botty Status не ответил за 15 с (настройки и скрипт: %USERPROFILE%\botty-status)" } }
}

function Start-DockerStack {
  Head "Docker Desktop и контейнеры"
  if (-not (DockerUp)) {
    Act "docker desktop start (до 3 минут)" { & docker desktop start --timeout 180 }
    if (-not $DryRun -and -not (WaitFor { DockerUp } 60)) { Warn "Docker не поднялся. Откройте Docker Desktop вручную и запустите ярлык снова"; return }
  } else { Say "Docker уже запущен" }
  Act "docker compose up -d (open-webui, speaches, kokoro-ru)" { & docker compose -f $Compose up -d }
  if (-not $DryRun) { if (WaitFor { Alive "http://127.0.0.1:8080/health" } 120) { Say "Open WebUI отвечает" } else { Warn "Open WebUI не ответил за 2 минуты (см. ярлык 7 Логи)" } }
}

function Start-Gate {
  Head "Диспетчер картинок"
  $pyw = Join-Path $ComfyDir ".venv\Scripts\pythonw.exe"
  if (-not (Test-Path (Join-Path $GateDir "images.env"))) { Say "нет images\images.env — пропускаю"; return }
  if (Alive "http://127.0.0.1:8190/health") { Say "уже запущен"; return }
  if (-not (Test-Path $pyw)) { Warn "нет $pyw — пропускаю"; return }
  Act "запустить в фоне (без окна; ComfyUI стартует только при первой картинке)" {
    Start-Process -FilePath $pyw -ArgumentList "comfy_gate.py" -WorkingDirectory $GateDir -WindowStyle Hidden
  }
  if (-not $DryRun) { if (WaitFor { Alive "http://127.0.0.1:8190/health" } 15) { Say "отвечает на 127.0.0.1:8190" } else { Warn "не ответил; проверьте ярлыком 9 (в окне видно ошибку)" } }
}

# ---------------------------------------------------------------- main

if ($DryRun) { Write-Host "Режим dry-run: ничего не меняется" -ForegroundColor Yellow }
Show-Memory "до"
switch ($Mode) {
  "DockerOff" { Stop-DockerWsl }
  "AllOff"    { Stop-OllamaModels; Stop-Ollama; Stop-BottyStatus; Stop-Comfy; Stop-DockerWsl; Stop-Tailscale }
  "AllOn"     { Start-Tailscale; Start-Ollama; Start-BottyStatus; Start-DockerStack; Start-Gate }
}
if ($Mode -eq "AllOn" -and -not $DryRun) {
  & (Join-Path $PSScriptRoot "check-stack.ps1")
} else {
  if (-not $DryRun) { Start-Sleep 3 }
  Show-Memory "после"
}
