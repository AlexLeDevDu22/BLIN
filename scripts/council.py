"""The council under fire: up to 64 validators and thousands of machines, on the real code of blin/council.py and blin/planner.py. The validators are
far from one another (their messages take 20 to 150 ms), some stop, some lie. What is measured: how long a decision takes, and what part of the
machines stays at work. Messages, times and faults are simulated; the plans, the signatures' checks and the votes are the real ones.

    python scripts/council.py            the table (about a minute)
    python scripts/council.py 16 400     so many validators, so many machines
"""
import hashlib
import heapq
import itertools
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from blin import council
from blin.council import Council, decide, digest, obey, orders, told
from blin.planner import SLOTS, Device

NET = "simulated"


def prof(layers: int = 24, layer_mib: float = 60.0) -> dict:
    """A small model that can be cut anywhere, without its file."""
    from blin.wire import Part
    cut = [None] + [[Part("l_out", 1024)] for _ in range(layers - 1)]
    return {"model": "a", "quant": "Q8_0", "n_layer": layers, "n_embd": 1024, "n_seq": SLOTS, "cuts": cut, "layer_mib": [layer_mib] * layers, "ctx_mib": [4.0] * layers,
            "reads_mib": [layer_mib] * layers, "moe": False, "head_units": 3, "overhead_mib": 150.0, "embed_mib": 60.0, "table_mib": 0, "head_mib": 200.0, "head_ctx_mib": 0.0}


# a signature that only its owner can make, as far as this file goes: the real ones take 0.03 ms, and are in tests/test_council.py
mark = lambda who, data: hashlib.sha256(f"key of {who}".encode() + data).hexdigest()
check = lambda who, data, sig: sig == mark(who, data)


class World:
    """Validators, what they send one another, and what the machines are told. kinds: {validator: "silent" | "liar" | "two-faced"}."""

    def __init__(self, stakes: dict[str, int], machines: list[Device], kinds: dict | None = None, seed: int = 0, slots: int = SLOTS, a_prof=None):
        self.stakes, self.kinds, self.rng, self.prof = stakes, kinds or {}, random.Random(seed), a_prof or prof()
        self.there = {d.id: d for d in machines}
        self.now, self.queue, self.ids = 1.8e9, [], itertools.count()  # as a real clock: rounds are counted from 1970
        self.known: dict[tuple, dict] = {}  # facts -> plan: every honest validator computes the same, one of them is enough here
        self.up = {v for v in stakes if self.kinds.get(v) != "silent"}
        self.at = {v: (self.rng.uniform(0, 60), self.rng.uniform(0, 60)) for v in stakes}
        self.pay = {}
        self.sent, self.took, self.eyes = 0, 0.0, {}
        self.v = {}
        for who in stakes:
            c = self.v[who] = Council(NET, who, lambda data, who=who: mark(who, data), check, lambda *facts: self.plan(slots, *facts))
            c.stakes, c.block, c.seed = dict(stakes), 1, lambda block: hashlib.sha256(f"block {block}".encode()).hexdigest()
        self.caught: dict[str, set] = {}  # validator -> machines it caught
        self.blind: dict[str, set] = {}  # and those that it does not see yet

    def plan(self, slots, last, height, said, stakes, seed):
        key = digest([last and last["lines"], height, said, stakes, seed])
        if key not in self.known:
            t = time.perf_counter()
            self.known[key] = decide(last, height, said, stakes, seed, self.prof, slots), time.perf_counter() - t
        body, self.took = self.known[key]
        return body

    def sees(self, who: str) -> dict:
        """What this validator measured: near the truth, each in its own way. A liar has friends that nobody else sees, and finds the others slow."""
        key = who, int(self.now / 60), len(self.there), len(self.caught.get(who, ()))
        if key in self.eyes:
            return self.eyes[key]
        rng, out = random.Random(f"{who}{int(self.now / 60)}"), {}
        for id, d in self.there.items():
            if id in self.blind.get(who, ()):
                continue
            out[id] = None if id in self.caught.get(who, ()) else told(Device(id, d.mem_mib, d.unit_ms * rng.uniform(.95, 1.05), d.rtt_ms * rng.uniform(.9, 1.1)))
        if self.kinds.get(who) in ("liar", "two-faced"):
            out = {id: None if i % 2 else {**m, "is": [m["is"][0], 1000.0, *m["is"][2:]]} for i, (id, m) in enumerate(out.items()) if m}
            out |= {f"ghost{i}": told(Device(f"ghost{i}", 4000, 0.1, 1.0)) for i in range(5)}
        self.eyes[key] = out
        return out

    def post(self, who: str, some: list, late: float = 0.0):
        for to, m in some:
            for other in self.stakes if to is None else [to]:
                if other == who or other not in self.up:
                    continue
                if self.kinds.get(who) == "two-faced" and m.get("kind") == "vote" and self.rng.random() < .5:  # signs something else for half of them
                    b = council.ballot(NET, m["height"], m["view"], "0" * 64)
                    m = {**b, "by": who, "sig": mark(who, council.canon(b))}
                (x, y), (a, b) = self.at[who], self.at[other]
                heapq.heappush(self.queue, (self.now + late + (20 + abs(x - a) + abs(y - b)) / 1000 * self.rng.uniform(1, 1.3), next(self.ids), other, m))
                self.sent += 1

    def run(self, s: float, step: float = 0.5, until=None) -> float:
        """So many seconds pass, or less if `until` becomes true. Returns how many."""
        start, tick = self.now, self.now
        while self.now < start + s:
            tick += step
            while self.queue and self.queue[0][0] <= tick:
                self.now, _, who, m = heapq.heappop(self.queue)
                if who in self.up:
                    self.took = 0.0
                    self.post(who, self.v[who].hear(m, self.now), self.took)  # its vote leaves once it has computed the plan
                    if until and m["kind"] == "vote" and until():
                        return self.now - start
            self.now = tick
            for who in sorted(self.up):
                self.post(who, self.v[who].see(self.sees(who), self.pay.get(who), self.now))
                self.took = 0.0
                self.post(who, self.v[who].tick(self.now), self.took)
            if until and until():
                return self.now - start
        return self.now - start

    @property
    def honest(self) -> list[Council]:
        return [c for who, c in self.v.items() if who in self.up and self.kinds.get(who) not in ("liar", "two-faced")]

    def settled(self) -> bool:
        """Whether every honest validator that works has the same plan, and it is about the machines that are there."""
        done = [c.last for c in self.honest]
        good = {id for id in self.there if 3 * sum(self.stakes[w] for w, some in self.caught.items() if id in some) <= sum(self.stakes.values())}
        return all(done) and len({digest(d["head"]) for d in done}) == 1 and set(done[0]["body"]["machines"]) == good

    def at_work(self) -> float:
        body = self.honest[0].last["body"]
        return sum(id in self.there for line in body["lines"] if all(p[0] in self.there for p in line["parts"]) for id, *_ in line["parts"]) / len(self.there)


