# kokoro-ru: OpenAI-compatible TTS (/v1/audio/speech) for Open WebUI.
# Model: zaakirio/kokoro-ru (Russian port of Kokoro-82M), ONNX on CPU.
# Stress / yo / homographs: RUAccent via the model's own ru_g2p.py.
FROM python:3.11-slim

# espeak-ng: phonemizer backend (the model repo ships its own patched espeak-data/ru_dict).
RUN apt-get update \
 && apt-get install -y --no-install-recommends espeak-ng libsndfile1 \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY server.py /app/server.py

# All downloaded models live in the volume mounted at /cache (HF_HOME).
ENV HF_HOME=/cache/hf \
    HF_HUB_DISABLE_TELEMETRY=1 \
    DO_NOT_TRACK=1 \
    PYTHONUNBUFFERED=1

RUN useradd -m -u 1000 app && mkdir -p /cache && chown app /cache
USER app
WORKDIR /app
EXPOSE 8880
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8880", "--workers", "1"]
