"""Paydays: why copying the weights of another validator earns less than checking the work.

On most subnets the ranking of the miners hardly moves. Hiding the weights for an hour (commit-reveal) then hides nothing: those of an
hour ago are still right, and a validator that copies them earns as much as one that works. Here the ranking hardly moves either, and
must not: a machine is paid for what it computes. So what each machine earns stays the same, and WHEN the chain pays it is drawn:

    a turn        TURN epochs of the chain (8 of 72 minutes on the testnet). It pays the work of the turn before, exactly
    the wheel     at each turn the machines are laid around a wheel in an order drawn at random, each on an arc as long as that work
    an epoch      pays the machines of one eighth of the wheel, drawn among those left, and next to nothing to the others

So the weights of an hour ago are now those of other machines: who writes them on chain is far from what the others write, and the
chain takes its dividends away (scripts/copiers.py plays it with the chain's rules). A machine loses nothing by it but time, and
gains nothing by leaving once it is paid: what it computes today is what the next turn pays.

No validator knows the payday alone. Each one has a secret for each epoch, and gives it only to those that have just proved that they compute
audits again themselves (blin/second.py, Records.prove). All the secrets together say which part of the wheel is paid (parts_of): the
council writes down beforehand which secrets count, by their digest, so that nobody can choose (blin/council.py, calendar).

A validator that runs alone keeps the wheel for itself (Paydays), and tells the payday of this epoch only to those that check it. It cannot
use it to favour anybody: over a turn each machine must have received the same, and each validator sees to it by itself (Due).

Nothing would be hidden if the chain showed the weights at once: there are paydays only where commit-reveal is on (common.epoch_no).
"""

import hashlib
import json
import random
from pathlib import Path

TURN = 8  # epochs. More hides better, and a machine waits longer for its pay
FLOOR = 0.05  # of its pay that a machine gets at every epoch: the chain drops the miner that earned the least at the last one
RNG = random.SystemRandom()


def around(some: list[tuple[str, float]]) -> dict[str, tuple[float, float]]:
    """The arc of each machine on the wheel, as long as what it is due."""
    total, at, arcs = sum(work for _, work in some), 0.0, {}
    for who, work in some:
        arcs[who] = at / total, (at := at + work) / total
    return arcs


def factors(arcs: dict[str, tuple[float, float]], n: int, parts: list[int]) -> dict[str, float]:
    """By how much what is due to each machine counts when these parts are paid, of a wheel cut in n."""
    paid = lambda a, b: sum(max(min(b, (p + 1) / n) - max(a, p / n), 0.0) for p in parts)
    return {who: FLOOR + (1 - FLOOR) * n * paid(a, b) / (b - a) for who, (a, b) in arcs.items()}


def parts_of(epoch: int, since: int, paid: dict[str, list[int]], secrets: list[str]) -> list[int]:
    """The parts of the wheel that this epoch pays: one of those that are left, drawn by all the secrets. The last epoch of a turn pays them all."""
    left = sorted({*range(TURN - since)} - {p for some in paid.values() for p in some})
    if epoch % TURN == TURN - 1 or not left:
        return left
    return [left[int(hashlib.sha256(json.dumps([epoch, sorted(secrets)]).encode()).hexdigest(), 16) % len(left)]]


def together(pay: dict, epoch: int, secrets: list[str]) -> tuple[list[int], dict[str, float]]:
    """(the parts of the wheel paid at this epoch, by how much what is due to each machine counts), from what the council wrote down."""
    mixed = sorted(pay["due"].items(), key=lambda x: hashlib.sha256(f"{pay['wheel']}{x[0]}".encode()).digest())
    parts = parts_of(epoch, pay["since"], {e: p for e, p in pay["paid"].items() if int(e) < epoch}, secrets)
    return parts, factors(around(mixed), TURN - pay["since"], parts)


class Paydays:
    """A validator that runs alone: the wheel."""

    def __init__(self, file: Path | None = None):
        self.turn, self.order, self.arcs, self.file = None, [], {}, file
        if file and file.exists():  # another wheel in the middle of a turn would pay some twice
            self.turn, self.order, self.arcs = json.loads(file.read_text())

    def draw(self, epoch: int, due: dict[str, float]):
        """The wheel of the turn of this epoch, for the epochs that it has left. due: what each machine did in the turn before."""
        self.turn, k = divmod(epoch, TURN)
        # the parts of the wheel come in any order: who is on two of them must not tell, once paid for one, that the other is next
        self.order = RNG.sample(range(TURN - k), TURN - k)
        some = [(who, work) for who, work in due.items() if work > 0]
        RNG.shuffle(some)
        self.arcs = around(some)
        if self.file:
            new = self.file.with_suffix(".new")
            new.write_text(json.dumps([self.turn, self.order, self.arcs]))
            new.replace(self.file)

    def now(self, epoch: int) -> dict[str, float]:
        """By how much what is due to each machine counts in this epoch: 1 on average over the turn. {}: nobody worked in the last one."""
        turn, k = divmod(epoch, TURN)
        if turn != self.turn:
            return {}
        return factors(self.arcs, len(self.order), [self.order[k - TURN]])


class Due:
    """Another validator's side: it applies the paydays it is told, and never more than its due to anybody over a turn. At the last
    epoch it gives each machine what is missing, whatever it is told."""

    def __init__(self, turn: int | None = None, given: dict | None = None):
        self.turn, self.given = turn, given or {}  # machine -> epoch of the turn -> what it was given

    def fair(self, epoch: int, told: dict[str, float]) -> dict[str, float]:
        turn, k = divmod(epoch, TURN)
        if turn != self.turn:
            self.turn, self.given = turn, {}
        out = {}
        for who, f in told.items():
            had = self.given.setdefault(who, {})
            had.pop(str(k), None)  # weights are written several times in an epoch, and the last ones count
            left = TURN - sum(had.values())
            out[who] = had[str(k)] = max(left if len(had) == TURN - 1 else min(float(f), left), 0.0)
        return out
