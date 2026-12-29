"""A second validator checks the first one: records of real audits travel, are replayed on another copy of the model, and a verdict that is
too kind, or too hard, is seen and changes its weights: uv run python tests/test_second.py [layers on the GPU, 99 by default]"""

import asyncio
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
from blin.audit import Auditor
from blin.engines import TOP_K, gguf_path
from blin.second import Ledger, Records, pack_work, unpack_work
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
            frame = pack_work(real.work(d["no"]))
            ok, why, seen = second.replay(*unpack_work(frame))
            ledger.listed(d)
            assert ledger.replayed(d, ok, "light" in seen), why
        print(f"  PASS  {len(audits)} audits replayed by a second validator, the same verdict each time; the last record weighs {len(frame) / 1e6:.2f} MB")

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
