"""Planner checks: every line covers the model, every shard fits its device, lines are balanced so
that each device earns about its own speed, the plan is as good as the best of every grouping, and a
device gains nothing by splitting itself or lying about its speed.

    uv run python tests/test_planner.py
"""

import math
import random
import statistics
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.engines import model_profile
from blin.links import NEAR, locate
from blin.planner import (CTX_PER_SEQ, HEAD_UNITS, SLOTS, WINDOW, Device, balance, chain_ms, held, keep, line_slots, plan,
                          shard_mib, stage_ms, units, value)
from blin.planner import capacity as capacity_
from blin.router import Router, Worker
from blin.timing import Timing
from scripts.giants import giants

README = (Path(__file__).resolve().parent.parent / "README.md").read_text()

PROF = model_profile("qwen3.5-0.8b", "Q8_0", n_ctx=CTX_PER_SEQ * SLOTS, n_seq=SLOTS)
N = PROF["n_layer"]


def check(devices, prof=PROF, **now):
    chains, standby = plan(devices, prof, SLOTS, **now)
    used = [d.id for c in chains for d, _, _ in c] + [d.id for d in standby]
    assert sorted(used) == sorted(d.id for d in devices), "every device is used once"
    for c in chains:
        assert c[0][1] == 0 and c[-1][2] == prof["n_layer"], "chain covers the model"
        assert all(c[i][2] == c[i + 1][1] for i in range(len(c) - 1)), "ranges are contiguous"
        assert all(prof["cuts"][a] for _, a, _ in c[1:]), "cut where the model can be cut"
        for d, a, b in c:
            assert b > a, "no empty shard"
            assert shard_mib(prof, a, b, line_slots(c, prof)) + prof["overhead_mib"] <= d.mem_mib, f"{d.id} [{a},{b}) does not fit"
    return chains, standby


def capacity(chain, prof=PROF):
    """Passes per second of a full line."""
    return capacity_(chain, prof, line_slots(chain, prof))


def total(chains, prof=PROF):
    return sum(capacity(c, prof) for c in chains)


def shares(chains, devices):
    """Per device: (share of the pay, share of the compute, busy). Pay follows verified layer-tokens; a device also spends time
    reading the questions."""
    pay = {d.id: capacity(c) * units(a, b, N) for c in chains for d, a, b in c}
    busy = {d.id: min(capacity(c) * (d.ms(a, b, N) + (b - a) * d.unit_ms * d.read) / 1000, 1) for c in chains for d, a, b in c}
    speed = {d.id: 1000 / d.unit_ms / (1 + d.read) for d in devices}
    return {i: (pay.get(i, 0) / sum(pay.values()), v / sum(speed.values()), busy.get(i, 0)) for i, v in speed.items()}


def partitions(s):
    if not s:
        yield []
        return
    for p in partitions(s[1:]):
        yield [[s[0]]] + p
        for i in range(len(p)):
            yield p[:i] + [[s[0]] + p[i]] + p[i + 1:]


def oracle(devices):
    """The most valuable of every way to group the devices into lines (203 groupings of 6 devices)."""
    plans = []
    for p in partitions(devices):
        lines = [balance(g, PROF) for g in p]
        plans.append(([c for c in lines if c], [d for g, c in zip(p, lines) if not c for d in g]))
    return max(value(p, PROF) for p in plans)


def show(chains, standby, prof=PROF):
    for c in chains:
        print(f"   line {capacity(c, prof):5.1f} passes/s (stage {stage_ms(c, prof):4.1f} ms, latency "
              f"{chain_ms(c, prof):5.1f} ms, {line_slots(c, prof)} requests):", " → ".join(f"{d.id}[{a},{b})" for d, a, b in c))
    if standby:
        print("   standby:", ", ".join(d.id for d in standby))


# 1. a big device serves alone
chains, standby = check([Device("big", 4000, 1.0)])
assert len(chains) == 1 and len(chains[0]) == 1 and not standby

# 2. devices too small for the model team up
devs = [Device("a", 760, 3.0), Device("b", 760, 1.0), Device("c", 760, 2.0)]
chains, standby = check(devs)
assert len(chains) == 1 and value((chains, standby), PROF) >= 0.99 * oracle(devs)

# 3. a device too small for any shard role that completes a chain waits on standby
chains, standby = check([Device("tiny", 300, 1.0)])
assert not chains and [d.id for d in standby] == ["tiny"]

