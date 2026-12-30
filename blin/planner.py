"""Who computes what: the validator splits the model across the connected machines.

A line is one copy of the model spread over a few machines. Every shard holds several sequences, so a line carries
several requests at once, like an assembly line: while one machine computes a pass of request A, the next computes a
pass of request B (a pass: a token and a few drafts of the next ones).

    work      w = (layers + head) * unit_ms           head: the output head and the drafts, in layers
    batch     B(b) = O + w * (lone + (b - 1) * (3 - lone) / 2)       b requests computed together: 1 takes w * lone, 3 take 3 w
    question  r = layers * unit_ms * read             its share of the reading of the question, for each pass
    link      l = bytes sent on * kb_ms               its rows on its own connection
    alone     L = sum(w * lone + l + rtt)             a pass of a request that has the line for itself
    stage     c = max(w + O, l)                       the slowest machine

Capacity X(S), passes per second with S requests: what arrives while a machine computes is computed together next, so
at X passes per second it finds b = max(1, X * B(b)) requests each time, and a request stays B(b) + r + a part of the
batch under way (WAIT). By Little's law S = X * (sum of all the times of a pass), solved for X (curve). On 36 lines of
1 to 20 machines with 1 to 128 requests, run by the real router and worker loop on a virtual clock (scripts/capacity.py),
X is 1.12 times what the line makes, within 22 %: from 1.24 times with one request to 0.88 with 128.

Cutting (fill): every machine of a line should take the same time per pass, so each gets as many layers as it computes
in c ms, among those that fit in its memory, and c is the smallest that holds the whole model. Then a machine is busy
almost all the time and earns about its own speed, whoever its line-mates are. A cut falls only where the model can be
cut (blin/engines.py, model_profile). The end of the line, with the output head and the drafts, goes to one of the
fastest machines, the token table to one with room to spare. A line carries as many requests as fit in the memory its
machines have left, as long as a full line is not more than CROWD times slower than an empty one.

Grouping: who shares a line with whom hardly changes what the network makes in all, but changes a lot what one user
gets: fast machines together make an express line. A plan is worth its capacity times the square root of the speed its
users see, 1 / (L + R): they wait for their question to be read as well (R = sum of r). They take the fastest lines
first, and the load can be anything from nothing to full: the capacity between the shares x and x + dx, lines sorted by
L + R, is used when the load is above x, and counts 2 (1 - x) dx. All of it is multiplied by the share of the machines
that have work: one waits only if it would cost the network more than its share, because a machine without work earns
nothing and leaves, and the network loses a spare.

Finding the best groups is NP-hard (bin covering). The search starts from machines sorted by speed, each line closed as
soon as it holds the model, then changes one or two lines at a time at random, and keeps what makes the plan better:
swap two machines, move one, or deal the machines of two lines again. The draw is fixed: the same machines give the
same plan. A large network is planned a few lines at a time (windows).
"""

import math
import random
from bisect import bisect_right
from dataclasses import dataclass
from functools import cache
from itertools import accumulate

import numpy as np

from blin.engines import sampled
from blin.wire import row_bytes

HEAD_UNITS = 16  # pay for the output head and the drafts of Qwen3.5-0.8B, in layers: what they cost (14 to 18 layers, on a GPU or a
# CPU). Another model has its own (blin/engines.py, head_units): 1 for a giant, 3 if it drafts
SLOTS, MAX_SLOTS = 8, 128  # requests a machine always has room for, and the most a line carries at once: one is left for a user
CTX_PER_SEQ = 1024  # tokens per request, prompt and answer: what each slot's memory is sized for
CROWD = 2.0  # a pass on a full line takes at most this many times what it takes alone, if the line has more than SLOTS requests
ENOUGH = 0.9  # and at least as many requests as make this share of what SLOTS of them make
WAIT = 0.25  # share of a batch that a pass waits for before its own, on a machine that never stops
O_MS = 0.8  # fixed device cost of a hop (framing, Python), part of every stage
STARTS = 12  # shuffled plans the search also starts from
ROWS = 6, 2.4  # rows that cross a cut for each pass of a full line: a token, two drafts if it makes them (blin/timing.py, usual), and
# its share of the question
TRIES = 60  # changes tried for each machine of a plan
DEAL, SWAP = .15, .6  # share of the tries that deal two lines again; below SWAP, the others swap two machines, above they move one
SEARCH_MAX = 16  # devices up to which the plan is searched as a whole, from several starts
WINDOW = 32  # devices planned together in a large network, at least four lines of them
REDRAW_GAIN = 1.10  # what drawing the lines of a window again must bring: its devices stop to load other layers
LASTS_S = 3600  # what a line must load before it works counts against it, out of this time
DRIFT_GAIN = 1.25  # a line at work is cut again when the times of its devices have changed so much that it gains this


