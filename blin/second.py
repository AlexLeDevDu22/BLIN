"""A second validator, which does not have to believe the first one.

One validator plans the network and measures the machines. For each of its audits it keeps the record for a while: what the machine
received, what it answered, the verdict, and what that audit paid. A second validator, anywhere, with its own key and its own copy
of the model:

    second > first    "what did you audit?"           the list: who, which layers, the verdict, the pay
    second > first    "show me this one"              it draws it itself. The first one signs nothing it could take back: the list came before
    second > first    "here is what I compute"        from what the machine received. Only then does it see what the machine answered
    second            compares the verdicts, and writes its own weights on chain

A miner counts for the second validator only if it has replayed some of its work itself since its last weights, and found it right. So
a verdict that is too kind, or a miner banned for nothing, shows on chain: the two validators no longer give the same weights, and Yuma
consensus cuts what the majority of the stake does not confirm.

Telling its own result before it sees the machine's is what a validator that only copies cannot do. It is the price of the payday of the
hour, without which its weights are far from those of the others (blin/paydays.py).

    python -m blin.second --wallet blin-devices --hotkey pi [--first https://address]
"""
import argparse
import asyncio
import json
import os
import random
import time
import urllib.error
import urllib.request
from collections import deque

import bittensor as bt
import numpy as np

from blin import common
from blin.audit import TOL_HIDDEN, Auditor, Inside
from blin.paydays import TURN, Due
from blin.wire import Packed, Part, pack, unpack

RECORDS = 32 * 1024 * 1024  # bytes of records that the first validator keeps, the last one whatever its size
POLL_S = 10
ALPHA = 0.3  # as the first one (validator.py)
SURE_S = 600  # how long a miner whose work was not right gets nothing, doubled each time
DTYPES = ("float16", "float32", "int32", "int64", "int8")
RNG = random.SystemRandom()
PROVED_S, PROOFS = 3600, 20  # to be told the payday: this many audits computed again in the last hour, or half of them if there were fewer.
# With several validators, that is for all the others together
GUESS = 0.25  # what a validator computed is this much closer to the right result, at least, than what the machine had received


# ---- a record as it travels: a JSON description, then the numbers. Nothing in it can run, whoever sent it -------------------------

def dump(v, out: list):
    if isinstance(v, np.ndarray):
        out.append(np.ascontiguousarray(v).tobytes())
        return {"#": "array", "dtype": v.dtype.name, "shape": v.shape, "n": len(out[-1])}
    if isinstance(v, Packed):
        out.append(v.data)
        return {"#": "packed", "dtype": v.dtype, "parts": dump(v.parts, out), "n": len(v.data)}
    if isinstance(v, Part):
        return {"#": "part", "of": [v.name, v.width]}
    if isinstance(v, Inside):
        return {"#": "inside", "of": [dump(x, out) for x in v]}
    if isinstance(v, (list, tuple)):
        return [dump(x, out) for x in v]
    return v.item() if isinstance(v, np.generic) else v


def load(d, data: bytes, at: list):
    if isinstance(d, list):
        return tuple(load(x, data, at) for x in d)
    if not isinstance(d, dict):
        return d
    if d["#"] == "part":
        return Part(str(d["of"][0]), int(d["of"][1]))
    if d["#"] == "inside":
        return Inside(*load(d["of"], data, at))
    if d["dtype"] not in DTYPES:
        raise ValueError(f"numbers of type {d['dtype']}")
    parts = load(d["parts"], data, at) if d["#"] == "packed" else ()
    a, at[0] = at[0], at[0] + d["n"]
    if d["n"] < 0 or at[0] > len(data):
        raise ValueError("a record cut short")
    if d["#"] == "packed":
        return Packed(data[a:at[0]], d["dtype"], parts)
    return np.frombuffer(data[a:at[0]], d["dtype"]).reshape(d["shape"])


def frame(v) -> bytes:
    out = []
    head = dump(v, out)
    return pack({"work": head}, b"".join(out))


def pack_work(work: tuple) -> bytes:
    """The arguments of Auditor.replay."""
    l0, l1, calls, *inside = work
    return frame([l0, l1, [c[:5] for c in calls], *inside])  # what follows is how the first validator got them


