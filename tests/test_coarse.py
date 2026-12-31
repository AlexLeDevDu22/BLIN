"""Audits of a model whose right weights have 4 bits, as those of the giants: chips differ more there, and lighter weights a lot more.

    uv run python tests/test_coarse.py
"""

import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
from gguf import GGUFReader
from test_audit import GPU, MODEL

from blin.audit import COARSE, Auditor
from blin.engines import TOP_K, LlamaCppShard, gguf_path
from blin.words import words

HONEST = gguf_path(MODEL, "Q4_0")


def three_bits(into: str) -> str:
    """The 4-bit weights with one number out of two."""
    path = str(Path(into) / "3-bit.gguf")
    shutil.copyfile(HONEST, path)
    for t in GGUFReader(path, "r+").tensors:
        if t.tensor_type.name == "Q4_0" and t.name.startswith("blk."):
            q = t.data.reshape(-1, 18)[:, 2:]  # two numbers in a byte, after their scale
            q[:] = q & 0xEE
    return path


def main():
    tok = words(MODEL, "Q4_0")
    ids = np.array(tok.encode(tok.chat([{"role": "user", "content": "Tell me about the sea."}])), np.int32)
    auditor, tmp, wrong = Auditor(HONEST), tempfile.TemporaryDirectory(), 0
    assert auditor.loose == COARSE and Auditor(gguf_path(MODEL, "Q8_0")).loose == 1

    def judge(what, should, l0, calls):
        nonlocal wrong
        ok, why, seen = auditor.replay(l0, l0 + 1, calls)
        got = "pass" if ok else "doubt" if seen.get("light") else "caught"
        wrong += got not in should.split(" or ")
        print(f"{'ok  ' if got in should.split(' or ') else 'FAIL'} {what}: {got} ({why})", flush=True)

    whole, light = (LlamaCppShard(f, 0, -1, gpu_layers=GPU, threads=4) for f in (HONEST, three_bits(tmp.name)))
    whole.reset(0)
    for _ in range(48):  # the text: what the model answers
        y = whole.forward(0, len(ids) - 1 if _ else 0, ids[-1:] if _ else ids, "k")
        ids = np.append(ids, np.int32(y[0]))
    for l in 0, 8, 23:
        x = ids
        if l:
            whole.select(0, l)
            x = whole.forward(0, 0, ids, "h")
        for engine, who, should in (whole, "honest", "pass"), (light, "3-bit weights", "doubt or caught"):
            engine.select(l, l + 1)
            engine.reset(0)
            if l < 23:
                log = [(0, x, "h", engine.forward(0, 0, x, "h"), 0)]
            else:
                engine.forward(0, 0, x[:-40], "k")
                log = [(i, x[i:i + 1], "k", engine.forward(0, i, x[i:i + 1], "k"), 0) for i in range(len(x) - 40, len(x))]
                log[0] = (0, x[:len(x) - 39], *log[0][2:])
            judge(f"layer {l}, {who}", should, l, log)
            if engine is whole:
                honest = log
    # one word alone whose scores are off, the right one still first: an NVIDIA card did it. Two are a failure, and so is a wrong word
    for what, which, first, should in ("one word alone off", [20], 1, "doubt"), ("two words off", [20, 21], 1, "caught"), ("a wrong word first", [20], 0, "caught"):
        off = [(p, x, out, y.copy(), check) for p, x, out, y, check in honest]
        for i in which:
            y = off[i][3]
            if first:
                y[TOP_K + 1:2 * TOP_K] -= 7
            else:
                y[0] = y[TOP_K - 1]
        judge(what, should, 23, off)
    for engine in whole, light, auditor:
        engine.close()
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