# 4. two copies of the model when there is room for two
chains, standby = check([Device(f"d{i}", 800, 1.0 + i) for i in range(6)])
assert len(chains) >= 2

# 5. devices measured on the M5 localnet: the best plan
devs = [Device("macbook", 2000, 0.34, 1.3), Device("gpu-server", 800, 0.34, 0.5), Device("pi", 700, 0.28, 0.6),
        Device("mini-pc", 600, 0.44, 0.3), Device("old-server", 450, 0.52, 0.4)]
assert value(check(devs), PROF) >= 0.99 * oracle(devs)

# 6. a slow big device lends its memory to fast small ones when they cannot form a line without it
devs = [Device("old-big", 4000, 4.0), Device("fast-a", 600, 0.3), Device("fast-b", 600, 0.3)]
chains, standby = check(devs)
assert len(chains) == 1 and len(chains[0]) == 3, "the slow big device lends its memory to the fast ones"

# 7. the simulated network of docker/compose.yml, as the validator sees it: the speed of a device (--slow), what a pass
# costs it (blin/timing.py), its round trip plus 6 ms for a hop in Docker, 95 % of the container's memory
COMPOSE = [("workstation", 1024, "gpu", 1.5, 6), ("gpu-server", 1024, "gpu", 2, 12), ("cpu-server", 1024, "cpu", 4, 2),
           ("mini-pc", 832, "gpu", 3, 35), ("old-pc", 768, "gpu", 6, 20), ("old-server", 608, "cpu", 16, 8)]


def device(name, mem, like, slow, rtt):
    unit, *rest = Timing(like, slow).typical(3, 3, 3)
    return Device(name, mem * 0.95, unit, rtt + 6, *rest)


DEMO = [device(*d) for d in COMPOSE]
after = check(DEMO)
t1, s1 = total(after[0]), shares(after[0], DEMO)
print(f"simulated network: {t1:.1f} passes/s")
show(*after)
print(f"   {'device':13s} {'pay':>8s} {'compute':>8s} {'busy':>9s}")
for d in DEMO:
    print(f"   {d.id:13s} {s1[d.id][0]:8.1%} {s1[d.id][1]:8.1%} {s1[d.id][2]:9.0%}")
assert not after[1], "every device has work"
assert all(b - a <= 2 * N / 3 for c in after[0] for _, a, b in c), "every line of the demo is a team"
# a device earns about its own speed, whoever its line-mates are. Layers are whole, and memory holds some devices back
layer_pay = {d.id: capacity(c) / sum(capacity(c) * (N + HEAD_UNITS) for c in after[0]) for c in after[0] for d, _, _ in c}
for d in DEMO:
    pay, comp, busy = s1[d.id]
    assert pay >= 0.7 * comp or comp - pay <= 1.1 * layer_pay[d.id], f"{d.id}: pay {pay:.1%} vs compute {comp:.1%}"
    assert pay <= 1.35 * comp, f"{d.id}: pay {pay:.1%} vs compute {comp:.1%}"
    assert busy >= 0.65, f"{d.id} busy only {busy:.0%}"
assert min(chain_ms(c, PROF) for c in after[0]) < 120, "fast devices together: a user alone waits for a short line"
mine, best = value(after, PROF), oracle(DEMO)
print(f"   value of this plan {mine:.1f}, of the best of all 203 groupings {best:.1f}")
assert mine >= 0.99 * best

# 7b. a processor that writes nearly as fast as a GPU reads a question six times more slowly, and users wait for both. What the
# validator measured in Docker one day (ms per layer for one token, ms per hop), when it made cpu-server + workstation the
# express line: the first word of a long question took 4.6 s instead of 1.3
SEEN = {"cpu-server": (2.62, 3.3), "workstation": (1.32, 8.3), "old-server": (10.40, 11.6), "gpu-server": (1.49, 15.9),
        "old-pc": (4.53, 26.0), "mini-pc": (2.24, 40.9)}
router, seen = Router("qwen3.5-0.8b", without=["batching"]), []
for n, mem, like, *_ in COMPOSE:
    w = Worker(None, {"name": n, "gpu": like == "gpu", "mem_mib": mem * 0.95})
    w.unit_ms, w.base_ms = SEEN[n]
    seen.append(router.device(w))
chains, _ = check(seen)
express = {d.id for d, _, _ in min(chains, key=lambda c: chain_ms(c, PROF))}
print("   with the times measured in Docker, the express line is", " + ".join(sorted(express)))
assert express >= {"workstation", "gpu-server"} and "cpu-server" not in express