@dataclass(frozen=True)
class Device:
    id: str
    mem_mib: float  # memory this device gives to BLIN
    unit_ms: float  # time one layer takes of it for a pass of a request, on a full line
    rtt_ms: float = 0.0  # fixed cost of each hop: network round trip, engine overhead
    lone: float = 1.0  # how many times longer it is for a request alone, computed with no other
    head: float = HEAD_UNITS  # what the output head and the drafts cost it, in layers
    read: float = 0.0  # what reading the question adds to each pass of a request, in times of unit_ms
    kb_ms: float = 0.0  # time of one more KB that it sends on
    at: tuple[float, ...] = ()  # where it is on the network, the validator at the centre: a ms between two devices is one of round trip
    mib_ms: float = 0.0  # time to load one more MiB of layers
    port: bool = False  # whether the device before it can hand it its states directly (blin/links.py)
    disk_mib: float = math.inf  # room for models on its disk

    def ms(self, l0: int, l1: int, n_layer: int) -> float:
        """Its work for a pass of a request through layers [l0, l1)."""
        return (l1 - l0 + self.head * (l1 == n_layer)) * self.unit_ms


def units(l0: int, l1: int, n_layer: int, head: int = HEAD_UNITS) -> int:
    """Work of a shard, in layers: what a miner is paid for per generated token."""
    return (l1 - l0) + (head if l1 == n_layer else 0)


class Shape:
    """A model as the planner sees it, for lines of `slots` requests: sums over its layers, and where it can be cut."""

    def __init__(self, prof: dict, slots: int):
        n, each = prof["n_layer"], (slots + 1) / prof["n_seq"]  # one more text: the one that an audit has it compute again (Holder.again)
        self.n, self.slots, self.overhead = n, slots, prof["overhead_mib"]
        # and the numbers that it keeps between its layers, for the audits (blin/links.py, Told)
        told = [len(sampled(0, CTX_PER_SEQ)) * row_bytes("float16", cut or ()) / 2**20 for cut in prof["cuts"]]
        self.mem = [0.0, *accumulate(w + c * each + t * slots for w, c, t in zip(prof["layer_mib"], prof["ctx_mib"], told))]
        self.embed, self.head = prof["embed_mib"], prof["head_mib"] + prof["head_ctx_mib"] * each
        self.whole, self.table = self.mem[-1] + self.embed + self.head, prof.get("table_mib", 0)
        self.ends = [l for l in range(1, n) if prof["cuts"][l] is not None] + [n]  # where a shard may end
        self.down = [0] * (n + 1)  # the last of them up to each layer
        for a, b in zip(self.ends, [*self.ends[1:], n + 1]):
            self.down[a:b] = [a] * (b - a)


def shape(prof: dict, slots: int) -> Shape:
    known = prof.setdefault("shapes", {})
    if slots not in known:
        known[slots] = Shape(prof, slots)
    return known[slots]


@cache
def row_kb(parts: tuple) -> float:
    return row_bytes("int8", parts) / 1024


