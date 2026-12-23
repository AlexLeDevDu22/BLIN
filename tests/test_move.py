"""An answer goes on when its line is replanned or loses a device: uv run python tests/test_move.py"""

import asyncio
import sys
import time
from pathlib import Path

import numpy as np
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.engines import TOP_K
from blin.router import OPTIMIZATIONS, GenerateRequest, Router, Worker

N, WORDS = 24, list(range(100, 130))  # the fake model always answers the next of WORDS


class Fake(Worker):
    def __init__(self, name, line):
        super().__init__(None, {"name": name, "shard": {"model": "m", "engine": "fake", "l0": 0, "l1": N, "n_layer": N,
                                "n_embd": 4, "in": (), "out": (), "first": True, "last": True, "ms_per_token": 1.0}})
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
        y[:TOP_K] = WORDS[done], *range(TOP_K - 1)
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


def unlucky(at):
    """An answer whose devices are unplugged one after the other, each at its at-th pass."""
    r = Router("qwen3.5-0.8b", slots=2, without=OPTIMIZATIONS)
    r.model, r.tok, r.eos, r.workers = "m", Tok(), set(), [Fake(str(i), i) for i in range(8)]
    for w in r.workers:
        w.event[at] = lambda w=w: unplugged(w)
    return r, asyncio.run(asyncio.wait_for(r.generate(GenerateRequest(prompt="hi", max_tokens=12, chat=False)), 5))


_, out = unlucky(3)  # two words each: it loses five devices, and goes on
assert out["token_ids"] == WORDS[:12] and out["failovers"] == 5, out
try:
    unlucky(1)  # no device says a word: it stops after four
    raise AssertionError("an answer that goes nowhere must end")
except HTTPException as e:
    assert e.status_code == 502, e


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


async def users_first():
    """Validation fills the time that users leave on a device, and gives them its places."""
    w, went = Fake("a", 0), []

    async def validation(name, s):
        async with w.between_users(s):
            went.append(name)
            await asyncio.sleep(0)
    w.users[0] = time.perf_counter() + 10  # the next pass of a user comes in ten seconds
    waits = [asyncio.create_task(validation(*v)) for v in (("6 s", 6), ("5 s", 5), ("too long", 11), ("leaves", 1), ("last", 1))]
    await asyncio.sleep(0)
    assert went == ["6 s"], went  # 6 + 5 would make the user wait
    await asyncio.sleep(0.01)
    assert went == ["6 s", "5 s"], went
    waits[3].cancel()
    w.users.clear()
    w.let_in()
    await asyncio.gather(*waits, return_exceptions=True)
    assert went == ["6 s", "5 s", "too long", "last"] and not w.door and w.ahead == 0, (went, w.ahead)

    r = Router("qwen3.5-0.8b", slots=2, without=OPTIMIZATIONS)
    r.model, r.tok, r.eos, r.workers = "m", Tok(), set(), [w]
    w.shard["n_seq"] = 2
    ask = lambda organic: asyncio.create_task(r.generate(GenerateRequest(prompt="hi", max_tokens=25, chat=False), organic=organic))
    tests = [ask(False)]
    await asyncio.sleep(0.001)
    users = [ask(True), ask(True)]  # one takes the place left, the other the place of the validation request
    answers = await asyncio.wait_for(asyncio.gather(*users, *tests), 5)
    assert [a["token_ids"] for a in answers[:2]] == [WORDS[:25]] * 2 and answers[2]["tokens"] < 25, answers
    assert not w.seqs and not w.users and not w.door

    # Users who come together fill every place, whatever line each of them likes best: nobody waits while one is free
    async def slow(header, *_, **__):
        await asyncio.sleep(60 if header["op"] == "forward" else 0)
        return {"ok": True}, b""
    r = Router("qwen3.5-0.8b", slots=4, without=OPTIMIZATIONS)
    r.model, r.tok, r.eos, r.workers = "m", Tok(), set(), [Fake("a", 0), Fake("b", 1)]
    for w in r.workers:
        w.call, w.shard["n_seq"] = slow, 4
    r.workers[1].base_ms = 50.0
    tests = [ask(False) for _ in range(6)]
    await asyncio.sleep(0.001)
    assert [len(w.seqs) for w in r.workers] == [3, 3], "validation leaves the last place of a line"
    places = await asyncio.wait_for(asyncio.gather(*(r.acquire() for _ in range(8))), 5)
    assert len({(c[0].name, k) for c, k, _ in places}) == 8, places
    await asyncio.gather(*tests)

asyncio.run(users_first())
print("ok")
