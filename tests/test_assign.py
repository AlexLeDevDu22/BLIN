"""Devices that join are measured, get their layers and serve, with the validator's own code and the devices' own loop
(only the engine is fake): uv run python tests/test_assign.py"""

import asyncio
import sys
import time
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
from blin import worker
from blin.engines import MAX_DRAFT, TOP_K, model_profile
from blin.links import Remote
from blin.planner import CTX_PER_SEQ, SLOTS
from blin.router import GenerateRequest, Router, Worker
from blin.validator import Validator
from blin.wire import pack, unpack, vector
from test_speculation import Pipe

MODEL, QUANT = "qwen3.5-0.8b", "Q8_0"


class Engine:
    """Hands hidden states on, and always answers token 100."""
    n_embd = w_in = w_out = 1024
    n_layer, n_vocab, max_draft, drafts = 24, 248320, MAX_DRAFT, False

    def __init__(self, l0, l1):
        self.l0, self.l1, self.first, self.last = l0, l1, l0 == 0, l1 == 24
        self.takes, self.gives = vector(l0, 24, self.n_embd), vector(l1, 24, self.n_embd)

    def run(self, jobs):
        time.sleep(2e-4 * (self.l1 - self.l0))
        topk = np.float32([100, *range(TOP_K - 1), *range(TOP_K, 0, -1)])
        return [np.zeros((len(j["x"]), self.n_embd), np.float32) if not self.last
                else np.float32([0, 0, *topk]) if j["out"] == "s" else topk for j in jobs]

    def reset(self, seq):
        pass

    def close(self):
        pass


loads = []


def load_shard(model, quant, l0, l1, *rest, **how):
    loads.append((l0, l1))
    return Engine(l0, l1), "fake"


worker.load_shard = load_shard


async def main():
    v = Validator.__new__(Validator)
    v.a = Namespace(model=MODEL, quant=QUANT, slots=SLOTS, wire="float16", demo=False)
    v.prof = model_profile(MODEL, QUANT, CTX_PER_SEQ * SLOTS, SLOTS)
    v.router, v.scores, v.lines, v.manual = Router(MODEL, slots=SLOTS), {}, [], None
    v.paused = v.broken = False
    v.turn = 0
    v.replan, v.probes, events = asyncio.Event(), asyncio.Semaphore(), []
    v.event = lambda text, *a, **k: events.append(text)

    async def replay(*_):  # no engine to compare with
        return True, "", {}
    v.replay = replay
    loop, tasks, holders = asyncio.get_running_loop(), {}, {"a": worker.Holder(), "b": worker.Holder()}

    async def connect(name, shard=None):
        w, pool = Worker(Pipe(), {"name": name, "mem_mib": 1300}), ThreadPoolExecutor(1)
        w.uid = w.hotkey = name
        known = await v.back(w, unpack(pack({"shard": shard}))[0]["shard"])
        tasks[name] = asyncio.create_task(v.router.pump(w)), asyncio.create_task(worker.session(
            w.ws, holders[name], lambda fn, *args: loop.run_in_executor(pool, fn, *args)))
        await asyncio.sleep(0)
        return known, w

    async def hang_up(w):
        for t in tasks[w.name]:
            t.cancel()
        await asyncio.gather(*tasks[w.name], return_exceptions=True)
        v.left(w)

    for name in holders:
        assert not (await connect(name))[0]
    for w in v.router.workers:
        w.role = "probing"
        await v.probe(w)
        assert w.role == "standby" and w.unit_ms > 0, events
    await v.apply_plan(0.0)
    while any(w.role != "serve" for w in v.router.workers):
        assert not any(w.role == "failed" for w in v.router.workers), events
        await asyncio.sleep(0.01)
    line, = v.router.chains()
    assert line[0].first and line[-1].last and v.router.line_slots(line) >= 2, events
    res = await v.router.generate(GenerateRequest(prompt="hi", max_tokens=8))
    assert res["tokens"] == 8 and set(res["token_ids"]) == {100}
    assert v.line_info(line)["slots"] == v.router.line_slots(line)

    # a device that comes back gets its layers, and is not asked to show what it did before its connection broke
    w, before = line[0], Worker(None, {"name": "a"})
    v.score(w).sample = before, 0, 5, [(0, None, "h", Remote(1, "y", "", 1, "int8", (), ()), 0, None)], {}
    await v.reassign(w, (w.shard["l0"], w.shard["l1"], SLOTS))
    assert w.role == "serve", events[-2:]

    # a connection that breaks for a moment: the line waits, and the machine takes its place again without loading anything
    for x in line:
        x.load_ms, v.score(x).streak = 1e3, 3  # as slow to load as a part of a giant
    before, lines = len(loads), v.lines
    await hang_up(w)
    await v.apply_plan(0.0)
    assert v.lines == lines and not v.router.chains() and len(loads) == before, events[-3:]
    known, w = await connect(w.name, holders[w.name].info)
    assert known and [x.name for x in v.router.chains()[0]] == [x.name for x in line], events[-3:]
    res = await v.router.generate(GenerateRequest(prompt="hi", max_tokens=8))
    assert res["tokens"] == 8 and len(loads) == before and w.unit_ms > 0
    assert v.score(w).streak == 0 and len(v.score(w).drops) == 1, "whoever hangs up has to prove itself again"

    # not with other layers, nor too late: then its line is made again
    for shard, late in ({**holders[w.name].info, "l1": 3}, 0), (None, 0), (holders[w.name].info, 60):
        await hang_up(w)
        v.away = {id: (x, until - late) for id, (x, until) in v.away.items()}
        known, w = await connect(w.name, shard)
        assert not known and not v.away and w.role == "new", events[-3:]
        w.set_shard(holders[w.name].info, role="serve")
        w.line, w.load_ms = 0, 1e3

    # all of them within seconds: our own network broke, and nobody has anything to prove again
    v.scores.clear()
    pair = v.router.workers[:]
    for x in pair:
        x.load_ms, v.score(x).streak = 1e3, 3
    for x in pair:
        await hang_up(x)
    assert all([(await connect(x.name, holders[x.name].info))[0] for x in pair]), events[-3:]
    assert all(v.score(x).streak == 3 and not v.score(x).drops for x in pair) and len(loads) == before
    assert (await v.router.generate(GenerateRequest(prompt="hi", max_tokens=8)))["tokens"] == 8
    for t in [t for some in tasks.values() for t in some]:
        t.cancel()
    print("ok:", events[-1])


asyncio.run(main())
