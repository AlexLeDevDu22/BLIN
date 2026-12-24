"""How long a device takes for a pass of its shard: the times measured on a real one (scripts/calibrate.py), in
blin/calibration, scaled to its speed. gpu and cpu: a model that reads all its weights for each token. moe: a mixture of
experts, here a layer of DeepSeek V4 Flash at its true size on a GPU, experts drawn at random. The router expects these
times of a device before it has measured its own. The simulated devices take them, in Docker (blin/worker.py, Slow) and
on a virtual clock (scripts/bench.py).

A pass is not n times one token: the weights are read from memory once for all its tokens. On a Raspberry Pi 5, four
tokens cost a quarter more than one.
"""

import json
from pathlib import Path

import numpy as np

CALIBRATIONS = Path(__file__).parent / "calibration"
SLOW_MS = 0.7  # a device of speed factor 1 takes this long for one token through one layer; a Raspberry Pi 5 is 4
DRAFTED = 2.1  # words that a pass with drafts makes, on our questions (docs/MEASURES.md)
READ = 3, 1.4  # tokens of the question for each pass of the answer, with drafts and without: in scripts/bench.py, 156 tokens for 60 passes


def _grid(points: dict[int, float], v: float) -> float:
    """Straight lines between the measured sizes. Beyond them, the slope from the first to the last: that of the last two says
    little (a chip computes 16 rows at a time, the 17th costs it as much as ten others)."""
    xs = sorted(points)
    if v <= xs[0]:
        return points[xs[0]]
    if v > xs[-1]:
        return points[xs[-1]] + (points[xs[-1]] - points[xs[0]]) / max(xs[-1] - xs[0], 1) * (v - xs[-1])
    i = int(np.searchsorted(xs, v))
    a, b = xs[i - 1], xs[i]
    return points[a] + (points[b] - points[a]) * (v - a) / (b - a)


class Timing:
    def __init__(self, like: str, slow: float | None = None):
        """like: a file of blin/calibration. slow: the device's speed factor (None: as fast as the real one)."""
        self.like, c = like, json.loads((CALIBRATIONS / f"{like}.json").read_text())
        points = lambda d: {int(k): v for k, v in d.items()}
        self.unit_ms = c["layer_ms"]["1"]
        self.scale = 1.0 if slow is None else slow * SLOW_MS / c["unit_ms"]
        self.layer = {1: points(c["layer_ms"])}  # sequences in the pass -> tokens of each -> ms per layer
        for key, ms in c["batch_ms"].items():
            b, n = map(int, key.split("x"))
            self.layer.setdefault(b, {})[n] = ms
        self.base, self.head, self.draft = points(c["base_ms"]), points(c["head_ms"]), points(c["draft_ms"])
        _, self.lone, end, _ = self.typical(3, 3, 3)  # how many times longer a request takes alone than among three
        self.end = round(end)  # the output head and the drafts, in layers

    def typical(self, tokens: int, drafts: int, together: int) -> tuple[float, float, float, float]:
        """What the planner needs to know of a device whose passes carry `tokens` tokens, the last shard proposing
        `drafts` more, with `together` requests computed at once when its line is full: the time of a layer for one of
        these requests and, in times of it, a request alone, the head, and the question to read for each pass."""
        b, per = together, lambda b, layers, last: self.pass_ms(
            layers, [tokens] * b, b * tokens * last, [drafts] * b * last) / b
        layer, lone = per(b, 100, 0) / 100, per(1, 100, 0) / 100
        return layer, lone / layer, (per(b, 1, 1) - per(b, 1, 0)) / layer, READ[not drafts] * self.layer_ms(128) / 128 / layer

    def usual(self, drafts: bool, together: int) -> tuple[float, float, float, float]:
        """The typical pass of a full line. drafts: its model can draft. It does so only if the words this brings are worth the
        time it takes from the others: three words cost 1.4 times one in a model that reads all its weights for each, 2.4 times
        in a mixture of experts, where each word wakes its own."""
        plain, more = self.typical(1, 0, together), self.typical(3, 3, together)
        return more if drafts and more[0] < DRAFTED * plain[0] else plain

    def layer_ms(self, n: int, b: int = 1) -> float:
        """One layer, for b sequences of n tokens each."""
        if b in self.layer and n <= max(self.layer[b]):
            return self.scale * _grid(self.layer[b], n)
        if b == 1 or n > max(self.layer[2]):  # long texts: only the number of tokens counts
            return self.scale * _grid(self.layer[1], n * b)
        return self.scale * _grid({k: _grid(self.layer[k], n) for k in self.layer}, b)

    def pass_ms(self, layers: int, sizes: list[int], outputs: int = 0, drafts: list[int] = ()) -> float:
        """A pass of sequences of `sizes` tokens through `layers` layers, then the scores of `outputs` tokens, then
        drafts: how many each sequence proposes. Sequences of different lengths are computed one length at a time."""
        ms = sum(layers * self.layer_ms(n, sizes.count(n)) + self.scale * _grid(self.base, n) for n in set(sizes))
        if outputs:
            ms += self.scale * _grid(self.head, outputs)
        for i in range(max(drafts, default=0)):
            ms += self.scale * _grid(self.draft, sum(d > i for d in drafts))
        return ms
