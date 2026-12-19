"""Audits: the validator recomputes a miner's work on its own copy of the same layers.

Every activation entering and leaving a miner goes through the validator (star topology), so the
validator can record a whole request for one miner and replay it afterwards. What is checked is drawn
at random among all the work the audit will pay for, once it is done (Validator.owe): a miner cannot
tell which, so it must compute everything honestly.

Tolerances, measured on Qwen3.5-0.8B Q8_0 (docs/MEASURES.md):
  hidden states (relative error of a call), honest GPU vs CPU over 16,000 calls: 1.8 % typically, 4.5 % in
  one call of a thousand, and rare lone spikes (12 % at worst seen, always a single odd token): one spike
  proves nothing, so spikes are counted. Cheats: 4-bit weights 13 % at least on every single call, one
  layer skipped 24 %, all 71 %.
  output head (largest logit error on the top 20 tokens), honest GPU vs CPU over 12,500 calls: 0.97 at
  worst per call, 0.05-0.18 as a request median; 4-bit weights 1.10-2.44 as a median.
"""

import random

import numpy as np

from blin.engines import TOP_K, LlamaCppShard, Spec
from blin.wire import Packed

RNG = random.SystemRandom()  # what will be checked: the seeds of the questions, which miners see, must say nothing of it
BLOCK = 32  # words of an answer whose scores are checked, for a last shard: the head is most of its cost

TOL_HIDDEN = 0.08  # per request: median of its calls, and all of them but a few (see MAX_SPIKES)
TOL_SPIKE = 0.30  # per call: no honest call comes near it
MAX_SPIKES = lambda calls: 2 + calls // 32  # calls of a request over TOL_HIDDEN: too few to be worth cheating on
TOL_TOP1_GAP = 0.5  # per call: the miner's top token is within 0.5 logit of the best one (honest: 0.18)
TOL_LOGIT = 2.0  # per call: largest logit error on the top-K (honest worst case: 0.97)
TOL_LOGIT_MEDIAN = 0.6  # per request: median of those errors (honest at most 0.18, 4-bit at least 1.53)


def check_call(out: str, y: np.ndarray, ref: np.ndarray) -> tuple[bool, float, str]:
    """Compares one miner output with the reference output: (ok, error, explanation)."""
    if out == "h":
        y = y.reshape(ref.shape)
        err = float(np.median(np.linalg.norm(y - ref, axis=1) / np.linalg.norm(ref, axis=1)))
        return err <= TOL_SPIKE, err, f"hidden states differ by {err:.1%} (tolerance {TOL_SPIKE:.0%})"
    ids, logits = y[:TOP_K].astype(int), y[TOP_K:2 * TOP_K]
    if ids.min() < 0 or ids.max() >= len(ref):
        return False, float("inf"), "token ids out of the vocabulary"
    gap = float(ref.max() - ref[ids[0]])
    err = float(np.max(np.abs(logits - ref[ids])))
    ok = gap <= TOL_TOP1_GAP and err <= TOL_LOGIT
    return ok, err, f"top token {gap:.2f} logit below the best, logits off by up to {err:.2f}"


def sample(out: str, y: np.ndarray, ref: np.ndarray, n: int = 48) -> dict:
    """Some of the numbers of one call, as the miner sent them and as the validator recomputed them."""
    if out == "h":
        sent, found = y.reshape(ref.shape)[-1], ref[-1]
        pick = np.linspace(0, len(found) - 1, n).astype(int)
        sent, found = sent[pick], found[pick]
    else:  # the scores of the miner's likeliest next words
        ids = np.clip(y[:TOP_K].astype(int), 0, len(ref) - 1)
        sent, found = y[TOP_K:2 * TOP_K], ref[ids]
    return {"sent": [round(float(v), 3) for v in sent], "found": [round(float(v), 3) for v in found]}


def read(v) -> np.ndarray:
    return v.read() if isinstance(v, Packed) else v


