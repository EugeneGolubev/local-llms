# Short-phrase language check, run INSIDE the open-webui container.
# Makes a short Russian phrase with Piper, then transcribes it the way Open WebUI
# does: with language=$WHISPER_LANGUAGE (if set) and, for comparison, without it.
#   docker cp .\open-webui\tools\stt_lang_test.py open-webui:/tmp/stt_lang_test.py
#   docker exec -e PYTHONIOENCODING=utf-8 open-webui python /tmp/stt_lang_test.py
import json, os, sqlite3, urllib.request, uuid

c = sqlite3.connect('file:/app/backend/data/webui.db?mode=ro', uri=True)
cfg = {k: json.loads(v) for k, v in c.execute("select key, value from config where key like 'audio.%'")}
auth = {"Authorization": "Bearer " + cfg['audio.stt.openai.api_key']}

phrases = ["Привет, как дела?", "Да, давай.", "Что нового сегодня?"]
lang = (os.getenv("WHISPER_LANGUAGE") or "").lower() or None
print("WHISPER_LANGUAGE in open-webui:", lang)


def stt(audio, language):
    b = uuid.uuid4().hex
    fields = [("model", cfg['audio.stt.model'])] + ([("language", language)] if language else [])
    body = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n'.encode() for n, v in fields)
    body += f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="a.mp3"\r\nContent-Type: audio/mpeg\r\n\r\n'.encode() + audio + f'\r\n--{b}--\r\n'.encode()
    req = urllib.request.Request(cfg['audio.stt.openai.api_base_url'] + "/audio/transcriptions", data=body,
                                 headers={**auth, "Content-Type": "multipart/form-data; boundary=" + b})
    return json.loads(urllib.request.urlopen(req).read())["text"]


for p in phrases:
    tts = json.dumps({"model": cfg['audio.tts.model'], "input": p, "voice": cfg['audio.tts.voice']}).encode()
    audio = urllib.request.urlopen(urllib.request.Request(cfg['audio.tts.openai.api_base_url'] + "/audio/speech", data=tts,
                                   headers={**auth, "Content-Type": "application/json"})).read()
    print(f"{p!r}\n   as Open WebUI sends now ({lang}): {stt(audio, lang)!r}\n   without language:          {stt(audio, None)!r}")