# 8. a device gains nothing by splitting itself or by lying about itself
def pay_of(devs, ids):
    s = shares(plan(devs, PROF)[0], devs)
    return sum(s[i][0] for i in ids)


honest, rest, me = s1["workstation"][0], DEMO[1:], DEMO[0]
lie = lambda mem, slow, i="": replace(me, id=f"workstation{i}", mem_mib=mem * 0.95, unit_ms=me.unit_ms * slow)
lies = [("as 2 half-speed hotkeys sharing its memory", [lie(1024 / 2, 2, i) for i in range(2)]),
        ("as 2 half-speed hotkeys, its memory counted twice", [lie(1024, 2, i) for i in range(2)]),
        ("as 3 third-speed hotkeys, its memory counted 3 times", [lie(1024, 3, i) for i in range(3)]),
        ("announcing itself 2x slower", [lie(1024, 2)])]
for name, devs in lies:
    got = pay_of(devs + rest, [d.id for d in devs])
    print(f"   workstation {name}: {got:.1%} of the pay (honest: {honest:.1%})")
    # layers are whole: the rounding can favour one split by a few percent, less than registering it costs
    assert got <= honest * 1.05, f"{name} earns {got:.1%} > {honest:.1%}"
pi = [replace(d, unit_ms=d.unit_ms * 2) if d.id == "cpu-server" else d for d in DEMO]
got = pay_of(pi, ["cpu-server"])
print(f"   cpu-server announcing itself 2x slower: {got:.1%} (honest: {s1['cpu-server'][0]:.1%})")
assert got < s1["cpu-server"][0]

# 9. whichever device leaves or joins, the plan is the best one, and a device waits only if it would cost the network more
# than its share
for gone in DEMO:
    devs = [d for d in DEMO if d is not gone]
    chains, standby = check(devs)
    assert len(standby) <= 1, f"without {gone.id}: {[d.id for d in standby]} have no work"
    assert value((chains, standby), PROF) >= 0.99 * oracle(devs), f"without {gone.id}: not the best plan"
for new in (("new", 832, "gpu", 3, 35), ("new", 608, "cpu", 16, 8), ("new", 1024, "cpu", 4, 2), ("new", 608, "gpu", 10, 60)):
    chains, standby = check(DEMO + [device(*new)])
    assert not standby and total(chains) >= 0.85 * t1, f"{new}: {standby}, {total(chains):.1f} passes/s"
chains, standby = check(DEMO + [Device("far", 480, 80.0, 1000)])
assert [d.id for d in standby] == ["far"] and total(chains) >= t1 - 1e-6, "a device that only slows the others waits"

# 10. a large network: a change moves few devices, everybody has work, and the plan stays good while devices come and go
rng = random.Random(1)
kinds = [(700, "gpu", 4, 40), (800, "gpu", 6, 20), (1100, "gpu", 2, 20), (1800, "gpu", 1, 10), (1000, "cpu", 6, 15)]
crowd = [device(f"{like}-{i}", mem * rng.uniform(.7, 1.3), like, slow * rng.uniform(.7, 1.4), rtt * rng.uniform(.5, 1.5))
         for i, (mem, like, slow, rtt) in enumerate(rng.choices(kinds, k=130))]
devs, coming = crowd[:100], crowd[100:]
chains, standby = check(devs)
assert len(standby) <= 1, f"{len(standby)} of 100 devices have no work"
key, moved = lambda c: tuple((d.id, a, b) for d, a, b in c), []
for turn, new in enumerate(coming):
    leaves = rng.choice(devs)
    devs = [d for d in devs if d is not leaves]
    for step in (1, 2):  # one leaves, then another joins
        devs = devs + [new] * (step == 2)
        old, here = set(map(key, chains)), {d.id for d in devs}
        now = [[(d if d.id in here else None, a, b) for d, a, b in c] for c in chains]
        chains, standby = check(devs, now=now, turn=2 * turn + step)
        moved.append(sum(len(c) for c in chains if key(c) not in old))
        assert len(standby) <= 1, f"{[d.id for d in standby]} have no work"
fresh = plan(devs, PROF)
print(f"   100 devices, 30 leave and 30 join: {sum(moved) / len(moved):.1f} devices load other layers each time, {max(moved)} at most; "
      f"then the plan is worth {value((chains, standby), PROF) / value(fresh, PROF):.1%} of a new one")
