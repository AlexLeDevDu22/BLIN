"""Copying the weights of another validator pays less than checking the work (blin/paydays.py). The chain's rules are played by
scripts/copiers.py; the rest is the real code of both validators: uv run python tests/test_copiers.py (15 seconds)"""

import asyncio
import json
import sys
import time
import urllib.error
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "scripts")]
from blin import common, second
from blin.paydays import FLOOR, TURN, Due, Paydays
from blin.second import Ledger, Second
from copiers import play
from test_attacks import Device, audited, network


def wheel():
    rng = np.random.default_rng(0)
    with TemporaryDirectory() as d:
        file = Path(d) / "paydays-7.json"
        for n in 1, 2, 5, 40, 250:
            due, days = {str(i): float(x) for i, x in enumerate(rng.uniform(1, 9, n))}, Paydays(file)
            days.draw(8 * n, due | {"idle": 0.0})
            assert "idle" not in days.now(8 * n)
            seen = np.array([[Paydays(file).now(8 * n + k)[who] for who in due] for k in range(TURN)])  # it starts again at each epoch
            assert np.allclose(seen.mean(0), 1) and seen.min() >= FLOOR, "over a turn, to each its due"
            assert np.allclose(seen @ np.array([*due.values()]), sum(due.values())), "at every epoch, the same sum: a unit of work is worth the same"
            assert days.now(8 * n + TURN) == {}, "the wheel of a turn says nothing of the next one"
        days.draw(8 * n + 5, due)  # it was away when the turn began
        assert np.allclose(np.mean([[*days.now(8 * n + k).values()] for k in (5, 6, 7)], 0), 1)
    orders = {tuple(np.argmax([[*w.now(k).values()] for k in range(TURN)], 0)) for w in [Paydays() for _ in range(20)] if not w.draw(0, due)}
    assert len(orders) == 20
    print("  PASS  each machine receives over a turn exactly what is due to it, in an order that nobody can guess")


def liar():
    """The first validator uses the paydays to favour a friend, and to starve a machine."""
    days, due, given = Paydays(), Due(), {}
    days.draw(0, dict.fromkeys("abcdef", 1.0))
    for k in range(TURN):
        told = days.now(k) | {"a": 8.0, "b": 0.0}
        for _ in range(3):  # weights are written several times in an epoch
            fair = due.fair(k, told)
        due = Due(*json.loads(json.dumps([due.turn, due.given])))
        for who, f in fair.items():
            given[who] = given.get(who, 0) + f
    assert all(abs(x - TURN) < 1e-6 for x in given.values()), given
    ledger = Ledger()
    for uid, who in enumerate(("told", "left out")):
        ledger.of(who).update(uid=uid, due=5.0)
    assert ledger.due({"told": 1.0, "never seen": 8.0}) == {0: 5.0, 1: 5.0}
    print("  PASS  a first validator that lies about the paydays gives nobody more or less than its due in the weights of the others")


