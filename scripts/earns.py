"""What a machine that serves a giant makes in a day, next to its electricity and to today's prices (docs/GIANTS.md).

    uv run python scripts/earns.py    # 30 s

The lines are the planner's, in one region around Paris with every place taken, as in scripts/scale.py. A customer sends a text and pays for
what is read and for what is written. A machine computes a word of the text with 511 others, in the time that we measured on a layer of
DeepSeek V4 Flash at its true size (blin/calibration/moe.json): five times less than a word it writes. On the network both weigh the same. A line
reads at the pace of its slowest chip or upload, and does nothing else meanwhile: we count one after the other what it does together.
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blin.planner import capacity, line_slots, plan, row_kb  # noqa: E402
from blin.timing import Timing  # noqa: E402
from scripts import scale  # noqa: E402

KINDS = dict(scale.KINDS)
WATTS = {"512 GB workstation": 385, "96 GB graphics card": 700, "128 GB mini PC": 200}  # at most, computer included: makers' figures, 100 W for the PC of a card
KWH = 0.1864  # dollars, a home in the United States, October 2026: eia.gov/electricity/monthly, table 5.6.A
# dollars for a million tokens read, and written: the offer that sells written tokens for the least on openrouter.ai, 29 December 2026
PRICE = {"deepseek-v4-pro": (0.89, 1.507), "kimi-k3.1-pro": (0.66, 4.01)}
READS = {"only written": 0, "a page read for a short answer, 10 to 1": 10, "documents to sort or extract, 20 to 1": 20}  # words read for one written
PIECE = 512  # tokens read together (blin/router.py, CHUNKS)


def one(job: tuple[str, str]) -> list[tuple[float, float]]:
    """Lines of 80 machines of one kind: for each kind of work, the tokens that a machine reads and writes in a day, in millions."""
    kind, model = job
    scale.KINDS = {kind: KINDS[kind]}
    at, prof, time = scale.population(10_000), scale.profile(model), Timing("moe")
    group, relay = scale.around(at, scale.share_out(at), "Paris")
    chains, idle = plan(scale.as_planned(scale.members(at, group[:80], relay, prof), prof), prof)
    reads = time.layer_ms(PIECE) / PIECE / time.usual(bool(prof["head_ctx_mib"]), 3)[0]  # in times of a word written
    out = []
    for more in READS.values():
        a_second = 0.0
        for chain in chains:
            write = 1000 / (capacity(chain, prof, line_slots(chain, prof)) * scale.PER_PROMISE)
            read = max(max((b - a) * d.unit_ms * reads, d.kb_ms * row_kb(tuple(prof["cuts"][b])) if b < prof["n_layer"] else 0) for d, a, b in chain)
            a_second += 1000 / (write + more * read)
        written = a_second * 86400 / (80 - len(idle)) / 1e6
        out.append((written * more, written))
    return out


if __name__ == "__main__":
    jobs = [(k, m) for m in PRICE for k in KINDS]
    print("| Model | Machine | Work | Read a day | Written a day | Sold | Electricity | |\n|---|---|---|---:|---:|---:|---:|---:|")
    with ProcessPoolExecutor(3) as pool:
        for (kind, model), days in zip(jobs, pool.map(one, jobs)):
            for work, (read, written) in zip(READS, days):
                sold, power = read * PRICE[model][0] + written * PRICE[model][1], WATTS[kind] * .024 * KWH
                print(f"| {model} | {kind} | {work} | {read:.2f} M | {written:.2f} M | ${sold:.2f} | ${power:.2f} | {sold / power:.0%} |")
