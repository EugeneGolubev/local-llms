"""Image gateway ("диспетчер картинок") for Open WebUI -> ComfyUI on the PC (stage 8).

Open WebUI talks to it as an OpenAI-compatible image generator. On each request it:
  1. unloads models from Ollama (keep_alive=0 via API, like launcher "3"; Ollama settings unchanged);
  2. uses ComfyUI Desktop if it is already running (never stops it), otherwise starts its own
     headless ComfyUI on a separate port with the same models;
  3. puts the prompt (seed, size) into an allowlisted workflow and queues it - no LLM in between;
  4. returns the image(s) as base64; ComfyUI also saves a copy on disk D:;
  5. after IDLE_TTL seconds without requests: /free in its own ComfyUI and stops that process.

Workflows: every *.json (ComfyUI API format, "Export (API)") or *.png made by ComfyUI
(the workflow is read from its metadata) in WORKFLOWS_DIR is a "model"; the file name is the model id.
Placeholders "{{prompt}}", "{{seed}}", "{{width}}", "{{height}}" are used if present; otherwise the
positive CLIPTextEncode of the sampler, its seed and the empty-latent size are found automatically.

Standard library only: runs with ComfyUI's own python.exe, nothing to install.

  GET  /health                         -> {"ok": true, "comfy": "off|own|gui", ...}   (no token)
  GET  /v1/models                      -> {"data": [{"id": "<workflow>"}, ...]}
  POST /v1/images/generations          {"model", "prompt", "n", "size"} -> {"data": [{"b64_json"}]}
  POST /release                        free VRAM now: /free + stop own ComfyUI
  (Authorization: Bearer <GATE_TOKEN> on everything except /health)

  python comfy_gate.py                 run the server (config: images.env next to this file)
  python comfy_gate.py --release       ask the running server to free VRAM now
  python comfy_gate.py --test MODEL "PROMPT"   one generation through the running server, timed
"""
from __future__ import annotations

import base64
import hmac
import json
import logging
import os
import random
import re
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
log = logging.getLogger("comfy_gate")

DEFAULTS = {
    "GATE_HOST": "127.0.0.1",
    "GATE_PORT": "8190",
    "GATE_TOKEN": "",
    "OLLAMA_URL": "http://127.0.0.1:11434",
    "UNLOAD_OLLAMA": "1",
    "COMFY_GUI_URL": "http://127.0.0.1:8188",       # ComfyUI Desktop, if the owner has it open
    "COMFY_PORT": "8189",                          # own headless ComfyUI
    "COMFY_DIR": r"D:\Comfy-Desktop\ComfyUI-Installs\ComfyUI\ComfyUI",
    "COMFY_PYTHON": "",                            # default: COMFY_DIR\.venv\Scripts\python.exe
    "COMFY_SHARED": r"D:\Comfy-Desktop\ComfyUI-Shared",
    "DATA_DIR": "",                                # default: COMFY_SHARED\local-llm (not OneDrive)
    "WORKFLOWS_DIR": "",                           # default: DATA_DIR\workflows
    "OUTPUT_PREFIX": "local-llm",                  # subfolder of ComfyUI output for the copies
    "IDLE_TTL": "300",
    "START_TIMEOUT": "180",
    "JOB_TIMEOUT": "300",
    "MAX_N": "4",
    "USE_CLIENT_SIZE": "0",                        # 0: keep each workflow's own size (Open WebUI sends 512x512)
}


# ---------------------------------------------------------------- config

def load_cfg(path: Path | None = None, env: dict | None = None) -> dict:
    cfg = dict(DEFAULTS)
    path = path or HERE / "images.env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"')
    for k in DEFAULTS:
        if env is not None and k in env:
            cfg[k] = env[k]
    shared = Path(cfg["COMFY_SHARED"])
    cfg["DATA_DIR"] = cfg["DATA_DIR"] or str(shared / "local-llm")
    cfg["WORKFLOWS_DIR"] = cfg["WORKFLOWS_DIR"] or str(Path(cfg["DATA_DIR"]) / "workflows")
    cfg["COMFY_PYTHON"] = cfg["COMFY_PYTHON"] or str(Path(cfg["COMFY_DIR"]) / ".venv" / "Scripts" / "python.exe")
    return cfg


# ---------------------------------------------------------------- http helpers

def http_json(url: str, body: dict | None = None, timeout: float = 10, method: str | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data is not None else "GET"),
                                 headers={"Content-Type": "application/json"} if data is not None else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw) if raw.strip() else {}


def http_bytes(url: str, timeout: float = 30) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read()


