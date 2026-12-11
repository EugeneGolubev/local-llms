"""kokoro-ru TTS server with an OpenAI-compatible API, for Open WebUI.

Endpoints:
  POST /v1/audio/speech   {"model", "input", "voice", "response_format", "speed"}
  GET  /v1/models, /v1/audio/voices, /health, /api/ps
  POST /api/unload        free RAM right away

Model: zaakirio/kokoro-ru (ONNX, CPU). Text -> IPA by the model's own ru_g2p.py
(RUAccent for stress, yo and homographs, then espeak-ng with the repo's ru_dict).
The model is loaded on the first request and unloaded after KOKORO_TTL seconds idle.

Settings (environment):
  KOKORO_REPO       Hugging Face repo, default zaakirio/kokoro-ru
  KOKORO_REVISION   commit to pin (default main)
  KOKORO_PRECISION  fp32 (default) or q8 (smaller, slightly worse)
  KOKORO_THREADS    onnxruntime intra-op threads, default 8
  KOKORO_TTL        idle seconds before unload, default 300 (0 = never)
  KOKORO_VOICE      default voice, default sveta
  HF_HUB_OFFLINE=1  after the first download: never go to the network
"""

from __future__ import annotations

import gc
import io
import json
import logging
import os
import re
import sys
import threading
import time
from typing import Optional

import numpy as np
import soundfile as sf
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

log = logging.getLogger("kokoro-ru")
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO").upper(),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")

REPO = os.environ.get("KOKORO_REPO", "zaakirio/kokoro-ru")
REVISION = os.environ.get("KOKORO_REVISION", "main")
PRECISION = os.environ.get("KOKORO_PRECISION", "fp32")
THREADS = int(os.environ.get("KOKORO_THREADS", "8"))
TTL = int(os.environ.get("KOKORO_TTL", "300"))
DEFAULT_VOICE = os.environ.get("KOKORO_VOICE", "sveta")
SAMPLE_RATE = 24000
MODEL_ID = "kokoro-ru"

# voice -> ONNX file (sveta and masha share the base checkpoint, dima has his own)
VOICES = {"sveta": "base", "masha": "base", "dima": "dima"}
ONNX_FILES = {
    ("base", "fp32"): "onnx/model.onnx",
    ("base", "q8"): "onnx/model_quantized.onnx",
    ("dima", "fp32"): "onnx/model_dima.onnx",
    ("dima", "q8"): "onnx/model_dima_quantized.onnx",
}
# Other names Open WebUI or OpenAI clients may send -> our voices
VOICE_ALIASES = {"alloy": "sveta", "nova": "sveta", "shimmer": "masha", "echo": "dima",
                 "onyx": "dima", "fable": "masha", "default": None}

MAX_PHONEMES = 500  # model context is 510 incl. padding
PAUSE_S = 0.15      # silence between chunks


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.repo_dir: Optional[str] = None
        self.g2p = None
        self.vocab: dict = {}
        self.sessions: dict = {}
        self.styles: dict = {}
        self.last_used = 0.0


S = State()


def _download() -> str:
    from huggingface_hub import snapshot_download
    patterns = ["ru_g2p.py", "config.json", "kokoro-config.json", "espeak-data/*", "espeak-data/**",
                "voices/*.bin"]
    patterns += [f for (_, p), f in ONNX_FILES.items() if p == PRECISION]
    path = snapshot_download(REPO, revision=REVISION, allow_patterns=patterns)
    log.info("model files: %s", path)
    return path


def _load_g2p():
    if S.g2p is not None:
        return
    t = time.time()
    S.repo_dir = _download()
    if S.repo_dir not in sys.path:
        sys.path.insert(0, S.repo_dir)
    # ru_g2p.py looks for espeak-data/ next to its resolved __file__, but in the
    # HF cache that is a symlink into blobs/, so pass the snapshot paths explicitly.
    from ru_g2p import RuG2P  # noqa: E402  (file from the model repo)
    S.g2p = RuG2P(espeak_data=os.path.join(S.repo_dir, "espeak-data"),
                  vocab_path=os.path.join(S.repo_dir, "kokoro-config.json"))
    with open(os.path.join(S.repo_dir, "config.json"), encoding="utf-8") as f:
        S.vocab = json.load(f)["vocab"]
    log.info("g2p loaded in %.1f s", time.time() - t)


def _load_voice(voice: str):
    import onnxruntime as ort
    _load_g2p()
    ckpt = VOICES[voice]
    if ckpt not in S.sessions:
        t = time.time()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = THREADS
        opts.inter_op_num_threads = 1
        S.sessions[ckpt] = ort.InferenceSession(
            os.path.join(S.repo_dir, ONNX_FILES[(ckpt, PRECISION)]), opts,
            providers=["CPUExecutionProvider"])
        log.info("onnx %s/%s loaded in %.1f s", ckpt, PRECISION, time.time() - t)
    if voice not in S.styles:
        S.styles[voice] = np.fromfile(os.path.join(S.repo_dir, "voices", f"{voice}.bin"),
                                      dtype=np.float32).reshape(-1, 256)


def unload(reason: str = "") -> bool:
    with S.lock:
        if S.g2p is None and not S.sessions:
            return False
        S.g2p = None
        S.sessions.clear()
        S.styles.clear()
        for m in [m for m in sys.modules if m == "ru_g2p" or m.startswith("ruaccent")]:
            sys.modules.pop(m, None)
        gc.collect()
        try:  # give freed memory back to the OS (glibc keeps it otherwise)
            import ctypes
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except Exception:  # noqa: BLE001
            pass
        log.info("unloaded %s", reason)
        return True


def _janitor():
    while True:
        time.sleep(15)
        if TTL > 0 and S.last_used and time.time() - S.last_used > TTL:
            if unload(f"after {TTL} s idle"):
                S.last_used = 0.0


