"""The network, larger than any we can plug in.

    uv run python scripts/scale.py region --devices 100            # one region: the validator's own code on a virtual clock
    uv run python scripts/scale.py region --devices 100 --churn 5  # a device leaves and another joins every 5 seconds
    uv run python scripts/scale.py region --demo --users 1         # the devices of the Docker simulation, one user
    uv run python scripts/scale.py world --devices 1000 1000000    # the whole Earth: regions, each planned by the real planner
    uv run python scripts/scale.py check --devices 1000000         # one of these regions, as the first command does it

The world is an assumption: devices where people live (scripts/cities.txt), of the kinds below.
"""
import argparse
import asyncio
import itertools
import json
import math
import random
import statistics
import sys
import time
from argparse import Namespace
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from fastapi import WebSocketDisconnect

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import blin.validator  # noqa: E402
from blin import worker  # noqa: E402
from blin.engines import model_profile  # noqa: E402
from blin.audit import BLOCK  # noqa: E402
from blin.planner import CTX_PER_SEQ, SLOTS, Device, capacity, chain_ms, line_slots, pass_ms, plan  # noqa: E402
from blin.router import GenerateRequest, Router, Worker  # noqa: E402
from blin.timing import Timing  # noqa: E402
from blin.validator import PROBATION, Validator  # noqa: E402
from scripts.bench import FRAME_MS, Engine, Link, Loop, Trace, clock, compose_devices  # noqa: E402
from scripts.bench_network import PROMPTS, TOKENS  # noqa: E402

MODEL, QUANT = "qwen3.5-0.8b", "Q8_0"
# What joins, an assumption: share of the devices, the chip it computes like, its speed factor (0.7 ms per layer times this;
# a Raspberry Pi 5 is 4), the memory it lends (MiB), the round trip of its access (ms), its upload (Mbit/s)
KINDS = {"phone": (.45, "gpu", (2.5, 6), (450, 1000), (20, 60), (10, 40)), "tablet": (.12, "gpu", (3, 8), (600, 1100), (12, 35), (15, 50)),
         "laptop": (.20, "gpu", (1.2, 4), (800, 1600), (10, 30), (20, 200)), "gaming-pc": (.06, "gpu", (.6, 1.5), (1000, 3000), (5, 20), (50, 500)),
         "raspberry-pi": (.10, "cpu", (3.5, 8), (700, 1400), (5, 25), (20, 200)), "old-pc": (.07, "cpu", (8, 20), (500, 1600), (8, 30), (10, 100))}
