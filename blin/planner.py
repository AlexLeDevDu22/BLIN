"""Who computes what: the validator splits the model across the connected devices.

A line is one copy of the model spread over a few devices. Every shard holds several sequences, so a
line carries several requests at once, like an assembly line: while the tablet computes a pass of
request A, the Pi computes a pass of request B (a pass: a token and a few drafts of the next ones).
A line has SLOTS of them, and more if its devices have memory left once they hold their layers: the
longer it is, the more requests it takes to keep every device busy.

    work     w_i = (layers_i + head_i) * unit_ms_i    head_i: the output head and the drafts, in layers
    stage    c = max w_i + O_MS                       the slowest device sets the pace of a full line
    alone    L = sum(w_i * lone_i + rtt_i)            a pass of a request that has the line for itself
    question R = sum(layers_i * unit_ms_i * read_i)   its share of the reading of the question
    full     T = W + Z + (S - 1) * c * W / (W + Z)    a pass when S requests go around (W = sum w_i, Z = sum rtt_i)
    capacity X = S / T                                passes per second

T is the balanced-job bound of a closed queueing network. Over the 65 ways to make lines of the six
simulated devices, X ranks them as the network itself does (correlation 0.99, scripts/bench.py).

Every device of a line should take the same time per pass: each gets as many layers as fit in a
common stage time c, the smallest c for which the line holds the whole model (water-filling). Then
a device is busy almost all the time and earns about its own speed, whoever its line-mates are: a Pi
is not left with the one layer a fast machine could spare.

Grouping: since each device works at its own pace anyway, who shares a line with whom hardly changes
what the network makes in all, but changes a lot what one user gets: fast devices together make an
express line. A plan is worth its capacity times the square root of the speed its users see, 1 / (L + R):
they wait for their question to be read as well, and a Raspberry Pi that writes nearly as fast as a laptop
reads six times more slowly. They take the fastest lines first, and the load can be anything from
nothing to full: the capacity between the shares x and x + dx, lines sorted by L + R, is used when the
load is above x, and counts 2 (1 - x) dx. All of it is multiplied by the share of the devices that have
work: one waits only if it would cost the network more than its share, because a device without work
earns nothing and leaves, and the network loses a spare.

The search starts from speed tiers (devices sorted by speed, grouped until a group can hold the
model), from the plan of version 0 (one request per line, fast devices take as many layers as they
can) and from shuffled devices, then moves or swaps one device at a time (improve). With slots=1
only version 0 is used.

A large network is planned WINDOW devices at a time (windows): the first plan is worth 99 % of a search
over all the devices at once, in a time that grows like their number, and keeping it good while devices
come and go takes the same time for a hundred devices as for a thousand.
"""

import math
import random
from dataclasses import dataclass

import numpy as np

HEAD_UNITS = 16  # pay for the output head and the drafts, in layers: what they cost (14 to 18 layers, on a GPU or a CPU)
OVERHEAD_MIB = 200  # per device: Python miner (~75 MiB) + blin-shard runtime and compute buffers
SLOTS, MAX_SLOTS = 8, 16  # requests a line carries at once, at least and at most: one is always left for a user
CTX_PER_SEQ = 1024  # tokens per request, prompt and answer: what each slot's memory is sized for
O_MS = 0.8  # fixed device cost of a hop (framing, Python), part of every stage
STARTS = 12  # shuffled plans the search also starts from: one device at a time, it can miss the best plan
SEARCH_MAX = 16  # devices up to which the plan is searched from every start; beyond, the network is planned by windows
WINDOW = 32  # devices planned together in a large network
REDRAW_GAIN = 1.10  # what drawing the lines of a window again must bring: its devices stop to load other layers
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

    def ms(self, l0: int, l1: int, n_layer: int) -> float:
        """Its work for a pass of a request through layers [l0, l1)."""
        return (l1 - l0 + self.head * (l1 == n_layer)) * self.unit_ms


def units(l0: int, l1: int, n_layer: int) -> int:
    """Work of a shard, in layers: what a miner is paid for per generated token."""
    return (l1 - l0) + (HEAD_UNITS if l1 == n_layer else 0)


def chain_ms(chain: list[tuple[Device, int, int]], n_layer: int) -> float:
    """Latency L of a line: a pass of a request alone on it, compute plus a network hop per device."""
    return sum(d.rtt_ms + d.ms(a, b, n_layer) * d.lone for d, a, b in chain)


def stage_ms(chain, n_layer: int) -> float:
    """Bottleneck c of a line: its slowest stage."""
    return max(d.ms(a, b, n_layer) for d, a, b in chain) + O_MS


