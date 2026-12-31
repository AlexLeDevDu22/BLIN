"""One test for each attack of docs/INCENTIVE.md that no other test covers, with the validator's own code (only the engines and
the chain are fake), and a check that every line of its table names a test that exists, and every parameter its value in the
code: uv run python tests/test_attacks.py"""

import asyncio
import itertools
import json
import random
import re
import sys
import tempfile
import time
from argparse import Namespace
from collections import deque
from pathlib import Path

import bittensor as bt
import numpy as np
from bittensor.sp_core import Keypair

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import blin.api
import blin.audit
import blin.planner
import blin.paydays
import blin.router
import blin.second
import blin.validator
from blin import common, worker
from blin.audit import RNG
from blin.engines import TOP_K, model_profile
from blin.links import Remote, digest
from blin.miner import handshake
from blin.planner import CTX_PER_SEQ, SLOTS, capacity, depth, plan
from blin.router import OPTIMIZATIONS, GenerateRequest, Router, Worker
from blin.second import Records
from blin.validator import DROPS, JOIN_GAIN, PROBATION, RETRY_S, Score, Validator
from blin.wire import Packed, pack, vector
from test_speculation import Pipe

MODEL, QUANT, WORDS = "qwen3.5-0.8b", "Q8_0", list(range(100, 200))
LIGHT = (False, "off by a little everywhere", {"light": True})
PROFILE = model_profile(MODEL, QUANT, CTX_PER_SEQ * SLOTS, SLOTS)


class Device(Worker):
    """Holds some layers, without a network: the last one always answers the next of WORDS."""

    def __init__(self, name, l0, l1, line=0, unit_ms=1.0, mem_mib=2000):
        super().__init__(None, {"name": name, "mem_mib": mem_mib, "shard": {"model": MODEL, "quant": QUANT, "engine": "fake", "n_layer": 24,
                         "l0": l0, "l1": l1, "n_embd": 1024, "in": vector(l0, 24, 1024), "out": vector(l1, 24, 1024), "n_seq": SLOTS, "first": l0 == 0, "last": l1 == 24, "ms_per_token": 1.0}})
        self.uid = self.hotkey = name
        self.line, self.passes, self.leaves, self.unit_ms = line, 0, None, unit_ms

    async def call(self, header, payload=b"", timeout=None):
        if header["op"] != "forward":
            return {"ok": True}, b""
        await asyncio.sleep(0)
        self.passes += 1
        if self.passes == self.leaves:
            raise ConnectionError("gone")
        if not self.last:
            return {"ok": True, "ms": 1.0}, np.zeros((header["n"], 1024), np.float16).tobytes()
        y = np.zeros(2 * TOP_K, np.float32)
        y[:TOP_K] = WORDS[header["pos"] + header["n"] - 2], *range(TOP_K - 1)
        return {"ok": True, "ms": 1.0}, y.tobytes()


class Tok:
    ends, close = set(), None
    decode = staticmethod(lambda ids: " ".join(map(str, ids)))
    encode = staticmethod(lambda text, start=True: [1, 2])


def network(*devices, **more) -> Validator:
    v = Validator.__new__(Validator)
    v.a = Namespace(**{"model": MODEL, "quant": QUANT, "slots": SLOTS, "wire": "float16", "demo": False, "audit_rate": 0.3, "ban": 600} | more)
    v.prof, v.scores, v.lines, v.manual = PROFILE, {}, [], None
    v.router = Router(MODEL, slots=2, without=OPTIMIZATIONS)
    v.router.tok, v.router.workers = Tok(), list(devices)
    v.router.on_failure, v.router.trusted = v.failed, lambda w: v.score(w).streak >= PROBATION
    v.totals, v.audits, v.credit, v.auditing, v.unseen = {"audits": 0, "caught": 0, "requests": 0, "tokens": 0}, 0, 0.0, False, asyncio.Event()
    v.replan, v.broken, v.paused, v.turn, v.log = asyncio.Event(), False, False, 0, []
    v.publish, v.event, v.records = lambda *a, **k: None, lambda text, *a, **k: v.log.append(text), Records()
    for w in devices:
        v.score(w).streak = PROBATION
    return v


