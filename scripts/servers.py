"""Servers with 8 graphics cards of 96 GB, 20 ms from the validator, that hold a giant together: what the planner makes of them if
each server is one machine, whose cards wait for one another, and if each card is a machine of its own (blin/worker.py, other_cards).
Calculated, not measured: uv run python scripts/servers.py"""

import math
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
from blin.planner import SLOTS, Device, capacity, line_slots, pass_ms, plan
from blin.timing import Timing
from giants import giants

CARDS, GIB, GB_S, RTT_MS = 8, 88, 1790, 20.0  # of a server; lent by each card and read by it in a second; to the validator and back


def fleet(prof: dict, servers: int, split: bool) -> list[Device]:
    unit = 1000 * sum(prof["reads_mib"]) / prof["n_layer"] / 1024 / (GB_S * 0.7)  # what a machine gets of the speed that the maker gives, as in docs/MEASURES.md, 14
    _, *shape = Timing("moe").usual(prof["head_ctx_mib"] > 0, 3)
    return [Device(f"server {s} card {c}", (1 if split else CARDS) * GIB * 1024, unit, RTT_MS, *shape, 0.02, port=True,
                   at=(RTT_MS * math.cos(2 * s), RTT_MS * math.sin(2 * s), 0.0)) for s in range(servers) for c in range(CARDS if split else 1)]


if __name__ == "__main__":
    for name, servers in (("deepseek-v4-pro", 2), ("glm-5.3", 2), ("kimi-k3.1-pro", 3)):
        prof, made = giants()[name], []
        for split in (False, True):
            line, = plan(fleet(prof, servers, split), prof, SLOTS)[0]
            slots = line_slots(line, prof, SLOTS)
            made.append(capacity(line, prof, slots))
            print(f"{name}: {servers} servers as {len(line)} machines: {made[-1]:.0f} passes per second for {slots} users, "
                  f"{1000 / pass_ms(line, prof, 1):.1f} for one alone")
        print(f"  {made[1] / made[0]:.1f} times more")
