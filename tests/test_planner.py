"""Planner checks: every line covers the model, every shard fits its device, lines are balanced so
that each device earns about its own speed, the plan is as good as the best of every grouping, and a
device gains nothing by splitting itself or lying about its speed.

    uv run python tests/test_planner.py
"""

import random
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.engines import model_profile
from blin.planner import (CTX_PER_SEQ, HEAD_UNITS, OVERHEAD_MIB, SLOTS, WINDOW, Device, balance, build, chain_ms, line_slots, plan,
                          shard_mib, stage_ms, units, value)
from blin.planner import capacity as capacity_
from blin.router import Router, Worker
from blin.timing import Timing

PROF = model_profile("qwen3.5-0.8b", "Q8_0", n_ctx=CTX_PER_SEQ * SLOTS, n_seq=SLOTS)
V0 = model_profile("qwen3.5-0.8b", "Q8_0")  # version 0: one request per line, 4096 tokens
N = PROF["n_layer"]


def check(devices, prof=PROF, slots=SLOTS, **now):
    chains, standby = plan(devices, prof, slots, **now)
    used = [d.id for c in chains for d, _, _ in c] + [d.id for d in standby]
    assert sorted(used) == sorted(d.id for d in devices), "every device is used once"
    for c in chains:
        assert c[0][1] == 0 and c[-1][2] == N, "chain covers the model"
        assert all(c[i][2] == c[i + 1][1] for i in range(len(c) - 1)), "ranges are contiguous"
        for d, a, b in c:
            assert b > a, "no empty shard"
            # the planner uses the average layer cost; the true cost may exceed it by a few MiB
            assert shard_mib(prof, a, b, line_slots(c, prof, slots)) + OVERHEAD_MIB - 40 <= d.mem_mib, f"{d.id} [{a},{b}) does not fit"
    return chains, standby


def capacity(chain, slots=SLOTS):
    """Passes per second of a full line, which takes as many requests as its memory allows."""
    return capacity_(chain, N, line_slots(chain, PROF, slots))


def total(chains, slots=SLOTS):
    return sum(capacity(c, slots) for c in chains)


def shares(chains, devices, slots=SLOTS):
    """Per device: (share of the pay, share of the compute, busy). Pay follows verified layer-tokens."""
    pay = {d.id: capacity(c, slots) * units(a, b, N) for c in chains for d, a, b in c}
    busy = {d.id: min(capacity(c, slots) * d.ms(a, b, N) / 1000, 1) for c in chains for d, a, b in c}
    P, C = sum(pay.values()), sum(1000 / d.unit_ms for d in devices)
    return {d.id: (pay.get(d.id, 0) / P, 1000 / d.unit_ms / C, busy.get(d.id, 0)) for d in devices}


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


def show(chains, standby, slots=SLOTS):
    for c in chains:
        print(f"   line {capacity(c, slots):5.1f} passes/s (stage {stage_ms(c, N):4.1f} ms, latency "
              f"{chain_ms(c, N):5.1f} ms, {line_slots(c, PROF, slots)} requests):", " → ".join(f"{d.id}[{a},{b})" for d, a, b in c))
    if standby:
        print("   standby:", ", ".join(d.id for d in standby))


# 1. a big device serves alone
chains, standby = check([Device("big", 4000, 1.0)])
assert len(chains) == 1 and len(chains[0]) == 1 and not standby

# 2. small devices team up, a plan worth at least that of version 0
devs = [Device("a", 700, 3.0), Device("b", 700, 1.0), Device("c", 700, 2.0)]
chains, standby = check(devs)
assert len(chains) == 1 and value((chains, standby), PROF) >= value(build(devs, PROF, False, SLOTS), PROF)

# 3. a device too small for any shard role that completes a chain waits on standby
chains, standby = check([Device("tiny", 300, 1.0)])
assert not chains and [d.id for d in standby] == ["tiny"]

