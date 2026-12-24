"""A machine downloads the layers it holds, and nothing else of the model: from a stand-in for Hugging Face on this computer, that
loses connections, the model cut in several files as the largest ones are.

    uv run python tests/test_weights.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin import weights as W  # noqa: E402

whole = W.gguf_path("qwen3.5-0.8b", "Q8_0")  # the real one, before the stand-in takes its place
tmp = Path(tempfile.mkdtemp())
served, etag, asked, failing = {}, "one", Counter(), set()


class Hub(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_HEAD(self):
        """Like the real one: the file is somewhere else, for who does not ask for its own protocol."""
        path = served.get(self.path.split("/")[-1])
        asked["HEAD"] += 1
        if asked["HEAD"] == 1:  # no answer
            self.close_connection = True
            return self.connection.close()
        away = path and self.headers["Accept"] == "*/*"
        self.send_response(302 if away else 200 if path else 404)
        self.send_header("X-Repo-Commit", "c" * 40)
        self.send_header("X-Linked-ETag", f'"{etag}"')
        self.send_header("X-Linked-Size", str(path.stat().st_size if path else 0))
        if away:
            self.send_header("Location", f"http://localhost:{self.server.server_port}/files/{self.path.split('/')[-1]}")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        assert self.path.startswith("/files/"), "the site itself was asked for a block: it refuses after 3,000"
        path = served[self.path.split("/")[-1]]
        a, b = map(int, self.headers["Range"].removeprefix("bytes=").split("-"))
        asked[path.name, a] += 1
        lost = asked[path.name, a] == 1 and a // W.BLOCK % 7 == 3  # one block out of seven fails the first time
        if lost:
            failing.add((path.name, a))
            self.close_connection = True
            if a // W.BLOCK % 2:  # before an answer, or in the middle of it
                return self.connection.close()
        with open(path, "rb") as f:
            f.seek(a)
            data = f.read(b + 1 - a)
        self.send_response(206)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data[:len(data) // 2] if lost else data)


def in_pieces(path: str, out: Path, each: int):
    """The same model in several files."""
    import gguf
    r = gguf.GGUFReader(path)
    w = gguf.GGUFWriter(out, r.get_field("general.architecture").contents(), split_max_tensors=each)
    for f in r.fields.values():
        if not f.name.startswith("GGUF.") and f.name != "general.architecture":
            w.add_key_value(f.name, f.contents(), f.types[0], f.types[-1] if f.types[0] == gguf.GGUFValueType.ARRAY else None)
    for t in r.tensors:
        w.add_tensor(t.name, t.data, raw_dtype=t.tensor_type)
    w.write_header_to_file()
    w.write_kv_data_to_file()
    w.write_tensors_to_file()
    w.close()


def on_disk() -> int:
    return sum(p.stat().st_blocks * 512 for p in W.HOME.rglob("*.gguf"))


def compute(path: str, l0: int, l1: int) -> np.ndarray:
    from blin.engines import LlamaCppShard
    sh = LlamaCppShard(path, l0, l1, gpu_layers=0)
    x = np.random.default_rng(0).normal(0, 1, (5, sh.w_in)).astype(np.float32) if l0 else np.arange(5, dtype=np.int32)
    y = sh.forward(0, 0, x, "h" if l1 < sh.n_layer else "k")
    sh.close()
    return y


try:
    hub = ThreadingHTTPServer(("127.0.0.1", 0), Hub)
    threading.Thread(target=hub.serve_forever, daemon=True).start()
    from huggingface_hub import constants
    constants.ENDPOINT = f"http://127.0.0.1:{hub.server_port}"
    constants.HUGGINGFACE_CO_URL_TEMPLATE = constants.ENDPOINT + "/{repo_id}/resolve/{revision}/{filename}"
    W.HOME, W.BLOCK, W.time = tmp / "models", 1 << 20, SimpleNamespace(sleep=lambda s: None)
    in_pieces(whole, tmp / "Big-Q8_0.gguf", 120)
    served |= {p.name: p for p in tmp.glob("Big-Q8_0-*.gguf")} | {"Small-Q8_0.gguf": Path(whole)}
    first = min(served)
    assert first.startswith("Big-Q8_0-00001-of-0000") and len(served) > 3, served

    # ---- its name ----
    model, quant = W.pinned(f"maker/Big-GGUF/Q8_0/{first}", "Q8_0")
    assert (model, quant, W.title(model)) == (f"maker/Big-GGUF@{'c' * 40}/Q8_0/{first}", "Q8_0", "Big"), (model, quant, W.title(model))
    for wrong in ("../x/y.gguf", "a/b/../c.gguf", "a/b/.c.gguf", "/etc/passwd", "a/b/c.gguf/../d", "a/b/c.txt", "gpt", "a/b/c d.gguf"):
        try:
            raise SystemExit(f"{wrong} was taken for a model: {W.source(wrong)}")
        except ValueError:
            pass

    # ---- what the model says of itself: the table only ----
    size, facts = Path(whole).stat().st_size, W.facts(model)
    assert W.layers(facts) == 24 and len(facts[W.WORDS]) > 200_000
    assert on_disk() < .05 * size, f"{on_disk() / 1e6:.0f} MB to read a table"

    # ---- the tables: the one of 209 GB of DeepSeek V4.1 Flash is for the first machine only ----
    names = ["token_embd.weight", "per_layer_token_embd.weight", "blk.0.x", "blk.1.x", "output_norm.weight", "output.weight"]
    gets = lambda l0, l1: [names[a] for a, _ in W.needed([(n, i, i + 1) for i, n in enumerate(names)], 2, l0, l1)]
    assert gets(0, 1) == names[:3] + names[4:5] and gets(1, 2) == [names[0], *names[3:]] and gets(0, 2) == names and gets(0, 0) == names[4:5]

    # ---- some layers: nothing else comes, and they compute as the whole model does ----
    said = []
    path = W.gguf_path(model, span=(8, 12), told=lambda *v: said.append(v))
    four = on_disk()
    assert four < .15 * size and said[-1][0] == said[-1][1], f"{four / 1e6:.0f} MB for 4 layers of 24"
    assert np.array_equal(compute(path, 8, 12), compute(whole, 8, 12))
    assert failing, "no connection was lost: this test says less than it should"
    before = asked.total()
    W.gguf_path(model, span=(8, 12))
    assert asked.total() == before, "what was here came again"
    W.gguf_path(model, span=(20, 24))  # the end: the output head with it
    assert np.array_equal(compute(path, 20, 24), compute(whole, 20, 24))

    # ---- a disk too small for the old layers and the new ones: those in use stay ----
    real, W.SPARE, space = shutil.disk_usage, 0, on_disk() + four // 2
    W.shutil = SimpleNamespace(disk_usage=lambda p: SimpleNamespace(free=max(space - on_disk(), 0)))
    W.gguf_path(model, span=(12, 16), keep=(8, 12))
    assert on_disk() < 2.6 * four, f"{on_disk() / 1e6:.0f} MB kept"
    assert np.array_equal(compute(path, 8, 16), compute(whole, 8, 16))
    held = W.files(model, None)[0]
    for f in held:  # what is said to be here is here
        for i, there in enumerate(f.blocks.read_bytes()):
            with open(f.local, "rb") as mine, open(served[f.local.name], "rb") as theirs:
                mine.seek(i * W.BLOCK), theirs.seek(i * W.BLOCK)
                assert not there or mine.read(W.BLOCK) == theirs.read(W.BLOCK), (f.name, i)
    space = on_disk()
    try:
        raise SystemExit(f"no room, and yet: {W.gguf_path(model)}")
    except OSError as e:
        assert "GB of disk" in str(e), e
    W.shutil = shutil

    # ---- others are wanted before it is done: it stops, and goes on later from there ----
    def change(done, total):
        W.latest += 1
    try:
        raise SystemExit(f"it did not stop: {W.gguf_path(model, span=(0, 8), told=change)}")
    except InterruptedError:
        pass
    assert np.array_equal(compute(W.gguf_path(model, span=(0, 8)), 0, 8), compute(whole, 0, 8))

    # ---- published again meanwhile: nothing of the old file is good ----
    small = "maker/Small-GGUF/Small-Q8_0.gguf"
    W.gguf_path(small, span=(0, 0))
    etag = "two"
    W.gguf_path(small, span=(3, 4))
    f, = W.files(small, None)[0]
    here = sum(f.blocks.read_bytes())
    assert f.about.read_text().find("two") > 0 and np.array_equal(compute(str(f.local), 3, 4), compute(whole, 3, 4)), here
    # ---- the whole way: a router and two machines with a disk each serve a model nobody told them about ----
    env = os.environ | {"HF_ENDPOINT": constants.ENDPOINT, "HF_HUB_OFFLINE": "0"}
    port, name = hub.server_port + 1 if hub.server_port < 65535 else 20001, W.pinned(small, "Q8_0")[0]
    start = lambda disk, *a: subprocess.Popen([sys.executable, "-m", *a], env=env | {"BLIN_MODELS": str(tmp / disk)}, stdout=subprocess.DEVNULL)
    running = [start("router", "blin.router", "--port", str(port), "--model", name)]
    running += [start(f"disk {a}", "blin.worker", "--router", f"ws://127.0.0.1:{port}/ws", "--model", name, "--layers", f"{a}:{b}",
                      "--gpu-layers", "0", "--name", f"{a}") for a, b in ((0, 12), (12, 24))]
    try:
        body = json.dumps({"prompt": "The capital of France is", "max_tokens": 8, "chat": False}).encode()
        for _ in range(120):
            assert all(p.poll() is None for p in running), "one of them stopped"
            try:
                with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/v1/generate", body, {"content-type": "application/json"})) as r:
                    text = json.load(r)["text"]
                break
            except OSError:
                time.sleep(0.5)
        assert "Paris" in text, text
        disks = [sum(p.stat().st_blocks * 512 for p in (tmp / d).rglob("*.gguf")) for d in ("disk 0", "disk 12", "router")]
        assert max(disks) < .7 * size and disks[2] < .05 * size, disks
    finally:
        for p in running:
            p.terminate()
        for p in running:
            p.wait()
    print(f"ok    4 layers of 24 take {four / 1e6:.0f} MB of {size / 1e6:.0f}, in {len(held)} files, and compute as the whole model does; "
          f"{len(failing)} lost connections, a full disk and a new version did not matter;\n      two machines and a router serve it from disks of "
          f"{disks[0] / 1e6:.0f}, {disks[1] / 1e6:.0f} and {disks[2] / 1e6:.0f} MB")
finally:
    shutil.rmtree(tmp)
