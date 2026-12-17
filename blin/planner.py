"""Who computes what: the validator splits the model across the connected devices.

A line is one copy of the model spread over a few devices. Every shard holds SLOTS sequences, so a
line carries several requests at once, like an assembly line: while the tablet computes a token of
request A, the Pi computes a token of request B. A line then makes one token every c ms, where c is
its slowest stage, and no longer one every L ms, its whole latency (compute plus every network hop):

    stage    s_i = units_i * unit_ms_i + O_MS        units = layers (+ HEAD_UNITS for the output head)
    line     c = max s_i      L = sum(units_i * unit_ms_i + rtt_i)
    depth    d = min(SLOTS - 1, ceil(L / c))          requests in flight that keep every stage busy
    capacity X = min(d * 1000 / L, 1000 / c)          tokens per second

So every device of a line should take the same time per token: each gets as many layers as fit in a
common stage time c, the smallest c for which the line holds the whole model (water-filling). Then
a device is busy almost all the time and earns about its own speed, 1000 / unit_ms layers per
second, whoever its line-mates are: a Pi is not left with the one layer a fast machine could spare.

Grouping (speed tiers): a device that can hold the whole model serves alone; the others, sorted by
speed, are grouped until a group can hold the model, so slow devices do not cap fast lines; a device
left over joins the line it speeds up most. The plan of version 0 (one request per line, fast
devices take as many layers as they can) is also built. These plans, and a few built from shuffled
devices, are then improved by moving or swapping one device at a time (improve). The best plan makes the most tokens per
second, each idle device counting as a loss of IDLE_COST: a device without work earns nothing and
leaves, and the network loses a spare. With slots=1 only version 0 is used.
"""

import math
import random
from dataclasses import dataclass

HEAD_UNITS = 10  # cost of the output head, in layers (measured: ~10 layers on a Mac, ~13 on a Pi)
OVERHEAD_MIB = 200  # per device: Python miner (~75 MiB) + blin-shard runtime and compute buffers
SLOTS = 6  # requests a line carries at once: up to 5 for validation, 1 always left for a user
CTX_PER_SEQ = 1024  # tokens per request, prompt and answer: what each slot's memory is sized for
O_MS = 0.8  # fixed device cost of a hop (framing, Python), part of every stage
IDLE_COST = 0.15  # share of the network's speed worth giving up to put one idle device to work
STARTS = 12  # shuffled plans the search also starts from: one device at a time, it can miss the best plan
SEARCH_MAX = 16  # shortcut: improve() tries every move, cubic in devices; search a sample beyond this many


@dataclass(frozen=True)
class Device:
    id: str
    mem_mib: float  # memory this device gives to BLIN
    unit_ms: float  # measured decode time of one layer, in ms per token
    rtt_ms: float = 0.0  # fixed cost of each hop: network round trip, engine overhead


def units(l0: int, l1: int, n_layer: int) -> int:
    """Work of a shard, in layers: what a miner is paid for per generated token."""
    return (l1 - l0) + (HEAD_UNITS if l1 == n_layer else 0)


def chain_ms(chain: list[tuple[Device, int, int]], n_layer: int) -> float:
    """Latency L of a line: time of one token of one request, compute plus a network hop per device."""
    return sum(d.rtt_ms + units(a, b, n_layer) * d.unit_ms for d, a, b in chain)


def stage_ms(chain, n_layer: int) -> float:
    """Bottleneck c of a line: its slowest stage."""
    return max(units(a, b, n_layer) * d.unit_ms for d, a, b in chain) + O_MS


def depth(c: float, L: float, slots: int = SLOTS) -> int:
    """Requests a line keeps in flight: enough to cover its latency, one slot always left for a user."""
    return max(1, min(slots - 1, math.ceil(L / c)))


def capacity(chain, n_layer: int, slots: int = SLOTS) -> float:
    """Tokens per second of a line kept at its depth."""
    c, L = stage_ms(chain, n_layer), chain_ms(chain, n_layer)
    if slots <= 1:
        return 1000 / L
    return min(depth(c, L, slots) * 1000 / L, 1000 / c)


def plan(devices: list[Device], prof: dict, slots: int = SLOTS):
    """Returns (chains, standby). A chain is a list of (device, l0, l1) covering layers [0, n_layer)."""
    n = prof["n_layer"]
    plans = [build(devices, prof, solo_first) for solo_first in (False, True)]
    if slots > 1:
        plans += [tiers(devices, prof, express, slots) for express in (True, False)]
    if slots > 1 and len(devices) <= SEARCH_MAX:
        rng = random.Random(0)
        plans += [gather(rng.sample(devices, len(devices)), prof) for _ in range(STARTS)]
        plans = [improve(p, prof, slots) for p in plans]
    return max(plans, key=lambda p: (value(p, n, slots), -len(p[1])))


def value(p, n_layer: int, slots: int) -> float:
    """What a plan is worth: its tokens per second, less IDLE_COST per idle device."""
    speed = sum(capacity(c, n_layer, slots) for c in p[0])
    return round(speed * (1 - IDLE_COST) ** len(p[1]) if slots > 1 else speed, 6)