LOAD_S = 2.0  # a device reads its new layers from its disk
AUDIT_MS = 0.1, 1.2  # two cores of a MacBook Air redo one layer for one token, score one word (tests/test_audit.py)
EARTH_KM, KM_MS = 6371, 0.014  # round trip per km: light in a fibre 40 % longer than the straight line
TOWNS = 0.4  # share of the devices that live in towns along the roads between two cities
# Regions on the virtual clock: tokens per pass, and per pass that the planner promises when all the places are taken
# (reading the questions takes the rest)
PER_PASS, PER_PROMISE = 2.1, 1.36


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

    def __init__(self, devices: list[dict], proven: bool = False):
        self.trace, self.n_layer, self.proven = Trace(Trace.path(MODEL)), 24, proven
        v = self.v = Validator.__new__(Validator)
        v.a = Namespace(model=MODEL, quant=QUANT, slots=SLOTS, wire="float16", demo=False, audit_rate=0.3, ban=600)
        v.prof = model_profile(MODEL, QUANT, CTX_PER_SEQ * SLOTS, SLOTS)
        v.router, v.scores, v.lines, v.manual, v.paused, v.broken = Router(MODEL, slots=SLOTS), {}, [], None, False, False
        v.replan, v.probes, v.turn = asyncio.Event(), asyncio.Semaphore(blin.validator.PROBES), 0
        v.compute_plan, v.replay = self.compute_plan, self.replay
        v.router.max_ctx, v.router.on_failure = CTX_PER_SEQ, v.failed
        v.router.trusted = lambda w: v.score(w).streak >= PROBATION
        v.credit, v.paid_draw, v.paid_turn, v.auditing, v.unseen = 0.0, 0.0, False, False, asyncio.Event()
        v.ids, v.requests, v.tok_times, v.subs, v.last_audit = itertools.count(1), deque(maxlen=30), deque(maxlen=1), [], None
        v.totals = {"requests": 0, "tokens": 0, "audits": 0, "caught": 0}
        self.log, self.sessions = [], {}
        v.event = lambda text, kind="info", **data: self.log.append((asyncio.get_running_loop().time(), kind, text))
        for d in devices:
            self.join(d)
        self.loops = [asyncio.create_task(f()) for f in (v.planner_loop, v.synthetic_loop, v.audit_loop)]

    @staticmethod
    async def compute_plan(large, *args):  # it takes the time it takes on this computer
        t, p = time.perf_counter(), plan(*args)
        await asyncio.sleep(time.perf_counter() - t)
        return p

    async def replay(self, l0, l1, calls):
        pos, x, *_ = calls[-1]
        read = pos + len(x if l0 == 0 else x.read())
        await asyncio.sleep((read * (l1 - l0) * AUDIT_MS[0] + BLOCK * (l1 == self.n_layer) * AUDIT_MS[1]) / 1000)
        return True, "", {}

    def join(self, d: dict):
        timing, holder = Timing(d["like"], d["slow"]), worker.Holder()
        w = Worker(Cable(d["rtt_ms"], d["up_mbit"]), {"name": d["name"], "gpu": d["like"] == "gpu", "mem_mib": d["mem_mib"]})
        w.uid = w.hotkey = d["name"]
        self.v.score(w).streak = PROBATION * self.proven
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
            self.v.left(w)
        self.sessions[d["name"]] = w, asyncio.create_task(connected())

    def leave(self, name: str):
        self.sessions.pop(name)[0].ws.outbox.put_nowait(None)

    def at_work(self) -> int:
        return sum(len(c) for c in self.v.router.chains())

    async def ready(self):
        """Until every device has been measured, has its layers and has proved itself, and nothing changes any more."""
        quiet, v = 0.0, self.v
        while quiet < 5:
            await asyncio.sleep(0.5)
            busy = v.replan.is_set() or any(w.role in ("new", "probing", "loading") for w in v.router.workers)
            quiet = 0.0 if busy or not all(v.router.trusted(w) for c in v.router.chains() for w in c) else quiet + 0.5