def alive(base: str, timeout: float = 2) -> bool:
    try:
        http_json(base.rstrip("/") + "/system_stats", timeout=timeout)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- workflows

def png_prompt(path: Path) -> dict:
    """API-format graph from the 'prompt' tEXt chunk that ComfyUI writes into its PNGs."""
    d = path.read_bytes()
    if d[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    i = 8
    while i + 8 <= len(d):
        n = struct.unpack(">I", d[i:i + 4])[0]
        kind, chunk = d[i + 4:i + 8], d[i + 8:i + 8 + n]
        i += 12 + n
        if kind == b"tEXt" and b"\0" in chunk:
            k, v = chunk.split(b"\0", 1)
            if k == b"prompt":
                return json.loads(v.decode("latin-1"))
    raise ValueError("no ComfyUI workflow in PNG metadata")


def list_workflows(cfg: dict) -> dict[str, Path]:
    d = Path(cfg["WORKFLOWS_DIR"])
    if not d.is_dir():
        return {}
    out = {}
    for p in sorted(d.iterdir()):
        if p.suffix.lower() in (".json", ".png") and re.fullmatch(r"[\w.\- ]+", p.stem):
            out.setdefault(p.stem, p)
    return out


def load_workflow(path: Path) -> dict:
    g = png_prompt(path) if path.suffix.lower() == ".png" else json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(g, dict) or not all(isinstance(n, dict) and "class_type" in n for n in g.values()):
        raise ValueError("not a ComfyUI API-format workflow (use Export (API))")
    return g


def _ref(v):
    return v[0] if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) else None


SAMPLERS = ("KSampler", "KSamplerAdvanced", "SamplerCustom", "SamplerCustomAdvanced")
LATENTS = ("EmptyLatentImage", "EmptySD3LatentImage", "EmptyHunyuanLatentVideo", "EmptyFlux2LatentImage")


def _find_text_node(g: dict, start: str) -> str | None:
    """Follow conditioning links back from a sampler input to the CLIPTextEncode-like node."""
    seen, todo = set(), [start]
    while todo:
        nid = todo.pop(0)
        if nid in seen or nid not in g:
            continue
        seen.add(nid)
        node = g[nid]
        if "text" in node.get("inputs", {}) and isinstance(node["inputs"]["text"], str):
            return nid
        for v in node.get("inputs", {}).values():
            r = _ref(v)
            if r:
                todo.append(r)
    return None


def apply_params(graph: dict, prompt: str, seed: int, width: int | None, height: int | None,
                 prefix: str) -> dict:
    g = json.loads(json.dumps(graph))
    raw = json.dumps(g)
    if "{{prompt}}" in raw:
        def sub(x):
            if isinstance(x, dict):
                return {k: sub(v) for k, v in x.items()}
            if isinstance(x, list):
                return [sub(v) for v in x]
            if x == "{{seed}}":
                return seed
            if x == "{{width}}":
                return width or 1024
            if x == "{{height}}":
                return height or 1024
            if isinstance(x, str) and "{{prompt}}" in x:
                return x.replace("{{prompt}}", prompt)
            return x
        g = sub(g)
    else:
        samplers = [nid for nid, n in g.items() if n["class_type"] in SAMPLERS]
        text_id = None
        for sid in samplers:
            pos = _ref(g[sid]["inputs"].get("positive"))
            if pos:
                text_id = _find_text_node(g, pos)
                if text_id:
                    break
        if not text_id:
            raise ValueError("prompt node not found: add \"{{prompt}}\" to the workflow")
        g[text_id]["inputs"]["text"] = prompt
        for nid, n in g.items():
            ins = n["inputs"]
            if n["class_type"] in SAMPLERS:
                for k in ("seed", "noise_seed"):
                    if isinstance(ins.get(k), int):
                        ins[k] = seed
            if n["class_type"] == "RandomNoise" and isinstance(ins.get("noise_seed"), int):
                ins["noise_seed"] = seed
    if width and height:
        for n in g.values():
            ins = n["inputs"]
            if n["class_type"] in LATENTS or n["class_type"].startswith("ModelSampling"):
                if isinstance(ins.get("width"), int):
                    ins["width"] = width
                if isinstance(ins.get("height"), int):
                    ins["height"] = height
    for n in g.values():
        if n["class_type"] == "SaveImage":
            base = str(n["inputs"].get("filename_prefix") or "img").replace("\\", "/").split("/")[-1]
            n["inputs"]["filename_prefix"] = f"{prefix}/{base}"
    return g


