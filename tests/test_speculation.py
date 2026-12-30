"""Gate for every optimization (blin/router.py): a line with all of them writes what a line that computes one token at a
time writes. Through the router and the loop of the devices, greedy and with a temperature, one request and several at
once, with audits that replay it all.

One request at a time on an Apple GPU, the answers are the same, token for token. A computation is rounded differently for one
token and for four (on a CPU, on an NVIDIA card), or for one request and for four (everywhere): two tokens that are nearly as likely may
swap, as they do between two chips, and the texts part there.

    uv run python tests/test_speculation.py [--gpu-layers 0]     exit code 0 = pass
"""
import argparse
import asyncio
import collections
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.audit import Auditor  # noqa: E402
from blin.engines import DRAFT_VOCAB, TOP_K, LlamaCppShard, Spec, cards, gguf_path  # noqa: E402
from blin.planner import CTX_PER_SEQ, SLOTS  # noqa: E402
from blin.router import GenerateRequest, Router, Worker, scores  # noqa: E402
from blin.worker import Batcher, Cheat, Holder, Timing, session, shard_info  # noqa: E402
from scripts.bench_network import CHAT, PROMPTS  # noqa: E402

MODEL, CUTS, TOKENS = "qwen3.5-0.8b", ((0, 7), (7, 8), (8, 15), (15, 24)), 64
SEED, TIE = 11, 0.3  # logits
failures = []


def check(ok, what):
    print(("  PASS  " if ok else "  FAIL  ") + what, flush=True)
    if not ok:
        failures.append(what)


class Pipe:
    """A connection between the router and a device, without a network."""

    def __init__(self):
        self.inbox, self.outbox = asyncio.Queue(), asyncio.Queue()

    async def send_bytes(self, data):  # the router's side
        self.inbox.put_nowait(data)

    async def receive_bytes(self):
        return await self.outbox.get()

    async def send(self, data):  # the device's side
        self.outbox.put_nowait(data)

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.inbox.get()


