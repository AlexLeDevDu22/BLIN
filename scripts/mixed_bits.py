"""Optimization D2: 4-bit weights on some layers and 8 bits on the others, each device holding what it computes best.
What the answers lose, against the full-precision model (docs/MEASURES.md §2).

    uv run python scripts/mixed_bits.py
"""
import sys
from itertools import groupby
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent.parent / "tests")]
from blin.engines import MODELS, LlamaCppShard, gguf_path  # noqa: E402
from test_reference import MODEL, TEXT, compare  # noqa: E402

ids = np.array(AutoTokenizer.from_pretrained(MODELS[MODEL]["hf"])(TEXT)["input_ids"], np.int32)
with torch.no_grad():
    ref = AutoModelForCausalLM.from_pretrained(MODELS[MODEL]["hf"], dtype=torch.float32).eval()(torch.tensor(ids)[None]).logits[0].numpy()
N = 24


def show(name: str, four) -> float:
    """The network with 4-bit weights on the layers `four`."""
    x, at = ids, 0
    for bits, layers in groupby(range(N), lambda i: i in four):
        end = at + len(list(layers))
        sh = LlamaCppShard(gguf_path(MODEL, "Q4_0" if bits else "Q8_0"), at, end)
        x = sh.forward(0, 0, x, "a" if end == N else "h")
        sh.close()
        at = end
    same, kl = compare(ref, x)
    print(f"4 bits on {name:26s} same next token {same:.1%}  KL {kl:.2e}", flush=True)
    return kl


show("no layer", ())
show("every layer", range(N))
show("[4,20)", range(4, 20))
show("[8,16)", range(8, 16))
least = np.argsort([show(f"layer {i} only", (i,)) for i in range(N)])
for n in (6, 12, 18):
    show(f"the {n} least sensitive", set(least[:n].tolist()))
