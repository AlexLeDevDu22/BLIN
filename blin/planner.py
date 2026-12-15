"""Who computes what: the validator splits the model across the connected devices.

Rules, applied chain after chain until the remaining devices cannot hold the model once more:
  1. The output head goes to the fastest device that has room for it: it costs as much as about
     ten layers (MEASURES.md section 5), so it must not sit on a slow device.
  2. If that device can hold the whole model, it serves alone: no network hop is cheaper than one.
  3. Otherwise the token table goes to the device with the most spare memory, and the layers go to
     the fastest devices first, each taking as many as its memory allows.
The plan is built twice, once as above and once letting every device that can hold the whole model
serve alone first, and the plan that generates the most tokens per second wins: a big device is
best alone when the small ones can team up without it, and best in a team when they cannot.
Devices left over wait on standby, ready to replace a device that drops out.
"""

from dataclasses import dataclass

HEAD_UNITS = 10  # cost of the output head, in layers (measured: ~10 layers on a Mac, ~13 on a Pi)
OVERHEAD_MIB = 200  # per device: Python miner (~75 MiB) + blin-shard runtime and compute buffers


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
    """Estimated time per generated token of a chain: compute plus one network round trip per device."""
    return sum(d.rtt_ms + units(a, b, n_layer) * d.unit_ms for d, a, b in chain)


def plan(devices: list[Device], prof: dict) -> tuple[list[list[tuple[Device, int, int]]], list[Device]]:
    """Returns (chains, standby). A chain is a list of (device, l0, l1) covering layers [0, n_layer)."""
    n = prof["n_layer"]
    plans = [build(devices, prof, solo_first) for solo_first in (False, True)]
    return max(plans, key=lambda p: sum(1000 / chain_ms(c, n) for c in p[0]))


def build(devices: list[Device], prof: dict, solo_first: bool):
    n = prof["n_layer"]
    # shortcut: the average layer cost; attention layers cost ~9 MiB more, absorbed by OVERHEAD_MIB
    per_layer = (sum(prof["layer_mib"]) + sum(prof["ctx_mib"])) / n

    def cap(d: Device, first=False, last=False) -> int:
        free = d.mem_mib - OVERHEAD_MIB - first * prof["embed_mib"] - last * prof["head_mib"]
        return int(free // per_layer)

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
