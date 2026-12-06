"""Compare Russian TTS voices: Piper (Speaches) vs kokoro-ru. Stage 5b.

Run inside the open-webui container (it sees both services by name):
  docker cp .\\open-webui\\tools\\tts_compare.py open-webui:/tmp/tts_compare.py
  docker exec -e PYTHONIOENCODING=utf-8 open-webui python /tmp/tts_compare.py
  docker cp open-webui:/tmp/tts-compare .\\voice-samples\\compare

For every phrase and voice: synthesis time, audio length, real-time factor, and
a Whisper round trip (Speaches STT, language=ru) -> word error rate (WER) and
character error rate (CER). Lower is better. WAV files are saved for listening.

Options: --voices piper:irina,kokoro:sveta,...   --out /tmp/tts-compare   --runs 1
"""

import argparse
import io
import json
import os
import re
import time
import urllib.request
import uuid
import wave

SPEACHES = os.environ.get("SPEACHES_URL", "http://speaches:8000/v1")
KOKORO = os.environ.get("KOKORO_URL", "http://kokoro-ru:8880/v1")
WHISPER = "deepdml/faster-whisper-large-v3-turbo-ct2"

# 10 phrases: everyday speech, stress and homographs, yo, numbers, a long sentence,
# a question and an exclamation, a typical assistant answer.
PHRASES = [
    "Привет! Это проверка голосового режима на локальном компьютере.",
    "Сегодня в Москве облачно, около пяти градусов тепла, к вечеру возможен небольшой дождь.",
    "Замок на двери старого замка давно заржавел.",
    "Мы пили чай с мёдом и ели свежий хлеб.",
    "Встреча перенесена на двадцать третье декабря, в четырнадцать тридцать.",
    "Если коротко, нейросеть сначала разбивает текст на токены, затем предсказывает следующий токен, и так шаг за шагом строит ответ.",
    "Ты уверен, что хочешь удалить все файлы из этой папки?",
    "Отлично, всё получилось с первого раза!",
    "Для этого откройте настройки, выберите раздел «Звук» и нажмите кнопку «Сохранить».",
    "Она взяла в руки книгу, села у окна и долго смотрела, как падает снег.",
]

DEFAULT_VOICES = "piper:irina,piper:dmitri,kokoro:sveta,kokoro:masha,kokoro:dima"


def post_json(url, body, timeout=300):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer local"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def tts(engine, voice, text):
    if engine == "piper":
        url = f"{SPEACHES}/audio/speech"
        body = {"model": f"speaches-ai/piper-ru_RU-{voice}-medium", "input": text,
                "voice": voice, "response_format": "wav"}
    else:
        url = f"{KOKORO}/audio/speech"
        body = {"model": "kokoro-ru", "input": text, "voice": voice, "response_format": "wav"}
    t = time.time()
    data = post_json(url, body)
    return data, time.time() - t


def wav_seconds(data):
    with wave.open(io.BytesIO(data)) as w:
        return w.getnframes() / w.getframerate()


def stt(data):
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in (("model", WHISPER), ("language", "ru"), ("temperature", "0")):
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
                 f'Content-Type: audio/wav\r\n\r\n'.encode() + data + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(f"{SPEACHES}/audio/transcriptions", data=b"".join(parts), method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                                          "Authorization": "Bearer local"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())["text"]


def norm(s):
    s = s.lower().replace("ё", "е")
    s = re.sub(r"[^\w\s]", " ", s)
    return s.split()


def edit_distance(a, b):
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voices", default=DEFAULT_VOICES)
    ap.add_argument("--out", default="/tmp/tts-compare")
    ap.add_argument("--no-stt", action="store_true", help="skip the Whisper round trip")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    voices = [v.split(":") for v in a.voices.split(",")]

    # Warm-up: first call of every voice loads its model; timed separately.
    print("== Первый вызов (с загрузкой модели) ==")
    for engine, voice in voices:
        try:
            _, dt = tts(engine, voice, "Проверка.")
            print(f"{engine}:{voice:7s} {dt:6.2f} s")
        except Exception as e:  # noqa: BLE001
            print(f"{engine}:{voice:7s} ОШИБКА {e}")

    rows = []
    for engine, voice in voices:
        tot = {"t": 0.0, "sec": 0.0, "werr": 0, "words": 0, "cerr": 0, "chars": 0}
        print(f"\n== {engine}:{voice} ==")
        for i, text in enumerate(PHRASES, 1):
            try:
                data, dt = tts(engine, voice, text)
            except Exception as e:  # noqa: BLE001
                print(f"{i:2d} ОШИБКА {e}")
                continue
            with open(os.path.join(a.out, f"{i:02d}_{engine}_{voice}.wav"), "wb") as f:
                f.write(data)
            sec = wav_seconds(data)
            tot["t"] += dt
            tot["sec"] += sec
            line = f"{i:2d} tts {dt:5.2f} s  audio {sec:5.1f} s  rtf {dt / sec:5.3f}"
            if not a.no_stt:
                hyp = stt(data)
                ref_w, hyp_w = norm(text), norm(hyp)
                we = edit_distance(ref_w, hyp_w)
                ce = edit_distance(" ".join(ref_w), " ".join(hyp_w))
                tot["werr"] += we
                tot["words"] += len(ref_w)
                tot["cerr"] += ce
                tot["chars"] += len(" ".join(ref_w))
                line += f"  ошибок слов {we}  | {hyp.strip()}"
            print(line)
        rows.append((f"{engine}:{voice}", tot))

    print("\n== Итог (10 фраз) ==")
    print(f"{'голос':15s} {'синтез, с':>9s} {'звук, с':>8s} {'RTF':>6s} {'WER %':>6s} {'CER %':>6s}")
    for name, t in rows:
        rtf = t["t"] / t["sec"] if t["sec"] else 0
        wer = 100 * t["werr"] / t["words"] if t["words"] else float("nan")
        cer = 100 * t["cerr"] / t["chars"] if t["chars"] else float("nan")
        print(f"{name:15s} {t['t']:9.2f} {t['sec']:8.1f} {rtf:6.3f} {wer:6.1f} {cer:6.1f}")
    print(f"\nWAV: {a.out}  (скопировать на ПК: docker cp open-webui:{a.out} .\\voice-samples\\compare)")


if __name__ == "__main__":
    main()
