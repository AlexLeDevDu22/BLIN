"""An answer goes on when its line is replanned or loses a device: uv run python tests/test_move.py"""

import asyncio
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.engines import TOP_K
from blin.router import GenerateRequest, Router, Worker

N, WORDS = 24, list(range(100, 130))  # the fake model always answers the next of WORDS


class Fake(Worker):
    def __init__(self, name, line):
        super().__init__(None, {"name": name, "shard": {"model": "m", "engine": "fake", "l0": 0, "l1": N, "n_layer": N,
                                "n_embd": 4, "first": True, "last": True, "ms_per_token": 1.0}})
        self.line, self.calls, self.event = line, 0, {}

    async def call(self, header, payload=b"", timeout=None):
        if header["op"] != "forward":
            return {"ok": True}, b""
        self.calls += 1
        if self.calls in self.event:
            self.event[self.calls]()
        done = header["pos"] + header["n"] - 2  # tokens of the answer read so far: the prompt has two
        y = np.zeros(2 * TOP_K + 1, np.float32)
        y[0] = WORDS[done]
        return {"ok": True, "ms": 1.0}, y.tobytes()


class Tok:
    decode = staticmethod(lambda ids: " ".join(map(str, ids)))

    def __call__(self, text):
        return {"input_ids": [1, 2]}


def run(event, organic=True):
    r = Router.__new__(Router)
    r.model, r.wire, r.tok, r.eos, r.slots, r.max_ctx = "m", "float16", Tok(), set(), 2, 4096
    r.on, r.draft, r.min_p = set(), 0, 0.2
    r.waiting, r.on_failure, r.trusted, r.testing = 0, None, lambda w: True, True
    a, b = Fake("a", 0), Fake("b", 1)
    b.base_ms = 50.0  # users prefer a
    a.event[5] = lambda: event(a)
    r.workers, seen, legs = [a, b], [], []

    async def go():
        r.changed = asyncio.Condition()
        return await r.generate(GenerateRequest(prompt="hi", max_tokens=12, chat=False), lambda kind, **d: seen.append(kind), legs,
                                organic, want=None if organic else [None])
    out = asyncio.run(go())
    assert not a.seqs and not b.seqs, "a slot was not given back"
    return out, seen, [(w.name, l0, l1, made) for w, l0, l1, _, made in legs]


def replanned(w):
    w.role, w.moving = "loading", True


def unplugged(w):
    w.role = "gone"
    raise ConnectionError("gone")


out, seen, legs = run(replanned)
assert out["token_ids"] == WORDS[:12] and "moved" in seen, (out, seen)
assert legs == [("a", 0, N, 4), ("b", 0, N, 6)], legs  # both are owed what they computed
out, seen, legs = run(unplugged)
assert out["token_ids"] == WORDS[:12] and "failover" in seen and out["failovers"] == 1, (out, seen)
assert [x[0] for x in legs] == ["b"], legs  # a never finished its part
print("ok")
