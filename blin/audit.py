"""Audits: the validator recomputes a miner's work on its own copy of the same layers.

Every activation entering and leaving a miner goes through the validator (star topology), so the
validator can record a whole request for one miner and replay it afterwards. What is checked is drawn
at random among all the work the audit will pay for, once it is done (Validator.owe): a miner cannot
tell which, so it must compute everything honestly.

Tolerances, measured on Qwen3.5-0.8B Q8_0 (docs/MEASURES.md):
  hidden states (relative error of a call), honest GPU vs CPU over 16,000 calls: 1.8 % typically, 4.5 % in
  one call of a thousand, and rare lone spikes (12 % at worst seen, always a single odd token): one spike
  proves nothing, so spikes are counted. Cheats: one layer skipped 24 %, all 71 %.
  output head (largest logit error on the top 20 tokens), honest GPU vs CPU over 12,500 calls: 0.97 at
  worst per call, 0.05-0.18 as a request median.
Lighter weights make errors as small as those of an honest chip: 6-bit ones 1.5 to 6 %, 4-bit ones 4 to 26 %. What
gives them away is that they push every token the same way (shared), where a chip rounds each one its own way. In 99 audits
of 100 on the validator's own questions (scripts/calibrate_audit.py):
  shared error: honest 0.59 % at most, 6-bit weights 1.03 % at least; a single layer: 0.03 % and 0.48 %
  output head, median spread of the error: honest 0.030 at most (one layer) to 0.084 (the whole model), 6-bit 0.059 to 0.143 at least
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
TOL_LOGIT = 2.0  # per call: largest logit error on the top-K (honest worst case: 0.97), and how much better than the last
# of them a word left out may be (honest: 0.34)
TOL_LOGIT_MEDIAN = 0.6  # per request: median of those errors (honest at most 0.18, 4-bit at least 0.85 on 8 layers)

# Lighter weights than the ones assigned. Beyond this, there is a doubt: the errors are small, and a text can be unlucky.
# A device is only caught the second time in a row, on a question of the validator (Score.doubtful), or far beyond
LIGHT_SHARED = lambda layers: 0.009 if layers > 1 else 0.0025  # error that the tokens share
LIGHT_SPREAD = lambda layers: 0.045 + 0.003 * layers  # median, over the words of a last shard, of the spread of the error
SURE = 2.0  # times LIGHT_SHARED: no text we found brings an honest device to half of it


def shared(sent: np.ndarray, found: np.ndarray) -> float:
    """The part of the error that all the tokens have in common, in share of a hidden state, less what chance alone may give
    it (3 standard deviations). Tokens that look like an earlier one are left out: a chip rounds them the same way."""
    size, kept = np.linalg.norm(found, axis=1, keepdims=True) + 1e-9, []
    alike = (found / size) @ (found / size).T
    for i in range(len(alike)):
        if not kept or alike[i, kept].max() < 0.6:
            kept.append(i)
    e = ((sent - found) / size)[kept]
    pairs = (e @ e.T)[~np.eye(len(e), dtype=bool)]
    if not len(pairs):
        return 0.0
    return float(np.sqrt(max(pairs.mean() - 3 * np.sqrt(2 * (pairs ** 2).mean() / len(pairs)), 0.0)))


def check_call(out: str, y: np.ndarray, ref: np.ndarray) -> tuple[bool, float, str]:
    """Compares one miner output with the reference output: (ok, error, explanation)."""
    if out == "h":
        err = float(np.median(np.linalg.norm(y - ref, axis=1) / np.linalg.norm(ref, axis=1)))
        return err <= TOL_SPIKE, err, f"hidden states differ by {err:.1%} (tolerance {TOL_SPIKE:.0%})"
    ids, logits = y[:TOP_K].astype(int), y[TOP_K:2 * TOP_K]
    if ids.min() < 0 or ids.max() >= len(ref):
        return False, float("inf"), "token ids out of the vocabulary"
    gap = float(ref.max() - ref[ids[0]])
    err = float(np.max(np.abs(logits - ref[ids])))
    others = ref.copy()
    others[ids] = -np.inf
    left = float(others.max() - logits.min())
    ok = gap <= TOL_TOP1_GAP and err <= TOL_LOGIT and left <= TOL_LOGIT
    return ok, err, (f"top token {gap:.2f} logit below the best, logits off by up to {err:.2f}"
                     + f", a word left out {left:.2f} above the last" * (left > TOL_LOGIT))


def sample(out: str, y: np.ndarray, ref: np.ndarray, n: int = 48) -> dict:
    """Some of the numbers of one call, as the miner sent them and as the validator recomputed them."""
    if out == "h":
        sent, found = y[-1], ref[-1]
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
        is a few of the numbers compared, to show them, with "light" if the only fault is what lighter weights look like.

        The text is computed in one go, a lot faster than the miner could, pass by pass. Two things are not judged, which
        change the speed of a line and never its answer: what followed a draft that was refused, and the drafts proposed."""
        calls = [(pos, read(x), out, y, check) for pos, x, out, y, check in calls]
        ends = [c[0] for c in calls[1:]] + [calls[-1][0] + len(calls[-1][1])]  # the next pass starts where drafts were refused
        done = [(*c, end) for c, end in zip(calls, ends) if c[3] is not None]
        ref, out = self.layers(l0, l1), done[0][2]
        if out == "h":
            want = ref.forward(0, 0, held(calls, ends[-1]), "h")
            at = np.cumsum([p.width for p in ref.gives])[:-1]  # each part by itself: a large one would hide the errors of a small one
            split = lambda rows: np.split(rows, at, axis=1)
            calls = [[(pos, *pair) for pair in zip(split(read(y)[:end - pos]), split(want[pos:end]))] for pos, _, _, y, _, end in done]
            verdicts = [self.judge(out, l1 - l0, pairs) for pairs in zip(*calls)]
            return next((v for v in verdicts if not v[0]), None) or max(verdicts, key=lambda v: v[2]["error"])
        # the scores each token of the answer was chosen from, one position after the other: a block of them, at random
        rows = [(pos + len(x) - 1 - check + i, row) for pos, x, _, y, check, _ in done if check >= 0
                for i, row in enumerate(Spec.read(y).topk if out == "s" else [y])]
        first = BLOCK * RNG.randrange(-(-len(rows) // BLOCK))
        rows = rows[min(first, max(len(rows) - BLOCK, 0)):][:BLOCK]  # the last block is a whole one as well
        a, b = rows[0][0], rows[-1][0] + 1
        x = held(calls, b)
        want = [ref.forward(0, 0, x[:a + 1], "l"), *(ref.forward(0, a + 1, x[a + 1:], "a") if b > a + 1 else [])]
        return self.judge(out, l1 - l0, [(pos, row, want[pos - a]) for pos, row in rows])

    @staticmethod
    def judge(out: str, layers: int, pairs: list) -> tuple[bool, str, dict]:
        """pairs: [(position, what the miner sent, what the auditor found)]."""
        errs, seen = [], {}  # each answer by itself, then all together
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
            sent, found = (np.concatenate(v) for v in list(zip(*pairs))[1:])
            n, limit = max(len(sent) // 64, 1), LIGHT_SHARED(layers)
            seen["shared"] = max(map(shared, np.array_split(sent, n), np.array_split(found, n)))
            if seen["shared"] > limit:
                return False, (f"hidden states off by {med:.2%} (median), {seen['shared']:.2%} of it the same way everywhere "
                               f"(tolerance {limit:.2%}), like lighter weights"), seen | {"light": seen["shared"] <= SURE * limit}
            return True, f"{len(errs)} calls match: hidden states within {med:.2%} (median), {worst:.2%} at worst", seen
        if med > TOL_LOGIT_MEDIAN:
            return False, f"logits off by {med:.2f} in the median word (tolerance {TOL_LOGIT_MEDIAN})", seen
        off = [row[TOP_K:2 * TOP_K] - found[row[:TOP_K].astype(int)] for _, row, found in pairs]
        seen["spread"], limit = float(np.median(np.std(off, axis=1))), LIGHT_SPREAD(layers)
        if len(off) >= BLOCK // 2 and seen["spread"] > limit:
            return False, (f"logits scattered by {seen['spread']:.3f} around the right ones (tolerance {limit:.3f}), "
                           "like lighter weights"), seen | {"light": True}
        return True, f"{len(errs)} words match: logits within {med:.2f} (median), {worst:.2f} at worst", seen

    def close(self):
        if self.engine:
            self.engine.close()
        self.engine = None
