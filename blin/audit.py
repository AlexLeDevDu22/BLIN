"""Audits: the validator computes a part of a miner's work again, on its own copy of the model.

What is checked is drawn at random among all the work the audit will pay for, once it is done (Validator.owe), then one
layer of the miner (Validator.piece). With each pass a miner told the digest of what it had between its layers (blin/links.py):
it cannot tell what will be drawn, nor change what it told, so it must compute everything honestly. A miner that
does not tell it is checked on all its layers.

Tolerances, measured on Qwen3.5-0.8B Q8_0 (docs/MEASURES.md):
  hidden states (relative error of a call), honest GPU vs CPU over 16,000 calls: 1.8 % typically, 4.5 % in
  one call of a thousand, and rare lone spikes (12 % at worst seen, always a single odd token): one spike
  proves nothing, so spikes are counted. Cheats: one layer skipped 24 %, all 71 %.
  output head (largest logit error on the top 20 tokens), honest GPU vs CPU over 12,500 calls: 0.97 at
  worst per call, 0.05-0.18 as a request median.
Lighter weights make errors as small as those of an honest chip: 6-bit ones 1.5 to 6 %, 4-bit ones 4 to 26 %. What
gives them away is that they push every token the same way (shared), where a chip rounds each one its own way. In 99 audits
of 100 on the validator's own questions (scripts/calibrate_audit.py):
  shared error of a single layer: honest 0.09 % at most, 6-bit weights 0.33 % at least; of several: 0.59 % and 1.03 %
  output head, median spread of the error: honest 0.031 at most (one layer) to 0.084 (the whole model), 6-bit 0.045 to 0.143 at least
"""

import random
from typing import NamedTuple

import numpy as np

from blin.engines import TOP_K, LlamaCppShard, Spec, sampled
from blin.links import SUMS, digest
from blin.weights import about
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
LIGHT_SUMS = 0.004  # the same for the sums that a miner tells of every token: those whose numbers it does not tell are computed alike
LIGHT_SPREAD = lambda layers: 0.045 + 0.003 * layers if layers > 1 else 0.038  # median, over the words of a last shard, of the spread of the error
SURE = 2.0  # times LIGHT_SHARED: no text we found brings an honest device to half of it
# With weights of 4 bits or fewer, chips differ more, each one with its own code for these formats: the last layer of an honest device
# scatters the scores by 0.058 at most, against 0.198 at least with 3-bit weights instead of 4 (scripts/calibrate_audit.py --weights)
COARSE = 3.0  # times the three limits above, for these weights
FINE = {0, 1, 7, 8, 9, 16, 17, 18, 32}  # general.file_type of the others: 32, 16, 8, 6 and 5 bits


class Inside(NamedTuple):
    """What a device said it had before and after the layers that an audit looks at, when it served the request. The sums, for every
    token: it did the work for all of them. The numbers, for some (sampled): it did it with the right weights."""
    layers: int  # that it held
    before: tuple  # what they take that its other layers made: () if there are none before
    sums_before: np.ndarray | None
    after: bool  # whether it has others after them. If not, what came out of them is in the calls
    sums_after: np.ndarray | None = None
    rows: np.ndarray | None = None  # the numbers after these layers, for these tokens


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


def runs(places: list[int]) -> list[tuple[int, int]]:
    """The ranges that these numbers make, in order."""
    ends = [i for i in range(1, len(places)) if places[i] != places[i - 1] + 1]
    return [(some[0], some[-1] + 1) for some in (places[a:b] for a, b in zip([0, *ends], [*ends, len(places)]))]


def sums(parts: list[np.ndarray]) -> np.ndarray:
    """A digest of numbers, token by token (blin/links.py, summed)."""
    return np.hstack([v.reshape(len(v), SUMS, -1).sum(-1) if v.shape[1] % SUMS == 0 else v for v in parts])


def split(rows: np.ndarray, parts: tuple) -> list[np.ndarray]:
    """Part by part: a large one would hide the errors of a small one."""
    return np.split(rows, np.cumsum([p.width for p in parts])[:-1], axis=1)


def held(calls: list, n: int) -> np.ndarray:
    """What a miner was given for the first n tokens of a text, from its passes: each one overwrites the drafts that
    were refused in the one before."""
    parts = [(pos, read(x)) for pos, x, *_ in calls]
    text = np.zeros((n, *parts[0][1].shape[1:]), parts[0][1].dtype)
    for pos, x in parts:
        text[pos:pos + len(x)] = x[:max(n - pos, 0)]
    return text


