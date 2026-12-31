"""What the owner of a machine is left with, when customers pay and nothing else does: 100, 500 and 1,000 machines, owners of every size, four prices
of electricity, half-empty and full lines. Then what the chain pays before the customers come, and when they pay as much as it does.

    uv run python scripts/economy.py    # a few minutes: the tables of docs/ECONOMY.md

The lines are those of the planner, around Paris, for Qwen3.5-397B, and the pay is that of the code: each answer is shared between the machines of its
line, by the layers that each one holds. What a machine reads and writes is calculated as in scripts/earns.py. Calculated, not measured.
"""
import random
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from blin.planner import capacity, line_slots, plan, row_kb, units  # noqa: E402
from blin.timing import Timing  # noqa: E402
from scripts import scale  # noqa: E402
from scripts.earns import PIECE  # noqa: E402

MODEL = "qwen3.5-397b"
PRICE = 0.36, 2.40  # dollars for a million words read, and written: the lowest offer on openrouter.ai, 31 December 2026
READS = 10  # words read for one written: a page and a short answer. Kimi K3.1 Pro was at 77 on the same site the week before
# Customers burn alpha and the chain mints some: once both weigh the same, the split of the emission is the split of the customers' money
SPLIT = .80, .15, .05  # machines, root and validators, team: what we plan after a year. The chain starts a subnet at .41, .41, .18
SPLITS = {"41 %, how the chain starts a subnet": .41, "66 %, as on lium.io, the subnet with the highest price": .66, "**80 %, what we plan after a year**": SPLIT[0]}
MINTED = 7200  # alpha a day for the machines, the validators and the team of a subnet
ALPHA = {"the median subnet": .529, "the 32nd": 1.551, "Chutes, the 2nd": 8.65}  # dollars: SubnetMovingPrice x TaoUsdPrice, main chain, block 9843423, 31 December 2026
USD = 1.0597  # for one euro, European Central Bank, 30 December 2026


@dataclass(frozen=True)
class Kind:
    gb: float  # lent
    gbs: float  # that its memory reads in a second, by its maker
    watts: float  # at work, with 80 W for its computer
    idle: float
    price: float  # dollars


CARDS = {  # used RTX 4090: median of 371 sales on eBay, pcprice.watch; new RTX 5090: aliteq.com; RTX PRO 6000: list price. December 2026
    "RTX 4090, used": Kind(22, 1008, 435, 100, 3218),  # held at 80 % of its power: 355 W, 3 % slower (tomshardware.com)
    "RTX 5090": Kind(30, 1792, 655, 100, 6995),
    "RTX PRO 6000": Kind(88, 1792, 680, 100, 16000)}
SLOWER = {"RTX 4090, used": 1.03}
HOMES = {"United States": 0.1864, "France": 0.249 * USD, "European Union": 0.28 * USD, "Germany": 0.362 * USD}  # a kWh: eia.gov, Eurostat, 2026
FARM = "RTX PRO 6000", 0.09  # what a large operator has: the largest cards, in one place, at half the price of a home. An assumption
OWNERS = {"one machine each": 0.0, "one owner has 20 %": 0.2, "one owner has 40 %": 0.4}
SEED = int(sys.argv[1]) if sys.argv[1:] else 0  # another draw of the machines and of where they are
SHARES = {"RTX 4090, used": .5, "RTX 5090": .3, "RTX PRO 6000": .2}  # what the others have. An assumption


