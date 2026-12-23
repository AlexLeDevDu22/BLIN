"""How long does this device take for a pass? Times the engine alone, for every shape of pass the network
sends it: 1 to 512 tokens, one or several sequences, logits for some of the tokens, drafts.

    uv run python scripts/calibrate.py --label gpu                 # a MacBook Air M5
    uv run python scripts/calibrate.py --label cpu --gpu-layers 0  # a Raspberry Pi 5
    LLAMA_MOE_RANDOM_ROUTING=1 uv run python scripts/calibrate.py --label moe --gguf .localnet/giants/deepseek-v4-flash.gguf \
        --layers 3 4 5 42 --vocab -1 --rounds 2                    # layers of a giant at their true size: holes for weights,
                                                                   # experts drawn at random (scripts/giants.py)

Writes blin/calibration/<label>.json: the simulated devices take these times (blin/timing.py).
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.engines import DRAFT_VOCAB, MODELS, LlamaCppShard, gguf_path  # noqa: E402
from blin.timing import CALIBRATIONS  # noqa: E402
from blin.worker import device_name  # noqa: E402

SIZES = (1, 2, 3, 4, 5, 6, 7, 8, 9, 13, 17, 32, 64, 128, 256, 512)
TOGETHER = [(b, n) for b in (2, 3, 4, 6, 8) for n in (1, 2, 3, 4, 5, 7, 9)]  # sequences in a pass, tokens of each
OUTPUTS = (1, 2, 3, 4, 5, 8, 9, 12, 16, 17)
DRAFTING = (1, 2, 3, 4, 6, 8)
START = 64  # tokens in memory before a pass is timed


class Shard:
    def __init__(self, gguf, l0, l1, a, draft_vocab=-1):
        self.sh = LlamaCppShard(gguf, l0, l1, n_ctx=8 * 1024, gpu_layers=a.gpu_layers, threads=a.threads, n_seq=8,
                                draft_vocab=draft_vocab)
        self.rng, self.pos, self.runs = np.random.default_rng(0), [0] * 8, a.runs

    def ms(self, n: int, b: int = 1, outputs: int = 1, draft: int = 0) -> float:
        """One pass of b sequences of n tokens, with the logits of their last `outputs` tokens, then `draft` drafts each."""
        sh = self.sh
        x = self.rng.normal(0, 1, (n, sh.w_in)).astype(np.float32)
        ids = self.rng.integers(0, 20000, n).astype(np.int32)
        out = {"out": "h"} if not sh.last else {"out": "k"} if outputs == 1 and not draft else {
            "out": "s", "ids": ids, "check": outputs - 1, "draft": draft}

        def once():
            for s in range(b):  # drafts are refused (random inputs), so a pass starts where the last one did
                if self.pos[s] + n > 900 or self.pos[s] == 0:
                    sh.reset(s)
                    sh.forward(s, 0, np.zeros((START, sh.w_in), np.float32), "h" if not sh.last else "k")
                    self.pos[s] = START
            t0 = time.perf_counter()
            for y in sh.run([{"seq": s, "pos": self.pos[s], "x": x, **out} for s in range(b)]):
                if isinstance(y, Exception):
                    raise y
            dt = time.perf_counter() - t0
            for s in range(b):
                self.pos[s] += n - (outputs - 1)
            return dt

        once()
        times, t_end = [], time.perf_counter() + 4
        while len(times) < self.runs and (len(times) < 3 or time.perf_counter() < t_end):
            times.append(once() * 1000)
        return round(float(np.median(times)), 3)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", required=True)
    ap.add_argument("--model", default="qwen3.5-0.8b", choices=list(MODELS))
    ap.add_argument("--quant", default="Q8_0")
    ap.add_argument("--gguf", help="the model file, if it is not in the Hugging Face cache")
    ap.add_argument("--gpu-layers", type=int, default=99)
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--runs", type=int, default=9)
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--vocab", type=int, default=DRAFT_VOCAB, help="-1: no draft head")
    ap.add_argument("--layers", type=int, nargs=4, default=[8, 12, 16, 20], metavar=("A", "B", "C", "D"),
                    help="times [A, B), [B, C) and both together, then the last ones from D on")
    ap.add_argument("--unit-ms", type=float, help="ms per layer for one token that a device's speed factor refers to "
                                                  "(default: this run's): an engine that gets faster must not move it")
    a = ap.parse_args()
    gguf = a.gguf or gguf_path(a.model, a.quant)
    res = {"label": a.label, "device": device_name(), "date": time.strftime("%Y-%m-%d"), "model": a.model, "quant": a.quant,
           "gpu": a.gpu_layers > 0, "threads": a.threads, "draft_vocab": a.vocab}

    single, together = [(n, 1) for n in SIZES], [(n, b) for b, n in TOGETHER]
    A, B, C, D = a.layers  # of Qwen3.5-0.8B, one layer out of four has attention
    shapes = {(A, B): single + together, (B, C): single + together, (A, C): single + together,
              (D, -1): [(17, 1, o) for o in OUTPUTS] + [(3, b, 3, g) for b in DRAFTING for g in (0, 4) if a.vocab >= 0 or not g]}
    ms = {}
    for i in range(a.rounds):  # whatever else the device does only adds time: the best round is the right one
        for layers, todo in shapes.items():
            shard = Shard(gguf, *layers, a, draft_vocab=a.vocab if layers[0] == D else -1)
            tail = shard.sh.l1 - shard.sh.l0
            for shape in todo:
                ms[layers, shape] = min(ms.get((layers, shape), 1e9), shard.ms(*shape))
            shard.sh.close()
        print(f"round {i + 1} of {a.rounds} done", flush=True)
    fixed = lambda shape: max(ms[(A, B), shape] + ms[(B, C), shape] - ms[(A, C), shape], 0.0)
    per_layer = lambda shape: round((ms[(A, C), shape] - fixed(shape)) / (C - A), 4)
    layer = res["layer_ms"] = {n: per_layer((n, 1)) for n in SIZES}
    base = res["base_ms"] = {n: round(fixed((n, 1)), 3) for n in SIZES}
    res["unit_ms"] = a.unit_ms or layer[1]
    res["batch_ms"] = {f"{b}x{n}": per_layer((n, b)) for b, n in TOGETHER}
    last = lambda *shape: ms[(D, -1), shape]
    res["head_ms"] = {o: round(last(17, 1, o) - tail * layer[17] - base[17], 3) for o in OUTPUTS}
    res["draft_ms"] = {b: round((last(3, b, 3, 4) - last(3, b, 3, 0)) / 4, 3) for b in DRAFTING} if a.vocab >= 0 else {
        b: round(res["batch_ms"].get(f"{b}x1", layer[1]) + min(v for o, v in res["head_ms"].items() if o >= b), 3) for b in DRAFTING}  # what it is made of: a layer and the head
    for n in SIZES:
        print(f"{n:4} tokens: {layer[n]:8.3f} ms per layer ({layer[n] / n:.3f} per token), {base[n]:.2f} ms per pass")
    print("one layer, several sequences at once:", res["batch_ms"], "\nhead for 1, 2... tokens:", res["head_ms"],
          "\na draft, for 1, 2... sequences:", res["draft_ms"])
    out = CALIBRATIONS / f"{a.label}.json"
    out.write_text(json.dumps(res, indent=1) + "\n")
    print(f"written to {out}")


if __name__ == "__main__":
    main()