async def audited(v: Validator, w: Worker, result=(True, "", {}), kind="validation", made=10):
    """The device works for a request, then is audited on it."""
    async def replay(*_):
        return result
    v.replay, s = replay, v.score(w)
    v.owe(w, w.shard["l0"], w.shard["l1"], [(0, None, "h", b"", 0)], made, {"id": 0, "kind": kind})
    work, s.sample, s.unseen = s.sample, None, 0.0
    if work:
        await v.audit(s, *work)
    return s


class Clock:
    """The time of the validator, that a test moves."""

    def __init__(self):
        self.now = 1e9
        self.time = self.perf_counter = lambda: self.now

    def __enter__(self):
        blin.router.time = blin.validator.time = self
        return self

    def __exit__(self, *_):
        blin.router.time = blin.validator.time = time


# ---- one test for each attack ----

async def rotate():
    """Cheat from the first request, then again under other names: nothing is ever paid, and each failure excludes for longer."""
    v = network(*(Device(f"identity {i}", 0, 12) for i in range(5)))
    for w in v.router.workers:
        v.score(w).streak = 0  # newcomers
        assert (await audited(v, w, (False, "made up", {}))).work == 0 and w.role == "banned"
    w, bans = v.router.workers[0], []
    for _ in range(3):
        s = v.score(w)
        s.banned_until = 0.0  # the ban is over
        for _ in range(PROBATION - 1):
            await audited(v, w)
        assert s.work == 0 and s.pending == 0, "nothing before three audits in a row"
        await audited(v, w, (False, "made up", {}))
        bans.append(round((s.banned_until - time.time()) / v.a.ban))
    assert bans == [2, 4, 8], bans


async def abort():
    """Leave before the audit: nothing for the answers it broke, the others of its line are paid, it has to prove itself again,
    then to wait longer and longer."""
    a, b, c = Device("a", 0, 12), Device("b", 12, 24), Device("c", 0, 24, line=1)
    c.base_ms = 50.0  # users prefer the other line
    v = network(a, b, c)
    b.leaves = 6
    v.ids, v.requests, v.tok_times = itertools.count(1), deque(), []
    out = await v.run_request(GenerateRequest(prompt="hi", max_tokens=12, chat=False), organic=True)
    assert out["token_ids"] == WORDS[:12] and out["failovers"] == 1
    # five passes: the first gives the first word, which is not paid; the pass that b broke gave nothing
    assert [v.score(w).earned for w in (a, b, c)] == [12 * 4, 0, (24 + 16) * 6], [v.score(w).earned for w in (a, b, c)]
    assert v.score(b).streak == 0 and v.score(a).streak == PROBATION and b.role == "failed"
    waits = []
    for _ in range(5):
        v.drop(b)
        waits.append(max(round(v.score(b).wait_until - time.time()), 0))
    assert waits == [0, 60, 120, 240, 480], waits
    # everybody at once: it is our own network that went, nobody is to blame
    v = network(*(Device(n, 0, 24, i) for i, n in enumerate("abc")))
    for w in list(v.router.workers):
        w.seqs.add(0)
    for w in list(v.router.workers):
        v.router.workers.remove(w)
        v.left(w)
    assert not any(s.drops or s.wait_until for s in v.scores.values())


async def lie_about_the_shard():
    """Say that it holds something else than what it was given, the output head for instance, which pays for 16 layers."""
    v, w = network(), Device("a", 0, 12)
    good = json.loads(json.dumps(w.shard))  # as it arrives
    v.check_shard(w, good, 0, 12, SLOTS)
    old = {k: x for k, x in good.items() if k not in ("in", "out")}
    v.check_shard(w, old, 0, 12, SLOTS)
    assert old == good, "what an older client does not say is filled in"
    for lie in ({"l1": 24}, {"l0": 4}, {"last": True}, {"quant": "Q4_0"}, {"model": "tiny"}, {"n_seq": 1}, {"out": [["l_out-11", 64]]}, {"in": good["out"]}):
        try:
            v.check_shard(w, good | lie, 0, 12, SLOTS)
        except ValueError:
            continue
        raise AssertionError(f"{lie} was believed")
    w.hello["marks"] = True  # it said it could be checked one layer at a time: it cannot take it back once it holds them
    marks = v.marks(w, 0, 12)
    assert len(marks) == 11
    v.check_shard(w, good | {"marks": marks}, 0, 12, SLOTS)
    for less in (marks[1:], []):
        try:
            v.check_shard(w, good | {"marks": less}, 0, 12, SLOTS)
        except ValueError:
            continue
        raise AssertionError("nobody could check a layer that it does not tell of")


