"""The network, larger than any we can plug in.

    uv run python scripts/scale.py region --devices 100            # one region: the validator's own code on a virtual clock
    uv run python scripts/scale.py region --devices 100 --churn 5  # a device leaves and another joins every 5 seconds
"""
import argparse
import asyncio
import itertools
import json
import random
import statistics
import sys
import time
from argparse import Namespace
from pathlib import Path

from fastapi import WebSocketDisconnect

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import blin.validator  # noqa: E402
from blin import worker  # noqa: E402
from blin.engines import model_profile  # noqa: E402
from blin.planner import CTX_PER_SEQ, SLOTS, capacity, line_slots, plan  # noqa: E402
from blin.router import GenerateRequest, Router, Worker  # noqa: E402
from blin.timing import Timing  # noqa: E402
from blin.validator import Validator  # noqa: E402
from scripts.bench import FRAME_MS, Engine, Link, Loop, Trace, clock  # noqa: E402
from scripts.bench_network import PROMPTS, TOKENS  # noqa: E402

MODEL, QUANT = "qwen3.5-0.8b", "Q8_0"
# What joins, an assumption: share of the devices, the chip it computes like, its speed factor (0.7 ms per layer times this;
# a Raspberry Pi 5 is 4), the memory it lends (MiB), the round trip of its access (ms), its upload (Mbit/s)
KINDS = {"phone": (.45, "gpu", (2.5, 6), (450, 1000), (20, 60), (10, 40)), "tablet": (.12, "gpu", (3, 8), (600, 1100), (12, 35), (15, 50)),
         "laptop": (.20, "gpu", (1.2, 4), (800, 1600), (10, 30), (20, 200)), "gaming-pc": (.06, "gpu", (.6, 1.5), (1000, 3000), (5, 20), (50, 500)),
         "raspberry-pi": (.10, "cpu", (3.5, 8), (700, 1400), (5, 25), (20, 200)), "old-pc": (.07, "cpu", (8, 20), (500, 1600), (8, 30), (10, 100))}
LOAD_S = 2.0  # a device reads its new layers from its disk


def device(rng: random.Random, i: int) -> dict:
    kind = rng.choices(list(KINDS), weights=[k[0] for k in KINDS.values()])[0]
    _, like, speed, mem, rtt, up = KINDS[kind]
    return {"name": f"{kind}-{i}", "like": like, "slow": speed[0] * (speed[1] / speed[0]) ** rng.random(), "mem_mib": rng.uniform(*mem),
            "rtt_ms": rng.uniform(*rtt), "up_mbit": rng.uniform(*up)}


class Cable(Link):
    """A connection that can be cut."""

    async def receive_bytes(self):
        if (data := await super().receive_bytes()) is None:
            raise WebSocketDisconnect
        return data


class Region:
    """A validator and its devices: the code that measures them, plans their lines, moves them and relays is the real one."""

    def __init__(self, devices: list[dict]):
        self.trace, self.n_layer = Trace(Trace.path(MODEL)), 24
        v = self.v = Validator.__new__(Validator)
        v.a = Namespace(model=MODEL, quant=QUANT, slots=SLOTS, wire="float16", demo=False)
        v.prof = model_profile(MODEL, QUANT, CTX_PER_SEQ * SLOTS, SLOTS)
        v.router, v.scores, v.lines, v.manual, v.paused, v.broken = Router(MODEL, slots=SLOTS), {}, [], None, False, False
        v.replan, v.probes, v.turn = asyncio.Event(), asyncio.Semaphore(blin.validator.PROBES), 0
        v.compute_plan = self.compute_plan
        v.router.max_ctx, v.router.on_failure = CTX_PER_SEQ, v.failed
        self.log, self.sessions = [], {}
        v.event = lambda text, kind="info", **data: self.log.append((asyncio.get_running_loop().time(), kind, text))
        for d in devices:
            self.join(d)
        self.planner = asyncio.create_task(v.planner_loop())

    @staticmethod
    async def compute_plan(large, *args):  # it takes the time it takes on this computer
        t, p = time.perf_counter(), plan(*args)
        await asyncio.sleep(time.perf_counter() - t)
        return p

    def join(self, d: dict):
        timing, holder = Timing(d["like"], d["slow"]), worker.Holder()
        w = Worker(Cable(d["rtt_ms"], d["up_mbit"]), {"name": d["name"], "gpu": d["like"] == "gpu", "mem_mib": d["mem_mib"]})
        w.uid = w.hotkey = d["name"]
        holder._open = lambda: (Engine(self.trace, *holder.args[3:5], self.n_layer, timing), "metal" if d["like"] == "gpu" else "cpu")

        async def compute(fn, *args):
            y, e = fn(*args), holder.engine
            ms = LOAD_S * 1000 * (fn == holder.load)
            if e:
                ms, e.due = ms + e.due, 0.0
            await asyncio.sleep(ms / 1000)
            return y

        async def connected():  # what miner_socket does once a device has proved who it is
            session = asyncio.create_task(worker.session(w.ws, holder, compute))
            self.v.replan.set()
            await self.v.router.pump(w)
            session.cancel()
            self.v.broken = True
            self.v.replan.set()
        self.sessions[d["name"]] = w, asyncio.create_task(connected())

    def leave(self, name: str):
        self.sessions.pop(name)[0].ws.outbox.put_nowait(None)

    def at_work(self) -> int:
        return sum(len(c) for c in self.v.router.chains())

    async def ready(self):
        """Until every device has been measured and has its layers, and nothing changes any more."""
        quiet, workers = 0.0, self.v.router.workers
        while quiet < 5:
            await asyncio.sleep(0.5)
            quiet = 0.0 if self.v.replan.is_set() or any(w.role in ("new", "probing", "loading") for w in workers) else quiet + 0.5


