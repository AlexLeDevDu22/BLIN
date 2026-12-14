"""Numerical gap between chips: the same shard, on the same input, on several devices.

    uv run python scripts/chip_gap.py dump in.npz                         # Mac: hidden states entering layer 8
    python scripts/chip_gap.py run in.npz out-pi.npz [--gpu-layers 0]     # any device: layers [8, 16)
    uv run python scripts/chip_gap.py compare in.npz out-a.npz out-b.npz  # Mac: hidden gap + effect on the output
"""

import argparse
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.engines import LlamaCppShard, gguf_path  # noqa: E402

MODEL, CUT_IN, CUT_OUT = "qwen3.5-0.8b", 8, 16


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["dump", "run", "compare"])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--gpu-layers", type=int, default=99)
    args = ap.parse_args()
    g = gguf_path(MODEL)

    if args.mode == "dump":
        from transformers import AutoTokenizer

        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
        from test_reference import TEXT

        ids = np.array(AutoTokenizer.from_pretrained("Qwen/Qwen3.5-0.8B")(TEXT)["input_ids"], np.int32)
        h = LlamaCppShard(g, 0, CUT_IN).forward(0, 0, ids, "h")
        np.savez(args.files[0], h=h)
    elif args.mode == "run":
        h = np.load(args.files[0])["h"]
        shard = LlamaCppShard(g, CUT_IN, CUT_OUT, gpu_layers=args.gpu_layers)
        np.savez(args.files[1], h=shard.forward(0, 0, h, "h"))
    else:
        from test_reference import compare

        outs = {Path(f).stem: np.load(f)["h"] for f in args.files[1:]}
        names = list(outs)
        tail = LlamaCppShard(g, CUT_OUT, -1)  # same tail for everyone: isolates the middle shard's chip
        logits = {}
        for n in names:
            logits[n] = tail.forward(0, 0, outs[n], "a")
            tail.reset(0)
        ref = names[0]
        for n in names[1:]:
            d = outs[n] - outs[ref]
            rel = float(np.linalg.norm(d) / np.linalg.norm(outs[ref]))
            agree, kl = compare(logits[ref], logits[n])
            print(f"{n} vs {ref}: hidden max |Δ| {np.abs(d).max():.3g}, relative L2 {rel:.2e}; "
                  f"output top-1 agreement {agree:.1%}, KL {kl:.2e}")


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
    main()
