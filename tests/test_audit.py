"""Audit checks on real shards: honest miners pass, on the GPU too, and every kind of cheat is caught.

    uv run python tests/test_audit.py
"""

import shutil
import socket
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from gguf import GGUFReader

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from transformers import AutoTokenizer

from blin.audit import Auditor, shared
from blin.engines import MODELS, TOP_K, LlamaCppShard, RemoteEngine, cards, gguf_path
from blin.wire import from_bytes, to_bytes
from blin.worker import Cheat

MODEL = "qwen3.5-0.8b"
GPU = 99 if cards() else 0  # honest miners on the graphics card, audited on the CPU
PROMPT = "Write a Python function that checks whether a number is prime."


def shard(l0, l1, quant="Q8_0", path=None):
    return LlamaCppShard(path or gguf_path(MODEL, quant), l0, l1, gpu_layers=GPU, threads=4)


def lighter(bits: int, into: str) -> str:
    """The same weights, rounded to fewer bits as the K formats of llama.cpp do: a scale for 16 numbers."""
    path = str(Path(into) / f"{bits}-bit.gguf")
    shutil.copyfile(gguf_path(MODEL, "Q8_0"), path)
    for t in GGUFReader(path, "r+").tensors:
        if t.tensor_type.name == "Q8_0" and t.name.startswith("blk."):
            q = t.data.reshape(-1, 34)[:, 2:].view(np.int8)  # 32 numbers, after their scale
            some = q.reshape(-1, 16).astype(np.float32)
            step = np.maximum(np.abs(some).max(1, keepdims=True), 1) / (2 ** (bits - 1) - 1)
            q[:] = np.rint(np.rint(some / step) * step).reshape(q.shape)
    return path


class Lazy:
    """A last shard that finds the best word, and looks for the others among the most common ones only."""

    def __init__(self, engine, words=65536):
        self.engine, self.words, self.last, self.l0, self.l1 = engine, words, True, engine.l0, engine.l1
        self.reset = engine.reset

    def run(self, jobs):
        y, = self.engine.run([{**jobs[0], "out": "l"}])
        ids = np.argsort(-y[:self.words])[:TOP_K]
        if y.argmax() not in ids:
            ids = np.array([y.argmax(), *ids[:-1]])
        return [np.concatenate([ids, y[ids]]).astype(np.float32)]


def record(chain, ids, steps=48):
    """Greedy generation through a chain, logging each call as the router does (float16 on the wire)."""
    log = [[] for _ in chain]
    x, pos = ids, 0
    for _ in range(steps):
        for i, s in enumerate(chain):
            out = "k" if s.last else "h"
            y, = s.run([{"seq": 0, "pos": pos, "x": x, "out": out}])
            if out == "h":
                y = from_bytes(to_bytes(y, "float16"), "float16", y.shape)
            log[i].append((pos, x, out, y, 0))
            x = y
        pos += len(log[0][-1][1])
        x = np.array([int(x[0])], np.int32)
    for s in chain:
        s.reset(0)
    return log


def distant():
    """The engine of the simulation, over a connection: late is not gone, and the auditor opens another one when it is gone."""
    with socket.create_server(("127.0.0.1", 0)) as host:
        engine = RemoteEngine(f"127.0.0.1:{host.getsockname()[1]}", [])
        there, _ = host.accept()
        assert engine.sock.gettimeout() is None and engine.poll() is None
        there.close()
        for _ in range(100):
            if engine.poll() is not None:
                break
            time.sleep(0.01)
        assert engine.poll() is not None
        engine.kill()


