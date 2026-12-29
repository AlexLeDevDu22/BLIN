"""Every kind of open model, cut everywhere it can be: the devices of a line answer like the whole model, to the last bit.

llama.cpp knows how to compute some 150 architectures. scripts/tiny_models.sh makes one or two tiny models of each, with random
weights; nothing here, nor in the engine, knows any of them by name. Then the architectures of the largest open models go
through the router, with 8-bit numbers between the devices, and through the audits.

    uv run python tests/test_architectures.py [FOLDER | MODEL.gguf ...]      exit code 0 = pass, 30 s on a MacBook Air
"""
import asyncio
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from blin.audit import Auditor  # noqa: E402
from blin.engines import LlamaCppShard  # noqa: E402
from blin.router import GenerateRequest, LocalWorker, Router  # noqa: E402
from blin.wire import Packed  # noqa: E402
from blin.worker import shard_info  # noqa: E402

GIANTS = {"deepseek4-moe": "DeepSeek V4", "kimi-k31-moe": "Kimi K3.1", "glm-dsa-moe": "GLM 5.3", "ergo-moe": "Amazon Ergo",
          "deepseek41-moe": "DeepSeek V4.1", "mistral-large4-moe": "Mistral Large 4", "qwen35moe-moe": "Qwen 3.5", "nemochonk-moe": "Mistral 5"}
SPARSE = ("glm-dsa-moe", "nemochonk-moe")

# two conversations, alone then in the same pass, long passes and short ones: (sequence, words) for each job of each pass
TALK = [[(0, 13)], [(0, 1)], [(1, 5)], [(0, 3), (1, 3)], [(1, 1)], [(0, 1), (1, 1)], [(0, 32)], [(0, 1)]]


def shard(path: str, l0: int, l1: int, draft_vocab: int = -1, n_seq: int = 2) -> LlamaCppShard:
    return LlamaCppShard(path, l0, l1, n_ctx=128 * n_seq, gpu_layers=0, threads=1, n_seq=n_seq, draft_vocab=draft_vocab)


def talk(line: list[LlamaCppShard]) -> bytes:
    """The scores of every word, from the devices of a line. What crosses each cut is kept by name, as the router does."""
    rng, at, scores = np.random.default_rng(5), [0, 0], []
    for jobs in TALK:
        words, crossed = [rng.integers(0, line[0].n_vocab, n).astype(np.int32) for _, n in jobs], [{} for _ in jobs]
        for s in line:
            x = words if s.first else [Packed.join([c[p.name] for p in s.takes], "float32").read() for c in crossed]
            out = s.run([{"seq": seq, "pos": at[seq], "x": x, "out": "a" if s.last else "h"} for (seq, _), x in zip(jobs, x)])
            if wrong := next((y for y in out if isinstance(y, Exception)), None):
                raise wrong
            for c, y in zip(crossed, out):
                if s.last:
                    scores.append(y.tobytes())
                else:
                    c |= {p.parts[0].name: p for p in Packed.of(y, "float32", s.gives).split()}
        for seq, n in jobs:
            at[seq] += n
    return b"".join(scores)


def check(path: str) -> tuple[str, str]:
    """(verdict, why) for a model: "same", "uncut", "refused" or "WRONG"."""
    line = []
    try:
        try:
            whole = shard(path, 0, 0)
        except RuntimeError:
            return "refused", "it does not write word after word"
        costs, n = whole.costs()[1:], whole.n_layer
        whole.close()
        cuts = [c for c in range(1, n) if costs[c][3] and not any(ids for _, _, ids in costs[c][3])]
        if not cuts:
            return "uncut", f"every one of its {n} layers looks at the others"
        line = [shard(path, 0, n)]
        want = talk(line)
        for way in [[c] for c in cuts] + [cuts] * (len(cuts) > 1):
            [s.close() for s in line]
            line = [shard(path, a, b) for a, b in zip([0, *way], [*way, n])]
            if talk(line) != want:
                return "WRONG", f"another answer once cut before {way}"
        widths = [sum(w for _, w, _ in costs[c][3]) for c in cuts]
        return "same", f"{len(cuts)} of {n - 1} cuts, {' '.join(map(str, sorted(set(widths))))} numbers per word"
    except Exception as e:
        return "WRONG", f"{type(e).__name__}: {e}"
    finally:
        [s.close() for s in line]


def crowd(path: str, words: int = 300) -> tuple[bool, str]:
    """A busy line: long conversations, whichever are ready computed together, with wrong drafts that are taken back. Each one
    gets the scores that it gets alone. GLM 5.3 and Mistral 5 look at the few words that count most: with random weights a hair
    changes which: a pass of 32 words rounds otherwise than a small one, and so does a memory where drafts left holes. Theirs
    stay small, without drafts, and must then agree to the last bit."""
    sparse = Path(path).stem in SPARSE
    places, longest = (3, 6) if sparse else (8, 80)
    rng, at, got = np.random.default_rng(0), [0] * places, [[] for _ in range(places)]
    e = LlamaCppShard(path, 0, -1, n_ctx=512 * places, gpu_layers=0, threads=1, n_seq=places)
    alone = LlamaCppShard(path, 0, -1, n_ctx=512, gpu_layers=0, threads=1)
    try:
        texts, most, back = rng.integers(1, 100, (places, words)).astype(np.int32), 0 if sparse else min(e.max_draft, 8), 0
        while min(at) < words:
            jobs = []
            for s in rng.permutation(places)[:rng.integers(1, places + 1)].tolist():
                right = min(int(rng.integers(1, 6) if rng.random() < 0.8 else rng.integers(20, 80)), longest, words - at[s])
                wrong = rng.integers(1, 100, max(int(rng.integers(0, most + 2)) - right, 0))
                if right:
                    jobs.append((right, {"seq": s, "pos": at[s], "out": "a", "x": np.append(texts[s, at[s]:at[s] + right], wrong).astype(np.int32)}))
                    back += len(wrong)
            for (right, job), y in zip(jobs, e.run([j for _, j in jobs]) if jobs else []):
                if isinstance(y, Exception):
                    raise y
                got[job["seq"]].append(y.reshape(-1, e.n_vocab)[:right].copy())
                at[job["seq"]] += right
        worst = 0.0
        for text, y in zip(texts, got):
            alone.reset(0)
            want = np.concatenate([alone.run([{"seq": 0, "pos": p, "x": text[p:p + 7], "out": "a"}])[0].reshape(-1, e.n_vocab) for p in range(0, words, 7)])
            worst = max(worst, float((((np.concatenate(y) - want) ** 2).sum(1) / (want ** 2).sum(1)).max()))
        return worst < (1e-12 if sparse else 1e-5), f"{places} conversations of {words} words together, {back} drafts taken back, error {worst:.0e}"
    finally:
        e.close(), alone.close()


