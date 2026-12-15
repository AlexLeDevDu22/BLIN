"""Audits: the validator recomputes a miner's work on its own copy of the same layers.

Every activation entering and leaving a miner goes through the validator (star topology), so the
validator can record a whole request for one miner and replay it afterwards. The choice of the
audited request and miner is made once the request is over: a miner cannot tell which work will
be checked, so it must compute everything honestly.

Tolerances, measured on Qwen3.5-0.8B Q8_0 (docs/MEASURES.md):
  hidden states (median relative error per call): honest 0 on the same kind of device, at most 3.7 %
  between a GPU and a CPU; cheats: 4-bit weights 13 % at least, one layer skipped 36 %, all 71 %.
  output head (largest logit error on the top 20 tokens), over 448 calls and 14 requests: honest GPU
  vs CPU 0.97 at worst per call, 0.13-0.18 as a request median; 4-bit weights 1.53-2.44 as a median.
"""

from collections import OrderedDict

import numpy as np

from blin.engines import TOP_K, LlamaCppShard
from blin.planner import units

TOL_HIDDEN = 0.08  # per call: between the honest worst case (3.7 %) and the mildest cheat (13 %)
TOL_TOP1_GAP = 0.5  # per call: the miner's top token is within 0.5 logit of the best one (honest: 0.18)
TOL_LOGIT = 2.0  # per call: largest logit error on the top-K (honest worst case: 0.97)
TOL_LOGIT_MEDIAN = 0.6  # per request: median of those errors (honest at most 0.18, 4-bit at least 1.53)


def check_call(out: str, y: np.ndarray, ref: np.ndarray) -> tuple[bool, float, str]:
    """Compares one miner output with the reference output: (ok, error, explanation)."""
    if out == "h":
        y = y.reshape(ref.shape)
        err = float(np.median(np.linalg.norm(y - ref, axis=1) / np.linalg.norm(ref, axis=1)))
        return err <= TOL_HIDDEN, err, f"hidden states differ by {err:.1%} (tolerance {TOL_HIDDEN:.0%})"
    ids, logits = y[:TOP_K].astype(int), y[TOP_K:2 * TOP_K]
    if ids.min() < 0 or ids.max() >= len(ref):
        return False, float("inf"), "token ids out of the vocabulary"
    gap = float(ref.max() - ref[ids[0]])
    err = float(np.max(np.abs(logits - ref[ids])))
    ok = gap <= TOL_TOP1_GAP and err <= TOL_LOGIT
    return ok, err, f"top token {gap:.2f} logit below the best, logits off by up to {err:.2f}"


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

    def replay(self, l0: int, l1: int, calls: list) -> tuple[bool, str]:
        """calls: [(pos, x, out, y)] in order, as the miner received and answered them."""
        ref = self.shard(l0, l1)
        ref.reset(0)
        errs = []
        try:
            for pos, x, out, y in calls:
                ok, err, why = check_call(out, y, ref.forward(0, pos, x, "h" if out == "h" else "l"))
                if not ok:
                    return False, f"position {pos}: {why}"
                errs.append(err)
        finally:
            ref.reset(0)
        med, worst = float(np.median(errs)), max(errs)
        if calls[0][2] == "h":
            return True, f"{len(calls)} calls match: hidden states within {med:.2%} (median), {worst:.2%} at worst"
        if med > TOL_LOGIT_MEDIAN:  # small errors everywhere: lighter weights than the ones assigned
            return False, f"logits off by {med:.2f} in the median call (tolerance {TOL_LOGIT_MEDIAN})"
        return True, f"{len(calls)} calls match: logits within {med:.2f} (median), {worst:.2f} at worst"

    def close(self):
        for s in self.shards.values():
            s.close()
        self.shards.clear()
