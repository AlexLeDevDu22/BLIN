"""One machine, all the validators of the subnet, and none of them is its master.

A machine calls every validator that has an address on chain, and works for all of them at once: it holds its layers one time, and each
validator has some of the places of its line, for its own users and its own audits. If one stops, only its own questions stop.

What a machine holds is decided by two thirds of the stake (blin/council.py). It reads the stakes on chain by itself, and loads nothing else than
what the signatures say, whoever asks. Two exceptions, which move nobody that works:

    a trial      a machine without a place may be measured by a validator, one at a time
    alone        a validator that has two thirds of the stake by itself needs no other signature
"""

import asyncio
import time

from bittensor.sp_core import Keypair

from blin.council import digest, enough, obey

LEAVE_S = 60  # the validators of a line that has changed have so long to finish what they do on the old one
TRIAL_S = 600  # a speed test waits so long for the one before it
AWAY_S = 540  # a validator that has not been connected for so long does not count any more: a little before the others say so (blin/assembly.py)
REDO_S = 30  # and an audit for the text that another one has computed again


def signed(who: str, data: bytes, sig: str) -> bool:
    """Whether this validator signed it. Validators have sr25519 keys."""
    try:
        return Keypair(ss58_address=who, crypto_type=1).verify(data, bytes.fromhex(sig))
    except (ValueError, TypeError):
        return False


class Seat:
    """The connection to a validator."""

    def __init__(self, peers=None, who: str | None = None):
        self.peers, self.who, self.replies = peers, who, asyncio.Queue()


class Machine:
    """What the connections of a machine share. run(fn, *args): where it computes, one thing after the other."""

    def __init__(self, net: str, id: str, holder, run, drop=lambda seat: None):
        self.net, self.id, self.holder, self.run, self.drop = net, id, holder, run, drop
        self.members: dict[str, int] = {}  # stakes of the validators, read on chain (blin/miner.py)
        self.there, self.away, self.start = set(), {}, time.monotonic()  # those that are connected, and since when the others are not
        self.no, self.what = (0, -1), None  # the last order, and what it says
        self.grants: dict[Seat, tuple[str, int, int]] = {}  # validator -> (the line it is for, its first place, how many)
        self.held = None  # what is loaded
        self.to: str | None = None  # the model whose network it was sent to, "" for the main one
        self.redoing: Seat | None = None  # whose audit has a text computed again
        self.lock, self.changed = asyncio.Lock(), asyncio.Event()

    @property
    def stakes(self) -> dict[str, int]:
        """Those that count: a validator that has been away for long does not, or the largest one would stop the network with it."""
        now = time.monotonic()
        return {who: s for who, s in self.members.items() if who in self.there or now - self.away.get(who, self.start) < AWAY_S}

    def gone(self, seat: "Seat"):
        """Its connection is over."""
        self.there.discard(seat.who)
        self.away[seat.who] = time.monotonic()
        self.leave(seat)

    async def until(self, free, limit: float) -> bool:
        end = time.monotonic() + limit
        while not free():
            self.changed.clear()
            try:
                await asyncio.wait_for(self.changed.wait(), max(end - time.monotonic(), 0.0))
            except TimeoutError:
                return free()
        return True

    def leave(self, seat: Seat):
        """A validator goes, or is about to get other places: what it had in them is forgotten."""
        self.drop(seat)
        _, first, many = self.grants.pop(seat, (None, 0, 0))
        for seq in range(first, first + many):
            self.run(self.holder.reset, seq, False)
        if self.redoing is seat:
            self.redoing = None
        self.changed.set()

    def mine(self, seat: Seat, h: dict) -> bool:
        """Puts a pass in the places of its validator. False: it has none there."""
        if "seq" not in h:
            return True
        _, first, many = self.grants.get(seat, (None, 0, 0))
        if type(h["seq"]) is not int or not 0 <= h["seq"] < many:
            return False
        h["seq"] += first
        return True

    def ordered(self, seat: Seat, h: dict) -> tuple[tuple[int, int], dict]:
        """The order that goes with a request, once checked: (its number, what it says)."""
        no, what = obey(self.net, h["order"], self.id, self.no, self.stakes, signed)
        if [self.id, h["l0"], h["l1"]] not in what.get("parts", ()) or what["seats"].get(seat.who, (0, 0))[1] != h["n_seq"]:
            raise PermissionError("this is not what two thirds of the stake decided")
        return no, what

    async def assign(self, seat: Seat, h: dict) -> dict | None:
        """What a validator asks this machine to hold, and says it holds for it."""
        self.leave(seat)
        if h["l0"] is None:
            if h.get("order"):  # another model needs it: it goes there once it has let go of what it holds (blin/miner.py)
                (height, _), what = obey(self.net, h["order"], self.id, self.no, self.stakes, signed)
                if "go" in what:
                    self.no, self.to = (height + 1, -1), what["go"]  # the same order will not do twice
                    return None
            async with self.lock:
                if not self.grants and self.held:  # nobody needs it any more
                    self.held = None
                    await self.run(self.holder.load, None, None, None, None)
            return None
        ask = [h["model"], h["quant"], h["l0"], h["l1"]]
        if h.get("order"):
            no, what = self.ordered(seat, h)
            self.no, self.what, like = no, what, what["as"]
            (first, many), slots, mark = what["seats"][seat.who], what["slots"], digest(what)
            want = like["model"], like["quant"], h["l0"], h["l1"], like["ctx"] * slots, slots, [c for c in like["cuts"] if h["l0"] < c < h["l1"]], like["keeps"]
            if [like["model"], like["quant"]] != ask[:2]:
                raise PermissionError("this is not the model that two thirds of the stake decided")
        else:
            first, many = 0, h["n_seq"]
            want = *ask, h.get("n_ctx", 4096), many, list(h.get("marks", ())), h.get("keeps", "float16")
            mark = seat.who if enough(self.stakes.get(seat.who, 0), sum(self.stakes.values())) else f"trial {seat.who}"
        trial = mark.startswith("trial")
        free = lambda: all(m == mark for m, *_ in self.grants.values())
        while True:
            if trial and any(not m.startswith("trial") for m, *_ in self.grants.values()):
                raise PermissionError("this machine has a place, which two thirds of the stake decided")
            if not await self.until(free, TRIAL_S if trial else LEAVE_S):
                if trial:
                    raise TimeoutError("another validator has been measuring this machine for too long")
                for o in [o for o, (m, *_) in self.grants.items() if m != mark]:  # they had their time
                    self.leave(o)
            async with self.lock:
                if not free():
                    continue
                if h.get("order") and self.no > no and digest(self.what) != mark:
                    raise PermissionError("an old order")
                if self.held != want:
                    self.held = None
                    await self.run(self.holder.load, *want)
                    self.held = want
                self.grants[seat] = mark, first, many
                return {**self.holder.info, "n_seq": many}

    async def redo(self, seat: Seat, h: dict):
        """A text is computed again for an audit piece by piece, in the one place kept for that: the pieces of two texts must not mix."""
        await self.until(lambda: self.redoing in (None, seat), REDO_S)
        self.redoing = seat if h["pos"] + h["n"] < h.get("of", 0) else None
        self.changed.set()