# ---------------------------------------------------------------- text

_NUM = re.compile(r"\d+(?:[.,]\d+)?")
_SENT = re.compile(r"(?<=[.!?…;:])\s+|\n+")


def normalize(text: str) -> str:
    text = re.sub(r"[*_#`>|~]+", " ", text)            # leftover markdown
    text = re.sub(r"https?://\S+", " ", text)            # links are not read aloud
    text = text.replace("%", " процентов")

    def num(m):
        from num2words import num2words
        s = m.group(0).replace(",", ".")
        try:
            return " " + num2words(float(s) if "." in s else int(s), lang="ru") + " "
        except Exception:
            return s
    text = _NUM.sub(num, text)
    return re.sub(r"\s+", " ", text).strip()


def _ipa(text: str) -> str:
    ipa, oov = S.g2p(text)
    if oov:
        log.debug("oov: %s", oov)
    return "".join(c for c in ipa if c in S.vocab)


def chunks(text: str):
    """Sentences, and long sentences split at commas / words, each <= MAX_PHONEMES."""
    for sent in filter(None, (s.strip() for s in _SENT.split(text))):
        ipa = _ipa(sent)
        if len(ipa) <= MAX_PHONEMES:
            yield ipa
            continue
        parts = re.split(r"(?<=[,—–-])\s+", sent)
        if len(parts) == 1:
            parts = sent.split()
        buf = ""
        for p in parts:
            cand = f"{buf} {p}".strip()
            if buf and len(_ipa(cand)) > MAX_PHONEMES:
                yield _ipa(buf)[:MAX_PHONEMES]
                buf = p
            else:
                buf = cand
        if buf:
            yield _ipa(buf)[:MAX_PHONEMES]


def synth(text: str, voice: str, speed: float) -> np.ndarray:
    with S.lock:
        _load_voice(voice)
        S.last_used = time.time()
        sess = S.sessions[VOICES[voice]]
        style = S.styles[voice]
        pause = np.zeros(int(SAMPLE_RATE * PAUSE_S), np.float32)
        out = []
        for ipa in chunks(normalize(text)):
            if not ipa:
                continue
            ids = [S.vocab[c] for c in ipa]
            audio = sess.run(None, dict(
                input_ids=np.array([[0, *ids, 0]], np.int64),
                style=style[min(len(ids), len(style)) - 1][None],
                speed=np.array([speed], np.float32),
            ))[0]
            out += [np.asarray(audio, np.float32).reshape(-1), pause]
        S.last_used = time.time()
    return np.concatenate(out) if out else np.zeros(SAMPLE_RATE // 10, np.float32)


def encode(audio: np.ndarray, fmt: str) -> tuple[bytes, str]:
    if fmt == "pcm":
        return (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes(), "audio/pcm"
    sf_fmt = {"mp3": ("MP3", None, "audio/mpeg"), "wav": ("WAV", "PCM_16", "audio/wav"),
              "flac": ("FLAC", None, "audio/flac"), "opus": ("OGG", "OPUS", "audio/ogg"),
              "ogg": ("OGG", "VORBIS", "audio/ogg")}.get(fmt)
    if not sf_fmt:
        raise HTTPException(400, f"response_format {fmt!r} is not supported")
    buf = io.BytesIO()
    if sf_fmt[1] == "OPUS":  # opus needs 48 kHz
        idx = np.arange(0, len(audio), SAMPLE_RATE / 48000)
        audio = np.interp(idx, np.arange(len(audio)), audio).astype(np.float32)
        sf.write(buf, audio, 48000, format="OGG", subtype="OPUS")
    else:
        sf.write(buf, audio, SAMPLE_RATE, format=sf_fmt[0], subtype=sf_fmt[1])
    return buf.getvalue(), sf_fmt[2]


# ---------------------------------------------------------------- API

app = FastAPI(title="kokoro-ru")
threading.Thread(target=_janitor, daemon=True).start()


class SpeechRequest(BaseModel):
    model: Optional[str] = MODEL_ID
    input: str
    voice: Optional[str] = None
    response_format: Optional[str] = "mp3"
    speed: Optional[float] = 1.0


def pick_voice(v: Optional[str]) -> str:
    v = (v or "").strip().lower()
    if v in VOICES:
        return v
    return VOICE_ALIASES.get(v) or DEFAULT_VOICE


@app.post("/v1/audio/speech")
def speech(req: SpeechRequest):
    if not req.input.strip():
        raise HTTPException(400, "empty input")
    voice = pick_voice(req.voice)
    speed = min(max(req.speed or 1.0, 0.5), 2.0)
    t = time.time()
    audio = synth(req.input, voice, speed)
    data, mime = encode(audio, (req.response_format or "mp3").lower())
    log.info("tts voice=%s chars=%d audio=%.1fs took=%.2fs", voice, len(req.input),
             len(audio) / SAMPLE_RATE, time.time() - t)
    return Response(content=data, media_type=mime)


@app.get("/v1/models")
def models():
    return {"object": "list", "data": [{"id": MODEL_ID, "object": "model", "owned_by": REPO}]}


@app.get("/v1/audio/voices")
def voices():
    return {"voices": [{"id": v, "name": v} for v in VOICES]}


@app.get("/health")
def health():
    return Response("OK", media_type="text/plain")


@app.get("/api/ps")
def ps():
    return JSONResponse({"loaded": sorted(S.sessions), "g2p": S.g2p is not None,
                         "idle_s": round(time.time() - S.last_used) if S.last_used else None,
                         "ttl_s": TTL, "precision": PRECISION, "threads": THREADS})


@app.post("/api/unload")
def api_unload():
    return {"unloaded": unload("by request")}
