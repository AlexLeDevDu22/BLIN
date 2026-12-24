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
from blin.wire import vector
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


worker.load_shard = lambda model, quant, l0, l1, *rest, **how: (Engine(l0, l1), "fake")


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
    loop, tasks = asyncio.get_running_loop(), []
    for name in ("a", "b"):
        w, pool = Worker(Pipe(), {"name": name, "mem_mib": 1300}), ThreadPoolExecutor(1)
        w.uid = w.hotkey = name
        tasks += [asyncio.create_task(v.router.pump(w)), asyncio.create_task(worker.session(
            w.ws, worker.Holder(), lambda fn, *args, pool=pool: loop.run_in_executor(pool, fn, *args)))]
    await asyncio.sleep(0)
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
    for t in tasks:
        t.cancel()
    print("ok:", events[-1])


asyncio.run(main())