def rows(log) -> dict[int, np.ndarray]:
    """Position of a token -> the scores its line chose it from."""
    return {pos + len(x.read()) - check + i: row for pos, x, _, y, check, *_ in log[-1][3] if check >= 0
            for i, row in enumerate(Spec.read(y).topk)}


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
    ap.add_argument("--gpu-layers", type=int, default=99 if cards() else 0)
    ap.add_argument("--prompts", type=int, default=4)
    a = ap.parse_args()
    exact = a.gpu_layers > 0 and all(c.kind == "metal" for c in cards())
    gguf, router = gguf_path(MODEL, "Q8_0"), Router(MODEL, slots=SLOTS)
    router.max_ctx = CTX_PER_SEQ
    holders, tasks, loop, shared = {}, [], asyncio.get_running_loop(), collections.Counter()
    for l0, l1 in CUTS:
        sh = LlamaCppShard(gguf, l0, l1, n_ctx=CTX_PER_SEQ * SLOTS, gpu_layers=a.gpu_layers, n_seq=SLOTS,
                           threads=2, draft_vocab=DRAFT_VOCAB)
        h = Holder()
        h.engine, h.info = sh, shard_info(sh, "llama.cpp", MODEL, "Q8_0", 1.0, SLOTS)
        h.batcher = Batcher(Timing("gpu" if a.gpu_layers else "cpu"), sh, SLOTS)
        w = Worker(Pipe(), {"name": f"layers {l0}-{l1}", "gpu": a.gpu_layers > 0, "shard": h.info})
        w.uid, holders[w] = l0, h

        def compute(fn, *args, pool=ThreadPoolExecutor(1)):
            if fn.__name__ == "forward":
                shared[len(args[0])] += 1
            return loop.run_in_executor(pool, fn, *args)

        tasks += [asyncio.create_task(router.pump(w)), asyncio.create_task(session(w.ws, h, compute))]
    await asyncio.sleep(0.1)
    everything, plainly = set(router.on), {"int8"}
    prompts = [PROMPTS[k] for k in ("extract", "code", "story", "edit", "chat", "long")[:a.prompts]]
    ask = lambda p, t, audit=None: router.generate(GenerateRequest(prompt=p, max_tokens=TOKENS, temperature=t, seed=SEED), audit=audit)

    for t in (0.0, 0.8):
        logs = [[[] for _ in prompts] for _ in range(3)]
        router.on, router.draft = plainly, 0
        plain = [await ask(p, t, log) for p, log in zip(prompts, logs[0])]
        router.on, router.draft = everything, 4
        shared.clear()
        spec = [await ask(p, t, log) for p, log in zip(prompts, logs[1])]
        together = await asyncio.gather(*(ask(p, t, log) for p, log in zip(prompts, logs[2])))
        for name, res, log in (("one after the other", spec, logs[1]), ("all at once", together, logs[2])):
            why = [w for x in zip(res, log, plain, logs[0]) if (w := compare(*x, t))]
            ok = not why or (not exact or res is together) and all(float(w.split(", ")[-1].split()[0]) < TIE for w in why if "apart" in w)
            check(ok, f"temperature {t}, {name}: {len(res) - len(why)} of {len(res)} answers are those of a line without drafts"
                      f"{'; ' + '; '.join(why) if why else ''}; {sum(r['tokens_per_pass'] or 1 for r in res) / len(res):.2f} tokens per pass")

        print(f"        requests computed together: {dict(sorted(shared.items()))}")
    check(max(shared) > 1, "the devices compute several requests together")

    cost, log = router.pass_cost, []
    router.pass_cost = lambda *a: (cost(*a)[0], 1e9, cost(*a)[2])
    await ask(prompts[1], 0.0, log)
    router.pass_cost = cost
    check(max(len(Spec.read(y).drafts) for *_, y, n, _ in log[-1][3] if n >= 0) == 1, "a round of drafts that costs too much is the last one")

    auditor, log = Auditor(gguf), []
    res = await ask(prompts[0], 0.0, log)
    check(len(log) == len(CUTS) and all(made == res["tokens"] - 1 or made == res["tokens"] for *_, made in log),
          f"the work of every device is recorded, for {log[0][4]} tokens")
    for w, l0, l1, calls, _ in log:
        ok, why, _ = auditor.replay(l0, l1, calls)
        check(ok, f"audit of {w.name}, tokens taken back included: {why}")

    # a conversation: the line holds it from one question to the next, and an audit starts from what it holds
    said = []
    for i, q in enumerate(CHAT[:4]):
        said.append({"role": "user", "content": q})
        logs, res = ([], []), []
        for without, log in zip(({"cache"}, set()), logs):
            router.on = everything - without
            res.append(await router.generate(GenerateRequest(messages=said, max_tokens=TOKENS), audit=log))
        (plain, r), why = res, compare(res[1], logs[1], res[0], logs[0], 0.0)
        check(not why or "apart" in why and float(why.split(", ")[-1].split()[0]) < TIE,
              f"conversation, question {i + 1}: {r['cached_tokens']} of {r['prompt_tokens']} tokens not read again, the same answer"
              f"{' but for a tie: ' + why if why else ''}")
        check(bool(r["cached_tokens"]) == (i > 0) and not plain["cached_tokens"], "only what was not said yet is read")
        for w, l0, l1, calls, _ in logs[1] if i in (1, 3) else ():
            ok, why, _ = auditor.replay(l0, l1, calls)
            check(ok, f"audit of {w.name}, from what it held: {why}")
        said.append({"role": "assistant", "content": r["text"]})

    for w in router.workers:
        h, log = holders[w], []
        honest, h.engine = h.engine, Cheat(h.engine)
        try:
            await ask(prompts[1], 0.0, log)
            ok, why, _ = auditor.replay(*next((l0, l1, c) for v, l0, l1, c, _ in log if v is w))
        except Exception as e:  # its answer made no sense: the router refused it before any audit
            ok, why = False, str(e)
        check(not ok, f"{w.name} cheats: {why}")
        h.engine = honest
    auditor.close()
    for t in tasks:
        t.cancel()
    for h in holders.values():
        h.engine.close()
    print("\nALL PASSED" if not failures else f"\n{len(failures)} FAILED")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    asyncio.run(main())
