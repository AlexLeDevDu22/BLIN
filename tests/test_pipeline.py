"""Gate for pipelined lines: a shard serving several sequences at once computes, for each of them,
exactly what a shard serving that sequence alone computes, and forgetting one sequence leaves the
others untouched. If this fails, run the validator with --slots 1 (one request per line).

    uv run python tests/test_pipeline.py [--gpu-layers 99]     exit code 0 = pass
"""
import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.engines import MODELS, TOP_K, LlamaCppShard, gguf_path  # noqa: E402

MODEL, SLOTS, CTX, CUT, STEPS, MORE = "qwen3.5-0.8b", 6, 1024, 10, 16, 4
PROMPTS = {0: "The three largest cities of Japan are", 3: "Écris une phrase sur la Bretagne :",
           5: "def fibonacci(n):\n    "}
failures = []


def check(ok, what):
    print(("  PASS  " if ok else "  FAIL  ") + what)
    if not ok:
        failures.append(what)


class Stream:
    """Greedy decoding of one prompt, one token per step, on a chain of shards."""

    def __init__(self, ids):
        self.x, self.pos, self.out, self.hid = np.array(ids, np.int32), 0, [], []

    def step(self, chain, slot):
        x = self.x
        for i, sh in enumerate(chain):
            x = sh.forward(slot, self.pos, x, "k" if i == len(chain) - 1 else "h")
            if i == 0:
                self.hid.append(x[-1].copy())
        self.out.append(x.copy())
        self.pos += len(self.x)
        self.x = np.array([int(x[0])], np.int32)


def same(a, b, what):
    ids = all(np.array_equal(x[:TOP_K], y[:TOP_K]) for x, y in zip(a, b))
    lo = max(float(np.max(np.abs(x[TOP_K:2 * TOP_K] - y[TOP_K:2 * TOP_K]))) for x, y in zip(a, b))
    check(ids and lo < 1e-3, f"{what}: same top-{TOP_K} at every step, logits within {lo:.4f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gpu-layers", type=int, default=0, help="0 = CPU, as the Docker devices and the audits")
    a = ap.parse_args()
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(MODELS[MODEL]["hf"])
    ids = {s: tok.encode(p) for s, p in PROMPTS.items()}
    gguf = gguf_path(MODEL, "Q8_0")

    def chain(n_seq):
        return [LlamaCppShard(gguf, 0, CUT, n_ctx=CTX * n_seq, gpu_layers=a.gpu_layers, threads=2, n_seq=n_seq),
                LlamaCppShard(gguf, CUT, -1, n_ctx=CTX * n_seq, gpu_layers=a.gpu_layers, threads=2, n_seq=n_seq)]

    alone = {}
    for s in PROMPTS:  # each prompt alone, on fresh one-slot shards
        c, st = chain(1), Stream(ids[s])
        for _ in range(STEPS + MORE):
            st.step(c, 0)
        alone[s] = st
        for sh in c:
            sh.close()

    print(f"{len(PROMPTS)} sequences interleaved token by token on {SLOTS}-slot shards, against each one alone")
    multi, run = chain(SLOTS), {s: Stream(ids[s]) for s in PROMPTS}
    for _ in range(STEPS):
        for s in PROMPTS:
            run[s].step(multi, s)
    for s in PROMPTS:
        same(run[s].out, alone[s].out[:STEPS], f"slot {s}")
        err = max(float(np.linalg.norm(x - y) / (np.linalg.norm(y) or 1)) for x, y in zip(run[s].hid, alone[s].hid))
        check(err < 1e-4, f"slot {s}: hidden states within {err:.2e} of the sequence alone")

    print("forgetting slot 3 leaves slots 0 and 5 untouched, and slot 3 starts over cleanly")
    for sh in multi:
        sh.reset(3)
    run[3] = Stream(ids[3])
    for _ in range(MORE):
        for s in PROMPTS:
            run[s].step(multi, s)
    for s in (0, 5):
        same(run[s].out[STEPS:], alone[s].out[STEPS:], f"slot {s} after the reset")
    same(run[3].out, alone[3].out[:MORE], "slot 3 after the reset")
    for sh in multi:
        sh.close()
    print("\nALL PASSED" if not failures else f"\n{len(failures)} FAILED")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
