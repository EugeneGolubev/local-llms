# Compare Whisper speed for different WHISPER__CPU_THREADS values.
# For each value: writes it into docker-compose.yml, recreates ONLY speaches,
# runs voice-test.ps1 twice and prints STT timings.
# NOTE: the LAST value in -Threads stays in docker-compose.yml.
# Run from the project folder on the PC:
#   powershell -ExecutionPolicy Bypass -File .\open-webui\tools\stt-threads-bench.ps1 -Threads 0,12,8
param([string[]]$Threads = @("8", "12"))
$compose = ".\open-webui\docker-compose.yml"
foreach ($t in $Threads) {
    $c = [IO.File]::ReadAllText($compose, [Text.Encoding]::UTF8)
    $c = $c -replace 'WHISPER__CPU_THREADS: "\d+"', "WHISPER__CPU_THREADS: `"$t`""
    [IO.File]::WriteAllText($compose, $c, (New-Object Text.UTF8Encoding $false))
    docker compose -f $compose up -d speaches 2>&1 | Out-Null
    $i = 0; while ($i -lt 60 -and (curl.exe -s http://127.0.0.1:8000/health) -ne "OK") { $i++; [Threading.Thread]::Sleep(1000) }
    "===== threads=$t (env in container: $(docker exec speaches printenv WHISPER__CPU_THREADS))"
    foreach ($n in 1..2) {
        powershell -ExecutionPolicy Bypass -File .\open-webui\tools\voice-test.ps1 -Voices irina | Select-String "first|second|after STT"
    }
}
