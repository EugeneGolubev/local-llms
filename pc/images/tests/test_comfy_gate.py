"""Tests for comfy_gate.py with a fake Ollama and a fake ComfyUI (no GPU, no ComfyUI needed).

  python -m unittest discover -s pc/images/tests -v
"""
import base64
import json
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import comfy_gate as cg  # noqa: E402

TOKEN = "test-token"

# Shapes of the owner's two workflows (API format, from PNG metadata), prompts replaced.
KREA = {
    "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "krea.safetensors", "weight_dtype": "fp8_e4m3fn"}},
    "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "te.safetensors", "type": "krea2", "device": "default"}},
    "3": {"class_type": "VAELoader", "inputs": {"vae_name": "vae.safetensors"}},
    "4": {"class_type": "ModelSamplingFlux", "inputs": {"model": ["11", 0], "max_shift": 1.15, "base_shift": 1.15,
                                                        "width": 1024, "height": 1344}},
    "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": "old positive"}},
    "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": "blurry"}},
    "7": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 1024, "height": 1344, "batch_size": 1}},
    "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "positive": ["5", 0], "negative": ["6", 0],
                                               "latent_image": ["7", 0], "seed": 1000, "steps": 8, "cfg": 1.3,
                                               "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
    "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
    "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": "coloss"}},
    "11": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": "l.safetensors",
                                                           "strength_model": 0.5}},
}
ZIMG = {
    "9": {"class_type": "SaveImage", "inputs": {"images": ["57:8", 0], "filename_prefix": "z-image-turbo"}},
    "57:30": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen.safetensors", "type": "lumina2"}},
    "57:33": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["57:27", 0]}},
    "57:8": {"class_type": "VAEDecode", "inputs": {"samples": ["57:3", 0], "vae": ["57:29", 0]}},
    "57:29": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
    "57:28": {"class_type": "UNETLoader", "inputs": {"unet_name": "z.safetensors", "weight_dtype": "default"}},
    "57:27": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["57:30", 0], "text": "old"}},
    "57:13": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 2048, "height": 2048, "batch_size": 1}},
    "57:11": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["57:28", 0], "shift": 3.0}},
    "57:3": {"class_type": "KSampler", "inputs": {"model": ["57:11", 0], "positive": ["57:27", 0],
                                                  "negative": ["57:33", 0], "latent_image": ["57:13", 0],
                                                  "seed": 5, "steps": 8, "cfg": 1.0}},
}


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def png_with_prompt(graph: dict) -> bytes:
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + chunk(b"tEXt", b"prompt\0" + json.dumps(graph).encode())
            + chunk(b"IDAT", zlib.compress(b"\x00\x00\x00\x00")) + chunk(b"IEND", b""))