async def region(devices: list[dict], churn: float, load: float, seconds: float, proven: bool = False, many: int | None = None) -> dict:
    loop, rng, n = asyncio.get_running_loop(), random.Random(1), len(devices)
    net, count = Region(devices, proven), itertools.count(n)
    t0 = loop.time()
    await net.ready()
    v, formed = net.v, loop.time() - t0
    if not v.router.chains():
        raise SystemExit("no line:\n" + "\n".join(f"{t:8.1f} {text}" for t, _, text in net.log[-12:]))
    lines = [v.router.line(c) for c in v.router.chains()]
    slots = [line_slots(c, v.prof) for c in lines]
    promised = sum(capacity(c, net.n_layer, s) for c, s in zip(lines, slots))
    questions, done, made, failed, waits = itertools.cycle(PROMPTS.values()), [], [0, 0], [], []
    paid, owe = Counter(), v.owe  # tokens of each line that its devices are owed, those of validation included
    passes, credited, credit = Counter(), Counter(), Worker.credit  # of each device: its pay has a limit

    def count_credit(w, n):
        share = credit(w, n)
        passes[w] += n
        credited[w] += n * share
        return share
    Worker.credit = count_credit

    def count_paid(w, l0, l1, calls, tokens, entry):
        paid[w.line] += tokens * (l0 == 0 and w.line is not None)
        owe(w, l0, l1, calls, tokens, entry)
    v.owe = count_paid

    def count_tokens(kind, **d):
        if kind == "token":
            made[0] += d["made"]
            made[1] += 1

    async def user():
        while True:
            try:
                done.append(await v.run_request(GenerateRequest(prompt=next(questions), max_tokens=TOKENS), True, count_tokens))
            except Exception as e:
                failed.append(str(getattr(e, "detail", e)))
                await asyncio.sleep(1)
    users = [asyncio.create_task(user()) for _ in range(max(1, round(load * sum(slots))) if many is None else many)]
    await asyncio.sleep(20)
    done.clear()
    paid.clear()
    passes.clear()
    credited.clear()
    made[:], start, work, moves, audits = [0, 0], loop.time(), [], len(net.log), v.totals["audits"]
    while loop.time() < start + seconds:
        await asyncio.sleep(churn or 5)
        work.append(net.at_work() / len(v.router.workers))
        waits += [loop.time() - max(s.drawn_at, t0 + formed) for s in v.scores.values() if s.sample and s.pending]
        if churn:
            net.leave(rng.choice(list(net.sessions)))
            net.join(device(rng, next(count)))
    took = loop.time() - start
    for t in [*users, *net.loops]:
        t.cancel()
    kinds = [kind for _, kind, _ in net.log[moves:]]
    return {"devices": n, "lines": len(lines), "devices per line": round(sum(map(len, lines)) / len(lines), 2), "places": sum(slots),
            "users": len(users), "formed in s": round(formed, 1), "tok_s": round(made[0] / took, 1), "passes_s": round(made[1] / took, 1),
            "passes_s promised by the planner": round(promised, 1),
            "tok_s of the lines, validation included": [round(x / took, 1) for _, x in sorted((+paid).items())][:8],
            "passes of a device, share of what it is paid for at most": round(statistics.median(n / took / w.most for w, n in passes.items()), 2),
            "passes paid, of the device that has the least": round(min(credited[w] / n for w, n in passes.items() if n), 3),
            "tok_s per user": round(statistics.median(r["decode_tok_s"] for r in done), 2) if done else None,
            "first word ms": round(statistics.median(r["ttft_ms"] for r in done)) if done else None,
            "devices at work": round(statistics.mean(work), 3), "answers": len(done), "failed": failed,
            "answers that changed line": sum(r["failovers"] > 0 for r in done), "reloads": kinds.count("assign"),
            "audits per s": round((v.totals["audits"] - audits) / took, 1),
            "last audit of a device, s ago": [round(statistics.median(waits)), round(max(waits))] if waits else None}


# ---- the whole Earth ----

def sphere(lat, lon) -> np.ndarray:
    lat, lon = np.radians(lat), np.radians(lon)
    return np.stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)], -1)


def km(a, b):
    return 2 * EARTH_KM * np.arcsin(np.clip(np.linalg.norm(a - b, axis=-1) / 2, 0, 1))


def cities():
    """(names, points on the sphere, people who could lend a device in millions, roads to the nearest cities of the country)"""
    names, at, people, roads = [], [], [], []
    for line in Path(__file__).with_name("cities.txt").read_text().splitlines():
        if not line.startswith("#"):
            head, rest = line.split(":", 1)
            _, share, longest = head.split()
            first = len(names)
            for city in rest.split(";"):
                *name, lat, lon, millions = city.split()
                names.append(" ".join(name))
                at.append((float(lat), float(lon)))
                people.append(float(share) * float(millions))
            here = sphere(*np.array(at[first:]).T)
            for i, c in enumerate(here):
                d = km(here, c)
                near = [j for j in np.argsort(d)[1:5] if d[j] < float(longest)]
                roads.append((first + np.array(near, int), d[near]))
    return names, sphere(*np.array(at).T), np.array(people), roads


