# End-to-end audio check from INSIDE the open-webui container, using the Audio
# settings stored in webui.db (same URL/key/model/voice Open WebUI uses).
#   docker cp .\open-webui\tools\e2e_audio.py open-webui:/tmp/e2e_audio.py
#   docker exec -e PYTHONIOENCODING=utf-8 open-webui python /tmp/e2e_audio.py
import json, sqlite3, time, urllib.request, uuid
c = sqlite3.connect('file:/app/backend/data/webui.db?mode=ro', uri=True)
cfg = {k: json.loads(v) for k, v in c.execute("select key, value from config where key like 'audio.%'")}
base, key = cfg['audio.tts.openai.api_base_url'], cfg['audio.tts.openai.api_key']
body = json.dumps({"model": cfg['audio.tts.model'], "input": "Проверка озвучки из Open WebUI.", "voice": cfg['audio.tts.voice']}).encode()
t = time.time()
req = urllib.request.Request(base + "/audio/speech", data=body, headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
audio = urllib.request.urlopen(req).read()
print("TTS bytes", len(audio), "in %.2fs" % (time.time() - t))
# STT on the produced audio (mp3 default)
b = uuid.uuid4().hex
parts = []
for name, val in (("model", cfg['audio.stt.model']), ("language", "ru")):
    parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{val}\r\n'.encode())
parts.append(f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="a.mp3"\r\nContent-Type: audio/mpeg\r\n\r\n'.encode() + audio + b'\r\n')
parts.append(f'--{b}--\r\n'.encode())
t = time.time()
req = urllib.request.Request(cfg['audio.stt.openai.api_base_url'] + "/audio/transcriptions", data=b''.join(parts), headers={"Content-Type": "multipart/form-data; boundary=" + b, "Authorization": "Bearer " + cfg['audio.stt.openai.api_key']})
print("STT", urllib.request.urlopen(req).read().decode(), "in %.2fs" % (time.time() - t))