def link_ms(d: Device, l1: int, prof: dict) -> float:
    """What a pass takes of its connection: the rows it sends on."""
    return d.kb_ms * ROWS[bool(prof["moe"] or not prof["head_ctx_mib"])] * row_kb(tuple(prof["cuts"][l1])) if d.kb_ms and l1 < prof["n_layer"] else 0.0


def shortcut_ms(a: Device, b: Device) -> float:
    """What a pass saves when a hands its states straight to b: the way through the validator, less the way between them. What
    each one takes to reach the network at all is the same both ways."""
    if not b.port or not a.at or not b.at:
        return 0.0
    return min(math.hypot(*a.at) + math.hypot(*b.at) - math.dist(a.at, b.at), a.rtt_ms + b.rtt_ms) / 2  # where it is and rtt_ms are two measures


def net_ms(chain) -> float:
    """What a pass spends on the network, besides the time its bytes take."""
    return sum(d.rtt_ms for d, _, _ in chain) - sum(shortcut_ms(x[0], y[0]) for x, y in zip(chain, chain[1:]))


def chain_ms(chain: list[tuple[Device, int, int]], prof: dict) -> float:
    """Latency L of a line: a pass of a request alone on it, compute and network."""
    return net_ms(chain) + sum(d.ms(a, b, prof["n_layer"]) * d.lone + link_ms(d, b, prof) for d, a, b in chain)


def stage_ms(chain, prof: dict) -> float:
    """Bottleneck c of a line: its slowest stage."""
    return max(max(d.ms(a, b, prof["n_layer"]) + O_MS, link_ms(d, b, prof)) for d, a, b in chain)


_LOAD = 1 - np.geomspace(1, 1e-3, 48)[:, None]  # shares of the most that a line can make, closer and closer to it


def curve(chain, prof: dict) -> tuple[np.ndarray, np.ndarray]:
    """(requests on the line, passes per ms that they make of it), from an empty line to a full one."""
    n = prof["n_layer"]
    w, lone, r, link = np.array([(d.ms(a, b, n), d.lone, (b - a) * d.unit_ms * d.read, link_ms(d, b, prof)) for d, a, b in chain]).T
    more = w * (3 - lone) / 2  # time of one more request in a batch
    fixed = w * lone - more + O_MS
    X = _LOAD / max((more + r).max(), link.max(), 1e-9)
    b = np.maximum(1, X * fixed / (1 - X * (more + r)))
    busy = np.minimum(1, X * (fixed / b + more + r))
    stay = (fixed + more * b) * (1 + WAIT * busy) + r
    line = link / np.maximum(1 - X * link, 1e-3)  # rows wait for one another on a connection
    return (X * (net_ms(chain) + (stay + line).sum(1, keepdims=True)))[:, 0], X[:, 0]


def pass_ms(chain, prof: dict, requests):
    """Time of a pass of each of the requests that share a line, for one or several numbers of them."""
    s, X = curve(chain, prof)
    return requests / np.interp(requests, s, X)


def capacity(chain, prof: dict, requests: int = SLOTS) -> float:
    """Passes per second of a line that carries so many requests."""
    return float(1000 * requests / pass_ms(chain, prof, requests))


def begins(d: Device, table: float) -> bool:
    """Whether a device can hold the first layers of a model, whose machine reads a table of so many MiB on its disk, next to them."""
    return not table or d.disk_mib - d.mem_mib >= table


def shard_mib(prof: dict, l0: int, l1: int, slots: int) -> float:
    """Memory of a shard with room for `slots` requests, on top of its working memory (overhead_mib)."""
    m = shape(prof, slots)
    return m.mem[l1] - m.mem[l0] + (l0 == 0) * m.embed + (l1 == m.n) * m.head


def places(chain, prof: dict, slots: int = SLOTS) -> int:
    """Requests that a line had better carry: more keep its machines busy, too many make everyone wait. The memory of a machine
    leaves room for `slots` of them; a short line of large machines is at its best with fewer."""
    many = np.arange(1, MAX_SLOTS + 1)
    each = pass_ms(chain, prof, many)
    good = each <= CROWD * chain_ms(chain, prof)
    few = max(int(many[many / each >= ENOUGH * slots / each[slots - 1]][0]), 2)
    return max(int(many[good][-1]) if good.any() else 0, few)


