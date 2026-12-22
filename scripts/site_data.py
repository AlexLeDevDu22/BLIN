"""The networks of the website's simulator: what BLIN is expected to do on each of them.

    uv run python scripts/site_data.py     # writes site/public/networks.json, in a few minutes

No model runs. The real planner cuts the model, and the real router and worker loop run on a virtual clock, where each
device takes the time a real one was measured to take (scripts/bench.py). On the six devices of docker/compose.yml this
gives 27.7 tokens per second to one user, where the Docker network was measured at 27.0; with every place taken, 165
against 147 (docs/PERFORMANCE.md). What bigger models would do is only a calculation (scripts/split_cost.py).
"""
import argparse
import asyncio
import itertools
import json
import random
import statistics
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import blin.router  # noqa: E402
import blin.worker  # noqa: E402
from scripts.bench import Loop, Network, clock, compose_devices  # noqa: E402
from scripts.bench_network import PROMPTS, TOKENS  # noqa: E402
from scripts.scale import device  # noqa: E402
from scripts.split_cost import DEVICES, DRAFT_MS, FAMILY, NET, TAU  # noqa: E402
from blin.timing import Timing  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
WITHOUT = ("mtp", "lookup", "int8", "chunks", "batching", "cache", "kernels")  # the same planner, before the other optimizations
DRAWN = 40  # lines the page draws, at most
SHARES = 0, .1, .25, .5, .75, 1  # of the places taken; the first point is one user
LEND_GB = {"laptop": 8, "gaming-pc": 12, "raspberry-pi": 6, "old-pc": 4, "phone": 3, "tablet": 3, "pi-zero": 0}  # for a big model, an assumption
NEEDED = 60  # answers to draw a point from, at least one of each question


def kind(name: str, i: int, like: str, slow: float | None, mem_mib: float, rtt_ms: float, up_mbit: float) -> dict:
    return {"name": f"{name}-{i}", "like": like, "slow": slow, "mem_mib": mem_mib, "rtt_ms": rtt_ms, "up_mbit": up_mbit}


def kind_of(d: dict) -> str:
    return d["name"].rstrip("0123456789").rstrip("-")


def networks() -> dict[str, list[dict]]:
    rng = random.Random(0)
    near = lambda v, by=.2: v * rng.uniform(1 - by, 1 + by)  # two machines are never quite the same
    return {
        # the three real devices that shared a line on the testnet; None: as fast as the ones that were measured
        "home": [kind("laptop", 0, "gpu", None, 1200, 12, 50), kind("phone", 1, "gpu", 3, 1000, 35, 15), kind("raspberry-pi", 2, "cpu", None, 1200, 15, 50)],
        "bench": compose_devices(),
        "pis": [kind("raspberry-pi", i, "cpu", near(4, .05), 1200, near(15), near(50)) for i in range(12)],
        "school": [kind("laptop", i, "gpu", near(3), 1200, near(12), near(100)) for i in range(30)],
        "street": [device(rng, i) for i in range(100)],
        "region": [device(rng, i) for i in range(488)],
    }


def bigger(devices: list[dict]) -> list[dict]:
    """The bigger models of the family, in 4 bits: how many copies the network holds, and what a line would give one user.
    A calculation: the time to read the weights at the memory speed of each device, from its measured time per layer, plus
    40 ms per device for the network (measured on the testnet), three tokens per pass (published drafts)."""
    real = {"gpu": DEVICES["mac"], "cpu": DEVICES["pi"]}
    speed = lambda d: real[d["like"]] * Timing(d["like"]).layer_ms(1) / Timing(d["like"], d["slow"]).layer_ms(1)
    crowd = sorted(((LEND_GB[kind_of(d)], speed(d)) for d in devices), key=lambda x: (-x[1], -x[0]))
    out = []
    for name, (_, _, size, read) in FAMILY.items():
        line, held = [], 0.0
        for gb, gbs in crowd:
            if held < size and gb:
                line.append((gb, gbs))
                held += gb
        r = {"model": name.split(" ")[0], "gb": round(size), "copies": int(sum(gb for gb, _ in crowd) // size)}
        if held >= size:
            ms = sum(read * gb / held / gbs for gb, gbs in line) * 1000 + len(line) * NET["WAN, via the validator (measured, testnet)"]
            r |= {"line": len(line), "tok_s": round(1000 * TAU / (ms * 1.1 + DRAFT_MS), 1)}
        out.append(r | {"missing_gb": round(max(0.0, size - held), 1)})
    return out


async def ask_all(net: Network, users: int, warm: float, most: float) -> dict:
    """`users` people who ask one question after the other: what each one gets, and what the network makes."""
    loop, questions, done = asyncio.get_running_loop(), itertools.cycle(PROMPTS.values()), []
    start, made = loop.time() + warm, [0]

    def count(event, **d):
        made[0] += d["made"] if event == "token" and loop.time() >= start else 0

    async def user():
        while True:
            r = await net.ask(next(questions), TOKENS, count)
            if loop.time() > start:
                done.append(r)

    tasks = [asyncio.create_task(user()) for _ in range(users)]
    await asyncio.sleep(warm)
    while len(done) < max(NEEDED, users) and loop.time() < start + most:
        await asyncio.sleep(5)
    took = loop.time() - start
    for t in tasks:
        t.cancel()
    return {"users": users, "each": round(sum(r["tokens"] - 1 for r in done) / sum((r["tokens"] - 1) / r["decode_tok_s"] for r in done), 1),
            "all": round(made[0] / took, 1), "first_ms": round(statistics.median(r["ttft_ms"] for r in done))}


def point(job) -> tuple:
    """One point of a curve, on its own virtual clock."""
    name, devices, without, share = job

    async def go():
        blin.router.time = blin.worker.time = clock
        net = Network(devices, without=without)
        await asyncio.sleep(0.01)
        places = sum(net.slots)
        many = len(devices) > 50
        r = await ask_all(net, max(1, round(share * places)), 15 if many else 20, 25 if many else 400)
        for t in net.tasks:
            t.cancel()
        return name, bool(without), r, places, [[[n, a, b] for n, a, b in line] for line in net.lines]
    with asyncio.Runner(loop_factory=Loop) as runner:
        return runner.run(go())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", help="some of the networks, printed and not written")
    ap.add_argument("--jobs", type=int, default=6)
    a = ap.parse_args()
    nets = {k: v for k, v in networks().items() if not a.only or k in a.only}
    jobs = [(k, d, w, s) for k, d in nets.items() for w in ((), WITHOUT) for s in SHARES]
    out = {k: {"devices": len(ds), "kinds": Counter(map(kind_of, ds)), "bigger": bigger(ds), "now": [], "before": []}
           for k, ds in nets.items()}
    with ProcessPoolExecutor(a.jobs) as pool:
        for name, before, r, places, lines in pool.map(point, sorted(jobs, key=lambda j: -len(j[1]) * j[3])):
            print(name, "before" if before else "now", r, flush=True)
            net = out[name]
            net["before" if before else "now"].append(r)
            if not before:
                net |= {"places": places, "lines": lines[::-(-len(lines) // DRAWN)], "line_count": len(lines),
                        "at_work": sum(map(len, lines))}
    for net in out.values():
        for key in ("now", "before"):
            net[key].sort(key=lambda r: r["users"])
    if a.only:
        return print(json.dumps(out, indent=1))
    (ROOT / "site/public/networks.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