class Auditor:
    """The validator's own copy of the model, on its CPU: one for all the devices, since it can compute any of its layers."""

    def __init__(self, gguf: str, threads: int = 2):
        self.gguf, self.threads, self.engine = gguf, threads, None
        self.loose = COARSE if gguf and about(gguf).get("general.file_type", 0) not in FINE else 1.0
        self.found = None, []  # the last text whose hidden states it computed, and these

    def layers(self, l0: int, l1: int) -> LlamaCppShard:
        """The engine, about to compute these layers, with an empty memory."""
        if self.engine and self.engine.p.poll() is not None:  # it died: no reason for the next audits to fail as well
            self.engine = None
        self.engine = self.engine or LlamaCppShard(self.gguf, 0, -1, gpu_layers=0, threads=self.threads)
        self.engine.select(l0, l1)
        return self.engine

    def hidden(self, l0: int, l1: int, x: np.ndarray) -> list[np.ndarray]:
        """What these layers make of this text, part by part. Kept: who has to tell it before it sees the miner's computes it once."""
        if self.found[0] != (what := (l0, l1, digest(x.tobytes()))):
            ref = self.layers(l0, l1)
            self.found = what, split(ref.forward(0, 0, x, "h"), ref.gives)
        return self.found[1]

    def told(self, l0: int, l1: int, calls: list) -> tuple[np.ndarray, np.ndarray]:
        """What an auditor finds after these layers, from the texts alone, and what there was of it before them (0: nothing): whoever does
        not compute can only guess the first from the second (blin/second.py). calls: [(pos, x, ...)]."""
        calls = [(pos, read(x)) for pos, x, *_ in calls]
        x = held(calls, calls[-1][0] + len(calls[-1][1]))
        ref, found = self.layers(l0, l1), sums(self.hidden(l0, l1, x)).astype(np.float32)
        same = lambda p: (p.name.rpartition("-")[0], p.width)  # "l_out-4" enters layer 5, which makes "l_out-5" of it
        came = dict(zip(map(same, ref.takes), split(x, ref.takes))) if x.ndim == 2 else {}
        return found, sums([came.get(same(p), np.zeros((len(x), p.width))) for p in ref.gives]).astype(np.float32)

    def replay(self, l0: int, l1: int, calls: list, inside: Inside | None = None) -> tuple[bool, str, dict]:
        """calls: [(pos, x, out, y, check)] in order, as the miner received and answered them. y None: a pass of an
        earlier answer of the conversation, whose text the miner still held. inside: these are only some of the layers of the miner, and
        this is what it said it had around them. Returns (ok, explanation, sample): the sample is a few of the numbers
        compared, to show them, with "light" if the only fault is what lighter weights look like.

        The text is computed in one go, a lot faster than the miner could, pass by pass. Two things are not judged, which
        change the speed of a line and never its answer: what followed a draft that was refused, and the drafts proposed."""
        calls = [(pos, read(x), out, y, check) for pos, x, out, y, check, *_ in calls]
        ends = [c[0] for c in calls[1:]] + [calls[-1][0] + len(calls[-1][1])]  # the next pass starts where drafts were refused
        done = [(*c, end) for c, end in zip(calls, ends) if c[3] is not None]
        ref, x, layers, verdicts = self.layers(l0, l1), held(calls, ends[-1]), inside.layers if inside else l1 - l0, []
        if inside and inside.before:
            given = dict(zip((p.name for p in ref.takes), split(x, ref.takes)))
            verdicts.append(self.same(inside.sums_before, [given[p.name] for p in inside.before], f"before layer {l0}"))
        if inside and inside.after:
            want = self.hidden(l0, l1, x)
            verdicts.append(self.same(inside.sums_after, want, f"after layer {l1 - 1}"))
            return self.worst(verdicts + [self.judge("h", l1 - l0, [(i, row[None], found[i:i + 1]) for i, row in zip(sampled(0, len(x)).tolist(), sent)])
                               for sent, found in zip(split(inside.rows, ref.gives), want)])
        if done[0][2] == "h":
            want = self.hidden(l0, l1, x)
            calls = [(pos, split(read(y)[:end - pos], ref.gives), end) for pos, _, _, y, _, end in done]
            for k, found in enumerate(want):
                verdicts.append(self.judge("h", layers, [(pos, y[k], found[pos:end]) for pos, y, end in calls]))
                if inside:  # their input is exact
                    verdicts.append(self.judge("h", l1 - l0, [(i, y[k][i - pos:i - pos + 1], found[i:i + 1])
                                                              for pos, y, end in calls for i in sampled(pos, end - pos).tolist()]))
            return self.worst(verdicts)
        # the scores each token of the answer was chosen from, one position after the other: a block of them, at random
        rows = [(pos + len(x) - 1 - check + i, row) for pos, x, out, y, check, _ in done if check >= 0
                for i, row in enumerate(Spec.read(y).topk if out == "s" else [y])]
        first = BLOCK * RNG.randrange(-(-len(rows) // BLOCK))
        block = rows[min(first, max(len(rows) - BLOCK, 0)):][:BLOCK]  # the last block is a whole one as well
        exact = [r for r in rows if len(sampled(r[0], 1))] if inside else []  # those whose input is
        exact = sorted(RNG.sample(exact, min(len(exact), BLOCK)), key=lambda r: r[0])
        want, at = {}, 0
        for a, b in runs(sorted({pos for pos, _ in block + exact})):
            want[a] = ref.forward(0, at, x[at:a + 1], "l")
            want |= zip(range(a + 1, b), ref.forward(0, a + 1, x[a + 1:b], "a") if b > a + 1 else [])
            at = b
        verdicts += [self.judge(done[0][2], n, [(pos, row, want[pos]) for pos, row in some]) for n, some in ((layers, block), (l1 - l0, exact)) if some]
        return self.worst(verdicts)

    def same(self, sent: np.ndarray, found: list[np.ndarray], where: str) -> tuple[bool, str, dict]:
        """Whether the sums that a miner told of what it had there are those of what the auditor found, part by part."""
        want = sums(found)
        size, sent = np.sqrt((want ** 2).mean(0)) + 1e-9, sent[:len(want)]
        off, why = np.median(np.abs(sent - want) / size) if np.isfinite(sent).all() else np.inf, f"what it said it had {where} is off by "
        if not off <= TOL_HIDDEN:
            return False, f"{why}{off:.1%} (tolerance {TOL_HIDDEN:.0%})", {}
        light, limit = shared(sent / size, want / size), LIGHT_SUMS * self.loose
        return light <= limit, f"{why}{light:.2%} the same way everywhere (tolerance {limit:.2%}), like lighter weights", {
            "sums": light} | ({"light": light <= SURE * limit} if light > limit else {})

    @staticmethod
    def worst(verdicts: list) -> tuple[bool, str, dict]:
        """Several looks at the same work: the first one that tells against it, a large error before a small one, or the last."""
        ok, why, seen = next((v for v in sorted(verdicts, key=lambda v: "light" in v[2]) if not v[0]), verdicts[-1])
        return ok, why, {k: max(v[2].get(k, 0.0) for v in verdicts) for k in ("shared", "sums", "spread") if any(k in v[2] for v in verdicts)} | seen

    def judge(self, out: str, layers: int, pairs: list) -> tuple[bool, str, dict]:
        """pairs: [(position, what the miner sent, what the auditor found)]."""
        errs, seen, alone = [], {}, None  # each answer by itself, then all together
        for pos, sent, found in pairs:
            ok, err, why = check_call(out, sent, found)
            seen = sample(out, sent, found) | {"calls": len(errs) + 1}
            if not ok:
                right = out != "h" and np.isfinite(err) and found.max() - found[int(sent[0])] <= TOL_TOP1_GAP
                if self.loose == 1 or alone or not right or len(pairs) < BLOCK // 2:
                    return False, f"position {pos}: {why}", seen
                alone = f"position {pos}, alone: {why}"  # an NVIDIA card did it for 2 words of 40 answers, with the right word first
            errs.append(err)
        med, worst = float(np.median(errs)), max(errs)
        if out == "h":
            seen["error"] = med
            over = sum(e > TOL_HIDDEN for e in errs)
            if med > TOL_HIDDEN or over > MAX_SPIKES(len(errs)):
                return False, f"hidden states differ by more than {TOL_HIDDEN:.0%} in {over} of {len(errs)} calls", seen
            sent, found = (np.concatenate(v) for v in list(zip(*pairs))[1:])
            n, limit = max(len(sent) // 64, 1), LIGHT_SHARED(layers) * self.loose
            seen["shared"] = max(map(shared, np.array_split(sent, n), np.array_split(found, n)))
            if seen["shared"] > limit:
                return False, (f"hidden states off by {med:.2%} (median), {seen['shared']:.2%} of it the same way everywhere "
                               f"(tolerance {limit:.2%}), like lighter weights"), seen | {"light": seen["shared"] <= SURE * limit}
            return True, f"{len(errs)} calls match: hidden states within {med:.2%} (median), {worst:.2%} at worst", seen
        if med > TOL_LOGIT_MEDIAN:
            return False, f"logits off by {med:.2f} in the median word (tolerance {TOL_LOGIT_MEDIAN})", seen
        if alone:
            return False, alone, seen | {"light": True}
        off = [row[TOP_K:2 * TOP_K] - found[row[:TOP_K].astype(int)] for _, row, found in pairs]
        seen["spread"], limit = float(np.median(np.std(off, axis=1))), LIGHT_SPREAD(layers) * self.loose
        if len(off) >= BLOCK // 2 and seen["spread"] > limit:
            return False, (f"logits scattered by {seen['spread']:.3f} around the right ones (tolerance {limit:.3f}), "
                           "like lighter weights"), seen | {"light": True}
        return True, f"{len(errs)} words match: logits within {med:.2f} (median), {worst:.2f} at worst", seen

    def close(self):
        if self.engine:
            self.engine.close()
        self.engine = None