def main():
    distant()
    tok = AutoTokenizer.from_pretrained(MODELS[MODEL]["hf"])
    ids = np.array(tok(tok.apply_chat_template([{"role": "user", "content": PROMPT}], tokenize=False,
                                               add_generation_prompt=True, enable_thinking=False))["input_ids"], np.int32)
    auditor, failures = Auditor(gguf_path(MODEL, "Q8_0")), 0

    def judge(what, should, l0, l1, calls):
        nonlocal failures
        ok, why, seen = auditor.replay(l0, l1, calls)
        got = "pass" if ok else "doubt" if seen.get("light") else "caught"
        good = got in should.split(" or ")
        failures += not good
        print(f"{'ok  ' if good else 'FAIL'} {what}: {got} ({why})", flush=True)
        return seen

    tmp = tempfile.TemporaryDirectory()
    six, five = lighter(6, tmp.name), lighter(5, tmp.name)
    a, b, c = shard(0, 8), shard(8, 16), shard(16, 24)
    cases = [  # (what, chain, index of the audited shard, verdict)
        ("honest first shard", [a, b, c], 0, "pass"),
        ("honest middle shard", [a, b, c], 1, "pass"),
        ("honest last shard + output head", [a, b, c], 2, "pass"),
        ("middle shard skips its layers", [a, Cheat(b), c], 1, "caught"),
        ("first shard sends noise", [Cheat(a), b, c], 0, "caught"),
        ("last shard invents its answer", [a, b, Cheat(c)], 2, "caught"),
        ("last shard runs 4-bit weights", [a, b, shard(16, 24, "Q4_0")], 2, "caught"),
        ("last shard looks for its words in a quarter of the vocabulary", [a, b, Lazy(c)], 2, "caught"),
        # small errors everywhere: a doubt at least, and the second one in a row is a fault (tests/test_attacks.py)
        ("first shard runs 5-bit weights", [shard(0, 8, path=five), b, c], 0, "caught"),
        ("first shard runs 6-bit weights", [shard(0, 8, path=six), b, c], 0, "doubt or caught"),
        ("middle shard runs 6-bit weights", [a, shard(8, 16, path=six), c], 1, "doubt or caught"),
        ("last shard runs 6-bit weights", [a, b, shard(16, 24, path=six)], 2, "doubt or caught"),
        ("a device with a single layer runs 4-bit weights", [a, shard(8, 9, "Q4_0"), shard(9, 24)], 1, "doubt or caught"),
        ("a device with a single layer runs 6-bit weights", [a, shard(8, 9, path=six), shard(9, 24)], 1, "doubt or caught"),
        ("honest device with a single layer", [a, shard(8, 9), shard(9, 24)], 1, "pass"),
    ]
    for what, chain, i, should in cases:
        seen = judge(what, should, chain[i].l0, chain[i].l1, record(chain, ids)[i])
        sent, found = np.array(seen["sent"]), np.array(seen["found"])  # what the dashboard draws
        gap = np.linalg.norm(sent - found) / np.linalg.norm(found)
        if len(sent) != len(found) or should == "pass" and gap > 0.1:
            failures += 1
            print(f"FAIL its sample is off by {gap:.1%}")

    # two neighbours that help each other: the first computes nothing, the second has the right numbers from elsewhere
    first, second = record([a, b, c], ids)[:2]
    noise = record([Cheat(a), b, c], ids)[0]
    judge("a first shard that lets the next one do its work", "caught", 0, 8, [(*x[:3], n[3], 0) for x, n in zip(first, noise)])
    judge("the next one, whose answers do not follow from what it was sent", "caught", 8, 16,
          [(p, n[3], out, y, 0) for (p, _, out, y, _), n in zip(second, noise)])

    # a text that repeats itself brings honest devices together in their errors: it proves nothing against them
    for word in ("\n", " the", " time after"):
        loop = np.concatenate([ids, np.tile(tok(word)["input_ids"], 100)]).astype(np.int32)
        for i, calls in enumerate(record([a, b, c], loop, 2)):
            judge(f"honest shard {i + 1}, {word!r} a hundred times", "pass", 8 * i, 8 * i + 8, calls)

    # a device that keeps the end of a long text only, to save memory
    long = np.array(tok((Path(__file__).parent.parent / "docs/INCENTIVE.md").read_text())["input_ids"][:900], np.int32)
    wire = lambda h: from_bytes(to_bytes(h, "float16"), "float16", h.shape)
    x = wire(a.forward(0, 0, long, "h"))
    y, short = wire(b.forward(0, 0, x, "h")), []
    for at in range(0, len(x), 128):
        b.reset(0)
        short.append(b.forward(0, 0, x[max(at - 128, 0):at + 128], "h")[-len(x[at:at + 128]):])
    judge("a long text, honest", "pass", 8, 16, [(0, x, "h", y, 0)])
    judge("a long text, of which the device holds the last 256 tokens", "caught", 8, 16, [(0, x, "h", wire(np.concatenate(short)), 0)])
    b.reset(0)

    # a device that has measured on another text the shift that its lighter weights give, and takes it away
    other = np.array(tok((Path(__file__).parent.parent / "docs/ARCHITECTURE.md").read_text())["input_ids"][:900], np.int32)
    a.reset(0)
    seen, right, light = wire(a.forward(0, 0, other, "h")), shard(8, 9), shard(8, 9, path=six)
    size = lambda v: np.linalg.norm(v, axis=1, keepdims=True)
    y = right.forward(0, 0, seen, "h")
    shift = ((light.forward(0, 0, seen, "h") - y) / size(y)).mean(0)
    light.reset(0)
    y = light.forward(0, 0, x, "h")
    judge("6-bit weights, less the shift they are known to give", "doubt or caught", 8, 9, [(0, x, "h", wire(y - shift * size(y)), 0)])

    rng = np.random.default_rng(0)

    def off_by(log, which, size):  # the same work, with some calls off by `size`
        noise = lambda y: (d := rng.normal(0, 1, y.shape)) * np.linalg.norm(y, axis=1, keepdims=True) / np.linalg.norm(d, axis=1, keepdims=True)
        return [(p, x, out, (y + size * noise(y)).astype(np.float32) if i in which else y, check) for i, (p, x, out, y, check) in enumerate(log)]
    log = record([a, b, c], ids)[1]
    for what, which, size, should in [("honest, one odd token", {5}, 0.12, "pass"), ("cheats on one call in five", set(range(0, 48, 5)), 0.15, "caught"),
                                      ("cheats on a single call, for good", {5}, 0.5, "caught"), ("a lone call, off by 15 %", {0}, 0.15, "caught")]:
        judge(what, should, 8, 16, off_by(log[:1] if "lone" in what else log, which, size))
    assert shared(np.ones((1, 4)), np.ones((1, 4))) == 0.0  # a single token shares nothing
    auditor.close()
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