def parse_size(size) -> tuple[int | None, int | None]:
    m = re.fullmatch(r"\s*(\d{2,5})\s*x\s*(\d{2,5})\s*", str(size or ""))
    if not m:
        return None, None
    w, h = (min(max(int(v), 256), 2048) // 16 * 16 for v in m.groups())
    return w, h


# ---------------------------------------------------------------- gateway

class Busy(Exception):
    pass


class Gate:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.lock = threading.Lock()          # one generation at a time
        self.state_lock = threading.RLock()   # protects proc / last_used
        self.proc: subprocess.Popen | None = None
        self.last_used = 0.0
        self.own_url = f"http://127.0.0.1:{cfg['COMFY_PORT']}"

    # -- Ollama
    def unload_ollama(self) -> list[str]:
        if self.cfg["UNLOAD_OLLAMA"] != "1":
            return []
        base = self.cfg["OLLAMA_URL"].rstrip("/")
        try:
            models = [m.get("name") or m.get("model") for m in http_json(base + "/api/ps").get("models", [])]
        except Exception as e:
            log.warning("ollama ps failed: %s", e)
            return []
        for m in models:
            try:
                http_json(base + "/api/generate", {"model": m, "keep_alive": 0}, timeout=60)
            except Exception as e:
                log.warning("ollama unload %s failed: %s", m, e)
        deadline = time.monotonic() + 30
        while models and time.monotonic() < deadline:
            try:
                if not http_json(base + "/api/ps").get("models"):
                    break
            except Exception:
                break
            time.sleep(0.5)
        if models:
            log.info("ollama unloaded: %s", ", ".join(models))
        return models

    # -- ComfyUI process
    def comfy_mode(self) -> str:
        with self.state_lock:
            if self.proc and self.proc.poll() is None:
                return "own"
        return "gui" if alive(self.cfg["COMFY_GUI_URL"]) else "off"

    def _extra_paths_yaml(self) -> Path:
        models = Path(self.cfg["COMFY_SHARED"]) / "models"
        lines = ["local_llm:", f"  base_path: {models.as_posix()}"]
        if models.is_dir():
            lines += [f"  {p.name}: {p.name}" for p in sorted(models.iterdir()) if p.is_dir()]
        y = Path(self.cfg["DATA_DIR"]) / "extra_model_paths.yaml"
        y.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return y

    def comfy_cmd(self) -> list[str]:
        data = Path(self.cfg["DATA_DIR"])
        shared = Path(self.cfg["COMFY_SHARED"])
        (data / "comfy-user").mkdir(parents=True, exist_ok=True)
        return [self.cfg["COMFY_PYTHON"], "main.py",
                "--listen", "127.0.0.1", "--port", str(self.cfg["COMFY_PORT"]),
                "--extra-model-paths-config", str(self._extra_paths_yaml()),
                "--output-directory", str(shared / "output"),
                "--input-directory", str(shared / "input"),
                "--user-directory", str(data / "comfy-user"),
                "--disable-auto-launch"]

    def ensure_comfy(self) -> str:
        """Base URL of a running ComfyUI; starts our own if neither ours nor the GUI one runs."""
        with self.state_lock:
            if self.proc and self.proc.poll() is None:
                return self.own_url
            if alive(self.cfg["COMFY_GUI_URL"]):
                return self.cfg["COMFY_GUI_URL"]
            Path(self.cfg["DATA_DIR"]).mkdir(parents=True, exist_ok=True)
            logf = open(Path(self.cfg["DATA_DIR"]) / "comfyui-headless.log", "ab")
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            t0 = time.monotonic()
            log.info("starting ComfyUI on port %s", self.cfg["COMFY_PORT"])
            self.proc = subprocess.Popen(self.comfy_cmd(), cwd=self.cfg["COMFY_DIR"], stdout=logf,
                                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=flags)
            logf.close()
            deadline = t0 + float(self.cfg["START_TIMEOUT"])
            while time.monotonic() < deadline:
                if self.proc.poll() is not None:
                    raise RuntimeError(f"ComfyUI exited with code {self.proc.returncode}, see comfyui-headless.log")
                if alive(self.own_url, timeout=1):
                    log.info("ComfyUI up in %.1fs", time.monotonic() - t0)
                    return self.own_url
                time.sleep(0.5)
            self._stop_proc()
            raise RuntimeError("ComfyUI did not start in time")

    def _stop_proc(self):
        p = self.proc
        self.proc = None
        if p and p.poll() is None:
            if os.name == "nt":
                # venv python.exe is a launcher: the real ComfyUI is its child -> kill the whole tree
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            p.terminate()
            try:
                p.wait(20)
            except subprocess.TimeoutExpired:
                p.kill()

    def release(self, reason: str = "manual") -> str:
        """Free VRAM: /free + stop our own ComfyUI. ComfyUI Desktop (GUI) is never stopped."""
        with self.state_lock:
            if self.proc and self.proc.poll() is None:
                try:
                    http_json(self.own_url + "/free", {"unload_models": True, "free_memory": True}, timeout=10)
                except Exception:
                    pass
                self._stop_proc()
                log.info("ComfyUI stopped (%s)", reason)
                return "stopped"
            self.proc = None
        return "gui-not-touched" if alive(self.cfg["COMFY_GUI_URL"]) else "already-off"

    def idle_loop(self, stop: threading.Event, tick: float = 5):
        ttl = float(self.cfg["IDLE_TTL"])
        while not stop.wait(tick):
            with self.state_lock:
                own = self.proc is not None and self.proc.poll() is None
                idle = time.monotonic() - self.last_used
            if own and idle >= ttl and not self.lock.locked():
                self.release(f"idle {int(idle)}s")

    # -- generation
    def run_job(self, base: str, graph: dict) -> list[bytes]:
        res = http_json(base + "/prompt", {"prompt": graph, "client_id": str(uuid.uuid4())}, timeout=30)
        pid = res["prompt_id"]
        deadline = time.monotonic() + float(self.cfg["JOB_TIMEOUT"])
        while time.monotonic() < deadline:
            h = http_json(f"{base}/history/{pid}", timeout=10).get(pid)
            if h:
                st = h.get("status", {})
                if st.get("status_str") == "error":
                    msgs = [m[1].get("exception_message", "") for m in st.get("messages", [])
                            if m and m[0] == "execution_error"]
                    raise RuntimeError("ComfyUI error: " + ("; ".join(msgs) or "execution failed"))
                if st.get("completed", True):
                    imgs = []
                    for out in h.get("outputs", {}).values():
                        for im in out.get("images", []):
                            if im.get("type", "output") != "output":
                                continue
                            q = urllib.parse.urlencode({"filename": im["filename"],
                                                        "subfolder": im.get("subfolder", ""), "type": "output"})
                            imgs.append(http_bytes(f"{base}/view?{q}"))
                    if not imgs:
                        raise RuntimeError("workflow produced no saved images (needs a SaveImage node)")
                    return imgs
            time.sleep(0.5)
        try:
            http_json(base + "/interrupt", {}, timeout=5)
        except Exception:
            pass
        raise TimeoutError("generation timed out")

    def generate(self, model: str, prompt: str, n: int = 1, size=None) -> list[bytes]:
        flows = list_workflows(self.cfg)
        if model not in flows:
            if len(flows) == 1 and model in ("", None):
                model = next(iter(flows))
            else:
                raise KeyError(model)
        graph = load_workflow(flows[model])
        w, h = parse_size(size) if self.cfg["USE_CLIENT_SIZE"] == "1" else (None, None)
        n = max(1, min(int(n or 1), int(self.cfg["MAX_N"])))
        if not self.lock.acquire(timeout=1):
            raise Busy()
        try:
            t0 = time.monotonic()
            with self.state_lock:
                self.last_used = time.monotonic()
            self.unload_ollama()
            base = self.ensure_comfy()
            imgs = []
            for _ in range(n):
                g = apply_params(graph, prompt, random.randint(1, 2**48), w, h, self.cfg["OUTPUT_PREFIX"])
                imgs += self.run_job(base, g)
            log.info("generated model=%s n=%d size=%s in %.1fs", model, n, size or "default",
                     time.monotonic() - t0)
            return imgs
        finally:
            with self.state_lock:
                self.last_used = time.monotonic()
            self.lock.release()


# ---------------------------------------------------------------- HTTP server

def make_handler(gate: Gate):
    token = gate.cfg["GATE_TOKEN"]

    class H(BaseHTTPRequestHandler):
        server_version = "comfy-gate"

        def log_message(self, fmt, *args):  # no prompts, no addresses
            pass

        def _send(self, code: int, obj: dict):
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _err(self, code: int, msg: str):
            self._send(code, {"error": {"message": msg}})

        def _authed(self) -> bool:
            got = self.headers.get("Authorization", "")
            if token and hmac.compare_digest(got.encode(), f"Bearer {token}".encode()):
                return True
            self._err(401, "unauthorized")
            return False

        def _path(self) -> str:
            p = urllib.parse.urlparse(self.path).path.rstrip("/")
            return p[3:] if p.startswith("/v1/") else p

        def do_GET(self):
            p = self._path()
            if p == "/health":
                return self._send(200, {"ok": True, "comfy": gate.comfy_mode(),
                                        "busy": gate.lock.locked(), "workflows": len(list_workflows(gate.cfg))})
            if not self._authed():
                return
            if p == "/models":
                return self._send(200, {"object": "list", "data": [
                    {"id": k, "object": "model", "owned_by": "comfyui"} for k in list_workflows(gate.cfg)]})
            self._err(404, "not found")

        def do_POST(self):
            p = self._path()
            if not self._authed():
                return
            if p == "/release":
                return self._send(200, {"ok": True, "result": gate.release()})
            if p != "/images/generations":
                return self._err(404, "not found")
            try:
                req = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                prompt = str(req.get("prompt") or "").strip()
            except Exception:
                return self._err(400, "bad json")
            if not prompt:
                return self._err(400, "empty prompt")
            try:
                imgs = gate.generate(str(req.get("model") or ""), prompt, req.get("n") or 1, req.get("size"))
            except KeyError:
                return self._err(400, "unknown workflow; available: " + ", ".join(list_workflows(gate.cfg)))
            except Busy:
                return self._err(429, "busy: another image is being generated")
            except ValueError as e:
                return self._err(400, str(e))
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="replace")[:500]
                log.warning("ComfyUI rejected workflow: %s", detail)
                return self._err(502, "ComfyUI rejected the workflow: " + detail)
            except Exception as e:
                log.warning("generation failed: %s", e)
                return self._err(500, str(e))
            self._send(200, {"created": int(time.time()),
                             "data": [{"b64_json": base64.b64encode(b).decode()} for b in imgs]})

    return H