def line_slots(chain, prof: dict, slots: int = SLOTS) -> int:
    """Requests a line carries at once: as many as it had better, if they fit in the memory its devices have left."""
    if slots <= 1:
        return 1
    fits = lambda s: all(shard_mib(prof, a, b, s) + prof["overhead_mib"] <= d.mem_mib for d, a, b in chain)
    hi = places(chain, prof, slots)
    lo = min(slots, hi)
    while lo < hi:  # memory grows with every request
        mid = (lo + hi + 1) // 2
        lo, hi = (mid, hi) if fits(mid) else (lo, mid - 1)
    return lo


def depth(c: float, L: float, slots: int = SLOTS) -> int:
    """Requests a line keeps in flight: enough to cover its latency, one slot always left for a user."""
    return max(1, min(slots - 1, math.ceil(L / c)))


def line_value(chain, prof: dict, slots: int = SLOTS) -> tuple[float, float]:
    """(what a pass of a request alone takes, its share of the reading of the question included, capacity) of a line."""
    question = sum((b - a) * d.unit_ms * d.read for d, a, b in chain)
    return chain_ms(chain, prof) + question, capacity(chain, prof, line_slots(chain, prof, slots))


def worth(lines: list[tuple[float, float]], at_work: float, slots: int = SLOTS) -> float:
    """What a plan is worth (see above), from the latency and the capacity of its lines and the share of the devices
    that have work."""
    total = sum(X for _, X in lines)
    if slots <= 1 or not total:
        return round(total, 6)
    speed = x = 0.0
    for L, X in sorted(lines):
        speed += 1000 / L * X / total * (2 - 2 * x - X / total)
        x += X / total
    return round(total * math.sqrt(speed) * at_work, 6)


def held(lines) -> set:
    """What the devices of these lines have loaded."""
    return {(d.id, a, b) for c in lines for d, a, b in c if d}


def ready(chain, prof: dict, at_work) -> float:
    """Share of the next hour that a line works: it first waits for the devices that have other layers to load."""
    load = max((sum(prof["layer_mib"][a:b]) * d.mib_ms for d, a, b in chain if (d.id, a, b) not in at_work), default=0.0)
    return max(1 - load / 1000 / LASTS_S, 0.1)


def value(p, prof: dict, slots: int = SLOTS, at_work=()) -> float:
    used, lines = sum(map(len, p[0])), [(*line_value(c, prof, slots), ready(c, prof, at_work)) for c in p[0]]
    return worth([(L, X * r) for L, X, r in lines], used / max(used + len(p[1]), 1), slots)


def fill(order: list[Device], m: Shape, under: float = math.inf) -> tuple[float, list[int]] | None:
    """Where to cut the model for these machines, in this order, so that the longest stage is as short as possible: (that
    stage, the cuts). None if the model does not fit, or if no stage is shorter than `under`."""
    n, g, mem, down = m.n, len(order), m.mem, m.down
    if g > len(m.ends) or not begins(order[0], m.table):
        return None
    room = [d.mem_mib - m.overhead for d in order]
    room[0] -= m.embed
    room[-1] -= m.head
    unit = [d.unit_ms * (1 + d.read) for d in order]  # of a layer: its passes, and its share of the questions
    tail, most = order[-1].head * order[-1].unit_ms, m.ends[len(m.ends) - g:]  # each leaves some to those after it

    def cuts(c, end):  # each takes as many layers as it computes in c ms, the last one in `end` with the end of the model
        at, longest = [0], 0.0
        for i, u in enumerate(unit):
            a, ms = at[-1], c if i < g - 1 else end - tail
            b = min(most[i], bisect_right(mem, mem[a] + room[i]) - 1, a + int(min(ms / u, 1e6) + 1e-9))
            b = down[b] if b > a else a
            if b <= a:
                return None
            at.append(b)
            if i < g - 1:
                longest = max(longest, (b - a) * u)
        return (longest, tail + (at[-1] - at[-2]) * unit[-1], at) if at[-1] == n else None

    under *= 1 - 1e-6
    if min(room) < 0 or not (best := cuts(under, under)):
        return None

    def shorten(best, lo, end=None):  # stages are made of whole layers: a few steps are enough
        while (c := best[0] if end else max(best[:2])) > lo * 1.02:
            mid = min((lo + c) / 2, lo * 1.25)
            if found := cuts(mid, end or mid):
                best = found
            else:
                lo = mid
        return best

    ideal = lambda layers, unit: max(layers / sum(1 / u for u in unit), max(unit)) * (1 - 1e-6)
    best = shorten(best, max(ideal(n + tail / unit[-1], unit), (tail + unit[-1]) * (1 - 1e-6)))
    rest, end, at = best
    if end > rest and g > 1:  # the end of the model sets the pace: the others share the layers left as well as they can
        rest, end, at = shorten(best, ideal(at[-2], unit[:-1]), end)
    return max(rest, end), at