# 4. two copies of the model when there is room for two
chains, standby = check([Device(f"d{i}", 800, 1.0 + i) for i in range(6)])
assert len(chains) >= 2

# 5. devices measured on the M5 localnet: never worth less than version 0
devs = [Device("macbook", 2000, 0.34, 1.3), Device("laptop", 800, 0.34, 0.5), Device("pi", 700, 0.28, 0.6),
        Device("phone", 600, 0.44, 0.3), Device("pi-zero", 450, 0.52, 0.4)]
chains, standby = check(devs)
assert value((chains, standby), PROF) >= value(build(devs, PROF, False, SLOTS), PROF)

# 6. a slow big device lends its memory to fast small ones when they cannot form a line without it
devs = [Device("old-big", 4000, 4.0), Device("fast-a", 600, 0.3), Device("fast-b", 600, 0.3)]
chains, standby = check(devs)
assert len(chains) == 1 and len(chains[0]) == 3, "the slow big device lends its memory to the fast ones"

# 7. the simulated network of docker/compose.yml, as the validator sees it: the speed of a device (--slow), what a pass
# costs it (blin/timing.py), its round trip plus 6 ms for a hop in Docker, 95 % of the container's memory
COMPOSE = [("gaming-pc", 1024, "gpu", 1.5, 6), ("laptop", 1024, "gpu", 2, 12), ("raspberry-pi", 1024, "cpu", 4, 2),
           ("phone", 832, "gpu", 3, 35), ("tablet", 768, "gpu", 6, 20), ("pi-zero", 608, "cpu", 16, 8)]


def device(name, mem, like, slow, rtt, shape=(3, 3, 3)):
    unit, *rest = Timing(like, slow).typical(*shape)
    return Device(name, mem * 0.95, unit, rtt + 6, *rest)


DEMO = [device(*d) for d in COMPOSE]
DEMO0 = [device(*d, shape=(1, 0, 1)) for d in COMPOSE]
before, after = check(DEMO0, V0, 1), check(DEMO)
t0, t1 = total(before[0], 1), total(after[0])
print(f"simulated network, version 0 (one request per line, one token per pass): {t0:.1f} passes/s")
show(*before, slots=1)
print(f"simulated network, balanced lines carrying up to {SLOTS} requests: {t1:.1f} passes/s")
show(*after)
s0, s1 = shares(before[0], DEMO0, 1), shares(after[0], DEMO)
print(f"   {'device':13s} {'pay v0':>7s} {'pay now':>8s} {'compute':>8s} {'busy v0':>8s} {'busy now':>9s}")
for d in DEMO:
    print(f"   {d.id:13s} {s0[d.id][0]:7.1%} {s1[d.id][0]:8.1%} {s1[d.id][1]:8.1%} {s0[d.id][2]:8.0%} {s1[d.id][2]:9.0%}")
small = ["raspberry-pi", "phone", "tablet", "pi-zero"]
print(f"   the four small devices: {sum(s0[i][0] for i in small):.0%} of the pay before, "
      f"{sum(s1[i][0] for i in small):.0%} now, for {sum(s1[i][1] for i in small):.0%} of the compute")
assert not after[1], "every device has work"
assert all(b - a <= 2 * N / 3 for c in after[0] for _, a, b in c), "every line of the demo is a team"
assert t1 >= 4 * t0, f"{t1:.1f} passes/s is not 4 x version 0 ({t0:.1f})"
# a device earns about its own speed, whoever its line-mates are. Layers are whole, and memory holds some devices back
layer_pay = {d.id: capacity(c) / sum(capacity(c) * (N + HEAD_UNITS) for c in after[0]) for c in after[0] for d, _, _ in c}
for d in DEMO:
    pay, comp, busy = s1[d.id]
    assert pay >= 0.75 * comp or comp - pay <= 1.1 * layer_pay[d.id], f"{d.id}: pay {pay:.1%} vs compute {comp:.1%}"
    assert pay <= 1.35 * comp, f"{d.id}: pay {pay:.1%} vs compute {comp:.1%}"
    assert busy >= 0.65, f"{d.id} busy only {busy:.0%}"
