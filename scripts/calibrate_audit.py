"""How often does an audit doubt an honest device, and miss one that runs lighter weights? On the questions that the validator
itself asks, with the auditor's own code: the limits of blin/audit.py come from here.

    uv run python scripts/calibrate_audit.py [--questions 100] [--weights Q6_K=FILE Q5_K_M=FILE]

Without --weights, the lighter ones are made here, as tests/test_audit.py does.
"""

import argparse
import random
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

import numpy as np
from transformers import AutoTokenizer

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from test_audit import GPU, MODEL, lighter

from blin.audit import LIGHT_SHARED, LIGHT_SPREAD, Auditor
from blin.engines import MODELS, TOP_K, LlamaCppShard, gguf_path
from blin.validator import PROMPTS, VALIDATION_TOKENS
from blin.wire import from_bytes, to_bytes

CUTS = (0, 1), (0, 8), (0, 16), (0, 23), (1, 3), (1, 23), (4, 20), (8, 9), (8, 16), (22, 23), (23, 24), (20, 24), (16, 24), (8, 24), (0, 24)
STEP = 3  # tokens of a pass, about what speculation makes


def wire(h: np.ndarray) -> np.ndarray:
    return from_bytes(to_bytes(h, "int8"), "int8", h.shape).astype(np.float32)


def best(y: np.ndarray) -> np.ndarray:
    """What a last shard sends for each word: the 20 likeliest and their scores."""
    ids = np.argpartition(-y, TOP_K, axis=1)[:, :TOP_K]
    ids = np.take_along_axis(ids, np.argsort(-np.take_along_axis(y, ids, 1), axis=1), 1)
    return np.concatenate([ids, np.take_along_axis(y, ids, 1)], 1).astype(np.float32)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--questions", type=int, default=100)
    ap.add_argument("--weights", nargs="*", default=[], metavar="NAME=FILE")
    a = ap.parse_args()
    right, rng, tmp = gguf_path(MODEL, "Q8_0"), random.Random(1), tempfile.TemporaryDirectory()
    devices = {"honest, GPU": (right, GPU), "honest, CPU": (right, 0)}
    devices |= {n: (f, GPU) for n, f in (w.split("=") for w in a.weights)} or {f"{b} bits": (lighter(b, tmp.name), GPU) for b in (6, 5, 4)}

    # the texts, and what goes in at each cut
    tok, whole, draw = AutoTokenizer.from_pretrained(MODELS[MODEL]["hf"]), LlamaCppShard(right, 0, -1, gpu_layers=GPU), np.random.default_rng(1)
    texts = []
    for _ in range(a.questions):
        tasks, topics = PROMPTS[rng.choices(["en", "fr", "es"], weights=[6, 1, 1])[0]]
        chat = [{"role": "user", "content": rng.choice(tasks).format(rng.choice(topics))}]
        ids = tok(tok.apply_chat_template(chat, tokenize=False, add_generation_prompt=True, enable_thinking=False))["input_ids"]
        start, x = len(ids), ids
        whole.reset(0)
        while len(ids) < start + VALIDATION_TOKENS:
            y = whole.forward(0, len(ids) - len(x), np.array(x, np.int32), "k")
            p = np.exp((y[TOP_K:2 * TOP_K] - y[TOP_K]) / 0.8)
            x = [int(y[draw.choice(TOP_K, p=p / p.sum())])]
            if x[0] == tok.eos_token_id:
                break
            ids = ids + x
        texts.append((start, {0: np.array(ids, np.int32)}))
    for _, held in texts:
        l = 0
        for c in sorted({c for cut in CUTS for c in cut} - {0, 24}):
            whole.select(l, c)
            held[c], l = wire(whole.forward(0, 0, held[l], "h")), c
        whole.select(0, 24)
    whole.close()
    print(f"{len(texts)} questions, {sum(len(h[0]) for _, h in texts)} tokens\n", flush=True)

    auditor = Auditor(right, threads=4)
    print("| Device | Layers | Passes | In doubt | Caught | What gives it away, 1 % / half / 99 % of the audits | Limit |\n|---|---|---:|---:|---:|---|---:|")
    for name, (path, gpu) in devices.items():
        t0, shard, total = time.time(), LlamaCppShard(path, 0, -1, gpu_layers=gpu, threads=4), Counter()
        for l0, l1 in CUTS:
            shard.select(l0, l1)
            verdicts, found = Counter(), []
            for start, held in texts:
                shard.reset(0)
                x, calls = held[l0], []
                for at, end in [(0, start)] + [(i, min(i + STEP, len(x))) for i in range(start, len(x), STEP)]:
                    if l1 < 24:
                        calls.append((at, x[at:end], "h", wire(shard.forward(0, at, x[at:end], "h")), 0))
                    else:  # the scores of the first word come with the prompt
                        rows = best(shard.forward(0, at, x[at:end], "a")[-1 if at == 0 else 0:])
                        calls += [(0, x[:end], "k", rows[0], 0)] if at == 0 else [(at + i, x[at + i:at + i + 1], "k", y, 0) for i, y in enumerate(rows)]
                ok, _, seen = auditor.replay(l0, l1, calls)
                verdicts["pass" if ok else "doubt" if seen.get("light") else "caught"] += 1
                found.append(seen.get("spread" if l1 == 24 else "shared", np.inf))
            total += verdicts
            low, half, high = np.quantile(found, (0.01, 0.5, 0.99), method="nearest")
            show = (lambda v: f"{v:.3f}") if l1 == 24 else (lambda v: f"{v:.2%}")
            print(f"| {name} | [{l0}, {l1}) | {verdicts['pass']} | {verdicts['doubt']} | {verdicts['caught']} | {show(low)} / {show(half)} / {show(high)} | "
                  f"{show(LIGHT_SPREAD(l1 - l0) if l1 == 24 else LIGHT_SHARED(l1 - l0))} |", flush=True)
        shard.close()
        n = sum(total.values())
        print(f"| **{name}** | all | {total['pass'] / n:.1%} | {total['doubt'] / n:.1%} | {total['caught'] / n:.1%} | {time.time() - t0:.0f} s | |", flush=True)
    auditor.close()


if __name__ == "__main__":
    main()
