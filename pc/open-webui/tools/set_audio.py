"""Write Open WebUI Audio settings straight into webui.db (config table).

Open WebUI must be STOPPED while this runs (it reads config at startup and
may write it back). Run it in a throwaway container that mounts the volume
(from the project folder on the PC):

  docker stop open-webui
  docker run --rm -v open-webui_open-webui:/data -v "${PWD}\\open-webui\\tools:/s:ro" `
      --entrypoint python ghcr.io/open-webui/open-webui:main /s/set_audio.py /data/webui.db speaches
  docker start open-webui

Back up webui.db first (see pc/open-webui/VOICE.md). The same settings can be set by
hand in Admin -> Settings -> Audio; this script exists because it needs no admin login.

Modes:
  speaches  - STT/TTS through local Speaches (stages 4-5), voice Piper irina
  kokoro    - STT through Speaches, TTS through kokoro-ru, voice masha (stage 5b; sveta until 2026-12-11)
  revert    - values as they were before (Audio never configured)
"""
import json
import sqlite3
import sys

URL = "http://speaches:8000/v1"
KOKORO_URL = "http://kokoro-ru:8880/v1"

MODES = {
    "speaches": {
        "audio.stt.engine": "openai",
        "audio.stt.model": "deepdml/faster-whisper-large-v3-turbo-ct2",
        "audio.stt.openai.api_base_url": URL,
        "audio.stt.openai.api_key": "local",
        "audio.tts.engine": "openai",
        "audio.tts.model": "speaches-ai/piper-ru_RU-irina-medium",
        "audio.tts.voice": "irina",
        "audio.tts.openai.api_base_url": URL,
        "audio.tts.openai.api_key": "local",
    },
    "kokoro": {
        "audio.stt.engine": "openai",
        "audio.stt.model": "deepdml/faster-whisper-large-v3-turbo-ct2",
        "audio.stt.openai.api_base_url": URL,
        "audio.stt.openai.api_key": "local",
        "audio.tts.engine": "openai",
        "audio.tts.model": "kokoro-ru",
        "audio.tts.voice": "masha",
        "audio.tts.openai.api_base_url": KOKORO_URL,
        "audio.tts.openai.api_key": "local",
    },
    "revert": {
        "audio.stt.engine": "",
        "audio.stt.model": "",
        "audio.stt.openai.api_base_url": "https://api.openai.com/v1",
        "audio.stt.openai.api_key": "",
        "audio.tts.engine": "",
        "audio.tts.model": "tts-1",
        "audio.tts.voice": "alloy",
        "audio.tts.openai.api_base_url": "https://api.openai.com/v1",
        "audio.tts.openai.api_key": "",
    },
}

db, mode = sys.argv[1], sys.argv[2]
c = sqlite3.connect(db)
for k, v in MODES[mode].items():
    n = c.execute(
        "update config set value = ?, updated_at = CAST(strftime('%s','now') AS INTEGER) where key = ?",
        (json.dumps(v), k),
    ).rowcount
    print(k, "updated" if n == 1 else f"rows={n}")
c.commit()