def shard_mib(prof: dict, l0: int, l1: int, slots: int) -> float:
    """Memory of a shard with room for `slots` requests, on top of OVERHEAD_MIB."""
    last = l1 == prof["n_layer"]
    per_slot = (sum(prof["ctx_mib"][l0:l1]) + last * prof["head_ctx_mib"]) / prof["n_seq"]
    return sum(prof["layer_mib"][l0:l1]) + (l0 == 0) * prof["embed_mib"] + last * prof["head_mib"] + slots * per_slot


def line_slots(chain, prof: dict, slots: int = SLOTS) -> int:
    """Requests a line can carry at once: what fits in the memory its devices have left."""
    fits = lambda s: all(shard_mib(prof, a, b, s) + OVERHEAD_MIB <= d.mem_mib for d, a, b in chain)
    return next((s for s in range(MAX_SLOTS, slots, -1) if fits(s)), slots) if slots > 1 else 1


def depth(c: float, L: float, slots: int = SLOTS) -> int:
    """Requests a line keeps in flight: enough to cover its latency, one slot always left for a user."""
    return max(1, min(slots - 1, math.ceil(L / c)))


def round_trip(work, stage, trips, alone, requests):
    """Time of a pass of each of the requests that share a line (T above)."""
    return np.maximum(alone, work + trips + (requests - 1) * stage * work / (work + trips))


def pass_ms(chain, n_layer: int, requests: int) -> float:
    work, trips = sum(d.ms(a, b, n_layer) for d, a, b in chain), sum(d.rtt_ms for d, _, _ in chain)
    return float(round_trip(work, stage_ms(chain, n_layer), trips, chain_ms(chain, n_layer), requests))


def capacity(chain, n_layer: int, slots: int = SLOTS) -> float:
    """Passes per second of a full line."""
    return 1000 * slots / pass_ms(chain, n_layer, slots)


def plan(devices: list[Device], prof: dict, slots: int = SLOTS, now=(), turn: int = 0):
    """Returns (chains, standby). A chain is a list of (device, l0, l1) covering layers [0, n_layer).
    For a large network, now: the lines at work; turn: a number that grows from one plan to the next."""
    if slots > 1 and len(devices) > SEARCH_MAX:
        return windows(devices, prof, slots, now, turn)
    plans = [build(devices, prof, solo_first, slots) for solo_first in (False, True)]
    if slots > 1:
        plans += [tiers(devices, prof, express, slots) for express in (True, False)]
    if slots > 1:
        rng = random.Random(0)
        plans += [gather(rng.sample(devices, len(devices)), prof, slots) for _ in range(STARTS)]
        plans = [improve(p, prof, slots) for p in plans]
    return max(plans, key=lambda p: (value(p, prof, slots), -len(p[1])))


def line_value(chain, prof: dict, slots: int = SLOTS) -> tuple[float, float]:
    """(what a pass of a request alone takes, its share of the reading of the question included, capacity) of a line."""
    n = prof["n_layer"]
    question = sum((b - a) * d.unit_ms * d.read for d, a, b in chain)
    return chain_ms(chain, n) + question, capacity(chain, n, line_slots(chain, prof, slots))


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


def value(p, prof: dict, slots: int = SLOTS) -> float:
    used = sum(map(len, p[0]))
    return worth([line_value(c, prof, slots) for c in p[0]], used / max(used + len(p[1]), 1), slots)


