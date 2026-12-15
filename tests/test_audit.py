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
            y = s.forward(0, pos, x, out)
            if out == "h":
                y = from_bytes(to_bytes(y, "float16"), "float16", y.shape)
            log[i].append((pos, x, out, y))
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
        ok, why = auditor.replay(chain[i].l0, chain[i].l1, log[i])
        good = ok == should
        failures += not good
        print(f"{'ok  ' if good else 'FAIL'} {what}: {'pass' if ok else 'caught'} ({why})")
    auditor.close()
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