async def region(n: int, churn: float, load: float, seconds: float, seed: int = 0) -> dict:
    loop, rng = asyncio.get_running_loop(), random.Random(seed)
    net, count = Region([device(rng, i) for i in range(n)]), itertools.count(n)
    t0 = loop.time()
    await net.ready()
    v, formed = net.v, loop.time() - t0
    if not v.router.chains():
        raise SystemExit("no line:\n" + "\n".join(f"{t:8.1f} {text}" for t, _, text in net.log[-12:]))
    lines = [v.router.line(c) for c in v.router.chains()]
    slots = [line_slots(c, v.prof) for c in lines]
    promised = sum(capacity(c, net.n_layer, s) for c, s in zip(lines, slots))
    questions, done, made, failed = itertools.cycle(PROMPTS.values()), [], [0, 0], []

    def count_tokens(kind, **d):
        if kind == "token":
            made[0] += d["made"]
            made[1] += 1

    async def user():
        while True:
            try:
                done.append(await v.router.generate(GenerateRequest(prompt=next(questions), max_tokens=TOKENS), count_tokens, []))
            except Exception as e:
                failed.append(str(getattr(e, "detail", e)))
                await asyncio.sleep(1)
    users = [asyncio.create_task(user()) for _ in range(max(1, round(load * sum(slots))))]
    await asyncio.sleep(20)
    done.clear()
    made[:], start, work, moves = [0, 0], loop.time(), [], len(net.log)
    while loop.time() < start + seconds:
        await asyncio.sleep(churn or 5)
        work.append(net.at_work() / len(v.router.workers))
        if churn:
            net.leave(rng.choice(list(net.sessions)))
            net.join(device(rng, next(count)))
    took = loop.time() - start
    for t in [*users, net.planner]:
        t.cancel()
    kinds = [kind for _, kind, _ in net.log[moves:]]
    return {"devices": n, "lines": len(lines), "devices per line": round(sum(map(len, lines)) / len(lines), 2), "places": sum(slots),
            "users": len(users), "formed in s": round(formed, 1), "tok_s": round(made[0] / took, 1), "passes_s": round(made[1] / took, 1),
            "passes_s promised by the planner": round(promised, 1),
            "tok_s per user": round(statistics.median(r["decode_tok_s"] for r in done), 2),
            "first word ms": round(statistics.median(r["ttft_ms"] for r in done)),
            "devices at work": round(statistics.mean(work), 3), "answers": len(done), "failed": len(failed),
            "answers that changed line": sum(r["failovers"] > 0 for r in done), "reloads": kinds.count("assign"), "left": kinds.count("leave")}


def virtual(coro) -> dict:
    """Runs on the virtual clock."""
    async def go():
        blin.router.time = worker.time = blin.validator.time = clock
        return await coro
    with asyncio.Runner(loop_factory=Loop) as runner:
        return runner.run(go())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["region"])
    ap.add_argument("--devices", type=int, default=100)
    ap.add_argument("--churn", type=float, default=0.0, help="seconds between two changes: one device leaves, another joins")
    ap.add_argument("--load", type=float, default=1.0, help="share of the places taken")
    ap.add_argument("--seconds", type=float, default=60)
    a = ap.parse_args()
    t = time.perf_counter()
    print(json.dumps(virtual(region(a.devices, a.churn, a.load, a.seconds)) | {"took s": round(time.perf_counter() - t)}, indent=1))


if __name__ == "__main__":
    main()