async def guess_the_draws():
    """Know what will be audited from the generators that miners see."""
    draws = []
    for _ in range(2):
        random.seed(1)
        np.random.seed(1)
        draws.append([RNG.random() for _ in range(8)])
    assert draws[0] != draws[1]


async def look_fast():
    """Be measured fast, then work slowly and report small times; or leave and come back to be measured again."""
    v = network(w := Device("a", 0, 12))
    w.floor_ms = w.unit_ms = 2.0
    for _ in range(50):
        w.record(hop_ms=100.0, compute_ms=0.1)
    assert w.unit_ms >= 2.0, "never faster than the validator measured it"
    with Clock() as clock:  # with a queue, our own clock tells
        w.heard = clock.now
        for _ in range(200):
            sent, clock.now = clock.now - 1.0, clock.now + 3 * w.compute_ms(1) / 1000
            w.answered(sent, 1, 0, 0)
    assert 2.9 < w.slow < 3.1 and v.router.device(w).unit_ms > 2.9 * v.router.device(w, proved=True).unit_ms, w.slow
    w.work.append((0.0, 1.0))
    v.remember(w)
    assert v.score(w).measured[""][0] > 5.8  # Validator.probe starts from there for an hour: tests/test_assign.py


async def slow_a_line():
    """Join a line of small devices, then slow it down: the line is cut again, with fewer layers for the one that slows it."""
    a, b = Device("a", 0, 12, mem_mib=1100), Device("b", 12, 24, mem_mib=1100)
    v = network(a, b)
    with Clock() as clock:
        assert not v.sagging()
        b.slow = 3.0
        assert not v.sagging(), "it may be nothing"
        clock.now += 11
        assert v.sagging(), "it lasts"
        clock.now += 11
        assert not v.sagging(), "the line is what it is now"
    da, db = (v.router.device(w) for w in (a, b))
    line, = plan([da, db], v.prof, SLOTS)[0]
    held = {d.id: l1 - l0 for d, l0, l1 in line}
    assert held["b"] < 12 and capacity(line, v.prof, SLOTS) > capacity([(da, 0, 12), (db, 12, 24)], v.prof, SLOTS), held


async def lie_about_memory():
    """Claim more memory than it has, to hold more layers: it cannot load them, is out for a minute, then for longer and longer."""
    v = network(w := Device("a", 0, 12))

    async def call(header, payload=b"", timeout=None):
        raise RuntimeError("out of memory")
    w.call = call
    waits = []
    for _ in range(4):
        await v.reassign(w, (0, 20, SLOTS))
        assert w.role == "failed" and time.time() - w.failed_at < 1 and not v.router.chains() and not v.score(w).earned
        waits.append(max(round(v.score(w).wait_until - time.time()), RETRY_S))
    assert waits == [60, 60, 60, 120], waits


async def churn():
    """Join and leave to have the others move their layers all the time: only its own line does, and it soon has to wait."""
    v = network(*(Device(n, 0, 1, None, mem_mib=1100) for n in "abcde"))
    moved, ahead = set(), []

    async def reassign(w, want):
        moved.add(w.name)
        w.shard, w.role = want and Device("", *want[:2]).shard | {"n_seq": want[2]}, "serve" if want else "standby"

    async def fetch(w, want):
        ahead.append(w.name)
    v.reassign, v.fetch = reassign, fetch
    for w in v.router.workers:
        w.hello["partial"] = True

    async def replan(gain):
        moved.clear()
        v.broken = False
        await v.apply_plan(gain)
        await asyncio.sleep(0)
        return moved
    await replan(0.0)
    assert sorted(map(len, v.lines)) == [2, 3]
    *mates, name = (hk for hk, *_ in max(v.lines, key=len))
    griefer = next(w for w in v.router.workers if w.name == name)
    v.router.workers.remove(griefer)  # it leaves before it did anything
    v.left(griefer)
    assert v.score(griefer).streak == 0 and len(v.score(griefer).drops) == 1
    assert await replan(0.0) == set(mates), (moved, mates)
    assert not ahead, "a line that is broken does not wait: the network is planned meanwhile"
    v.router.workers.append(slow := Device("so slow that no line wants it", 0, 1, None, unit_ms=200.0, mem_mib=300))
    slow.role = "standby"
    assert not await replan(JOIN_GAIN), moved
    v.router.workers.remove(slow)
    assert not await replan(0.0), moved
    v.lines, v.anew = [[(w.id, a, b) for w, (a, b) in zip(c, ((0, 2), (2, 24)))] for c in v.router.chains()], True
    for c in v.router.chains():  # lines that work, and are badly cut: everybody has its new layers before anybody stops
        for w, (a, b) in zip(c, ((0, 2), (2, 24))):
            w.set_shard(Device("", a, b).shard, role="serve")
    assert await replan(0.0) and moved == set(ahead), (moved, ahead)

    # a line waits a moment for a machine that takes minutes to load its part of a giant: twice in an hour, no more
    v, waited = network(*(Device(n, 0, 1, None, mem_mib=1100) for n in "ab")), []
    v.reassign = reassign
    await replan(0.0)
    w = v.router.workers.pop()
    w.load_ms = 1e6
    for _ in range(DROPS + 2):
        v.away = {}
        v.left(w)
        waited.append(len(v.awaited()))
    assert waited == [1] * DROPS + [0, 0], waited


