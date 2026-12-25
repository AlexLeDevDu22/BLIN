"""What does a cheater earn, next to an honest device? One day of each strategy, on the validator's own code: what is owed, the draw,
the audits, the doubts, the bans and the scores. Only the clock and the verdicts are simulated: the chances of each come from the
audits we measured (docs/MEASURES.md, section 6).

    uv run python scripts/strategies.py [--every 14] [--users 0.5]

Everything we do not know is counted in favour of the cheater: all the time it saves turns into paid work (the validator caps the pay
at the speed that was proved), keys are free, and a new one gets its layers at once."""

import argparse
import asyncio
import random
import sys
from argparse import Namespace
from concurrent.futures import ProcessPoolExecutor
from itertools import count, product
from pathlib import Path

from gguf import GGML_QUANT_SIZES, GGMLQuantizationType

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from test_attacks import LIGHT, Clock, Device, network

HOURS, EPOCH_S, BUSY = 24, 1200, 10  # the testnet takes weights every 20 minutes; honest requests between two audits
PASS, DOUBT, CAUGHT = (True, "", {}), LIGHT, (False, "wrong", {})


def read(kind: str) -> float:
    """Time to compute with these weights, next to the 8 bits that are asked for, if reading them were all it took."""
    size = lambda k: (lambda n, b: b / n)(*GGML_QUANT_SIZES[GGMLQuantizationType[k]])
    return size(kind) / size("Q8_0")


# strategy: share of its requests it cheats on, for the validator and for users; the time each one takes then, next to an
# honest one; what an audit of it says: passed, in doubt, caught
STRATEGIES = {
    "Honest": (0, 0, 1, (1, 0, 0)),
    "6-bit weights": (1, 1, read("Q6_K"), (0.030, 0.406, 0.564)),
    "4-bit weights": (1, 1, read("Q4_0"), (0.001, 0.091, 0.908)),
    "6-bit weights to answer, the right ones to show its work": (1, 1, read("Q6_K"), (0.004, 0.496, 0.500)),
    "6-bit weights, and the right ones for the words it will have to show": (1, 1, read("Q6_K"), (0.574, 0.323, 0.102)),
    "The same, on the questions of users only": (0, 1, read("Q6_K"), (0.574, 0.323, 0.102)),
    "6-bit weights on the questions of users only, with a client that cannot show one layer": (0, 1, read("Q6_K"), (0, 1, 0)),
    "Leaves out one layer in ten": (1, 1, 0.9, (0.9, 0, 0.1)),
    "Makes up one answer in ten": (0.1, 0.1, 0, (0, 0, 1)),
    "Makes up one answer in a hundred": (0.01, 0.01, 0, (0, 0, 1)),
    "Makes up everything": (1, 1, 0.1, (0, 0, 1)),
}


async def day(name: str, again: bool, every: float, users: float, seed: int) -> float:
    """The sum of its scores over the day, those of its new keys as well. again: it comes back with one as soon as it is banned."""
    ours, theirs, time, chances = STRATEGIES[name]
    rng, names = random.Random(seed), count()
    with Clock() as clock:
        v = network(w := Device("0", 0, 12))
        v.reports, v.block, v.last_epoch = Namespace(add=lambda *_: None), 0, clock.now
        v.score(w).streak = 0
        end, spent, total = clock.now + HOURS * 3600, 0.0, 0.0

        async def replay(*_):
            return rng.choices((PASS, DOUBT, CAUGHT), chances if v.entry["cheats"] else (1, 0, 0))[0]
        v.replay = replay
        while clock.now < end:
            clock.now += every
            if v.score(w).banned and again:
                w = Device(str(next(names)), 0, 12)
                v.router.workers = [w]
            s = v.score(w)
            if not s.banned:
                w.role, spent = "serve", spent - BUSY
                while spent < 0:
                    user = rng.random() < users
                    cheats = rng.random() < (theirs if user else ours)
                    v.owe(w, 0, 12, [(0, None, "h", b"", 0)], 64, {"id": 0, "kind": "user" if user else "validation", "cheats": cheats})
                    spent += time if cheats else 1
                work, s.sample, s.unseen = s.sample, None, 0.0
                v.entry = work[-1]
                await v.audit(s, *work)
            if clock.now - v.last_epoch >= EPOCH_S:
                await v.epoch()
                total += sum(s.score for s in v.scores.values())
    return total


def run(job) -> float:
    return asyncio.run(day(*job))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--every", type=float, default=14, help="seconds between two audits of a device (14 in a region of 100 devices)")
    ap.add_argument("--users", type=float, default=0.5, help="share of the requests that come from users")
    ap.add_argument("--days", type=int, default=4, help="days of each, for the mean")
    a = ap.parse_args()
    jobs = [(n, again, a.every, a.users, seed) for n, again, seed in product(STRATEGIES, (False, True), range(a.days))]
    with ProcessPoolExecutor(4) as pool:
        made = list(pool.map(run, jobs, chunksize=1))
    mean = {(n, again): sum(m for m, j in zip(made, jobs) if j[:2] == (n, again)) / a.days for n, again in product(STRATEGIES, (False, True))}
    print("| What a device does | It waits for the end of its bans | It comes back at once with a new key |\n|---|---:|---:|")
    for n in STRATEGIES:
        print(f"| {n} | {' | '.join(f'{mean[n, again] / mean['Honest', False]:.1%}' for again in (False, True))} |")
    assert max(m for (n, _), m in mean.items() if n != "Honest") < 0.96 * mean["Honest", False], "cheating pays"


if __name__ == "__main__":
    main()
