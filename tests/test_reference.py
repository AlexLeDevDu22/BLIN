"""Stage-1 reference test: a model cut into shards computes what the whole model computes.

1. Exact split   : for each engine, the logits of a chain of shards equal the logits of the whole
                   model (prompt + greedy steps), for aligned and unaligned cuts, down to 1-layer shards.
2. Wire precision: hidden states shipped as float16 stay far inside the float16 range, and (with the
                   reference) a float16 wire is as faithful to full precision as a float32 one.
                   Greedy equality is only reported: on CPU, llama.cpp re-quantizes activations to
                   8 bits, so any perturbation (float16 rounding, or simply another chip) can flip a
                   near-tie and fork a greedy generation without any loss of faithfulness.
3. Mixed engines : chains that mix MLX and llama.cpp agree with the full-precision reference
                   (transformers, float32) as well as either engine alone does.
Run: uv run python tests/test_reference.py [--gpu-layers 0] [--json out.json]. Exit code 0 = pass.
"""

import argparse
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.engines import MODELS, LlamaCppShard, MlxShard, gguf_path  # noqa: E402

MODEL = "qwen3.5-0.8b"
PROMPTS = [
    "The three largest cities of Japan are",
    "Écris une phrase sur la Bretagne :",
    "def fibonacci(n):\n    ",
]
TEXT = (
    "Bittensor is a decentralized network where machine learning models compete to provide useful "
    "work. Miners run models, validators score them, and the chain distributes rewards according to "
    "those scores. Each subnet defines its own task and its own incentive mechanism, and the best "
    "subnets attract more stake over time. Running a large language model usually needs one powerful "
    "GPU with a lot of memory, which few people own. Its layers, however, can be split across several "
    "smaller devices: each one holds a contiguous range of layers, receives the hidden state of the "
    "previous device, transforms it and passes it on. Only a few kilobytes travel per token, so the "
    "network carries little data, but every hop adds latency. A good scheduler therefore gives more "
    "layers to fast devices, fewer to slow ones, and keeps devices that are close to each other next "
    "to each other in the chain. Old laptops, single-board computers and even phones can then take "
    "part, each contributing the memory and compute it actually has.\n\n"
    "En pratique, la latence du réseau devient le facteur principal, devant la puissance de calcul. "
    "Un Raspberry Pi peut calculer quelques couches pendant qu'un ordinateur portable en calcule "
    "beaucoup plus, et le résultat final reste identique à celui du modèle complet.\n\n"
    "def split_layers(n_layers, speeds):\n"
    "    total = sum(speeds)\n"
    "    counts = [round(n_layers * s / total) for s in speeds]\n"
    "    counts[-1] += n_layers - sum(counts)\n"
    "    return counts\n"
)
STEPS = 24
failures = []


def check(ok: bool, what: str):
    print(("  PASS  " if ok else "  FAIL  ") + what)
    if not ok:
        failures.append(what)


def generate(shards, ids, steps=STEPS, seq=0, wire=None):
    """Prompt + greedy decoding through the chain; returns the tokens and the logits of each step."""
    x, pos, toks, logits = np.asarray(ids, np.int32), 0, [], []
    for _ in range(steps):
        n = len(x)
        for s in shards:
            x = s.forward(seq, pos, x, "l" if s.last else "h")
            if wire is not None and not s.last:
                x = x.astype(wire).astype(np.float32)
        logits.append(x)
        toks.append(int(x.argmax()))
        pos += n
        x = np.array([toks[-1]], np.int32)
    for s in shards:
        s.reset(seq)
    return toks, np.stack(logits)


def teacher_forced(shards, ids):
    """Logits of every position of a fixed text (no sampling)."""
    x = np.asarray(ids, np.int32)
    for s in shards:
        x = s.forward(0, 0, x, "a" if s.last else "h")
    for s in shards:
        s.reset(0)
    return x