def held(calls: list, n: int) -> np.ndarray:
    """What a miner was given for the first n tokens of a text, from its passes: each one overwrites the drafts that
    were refused in the one before."""
    parts = [(pos, read(x)) for pos, x, *_ in calls]
    whole = np.zeros((n, *parts[0][1].shape[1:]), parts[0][1].dtype)
    for pos, x in parts:
        whole[pos:pos + len(x)] = x[:max(n - pos, 0)]
    return whole


class Auditor:
    """The validator's own copy of the model, on its CPU: one for all the devices, since it can compute any of its layers."""

    def __init__(self, gguf: str, threads: int = 2):
        self.gguf, self.threads, self.engine = gguf, threads, None

    def layers(self, l0: int, l1: int) -> LlamaCppShard:
        """The engine, about to compute these layers, with an empty memory."""
        if self.engine and self.engine.p.poll() is not None:  # it died: no reason for the next audits to fail as well
            self.engine = None
        self.engine = self.engine or LlamaCppShard(self.gguf, 0, -1, gpu_layers=0, threads=self.threads)
        self.engine.select(l0, l1)
        return self.engine

    def replay(self, l0: int, l1: int, calls: list) -> tuple[bool, str, dict]:
        """calls: [(pos, x, out, y, check)] in order, as the miner received and answered them. y None: a pass of an
        earlier answer of the conversation, whose text the miner still held. Returns (ok, explanation, sample): the sample
        is a few of the numbers compared, to show them.

        The text is computed in one go, a lot faster than the miner could, pass by pass. Two things are not judged, which
        change the speed of a line and never its answer: what followed a draft that was refused, and the drafts proposed."""
        calls = [(pos, read(x), out, y, check) for pos, x, out, y, check in calls]
        ends = [c[0] for c in calls[1:]] + [calls[-1][0] + len(calls[-1][1])]  # the next pass starts where drafts were refused
        done = [(*c, end) for c, end in zip(calls, ends) if c[3] is not None]
        ref, out = self.layers(l0, l1), done[0][2]
        if out == "h":
            want = ref.forward(0, 0, held(calls, ends[-1]), "h")
            pairs = [(pos, read(y)[:end - pos], want[pos:end]) for pos, x, _, y, check, end in done]
        else:  # the scores each token of the answer was chosen from, one position after the other: a block of them, at random
            rows = [(pos + len(x) - 1 - check + i, row) for pos, x, _, y, check, _ in done if check >= 0
                    for i, row in enumerate(Spec.read(y).topk if out == "s" else [y])]
            first = BLOCK * RNG.randrange(-(-len(rows) // BLOCK))
            rows = rows[first:first + BLOCK]
            a, b = rows[0][0], rows[-1][0] + 1
            x = held(calls, b)
            want = [ref.forward(0, 0, x[:a + 1], "l"), *(ref.forward(0, a + 1, x[a + 1:], "a") if b > a + 1 else [])]
            pairs = [(pos, row, want[pos - a]) for pos, row in rows]
        errs, seen = [], {}
        for pos, sent, found in pairs:
            ok, err, why = check_call(out, sent, found)
            seen = sample(out, sent, found) | {"calls": len(errs) + 1}
            if not ok:
                return False, f"position {pos}: {why}", seen
            errs.append(err)
        med, worst = float(np.median(errs)), max(errs)
        if out == "h":
            seen["error"] = med
            over = sum(e > TOL_HIDDEN for e in errs)
            if med > TOL_HIDDEN or over > MAX_SPIKES(len(errs)):
                return False, f"hidden states differ by more than {TOL_HIDDEN:.0%} in {over} of {len(errs)} calls", seen
            return True, f"{len(errs)} calls match: hidden states within {med:.2%} (median), {worst:.2%} at worst", seen
        if med > TOL_LOGIT_MEDIAN:  # small errors everywhere: lighter weights than the ones assigned
            return False, f"logits off by {med:.2f} in the median word (tolerance {TOL_LOGIT_MEDIAN})", seen
        return True, f"{len(errs)} words match: logits within {med:.2f} (median), {worst:.2f} at worst", seen

    def close(self):
        if self.engine:
            self.engine.close()
        self.engine = None
