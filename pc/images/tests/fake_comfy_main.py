"""Fake ComfyUI server for tests: started by the gateway as `python main.py --port N ...`.

Implements just enough of the API: /system_stats, /prompt, /history/<id>, /view, /free, /interrupt.
Writes the received graphs to received.jsonl next to this file so tests can inspect them.
A prompt whose text contains "FAIL" ends with an execution error.
"""
import json
import struct
import sys
import threading
import time
import uuid
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
PORT = int(sys.argv[sys.argv.index("--port") + 1])
STARTUP_DELAY = float((HERE / "startup_delay.txt").read_text()) if (HERE / "startup_delay.txt").exists() else 0.3
HISTORY = {}


def tiny_png() -> bytes:
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"\x00\xff\x00\x00"
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj=None, raw=None, ctype="application/json"):
        body = raw if raw is not None else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/system_stats":
            return self._send(200, {"system": {"comfyui_version": "fake"}, "devices": []})
        if p.startswith("/history/"):
            pid = p.split("/")[-1]
            return self._send(200, {pid: HISTORY[pid]} if pid in HISTORY else {})
        if p == "/view":
            return self._send(200, raw=tiny_png(), ctype="image/png")
        self._send(404, {})

    def do_POST(self):
        p = urlparse(self.path).path
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if p == "/prompt":
            graph = body["prompt"]
            with open(HERE / "received.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"port": PORT, "graph": graph}) + "\n")
            pid = str(uuid.uuid4())
            fail = "FAIL" in json.dumps(graph)

            def finish():
                time.sleep(0.2)
                if fail:
                    HISTORY[pid] = {"status": {"status_str": "error", "completed": False, "messages": [
                        ["execution_error", {"exception_message": "boom"}]]}, "outputs": {}}
                else:
                    HISTORY[pid] = {"status": {"status_str": "success", "completed": True},
                                    "outputs": {"9": {"images": [{"filename": "x.png", "subfolder": "local-llm",
                                                                  "type": "output"}]}}}
            threading.Thread(target=finish, daemon=True).start()
            return self._send(200, {"prompt_id": pid, "number": 1})
        if p in ("/free", "/interrupt"):
            with open(HERE / "calls.log", "a") as f:
                f.write(f"{PORT} {p}\n")
            return self._send(200, {})
        self._send(404, {})


if __name__ == "__main__":
    time.sleep(STARTUP_DELAY)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
