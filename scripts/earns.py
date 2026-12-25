"""What a machine that serves a giant writes in a day, next to its electricity and to today's prices (docs/GIANTS.md).

    uv run python scripts/earns.py    # 15 s

The lines are the planner's, in one region around Paris with every place taken, as in scripts/scale.py. Counts written tokens only: what a
question to read brings and costs is not simulated.
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import scale  # noqa: E402

KINDS = dict(scale.KINDS)
WATTS = {"512 GB workstation": 385, "96 GB graphics card": 700, "128 GB mini PC": 200}  # at most, computer included: makers' figures, 100 W for the PC of a card
KWH = 0.1864  # dollars, a home in the United States, October 2026: eia.gov/electricity/monthly, table 5.6.A
PRICE = {"kimi-k3.1-pro": 4.925, "deepseek-v4-pro": 1.507}  # dollars for a million tokens written, the lowest offer on openrouter.ai, 25 December 2026


def one(job: tuple[str, str]) -> tuple[int, float]:
    """Lines of 80 machines of one kind, and the tokens that one machine writes in a day, in millions."""
    kind, model = job
    scale.KINDS = {kind: KINDS[kind]}
    at, prof = scale.population(10_000), scale.profile(model)
    group, relay = scale.around(at, scale.share_out(at), "Paris")
    r = scale.planned(scale.members(at, group[:80], relay, prof), model)
    return r["lines"], r["passes_s"] * scale.PER_PROMISE * 86400 / (80 - r["idle"]) / 1e6


if __name__ == "__main__":
    jobs = [(k, m) for m in PRICE for k in KINDS]
    print("| Model | Machine | Written a day | Sold | Electricity |\n|---|---|---:|---:|---:|")
    with ProcessPoolExecutor(6) as pool:
        for (kind, model), (lines, millions) in zip(jobs, pool.map(one, jobs)):
            assert lines, f"no line of {kind} for {model}"
            print(f"| {model} | {kind} | {millions:.2f} million | ${millions * PRICE[model]:.2f} | ${WATTS[kind] * .024 * KWH:.2f} |")
