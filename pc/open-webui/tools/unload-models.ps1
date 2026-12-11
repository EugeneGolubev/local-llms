# Unload all models from memory right now, without waiting for the 5-minute idle timeout.
# Ollama: `ollama stop <model>` for every loaded model (frees VRAM).
# Speaches: if anything is loaded, `docker restart speaches` (~5 s, frees RAM).
#   NOT DELETE /api/ps/<model>: in this Speaches version it deadlocks Whisper
#   (unload_model holds a non-reentrant lock that the unload callback takes again),
#   after which every transcription hangs until the container is restarted.
# kokoro-ru: POST /api/unload (frees RAM; safe, unlike Speaches).
# Nothing else changes; the next request loads the model again (~20-35 s for big LLMs).
# Run on the PC from the project folder:
#   powershell -ExecutionPolicy Bypass -File .\open-webui\tools\unload-models.ps1
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

"== Ollama"
$loaded = & ollama ps | Select-Object -Skip 1 | Where-Object { $_.Trim() } | ForEach-Object { ($_ -split '\s+')[0] }
if (-not $loaded) { "  nothing loaded" }
foreach ($m in $loaded) { & ollama stop $m; "  stopped $m" }

"== Speaches"
try {
  $ps = (Invoke-RestMethod http://127.0.0.1:8000/api/ps -TimeoutSec 10).models
  if (-not $ps) { "  nothing loaded" }
  else {
    $ps | ForEach-Object { "  loaded: $_" }
    & docker restart speaches | Out-Null
    $n = 0; while ($n -lt 60) { try { if ((Invoke-RestMethod http://127.0.0.1:8000/health -TimeoutSec 2) -eq "OK") { break } } catch {}; $n++; Start-Sleep -Seconds 1 }
    "  speaches restarted, models unloaded (" + (& docker stats --no-stream --format "{{.MemUsage}}" speaches) + ")"
  }
} catch { "  Speaches: $($_.Exception.Message)" }

"== kokoro-ru"
try {
  $r = Invoke-RestMethod -Method Post http://127.0.0.1:8880/api/unload -TimeoutSec 30
  if ($r.unloaded) { "  unloaded (" + (& docker stats --no-stream --format "{{.MemUsage}}" kokoro-ru) + ")" } else { "  nothing loaded" }
} catch { "  kokoro-ru: $($_.Exception.Message)" }

"== Now"
& ollama ps | Out-Host
& nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader | Out-Host
