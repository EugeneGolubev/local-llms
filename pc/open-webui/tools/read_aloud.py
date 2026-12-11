"""Прочитать текстовый файл вслух локальным голосом (kokoro-ru или Piper в Speaches).

Текст режется на куски по предложениям, каждый кусок озвучивается и сразу играет,
следующий готовится, пока играет предыдущий. Весь звук сохраняется в один .wav рядом с текстом.
Только стандартная библиотека Python. Остановить: Ctrl+C или закрыть окно.

  py -3 read_aloud.py книга.txt                      # kokoro, голос masha
  py -3 read_aloud.py книга.txt --voice dima
  py -3 read_aloud.py книга.txt --engine piper --voice irina
  py -3 read_aloud.py книга.txt --no-play            # только сохранить .wav
"""
import argparse
import io
import json
import queue
import re
import sys
import threading
import time
import urllib.request
import wave
import winsound
from pathlib import Path

ENGINES = {  # piper: голоса Piper удалены из Speaches 2026-12-11 (оставлен kokoro); снова скачать — через API Speaches
    "kokoro": ("http://127.0.0.1:8880/v1/audio/speech", lambda v: "kokoro", "masha"),
    "piper": ("http://127.0.0.1:8000/v1/audio/speech", lambda v: f"speaches-ai/piper-ru_RU-{v}-medium", "irina"),
}


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", errors="replace")


def chunks(text: str, limit: int) -> list[str]:
    """Куски до limit символов, по границам предложений (длинное предложение режется по запятым/пробелам)."""
    text = re.sub(r"[ \t]+", " ", text)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?…])\s+|\n\s*\n", text) if s.strip()]
    out, cur = [], ""
    for s in sentences:
        if len(s) > limit and cur:       # сначала то, что накопилось, чтобы не нарушить порядок
            out.append(cur); cur = ""
        while len(s) > limit:
            cut = max(s.rfind(",", 0, limit), s.rfind(" ", 0, limit))
            cut = cut if cut > limit // 3 else limit
            out.append(s[:cut + 1].strip()); s = s[cut + 1:].strip()
        if cur and len(cur) + 1 + len(s) > limit:
            out.append(cur); cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


def synth(url: str, model: str, voice: str, text: str) -> bytes:
    body = json.dumps({"model": model, "input": text, "voice": voice, "response_format": "wav"}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def main():
    ap = argparse.ArgumentParser(description="Прочитать .txt вслух локальным голосом")
    ap.add_argument("file", type=Path, nargs="?")
    ap.add_argument("--ask", action="store_true", help="спросить файл (если не передан) и голос — для ярлыка 14")
    ap.add_argument("--engine", choices=ENGINES, default="kokoro")
    ap.add_argument("--voice", help="kokoro: sveta, masha, dima; piper: irina, dmitri, denis, ruslan")
    ap.add_argument("--chunk", type=int, default=400, help="символов в куске (меньше — быстрее начинает)")
    ap.add_argument("--no-play", action="store_true", help="только сохранить .wav")
    ap.add_argument("--out", type=Path, help="куда сохранить .wav (по умолчанию рядом с текстом)")
    a = ap.parse_args()

    url, model_of, default_voice = ENGINES[a.engine]
    if a.file is None:
        if not a.ask:
            ap.error("нужен путь к .txt")
        a.file = Path(input("Путь к .txt (можно перетащить файл в это окно): ").strip().strip('"'))
    if not a.file.is_file():
        sys.exit(f"Файл не найден: {a.file}")
    if a.ask and not a.voice:
        a.voice = input(f"Голос: sveta, masha, dima (Enter = {default_voice}): ").strip() or None
    voice = a.voice or default_voice
    parts = chunks(read_text(a.file), a.chunk)
    if not parts:
        sys.exit("В файле нет текста")
    out = a.out or a.file.with_name(f"{a.file.stem}.{a.engine}-{voice}.wav")
    total_chars = sum(len(p) for p in parts)
    print(f"{a.file.name}: {total_chars} символов, {len(parts)} кусков; {a.engine}, голос {voice}")
    print(f"Сохраняю в {out}" + ("" if a.no_play else ";  остановить: Ctrl+C"))

    q: queue.Queue = queue.Queue(maxsize=3)

    def producer():
        for i, p in enumerate(parts, 1):
            t = time.time()
            try:
                q.put((i, synth(url, model_of(voice), voice, p), time.time() - t))
            except Exception as e:  # сервис выключен, таймаут и т.п.
                q.put((i, e, 0)); return
        q.put(None)

    threading.Thread(target=producer, daemon=True).start()
    writer = None
    try:
        while (item := q.get()) is not None:
            i, data, sec = item
            if isinstance(data, Exception):
                sys.exit(f"Кусок {i}: ошибка {data}. Запущен ли {a.engine}? (пульт → блок Docker)")
            with wave.open(io.BytesIO(data)) as w:
                if writer is None:
                    writer = wave.open(str(out), "wb"); writer.setparams(w.getparams())
                writer.writeframes(w.readframes(w.getnframes()))
            print(f"  [{i}/{len(parts)}] озвучено за {sec:.1f} с: {parts[i - 1][:70]}…")
            if not a.no_play:
                winsound.PlaySound(data, winsound.SND_MEMORY)
    except KeyboardInterrupt:
        print("\nОстановлено.")
    finally:
        if writer:
            writer.close()
            print(f"Файл: {out}")


if __name__ == "__main__":
    main()