async def steer():
    """Send users' questions to the lines of its friends, to have the others work less: every line is kept as full as it can be,
    whoever asks."""
    a, b = Device("a", 0, 24), Device("b", 0, 24, line=1)
    a.base_ms = b.base_ms = 100.0
    v, seqs = network(a, b), itertools.count()
    v.router.slots = SLOTS

    async def run_request(req, organic, want):
        next(w for w in (a, b) if [w.uid] == want).seqs.add(next(seqs))
    v.run_request = run_request
    a.seqs.update(("a user", "another one"))
    loop = asyncio.create_task(v.synthetic_loop())
    await asyncio.sleep(1.5)
    loop.cancel()
    full = depth(*v.router.line_ms([a]), SLOTS)
    assert len(a.seqs) == len(b.seqs) == full > 2, (a.seqs, b.seqs, full)


async def known_answers():
    """Ask itself questions whose answers it knows by heart: they come at once, and are paid as if it had computed them."""
    with Clock() as clock:
        w = Device("a", 0, 24)
        w.most = 10.0  # passes in a second: what it proved
        clock.now += 60
        assert w.credit(600) == 1.0 and w.credit(100) == 0.0
        paid = 0.0
        for _ in range(60):  # a hundred passes a second, for a minute
            clock.now += 1
            paid += 100 * w.credit(100)
        assert abs(paid - 600) < 1, paid
        clock.now += 24 * 3600
        assert w.credit(10**9) * 10**9 <= 10 * blin.router.CREDIT_S + 1, "nor does it save up for long"
        # and what the validator owes it: four answers of one pass and ten tokens, when it had the time for one pass
        v, clock.now = network(w), clock.now + 0.1
        for _ in range(4):
            v.owe(w, 0, 24, [(0, None, "h", b"", 0)], 10, {"id": 0})
        assert round(v.score(w).earned) == (24 + 16) * 10 and sum("not paid" in x for x in v.log) == 3, (v.score(w).earned, v.log)


async def impostor():
    """Pass for the validator, to have devices work for nothing."""
    device, right, wrong = (Keypair.create_from_uri(f"//{n}") for n in ("device", "validator", "impostor"))

    def welcome(headers, by):
        nonce = headers[bt.http_auth.HEADER_NONCE]
        return {"op": "welcome", "auth": dict(bt.http_auth.sign(by, method="WELCOME", path="/ws", body=nonce.encode(), receiver_ss58=device.ss58_address))}
    headers, check = handshake(device, right.ss58_address)
    old = welcome(headers(), right)
    check(old)
    for frame in (welcome(headers(), wrong), old):  # another key; the right one, heard on another connection
        try:
            check(frame)
        except (PermissionError, bt.http_auth.AuthError):
            continue
        raise AssertionError("a false validator was believed")
    loads, holder = [], worker.Holder()
    worker.load_shard = lambda *a, **how: loads.append(a)
    ws = Pipe()  # one that says nothing about itself
    await ws.send_bytes(pack({"op": "assign", "id": 1, "model": MODEL, "quant": QUANT, "l0": 0, "l1": 24}))

    async def run(fn, *args):
        return fn(*args)
    try:
        await asyncio.wait_for(worker.session(ws, holder, run, check), 5)
    except PermissionError:
        pass
    assert not loads and ws.outbox.empty()


