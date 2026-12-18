"""Audit checks on real shards: honest miners pass, on the GPU too, and every kind of cheat is caught.

    uv run python tests/test_audit.py
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from transformers import AutoTokenizer

from blin.audit import Auditor
from blin.engines import MODELS, LlamaCppShard, gguf_path
from blin.wire import from_bytes, to_bytes
from blin.worker import Cheat

MODEL = "qwen3.5-0.8b"
GPU = 99 if sys.platform == "darwin" else 0  # honest miners on Metal, audited on the CPU
PROMPT = "Write a Python function that checks whether a number is prime."


def shard(l0, l1, quant="Q8_0"):
    return LlamaCppShard(gguf_path(MODEL, quant), l0, l1, gpu_layers=GPU, threads=4)


def record(chain, ids, steps=24):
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


def main():
    tok = AutoTokenizer.from_pretrained(MODELS[MODEL]["hf"])
    ids = np.array(tok(tok.apply_chat_template([{"role": "user", "content": PROMPT}], tokenize=False,
                                               add_generation_prompt=True, enable_thinking=False))["input_ids"], np.int32)
    auditor = Auditor(gguf_path(MODEL, "Q8_0"))
    a, b, c = shard(0, 8), shard(8, 16), shard(16, 24)
    cases = [  # (what, chain, index of the audited shard, should pass)
        ("honest first shard", [a, b, c], 0, True),
        ("honest middle shard", [a, b, c], 1, True),
        ("honest last shard + output head", [a, b, c], 2, True),
        ("middle shard skips its layers", [a, Cheat(b), c], 1, False),
        ("first shard sends noise", [Cheat(a), b, c], 0, False),
        ("last shard invents its answer", [a, b, Cheat(c)], 2, False),
        ("last shard runs 4-bit weights", [a, b, shard(16, 24, "Q4_0")], 2, False),
    ]
    failures = 0
    for what, chain, i, should in cases:
        log = record(chain, ids)
        ok, why, seen = auditor.replay(chain[i].l0, chain[i].l1, log[i])
        sent, found = np.array(seen["sent"]), np.array(seen["found"])  # what the dashboard draws
        gap = np.linalg.norm(sent - found) / np.linalg.norm(found)
        good = ok == should and len(sent) == len(found) and ((gap < 0.1) == ok or "4-bit" in what)
        failures += not good
        print(f"{'ok  ' if good else 'FAIL'} {what}: {'pass' if ok else 'caught'} ({why}; sample off by {gap:.1%})")
    rng = np.random.default_rng(0)

    def off_by(log, which, size):  # the same work, with some calls off by `size`
        noise = lambda y: (d := rng.normal(0, 1, y.shape)) * np.linalg.norm(y, axis=1, keepdims=True) / np.linalg.norm(d, axis=1, keepdims=True)
        return [(p, x, out, (y + size * noise(y)).astype(np.float32) if i in which else y, check) for i, (p, x, out, y, check) in enumerate(log)]
    log = record([a, b, c], ids)[1]
    for what, which, size, should in [("honest, one odd token", {5}, 0.12, True), ("cheats on one call in five", set(range(0, 24, 5)), 0.15, False),
                                      ("cheats on a single call, for good", {5}, 0.5, False), ("a lone call, 4-bit", {0}, 0.15, False)]:
        ok, why, _ = auditor.replay(8, 16, off_by(log[:1] if "lone" in what else log, which, size))
        failures += ok != should
        print(f"{'ok  ' if ok == should else 'FAIL'} {what}: {'pass' if ok else 'caught'} ({why})")
    auditor.close()
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