def log_softmax(z):
    z = z - z.max(-1, keepdims=True)
    return z - np.log(np.exp(z).sum(-1, keepdims=True))


def compare(ref_logits, logits, chunk=64):
    """Top-1 agreement and mean KL(reference || candidate) over positions (chunked to bound memory)."""
    agree, kl = 0.0, 0.0
    for i in range(0, len(ref_logits), chunk):
        r, c = ref_logits[i:i + chunk].astype(np.float64), logits[i:i + chunk].astype(np.float64)
        lp, lq = log_softmax(r), log_softmax(c)
        agree += float((r.argmax(-1) == c.argmax(-1)).sum())
        kl += float((np.exp(lp) * (lp - lq)).sum(-1).sum())
    return agree / len(ref_logits), kl / len(ref_logits)


def cuts_to_ranges(cuts):
    return list(zip(cuts, cuts[1:]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gpu-layers", type=int, default=99, help="llama.cpp: 0 = CPU only")
    ap.add_argument("--json", help="write the measurements here")
    args = ap.parse_args()

    from transformers import AutoTokenizer

    tok = AutoTokenizer.from_pretrained(MODELS[MODEL]["hf"])
    prompts = [tok(p)["input_ids"] for p in PROMPTS]
    gguf = gguf_path(MODEL)
    log = open(Path(__file__).resolve().parent / "shards.log", "w")
    has_mlx = platform.system() == "Darwin" and platform.machine() == "arm64"
    results = {"host": platform.node(), "machine": platform.machine(), "gpu_layers": args.gpu_layers}

    def llama(a, b):
        return LlamaCppShard(gguf, a, b, gpu_layers=args.gpu_layers, log=log)

    def mlx(a, b):
        return MlxShard(MODELS[MODEL]["mlx"], a, b)

    engines = {"llama.cpp": llama} | ({"mlx": mlx} if has_mlx else {})
    cut_sets = [[0, 8, 16, 24], [0, 3, 4, 13, 24], [0, 1, 2, 3, 4, 5, 24]]

    print("1. Exact split: chain of shards vs whole model")
    for name, make in engines.items():
        full = make(0, -1)
        refs = [generate([full], ids) for ids in prompts]
        for cuts in cut_sets:
            shards = [make(a, b) for a, b in cuts_to_ranges(cuts)]
            worst, same = 0.0, True
            for ids, (rtoks, rlog) in zip(prompts, refs):
                toks, lg = generate(shards, ids)
                worst = max(worst, float(np.abs(lg - rlog).max()))
                same &= toks == rtoks
            results[f"split/{name}/{cuts}"] = {"max_abs_logit_diff": worst, "same_tokens": same}
            check(same and worst <= 1e-4, f"{name} cuts {cuts}: max |Δlogit| = {worst:.2g}, same tokens: {same}")
            for s in shards:
                s.close()
        full.close()

    print("2. Wire precision: float16 hidden states between shards")
    shards = [llama(0, 12), llama(12, 24)]
    worst, same = 0.0, True
    for ids in prompts:
        t32, l32 = generate(shards, ids)
        t16, l16 = generate(shards, ids, wire=np.float16)
        worst = max(worst, float(np.abs(l16 - l32).max()))
        same &= t16 == t32
    peak, text_ids = 0.0, np.array(tok(TEXT)["input_ids"], np.int32)
    for cut in range(1, 24):  # largest hidden-state value at every possible cut, on the long text
        head = llama(0, cut)
        peak = max(peak, float(np.abs(head.forward(0, 0, text_ids, "h")).max()))
        head.close()
    results["wire/f16"] = {"max_abs_logit_diff": worst, "same_tokens": same, "max_abs_hidden": peak}
    print(f"  info  float16 wire vs float32: same greedy tokens: {same}, max |Δlogit| = {worst:.3g}")
    check(peak < 6e4, f"largest hidden value over all cuts = {peak:.3g} (float16 max 65504)")
    for s in shards:
        s.close()

    if has_mlx:
        print("3. Mixed engines vs full-precision reference (teacher-forced text)")
        import torch
        from transformers import AutoModelForCausalLM

        ids = tok(TEXT)["input_ids"]
        t0 = time.time()
        ref_model = AutoModelForCausalLM.from_pretrained(MODELS[MODEL]["hf"], dtype=torch.float32).eval()
        with torch.no_grad():
            ref = ref_model(torch.tensor([ids])).logits[0].numpy()
        print(f"  reference: transformers float32 CPU, {len(ids)} tokens, {time.time() - t0:.1f}s")

        # float16 on the wire must not cost faithfulness. On CPU, llama.cpp re-quantizes activations to
        # 8 bits, so float16 rounding moves the output, but to an equally faithful point: compare both
        # wires to the reference, with 8-bit weights so that the wire effect is not hidden by 4-bit noise
        g8 = gguf_path(MODEL, "Q8_0")
        head8, tail8 = (LlamaCppShard(g8, a, b, gpu_layers=args.gpu_layers, log=log) for a, b in [(0, 12), (12, 24)])
        h = head8.forward(0, 0, np.array(ids, np.int32), "h")
        wires = {}
        for wire, x in [("float32", h), ("float16", h.astype(np.float16).astype(np.float32))]:
            wires[wire] = compare(ref, tail8.forward(0, 0, x, "a"))
            tail8.reset(0)
        head8.close(), tail8.close()
        results["wire/faithfulness_q8"] = {w: {"top1_agreement": a, "kl": kl} for w, (a, kl) in wires.items()}
        check(wires["float16"][1] <= wires["float32"][1] * 1.1,
              f"float16 wire as faithful as float32 (Q8_0): KL {wires['float16'][1]:.2e} vs {wires['float32'][1]:.2e}")
        configs = {
            "llama.cpp Q8_0 (reference quality)": lambda: [LlamaCppShard(gguf_path(MODEL, "Q8_0"), 0, -1, gpu_layers=args.gpu_layers, log=log)],
            "llama.cpp Q4_0": lambda: [llama(0, -1)],
            "mlx 4-bit": lambda: [mlx(0, -1)],
            "mlx[0,12) -> llama.cpp[12,24)": lambda: [mlx(0, 12), llama(12, 24)],
            "llama.cpp[0,12) -> mlx[12,24)": lambda: [llama(0, 12), mlx(12, 24)],
            "mlx[0,8) -> llama.cpp[8,16) -> mlx[16,24)": lambda: [mlx(0, 8), llama(8, 16), mlx(16, 24)],
        }
        scores = {}
        for name, make in configs.items():
            shards = make()
            scores[name] = compare(ref, teacher_forced(shards, ids))
            for s in shards:
                s.close()
            print(f"  {name:45s} top-1 agreement {scores[name][0]:.1%}  KL {scores[name][1]:.4f}")
        results["mixed"] = {k: {"top1_agreement": a, "kl": kl} for k, (a, kl) in scores.items()}
        # a mix must stay inside the envelope of the two pure engines: KL (the whole distribution)
        # within 10%, top-1 agreement within two standard errors of the sample (n positions)
        pure = [scores["llama.cpp Q4_0"], scores["mlx 4-bit"]]
        lo_agree, hi_kl = min(a for a, _ in pure), max(kl for _, kl in pure)
        se = (lo_agree * (1 - lo_agree) / len(ids)) ** 0.5
        for name in [k for k in configs if "->" in k]:
            a, kl = scores[name]
            check(kl <= hi_kl * 1.1 and a >= lo_agree - 2 * se,
                  f"{name}: KL {kl:.4f} ≤ {hi_kl * 1.1:.4f} and agreement {a:.1%} ≥ {lo_agree - 2 * se:.1%}")

    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=2))
    print(f"\n{'FAILED: ' + str(len(failures)) if failures else 'ALL PASSED'}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
