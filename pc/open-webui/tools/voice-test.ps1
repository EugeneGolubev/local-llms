# Voice check for Speaches: TTS with every Russian voice, STT twice (cold + warm),
# container memory, GPU check. Read-only except WAV files in .\voice-samples\.
# Run from the project folder on the PC:
#   powershell -ExecutionPolicy Bypass -File .\open-webui\tools\voice-test.ps1
# Saved as UTF-8 with BOM: Windows PowerShell 5.1 needs it for Cyrillic.
param(
    [string]$Text = "Привет! Это проверка голосового режима на локальном компьютере.",
    [string]$SttModel = "deepdml/faster-whisper-large-v3-turbo-ct2",
    [string[]]$Voices = @("irina", "dmitri", "denis", "ruslan"),
    [string]$Out = "voice-samples"
)
$ErrorActionPreference = "Stop"
$api = "http://127.0.0.1:8000"
$utf8 = [Text.Encoding]::UTF8
function Show-Mem($label) { "  RAM speaches ($label): " + (docker stats --no-stream speaches --format "{{.MemUsage}}") }

"1) Health"
"  " + (curl.exe -s "$api/health")
"  Loaded now: " + (curl.exe -s "$api/api/ps")
Show-Mem "start"

"2) TTS -> $Out\<voice>.wav"
New-Item -ItemType Directory -Force $Out | Out-Null
foreach ($v in $Voices) {
    $body = @{ model = "speaches-ai/piper-ru_RU-$v-medium"; input = $Text; voice = $v; response_format = "wav" } | ConvertTo-Json
    $sw = [Diagnostics.Stopwatch]::StartNew()
    Invoke-WebRequest -UseBasicParsing -Method Post "$api/v1/audio/speech" -ContentType "application/json; charset=utf-8" -Body $utf8.GetBytes($body) -OutFile "$Out\$v.wav"
    "  {0,-7} {1,5:N2} s  {2,8} bytes" -f $v, $sw.Elapsed.TotalSeconds, (Get-Item "$Out\$v.wav").Length
}
Show-Mem "after TTS"

"3) STT ($SttModel, language=ru) on $Out\$($Voices[0]).wav"
$tmp = Join-Path $env:TEMP "voice-test-stt.json"
foreach ($run in "first (may include model load)", "second (model in memory)") {
    $sw = [Diagnostics.Stopwatch]::StartNew()
    curl.exe -s "$api/v1/audio/transcriptions" -F "file=@$Out/$($Voices[0]).wav" -F "model=$SttModel" -F "language=ru" -o $tmp
    "  {0}: {1:N2} s -> {2}" -f $run, $sw.Elapsed.TotalSeconds, [IO.File]::ReadAllText($tmp, $utf8)
}
Show-Mem "after STT"

"4) GPU: speaches must have no GPU attached (expect null)"
"  DeviceRequests: " + (docker inspect speaches --format "{{json .HostConfig.DeviceRequests}}")
"5) Offline mode for Hugging Face (expect 1): " + (docker exec speaches printenv HF_HUB_OFFLINE)