def ends(group: list[Device], m: Shape, tries: int = 4) -> tuple[float, list] | None:
    """The best cut of a model over a group, whatever its order: which machine holds the token table, which one ends the
    line. (its longest stage, the chain)"""
    if len(group) == 1:
        found = fill(group, m)
        return found and (found[0], [(group[0], 0, m.n)])
    each, best, c = m.mem[-1] / m.n, None, math.inf
    unit = lambda d: d.unit_ms * (1 + d.read)
    sand = (m.n + min(d.head for d in group)) / sum(1 / unit(d) for d in group)  # the stage if layers were as fine as sand
    spare = lambda d: d.mem_mib - min(sand / unit(d), m.n) * each  # memory left once it holds the layers of its speed
    for last in sorted(group, key=lambda d: d.head * d.unit_ms)[:tries]:
        for first in sorted((d for d in group if d is not last and begins(d, m.table)), key=spare, reverse=True)[:tries]:
            order = [first, *(d for d in group if d is not first and d is not last), last]
            if found := fill(order, m, c):
                (c, at), best = found, order
    return best and (c, [(d, a, b) for d, a, b in zip(best, at, at[1:])])


def nearest(line: list[Device]) -> list[Device]:
    """The same devices, each as near as can be to the one before it, between the same first and last ones."""
    at, port = np.array([d.at or (0.0,) * 3 for d in line]), np.array([d.port and bool(d.at) for d in line])
    far = np.linalg.norm(at, axis=1)
    save = ((far[:, None] + far - np.linalg.norm(at[:, None] - at, axis=2)) * port[:, None] * port).tolist()  # as shortcut_ms, twice
    path, todo, better = [0], list(range(1, len(line) - 1)), True
    while todo:
        path.append(max(todo, key=save[path[-1]].__getitem__))
        todo.remove(path[-1])
    path.append(len(line) - 1)
    while better:  # 2-opt: turns a part of the way round when that makes it shorter
        better = False
        for i in range(1, len(path) - 2):
            for j in range(i + 1, len(path) - 1):
                w, x, y, z = path[i - 1], path[i], path[j], path[j + 1]
                if save[w][y] + save[x][z] > save[w][x] + save[y][z] + 1e-6:
                    path[i:j + 1], better = path[i:j + 1][::-1], True
    return [line[i] for i in path]


