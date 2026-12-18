"""Gate for speculation on a split model: a line whose last device proposes the next tokens, and whose devices take back
the ones that were refused, writes what a line that computes one token at a time writes. Through the router and the same
frames as on the network, greedy and with a temperature, one request and several at once, with audits that replay it all.

On a GPU the answers are the same, token for token. On a CPU the activations are rounded to 8 bits, differently for one
token and for four: two tokens that are nearly as likely may swap, as they do between two chips, and the texts part there.

    uv run python tests/test_speculation.py [--gpu-layers 0]     exit code 0 = pass
"""
import argparse
import asyncio
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.audit import Auditor  # noqa: E402
from blin.engines import DRAFT_VOCAB, TOP_K, LlamaCppShard, Spec, gguf_path  # noqa: E402
from blin.planner import CTX_PER_SEQ, SLOTS  # noqa: E402
from blin.router import GenerateRequest, LocalWorker, Router, scores  # noqa: E402
from blin.worker import Cheat, shard_info  # noqa: E402

MODEL, CUTS, TOKENS = "qwen3.5-0.8b", ((0, 7), (7, 8), (8, 15), (15, 24)), 64
PROMPTS = json.loads((Path(__file__).parent.parent / "scripts/bench_prompts.json").read_text())
SEED, TIE = 11, 0.3  # logits
failures = []


def check(ok, what):
    print(("  PASS  " if ok else "  FAIL  ") + what, flush=True)
    if not ok:
        failures.append(what)


def rows(log) -> dict[int, np.ndarray]:
    """Position of a token -> the scores its line chose it from."""
    return {pos + len(x) - check + i: row for pos, x, _, y, check in log[-1][3] for i, row in enumerate(Spec.read(y).topk)}


def compare(r, log, plain, plain_log, temperature) -> str | None:
    """Why the answer r is not the one of a line without drafts, or None."""
    a, b = r["token_ids"], plain["token_ids"]
    i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None)
    if i is None:
        return None if len(a) == len(b) else f"{len(a)} tokens instead of {len(b)}"
    pos = r["prompt_tokens"] + i
    here, there = rows(log)[pos], rows(plain_log)[pos]
    (ids, s), mine = scores(there, temperature, SEED, pos), list(here[:TOP_K]).index(a[i])
    # a token below the last of the top-K cannot be chosen: passing that bar is a tie as well
    gap = s.max() - s[list(ids).index(a[i])] if a[i] in ids else there[-1] - here[TOP_K + mine]
    return f"token {i}, {abs(gap):.2f} logit apart"


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gpu-layers", type=int, default=99 if sys.platform == "darwin" else 0)
    ap.add_argument("--prompts", type=int, default=4)
    a = ap.parse_args()
    gguf, router = gguf_path(MODEL, "Q8_0"), Router(MODEL, slots=SLOTS)
    router.max_ctx = CTX_PER_SEQ
    for l0, l1 in CUTS:
        sh = LlamaCppShard(gguf, l0, l1, n_ctx=CTX_PER_SEQ * SLOTS, gpu_layers=a.gpu_layers, n_seq=SLOTS,
                           threads=2, draft_vocab=DRAFT_VOCAB)
        w = LocalWorker(sh, shard_info(sh, "llama.cpp", MODEL, "Q8_0", 1.0, SLOTS), ThreadPoolExecutor(1))
        w.uid, w.name = l0, f"layers {l0}-{l1}"
        router.workers.append(w)
    prompts = [PROMPTS[k] for k in ("extract", "code", "story", "edit", "chat", "long")[:a.prompts]]
    ask = lambda p, t, audit=None: router.generate(GenerateRequest(prompt=p, max_tokens=TOKENS, temperature=t, seed=SEED), audit=audit)

    for t in (0.0, 0.8):
        router.draft, logs = 0, [[[] for _ in prompts] for _ in range(3)]
        plain = [await ask(p, t, log) for p, log in zip(prompts, logs[0])]
        router.draft = 6
        spec = [await ask(p, t, log) for p, log in zip(prompts, logs[1])]
        together = await asyncio.gather(*(ask(p, t, log) for p, log in zip(prompts, logs[2])))
        for name, res, log in (("one after the other", spec, logs[1]), ("all at once", together, logs[2])):
            why = [w for x in zip(res, log, plain, logs[0]) if (w := compare(*x, t))]
            ok = not why or a.gpu_layers == 0 and all(float(w.split(", ")[-1].split()[0]) < TIE for w in why if "apart" in w)
            check(ok, f"temperature {t}, {name}: {len(res) - len(why)} of {len(res)} answers are those of a line without drafts"
                      f"{'; ' + '; '.join(why) if why else ''}; {sum(r['tokens_per_pass'] or 1 for r in res) / len(res):.2f} tokens per pass")

    auditor, log = Auditor(gguf), []
    res = await ask(prompts[0], 0.0, log)
    check(len(log) == len(CUTS) and all(made == res["tokens"] - 1 or made == res["tokens"] for *_, made in log),
          f"the work of every device is recorded, for {log[0][4]} tokens")
    for w, l0, l1, calls, _ in log:
        ok, why, _ = auditor.replay(l0, l1, calls)
        check(ok, f"audit of {w.name}, tokens taken back included: {why}")
    for w in router.workers:
        honest, w.engine, log = w.engine, Cheat(w.engine), []
        try:
            await ask(prompts[1], 0.0, log)
            ok, why, _ = auditor.replay(*next((l0, l1, c) for v, l0, l1, c, _ in log if v is w))
        except Exception as e:  # its answer made no sense: the router refused it before any audit
            ok, why = False, str(e)
        check(not ok, f"{w.name} cheats: {why}")
        w.engine = honest
    auditor.close()
    for w in router.workers:
        w.engine.close()
    print("\nALL PASSED" if not failures else f"\n{len(failures)} FAILED")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    asyncio.run(main())