class Tok:
    """Words of the tiny models: numbers."""
    ends, close = set(), None
    decode = staticmethod(lambda ids: " ".join(map(str, ids)))
    encode = staticmethod(lambda text, start=True: [1 + b % 100 for b in text.encode()])


async def serve(path: str, router: Router) -> tuple[bool, str]:
    """An answer of three devices, the last one proposing the next words if the model has a layer for that: the same as without.
    Then the audit of each: honest, it passes; with one part of its work wrong, it does not."""
    whole = shard(path, 0, 0)
    n, cuts = whole.n_layer, [c for c, (*_, parts) in enumerate(whole.costs()[1:-1]) if parts and not any(ids for _, _, ids in parts)]
    whole.close()
    ends = [0, *([cuts[len(cuts) // 3], cuts[-1]] if len(cuts) > 1 else cuts), n]
    line, auditor, pool, log = [shard(path, a, b, 0) for a, b in zip(ends, ends[1:])], Auditor(path, threads=1), ThreadPoolExecutor(1), []
    try:
        async def answer(audit=None) -> list[int]:
            return (await router.generate(GenerateRequest(prompt="a line of machines", chat=False, max_tokens=40, temperature=0.8, seed=1), audit=audit,
                                          chain=[LocalWorker(e, shard_info(e, "cpu", "m", "F32", 1.0, 2), pool) for e in line]))["token_ids"]

        words = await answer(log)
        drafts = sum(max(c[4], 0) for c in log[-1][3])
        line[-1].close()
        line[-1] = shard(path, ends[-2], n)
        if words != await answer():
            return False, "drafts change the answer"
        rng, caught = np.random.default_rng(1), 0
        for w, l0, l1, calls, _ in log:
            ok, why, _ = auditor.replay(l0, l1, calls)
            if not ok:
                return False, f"honest layers {l0} to {l1}: {why}"
            for i, part in enumerate(w.gives):  # the rest of its work is right
                fake = []
                for pos, x, out, y, check_, _ in calls:
                    rows = y.split()
                    noise = rng.normal(0, 1, (y.tokens, part.width)) * np.abs(rows[i].read()).mean()
                    rows[i] = Packed.of(noise.astype(np.float32), y.dtype, (part,))
                    fake.append((pos, x, out, Packed.join(rows, y.dtype), check_))
                if auditor.replay(l0, l1, fake)[0]:
                    return False, f"layers {l0} to {l1} invent {part.name}, and pass"
                caught += 1
        return True, f"cut before {ends[1:-1]}, {drafts} drafts checked, {len(log)} audits passed, {caught} inventions caught"
    finally:
        [e.close() for e in line]
        auditor.close()


def main():
    given = sys.argv[1:] or [str(ROOT / ".localnet/tiny")]
    files = sorted(str(f) for g in given for f in ([g] if g.endswith(".gguf") else Path(g).glob("*.gguf")))
    if not files:
        sys.exit("no model: scripts/tiny_models.sh makes them")
    with ThreadPoolExecutor(max(os.cpu_count() // 2, 1)) as pool:
        found = list(pool.map(check, files))
    for f, (verdict, why) in zip(files, found):
        print(f"{verdict:8}{Path(f).stem:32}{why}")
    count = [v for v, _ in found].count
    print(f"\n{len(files)} models: {count('same')} answer the same once cut, {count('uncut')} cannot be cut, "
          f"{count('refused')} are not made to write word after word, {count('WRONG')} wrong\n")
    failed, router = count("WRONG"), Router("qwen3.5-0.8b", slots=2, without=["adaptive"])
    router.min_p = 0.0  # random weights are never sure of what comes next: their drafts are checked all the same
    router.model, router.tok, router.max_ctx = "m", Tok(), 128
    for f in files:
        if name := GIANTS.get(Path(f).stem):
            ok, why = asyncio.run(serve(f, router))
            failed += not ok
            print(f"{'served' if ok else 'WRONG':8}{name:32}{why}")
    names = GIANTS | {"gemma4-dense": "Gemma 4", "gpt-oss-moe": "gpt-oss"}  # they look at the last words only, through a window
    busy = [f for f in files if Path(f).stem in names]
    with ThreadPoolExecutor(4) as pool:
        for f, (ok, why) in zip(busy, pool.map(crowd, busy)):
            failed += not ok
            print(f"{'busy' if ok else 'WRONG':8}{names[Path(f).stem]:32}{why}")
    sys.exit(failed > 0)


if __name__ == "__main__":
    main()