def question(work: tuple) -> bytes:
    """The same, without anything that the machine answered or told."""
    l0, l1, calls, *_ = work
    return frame([l0, l1, [c[:2] for c in calls]])


def answers(work: tuple, right: bool) -> bytes:
    """What the question left out, and whether the validator had computed it."""
    _, _, calls, *inside = work
    return frame([right, [c[2:5] for c in calls], *inside])


def whole(asked: tuple, told: tuple) -> tuple:
    (l0, l1, calls), (_, rest, *inside) = asked, told
    return l0, l1, [(*a, *b) for a, b in zip(calls, rest, strict=True)], *inside


def blind(work: tuple) -> bool:
    """Whether the result of these layers can be asked before the machine's is shown: hidden states. Not the scores of the words, of
    which an auditor only computes some, drawn at random."""
    return bool(work[3:] and work[3].after) or any(c[2] == "h" and c[3] is not None for c in work[2])


def computed(told, found: np.ndarray, before: np.ndarray) -> bool:
    """Whether a validator computed these layers: what it tells is what the first one found. A layer of a giant changes little to what
    enters it: whoever answers that, or anything made from it, is much further from the right result than another chip."""
    if not isinstance(told, np.ndarray) or told.shape != found.shape or not np.isfinite(told).all():
        return False
    off = lambda v: float(np.median(np.linalg.norm(v - found, axis=1) / (np.linalg.norm(found, axis=1) + 1e-9)))
    return off(told) <= min(TOL_HIDDEN, GUESS * off(before))


def unpack_work(frame: bytes) -> tuple:
    h, data = unpack(frame)
    return load(h["work"], data, [0])


def weigh(v) -> int:
    if isinstance(v, np.ndarray):
        return v.nbytes
    if isinstance(v, Packed):
        return len(v.data)
    return sum(map(weigh, v)) if isinstance(v, (list, tuple)) else 0


# ---- the first validator's side ---------------------------------------------------------------------------------------------------

