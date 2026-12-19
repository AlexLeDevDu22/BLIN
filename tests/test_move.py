"""An answer goes on when its line is replanned or loses a device: uv run python tests/test_move.py"""

import asyncio
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.engines import TOP_K
from blin.router import OPTIMIZATIONS, GenerateRequest, Router, Worker

N, WORDS = 24, list(range(100, 130))  # the fake model always answers the next of WORDS


class Fake(Worker):
    def __init__(self, name, line):
        super().__init__(None, {"name": name, "shard": {"model": "m", "engine": "fake", "l0": 0, "l1": N, "n_layer": N,
                                "n_embd": 4, "first": True, "last": True, "ms_per_token": 1.0}})
        self.line, self.calls, self.event = line, 0, {}

    async def call(self, header, payload=b"", timeout=None):
        if header["op"] != "forward":
            return {"ok": True}, b""
        await asyncio.sleep(0)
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
    r = Router("qwen3.5-0.8b", slots=2, without=OPTIMIZATIONS)
    r.model, r.tok, r.eos = "m", Tok(), set()
    a, b = Fake("a", 0), Fake("b", 1)
    b.base_ms = 50.0  # users prefer a
    a.event[5] = lambda: event(a)
    r.workers, seen, legs = [a, b], [], []
    out = asyncio.run(r.generate(GenerateRequest(prompt="hi", max_tokens=12, chat=False), lambda kind, **d: seen.append(kind), legs,
                                 organic, want=None if organic else [None]))
    assert not a.seqs and not b.seqs, "a slot was not given back"
    return out, seen, [(w.name, l0, l1, made) for w, l0, l1, _, made in legs]


def replanned(w):
    w.role = "loading"
    w.interrupt()


def unplugged(w):
    w.role = "gone"
    raise ConnectionError("gone")


out, seen, legs = run(replanned)
assert out["token_ids"] == WORDS[:12] and "moved" in seen, (out, seen)
assert legs == [("a", 0, N, 4), ("b", 0, N, 6)], legs  # both are owed what they computed
out, seen, legs = run(unplugged)
assert out["token_ids"] == WORDS[:12] and "failover" in seen and out["failovers"] == 1, (out, seen)
assert [x[0] for x in legs] == ["b"], legs  # a never finished its part


async def queue():
    """Users get the places given back in their order, those whose answer has begun first."""
    r, order = Router("qwen3.5-0.8b", without=OPTIMIZATIONS), []
    r.model, r.workers = "m", [Fake("a", 0)]
    line, k, _ = await r.acquire()

    async def user(name, begun=False):
        c, k, _ = await r.acquire(begun=begun)
        order.append(name)
        await asyncio.sleep(0)
        r.release(c, k)
    users = [asyncio.create_task(user(*u)) for u in (("first",), ("leaves",), ("second",), ("begun", True), ("turn lost", True))]
    await asyncio.sleep(0)
    users[1].cancel()
    users.append(asyncio.create_task(user("newcomer")))  # asks after the place is given back, before anybody has woken up
    r.release(line, k)  # the place of "begun"...
    users[3].cancel()  # ...which leaves at the same moment: its turn goes to the next
    await asyncio.wait_for(asyncio.gather(*users, return_exceptions=True), 5)
    assert order == ["turn lost", "first", "second", "newcomer"], order
    assert not r.users and not r.waiting and not r.workers[0].seqs

asyncio.run(queue())
print("ok")