assert min(chain_ms(c, N) for c in after[0]) < 100, "fast devices together: a user alone waits for a short line"
mine, best = value(after, PROF), oracle(DEMO)
print(f"   value of this plan {mine:.1f}, of the best of all 203 groupings {best:.1f}")
assert mine >= 0.99 * best

# 7b. a Pi that writes nearly as fast as a laptop reads a question six times more slowly, and users wait for both. What the
# validator measured in Docker one day (ms per layer for one token, ms per hop), when it made raspberry-pi + gaming-pc the
# express line: the first word of a long question took 4.6 s instead of 1.3
SEEN = {"raspberry-pi": (2.62, 3.3), "gaming-pc": (1.32, 8.3), "pi-zero": (10.40, 11.6), "laptop": (1.49, 15.9),
        "tablet": (4.53, 26.0), "phone": (2.24, 40.9)}
router, seen = Router("qwen3.5-0.8b", without=["batching"]), []
for n, mem, like, *_ in COMPOSE:
    w = Worker(None, {"name": n, "gpu": like == "gpu", "mem_mib": mem * 0.95})
    w.unit_ms, w.base_ms = SEEN[n]
    seen.append(router.device(w))
chains, _ = check(seen)
express = {d.id for d, _, _ in min(chains, key=lambda c: chain_ms(c, N))}
print("   with the times measured in Docker, the express line is", " + ".join(sorted(express)))
assert express == {"gaming-pc", "laptop"}


# 8. a device gains nothing by splitting itself or by lying about itself
def pay_of(devs, ids):
    s = shares(plan(devs, PROF)[0], devs)
    return sum(s[i][0] for i in ids)


honest, rest, me = s1["gaming-pc"][0], DEMO[1:], DEMO[0]
lie = lambda mem, slow, i="": replace(me, id=f"gaming-pc{i}", mem_mib=mem * 0.95, unit_ms=me.unit_ms * slow)
lies = [("as 2 half-speed hotkeys sharing its memory", [lie(1024 / 2, 2, i) for i in range(2)]),
        ("as 2 half-speed hotkeys, its memory counted twice", [lie(1024, 2, i) for i in range(2)]),
        ("as 3 third-speed hotkeys, its memory counted 3 times", [lie(1024, 3, i) for i in range(3)]),
        ("announcing itself 2x slower", [lie(1024, 2)])]
for name, devs in lies:
    got = pay_of(devs + rest, [d.id for d in devs])
    print(f"   gaming-pc {name}: {got:.1%} of the pay (honest: {honest:.1%})")
    # layers are whole: the rounding can favour one split by a few percent, less than registering it costs
    assert got <= honest * 1.05, f"{name} earns {got:.1%} > {honest:.1%}"
pi = [replace(d, unit_ms=d.unit_ms * 2) if d.id == "raspberry-pi" else d for d in DEMO]
got = pay_of(pi, ["raspberry-pi"])
print(f"   raspberry-pi announcing itself 2x slower: {got:.1%} (honest: {s1['raspberry-pi'][0]:.1%})")
assert got < s1["raspberry-pi"][0]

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
        old = set(map(key, chains))
        chains, standby = check(devs, now=chains, turn=2 * turn + step)
        moved.append(sum(len(c) for c in chains if key(c) not in old))
        assert len(standby) <= 1, f"{[d.id for d in standby]} have no work"
fresh = plan(devs, PROF)
print(f"   100 devices, 30 leave and 30 join: {sum(moved) / len(moved):.1f} devices load other layers each time, {max(moved)} at most; "
      f"then the plan is worth {value((chains, standby), PROF) / value(fresh, PROF):.1%} of a new one")
assert max(moved) <= WINDOW + 20 and sum(moved) / len(moved) < 15
assert value((chains, standby), PROF) >= 0.9 * value(fresh, PROF)
print("ok")