def network(n: int, large: float, seed: int = SEED) -> list[dict]:
    """n machines around Paris: which card, whose, and at what price of a kWh. The large operator's are all in the same room."""
    rng = random.Random(seed)
    at = scale.population(20_000, seed)
    _, where, *_ = scale.cities()
    relay = where[scale.cities()[0].index("Paris")]
    near = at[np.argsort(-(at @ relay))[:n]]
    room, out = near[n // 3], []
    reads = statistics.median(scale.profile(MODEL)["reads_mib"]) / scale.FLASH_MIB * scale.M5_GBS / scale.USED
    for i in range(n):
        farm = i < large * n
        card = FARM[0] if farm else rng.choices(list(SHARES), list(SHARES.values()))[0]
        d = {"name": f"{i}", "like": "moe", "slow": reads / CARDS[card].gbs * SLOWER.get(card, 1) * scale.MOE.unit_ms / scale.SLOW_MS, "mem_mib": CARDS[card].gb * 953.7,
             "at": room if farm else near[i], "access": 1.0 if farm else rng.uniform(*scale.ACCESS_MS), "up_mbit": 1000 if farm else rng.uniform(100, 1000),
             "card": card, "owner": "the large one" if farm else f"owner {i}", "home": None if farm else list(HOMES)[i % len(HOMES)]}
        out.append(d | {"rtt_ms": scale.trip(d, {"access": 0, "at": relay})})
    return out


def lines(machines: list[dict]) -> dict[str, tuple[float, float]]:
    """The lines of a region when they are full: the work that each machine is paid for in a day (layers held x millions of words written, as in the scores:
    docs/INCENTIVE.md, 1) and the part of the day that it computes. The rest of the time it waits for its line."""
    prof, time = scale.profile(MODEL), Timing("moe")
    chains, idle = plan(scale.as_planned(machines, prof), prof)
    reads = time.layer_ms(PIECE) / PIECE / time.usual(bool(prof["head_ctx_mib"]), 3)[0]  # in times of a word written
    out = {d.id: (0.0, 0.0) for d in idle}
    for chain in chains:
        write = 1000 / (capacity(chain, prof, line_slots(chain, prof)) * scale.PER_PROMISE)
        read = max(max((b - a) * d.unit_ms * reads, d.kb_ms * row_kb(tuple(prof["cuts"][b])) if b < prof["n_layer"] else 0) for d, a, b in chain)
        written = 86400 * 1000 / (write + READS * read) / 1e6
        for d, a, b in chain:
            busy = written * 1e6 * (d.ms(a, b, prof["n_layer"]) + READS * (b - a) * d.unit_ms * reads) / 86400 / 1000
            out[d.id] = units(a, b, prof["n_layer"], prof["head_units"]) * written, min(busy / scale.PER_PROMISE, 1.0)
    return out


def shared(work: dict[str, tuple[float, float]], part: float = SPLIT[0]) -> dict[str, float]:
    """The machines' part of the customers' money goes to the work: dollars for each machine, in a day of full lines."""
    prof = scale.profile(MODEL)
    whole = prof["n_layer"] + prof["head_units"]  # of a word written
    return {k: w / whole * (READS * PRICE[0] + PRICE[1]) * part for k, (w, _) in work.items()}


def power(card: str, busy: float) -> float:
    """kWh in a day."""
    c = CARDS[card]
    return (c.idle + busy * (c.watts - c.idle)) * .024


if __name__ == "__main__":
    jobs = [(n, o) for n in (100, 500, 1000) for o in OWNERS]
    towns = {}  # as on the network, a region has 500 machines at most
    for job in jobs:
        machines = network(job[0], OWNERS[job[1]])
        towns[job] = [[machines[i] for i in g] for g in scale.share_out(np.array([m["at"] for m in machines]), 500, 100)]
    each = sorted(((job, k) for job in jobs for k in range(len(towns[job]))), key=lambda x: -len(towns[x[0]][x[1]]))
    with ProcessPoolExecutor(4) as pool:
        done = dict(zip(each, pool.map(lines, [towns[job][k] for job, k in each])))
    middle, small = statistics.median, "RTX 4090, used"
    print("| Machines | Owners | An RTX 4090 at home, a day | A card of the large owner, a day | For $1,000 of machines: the RTX 4090 | the large owner | Owners who gain |\n|---:|---|---:|---:|---:|---:|---:|")
    for job in jobs:
        machines, work = [d for t in towns[job] for d in t], {k: v for (j, _), w in done.items() if j == job for k, v in w.items()}
        paid = shared(work)
        for d in machines:
            d["net"] = paid[d["name"]] - power(d["card"], work[d["name"]][1]) * (HOMES[d["home"]] if d["home"] else FARM[1])
        mine, farm = [d["net"] for d in machines if d["card"] == small], [d["net"] for d in machines if not d["home"]]
        alone = [d["net"] for d in machines if d["home"]]
        print(f"| {job[0]:,} | {job[1]} | **${middle(mine):.2f}** | {f'${middle(farm):.2f}' if farm else ''} | ${middle(mine) / CARDS[small].price * 1000:.2f} | "
              f"{f'${middle(farm) / CARDS[FARM[0]].price * 1000:.2f}' if farm else ''} | {sum(x > 0 for x in alone) / len(alone):.1%} |")
        assert sum(x > 0 for x in alone) > .98 * len(alone), "more than two owners in a hundred lose money"  # the others wait for a line, or hold the few layers left at the end of one
    print(f"\n{job[0]:,} machines, {job[1]}")
    of = {c: [d["name"] for d in machines if d["card"] == c and d["home"]] for c in CARDS}
    for used in (1, .75, .5):
        print(f"\n| Lines {used:.0%} full | " + " | ".join(HOMES) + " |\n|---" + "|---:" * len(HOMES) + "|")
        for c in CARDS:
            print(f"| {c} | " + " | ".join(f"${middle(paid[i] * used - power(c, work[i][1] * used) * kwh for i in of[c]):.2f}" for kwh in HOMES.values()) + " |")
    print("\nAn RTX 4090 pays its electricity\n| | " + " | ".join(HOMES) + " |\n|---" + "|---:" * len(HOMES) + "|")
    of[small] = [i for i in of[small] if paid[i]]  # a few have no line: they wait for one
    first = lambda i, kwh: power(small, 0) * kwh / (paid[i] - (power(small, work[i][1]) - power(small, 0)) * kwh)
    print("| as soon as its lines are full at | " + " | ".join(f"{middle(first(i, kwh) for i in of[small]):.0%}" for kwh in HOMES.values()) + " |")
    print("| or, on full lines, if words sell at so much of today's price | " + " | ".join(f"{middle(power(small, work[i][1]) * kwh / paid[i] for i in of[small]):.0%}" for kwh in HOMES.values()) + " |")
    bill = {d["name"]: power(d["card"], work[d["name"]][1]) * (HOMES[d["home"]] if d["home"] else FARM[1]) for d in machines}
    print("\n| The machines' part | " + " | ".join(HOMES) + " | For $1,000 of machines, small owner | large owner |\n|---" + "|---:" * (len(HOMES) + 2) + "|")
    for name, part in SPLITS.items():
        paid = shared(work, part)
        each = [middle(paid[d["name"]] - bill[d["name"]] for d in machines if d["card"] == c and bool(d["home"]) == home) / CARDS[c].price * 1000 for c, home in ((small, True), (FARM[0], False))]
        print(f"| {name} | " + " | ".join(f"${x:.2f}".replace("$-", "-$") for x in [middle(paid[i] - power(small, work[i][1]) * kwh for i in of[small]) for kwh in HOMES.values()] + each) + " |")
    sold, power_bill = sum(shared(work, 1).values()) / len(machines), sum(bill.values()) / len(machines)
    print(f"\nA machine sells ${sold:.2f} a day on full lines, and its electricity costs ${power_bill:.2f}\n\n| Alpha at the price of | Minted, a day | of which for the machines | It pays the electricity of | Customers burn as much with |\n|---|---:|---:|---:|---:|")
    for name, price in ALPHA.items():
        print(f"| {name}, ${price:.2f} | ${price * MINTED:,.0f} | ${price * MINTED * SPLIT[0]:,.0f} | {price * MINTED * SPLIT[0] / power_bill:,.0f} machines | {price * MINTED / sold:,.0f} machines, full lines |")