def improve(p, prof: dict, slots: int):
    """Moves or swaps devices between lines (or with the idle ones) as long as the plan gets better."""
    n, lines = prof["n_layer"], {}  # group -> its balanced line, None if it cannot hold the model

    def line(group: frozenset):
        if group not in lines:
            lines[group] = balance(sorted(group, key=lambda d: (d.unit_ms, d.id)), prof) if group else None
        return lines[group]

    def worth(groups, idle):
        return value(([line(g) for g in groups], idle), n, slots)

    groups, idle = [frozenset(d for d, _, _ in c) for c in p[0]], frozenset(p[1])
    for g, c in zip(groups, p[0]):
        lines[g] = c
    best = worth(groups, idle)
    while True:
        sets, found = [*groups, frozenset(), idle], None  # an empty group: a line of its own; the last: idle
        for i, a in enumerate(sets):
            for d in a:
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
                        if (w := worth(kept, rest)) > best + 1e-6:
                            best, found = w, (kept, rest)
        if not found:
            return [line(g) for g in groups], sorted(idle, key=lambda d: d.unit_ms)
        groups, idle = found


def capper(prof: dict):
    # shortcut: the average layer cost; attention layers cost ~9 MiB more, absorbed by OVERHEAD_MIB
    per_layer = (sum(prof["layer_mib"]) + sum(prof["ctx_mib"])) / prof["n_layer"]

    def cap(d: Device, first=False, last=False) -> int:
        """Layers a device can hold, with the token table if first and the output head if last."""
        free = d.mem_mib - OVERHEAD_MIB - first * prof["embed_mib"] - last * prof["head_mib"]
        return int(free // per_layer)
    return cap


def balance(group: list[Device], prof: dict):
    """Splits the model over one group so that every stage takes about the same time: tries every
    choice of token-table and head holders, and for each finds the smallest stage time c that holds
    the model. Returns the chain with the smallest c, or None if the group cannot hold the model."""
    n, cap = prof["n_layer"], capper(prof)
    if len(group) > n:
        return None
    best = None
    for f in group:
        for h in group:
            if (f is h) != (len(group) == 1):
                continue
            caps = {d.id: cap(d, d is f, d is h) for d in group}
            if min(caps.values()) < 1 or sum(caps.values()) < n:
                continue

            def take(c):
                return {d.id: max(1, min(caps[d.id], int((c - O_MS) // d.unit_ms) - HEAD_UNITS * (d is h)))
                        for d in group}
            lo, hi = 0.0, (n + HEAD_UNITS + 1) * max(d.unit_ms for d in group) + O_MS  # + 1: float rounding
            for _ in range(40):
                mid = (lo + hi) / 2
                lo, hi = (lo, mid) if sum(take(mid).values()) >= n else (mid, hi)
            k = take(hi)
            if sum(k.values()) < n:
                continue
            for _ in range(sum(k.values()) - n):  # too many layers: trim the longest stage
                d = max((d for d in group if k[d.id] > 1), key=lambda d: (k[d.id] + HEAD_UNITS * (d is h)) * d.unit_ms)
                k[d.id] -= 1
            order = [f] + [d for d in group if d is not f and d is not h] + ([h] if h is not f else [])
            chain, a = [], 0
            for d in order:
                chain.append((d, a, a + k[d.id]))
                a += k[d.id]
            key = (stage_ms(chain, n), chain_ms(chain, n))
            if best is None or key < best[0]:
                best = (key, chain)
    return best and best[1]


def gather(devices: list[Device], prof: dict):
    """Lines made of the devices in the order given, each closed as soon as it holds the model."""
    chains, group = [], []
    for d in devices:
        group.append(d)
        if line := balance(group, prof):
            chains.append(line)
            group = []
    return chains, group


def tiers(devices: list[Device], prof: dict, express: bool, slots: int = SLOTS):
    """Speed tiers: whole-model devices alone (if express), then the others grouped by speed."""
    n, cap = prof["n_layer"], capper(prof)
    pool = sorted(devices, key=lambda d: d.unit_ms)
    chains = []
    if express:
        chains = [balance([d], prof) for d in pool if cap(d, True, True) >= n]
        pool = [d for d in pool if cap(d, True, True) < n]
    lines, group = gather(pool, prof)
    chains += lines
    standby = []
    for d in group:  # too few to make one more line: join the line they speed up most
        best, gain = None, 0.0
        for i, c in enumerate(chains):
            line = balance([x for x, _, _ in c] + [d], prof)
            if line and capacity(line, n, slots) - capacity(c, n, slots) > gain:
                best, gain = (i, line), capacity(line, n, slots) - capacity(c, n, slots)
        if best:
            chains[best[0]] = best[1]
        else:
            standby.append(d)
    return chains, standby


def build(devices: list[Device], prof: dict, solo_first: bool):
    """Version 0: the head on the fastest device, the layers to the fastest devices first, each taking
    as many as its memory allows. Best for one request per line, where latency is all that counts."""
    n, cap = prof["n_layer"], capper(prof)
    pool = sorted(devices, key=lambda d: d.unit_ms)
    chains = []
    if solo_first:
        chains = [[(d, 0, n)] for d in pool if cap(d, first=True, last=True) >= n]
        pool = [d for d in pool if cap(d, first=True, last=True) < n]
    while pool:
        head = next((d for d in pool if cap(d, last=True) >= 1), None)
        if head is None:
            break
        if cap(head, first=True, last=True) >= n:
            chains.append([(head, 0, n)])
            pool.remove(head)
            continue
        first = max((d for d in pool if d is not head and cap(d, first=True) >= 1),
                    key=lambda d: cap(d, first=True), default=None)
        if first is None:
            break
        count = {head.id: 1, first.id: 1}  # the first layer with the token table, the last with the head
        left = n - 2
        for d in pool:  # fastest first
            room = cap(d, first=d is first, last=d is head) - count.get(d.id, 0)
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