def serve(cfg: dict) -> tuple[ThreadingHTTPServer, Gate, threading.Event]:
    if not cfg["GATE_TOKEN"]:
        raise SystemExit("GATE_TOKEN is empty: set it in images.env")
    gate = Gate(cfg)
    srv = ThreadingHTTPServer((cfg["GATE_HOST"], int(cfg["GATE_PORT"])), make_handler(gate))
    stop = threading.Event()
    threading.Thread(target=gate.idle_loop, args=(stop,), daemon=True).start()
    return srv, gate, stop


def main():
    cfg = load_cfg()
    if "--test" in sys.argv:
        i = sys.argv.index("--test")
        model, prompt = sys.argv[i + 1], " ".join(sys.argv[i + 2:]) or "a red fox in the snow, photo"
        req = urllib.request.Request(f"http://127.0.0.1:{cfg['GATE_PORT']}/v1/images/generations",
                                     data=json.dumps({"model": model, "prompt": prompt}).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {cfg['GATE_TOKEN']}",
                                              "Content-Type": "application/json"})
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=float(cfg["JOB_TIMEOUT"]) + 200) as r:
                n = len(json.loads(r.read())["data"])
            print(f"OK {n} image(s) in {time.monotonic() - t0:.1f}s; copy in "
                  f"{Path(cfg['COMFY_SHARED']) / 'output' / cfg['OUTPUT_PREFIX']}")
        except urllib.error.HTTPError as e:
            print(f"FAIL {e.code}: {e.read().decode(errors='replace')[:500]}")
            sys.exit(1)
        except Exception as e:
            print(f"FAIL: {e}")
            sys.exit(1)
        return
    if "--release" in sys.argv:
        req = urllib.request.Request(f"http://127.0.0.1:{cfg['GATE_PORT']}/release", data=b"{}", method="POST",
                                     headers={"Authorization": f"Bearer {cfg['GATE_TOKEN']}"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                print(json.loads(r.read())["result"])
        except Exception as e:
            print(f"gateway not reachable: {e}")
            sys.exit(1)
        return
    Path(cfg["DATA_DIR"]).mkdir(parents=True, exist_ok=True)
    handlers = [logging.FileHandler(Path(cfg["DATA_DIR"]) / "comfy-gate.log", encoding="utf-8")]
    if sys.stderr:  # None under pythonw.exe (no console)
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)
    srv, gate, stop = serve(cfg)
    log.info("comfy-gate on %s:%s, workflows: %s", cfg["GATE_HOST"], cfg["GATE_PORT"],
             ", ".join(list_workflows(cfg)) or "none")
    try:
        srv.serve_forever()
    finally:
        stop.set()
        gate.release("shutdown")


if __name__ == "__main__":
    main()
