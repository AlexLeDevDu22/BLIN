"""The models that a mission may run, from the smallest to the largest, and which of them these machines can hold together.

    PYTHONPATH=. python -m mission.ladder write           asks the engine what each file costs (mission/ladder.json): it only reads their first megabytes
    PYTHONPATH=. python -m mission.ladder try NAME QUANT  loads real layers of one of them: the first, one in the middle, the last, and computes with them
    PYTHONPATH=. python -m mission.ladder exact NAME QUANT  the whole model, then the same cut in four: the same scores, to the last bit?
"""

import json
import math
import statistics
import sys
import time
from functools import lru_cache
from pathlib import Path

from blin.planner import CTX_PER_SEQ, Device, gather
from blin.timing import Timing
from blin.wire import Part

FILE = Path(__file__).with_name("ladder.json")
SLOTS = 8


def split(repo: str, name: str, quant: str, pieces: int) -> str:
    folder = f"{quant}/" if pieces > 1 else ""
    return f"{repo}/{folder}{name}-{quant}" + (f"-00001-of-{pieces:05}" if pieces > 1 else "") + ".gguf"


# (name, billions of numbers, who made it, [(quant, file), the best first])
MODELS = [
    ("Qwen3.5 0.8B", 0.8, "Alibaba", [("Q8_0", "ggml-org/Qwen3.5-0.8B-GGUF/Qwen3.5-0.8B-Q8_0.gguf")]),
    ("Qwen3.5 9B", 9, "Alibaba", [(q, split("unsloth/Qwen3.5-9B-GGUF", "Qwen3.5-9B", q, 1)) for q in ("Q8_0", "Q4_K_M", "UD-Q2_K_XL")]),
    ("Qwen3.5 35B", 35, "Alibaba", [(q, split("unsloth/Qwen3.5-35B-A3B-GGUF", "Qwen3.5-35B-A3B", q, 1)) for q in ("Q8_0", "Q4_K_M", "UD-Q2_K_XL")]),
    ("Qwen3.5 122B", 122, "Alibaba", [(q, split("unsloth/Qwen3.5-122B-A10B-GGUF", "Qwen3.5-122B-A10B", q, n)) for q, n in (("Q8_0", 4), ("Q4_K_M", 3), ("Q3_K_M", 3), ("UD-Q2_K_XL", 1))]),
    ("DeepSeek V4 Flash", 291, "DeepSeek", [(q, split("unsloth/DeepSeek-V4-Flash-GGUF", "DeepSeek-V4-Flash", q, n)) for q, n in (("UD-Q4_K_XL", 5), ("UD-Q3_K_M", 4), ("UD-Q2_K_XL", 3))]),
    ("Qwen3.5 397B", 397, "Alibaba", [(q, split("unsloth/Qwen3.5-397B-A17B-GGUF", "Qwen3.5-397B-A17B", q, n)) for q, n in (("Q4_K_M", 6), ("Q3_K_M", 5), ("UD-IQ2_XXS", 4))]),
    ("GLM 5.3", 753, "Zhipu", [(q, split("unsloth/GLM-5.3-GGUF", "GLM-5.3", q, n)) for q, n in (("UD-Q4_K_XL", 11), ("UD-Q3_K_XL", 9), ("UD-Q2_K_XL", 7))]),
    ("DeepSeek V4 Pro", 1599, "DeepSeek", [(q, f"6block/DeepSeek-V4-Pro-0813-GGUF/DeepSeek-V4-Pro-0813-{q}-00001-of-{n:05}.gguf") for q, n in (("Q3_K_M", 18), ("Q2_K", 14))]),
    ("Kimi K3.1 Pro", 2780, "Moonshot", [("Q2_K", "DevQuasar/moonshotai.Kimi-K3.1-Pro-GGUF/Q2_K/moonshotai.Kimi-K3.1-Pro-Q2_K-00001-of-00033.gguf")]),
]


@lru_cache
def ladder() -> list[dict]:
    """The models, each with its files, the best first: {"name", "params_b", "maker", "files": [{"model", "quant", "gb", "prof"}]}."""
    known = json.loads(FILE.read_text())
    for m in known:
        for f in m["files"]:
            f["prof"]["cuts"] = [c and [Part(*x) for x in c] for c in f["prof"]["cuts"]]
    return known


def device(m: dict) -> Device:
    """A machine as the planner sees it, before it holds anything: only its memory counts here. m: {"id", "mib"}."""
    _, *rest = Timing("moe").usual(True, 3)
    return Device(m["id"], m["mib"], 20.0, 1.0, *rest, port=True, at=(0.1, 0.0, 0.0))


