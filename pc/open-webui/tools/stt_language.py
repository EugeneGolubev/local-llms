r"""Show or set each user's speech-recognition language in webui.db.

This is the same value as Settings -> Audio -> STT Settings -> Language in the
Open WebUI interface (per user, synced between phone and PC). Open WebUI sends
it to Speaches as `language=...`; empty means Whisper guesses the language.

Show (read-only, open-webui may run):
  docker cp .\open-webui\tools\stt_language.py open-webui:/tmp/stt_language.py
  docker exec open-webui python /tmp/stt_language.py /app/backend/data/webui.db

Set (stop open-webui first, run in a throwaway container):
  docker stop open-webui
  docker run --rm -v open-webui_open-webui:/data -v "${PWD}\open-webui\tools:/s:ro" `
      --entrypoint python ghcr.io/open-webui/open-webui:main /s/stt_language.py /data/webui.db ru
  docker start open-webui
Value: ru | en | "" (empty = auto-detect).
"""
import json
import sqlite3
import sys

db = sys.argv[1]
new = sys.argv[2] if len(sys.argv) > 2 else None
c = sqlite3.connect(db if new is not None else f"file:{db}?mode=ro", uri=new is None)
for uid, role, settings in c.execute("select id, role, settings from user").fetchall():
    s = json.loads(settings) if settings else {}
    if not isinstance(s, dict):
        s = {}
    cur = s.get("ui", {}).get("audio", {}).get("stt", {}).get("language", "")
    if new is None:
        print(f"{uid[:8]}… ({role}): stt.language={cur!r}")
        continue
    s.setdefault("ui", {}).setdefault("audio", {}).setdefault("stt", {})["language"] = new
    c.execute("update user set settings = ? where id = ?", (json.dumps(s), uid))
    print(f"{uid[:8]}… ({role}): {cur!r} -> {new!r}")
if new is not None:
    c.commit()
