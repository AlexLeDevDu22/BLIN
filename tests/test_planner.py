"""Planner checks: every line covers the model, every shard fits its device, lines are balanced so
that each device earns about its own speed, the plan is as good as the best of every grouping, and a
device gains nothing by splitting itself or lying about its speed.

    uv run python tests/test_planner.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.engines import model_profile
from blin.planner import (CTX_PER_SEQ, OVERHEAD_MIB, SLOTS, Device, balance, capacity, chain_ms, plan, stage_ms,
                          units)

PROF = model_profile("qwen3.5-0.8b", "Q8_0", n_ctx=CTX_PER_SEQ * SLOTS, n_seq=SLOTS)
V0 = model_profile("qwen3.5-0.8b", "Q8_0")  # version 0: one request per line, 4096 tokens
N = PROF["n_layer"]


def need_mib(l0, l1, prof=PROF):
    """Exact memory of shard [l0, l1), as the miner will allocate it."""
    return (sum(prof["layer_mib"][l0:l1]) + sum(prof["ctx_mib"][l0:l1])
            + (l0 == 0) * prof["embed_mib"] + (l1 == N) * prof["head_mib"])


def check(devices, prof=PROF, slots=SLOTS):
    chains, standby = plan(devices, prof, slots)
    used = [d.id for c in chains for d, _, _ in c] + [d.id for d in standby]
    assert sorted(used) == sorted(d.id for d in devices), "every device is used once"
    for c in chains:
        assert c[0][1] == 0 and c[-1][2] == N, "chain covers the model"
        assert all(c[i][2] == c[i + 1][1] for i in range(len(c) - 1)), "ranges are contiguous"
        for d, a, b in c:
            assert b > a, "no empty shard"
            # the planner uses the average layer cost; the true cost may exceed it by a few MiB
            assert need_mib(a, b, prof) + OVERHEAD_MIB - 40 <= d.mem_mib, f"{d.id} [{a},{b}) does not fit"
    return chains, standby


def total(chains, slots=SLOTS):
    return sum(capacity(c, N, slots) for c in chains)


def shares(chains, devices, slots=SLOTS):
    """Per device: (share of the pay, share of the compute, busy). Pay follows verified layer-tokens."""
    pay = {d.id: capacity(c, N, slots) * units(a, b, N) for c in chains for d, a, b in c}
    P, C = sum(pay.values()), sum(1000 / d.unit_ms for d in devices)
    return {d.id: (pay.get(d.id, 0) / P, 1000 / d.unit_ms / C, pay.get(d.id, 0) * d.unit_ms / 1000) for d in devices}


def partitions(s):
    if not s:
        yield []
        return
    for p in partitions(s[1:]):
        yield [[s[0]]] + p
        for i in range(len(p)):
            yield p[:i] + [[s[0]] + p[i]] + p[i + 1:]


def oracle(devices):
    """The best of every way to group the devices into lines (203 groupings of 6 devices)."""
    return max(sum(capacity(c, N) for g in p if (c := balance(g, PROF))) for p in partitions(devices))


def show(chains, standby, slots=SLOTS):
    for c in chains:
        print(f"   line {capacity(c, N, slots):5.1f} tok/s (stage {stage_ms(c, N):4.1f} ms, latency "
              f"{chain_ms(c, N):5.1f} ms):", " → ".join(f"{d.id}[{a},{b})" for d, a, b in c))
    if standby:
        print("   standby:", ", ".join(d.id for d in standby))


# 1. a big device serves alone
chains, standby = check([Device("big", 4000, 1.0)])
assert len(chains) == 1 and len(chains[0]) == 1 and not standby

# 2. small devices team up, at least as fast as version 0
devs = [Device("a", 700, 3.0), Device("b", 700, 1.0), Device("c", 700, 2.0)]
chains, standby = check(devs)
assert len(chains) == 1 and total(chains) >= total(plan(devs, PROF, 1)[0]) - 1e-9

# 3. a device too small for any shard role that completes a chain waits on standby
chains, standby = check([Device("tiny", 300, 1.0)])
assert not chains and [d.id for d in standby] == ["tiny"]

# 4. two copies of the model when there is room for two
chains, standby = check([Device(f"d{i}", 800, 1.0 + i) for i in range(6)])
assert len(chains) >= 2

# 5. devices measured on the M5 localnet: never slower than version 0
devs = [Device("macbook", 2000, 0.34, 1.3), Device("laptop", 800, 0.34, 0.5), Device("pi", 700, 0.28, 0.6),
        Device("phone", 600, 0.44, 0.3), Device("pi-zero", 450, 0.52, 0.4)]
chains, standby = check(devs)
assert total(chains) >= total(plan(devs, PROF, 1)[0]) - 1e-9

# 6. a slow big device lends its memory to fast small ones when they cannot form a line without it
devs = [Device("old-big", 4000, 4.0), Device("fast-a", 600, 0.3), Device("fast-b", 600, 0.3)]
chains, standby = check(devs)
assert len(chains) == 1 and len(chains[0]) == 3, "the slow big device lends its memory to the fast ones"

# 7. the simulated network of docker/compose.yml: speed = --slow x 0.6 ms per layer,
# fixed hop cost = RTT_MS + 1 ms, memory = 95 % of the container's limit
COMPOSE = [("gaming-pc", 1024, 1.5, 6), ("laptop", 1024, 2, 12), ("raspberry-pi", 1024, 4, 2),
           ("phone", 832, 3, 35), ("tablet", 768, 6, 20), ("pi-zero", 608, 16, 8)]
DEMO = [Device(i, mem * 0.95, slow * 0.6, rtt + 1) for i, mem, slow, rtt in COMPOSE]
before, after = check(DEMO, V0, 1), check(DEMO)
t0, t1 = total(before[0], 1), total(after[0])
print(f"simulated network, version 0 (one request per line): {t0:.1f} tok/s")
show(*before, slots=1)
print(f"simulated network, balanced lines carrying up to {SLOTS} requests: {t1:.1f} tok/s")
show(*after)
s0, s1 = shares(before[0], DEMO, 1), shares(after[0], DEMO)
print(f"   {'device':13s} {'pay v0':>7s} {'pay now':>8s} {'compute':>8s} {'busy v0':>8s} {'busy now':>9s}")
for d in DEMO:
    print(f"   {d.id:13s} {s0[d.id][0]:7.1%} {s1[d.id][0]:8.1%} {s1[d.id][1]:8.1%} {s0[d.id][2]:8.0%} {s1[d.id][2]:9.0%}")
small = ["raspberry-pi", "phone", "tablet", "pi-zero"]
print(f"   the four small devices: {sum(s0[i][0] for i in small):.0%} of the pay before, "
      f"{sum(s1[i][0] for i in small):.0%} now, for {sum(s1[i][1] for i in small):.0%} of the compute")
assert not after[1], "every device has work"
assert all(b - a <= 2 * N / 3 for c in after[0] for _, a, b in c), "every line of the demo is a team"
assert t1 >= 1.8 * t0, f"{t1:.1f} tok/s is not 1.8 x version 0 ({t0:.1f})"
for d in DEMO:
    pay, comp, busy = s1[d.id]
    assert abs(pay - comp) <= 0.03, f"{d.id}: pay {pay:.1%} vs compute {comp:.1%}"
    assert busy >= 0.65, f"{d.id} busy only {busy:.0%}"  # the pi-zero: one layer is the least it can hold
best = oracle(DEMO)
print(f"   best of all 203 groupings: {best:.1f} tok/s")
assert t1 >= 0.98 * best, f"{t1:.1f} tok/s, the best grouping makes {best:.1f}"


# 8. a device gains nothing by splitting itself or by lying about itself
def pay_of(devs, ids):
    s = shares(plan(devs, PROF)[0], devs)
    return sum(s[i][0] for i in ids)


honest, rest = s1["gaming-pc"][0], DEMO[1:]
lies = [("as 2 half-speed hotkeys sharing its memory", [Device(f"gpc-{i}", 1024 * 0.95, 1.8, 7) for i in range(2)]),
        ("as 3 third-speed hotkeys sharing its memory", [Device(f"gpc-{i}", 1024 * 0.95 / 3, 2.7, 7) for i in range(3)]),
        ("as 4 hotkeys with 2.4 times its memory", [Device(f"gpc-{i}", 608 * 0.95, 3.6, 7) for i in range(4)]),
        ("announcing itself 2x slower", [Device("gaming-pc", 1024 * 0.95, 1.8, 7)])]
for name, devs in lies:
    got = pay_of(devs + rest, [d.id for d in devs])
    print(f"   gaming-pc {name}: {got:.1%} of the pay (honest: {honest:.1%})")
    # layers are whole: the rounding can favour one split by a few percent, less than registering it costs
    assert got <= honest * 1.05, f"{name} earns {got:.1%} > {honest:.1%}"
pi = [Device(d.id, d.mem_mib, d.unit_ms * 2, d.rtt_ms) if d.id == "raspberry-pi" else d for d in DEMO]
got = pay_of(pi, ["raspberry-pi"])
print(f"   raspberry-pi announcing itself 2x slower: {got:.1%} (honest: {s1['raspberry-pi'][0]:.1%})")
assert got < s1["raspberry-pi"][0]

# 9. no device stays without work, whichever leaves or joins, unless it costs the network more than 15 %
for gone in DEMO:
    chains, standby = check([d for d in DEMO if d is not gone])
    assert not standby, f"without {gone.id}: {[d.id for d in standby]} have no work"
for mem, slow, rtt in ((832, 3, 35), (608, 16, 8), (1024, 4, 2), (608, 10, 60)):
    chains, standby = check(DEMO + [Device("new", mem * 0.95, slow * 0.6, rtt + 1)])
    assert not standby and total(chains) >= 0.85 * t1, f"new x{slow}: {standby}, {total(chains):.1f} tok/s"
chains, standby = check(DEMO + [Device("far", 480, 40.0, 300)])
assert [d.id for d in standby] == ["far"] and total(chains) >= t1 - 1e-6, "a device that only slows the others waits"
print("ok")
