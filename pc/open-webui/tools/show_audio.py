# Show Open WebUI Audio settings stored in webui.db (read-only, API keys masked).
#   docker cp .\open-webui\tools\show_audio.py open-webui:/tmp/show_audio.py
#   docker exec open-webui python /tmp/show_audio.py
import sqlite3
c = sqlite3.connect('file:/app/backend/data/webui.db?mode=ro', uri=True)
for k, v in c.execute("select key, value from config where key like 'audio.stt.%' or key like 'audio.tts.%' order by key"):
    print(k, '***' if 'key' in k else v)
