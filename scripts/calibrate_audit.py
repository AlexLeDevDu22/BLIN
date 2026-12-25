"""How often does an audit doubt an honest device, and miss one that runs lighter weights? On the questions that the validator
itself asks, with the auditor's own code: the limits of blin/audit.py come from here.

    uv run python scripts/calibrate_audit.py [--questions 100] [--odd] [--whole] [--only honest] [--weights Q6_K=FILE Q5_K_M=FILE]

An audit replays one of the layers of a device, drawn at random (Validator.piece); with --whole, all of them, as for a device
that does not keep what it has between its layers. Two cheats keep the right weights as well: "then right" answers with the
lighter ones, and shows its work with the right ones; "right where told" also has the right ones for the tokens whose numbers
it tells. Without --weights, the lighter ones are made here, as tests/test_audit.py does. --odd: texts that a user may send
instead, ordinary ones and some that suit no chip, whole and cut short. A doubt costs an honest device its pay.
"""

import argparse
import base64
import json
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

from blin.audit import LIGHT_SHARED, LIGHT_SPREAD, LIGHT_SUMS, Auditor, Inside
from blin.engines import MODELS, TOP_K, LlamaCppShard, gguf_path, sampled
from blin.links import SUMS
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


def odd(tok, rng: random.Random) -> list[str]:
    """What a user may send: real questions and documents, and what somebody would try to make the chips disagree."""
    words = lambda n: tok.decode([rng.randrange(1000, 200_000) for _ in range(n)])
    pages = [(ROOT / f).read_text() for f in ("README.md", "docs/ROADMAP.md", "blin/planner.py", "blin/static/app.js", "docs/perf/world.json")]
    return [*json.loads((ROOT / "scripts/bench_prompts.json").read_text()).values(), *(p[len(p) // 2:][:2000] for p in pages),
            "the " * 400, "yes no " * 200, "\n" * 400, " " * 800, "a" * 800, "0" * 500, "1 2 3 4 5 6 7 8 9 " * 25, "🙂" * 150, "🙂🚀🌋🎲" * 40,
            "".join(chr(rng.randrange(0x4E00, 0x9FA5)) for _ in range(250)), "مرحبا بالعالم " * 40, words(400), words(400), words(60) * 6,
            base64.b64encode(rng.randbytes(600)).decode(), rng.randbytes(500).hex(), json.dumps([[0.0] * 8] * 20), "{" * 300, "\ufffd" * 200]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--questions", type=int, default=100)
    ap.add_argument("--odd", action="store_true")
    ap.add_argument("--whole", action="store_true")
    ap.add_argument("--only", default="", metavar="WORDS", help="the devices whose name has these words")
    ap.add_argument("--weights", nargs="*", default=[], metavar="NAME=FILE")
    a = ap.parse_args()
    right, rng, tmp = gguf_path(MODEL, "Q8_0"), random.Random(1), tempfile.TemporaryDirectory()
    devices = {"honest, GPU": (right, GPU), "honest, CPU": (right, 0)}
    light = {n: (f, GPU) for n, f in (w.split("=") for w in a.weights)} or {f"{b} bits": (lighter(b, tmp.name), GPU) for b in (6, 5, 4)}
    devices |= light | ({} if a.whole else {f"{n}, {how}": v for how in ("then right", "right where told") for n, v in light.items()})

    # the texts, and what goes in at each cut
    tok, whole, draw = AutoTokenizer.from_pretrained(MODELS[MODEL]["hf"]), LlamaCppShard(right, 0, -1, gpu_layers=GPU), np.random.default_rng(1)
    texts = []
    for text in odd(tok, rng) if a.odd else []:
        ids = tok(tok.apply_chat_template([{"role": "user", "content": text}], tokenize=False, add_generation_prompt=True, enable_thinking=False))["input_ids"]
        texts += [(len(some) // 2, {0: np.array(some, np.int32)}) for some in (ids[:500], ids[:46])]
    for _ in range(0 if a.odd else a.questions):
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
        if a.only not in name:
            continue
        t0, shard, total = time.time(), LlamaCppShard(path, 0, -1, gpu_layers=gpu, threads=4), Counter()
        shows = LlamaCppShard(right, 0, -1, gpu_layers=gpu, threads=4) if "right" in name else shard  # computes the text again
        for l0, l1 in CUTS:
            shard.select(l0, l1)
            shows.select(l0, l1)
            inside = [] if a.whole else list(range(l0 + 1, l1))
            verdicts, found = Counter(), {"shared": [], "spread": [], "sums": []}
            for start, held in texts:
                for e in {shard, shows}:
                    e.mark(inside, SUMS)
                    e.reset(0)
                parts = shard.marks
                x, calls, seen = held[l0], [], []
                for at, end in [(0, start)] + [(i, min(i + STEP, len(x))) for i in range(start, len(x), STEP)]:
                    y = shard.forward(0, at, x[at:end], "h" if l1 < 24 else "a")
                    seen += shard.seen
                    if "where told" in name:
                        z, told = shows.forward(0, at, x[at:end], "h" if l1 < 24 else "a"), sampled(at, end - at) - at
                        y, seen[-1:] = y.copy(), [(seen[-1][0].copy(), shows.seen[0][1])] if inside else []
                        y[told] = z[told]
                        if inside:
                            seen[-1][0][told] = shows.seen[0][0][told]
                    if l1 < 24:
                        calls.append((at, x[at:end], "h", wire(y), 0))
                    else:  # the scores of the first word come with the prompt
                        rows = best(y[-1 if at == 0 else 0:])
                        calls += [(0, x[:end], "k", rows[0], 0)] if at == 0 else [(at + i, x[at + i:at + i + 1], "k", y, 0) for i, y in enumerate(rows)]
                i = rng.randrange(len(inside) + 1)
                (a0, a1), around = ([l0, *inside][i], [*inside, l1][i]), None
                if inside:
                    sums, rows = (np.split(np.concatenate(v), len(inside), axis=1) for v in zip(*seen))
                    if i:
                        shows.mark([a0])
                        shows.reset(0)
                        shows.forward(0, 0, x, "h" if l1 < 24 else "k")
                        x = shows.seen[0][0].astype(np.float16).astype(np.float32)
                        x[sampled(0, len(x))] = rows[i - 1]
                        calls = [(at, x[at:at + len(v)], *rest) for at, v, *rest in calls]
                    if a1 < l1:
                        calls = [(at, v, "h", None, 0) for at, v, *_ in calls]
                    around = Inside(l1 - l0, parts[i - 1][1] if i else (), sums[i - 1], a1 < l1, *((sums[i], rows[i]) if a1 < l1 else ()))
                ok, _, seen = auditor.replay(a0, a1, calls, around)
                verdicts["pass" if ok else "doubt" if seen.get("light") else "caught"] += 1
                for kind, limit in (("spread", LIGHT_SPREAD(a1 - a0)), ("shared", LIGHT_SHARED(a1 - a0)), ("sums", LIGHT_SUMS)):
                    if kind in seen:
                        found[kind].append((seen[kind], limit))
            total += verdicts
            tell = []
            for kind, some in found.items():
                if some:
                    show = (lambda v: f"{v:.3f}") if kind == "spread" else (lambda v: f"{v:.2%}")
                    low, half, high = np.quantile([v for v, _ in some], (0.01, 0.5, 0.99), method="nearest")
                    tell.append((f"{show(low)} / {show(half)} / {show(high)}", show(some[0][1])))
            print(f"| {name} | [{l0}, {l1}) | {verdicts['pass']} | {verdicts['doubt']} | {verdicts['caught']} | {', '.join(t for t, _ in tell)} | "
                  f"{', '.join(t for _, t in tell)} |", flush=True)
        shard.close()
        if shows is not shard:
            shows.close()
        n = sum(total.values())
        print(f"| **{name}** | all | {total['pass'] / n:.1%} | {total['doubt'] / n:.1%} | {total['caught'] / n:.1%} | {time.time() - t0:.0f} s | |", flush=True)
    auditor.close()


if __name__ == "__main__":
    main()
