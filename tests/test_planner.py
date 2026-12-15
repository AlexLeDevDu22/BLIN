"""Planner checks: every chain covers the model, every shard fits its device, the head sits on a fast
device, big devices serve alone, devices that cannot complete a chain wait on standby.

    uv run python tests/test_planner.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.engines import model_profile
from blin.planner import OVERHEAD_MIB, Device, chain_ms, plan

PROF = model_profile("qwen3.5-0.8b", "Q8_0")
N = PROF["n_layer"]


def need_mib(l0, l1):
    """Exact memory of shard [l0, l1), as the miner will allocate it."""
    return (sum(PROF["layer_mib"][l0:l1]) + sum(PROF["ctx_mib"][l0:l1])
            + (l0 == 0) * PROF["embed_mib"] + (l1 == N) * PROF["head_mib"])


def check(devices):
    chains, standby = plan(devices, PROF)
    used = [d.id for c in chains for d, _, _ in c] + [d.id for d in standby]
    assert sorted(used) == sorted(d.id for d in devices), "every device is used once"
    for c in chains:
        assert c[0][1] == 0 and c[-1][2] == N, "chain covers the model"
        assert all(c[i][2] == c[i + 1][1] for i in range(len(c) - 1)), "ranges are contiguous"
        for d, a, b in c:
            assert b > a, "no empty shard"
            # the planner uses the average layer cost; the true cost may exceed it by a few MiB
            assert need_mib(a, b) + OVERHEAD_MIB - 40 <= d.mem_mib, f"{d.id} [{a},{b}) does not fit"
    return chains, standby


def show(chains, standby):
    for c in chains:
        print("   chain", f"{chain_ms(c, N):6.1f} ms/token:", " → ".join(f"{d.id}[{a},{b})" for d, a, b in c))
    if standby:
        print("   standby:", ", ".join(d.id for d in standby))


# 1. a big device serves alone
chains, standby = check([Device("big", 4000, 1.0)])
assert len(chains) == 1 and len(chains[0]) == 1 and not standby

# 2. small devices team up; the fastest takes the head
devs = [Device("a", 700, 3.0), Device("b", 700, 1.0), Device("c", 700, 2.0)]
chains, standby = check(devs)
assert len(chains) == 1 and chains[0][-1][0].id == "b", "the head goes to the fastest device"

# 3. a device too small for any shard role that completes a chain waits on standby
chains, standby = check([Device("tiny", 300, 1.0)])
assert not chains and [d.id for d in standby] == ["tiny"]

# 4. two copies of the model when there is room for two
chains, standby = check([Device(f"d{i}", 800, 1.0 + i) for i in range(6)])
assert len(chains) >= 2

# 5. a big device serves alone when the small ones can team up without it (measured on the M5 localnet)
devs = [Device("macbook", 2000, 0.34, 1.3), Device("laptop", 800, 0.34, 0.5), Device("pi", 700, 0.28, 0.6),
        Device("phone", 600, 0.44, 0.3), Device("pi-zero", 450, 0.52, 0.4)]
chains, standby = check(devs)
assert len(chains) == 2 and [(d.id, a, b) for d, a, b in chains[0]] == [("macbook", 0, N)], chains

# 6. ... and joins a team when they cannot form a chain without it, if the team is faster
devs = [Device("old-big", 4000, 4.0), Device("fast-a", 600, 0.3), Device("fast-b", 600, 0.3)]
chains, standby = check(devs)
assert len(chains) == 1 and len(chains[0]) == 3, "the slow big device lends its memory to the fast ones"

# 7. the simulated network of docker/compose.yml
DEMO = [Device("gaming-pc", 2048, 0.6), Device("laptop", 1100, 1.1), Device("raspberry-pi-4", 1024, 1.8),
        Device("android-phone", 768, 2.5), Device("old-tablet", 640, 2.6), Device("pi-zero-2", 512, 6.0)]
print("simulated network (Q8_0):")
show(*check(DEMO))
print("ok")