def windows(devices: list[Device], prof: dict, slots: int, now, turn: int):
    """Plans a large network WINDOW devices at a time, of about the same speed, so that the time of a change does not
    depend on its size. The first plan: each window is drawn, then neighbouring lines are improved together, twice, with
    windows half a window apart. From then on nothing moves but what must: devices without work make lines or join the ones
    of their window, and one window, each in turn, is drawn again if that is worth its devices loading other layers."""
    by = {d.id: d for d in devices}
    chains = [[(by[d.id], a, b) for d, a, b in c] for c in now if all(d.id in by for d, _, _ in c)]
    for i, c in enumerate(chains):
        line = balance([d for d, _, _ in c], prof, slots)
        if line and line_value(line, prof, slots)[1] > DRIFT_GAIN * line_value(c, prof, slots)[1]:
            chains[i] = line
    taken = {d.id for c in chains for d, _, _ in c}
    idle = [d for d in devices if d.id not in taken]
    speed = lambda u: u.unit_ms if isinstance(u, Device) else sum(d.unit_ms for d, _, _ in u) / len(u)

    def cut(units, first=WINDOW):
        groups, left = [[]], first
        for u in sorted(units, key=speed):
            size = 1 if isinstance(u, Device) else len(u)
            if size > left and groups[-1]:
                groups.append([])
                left = WINDOW
            groups[-1].append(u)
            left -= size
        return [([u for u in g if not isinstance(u, Device)], [u for u in g if isinstance(u, Device)]) for g in groups if g]

    def join(groups):
        return [c for g in groups for c in g[0]], [d for g in groups for d in g[1]]

    made, idle = join([draw(g, prof, slots) for g in cut(idle)])
    if not chains:
        for size in (WINDOW // 2, WINDOW):
            made, idle = join([improve(g, prof, slots) for g in cut([*made, *idle], size)])
        return made, idle
    chains, idle = join([improve(g, prof, slots, only_idle=True) if g[1] else g for g in cut([*chains, *made, *idle])])
    groups = cut([*chains, *idle], WINDOW // 2 if turn % 2 else WINDOW)
    i = turn // 2 % len(groups)
    groups[i] = draw(groups[i], prof, slots)
    return join(groups)


def draw(p, prof: dict, slots: int):
    """The lines of a window drawn from nothing, if they are worth it."""
    devices = [d for c in p[0] for d, _, _ in c] + p[1]
    new = improve(max((tiers(devices, prof, express, slots) for express in (True, False)), key=lambda q: value(q, prof, slots)),
                  prof, slots)
    return new if value(new, prof, slots) > REDRAW_GAIN * value(p, prof, slots) else p


def improve(p, prof: dict, slots: int, only_idle: bool = False):
    """Moves or swaps devices between lines (or with the idle ones) as long as the plan gets better. only_idle: just gives
    work to the devices that have none."""
    lines = {}  # group -> its balanced line and what it brings, None if it cannot hold the model

    def line(group: frozenset):
        if group not in lines:
            c = balance(sorted(group, key=lambda d: (d.unit_ms, d.id)), prof, slots)
            lines[group] = c and (c, line_value(c, prof, slots))
        return lines[group]

    def score(groups, idle):
        return worth([line(g)[1] for g in groups], 1 - len(idle) / count, slots)

    groups, idle = [frozenset(d for d, _, _ in c) for c in p[0]], frozenset(p[1])
    count = max(sum(map(len, groups)) + len(idle), 1)
    for g, c in zip(groups, p[0]):
        lines[g] = c, line_value(c, prof, slots)
    best = score(groups, idle)
    while True:
        sets, found = [*groups, frozenset(), idle], None  # an empty group: a line of its own; the last: idle
        for i, a in enumerate(sets):
            for d in a if i == len(sets) - 1 or not only_idle else ():
                for j, b in enumerate(sets):
                    for e in (None, *(b if j > i else ())):  # move d from a to b, or swap it with e
                        if i == j:
                            continue
                        new = list(sets)
                        new[i], new[j] = a - {d} | ({e} if e else set()), b - {e} | {d}
                        kept, rest = [g for g in new[:-1] if g], new[-1]
                        broken = [g for g in kept if line(g) is None]
                        rest = rest.union(*broken)  # a line that can no longer hold the model waits
                        kept = [g for g in kept if g not in broken]
                        if (w := score(kept, rest)) > best + 1e-6:
                            best, found = w, (kept, rest)
        if not found:
            return [line(g)[0] for g in groups], sorted(idle, key=lambda d: d.unit_ms)
        groups, idle = found


def capper(prof: dict, slots):
    # shortcut: the average layer cost; attention layers cost ~9 MiB more, absorbed by OVERHEAD_MIB
    per_layer = (sum(prof["layer_mib"]) + sum(prof["ctx_mib"]) * slots / prof["n_seq"]) / prof["n_layer"]
    head = prof["head_mib"] + prof["head_ctx_mib"] * slots / prof["n_seq"]

    def cap(mem_mib, first=False, last=False):
        """Layers that fit in this memory for `slots` requests, with the token table if first and the output head if last."""
        return (mem_mib - OVERHEAD_MIB - first * prof["embed_mib"] - last * head) // per_layer
    return cap


def balance(group: list[Device], prof: dict, slots: int = SLOTS):
    """Splits the model over one group so that every stage takes about the same time: tries every
    choice of token-table and head holders, and every number of requests (more of them take memory from
    the layers), all at once in arrays. Returns the chain with the best capacity, or None if the group
    cannot hold the model."""
    n, g = prof["n_layer"], len(group)
    ends = [(f, h) for f in range(g) for h in range(g) if (f == h) == (g == 1)]
    s = np.arange(slots, MAX_SLOTS + 1) if slots > 1 else np.ones(1)
    s, (f, h) = np.repeat(s, len(ends)), np.tile(np.array(ends).T, len(s))
    cap, me = capper(prof, s[:, None]), np.arange(g)
    caps = cap(np.array([d.mem_mib for d in group]), f[:, None] == me, h[:, None] == me)
    fits = (caps.min(1) >= 1) & (caps.sum(1) >= n)
    if g > n or not fits.any():
        return None
    s, f, h, caps = s[fits], f[fits], h[fits], caps[fits]
    unit, rtt, lone = (np.array([getattr(d, k) for d in group]) for k in ("unit_ms", "rtt_ms", "lone"))
    head = (h[:, None] == me) * np.array([d.head for d in group])
    # water-filling: one layer each, then the n - g layers that make the shortest stages
    layers, count = np.ones(caps.shape, int), np.arange(2, n + 1)
    if n > g:
        stage = np.where(count <= caps[..., None], (count + head[..., None]) * unit[:, None], np.inf)
        longest = np.partition(stage.reshape(len(s), -1), n - g - 1)[:, n - g - 1, None]
        layers += (stage <= longest[..., None]).sum(2)
        tie = (stage == longest[..., None]).any(2)  # equal stages: one layer too many for some of them
        layers -= tie & (tie.cumsum(1) <= layers.sum(1, keepdims=True) - n)
    ms = (layers + head) * unit
    alone, work = rtt.sum() + (ms * lone).sum(1), ms.sum(1)
    X = s / round_trip(work, ms.max(1) + O_MS, rtt.sum(), alone, s)
    i = np.lexsort((alone, -X.round(9)))[0]
    f, h = int(f[i]), int(h[i])
    chain, a = [], 0
    for j in [f] + [j for j in range(g) if j not in (f, h)] + [h] * (h != f):
        chain.append((group[j], a, a + int(layers[i, j])))
        a += int(layers[i, j])
    return chain


def gather(devices: list[Device], prof: dict, slots: int = SLOTS):
    """Lines made of the devices in the order given, each closed as soon as it holds the model."""
    chains, group = [], []
    for d in devices:
        group.append(d)
        if line := balance(group, prof, slots):
            chains.append(line)
            group = []
    return chains, group


def tiers(devices: list[Device], prof: dict, express: bool, slots: int = SLOTS):
    """Speed tiers: whole-model devices alone (if express), then the others grouped by speed."""
    n, cap = prof["n_layer"], capper(prof, slots)
    pool = sorted(devices, key=lambda d: d.unit_ms)
    chains = []
    if express:
        chains = [balance([d], prof, slots) for d in pool if cap(d.mem_mib, True, True) >= n]
        pool = [d for d in pool if cap(d.mem_mib, True, True) < n]
    lines, group = gather(pool, prof, slots)
    chains += lines
    standby = []
    for d in group:  # too few to make one more line: join the line they speed up most
        best, gain = None, 0.0
        for i, c in enumerate(chains):
            line = balance([x for x, _, _ in c] + [d], prof, slots)
            if line and (more := line_value(line, prof, slots)[1] - line_value(c, prof, slots)[1]) > gain:
                best, gain = (i, line), more
        if best:
            chains[best[0]] = best[1]
        else:
            standby.append(d)
    return chains, standby


def build(devices: list[Device], prof: dict, solo_first: bool, slots: int):
    """Version 0: the head on the fastest device, the layers to the fastest devices first, each taking
    as many as its memory allows. Best for one request per line, where latency is all that counts."""
    n, cap = prof["n_layer"], capper(prof, slots)
    pool = sorted(devices, key=lambda d: d.unit_ms)
    chains = []
    if solo_first:
        chains = [[(d, 0, n)] for d in pool if cap(d.mem_mib, first=True, last=True) >= n]
        pool = [d for d in pool if cap(d.mem_mib, first=True, last=True) < n]
    while pool:
        head = next((d for d in pool if cap(d.mem_mib, last=True) >= 1), None)
        if head is None:
            break
        if cap(head.mem_mib, first=True, last=True) >= n:
            chains.append([(head, 0, n)])
            pool.remove(head)
            continue
        first = max((d for d in pool if d is not head and cap(d.mem_mib, first=True) >= 1),
                    key=lambda d: cap(d.mem_mib, first=True), default=None)
        if first is None:
            break
        count = {head.id: 1, first.id: 1}  # the first layer with the token table, the last with the head
        left = n - 2
        for d in pool:  # fastest first
            room = int(cap(d.mem_mib, first=d is first, last=d is head)) - count.get(d.id, 0)
            take = min(max(room, 0), left)
            if take:
                count[d.id] = count.get(d.id, 0) + take
                left -= take
            if not left:
                break
        if left:
            break  # the remaining devices cannot hold one more copy of the model
        order = [first] + [d for d in pool if d.id in count and d not in (first, head)] + [head]
        chain, a = [], 0
        for d in order:
            chain.append((d, a, a + count[d.id]))
            a += count[d.id]
        chains.append(chain)
        pool = [d for d in pool if d.id not in count]
    return chains, pool
