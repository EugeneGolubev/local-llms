# Unload all models from memory right now, without waiting for the 5-minute idle timeout.
# Ollama: `ollama stop <model>` for every loaded model (frees VRAM).
# Speaches: DELETE /api/ps/<model> for every loaded Whisper/Piper model (frees RAM).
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
  $ps = (Invoke-RestMethod http://127.0.0.1:8000/api/ps).models
  if (-not $ps) { "  nothing loaded" }
  foreach ($m in $ps) {
    Invoke-RestMethod -Method Delete "http://127.0.0.1:8000/api/ps/$m" | Out-Null
    "  unloaded $m"
  }
} catch { "  Speaches: $($_.Exception.Message) (fallback: docker restart speaches)" }

"== Now"
& ollama ps | Out-Host
& nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader | Out-Host