async def come_back():
    """Come back after a ban, or have the validator restart: the same key is still banned, a new one starts from nothing."""
    v = network(w := Device("a", 0, 24))
    v.scores_file = Path(tempfile.mkdtemp()) / "scores.json"
    await audited(v, w)
    assert v.score(w).work > 0
    await audited(v, w, (False, "made up", {}))
    again = network()
    again.scores_file = v.scores_file
    again.load()
    s = again.score(w)
    assert s.banned and s.score == s.pending == s.streak == 0 and s.audits_failed == 1
    new = again.score(Device("b", 0, 24))
    assert new == Score() and not again.router.trusted(Device("b", 0, 24))

    async def chain(_):  # it wrote weights 60 blocks ago
        metagraph = type("Metagraph", (list,), {"block": 1000, "owner_hotkey": "owner"})
        return metagraph([Namespace(hotkey="me", uid=3, incentive=0.0, last_update=940, validator_permit=True)]), {3: {5: 1.0}}, None
    again.hotkey, again.netuid, again.chain, again.weights_block = "me", 7, chain, None
    await again.refresh()
    assert again.weights_block == 940, "short epochs until the chain takes weights again: the scores forget the past in minutes"


async def frame():
    """Send the network texts that suit no chip, to get honest devices banned: small errors count on our own questions only.
    Lighter weights make them on every text, ours included."""
    v = network(w := Device("a", 0, 12))
    s = v.score(w)
    for _ in range(20):
        await audited(v, w, LIGHT, kind="user")
        assert not s.banned and s.work == s.pending == 0, "in doubt: not banned, and not paid"
    await audited(v, w)
    assert s.work > 0 and s.pending == 0 and not s.doubt
    await audited(v, w, LIGHT)
    assert not s.banned
    await audited(v, w, LIGHT)
    assert s.banned and s.pending == 0
    v = network(w := Device("a", 0, 12))
    await audited(v, w, (False, "made up", {}), kind="user")
    assert v.score(w).banned, "large errors are a fault whoever asks"


async def tell_ours_apart():
    """Know our questions, whose list is public, and keep lighter weights for the ones of the users: 6 bits instead of 8 are read 1.3
    times faster, and leave a doubt at each audit. What a doubt was drawn from is lost: whatever the share of the users, it earns less."""
    for users in (0.1, 0.5, 0.9):
        made = {}
        for gain in (1.0, 1.3):
            v = network(w := Device("a", 0, 12))
            s = v.score(w)
            for i in range(20_000):
                user = random.random() < users
                v.owe(w, 0, 12, [(0, None, "h", b"", 0)], 100 * gain if user else 100, {"id": i, "kind": "user" if user else "validation"})
                if i % 5 == 4:
                    work, s.sample, s.unseen = s.sample, None, 0.0
                    v.replay = lambda *_, light=work[-1]["kind"] == "user" and gain > 1: asyncio.sleep(0, LIGHT if light else (True, "", {}))
                    await v.audit(s, *work)
            assert not s.banned
            made[gain] = s.work
        assert made[1.3] < 0.97 * made[1.0], (users, made)


async def old_weights():
    """Earn a lot, then stop: the weights on the chain do not stay when nobody works any more."""
    v, sent = network(w := Device("a", 0, 24)), []
    v.my_uid, v.owner_uid, v.netuid, v.block, v.wallet, v.last_epoch = 0, 1, 7, 100, None, time.time() - 100

    async def execute(call, wallet):
        sent.append(dict(zip(call.uids, call.weights)))
        assert call.version_key == common.SPEC_VERSION
        return Namespace(success=True)

    async def chain(fn):
        return await fn(Namespace(execute=execute))
    v.chain = chain
    await audited(v, w, made=1000)
    v.score(w).uid = 5
    await v.epoch()
    assert sent[-1].keys() == {5}
    for _ in range(60):
        v.last_epoch = time.time() - 100
        await v.epoch()
    assert sent[-1] == {1: 1.0}, sent[-1]


def table(title: str) -> list[list[str]]:
    """The lines of the table of this part of docs/INCENTIVE.md."""
    part = (ROOT / "docs/INCENTIVE.md").read_text().split(f". {title}\n")[1].split("\n## ")[0]
    return [[c.strip() for c in line.strip("|").split("|")] for line in part.splitlines() if line.startswith("|")][2:]