def balance(group: list[Device], prof: dict, slots: int = SLOTS):
    """Splits the model over one group so that every stage takes about the same time. Returns the chain with the best
    capacity, or None if the group cannot hold the model."""
    m, room = shape(prof, slots), sum(d.mem_mib - prof["overhead_mib"] for d in group)
    if room < m.whole or not (found := ends(group, m)):
        return None
    c, line = found
    near = len(group) > 2 and any(d.port and d.at for d in group)  # they can hand their states to each other: the order counts
    good = lambda c, s=slots: capacity(c, prof, s) / math.sqrt(chain_ms(c, prof)) if near else capacity(c, prof, s)
    if near and (other := fill(order := nearest([d for d, _, _ in line]), m)):
        other = [(d, a, b) for d, a, b in zip(order, other[1], other[1][1:])]
        line = max(line, other, key=good)
    lines, s = [line], places(line, prof, slots) if slots > 1 else 1
    while s > slots:  # more requests take memory from the layers: how many of them pays best?
        if near:
            order = [d for d, _, _ in line]
            found = fill(order, shape(prof, s))
            found = found and (found[0], [(d, a, b) for d, a, b in zip(order, found[1], found[1][1:])])
        else:
            found = room >= shape(prof, s).whole and ends(group, shape(prof, s))
        if found:
            lines.append(found[1])
            if found[0] <= 1.01 * c:
                break
        s = max(slots, s * 4 // 5)
    return max(lines, key=lambda c: (good(c, line_slots(c, prof, slots)), -chain_ms(c, prof))) if lines[1:] else line


def gather(devices: list[Device], prof: dict, slots: int = SLOTS):
    """Lines made of the devices in the order given, each closed as soon as it holds the model: by the smallest of the next
    ones that completes it, so that the larger ones start another line."""
    m, pool, chains, group = shape(prof, slots), list(devices), [], []
    need = m.whole
    have = 0.0
    while pool:
        room = lambda d: d.mem_mib - m.overhead
        d = min((d for d in pool[:WINDOW] if have + room(d) >= need), key=room, default=pool[0])
        pool.remove(d)
        group.append(d)
        have += max(room(d), 0.0)
        if have >= need and (line := balance(group, prof, slots)):
            chains.append(line)
            group, have = [], 0.0
    return chains, group


class Search:
    """Looks for better groups: changes one or two lines at a time, at random, and keeps what makes the plan better."""

    def __init__(self, devices: list[Device], prof: dict, slots: int, at_work=(), seed: int = 0):
        self.at_work = at_work  # what the devices have loaded (held)
        self.devices = sorted(devices, key=lambda d: (d.unit_ms, d.id))  # a group is a set of places in this list
        self.at = {d.id: i for i, d in enumerate(self.devices)}
        self.prof, self.slots, self.rng, self.known = prof, slots, random.Random(seed), {}

    def line(self, group: frozenset):
        """(the chain of a group, what it brings), None if it cannot hold the model."""
        if group not in self.known:
            c = balance([self.devices[i] for i in sorted(group)], self.prof, self.slots)
            self.known[group] = c and self.weigh(c)
        return self.known[group]

    def weigh(self, chain):
        L, X = line_value(chain, self.prof, self.slots)
        return chain, (L, X * ready(chain, self.prof, self.at_work))

    def learn(self, chain) -> frozenset:
        """The group of a line made elsewhere: in another order, its devices may not have held the model."""
        g = frozenset(self.at[d.id] for d, _, _ in chain)
        if not self.known.get(g):
            self.known[g] = self.weigh(chain)
        return g

    def improve(self, p, tries: int, only_idle: bool = False):
        """A better plan than this one, found in so many tries. only_idle: just gives work to the devices that have none."""
        at, rng = self.at, self.rng
        groups, idle = [self.learn(c) for c in p[0]], frozenset(at[d.id] for d in p[1])
        count = max(sum(map(len, groups)) + len(idle), 1)
        score = lambda groups, idle: worth([self.line(g)[1] for g in groups], 1 - len(idle) / count, self.slots)
        best = score(groups, idle)
        for _ in range(tries):
            if only_idle and not idle:
                break
            sets = [idle, frozenset(), *groups]  # the machines without work, and an empty set: a line of its own
            i, j, kind = 0 if only_idle else rng.randrange(len(sets)), rng.randrange(rng.random() > .1, len(sets)), rng.random()
            a, b = sets[i], sets[j]
            if not a or i == j:
                continue
            new, rest = [], frozenset() if 0 in (i, j) else idle
            if kind < DEAL:  # deal the machines of both again
                both = sorted(a | b)
                rng.shuffle(both)
                chains, left = gather([self.devices[k] for k in both], self.prof, self.slots)
                new, rest = [self.learn(c) for c in chains], rest.union(at[d.id] for d in left)
            else:  # swap two machines, or move one
                d, e = rng.choice(sorted(a)), {rng.choice(sorted(b))} if b and kind < SWAP else set()
                for k, g in ((i, a - {d} | e), (j, b - e | {d})):
                    if k and self.line(g):
                        new.append(g)
                    else:
                        rest |= g  # a line that can no longer hold the model waits
            kept = [g for k, g in enumerate(groups, 2) if k not in (i, j)] + new
            if (w := score(kept, rest)) > best + 1e-9:
                best, groups, idle = w, kept, rest
        return [self.known[g][0] for g in groups], [self.devices[i] for i in sorted(idle)]


def by_speed(devices, prof, slots, express: bool):
    """Devices sorted by speed, and grouped until a group can hold the model. express: those that can hold it alone do."""
    pool, chains = sorted(devices, key=lambda d: (d.unit_ms, d.id)), []
    if express:
        alone = {d.id: balance([d], prof, slots) for d in pool}
        chains, pool = [c for c in alone.values() if c], [d for d in pool if not alone[d.id]]
    more, idle = gather(pool, prof, slots)
    return chains + more, idle


def plan(devices: list[Device], prof: dict, slots: int = SLOTS, now=(), turn: int = 0, seed: int = 0):
    """Returns (chains, standby). A chain is a list of (device, l0, l1) covering layers [0, n_layer).
    now: the lines at work, None in the place of a device that left: moving their layers has a price (ready). turn: for a large
    network, a number that grows from one plan to the next. seed: of the draws. The same arguments give the same plan, on every computer
    (blin/council.py)."""
    if len(devices) > SEARCH_MAX:
        return windows(devices, prof, slots, now, turn, seed)
    search = Search(devices, prof, slots, at_work := held(now), seed)
    plans = [keep(devices, prof, slots, now)] if at_work else []
    plans += [by_speed(devices, prof, slots, express) for express in (True, False)]
    plans += [gather(search.rng.sample(search.devices, len(devices)), prof, slots) for _ in range(STARTS)]
    plans.sort(key=lambda p: -value(p, prof, slots, at_work))
    return max((search.improve(p, TRIES * len(devices)) for p in plans[:4]), key=lambda p: (value(p, prof, slots, at_work), -len(p[1])))


def keep(devices: list[Device], prof: dict, slots: int, now):
    """The lines at work, changed as little as possible: a line that lost a device goes on with others that take the layers it
    held, among those without work. Returns them, and the devices still without work."""
    by, chains, idle = {d.id: d for d in devices}, [], {d.id: d for d in devices}
    now = [[(d and by.get(d.id), a, b) for d, a, b in c] for c in now]
    for c in now:
        for d, _, _ in c:
            if d:
                idle.pop(d.id, None)
    for c in sorted(now, key=lambda c: -sum(d is not None for d, _, _ in c)):  # first those that miss the least
        s, whole = slots, []
        for d, a, b in c:
            if d:
                whole.append((d, a, b))
                continue
            fits = [x for x in idle.values() if shard_mib(prof, a, b, s) + prof["overhead_mib"] <= x.mem_mib and (a or begins(x, prof.get("table_mib", 0)))]
            if not fits:
                break
            d = min(fits, key=lambda x: x.ms(a, b, prof["n_layer"]) * (1 + x.read) + x.rtt_ms / 8)
            whole.append((d, a, b))
        else:
            chains.append(whole)
            for d, _, _ in whole:
                idle.pop(d.id, None)
            continue
        idle.update((d.id, d) for d, _, _ in c if d)  # nobody can: its devices are free
    return chains, list(idle.values())


def windows(devices: list[Device], prof: dict, slots: int, now, turn: int, seed: int = 0):
    """Plans a large network a few lines at a time, of about the same speed or near one another, so that the time of a change does
    not depend on its size. The first plan: each window is drawn, then neighbouring lines are improved together, twice, with windows half a
    window apart. From then on nothing moves but what must: devices without work take the place of those that left, make lines
    or join the ones of their window, and one window, each in turn, is drawn again if that is worth its devices loading other
    layers."""
    chains, idle = keep(devices, prof, slots, now)
    at_work = held(now)
    for i, c in enumerate(chains):
        line = balance([d for d, _, _ in c], prof, slots)
        if line and line_value(line, prof, slots)[1] > DRIFT_GAIN * line_value(c, prof, slots)[1]:
            chains[i] = line
    speed = lambda u: u.unit_ms if isinstance(u, Device) else sum(d.unit_ms for d, _, _ in u) / len(u)
    m = shape(prof, slots)
    team = len(devices) * m.mem[-1] / max(sum(d.mem_mib - m.overhead for d in devices), 1)  # devices of a line, more or less
    size = max(WINDOW, round(4 * team))

    def around(units):  # each one next to its neighbours on the network, from the farthest one on
        at = np.array([np.mean([d.at for d in ([u] if isinstance(u, Device) else [d for d, _, _ in u])], axis=0) for u in units])
        left, i, tour = np.ones(len(units), bool), int(np.linalg.norm(at, axis=1).argmax()), []
        for _ in units:
            tour.append(units[i])
            left[i] = False
            i = int(np.where(left, np.linalg.norm(at - at[i], axis=1), np.inf).argmin())
        return tour

    def cut(units, first=size, near=False):
        groups, left = [[]], first
        for u in around(units) if near and units else sorted(units, key=speed):
            many = 1 if isinstance(u, Device) else len(u)
            if many > left and groups[-1]:
                groups.append([])
                left = size
            groups[-1].append(u)
            left -= many
        return [([u for u in g if not isinstance(u, Device)], [u for u in g if isinstance(u, Device)]) for g in groups if g]

    def join(groups):
        return [c for g in groups for c in g[0]], [d for g in groups for d in g[1]]

    def better(g, **how):
        them = [d for c in g[0] for d, _, _ in c] + g[1]
        return Search(them, prof, slots, at_work, seed).improve(g, TRIES * len(them) // 2, **how)

    located = all(d.at for d in devices) and any(d.port for d in devices)
    if not chains:
        plans = []
        for near in (False, True)[:1 + located]:
            made, rest = join([draw(g[1], prof, slots, seed) for g in cut(idle, near=near)])
            for first in (size // 2, size):
                made, rest = join([better(g) for g in cut([*made, *rest], first, near)])
            plans.append((made, rest))
        best = max(plans, key=lambda p: value(p, prof, slots))
        return better(best) if len(devices) <= 8 * WINDOW else best  # then all the lines at once, while that takes a few seconds
    made, idle = join([draw(g[1], prof, slots, seed) for g in cut(idle)])
    chains, idle = join([better(g, only_idle=True) if g[1] else g for g in cut([*chains, *made, *idle])])
    turn, near = divmod(turn, 2) if located else (turn, False)  # neighbours by speed, then on the network
    groups = cut([*chains, *idle], size // 2 if turn % 2 else size, near)
    i = turn // 2 % len(groups)
    new = draw([d for c in groups[i][0] for d, _, _ in c] + groups[i][1], prof, slots, seed)
    if value(new, prof, slots, at_work) > REDRAW_GAIN * value(groups[i], prof, slots, at_work):
        groups[i] = new
    return join(groups)


def draw(devices: list[Device], prof: dict, slots: int, seed: int = 0):
    """The lines of a window, from nothing."""
    first = max((by_speed(devices, prof, slots, express) for express in (True, False)), key=lambda p: value(p, prof, slots))
    return Search(devices, prof, slots, seed=seed).improve(first, TRIES * len(devices) // 2)