def crowd(n: int, seed: int = 1) -> list[Device]:
    rng = random.Random(seed)
    return [Device(f"m{i:05}", rng.uniform(500, 1500), rng.uniform(.3, 3), rng.uniform(5, 60)) for i in range(n)]


def scene(validators: int, machines: int, silent: int = 0, liars: int = 0) -> dict:
    names = [f"v{i:02}" for i in range(validators)]
    # the drawn order decides who is silent: never always the same place in the list
    bad = random.Random(5).sample(names, silent + liars)
    w = World({v: 1000 for v in names}, crowd(machines), {**{v: "silent" for v in bad[:silent]}, **{v: "liar" for v in bad[silent:]}})
    first = w.run(120, until=w.settled)
    assert w.settled(), "no plan"
    ghosts = [id for id in w.honest[0].last["body"]["machines"] if id.startswith("ghost")]
    work = w.at_work()
    # a machine of a line stops
    gone = w.honest[0].last["body"]["lines"][0]["parts"][0][0]
    del w.there[gone]
    repair = w.run(120, until=w.settled)
    assert w.settled(), "the line was not made again"
    one = orders(NET, w.honest[0].last)
    some = next(iter(w.there))
    obey(NET, one[some], some, (0, -1), w.stakes, check)
    return {"first": first, "repair": repair, "work": work, "ghosts": len(ghosts), "order_kb": len(council.canon(one[some])) / 1024, "lines": len(w.honest[0].last["body"]["lines"])}


if __name__ == "__main__":
    some = [tuple(map(int, sys.argv[1:]))] if sys.argv[1:] else [(4, 100), (16, 100), (64, 100), (16, 1000), (64, 1000)]
    print(f"{'validators':>10} {'machines':>9} {'silent':>7} {'liars':>6} {'lines':>6} {'at work':>8} {'first plan':>11} {'a line made again':>18} {'an order':>9}")
    for n, m, *_ in some:
        f = (n - 1) // 3
        for silent, liars in ((0, 0), (f, 0), (0, f)):
            r = scene(n, m, silent, liars)
            assert not r["ghosts"]
            print(f"{n:>10} {m:>9} {silent:>7} {liars:>6} {r['lines']:>6} {r['work']:>8.1%} {r['first']:>9.1f} s {r['repair']:>16.1f} s {r['order_kb']:>6.1f} KB", flush=True)