def every_attack_has_a_test():
    """Each line of the table names tests that exist, or says that the risk is accepted."""
    rows = table("Attacks and defenses")
    assert len(rows) > 20
    for attack, *_, status in rows:
        files = re.findall(r"tests/(\w+\.py)", status)
        assert files or "accepted" in status, f"no test: {attack}"
        assert all((ROOT / "tests" / f).exists() for f in files), status
        for name in re.findall(r"tests/test_attacks\.py` \(([^)]*)\)", status):
            assert all(n.strip("` ") in ATTACKS for n in name.split(",")), status
    return len(rows)


def every_parameter_is_the_one_of_the_code():
    """The values of the table are those of the code, in its unit or in one that reads better (%, s, min, hours)."""
    code, checked = (ROOT / "blin/validator.py").read_text(), 0
    for names, value, _ in table("Parameters"):
        said = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d)[ ,](?=\d{3}\b)", "", value))]
        have = {n: next(getattr(m, n) for m in (blin.validator, blin.router, blin.audit, blin.planner, blin.api, blin.links, blin.relays, blin.paydays, blin.second, blin.council) if hasattr(m, n))
                for n in re.findall(r"`([A-Z][A-Z_0-9]+)`", names + value)}
        have |= {n: float(x[1]) for n in re.findall(r"`(--[a-z-]+)`", names) if (x := re.search(f'"{n}".*default=([0-9.]+)', code))}
        for name, x in have.items():
            if callable(x):  # LIGHT_SHARED and LIGHT_SPREAD go with the number of layers
                many, one, base, more, last = said if name in names else (0, 0, 0, 0, 0)
                assert name not in names or np.allclose([x(8), x(1)], [many / 100, one / 100] if name == "LIGHT_SHARED" else [base + 8 * more, last]), (name, said)
            else:
                assert any(abs(x * unit - y) < 1e-9 for unit in (1, 100, 1 / 1000, 1 / 60, 1 / 3600) for y in said), (name, x, value)
            checked += 1
    assert checked > 30
    return checked


async def hide_the_states():
    """Refuse to show the states that went straight to the next device, or leave when asked: the unchecked work is not paid, even if
    everything after it is honest, and the device has to prove itself again."""
    a, honest = Device("a", 0, 12), Device("b", 0, 12, line=1)
    v = network(a, honest)
    v.paid_draw, v.paid_turn = 0.0, False
    states = Packed.of(np.ones((1, 1024), np.float32), "int8", vector(12, 24, 1024))
    kept = Remote(5, "y", digest(states.data), 1, "int8", states.parts, states.parts)
    heard, asked = [], []

    async def replay(l0, l1, calls):
        heard.append(calls)
        return True, "", {}

    async def refuses(header, payload=b"", timeout=None):
        raise ConnectionError("gone")

    async def shows(header, payload=b"", timeout=None):
        asked.append(header)
        return {"ok": True}, states.data
    v.replay, a.call, honest.call, auditing = replay, refuses, shows, asyncio.create_task(v.audit_loop())
    for w in (a, honest):
        v.owe(w, 0, 12, [(0, np.zeros(1, np.int32), "h", kept, 0)], 10, {"id": 0, "kind": "user"})
        assert v.score(w).earned == 120
        await asyncio.sleep(0.05)
    v.credit = 2.0
    v.unseen.set()
    await asyncio.sleep(0.1)
    s = v.score(a)
    assert s.pending == 0 and s.work == 0 and s.streak == 0 and not s.banned, "hidden work was paid, or an accident got it banned"
    v.owe(a, 0, 12, [(0, np.zeros(1, np.int32), "h", states, 0)], 1, {"id": 1, "kind": "user"})
    assert s.pending in (0, 12), "honest work brings back the hidden one"
    assert v.score(honest).work == 120 and heard[0][0][3] == states and asked == [{"op": "keep", "passes": [5]}, {"op": "show", "what": [[5, "y"]]}]
    auditing.cancel()


ATTACKS = {f.__name__: f for f in (rotate, abort, lie_about_the_shard, guess_the_draws, look_fast, slow_a_line, lie_about_memory, churn, steer, known_answers,
                                   impostor, come_back, frame, tell_ours_apart, old_weights, hide_the_states)}

if __name__ == "__main__":
    for name, test in ATTACKS.items():
        asyncio.run(test())
        print("ok  ", name, "-", " ".join(test.__doc__.split()).split(":")[0], flush=True)
    print("ok  ", every_attack_has_a_test(), "attacks in docs/INCENTIVE.md, each with its test")
    print("ok  ", every_parameter_is_the_one_of_the_code(), "parameters, as in the code")
