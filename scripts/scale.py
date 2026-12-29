"""The network, larger than any we can plug in, with models that no machine can hold.

    uv run python scripts/scale.py region --devices 100                          # one validator and 100 machines of the world
    uv run python scripts/scale.py region --devices 100 --city Paris --km 1500   # the same, all within 1,500 km of Paris
    uv run python scripts/scale.py region --without direct                       # what an optimization brings (blin/router.py)
    uv run python scripts/scale.py region --devices 100 --churn 60               # a machine leaves and another joins every minute
    uv run python scripts/scale.py region --churn 60 --back 10                   # a machine starts again every minute, for 10 s
    uv run python scripts/scale.py region --demo --users 1                       # the devices of the Docker simulation, one user
    uv run python scripts/scale.py world --devices 1000 10000                    # the whole Earth: regions, each planned by the real planner

A region is the validator's own code (it measures the machines, plans their lines, moves them, relays, audits) and the machines'
own code, on a virtual clock (scripts/bench.py). The engines compute nothing: they take the time measured on real layers, scaled
to the memory of each machine, and send frames of the true size. The machines, and where they are, are an assumption: below.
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
from blin.links import NEAR, locate  # noqa: E402
from blin.audit import BLOCK  # noqa: E402
from blin.planner import CTX_PER_SEQ, SLOTS, Device, capacity, chain_ms, line_slots, link_ms, net_ms, pass_ms, plan  # noqa: E402
from blin.router import OPTIMIZATIONS, GenerateRequest, Router, Worker  # noqa: E402
from blin.second import Records  # noqa: E402
from blin.timing import SLOW_MS, Timing  # noqa: E402
from blin.validator import PROBATION, Validator  # noqa: E402
from blin.wire import GROUP, Part, unpack  # noqa: E402
from scripts.bench import FRAME_MS, Direct, Engine, Link, Loop, Trace, clock, compose_devices  # noqa: E402
from scripts.bench_network import LONG, PROMPTS, TOKENS  # noqa: E402
from scripts.giants import giants  # noqa: E402

SMALL, QUANT = "qwen3.5-0.8b", "Q8_0"  # the model whose answers the engines know, whatever they pretend to be
# What joins, an assumption: share of the machines, memory lent to the network (GB) and its speed (GB/s, makers' figures), upload
# (Mbit/s). The same as on the website (site/public/giants.js).
KINDS = {"512 GB workstation": (.3, 460, 1200, (100, 1000)), "96 GB graphics card": (.4, 88, 1792, (100, 1000)),
         "128 GB mini PC": (.3, 115, 273, (50, 500))}
ACCESS_MS = 1, 6  # what a machine takes to reach the network
# Round trip per km, on top of both accesses: 0.032 ms up to 1,000 km (Pluralis, 45 pairs of machines in Europe), then the
# speed of light in a fibre 40 % longer than the straight line
KM_MS, FAR_KM, FAR_MS = 0.032, 1000, 0.014
M5_GBS, FLASH_MIB = 166, 216.5  # blin/calibration/moe.json: what it reads for one word in a layer of DeepSeek V4 Flash, and how fast
USED = 0.7  # of the memory speed that makers give: engines on large graphics cards reach 60 to 75 % of it. An assumption
DISK_MIB_S = 3000  # a machine reads its new layers from its disk
DOWN_MIB_S = 119  # and downloads first those that it never held, at 1 Gbit/s. An assumption
MOE = Timing("moe")
AUDIT_MS = 0.1, 1.2  # two cores of a MacBook Air redo one layer of the small model for one token, score one word (tests/test_audit.py)
EARTH_KM = 6371
TOWNS = 0.4  # share of the machines that live in towns along the roads between two cities
# What six regions of 40 machines made on the virtual clock, for three giants around Paris and Chicago (docs/MEASURES.md §14). When all
# the places are taken: tokens for each pass that the planner promises (0.56 to 0.82), and that a user gets in the time it gives to
# a pass (0.8 to 1.9). For a user alone: the same on the best line, with a layer that drafts (0.9 to 1.2) and without (0.8 to 0.9)
PER_PROMISE, FULL, ALONE = 0.7, 1.4, {True: 1.1, False: 0.85}


def profile(model: str) -> dict:
    return model_profile(model, QUANT, CTX_PER_SEQ * SLOTS, SLOTS) if model == SMALL else giants()[model]


def device(rng: random.Random, i: int, prof: dict, at: np.ndarray, relay: np.ndarray) -> dict:
    """at: where it is on the Earth, a point of the unit sphere."""
    kind = rng.choices(list(KINDS), weights=[k[0] for k in KINDS.values()])[0]
    _, gb, gbs, up = KINDS[kind]
    scale = statistics.median(prof["reads_mib"]) / FLASH_MIB * M5_GBS / (gbs * USED)
    d = {"name": f"{kind}, no. {i}", "like": "moe", "slow": scale * MOE.unit_ms / SLOW_MS, "mem_mib": gb * 953.7, "at": at,
         "access": rng.uniform(*ACCESS_MS), "up_mbit": rng.uniform(*up)}
    return d | {"rtt_ms": trip(d, {"access": 0, "at": relay})}


def trip(a: dict, b: dict) -> float:
    """Round trip between two machines, in ms."""
    if "at" not in a:  # the devices of the Docker simulation are nowhere
        return (a["rtt_ms"] + b["rtt_ms"]) / 2
    far = float(km(a["at"], b["at"]))
    return a["access"] + b["access"] + min(far, FAR_KM) * KM_MS + max(far - FAR_KM, 0) * FAR_MS


class Cable(Link):
    """A connection that can be cut. shrink: the states of a giant are simulated so many times smaller than they are, and counted
    at their true size."""
    shrink, holder = 1, None

    def size(self, data):
        h, body = unpack(data)
        words = "ms" in h and self.holder.engine and self.holder.engine.last  # its answers are no states
        return len(data) + len(body) * (self.shrink - 1) * (not words)

    async def receive_bytes(self):
        if (data := await super().receive_bytes()) is None:
            raise WebSocketDisconnect
        return data


class Region:
    """A validator and its devices: the code that measures them, plans their lines, moves them and relays is the real one."""

    def __init__(self, devices: list[dict], model: str, proven: bool = False, without=(), shrink=True):
        self.trace, self.prof, self.proven, self.known, self.where = Trace(Trace.path(SMALL)), profile(model), proven, {}, {}
        cuts = self.prof["cuts"]
        self.shrink = math.gcd(*(p.width for c in cuts for p in c or ())) // GROUP if self.prof["moe"] and shrink else 1
        self.prof = self.prof | {"cuts": [c and [Part(p.name, p.width // self.shrink) for p in c] for c in cuts]}
        self.audit_ms = AUDIT_MS[0] * statistics.median(self.prof["reads_mib"]) / 33, AUDIT_MS[1]
        v = self.v = Validator.__new__(Validator)
        v.a = Namespace(model=model, quant=QUANT, slots=SLOTS, wire="float16", demo=False, audit_rate=0.3, ban=600)
        v.prof = self.prof
        blin.validator.crossing = self.crossing
        v.router, v.scores, v.lines, v.manual, v.paused, v.broken = Router(SMALL, slots=SLOTS, without={*without, *([] if self.prof["head_ctx_mib"] else ["mtp"])}), {}, [], None, False, False
        v.replan, v.probes, v.turn = asyncio.Event(), asyncio.Semaphore(blin.validator.PROBES), 0
        v.compute_plan, v.replay = self.compute_plan, self.replay
        v.router.model, v.router.max_ctx, v.router.on_failure = model, CTX_PER_SEQ, v.failed
        v.router.trusted = lambda w: v.score(w).streak >= PROBATION
        v.credit, v.paid_draw, v.paid_turn, v.auditing, v.unseen = 0.0, 0.0, False, False, asyncio.Event()
        v.ids, v.requests, v.tok_times, v.subs, v.last_audit = itertools.count(1), deque(maxlen=30), deque(maxlen=1), [], None
        v.records = Records()
        v.totals = {"requests": 0, "tokens": 0, "audits": 0, "caught": 0}
        self.log, self.sessions, self.disk, self.fetched = [], {}, {}, 0.0  # the layers on the disk of each machine, MiB downloaded
        v.event = lambda text, kind="info", **data: self.log.append((asyncio.get_running_loop().time(), kind, text))
        for d in devices:
            self.join(d)
        self.loops = [asyncio.create_task(f()) for f in (v.planner_loop, v.synthetic_loop, v.audit_loop, v.locate_loop)]

    def crossing(self, model, quant, l0, l1):
        e = Engine(self.trace, l0, l1, self.prof, None)
        return e.takes, e.gives

    @staticmethod
    async def compute_plan(large, *args):  # it takes the time it takes on this computer
        t, p = time.perf_counter(), plan(*args)
        await asyncio.sleep(time.perf_counter() - t)
        return p

    async def replay(self, l0, l1, calls):
        pos, x, *_ = calls[-1]
        read = pos + len(x if l0 == 0 else x.read())
        await asyncio.sleep((read * (l1 - l0) * self.audit_ms[0] + BLOCK * (l1 == self.prof["n_layer"]) * self.audit_ms[1]) / 1000)
        return True, "", {}

    def join(self, d: dict):
        timing, holder = Timing(d["like"], d["slow"]), worker.Holder()
        w = Worker(Cable(d["rtt_ms"], d["up_mbit"]), {"name": d["name"], "gpu": d["like"] != "cpu", "mem_mib": d["mem_mib"], "direct": True, "port": 1,
                                                          "partial": True})
        w.uid, w.hotkey, w.ws.shrink, w.ws.holder = d["name"], d["name"], self.shrink, holder
        if self.prof["moe"]:
            w.timing = MOE
        w.opened(d["name"])
        self.where[d["name"]] = d
        peers = Direct(d["name"], w.ws, self.known, lambda a, b: trip(self.where[a], self.where[b]))
        self.v.score(w).streak = PROBATION * self.proven
        holder._open = lambda: (Engine(self.trace, *holder.args[2:4], self.prof, timing), "cpu" if d["like"] == "cpu" else "metal")
        disk = self.disk.setdefault(d["name"], set())

        async def fetch(_, __, l0, l1):
            new = {*range(l0, l1)} - disk
            self.fetched += (mib := sum(self.prof["layer_mib"][i] for i in new))
            await asyncio.sleep(mib / DOWN_MIB_S)
            disk.update(new)
        holder.fetch = fetch

        async def compute(fn, *args):
            if fn == holder.load and args[2] is not None:
                await fetch(*args[:4])
            y, e = fn(*args), holder.engine
            ms = sum(self.prof["layer_mib"][e.l0:e.l1]) / DISK_MIB_S * 1000 if fn == holder.load and e else 0.0
            if e:
                ms, e.due = ms + e.due, 0.0
            await asyncio.sleep(ms / 1000)
            return y

        async def connected():  # what miner_socket does once a device has proved who it is
            session = asyncio.create_task(worker.session(w.ws, holder, compute, None, peers))
            await self.v.back(w, None)  # it started again: nothing in its memory
            self.v.replan.set()
            await self.v.router.pump(w)
            session.cancel()
            self.v.left(w)
        self.sessions[d["name"]] = w, asyncio.create_task(connected())

    def leave(self, name: str):
        self.sessions.pop(name)[0].ws.outbox.put_nowait(None)

    async def restart(self, name: str, seconds: float):
        self.leave(name)
        await asyncio.sleep(seconds)
        self.join(self.where[name])

    def at_work(self) -> int:
        return sum(len(c) for c in self.v.router.chains())

    async def ready(self):
        """Until every device has been measured, has its layers and has proved itself, and nothing changes any more."""
        quiet, v = 0.0, self.v
        while quiet < 5:
            await asyncio.sleep(0.5)
            busy = v.replan.is_set() or any(w.role in ("new", "probing", "loading") for w in v.router.workers)
            quiet = 0.0 if busy or not all(v.router.trusted(w) for c in v.router.chains() for w in c) else quiet + 0.5


async def region(devices: list[dict], model: str, churn: float, load: float, seconds: float, many: int | None = None, without=(), more=(),
                 shrink=True, back: float | None = None) -> dict:
    """more: the machines that join when others leave. back: the one that leaves comes back instead, after so many seconds."""
    loop, rng, n = asyncio.get_running_loop(), random.Random(1), len(devices)
    net, more = Region(devices, model, without=without, shrink=shrink), iter(more)
    t0 = loop.time()
    await net.ready()
    v, formed = net.v, loop.time() - t0
    if not v.router.chains():
        raise SystemExit("no line:\n" + "\n".join(f"{t:8.1f} {text}" for t, _, text in net.log[-12:]))
    lines, slots = [v.router.line(c) for c in v.router.chains()], [v.router.line_slots(c) for c in v.router.chains()]
    promised = sum(capacity(c, v.prof, s) for c, s in zip(lines, slots))
    questions, done, made, failed, waits, firsts = itertools.cycle(PROMPTS.values()), [], [0, 0], [], [], []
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
            asked, waiting = loop.time(), True

            def told(kind, **d):
                nonlocal waiting
                count_tokens(kind, **d)
                if waiting and kind == "token":  # noted at once: answers that end within the measure are the fastest ones
                    waiting = False
                    firsts.append((asked, loop.time() - asked))
            try:
                done.append(await v.run_request(GenerateRequest(prompt=next(questions), max_tokens=TOKENS), True, told))
            except Exception as e:
                failed.append(str(getattr(e, "detail", e)))
                await asyncio.sleep(1)
    users = [asyncio.create_task(user()) for _ in range(max(1, round(load * sum(slots))) if many is None else many)]
    await asyncio.sleep(60 if v.prof["moe"] else 20)  # everyone arrives at once, which is not what we measure
    done.clear()
    paid.clear()
    passes.clear()
    credited.clear()
    made[:], start, work, moves, audits, fetched = [0, 0], loop.time(), [], len(net.log), v.totals["audits"], net.fetched
    again = []
    while loop.time() < start + seconds:
        await asyncio.sleep(churn or 5)
        work.append(net.at_work() / len(v.router.workers))
        waits += [loop.time() - max(s.drawn_at, t0 + formed) for s in v.scores.values() if s.sample and s.pending]
        if churn and back is not None:
            again.append(asyncio.create_task(net.restart(rng.choice(list(net.sessions)), back)))
        elif churn:
            net.leave(rng.choice(list(net.sessions)))
            net.join(next(more))
    took, firsts = loop.time() - start, [s for asked, s in firsts if asked >= start]
    for t in [*users, *net.loops]:
        t.cancel()
    kinds = [kind for _, kind, _ in net.log[moves:]]
    return {"devices": n, "lines": len(lines), "devices per line": round(sum(map(len, lines)) / len(lines), 2), "places": sum(slots),
            "users": len(users), "formed in s": round(formed, 1), "tok_s": round(made[0] / took, 1), "passes_s": round(made[1] / took, 1),
            "passes_s promised by the planner": round(promised, 1), "tokens per pass": round(made[0] / made[1], 2) if made[1] else None,
            "tok_s of the lines, validation included": [round(x / took, 1) for _, x in sorted((+paid).items())][:8],
            "passes of a device, share of what it is paid for at most": round(statistics.median(n / took / w.most for w, n in passes.items()), 2),
            "passes paid, of the device that has the least": round(min(credited[w] / n for w, n in passes.items() if n), 3),
            "tok_s per user": round(statistics.median(r["decode_tok_s"] for r in done), 2) if done else None,
            "first word ms": round(statistics.median(firsts) * 1000) if firsts else None,
            "devices at work": round(statistics.mean(work), 3), "answers": len(done), "failed": failed,
            "answers that changed line": sum(r["failovers"] > 0 for r in done), "reloads": kinds.count("assign"),
            "GB of layers downloaded": round((net.fetched - fetched) / 1024),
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


def share_out(at: np.ndarray, most: int = 500, least: int = 100, far_km: float = 500) -> list[np.ndarray]:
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


def members(at: np.ndarray, group: np.ndarray, relay: np.ndarray, prof: dict) -> list[dict]:
    """The machines of a region."""
    return [device(random.Random(int(i)), int(i), prof, at[i], relay) for i in group]


def as_planned(devices: list[dict], prof: dict, direct: bool = True) -> list[Device]:
    """What the validator measures of the machines, where they are included."""
    rng, on = random.Random(0), {i: ((0.0, 0.0, 0.0), 0.0) for i in range(len(devices))}
    for _ in range(2 * direct):
        for i, d in enumerate(devices):
            some = rng.sample(range(len(devices)), min(len(devices), NEAR))
            on[i] = locate([((0.0, 0.0, 0.0), 0.0, d["rtt_ms"]), *((*on[j], trip(d, devices[j])) for j in some if j != i)])
    out = []
    for i, d in enumerate(devices):
        unit, *rest = Timing(d["like"], d["slow"]).usual(bool(prof["head_ctx_mib"]), 3)
        out.append(Device(d["name"], d["mem_mib"], unit, d["rtt_ms"] + FRAME_MS, *rest, 8.192 / d["up_mbit"], at=on[i][0] if direct else (),
                          mib_ms=1000 / DISK_MIB_S, port=direct))
    return out


def planned(devices: list[dict], model: str, direct: bool = True) -> dict:
    """A region as the planner makes it."""
    prof = profile(model)
    chains, idle = plan(as_planned(devices, prof, direct), prof)
    slots = [line_slots(c, prof) for c in chains]
    return {"devices": len(devices), "idle": len(idle), "lines": len(chains), "places": sum(slots),
            "passes_s": sum(capacity(c, prof, s) for c, s in zip(chains, slots)), "rtt_ms": statistics.median(d["rtt_ms"] for d in devices),
            "full_ms": [float(pass_ms(c, prof, s)) for c, s in zip(chains, slots) for _ in range(s)],  # a pass of each user, all places taken
            "alone_ms": [min(chain_ms(c, prof) for c in chains)] if chains else [],  # on the best line
            "step_ms": [float(net_ms(c) + sum(link_ms(d, b, prof) for d, _, b in c)) / len(c) for c in chains]}  # from a machine to the next


def world(n: int, model: str, sample: int, pool, one_relay: bool = False, direct: bool = True) -> dict:
    """n machines on the Earth. Every region is planned, or a sample of them, drawn at random, which stands for the others."""
    at, where, prof = population(n), cities()[1], profile(model)
    groups = [np.arange(n)] if one_relay else share_out(at)
    chosen = random.Random(0).sample(range(len(groups)), min(sample, len(groups)))
    homes = relays(at, groups)
    r = list(pool.map(planned, [members(at, groups[i], where[homes[i]], prof) for i in chosen], itertools.repeat(model), itertools.repeat(direct)))
    total = lambda key: sum(x[key] for x in r)
    all_, every = n / total("devices"), lambda key: [ms for x in r for ms in x[key]]
    return {"model": model, "devices": n, "relays": len(groups), "regions planned": len(r), "lines": round(total("lines") * all_),
            "devices per line": round((total("devices") - total("idle")) / total("lines"), 2),
            "round trip ms": round(statistics.median(x["rtt_ms"] for x in r)), "devices at work": round(1 - total("idle") / total("devices"), 4),
            "from a machine to the next, ms": round(statistics.median(every("step_ms")), 1),
            "users at once": round(total("places") * all_), "passes_s": round(total("passes_s") * all_), "tok_s": round(total("passes_s") * all_ * PER_PROMISE),
            "tok_s per user, all places taken": round(1000 * FULL / statistics.median(every("full_ms")), 1),
            "tok_s of a user alone": round(1000 * ALONE[bool(prof["head_ctx_mib"])] / statistics.median(every("alone_ms")), 1)}


async def inline(f, *args):
    done = f(*args)
    return await done if asyncio.iscoroutine(done) else done


def virtual(coro) -> dict:
    """Runs on the virtual clock."""
    async def go():
        blin.router.time = worker.time = blin.validator.time = clock
        worker.print = lambda *a, **k: None
        blin.validator.knock = lambda *to: inline(lambda: 1.0)  # every port opens
        asyncio.to_thread = inline  # a thread takes no virtual time
        # the engines only know the answers to these questions
        blin.validator.PROMPTS = {k: ([p.replace("{", "{{").replace("}", "}}") for name, p in PROMPTS.items() if name != LONG], [""]) for k in blin.validator.PROMPTS}
        return await coro
    with asyncio.Runner(loop_factory=Loop) as runner:
        return runner.run(go())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["region", "world"])
    ap.add_argument("--model", nargs="+", default=["deepseek-v4-pro"], choices=[*giants(), SMALL], help="world: one or several")
    ap.add_argument("--devices", type=int, nargs="+", default=[100])
    ap.add_argument("--city", default="Paris", help="region: where the validator is")
    ap.add_argument("--km", type=float, default=0.0, help="region: how far from it the machines are, at most (0: anywhere)")
    ap.add_argument("--churn", type=float, default=0.0, help="seconds between two changes: one machine leaves, another joins")
    ap.add_argument("--back", type=float, help="with --churn: nobody joins, the machine that leaves comes back after so many seconds")
    ap.add_argument("--load", type=float, default=1.0, help="share of the places taken")
    ap.add_argument("--users", type=int, help="users at once, instead of --load")
    ap.add_argument("--demo", action="store_true", help="region: the six devices of docker/compose.yml and the small model")
    ap.add_argument("--without", default="", help=f"switch optimizations off, separated by commas: {', '.join(OPTIMIZATIONS)}")
    ap.add_argument("--whole", action="store_true", help="region: frames of the true size, not only counted so. Slow")
    ap.add_argument("--seconds", type=float, default=60)
    ap.add_argument("--sample", type=int, default=48, help="world: regions planned, at most")
    ap.add_argument("--one-relay", action="store_true", help="world: a single relay for everybody")
    ap.add_argument("--out", help="world: writes the results there")
    a = ap.parse_args()
    without = [w for w in a.without.split(",") if w]
    if a.what == "world":
        with ProcessPoolExecutor() as pool:
            results = [world(n, m, a.sample, pool, a.one_relay, "direct" not in without) for m in a.model for n in a.devices]
        print(json.dumps(results, indent=1))
        if a.out:
            Path(a.out).write_text(json.dumps(results, indent=1) + "\n")
        return
    n, t, more, model = a.devices[0], time.perf_counter(), [], a.model[0]
    if a.demo:
        model, devices = SMALL, compose_devices()
    else:
        names, where, *_ = cities()
        relay, at, many = where[names.index(a.city)], population(100_000), n + round(a.seconds / a.churn if a.churn else 0) + 1
        there = np.flatnonzero(km(at, relay) < (a.km or math.inf))
        devices = members(at, random.Random(0).sample(list(there), many), relay, profile(model))
        devices, more = devices[:n], devices[n:]
    print(json.dumps(virtual(region(devices, model, a.churn, a.load, a.seconds, a.users, without, more, not a.whole, a.back))
                     | {"took s": round(time.perf_counter() - t)}, indent=1))


if __name__ == "__main__":
    main()
