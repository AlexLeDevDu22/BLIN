"""A second validator checks the first one: records of real audits travel, are replayed on another copy of the model, and a verdict that is
too kind, or too hard, is seen and changes its weights: uv run python tests/test_second.py [layers on the GPU, 99 by default]"""

import asyncio
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
from blin.audit import Auditor
from blin.engines import TOP_K, gguf_path
from blin.second import Ledger, Records, answers, frame, pack_work, question, unpack_work, whole
from blin.validator import Validator
from blin.wire import Packed, pack
from test_one_layer import MODEL, QUANT, ask, network


def damaged(work: tuple) -> tuple:
    """The same work, by a machine that answers noise."""
    l0, l1, calls, *inside = work
    rng = np.random.default_rng(0)

    def noise(out, y):
        if isinstance(y, Packed):
            return Packed.of(rng.normal(0, 1, y.read().shape).astype(np.float32), y.dtype, y.parts)
        y, at = y.copy(), 2 if out == "s" else 0  # other words, with the same scores
        y[at:at + TOP_K] = rng.choice(50_000, TOP_K, replace=False)
        return y
    if inside and inside[0].after:
        return l0, l1, calls, inside[0]._replace(rows=rng.normal(0, 1, inside[0].rows.shape).astype(np.float32))
    return l0, l1, [(pos, x, out, y if y is None else noise(out, y), check) for pos, x, out, y, check, *_ in calls], *inside


async def main():
    v = Validator.__new__(Validator)
    _, _, tasks = await network(int(sys.argv[1]) if len(sys.argv) > 1 else 99, v)
    real, second, ledger = v.records, Auditor(gguf_path(MODEL, QUANT), threads=4), Ledger()
    try:
        for _ in range(4):
            await ask(v)
            for s in [s for s in v.scores.values() if s.sample]:
                work, s.sample, s.unseen = s.sample, None, 0.0
                await v.audit(s, *work)
        audits = real.after(0)["audits"]
        assert len(audits) >= 6 and all(d["status"] == "pass" for d in audits), audits
        assert real.after(audits[2]["no"])["audits"] == audits[3:]
        for d in audits:  # honest work: the same verdict, from what travelled
            record = pack_work(real.work(d["no"]))
            ok, why, seen = second.replay(*unpack_work(record))
            ledger.listed(d)
            assert ledger.replayed(d, ok, "light" in seen), why
        print(f"  PASS  {len(audits)} audits replayed by a second validator, the same verdict each time; the last record weighs {len(record) / 1e6:.2f} MB")

        blind, far = [d for d in audits if d["blind"]], []
        assert len(blind) >= 4 and real.lacks("honest") == max(len(blind) // 2, 3), audits
        for d in blind:  # it tells what it computes before it sees what the machine answered: who only copies has nothing to tell
            work, (found, before) = real.work(d["no"]), real.proofs[d["no"]]
            asked = unpack_work(question(work))
            assert len(asked) == 3 and all(len(c) == 2 for c in asked[2]), "the question gives the answer away"
            mine, _ = second.told(*asked)
            told = unpack_work(frame([mine]))[0]
            off = lambda v: np.median(np.linalg.norm(v - found, axis=1) / np.linalg.norm(found, axis=1))
            others = [np.resize(real.proofs[o["no"]][0], found.shape) for o in blind if o is not d]
            guesses = {"zeros": found * 0, "nothing": None, "noise": found + np.random.default_rng(0).normal(0, found.std() / 2, found.shape).astype(np.float32), "half": found[:-1],
                       "another audit's": next(o for o in others if off(o) > 0.1)}  # the same layer of the same words may have been drawn twice
            far.append(off(before))
            assert off(told) < 0.1 * off(before)
            guesses |= {"what entered": before, "what entered, corrected": before + (found - before).mean(0)}
            for i, (name, guess) in enumerate(guesses.items()):
                assert not real.prove(f"lazy {i}", d["no"], guess), name
            assert real.prove("honest", d["no"], told) and not real.prove("honest", d["no"], told), "it counts once"
            assert not real.prove("lazy 0", d["no"], told), "after it has seen the answers, it is too late"
            back = whole(asked, unpack_work(answers(work, True)))
            assert second.replay(*back)[0] and frame(back) == pack_work(work)
        assert real.lacks("honest") == 0 and real.lacks("lazy 0") >= 3
        print(f"  PASS  {len(blind)} audits computed before the answer is shown; every guess is refused. What enters these layers is {min(far):.0%} to {max(far):.0%} off")

        for d in audits:  # the first validator says yes to made-up work, or no to honest work
            ok, _, seen = second.replay(*unpack_work(pack_work(damaged(real.work(d["no"])))))
            assert not ok, d
        friend, victim = Ledger(), Ledger()
        for x, said in ((friend, {"status": "pass", "paid": 100.0}), (victim, {"status": "fail", "paid": 0.0, "owed": 100.0})):
            x.listed({**audits[0], "hotkey": "friend", "uid": 5, **said}), x.listed({**audits[0], "hotkey": "other", "uid": 6, "paid": 100.0})
            assert x.replayed({**audits[0], "hotkey": "other"}, True, False)
        assert not friend.replayed({"hotkey": "friend", "status": "pass"}, False, False) and friend.totals["too_kind"] == 1
        assert not victim.replayed({"hotkey": "friend", "status": "fail"}, True, False) and victim.totals["too_hard"] == 1
        assert list(friend.epoch(60)) == [6] and (kept := victim.epoch(60)) and kept[5] == kept[6]
        print("  PASS  work that the first validator should have refused gets no weight, and who it bans for nothing keeps its own")

        lazy = Ledger()
        lazy.listed({**audits[0], "hotkey": "unseen", "uid": 7, "paid": 100.0})
        assert not lazy.epoch(60)
        print("  PASS  what the second validator has not replayed itself is worth nothing to it")

        for bad in (pack({"work": [0, 1, {"#": "array", "dtype": "object", "shape": [1], "n": 8}]}, b"\0" * 8),
                    pack({"work": [0, 1, {"#": "array", "dtype": "float32", "shape": [4], "n": 16}]}, b"\0" * 8)):
            try:
                unpack_work(bad)
                raise AssertionError("a bad record was read")
            except ValueError:
                pass
        r = Records()
        for i in range(5):
            r.add({"hotkey": "a"}, (0, 1, [(0, np.zeros(3_000_000, np.float32), "h", None, -1)]))
        assert len(r.kept) == 2 and r.work(1) is None and r.work(5)
        r.found("x", 2, 5, True), r.found("x", 2, 5, True), r.found("x", 2, 99, True)
        assert r.told()[0]["checked"] == 1
        print("  PASS  a record that is not one is refused, old ones are forgotten, and a check counts once")
    finally:
        second.close(), v.auditor.close()
        for h in v.holders:
            h.unload()
        for t in tasks:
            t.cancel()


if __name__ == "__main__":
    asyncio.run(main())