def lines(f: dict, machines: list[dict]) -> int:
    """How many whole copies of this model these machines hold, at least: the planner starts from such groups, then looks for better ones, which is too
    long for a question asked at every new machine."""
    if sum(m["mib"] - f["prof"]["overhead_mib"] for m in machines) < sum(f["prof"]["layer_mib"]):
        return 0
    some = sorted(map(device, machines), key=lambda d: d.mem_mib)
    return max(len(gather(order, f["prof"], SLOTS)[0]) for order in (some, some[::-1]))


def best(model: dict, machines: list[dict], copies: int = 1, disk: float = math.inf) -> tuple[dict, int] | None:
    """The best file of a model that fits this many times, and how many copies. One that leaves a machine free comes first: somebody may switch one off.
    disk: GB free on the validator, which has the whole file."""
    if not machines:
        return None
    fewer = sorted(machines, key=lambda m: m["mib"])[:-1]
    for some in (fewer, machines):
        for f in model["files"]:
            if f["gb"] <= disk and lines(f, some) >= copies:
                return f, lines(f, machines)
    return None


def missing(machines: list[dict], most: int = 60) -> tuple[dict, int] | None:
    """The next model that they would hold with more machines like these, and how many more."""
    like, some = statistics.median(m["mib"] for m in machines), list(machines)
    beyond = [m for m in ladder() if not best(m, machines)]
    for n in range(1, most + 1):
        some.append({"id": f"more{n}", "mib": like})
        if there := [m for m in beyond if lines(m["files"][-1], some)]:
            return there[-1], n
    return None


def stage(m: dict, f: dict, n: int, gb_s: float, alone_gb_s: float) -> dict:
    """A model to run, in n copies. gb_s: what the machines download together. alone_gb_s: what the validator downloads, which takes the whole file before
    the others begin."""
    return {"name": m["name"], "params_b": m["params_b"], "maker": m["maker"], "model": f["model"], "quant": f["quant"], "gb": f["gb"], "lines": n,
            "minutes": round(f["gb"] * (n / max(gb_s, 1e-3) + 1 / alone_gb_s) / 60 + 8)}


def menu(machines: list[dict], gb_s: float = math.inf, alone_gb_s: float = math.inf, disk: float = math.inf) -> list[dict]:
    """Every model, and what these machines can do with it, from what each of them gives: a stage with "why", empty if it fits, else what is missing."""
    made = []
    for m in ladder():
        f, n = m["files"][-1], 0
        if b := best(m, machines, disk=disk):
            (f, n), why = b, ""
        elif best(m, machines):
            why = f"one of them needs {f['gb'] + 4:.0f} GB of free disk"
        else:
            each = statistics.median(x["mib"] for x in machines) if machines else 0
            many = [{"id": f"x{i}", "mib": each} for i in range(200)]
            missing_mib = sum(f["prof"]["layer_mib"]) - sum(x["mib"] - f["prof"]["overhead_mib"] for x in machines)
            why = f"{max(missing_mib, 1024) / 1024:.0f} GB of memory more" if lines(f, many) else "each needs more memory"
        made.append(stage(m, f, n, gb_s, alone_gb_s) | {"why": why})
    return made


def choose(machines: list[dict], gb_s: float, hours: float, only: str | None = None, disk: float = math.inf, alone_gb_s: float = math.inf) -> list[dict]:
    """What this mission runs: the small model first, then the largest that they hold twice, then the largest of all."""
    twice, top = ([(m, *b) for m in ladder()[1:] if only in (None, m["name"]) and (b := best(m, machines, copies, disk))][-1:] for copies in (2, 1))
    some = [stage(*x, gb_s, alone_gb_s) for x in twice + [x for x in top if not twice or x[0] is not twice[0][0]]]
    while len(some) > 1 and sum(s["minutes"] for s in some) > hours * 60:
        some.pop(0)
    first = ladder()[0]
    return [stage(first, first["files"][0], 1, gb_s, alone_gb_s), *some]


def write() -> bool:
    from blin.engines import model_profile
    from blin.weights import files, pinned
    out, good = [], True
    for name, params, maker, some in MODELS:
        made = []
        for quant, path in some:
            try:
                model, kind = pinned(path, quant)
                prof = model_profile(model, kind, CTX_PER_SEQ * SLOTS, SLOTS)
                gb = sum(f.size for f in files(model, kind)[0]) / 1e9
                made.append({"model": model, "quant": kind, "gb": round(gb, 1), "prof": {k: round(v, 2) if isinstance(v, float) else [round(x, 2) for x in v]
                             if k.endswith("_mib") and isinstance(v, list) else v for k, v in prof.items()}})
                print(f"{name:20} {quant:12} {gb:7.1f} GB  {prof['n_layer']:3} layers of {statistics.median(prof['layer_mib']):6.0f} MiB  head {prof['head_mib']:6.0f}  "
                      f"overhead {prof['overhead_mib']:5.0f}  cuts {sum(bool(c) for c in prof['cuts'])}", flush=True)
            except Exception as e:
                print(f"{name:20} {quant:12} cannot be used: {type(e).__name__} {e}", flush=True)
                good = False
        if made:
            out.append({"name": name, "params_b": params, "maker": maker, "files": made})
    FILE.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    return good