async def both():
    """Three turns with the real validators: what the machines did in one is what they get in the next, and both write the same."""
    speeds, now = {"a": 1000, "b": 2000, "c": 4000}, [80]
    v, sent = network(*(Device(who, 0, 24) for who in speeds)), {"first": [], "second": []}
    v.my_uid, v.owner_uid, v.netuid, v.wallet, v.last_epoch, v.paydays, v.block, v.epoch_no = 9, 8, 7, None, time.time() - 100, Paydays(), 0, now[0]
    s = Second.__new__(Second)
    s.netuid, s.me, s.wallet, s.ledger, s.due, s.turn, s.since, s.written, s.rate, s.file = 7, "me", None, Ledger(), Due(), None, 0.0, 0, 100, Path("/dev/null")
    s.uid, s.save, s.say, notes, uids = 6, lambda: None, lambda text: notes.append(text), [], {who: i for i, who in enumerate(speeds)}

    class Chain:
        def __init__(self, who):
            self.who = who

        async def execute(self, call, wallet):
            sent[self.who].append(dict(zip(call.uids, call.weights)))
            return Namespace(success=True)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

    async def done(x):
        return x

    class Graph(list):
        block = 0
    graph = lambda: Graph(Namespace(hotkey=who, uid=uid, last_update=0) for who, uid in [*uids.items(), ("me", 6)])
    Chain.subnets = Namespace(metagraph=lambda netuid: done(graph()))
    v.chain = lambda fn: fn(Chain("first"))
    allowed = [True]

    def ask(path, body=None, signed=True):
        if allowed[0] is None:
            raise urllib.error.URLError("away")
        return json.dumps({"epoch": v.epoch_no, "lacks": 0 if allowed[0] else 4, "factors": v.paydays.now(v.epoch_no) if allowed[0] else {}}).encode()
    s.ask = ask
    second.bt, was = Namespace(Subtensor=lambda *_: Chain("second"), SetWeights=second.bt.SetWeights), second.bt
    common.epoch_no, real = lambda c, netuid: done(now[0]), common.epoch_no
    try:
        turns = []
        for epoch in range(80, 80 + 3 * TURN):
            now[0] = v.epoch_no = epoch
            v.new_turn()
            for who, w in zip(speeds, v.router.workers):
                v.score(w).uid = uids[who]
                made = speeds[who] * (2 if epoch < 80 + TURN and who == "a" else 1)  # it works twice as much in the first turn
                await audited(v, w, made=made)
                d = {"hotkey": who, "uid": uids[who], "status": "pass", "paid": made}
                s.ledger.listed(d), s.ledger.replayed(d, True, False)
            v.last_epoch = time.time() - 100
            await v.epoch()
            Graph.block, s.since = Graph.block + 200, time.time() - 1200
            await s.weights()
            if epoch % TURN == 0:
                turns.append([])
            turns[-1].append([{u: x / sum(w.values()) for u, x in w.items()} for w in (sent["first"][-1], sent["second"][-1])])
        share = lambda some, who: np.mean([w.get(who, 0.0) for w in some])
        for t, want in (1, (2, 2, 4)), (2, (1, 2, 4)):
            for side in 0, 1:
                got = [share([e[side] for e in turns[t]], u) for u in range(3)]
                assert np.allclose(got, np.array(want) / sum(want), atol=0.03 if side and t == 1 else 1e-6), (t, side, got)
        assert max(abs(a.get(u, 0) - b.get(u, 0)) for a, b in turns[2] for u in range(3)) < 0.03, "both write the same at every epoch"
        assert max(abs(turns[2][k][0].get(2, 0) - 4 / 7) for k in range(TURN)) > 0.2, "and not the same from one epoch to the next"
        assert not notes or all("written" in n for n in notes), notes
        # caught: what the last turn owed it is lost as well
        cheater = v.router.workers[2]
        await audited(v, cheater, (False, "made up", {}))
        v.last_epoch = time.time() - 100
        await v.epoch()
        assert v.score(cheater).due == v.score(cheater).made == 0 and 2 not in sent["first"][-1]
        # not told the payday, or the first validator is away: plain weights, as before
        for allowed[0], says in (False, "4 more audits"), (None, "away"):
            Graph.block, s.since = Graph.block + 200, time.time() - 1200
            s.ledger.listed(d), s.ledger.replayed(d, True, False)
            await s.weights()
            assert says in " ".join(notes[-2:]) and sent["second"][-1].keys() == {0, 1, 2}
        # the first one is still in the epoch before: nothing is written, nothing is lost
        s.ledger.listed(d)
        allowed[0], now[0], n = True, now[0] + 1, len(sent["second"])
        Graph.block, s.since = Graph.block + 200, time.time() - 1200
        await s.weights()
        assert len(sent["second"]) == n and s.ledger.of("c")["work"] > 0
    finally:
        second.bt, common.epoch_no = was, real
    print("  PASS  two real validators: a turn pays the work of the one before, both write the same weights, which change at every epoch")


def copies():
    for miners in 20, 100:
        (before, _), (after, pay) = play(miners, False), play(miners, True)
        print(f"        {miners} miners: the best copy earns {before.max():.0%} of an honest validator without paydays, {after.max():.0%} with them")
        assert before.max() > 0.95 and after.max() < 0.45 and np.abs(pay - 1).max() < 0.05
    # nothing to gain for a machine that would play with its paydays
    for name, works in (("only at the start of the turn", lambda epoch, paid: epoch % TURN < 2), ("until it is paid", lambda epoch, paid: not paid)):
        pay = np.mean([play(20, True, seed=s, works=works)[1][0] for s in range(6)])
        assert 0.95 < pay < 1.03, (name, pay)
    print("  PASS  who copies earns less than half; a machine is paid for its work alone, whenever it comes and leaves")


if __name__ == "__main__":
    wheel()
    liar()
    asyncio.run(both())
    copies()