assert max(moved) <= WINDOW + 20 and sum(moved) / len(moved) < 15
assert value((chains, standby), PROF) >= 0.9 * value(fresh, PROF)

# 11. a machine leaves: another one without work takes its layers, and nobody else loads anything
devs = DEMO + [device("spare", 1024, "gpu", 3, 10)]
broken = [[(None if d.id == "gpu-server" else d, a, b) for d, a, b in c] for c in after[0]]
lines, idle = keep([d for d in devs if d.id != "gpu-server"], PROF, SLOTS, broken)
assert sorted([(a, b) for _, a, b in c] for c in lines) == sorted([(a, b) for _, a, b in c] for c in after[0])
assert not idle and sum(d.id == "spare" for c in lines for d, _, _ in c) == 1
lines, idle = keep([d for d in DEMO if d.id != "gpu-server"], PROF, SLOTS, broken)
mates = {d.id for c in broken if any(d is None for d, _, _ in c) for d, _, _ in c if d}
assert len(lines) == len(after[0]) - 1 and mates and {d.id for d in idle} == mates, "nobody can: its line is free for the next plan"

# 12. the largest open models, over large machines that each hold a small part of them: layers of very different sizes, few places
# to cut GLM 5.3, up to nine vectors at a cut of Kimi K3.1 Pro
KINDS = [(94, 1790), (78, 3350), (480, 819), (230, 819), (62, 3000), (31, 1790), (118, 273)]  # GB for BLIN, GB/s
for name, prof in giants().items():
    drafts = prof["head_ctx_mib"] > 0  # it has a layer that proposes the next words
    _, *moe = Timing("moe").typical(3, 3 * drafts, 3)
    assert prof["moe"] and prof["head_units"] == (3 if drafts else 1), "the end of a giant costs about one of its layers, and its drafts two"
    if name == "deepseek-v4.1-flash":  # between the layers that share a memory, and every four of them in the one of its second half
        assert [i for i, c in enumerate(prof["cuts"]) if c] == [1, 2, 8, 14, 20, 24, 28, 32, 36] and prof["embed_mib"] < 1000, "its table of 200 GB is not in memory"
    elif "deepseek" in name:  # its first three layers read the words themselves: only the first machine knows them
        assert not prof["cuts"][1] and not prof["cuts"][2] and prof["cuts"][3]
    rng, reads = random.Random(1), sum(prof["reads_mib"]) / prof["n_layer"] / 1024
    # a request among three takes a layer of DeepSeek V4 Flash 2.5 times what reading its weights for one token takes (calibration/moe.json)
    fleet = [Device(f"{gb} GB, no. {i}", gb * 953.7, 1000 * reads / (bw * 0.4), rng.uniform(5, 60), *moe, rng.uniform(0.01, 0.1))
             for i, (gb, bw) in enumerate(rng.choices(KINDS, k=100))]
    t = time.perf_counter()
    chains, standby = check(fleet, prof)
    t = time.perf_counter() - t
    room, best = sum(d.mem_mib for d in fleet) / sum(prof["layer_mib"]), max(chains, key=lambda c: 1 / chain_ms(c, prof))
    print(f"   {name}: 100 machines with room for {room:.1f} copies make {len(chains)} lines, planned in {t:.1f} s; the best: {len(best)} "
          f"machines, {line_slots(best, prof)} requests, {capacity(best, prof):.0f} passes/s, {1000 / chain_ms(best, prof):.1f} for a user alone")
    assert len(chains) >= room / 2 and t < 30

# the example of the README
prof = giants()["deepseek-v4-pro"]
(line,), _ = plan([Device(n, gb * 953.7, 1000 * sum(prof["reads_mib"]) / 61 / 1024 / (bw * .7), 12, *Timing("moe").typical(3, 3, 3)[1:], .05)
                   for n, gb, bw in (("1", 460, 1200), ("2", 460, 1200), ("card", 88, 1792))], prof)
assert [(a + 1, b) for _, a, b in line] == [(1, 29), (30, 58), (59, 61)] and line[-1][0].id == "card", line
assert all(f"layers {a + 1} to {b}<" in README or f"layers {a + 1} to {b}\"" in README for _, a, b in line)