class Records:
    """Its last audits, for the other validators, and what these found."""

    def __init__(self):
        self.boot, self.no, self.size = f"{time.time():.0f}", 0, 0
        self.kept: deque[tuple[dict, tuple, int]] = deque()
        self.others: dict[str, dict] = {}  # hotkey of a validator -> what it checked
        self.proofs: dict[int, tuple] = {}  # audit -> what these layers give, and what entered them (Auditor.told)
        self.offered: deque[float] = deque(maxlen=2 * PROOFS)  # when these audits took place
        self.proved: dict[str, deque] = {}  # hotkey of a validator -> when it computed one again
        self.shown: dict[str, set] = {}  # and the audits of which it has seen the answers

    def add(self, about: dict, work: tuple, proof: tuple | None = None):
        self.no += 1
        self.kept.append(({"no": self.no, "t": round(time.time(), 1), **about, "blind": proof is not None}, work, size := weigh(work) + weigh(proof)))
        self.size += size
        if proof:
            self.proofs[self.no] = proof
            self.offered.append(time.time())
        while self.size > RECORDS and len(self.kept) > 1:
            self.size -= self.kept[0][2]
            self.proofs.pop(self.kept.popleft()[0]["no"], None)

    def after(self, no: int) -> dict:
        return {"boot": self.boot, "audits": [about for about, *_ in self.kept if about["no"] > no]}

    def work(self, no: int) -> tuple | None:
        return next((work for about, work, _ in self.kept if about["no"] == no), None)

    def show(self, who: str, no: int) -> bool:
        """A validator is about to see the answers of this audit. Returns whether it had not yet."""
        seen = self.shown[who] = {n for n in self.shown.get(who, ()) if n >= self.kept[0][0]["no"]}
        new = no not in seen
        seen.add(no)
        return new

    def prove(self, who: str, no: int, told) -> bool:
        """A validator tells what it computed, before it sees what the machine answered."""
        if right := self.show(who, no) and no in self.proofs and computed(told, *self.proofs[no]):
            self.proved.setdefault(who, deque(maxlen=PROOFS)).append(time.time())
        return right

    def lacks(self, who: str, others: int = 1) -> int:
        """How many audits this validator still has to compute again to be told the payday. others: how many we are, besides it."""
        recent = lambda times: sum(time.time() - t < PROVED_S for t in times)
        return max(max(min(recent(self.offered) // 2, PROOFS) // others, 3) - recent(self.proved.get(who, ())), 0)

    def found(self, who: str, uid: int | None, no: int, same: bool):
        """A validator says whether it finds what we found."""
        d = self.others.setdefault(who, {"uid": uid, "checked": 0, "agreed": 0, "seen": deque(maxlen=1000)})
        if no in d["seen"] or not 0 < no <= self.no:
            return
        d["seen"].append(no)
        d["checked"], d["agreed"], d["uid"], d["t"] = d["checked"] + 1, d["agreed"] + bool(same), uid, time.time()

    def told(self) -> list[dict]:
        return [{k: d[k] for k in ("uid", "checked", "agreed", "t")} for d in self.others.values()]


# ---- the second validator ---------------------------------------------------------------------------------------------------------

class Ledger:
    """What the second validator thinks of each miner, from the first one's list and its own replays."""

    def __init__(self):
        self.miners: dict[str, dict] = {}
        self.totals = {"listed": 0, "replayed": 0, "agreed": 0, "too_kind": 0, "too_hard": 0}

    def of(self, hotkey: str) -> dict:
        m = self.miners.setdefault(hotkey, {"uid": None, "work": 0.0, "sure": 0, "score": 0.0, "wrong": 0, "until": 0.0, "looked": 0.0})
        for k in ("owed", "made", "due"):  # what the first validator refused to pay; what we count in this turn, and in the one before
            m.setdefault(k, 0.0)
        return m

    def listed(self, d: dict):
        m = self.of(d["hotkey"])
        m["uid"], self.totals["listed"] = d["uid"], self.totals["listed"] + 1
        if d["status"] == "pass":
            m["work"] += max(float(d["paid"]), 0.0)
        else:
            m["owed"] += max(float(d.get("owed", 0.0)), 0.0)

    def pick(self, audits: list[dict]) -> dict:
        """Which one to replay: of the miner looked at the longest ago, drawn here, so that the first validator cannot know."""
        last = min(self.of(d["hotkey"])["looked"] for d in audits)
        return RNG.choice([d for d in audits if self.of(d["hotkey"])["looked"] == last])

    def replayed(self, d: dict, ok: bool, light: bool) -> bool:
        """Counts our own verdict. Returns whether it is the one of the first validator."""
        m = self.of(d["hotkey"])
        m["looked"], self.totals["replayed"] = time.time(), self.totals["replayed"] + 1
        same = d["status"] == "pass" if ok else d["status"] in (("fail", "doubt") if light else ("fail",))
        self.totals["agreed" if same else "too_hard" if ok else "too_kind"] += 1
        if ok:
            m["sure"] += 1
            if d["status"] != "pass":  # refused for nothing: what the first validator does not pay counts for us
                m["work"], m["owed"] = m["work"] + m["owed"], 0.0
        elif not light:
            m["wrong"] += 1
            m["work"] = m["score"] = m["owed"] = m["made"] = m["due"] = 0.0
            m["sure"], m["until"] = 0, time.time() + SURE_S * 2 ** (m["wrong"] - 1)
        return same

    def epoch(self, dt: float) -> dict[int, float]:
        """Our own weights. Work of which we replayed nothing counts for nothing."""
        for m in self.miners.values():
            paid = m["work"] if m["sure"] and time.time() >= m["until"] else 0.0
            m["score"] = 0.0 if time.time() < m["until"] else ALPHA * paid / dt + (1 - ALPHA) * m["score"]
            m["made"] = m.get("made", 0.0) + paid
            m["work"], m["owed"], m["sure"] = 0.0, 0.0, 0
        return {m["uid"]: m["score"] for m in self.miners.values() if m["uid"] is not None and m["score"] > 1e-3}


    def turn(self):
        """A new turn of the paydays: it pays what was done in the last one."""
        for hk in self.miners:
            m = self.of(hk)
            m["due"], m["made"] = m["made"], 0.0

    def due(self, factors: dict[str, float]) -> dict[int, float]:
        """Our weights in this epoch, from the paydays (blin/paydays.py). In our first turn, what we know of the machines is their score.
        A machine that worked for us and has no payday is paid a little at every epoch: the first validator cannot leave it out."""
        first = not any(self.of(hk)["due"] for hk in self.miners)
        weights = {m["uid"]: m["score" if first else "due"] * factors.get(hk, 1.0) for hk, m in self.miners.items() if m["uid"] is not None}
        return {uid: w for uid, w in weights.items() if w > 0}


class Second:
    def __init__(self, a):
        self.a, self.netuid = a, common.netuid()
        self.wallet = common.wallet(a.wallet, a.hotkey)
        self.me = self.wallet.hotkey.ss58_address
        self.ledger, self.boot, self.last, self.waiting = Ledger(), None, 0, []
        self.uid, self.block, self.written, self.since, self.rate = None, 0, None, time.time(), None
        self.due, self.turn = Due(), None
        self.file = common.ROOT / ".localnet" / f"second-{self.netuid}.json"
        if self.file.exists():
            d = json.loads(self.file.read_text())
            self.ledger.miners, self.ledger.totals, self.boot, self.last = d["miners"], d["totals"], d["boot"], d["last"]
            self.due, self.turn = Due(*d.get("due", ())), d.get("turn")

    def say(self, text: str):
        print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)

    def save(self):
        self.file.parent.mkdir(exist_ok=True)
        new = self.file.with_suffix(".new")
        new.write_text(json.dumps({"miners": self.ledger.miners, "totals": self.ledger.totals, "boot": self.boot, "last": self.last, "t": time.time(),
                                   "turn": self.turn, "due": [self.due.turn, self.due.given]}))
        new.replace(self.file)

    def ask(self, path: str, body: bytes | None = None, signed: bool = True) -> bytes:
        method = "GET" if body is None else "POST"
        h = bt.http_auth.sign(self.wallet, body=body or b"", method=method, path=path.partition("?")[0], receiver_ss58=self.first) if signed else {}
        r = urllib.request.Request(self.url + path, body, {**h, "User-Agent": "BLIN", "Content-Type": "application/json"}, method=method)
        return urllib.request.urlopen(r, timeout=60).read()

    async def find(self):
        """The first validator: the one with the most stake that wrote an address on chain, or the one we are told."""
        async with bt.Subtensor(common.NETWORK) as c:
            for n in sorted((await c.subnets.metagraph(netuid=self.netuid)).validators, key=lambda n: -n.total_stake.rao):
                if n.hotkey != self.me and (url := self.a.first or await common.published_url(c, n.hotkey)):
                    self.url = url.rstrip("/")
                    who = json.loads(await asyncio.to_thread(self.ask, "/api/identity", None, False))
                    if self.a.first or who["hotkey"] == n.hotkey:
                        self.first = who["hotkey"]
                        return who
        raise SystemExit("no other validator has an address on chain")

    async def look(self):
        """Reads the list, and replays one audit of it."""
        d = json.loads(await asyncio.to_thread(self.ask, f"/api/audits?since={self.last}", None, False))
        if d["boot"] != self.boot:
            self.boot, self.last, self.waiting = d["boot"], 0, []
            d = json.loads(await asyncio.to_thread(self.ask, "/api/audits?since=0", None, False))
        for one in d["audits"]:
            self.ledger.listed(one)
            self.last = max(self.last, one["no"])
        self.waiting = (self.waiting + d["audits"])[-40:]  # older ones are no longer kept there
        if not self.waiting:
            return
        one = self.ledger.pick(self.waiting)
        self.waiting.remove(one)
        try:
            if one.get("blind"):  # first what we find, then what the machine answered
                asked = unpack_work(await asyncio.to_thread(self.ask, f"/api/audits/{one['no']}/question"))
                mine, _ = await asyncio.to_thread(self.auditor.told, *asked)
                work = whole(asked, unpack_work(await asyncio.to_thread(self.ask, f"/api/audits/{one['no']}/question", frame([mine]))))
            else:
                work = unpack_work(await asyncio.to_thread(self.ask, f"/api/audits/{one['no']}"))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            return  # it is no longer kept: another one next time
        if work[:2] != (one["l0"], one["l1"]):
            raise ValueError("the record is not the one of the list")
        ok, why, seen = await asyncio.to_thread(self.auditor.replay, *work)
        same = self.ledger.replayed(one, ok, "light" in seen)
        self.say(f"{'agreed' if same else 'NOT AGREED'}: {one['name']} layers [{one['l0']},{one['l1']}), the first validator says {one['status']}, we find: {why}")
        self.save()
        await asyncio.to_thread(self.ask, f"/api/audits/{one['no']}", json.dumps({"same": same}).encode())

    async def paydays(self, epoch: int) -> dict[str, float] | None:
        """By how much what is due to each machine counts in this epoch. None: to ask again in a minute."""
        try:
            d = json.loads(await asyncio.to_thread(self.ask, "/api/paydays"))
        except (urllib.error.URLError, TimeoutError) as e:  # it is away, or older than the paydays
            self.say(f"no payday: {e}")
            return {}
        if d["epoch"] != epoch:
            return None
        if d["lacks"]:
            self.say(f"no payday yet: {d['lacks']} more audits to compute first")
        fair = self.due.fair(epoch, d["factors"])
        if wrong := [hk for hk, f in d["factors"].items() if abs(f - fair[hk]) > 0.01]:
            self.say(f"NOT FAIR: the paydays of the first validator do not give their due to {wrong}. We do")
        return fair

    async def weights(self):
        async with bt.Subtensor(common.NETWORK) as c:
            mg = await c.subnets.metagraph(netuid=self.netuid)
            self.block, uids = mg.block, {n.hotkey: n.uid for n in mg}
            self.uid = uids.get(self.me)
            if self.uid is None:
                raise SystemExit(f"hotkey {self.me} is not registered on subnet {self.netuid}")
            self.rate = self.rate or await c.hyperparameters.weights_rate_limit(self.netuid)
            self.written = self.written or next(n.last_update for n in mg if n.uid == self.uid)
            if self.block - self.written <= self.rate or time.time() - self.since < self.rate * 12 * 0.9:
                return
            for hk, m in self.ledger.miners.items():
                m["uid"] = uids.get(hk)
            epoch = await common.epoch_no(c, self.netuid)
            factors = {} if epoch is None else await self.paydays(epoch)
            if factors is None:
                return
            now = time.time()
            weights = self.ledger.epoch(now - self.since)
            if epoch is not None and self.turn != epoch // TURN:
                if self.turn is not None:
                    self.ledger.turn()
                self.turn = epoch // TURN
            if factors:
                weights = self.ledger.due(factors)
            weights.pop(self.uid, None)
            self.since = now
            self.save()
            if not weights:
                return self.say("nothing that we checked ourselves deserves a weight")
            r = await c.execute(bt.SetWeights(netuid=self.netuid, uids=list(weights), weights=list(weights.values()), version_key=common.SPEC_VERSION), self.wallet)
            if r.success:
                self.written = self.block
            total = sum(weights.values())
            self.say((f"weights written on chain at block {self.block}: " if r.success else f"weights not written ({r.error}): ")
                     + ", ".join(f"uid {u} {w / total:.1%}" for u, w in weights.items()) + f". So far: {self.ledger.totals}")

    async def run(self):
        from blin.weights import gguf_path
        who = await self.find()
        self.auditor = Auditor(gguf_path(who["model"], who["quant"]), threads=self.a.threads)  # our own copy, from Hugging Face
        self.say(f"second validator {self.me}, checks {self.url} (validator {self.first}, {who['model']})")
        turn = 0
        while True:
            for do in (self.look, *([self.weights] if turn % 6 == 0 else [])):
                try:
                    await do()
                except Exception as e:  # the first validator or the chain may be away for a moment
                    self.say(f"{do.__name__}: {type(e).__name__} {e}")
            turn += 1
            await asyncio.sleep(self.a.every)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wallet", default="blin-devices")
    ap.add_argument("--hotkey", default="pi", help="its own key, registered on the subnet with a validator permit")
    ap.add_argument("--first", metavar="URL", help="the validator to check (default: the one with the most stake, from the chain)")
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--every", type=float, default=POLL_S, help="seconds between two replays")
    asyncio.run(Second(ap.parse_args()).run())


if __name__ == "__main__":
    os.environ.setdefault("BLIN_NETWORK", "test")
    main()
