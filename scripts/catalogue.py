"""The models that BLIN serves (blin/weights.py, MODELS), read in the files that are published today: our engine opens the header of each one, as a
validator does when a model wakes up, and says where it can be cut and what memory a line takes. Nothing else is downloaded: about 80 MB each.

    uv run python scripts/catalogue.py            # one minute; fails if a figure of MODELS is not that of its file
"""
import os
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def look(name: str) -> tuple:
    from blin.engines import model_profile
    from blin.planner import CTX_PER_SEQ, SLOTS, shard_mib
    from blin.weights import pinned
    p = model_profile(*pinned(name, ""), CTX_PER_SEQ * SLOTS, SLOTS)
    ends = [0, *(i for i in range(1, p["n_layer"]) if p["cuts"][i]), p["n_layer"]]
    mib = lambda a, b: round(shard_mib(p, a, b, SLOTS) + p["overhead_mib"])
    return p["n_layer"], len(ends) - 2, mib(0, p["n_layer"]), max(mib(a, b) for a, b in zip(ends, ends[1:]))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as home:
        os.environ["BLIN_MODELS"] = home
        from blin.relays import ROOM
        from blin.weights import MODELS, title
        page = (Path(__file__).resolve().parent.parent / "docs/MODELS.md").read_text()
        t0, names, wrong = time.time(), [n for n, m in MODELS.items() if "mib" in m], []
        print(f"{'':22}{'layers':>7}{'cuts':>6}{'a line, GiB':>13}{'a machine, at least':>21}{'wakes up with':>15}")
        with ProcessPoolExecutor(4) as pool:
            for name, (layers, cuts, whole, least) in zip(names, pool.map(look, names)):
                print(f"{title(name):22.22}{layers:7}{cuts:6}{whole / 1024:13,.0f}{least / 1024:17,.1f} GiB{ROOM * whole / 1024:11,.0f} GiB", flush=True)
                wrong += [name] * (f"| {whole / 1024:,.0f} GiB | {ROOM * whole / 1024:,.0f} GiB | {least / 1024:.1f} GiB |" not in page)
                wrong += [name] * (abs(whole / MODELS[name]["mib"][0] - 1) > .01 or abs(least / MODELS[name]["mib"][1] - 1) > .01)
        print(f"{time.time() - t0:.0f} s")
        assert not wrong, f"not as in blin/weights.py or docs/MODELS.md: {wrong}"