class FakeOllama:
    def __init__(self):
        self.loaded = ["gemma-4-12b-lms:latest"]
        self.unload_calls = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, obj):
                b = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                self._send({"models": [{"name": m, "model": m} for m in outer.loaded]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if body.get("keep_alive") == 0:
                    outer.unload_calls.append(body["model"])
                    outer.loaded = [m for m in outer.loaded if m != body["model"]]
                self._send({"done": True})

        self.port = free_port()
        self.srv = ThreadingHTTPServer(("127.0.0.1", self.port), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()


class PureTests(unittest.TestCase):
    def test_auto_params_krea(self):
        g = cg.apply_params(KREA, "кот в шляпе", 42, 832, 1216, "local-llm")
        self.assertEqual(g["5"]["inputs"]["text"], "кот в шляпе")
        self.assertEqual(g["6"]["inputs"]["text"], "blurry")          # negative untouched
        self.assertEqual(g["8"]["inputs"]["seed"], 42)
        self.assertEqual((g["7"]["inputs"]["width"], g["7"]["inputs"]["height"]), (832, 1216))
        self.assertEqual((g["4"]["inputs"]["width"], g["4"]["inputs"]["height"]), (832, 1216))
        self.assertEqual(g["10"]["inputs"]["filename_prefix"], "local-llm/coloss")
        self.assertEqual(KREA["5"]["inputs"]["text"], "old positive")  # original not mutated

    def test_auto_params_zimage_keeps_default_size(self):
        g = cg.apply_params(ZIMG, "a cat", 7, None, None, "local-llm")
        self.assertEqual(g["57:27"]["inputs"]["text"], "a cat")
        self.assertEqual(g["57:13"]["inputs"]["width"], 2048)
        self.assertEqual(g["57:3"]["inputs"]["seed"], 7)

    def test_placeholders(self):
        t = {"1": {"class_type": "CLIPTextEncode", "inputs": {"text": "photo, {{prompt}}"}},
             "2": {"class_type": "KSampler", "inputs": {"seed": "{{seed}}"}},
             "3": {"class_type": "EmptyLatentImage", "inputs": {"width": "{{width}}", "height": "{{height}}"}}}
        g = cg.apply_params(t, 'say "hi"', 9, 512, 768, "p")
        self.assertEqual(g["1"]["inputs"]["text"], 'photo, say "hi"')
        self.assertEqual(g["2"]["inputs"]["seed"], 9)
        self.assertEqual(g["3"]["inputs"]["width"], 512)

    def test_no_prompt_node(self):
        with self.assertRaises(ValueError):
            cg.apply_params({"1": {"class_type": "SaveImage", "inputs": {}}}, "x", 1, None, None, "p")

    def test_parse_size(self):
        self.assertEqual(cg.parse_size("1024x1344"), (1024, 1344))
        self.assertEqual(cg.parse_size("100x5000"), (256, 2048))
        self.assertEqual(cg.parse_size("1000x1000"), (992, 992))
        self.assertEqual(cg.parse_size(None), (None, None))
        self.assertEqual(cg.parse_size("auto"), (None, None))

    def test_png_and_listing(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "z-image.png").write_bytes(png_with_prompt(ZIMG))
            (Path(d) / "krea.json").write_text(json.dumps(KREA))
            (Path(d) / "bad name!.json").write_text("{}")
            (Path(d) / "notes.txt").write_text("x")
            flows = cg.list_workflows({"WORKFLOWS_DIR": d})
            self.assertEqual(sorted(flows), ["krea", "z-image"])
            self.assertEqual(cg.load_workflow(flows["z-image"]), ZIMG)
            (Path(d) / "ui.json").write_text(json.dumps({"nodes": [], "links": []}))
            with self.assertRaises(ValueError):
                cg.load_workflow(Path(d) / "ui.json")


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        comfy_dir = self.tmp / "comfy"
        comfy_dir.mkdir()
        shutil.copy(HERE / "fake_comfy_main.py", comfy_dir / "main.py")
        shared = self.tmp / "shared"
        for sub in ("models/diffusion_models", "models/text_encoders", "input", "output"):
            (shared / sub).mkdir(parents=True)
        self.ollama = FakeOllama()
        self.gui_port = free_port()
        cfg = cg.load_cfg(self.tmp / "none.env", env={
            "GATE_PORT": str(free_port()), "GATE_TOKEN": TOKEN, "OLLAMA_URL": f"http://127.0.0.1:{self.ollama.port}",
            "COMFY_GUI_URL": f"http://127.0.0.1:{self.gui_port}", "COMFY_PORT": str(free_port()),
            "COMFY_DIR": str(comfy_dir), "COMFY_PYTHON": sys.executable, "COMFY_SHARED": str(shared),
            "IDLE_TTL": "300", "USE_CLIENT_SIZE": "1", "START_TIMEOUT": "20", "JOB_TIMEOUT": "10"})
        self.cfg = cfg
        wf = Path(cfg["WORKFLOWS_DIR"])
        wf.mkdir(parents=True)
        (wf / "krea.json").write_text(json.dumps(KREA))
        (wf / "z-image.png").write_bytes(png_with_prompt(ZIMG))
        self.srv, self.gate, self.stop = cg.serve(cfg)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{cfg['GATE_PORT']}"
        self.comfy_dir = comfy_dir
        self.gui = None

    def tearDown(self):
        self.stop.set()
        self.gate.release("test")
        self.srv.shutdown()
        self.srv.server_close()
        self.ollama.close()
        if self.gui:
            self.gui.kill()
            self.gui.wait()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, path, body=None, token=TOKEN):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def received(self):
        f = self.comfy_dir / "received.jsonl"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []

    def test_auth_and_models(self):
        self.assertEqual(self.call("/v1/models", token="wrong")[0], 401)
        code, res = self.call("/v1/models")
        self.assertEqual(code, 200)
        self.assertEqual([m["id"] for m in res["data"]], ["krea", "z-image"])
        with urllib.request.urlopen(self.base + "/health") as r:
            self.assertEqual(json.loads(r.read())["comfy"], "off")

    def test_generate_starts_comfy_unloads_ollama_and_release(self):
        code, res = self.call("/v1/images/generations",
                              {"model": "krea", "prompt": "рыжий кот", "n": 2, "size": "832x1216"})
        self.assertEqual(code, 200, res)
        self.assertEqual(len(res["data"]), 2)
        self.assertTrue(base64.b64decode(res["data"][0]["b64_json"]).startswith(b"\x89PNG"))
        self.assertEqual(self.ollama.unload_calls, ["gemma-4-12b-lms:latest"])
        got = self.received()
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0]["port"], int(self.cfg["COMFY_PORT"]))
        self.assertEqual(got[0]["graph"]["5"]["inputs"]["text"], "рыжий кот")
        self.assertNotEqual(got[0]["graph"]["8"]["inputs"]["seed"], got[1]["graph"]["8"]["inputs"]["seed"])
        self.assertEqual(self.gate.comfy_mode(), "own")
        yaml = (Path(self.cfg["DATA_DIR"]) / "extra_model_paths.yaml").read_text()
        self.assertIn("diffusion_models: diffusion_models", yaml)
        self.assertEqual(got[0]["graph"]["7"]["inputs"]["width"], 832)
        # second request reuses the running ComfyUI
        proc = self.gate.proc
        self.assertEqual(self.call("/v1/images/generations", {"model": "z-image", "prompt": "a cat"})[0], 200)
        self.assertIs(self.gate.proc, proc)
        # manual release
        code, res = self.call("/release", {})
        self.assertEqual(res["result"], "stopped")
        self.assertEqual(self.gate.comfy_mode(), "off")
        self.assertIn("/free", (self.comfy_dir / "calls.log").read_text())

    def test_client_size_ignored_by_default(self):
        self.gate.cfg["USE_CLIENT_SIZE"] = "0"
        self.assertEqual(self.call("/v1/images/generations",
                                   {"model": "krea", "prompt": "x", "size": "512x512"})[0], 200)
        self.assertEqual(self.received()[0]["graph"]["7"]["inputs"]["width"], 1024)

    def test_unknown_workflow_and_empty_prompt(self):
        code, res = self.call("/v1/images/generations", {"model": "nope", "prompt": "x"})
        self.assertEqual(code, 400)
        self.assertIn("krea", res["error"]["message"])
        self.assertEqual(self.call("/v1/images/generations", {"model": "krea", "prompt": "  "})[0], 400)
        self.assertEqual(self.gate.comfy_mode(), "off")  # nothing started

    def test_execution_error(self):
        code, res = self.call("/v1/images/generations", {"model": "krea", "prompt": "FAIL please"})
        self.assertEqual(code, 500)
        self.assertIn("boom", res["error"]["message"])

    def test_busy(self):
        self.gate.lock.acquire()
        try:
            self.assertEqual(self.call("/v1/images/generations", {"model": "krea", "prompt": "x"})[0], 429)
        finally:
            self.gate.lock.release()

    def test_idle_release(self):
        self.gate.cfg["IDLE_TTL"] = "1"
        stop = threading.Event()
        threading.Thread(target=self.gate.idle_loop, args=(stop, 0.2), daemon=True).start()
        try:
            self.assertEqual(self.call("/v1/images/generations", {"model": "krea", "prompt": "x"})[0], 200)
            self.assertEqual(self.gate.comfy_mode(), "own")
            deadline = time.time() + 10
            while self.gate.comfy_mode() != "off" and time.time() < deadline:
                time.sleep(0.2)
            self.assertEqual(self.gate.comfy_mode(), "off")
        finally:
            stop.set()

    def test_uses_gui_comfy_and_never_stops_it(self):
        gui_dir = self.tmp / "gui"
        gui_dir.mkdir()
        shutil.copy(HERE / "fake_comfy_main.py", gui_dir / "main.py")
        self.gui = subprocess.Popen([sys.executable, "main.py", "--port", str(self.gui_port)], cwd=gui_dir)
        deadline = time.time() + 10
        while not cg.alive(f"http://127.0.0.1:{self.gui_port}") and time.time() < deadline:
            time.sleep(0.1)
        self.assertEqual(self.call("/v1/images/generations", {"model": "krea", "prompt": "x"})[0], 200)
        self.assertIsNone(self.gate.proc)                     # own ComfyUI not started
        self.assertTrue((gui_dir / "received.jsonl").exists())
        self.assertEqual(self.call("/release", {})[1]["result"], "gui-not-touched")
        self.assertIsNone(self.gui.poll())                    # GUI ComfyUI still running


if __name__ == "__main__":
    unittest.main()