# the first machine of DeepSeek V4.1 Flash keeps a table of 209 GB on its disk, next to its layers: one with a small disk is never the first
prof, few = giants()["deepseek-v4.1-flash"], [replace(d, disk_mib=d.mem_mib + (300_000 if i % 4 == 0 else 50_000)) for i, d in enumerate(fleet[:24])]
chains, _ = check(few, prof)
assert 199_000 < prof["table_mib"] < 200_000 and chains and all(d.disk_mib > d.mem_mib + prof["table_mib"] for (d, _, _), *_ in chains)
assert not plan([replace(d, disk_mib=d.mem_mib) for d in few], prof)[0], "nobody can read the table"
(_, a, b), *rest = line = max(chains, key=len)
small, large = (replace(fleet[0], id=name, mem_mib=480 * 953.7, disk_mib=480 * 953.7 + more) for name, more in (("small", 0), ("large", 300_000)))
for spares, found in ([small], 0), ([small, large], 1):  # the first of a line leaves
    lines, _ = keep([d for d, _, _ in rest] + spares, prof, SLOTS, [[(None, a, b), *rest]])
    assert rest and len(lines) == found and all(c[0][0].id == "large" for c in lines), lines

# 13. machines all over the world that hand their states to each other: round trips tell where they are, whatever one of them
# says, and lines of neighbours in a short order are worth more
rng, np_rng = random.Random(3), np.random.default_rng(3)
globe = np_rng.normal(size=(101, 3))
globe = 200 * globe / np.linalg.norm(globe, axis=1)[:, None]  # a way of 200 ms goes to the center of the Earth and back
globe[0], high = globe[1], np.append(0, np_rng.uniform(1, 8, 100))
trip = np.linalg.norm(globe[:, None] - globe, axis=2) * np_rng.normal(1, 0.1, (101, 101)) + high[:, None] + high
trip = (trip + trip.T) / 2
trip[7], trip[:, 7] = 0.1, 0.1  # next door to everyone, it says
place, near = {0: ((0.0,) * 3, 0.0)}, {}
for i in range(1, 101):
    near[i] = rng.sample(sorted(set(place) - {0}), min(i - 1, NEAR))
    for j in near[i]:
        near[j].append(i)
    for j in [i, *near[i]]:
        known = [k for k in near[j] if k in place]
        place[j] = locate([(*place[k], trip[j, k]) for k in [0, *rng.sample(known, min(len(known), NEAR))]])
said = np.array([[math.dist(place[i][0], place[j][0]) + place[i][1] + place[j][1] for j in place] for i in place])
others = [(i, j) for i in place for j in place if i < j and 7 not in (i, j)]
wrong = statistics.median(abs(said[p] / trip[p] - 1) for p in others)
prof, gains = giants()["deepseek-v4-pro"], []
reads = sum(prof["reads_mib"]) / prof["n_layer"] / 1024
fleet = [Device(str(i), gb * 953.7, 1000 * reads / (bw * 0.4), trip[0, i], *moe, 0.05, at=place[i][0], port=True)
         for i, (gb, bw) in enumerate(rng.choices(KINDS, k=100), 1)]
worths = [value(check(f, prof), prof) for f in (fleet, [replace(d, at=()) for d in fleet])]
print(f"   100 machines over the world, placed within {wrong:.0%}: plans worth {worths[0] / worths[1]:.2f} times as much with direct links")
assert wrong < 0.15 and worths[0] > 1.2 * worths[1]

# 14. the layers of a giant take minutes to load: lines at work stay as they are when the measures of their devices only wander a
# little, and are drawn again when the time to load costs nothing
prof = giants()["deepseek-v4-pro"]
few = [replace(d, unit_ms=d.unit_ms * sum(prof["reads_mib"]) / prof["n_layer"] / 1024 / reads, mib_ms=0.35) for d in fleet[:30]]
few = few[:next(k for k in range(1, 30) if sum(d.mem_mib for d in few[:k]) > 2.6 * sum(prof["layer_mib"]))]
now, _ = plan(few, prof)
wander, moves = random.Random(5), []
for mib_ms in (0.35, 0.0):
    moved = 0
    for _ in range(4):
        again = [replace(d, unit_ms=d.unit_ms * wander.uniform(.96, 1.04), rtt_ms=d.rtt_ms * wander.uniform(.9, 1.1), mib_ms=mib_ms) for d in few]
        of = {d.id: d for d in again}
        new, _ = plan(again, prof, now=[[(of[d.id], a, b) for d, a, b in c] for c in now])
        moved += len(held(new) - held(now))
    moves.append(moved)
print(f"   {len(few)} machines at work, their measures wander: {moves[0] / 4:.1f} load other layers, {moves[1] / 4:.1f} if loading were free")
assert moves[0] < moves[1]
print("ok")