def attempt(name: str, quant: str) -> bool:
    """Real layers of a real file, on this computer."""
    import numpy as np

    from blin.engines import LlamaCppShard, gguf_path
    model = next(m for m in ladder() if m["name"] == name)
    f = next(f for f in model["files"] if f["quant"] == quant)
    p, good = f["prof"], True
    ends = [l for l in range(1, p["n_layer"]) if p["cuts"][l]] + [p["n_layer"]]
    middle = max(i for i in range(len(ends) - 1) if ends[i] <= p["n_layer"] * 2 // 3)
    for l0, l1 in ((0, ends[0]), (ends[middle], ends[middle + 1]), (ends[-2], ends[-1])):
        try:
            t0 = time.time()
            path = gguf_path(f["model"], f["quant"], (l0, l1))
            t1 = time.time()
            e = LlamaCppShard(path, l0, l1, n_ctx=CTX_PER_SEQ * 2, gpu_layers=0, n_seq=2, draft_vocab=32768)
            x = np.arange(100, 164, dtype=np.int32) if e.first else np.random.default_rng(0).normal(0, 0.1, (64, e.w_in)).astype(np.float32)
            y = e.forward(0, 0, x, "k" if e.last else "h")
            t2 = time.perf_counter()
            for i in range(8):
                y = e.forward(0, 64 + i, x[:1], "k" if e.last else "h")
            ms = (time.perf_counter() - t2) * 1000 / 8
            fine = bool(np.isfinite(y).all()) and float(np.abs(y).max()) > 0
            print(f"{'ok   ' if fine else 'WRONG'} {name} {quant} layers [{l0},{l1}): downloaded in {t1 - t0:.0f} s, {ms:.1f} ms for a word", flush=True)
            e.close()
            good &= fine
        except Exception as e:
            print(f"FAILED {name} {quant} layers [{l0},{l1}): {type(e).__name__} {e}", flush=True)
            good = False
    return good


def exact(name: str, quant: str, parts: int = 4) -> bool:
    """A whole model with its real weights, then the same cut in parts that are loaded one after the other: do they give the same scores, to the last bit?"""
    import numpy as np

    from blin.engines import LlamaCppShard, gguf_path
    from blin.words import words
    model = next(m for m in ladder() if m["name"] == name)
    f = next(f for f in model["files"] if f["quant"] == quant)
    path, tok, n = gguf_path(f["model"], quant), words(f["model"], quant), f["prof"]["n_layer"]
    cuts = [min((c for c in range(1, n) if f["prof"]["cuts"][c]), key=lambda c: abs(c - n * i / parts)) for i in range(1, parts)]
    ends, passes, scores, states = [0, *cuts, n], [np.array(tok.encode("The capital of Australia is"), dtype=np.int32)], [], []

    def load(a: int, b: int) -> LlamaCppShard:
        return LlamaCppShard(path, a, b, n_ctx=512, gpu_layers=0, n_seq=1)

    def through(e: LlamaCppShard, xs: list, last: bool) -> list:
        at, ys = 0, []
        for x in xs:
            ys.append(e.forward(0, at, x, "a" if last else "h"))
            at += len(x)
        return ys
    e, at = load(0, n), 0
    for _ in range(24):  # the words that it writes, one by one
        scores.append(e.forward(0, at, passes[-1], "a"))
        at += len(passes[-1])
        passes.append(np.array([scores[-1][-1].argmax()], dtype=np.int32))
    e.close()
    states = passes[:-1]
    for a, b in zip(ends, ends[1:]):
        e = load(a, b)
        states = through(e, states, b == n)
        e.close()
    same = all(np.array_equal(x, y) for x, y in zip(scores, states))
    print(f"{'ok   ' if same else 'WRONG'} {name} {quant}, {f['gb']} GB of real weights: whole, and cut before the layers {cuts}: "
          f"{'the same scores to the last bit' if same else 'other scores'} for {len(scores)} passes. It writes: "
          f"{tok.decode([int(x[0]) for x in passes[1:]])!r}", flush=True)
    return same


if __name__ == "__main__":
    if sys.argv[1:2] == ["write"]:
        sys.exit(not write())
    elif sys.argv[1:2] == ["try"]:
        sys.exit(not attempt(*sys.argv[2:4]))
    elif sys.argv[1:2] == ["exact"]:
        sys.exit(not exact(*sys.argv[2:4]))
    else:
        sys.exit(__doc__)
