"""What a pass proposes: copies of the text itself, and as many drafts as the line makes worth their time. No engine.

    uv run python tests/test_drafts.py      exit code 0 = pass
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.engines import MAX_DRAFT  # noqa: E402
from blin.router import Copy, Router, Worker  # noqa: E402
from blin.timing import Timing  # noqa: E402
from blin.wire import vector  # noqa: E402
from blin.worker import rounds  # noqa: E402


def shard(l0, l1, n=24):
    return {"l0": l0, "l1": l1, "n_layer": n, "n_embd": 1024, "in": vector(l0, n, 1024), "out": vector(l1, n, 1024), "first": l0 == 0, "last": l1 == n, "ms_per_token": 1.0}


def line(rtt_ms: float, unit_ms: float, gpu=True) -> list[Worker]:
    ws = [Worker(None, {"name": f"d{i}", "gpu": gpu}) for i in range(2)]
    for w, (a, b) in zip(ws, ((0, 12), (12, 24))):
        w.unit_ms, w.base_ms = unit_ms, rtt_ms
        w.set_shard(shard(a, b))
    return ws


def main():
    text = Copy()
    text.add([1, 2, 3, 4, 5, 6, 7, 9, 1, 2, 3])
    assert text.after([], 4) == (3, [4, 5, 6, 7])
    assert text.after([4], 2) == (4, [5, 6]), "a copy goes on after the drafts"
    assert text.after([8], 4) == (0, []), "nothing was ever written after these words"
    text.add([4, 5, 8, 9, 1, 2, 3])
    assert text.after([], 2) == (4, [4, 5]), "the longest match, then the latest"
    loop = Copy()
    loop.add([7, 7, 7, 7])
    assert loop.after([], 5) == (3, [7] * 5), "a text that repeats itself goes on"

    r = Router("qwen3.5-0.8b")
    sure, unsure, none = [0.95] * 8, [0.5] * 8, Copy()
    n = lambda chain, p: len(r.choose_drafts(r.pass_cost(chain)[0], none, list(range(8)), p, MAX_DRAFT)[0])
    near, far, slow = line(1, 1.0), line(300, 1.0), line(1, 20.0, gpu=False)
    assert n(far, unsure) > n(near, unsure), "the longer the trip, the more it carries"
    assert n(near, sure) > n(near, unsure) and n(far, sure) == 8
    assert n(slow, sure) in (3, 7), "a CPU computes tokens by groups of four"
    ms, _, whole = r.pass_cost(far)
    assert (np.diff(ms) > 0).all() and ms[0] > 600
    assert whole[0, 0] == ms[0] and (np.diff(whole) > 0).all(), "a lone user waits for each round of drafts"
    for w in far:
        w.seqs = {0, 1, 2, 3, 4}
    assert (r.pass_cost(far)[0] >= ms).all(), "a request also waits for the others of its line"

    # a full line drafts if the words this brings are worth the time they take from the others
    gpu, moe = Timing("gpu"), Timing("moe")
    assert gpu.usual(True, 3) == gpu.typical(3, 3, 3) and gpu.usual(False, 3) == gpu.typical(1, 0, 3)
    assert moe.usual(True, 3) == moe.typical(1, 0, 3), "in a mixture of experts, three words cost more than the two they bring"

    # the jobs of a pass draft together. What each one got: the chance of every draft it was given
    got = lambda *p: np.float32([0, len(p), *[v for q in p for v in (7, q)]])
    job = lambda **k: {"check": 0, "draft": 8, "min_p": 0.2, **k}
    assert rounds([job()], [got(0.9, 0.8)]) == [3], "one more than it gave was computed, and not likely enough"
    assert rounds([job(draft=2)], [got(0.9, 0.8)]) == [2] and rounds([job(draft=0), job(check=-1)], [got(), got()]) == []
    assert rounds([job(step=0.6)], [got(0.9, 0.8)]) == [2], "0.72 - 0.2 is not worth a third round"
    assert rounds([job(step=0.6)] * 2, [got(0.9, 0.8)] * 2) == [3, 3], "it is worth it for two"
    assert rounds([job(step=0.1)] * 5, [got()] * 4 + [got(0.9, 0.8)]) == [1] * 5, "one that goes on makes four others wait"
    assert rounds([job(), job()], [got(), got(0.9, 0.8, 0.9)]) == [1, 4], "each one stops by itself before the group does"

    w = near[0]
    for _ in range(60):
        w.record(5 + w.compute_ms(4) * 2, w.compute_ms(4) * 2, 4)
    assert w.unit_ms > 1.5 and abs(w.base_ms - 5) < 0.1, "a device slower than said is found out, its network apart"
    print("ok")


if __name__ == "__main__":
    main()