def population(n: int, seed: int = 0) -> np.ndarray:
    """Where n devices are, on the sphere: around the cities, and in the towns along the roads between them."""
    rng, (_, at, people, roads) = np.random.default_rng(seed), cities()
    city = rng.choice(len(at), n, p=people / people.sum())
    out, spread = at[city], 4 + 11 * np.sqrt(people[city]) * rng.gamma(1.5, 0.7, n)  # km from the centre
    town = rng.random(n) < TOWNS
    for c in np.unique(city[town]):
        near, d = roads[c]
        if len(near):
            mine = np.flatnonzero(town & (city == c))
            weight = np.sqrt(people[near]) / d
            to = rng.choice(len(near), len(mine), p=weight / weight.sum())
            along = rng.beta(0.8, 1.6, len(mine))[:, None]
            out[mine] = at[c] * (1 - along) + at[near[to]] * along
            spread[mine] = 2 + d[to] * 0.03 * rng.gamma(1.0, 1.0, len(mine))
    out = out + rng.normal(size=(n, 3)) * spread[:, None] / EARTH_KM / math.sqrt(2)
    return out / np.linalg.norm(out, axis=1, keepdims=True)


def share_out(at: np.ndarray, most: int = 500, least: int = 50, far_km: float = 500) -> list[np.ndarray]:
    """The devices of each relay: near it, `most` at most (what one validator process relays). A group is cut in two halves
    across its longest direction while it is too large, or too wide with enough devices on both sides to make good lines."""
    todo, out = [np.arange(len(at))], []
    while todo:
        g = todo.pop()
        p = at[g] - at[g].mean(0)
        if len(g) <= most and (len(g) < 2 * least or np.linalg.norm(p, axis=1).mean() * EARTH_KM < far_km):
            out.append(g)
            continue
        order = np.argpartition(p @ np.linalg.eigh(p.T @ p)[1][:, -1], len(g) // 2)
        todo += [g[order[:len(g) // 2]], g[order[len(g) // 2:]]]
    return out


def relays(at: np.ndarray, groups: list[np.ndarray]) -> np.ndarray:
    """The city where each relay is (its number): the nearest to the middle of its devices, if it has enough of them."""
    _, where, people, _ = cities()
    middles = np.array([at[g].mean(0) for g in groups])
    return np.where(people > 0.2, middles @ where.T, -1).argmax(1)


def around(at: np.ndarray, groups: list[np.ndarray], city: str) -> tuple[np.ndarray, np.ndarray]:
    """The region whose middle is the nearest to a city, and where its relay is."""
    names, where, *_ = cities()
    g = groups[(np.array([at[g].mean(0) for g in groups]) @ where[names.index(city)]).argmax()]
    return g, where[relays(at, [g])[0]]


def members(at: np.ndarray, group: np.ndarray, relay: np.ndarray) -> list[dict]:
    """The devices of a region. The way to their relay adds to the round trip of their access."""
    out = [device(random.Random(int(i)), int(i)) for i in group]
    for d, far in zip(out, km(at[group], relay)):
        d["rtt_ms"] += far * KM_MS
    return out


def as_planned(d: dict) -> Device:
    """What the validator measures of a device."""
    unit, *rest = Timing(d["like"], d["slow"]).typical(3, 3, 3)
    return Device(d["name"], d["mem_mib"], unit, d["rtt_ms"] + FRAME_MS, *rest)


def planned(devices: list[dict]) -> dict:
    """A region as the planner makes it."""
    prof = model_profile(MODEL, QUANT, CTX_PER_SEQ * SLOTS, SLOTS)
    chains, idle = plan([as_planned(d) for d in devices], prof)
    n, slots = prof["n_layer"], [line_slots(c, prof) for c in chains]
    return {"devices": len(devices), "idle": len(idle), "lines": len(chains), "places": sum(slots),
            "passes_s": sum(capacity(c, n, s) for c, s in zip(chains, slots)), "rtt_ms": statistics.median(d["rtt_ms"] for d in devices),
            "full_ms": [pass_ms(c, n, s) for c, s in zip(chains, slots) for _ in range(s)],  # a pass of each user, all places taken
            "alone_ms": min((chain_ms(c, n) for c in chains), default=math.inf)}


def world(n: int, sample: int, pool, one_relay: bool = False) -> dict:
    """n devices on the Earth. Every region is planned, or a sample of them, drawn at random, which stands for the others."""
    at, where = population(n), cities()[1]
    groups = [np.arange(n)] if one_relay else share_out(at)
    chosen = random.Random(0).sample(range(len(groups)), min(sample, len(groups)))
    homes = relays(at, groups)
    r = list(pool.map(planned, [members(at, groups[i], where[homes[i]]) for i in chosen]))
    total = lambda key: sum(x[key] for x in r)
    all_, full = n / total("devices"), [ms for x in r for ms in x["full_ms"]]
    return {"devices": n, "relays": len(groups), "regions planned": len(r), "devices per line": round((total("devices") - total("idle")) / total("lines"), 2),
            "round trip ms": round(statistics.median(x["rtt_ms"] for x in r)), "devices at work": round(1 - total("idle") / total("devices"), 4),
            "users at once": round(total("places") * all_), "tok_s": round(total("passes_s") * all_ * PER_PROMISE),
            "tok_s per user, all places taken": round(1000 * PER_PASS / statistics.median(full), 1),
            "tok_s of a user alone": round(1000 * PER_PASS / statistics.median(x["alone_ms"] for x in r), 1)}


def virtual(coro) -> dict:
    """Runs on the virtual clock."""
    async def go():
        blin.router.time = worker.time = blin.validator.time = clock
        worker.print = lambda *a, **k: None
        # the engines only know the answers to these questions
        blin.validator.PROMPTS = {k: ([p.replace("{", "{{").replace("}", "}}") for p in PROMPTS.values()], [""]) for k in blin.validator.PROMPTS}
        return await coro
    with asyncio.Runner(loop_factory=Loop) as runner:
        return runner.run(go())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["region", "world", "check"])
    ap.add_argument("--devices", type=int, nargs="+", default=[100])
    ap.add_argument("--churn", type=float, default=0.0, help="seconds between two changes: one device leaves, another joins")
    ap.add_argument("--load", type=float, default=1.0, help="share of the places taken")
    ap.add_argument("--users", type=int, help="users at once, instead of --load")
    ap.add_argument("--demo", action="store_true", help="region: the six devices of docker/compose.yml")
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--city", default="Seattle", help="check: the region around it")
    ap.add_argument("--sample", type=int, default=48, help="world: regions planned, at most")
    ap.add_argument("--one-relay", action="store_true", help="world: a single relay for everybody")
    ap.add_argument("--out", help="world: writes the results there")
    a = ap.parse_args()
    if a.what == "world":
        with ProcessPoolExecutor() as pool:
            results = [world(n, a.sample, pool, a.one_relay) for n in a.devices]
        for r in results:
            print(json.dumps(r, indent=1))
        if a.out:
            Path(a.out).write_text(json.dumps(results, indent=1) + "\n")
        return
    n, t = a.devices[0], time.perf_counter()
    if a.what == "check":
        at = population(n)
        g, relay = around(at, groups := share_out(at), a.city)
        print(f"{len(g)} devices near {a.city}, one of {len(groups)} regions")
        devices, proven = members(at, g, relay), True  # the first command shows how devices prove themselves
    else:
        rng = random.Random(0)
        devices, proven = compose_devices() if a.demo else [device(rng, i) for i in range(n)], False
    print(json.dumps(virtual(region(devices, a.churn, a.load, a.seconds, proven, a.users)) | {"took s": round(time.perf_counter() - t)}, indent=1))


if __name__ == "__main__":
    main()
