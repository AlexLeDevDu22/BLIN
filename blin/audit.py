"""Audits: the validator recomputes a miner's work on its own copy of the same layers.

Every activation entering and leaving a miner goes through the validator (star topology), so the
validator can record a whole request for one miner and replay it afterwards. The choice of the
audited request and miner is made once the request is over: a miner cannot tell which work will
be checked, so it must compute everything honestly.

Tolerances, measured on Qwen3.5-0.8B Q8_0 (docs/MEASURES.md):
  hidden states (relative error of a call), honest GPU vs CPU over 16,000 calls: 1.8 % typically, 4.5 % in
  one call of a thousand, and rare lone spikes (12 % at worst seen, always a single odd token): one spike
  proves nothing, so spikes are counted. Cheats: 4-bit weights 13 % at least on every single call, one
  layer skipped 24 %, all 71 %.
  output head (largest logit error on the top 20 tokens), honest GPU vs CPU over 12,500 calls: 0.97 at
  worst per call, 0.05-0.18 as a request median; 4-bit weights 1.10-2.44 as a median.
"""

from collections import OrderedDict

import numpy as np

from blin.engines import TOP_K, LlamaCppShard, Spec
from blin.planner import units
from blin.wire import Packed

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
    """Reference shards on the validator's CPU, kept for the layer ranges audited last.

    models: how many copies of the whole model the kept shards may add up to. Each shard is a process
    with its own copy of its weights, so this bounds the auditor's memory.
    """

    def __init__(self, gguf: str, threads: int = 2, models: float = 1.5):
        self.gguf, self.threads, self.models = gguf, threads, models
        self.shards: OrderedDict[tuple[int, int], LlamaCppShard] = OrderedDict()

    def shard(self, l0: int, l1: int) -> LlamaCppShard:
        if (l0, l1) in self.shards:
            self.shards.move_to_end((l0, l1))
            return self.shards[(l0, l1)]
        if self.shards:  # evict the least recently audited ranges until the new one fits
            n = next(iter(self.shards.values())).n_layer
            size = lambda r: units(*r, n)
            while self.shards and sum(map(size, self.shards)) + size((l0, l1)) > self.models * size((0, n)):
                self.shards.popitem(last=False)[1].close()
        s = self.shards[(l0, l1)] = LlamaCppShard(self.gguf, l0, l1, gpu_layers=0, threads=self.threads)
        return s

    def replay(self, l0: int, l1: int, calls: list) -> tuple[bool, str, dict]:
        """calls: [(pos, x, out, y, check)] in order, as the miner received and answered them, drafts and the
        tokens taken back included. y None: a pass of an earlier answer of the conversation, whose text the miner still
        held. Returns (ok, explanation, sample): the sample is a few of the numbers compared, to show them. The drafts
        a miner proposes are not judged: bad ones only slow its line down."""
        ref = self.shard(l0, l1)
        ref.reset(0)
        errs, seen = [], {}
        before = [c for c in calls if c[3] is None]
        calls = calls[len(before):]
        try:
            if before:
                ref.forward(0, 0, held(before, calls[0][0]), "h" if calls[0][2] == "h" else "l")
            for pos, x, out, y, check in calls:
                y, want = read(y), ref.forward(0, pos, read(x), "h" if out == "h" else "a" if check > 0 else "l")
                # speculation: scores after the last right token before the drafts, and after each draft it kept
                pairs = zip(Spec.read(y).topk, want[-1 - check:] if check > 0 else [want]) if out == "s" else [(y, want)]
                for sent, found in pairs:
                    ok, err, why = check_call(out, sent, found)
                    seen = sample(out, sent, found) | {"calls": len(errs) + 1}
                    if not ok:
                        return False, f"position {pos}: {why}", seen
                    errs.append(err)
        finally:
            ref.reset(0)
        med, worst = float(np.median(errs)), max(errs)
        if calls[0][2] == "h":
            seen["error"] = med
            over = sum(e > TOL_HIDDEN for e in errs)
            if med > TOL_HIDDEN or over > MAX_SPIKES(len(errs)):
                return False, f"hidden states differ by more than {TOL_HIDDEN:.0%} in {over} of {len(errs)} calls", seen
            return True, f"{len(calls)} calls match: hidden states within {med:.2%} (median), {worst:.2%} at worst", seen
        if med > TOL_LOGIT_MEDIAN:  # small errors everywhere: lighter weights than the ones assigned
            return False, f"logits off by {med:.2f} in the median call (tolerance {TOL_LOGIT_MEDIAN})", seen
        return True, f"{len(calls)} calls match: logits within {med:.2f} (median), {worst:.2f} at worst", seen

    def close(self):
        for s in self.shards.values():
            s.close()
        self.shards.clear()
