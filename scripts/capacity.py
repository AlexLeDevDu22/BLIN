"""Does the planner's formula (blin/planner.py, capacity) tell what a line makes? Lines drawn at random are run by the real
router and the real worker loop on the virtual clock of scripts/bench.py, and their passes per second counted.

    uv run python scripts/capacity.py [lines]        # 36 by default, with 1 to 128 requests each: 20 minutes
"""
import asyncio
import itertools
import math
import os
import random
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"  # hundreds of networks load the same tokenizer, already on this computer
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import blin.router  # noqa: E402
import blin.worker  # noqa: E402
import scripts.bench as bench  # noqa: E402
from blin.engines import model_profile  # noqa: E402
from blin.planner import capacity  # noqa: E402

N, WORDS = 24, 128
REQUESTS = (1, 4, 8, 16, 32, 64, 128)


def draw(rng: random.Random) -> tuple[list[dict], list[tuple]]:
    """A line of 1 to 20 devices, from half the speed of an M5 to six times slower, 3 to 80 ms away: cut at random, or as the
    planner would, the slower the fewer layers."""
    g, fast = rng.choice([1, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20]), rng.choice([1, 1, 3])
    devices = [{"name": f"d{i}", "slow": rng.uniform(0.5, 2) * fast, "like": rng.choice(["gpu", "gpu", "gpu", "cpu"]),
                "rtt_ms": rng.uniform(3, 80), "up_mbit": 100, "mem_mib": 4000} for i in range(g)]
    ends = sorted(rng.sample(range(1, N), g - 1))
    if rng.random() < 0.5:
        speed = [1 / d["slow"] / (1 if d["like"] == "gpu" else 1.6) for d in devices]
        share = [max(1, round((N + 16) * v / sum(speed)) - 16 * (i == g - 1)) for i, v in enumerate(speed)]
        while sum(share) != N:
            i = share.index(max(share)) if sum(share) > N else rng.randrange(g)
            share[i] += 1 if sum(share) < N else -1
        ends = [*itertools.accumulate(share)][:-1]
    return devices, [(d["name"], a, b) for d, a, b in zip(devices, [0, *ends], [*ends, N])]


async def measure(devices, line, requests: int, warm: float, full: float) -> tuple[float, float, list]:
    """Passes and tokens per second of a line that so many users never leave, and the line as the planner sees it."""
    blin.router.time = blin.worker.time = bench.clock
    bench.line_slots = lambda *_: requests
    net, loop = bench.Network(devices, lines=[line]), asyncio.get_running_loop()
    asked, since, passes, words = itertools.cycle(bench.PROMPTS.values()), loop.time() + warm, 0, 0

    def count(kind, **d):
        nonlocal passes, words
        if kind == "token" and since <= loop.time() < since + full:
            passes, words = passes + 1, words + d["made"]

    async def user():
        while True:
            await net.ask(next(asked), WORDS, count)

    tasks = [asyncio.create_task(user()) for _ in range(requests)]
    await asyncio.sleep(warm + full)
    seen = net.router.line(net.router.chains()[0])
    for t in tasks + net.tasks:
        t.cancel()
    return passes / full, words / full, seen


def ratios(seed: int) -> list[float]:
    """What the formula says of a line over what it makes, for each number of requests."""
    devices, line = draw(random.Random(seed))
    prof, out = model_profile("qwen3.5-0.8b", "Q8_0"), []
    for n in REQUESTS:
        warm, full = 30.0, 40.0
        while True:  # everyone has ended an answer before we count
            with asyncio.Runner(loop_factory=bench.Loop) as r:
                made, words, seen = r.run(measure(devices, line, n, warm, full))
            answer = WORDS * n / max(words, 0.1)
            if warm >= 1.3 * answer:
                break
            warm, full = 1.5 * answer, max(40.0, answer / 2)
        out.append(capacity(seen, prof, n) / made)
    return out


if __name__ == "__main__":
    with ProcessPoolExecutor(6) as pool:
        rows = list(pool.map(ratios, range(int(sys.argv[1]) if len(sys.argv) > 1 else 36)))
    show = lambda r: f"{statistics.median(r):.2f} times what the line makes, within {100 * (math.exp(statistics.pstdev(map(math.log, r))) - 1):.0f} %"
    for n, col in zip(REQUESTS, zip(*rows)):
        print(f"{n:3} requests: the formula says {show(col)}")
    print(f"all {len(rows)} lines: {show([x for r in rows for x in r])}")
