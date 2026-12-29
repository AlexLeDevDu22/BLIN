"""The draw of the audits, with the validator's own code: whatever the size of the network, each unit of work has the same
chance to be checked, no device is forgotten, and newcomers do not keep the others waiting: uv run python tests/test_draw.py"""

import asyncio
import random
import sys
from argparse import Namespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.router import Worker
from blin.second import Records
from blin.validator import PROBATION, Validator

rng = random.Random(0)


class Auditor(Validator):
    """A validator without a network, which audits when it is told to."""

    def __init__(self, lines: list[int], proven=True):
        self.a, self.prof, self.scores = Namespace(audit_rate=0.3, ban=600), {"n_layer": 24, "head_units": 16}, {}
        self.credit, self.paid_draw, self.paid_turn, self.audits = 0.0, 1e12, False, 0  # 1e12: it is never idle
        self.totals, self.replan, self.lines = {"audits": 0, "caught": 0}, asyncio.Event(), []
        self.router = Namespace(workers=[], chains=lambda: self.lines, trusted=lambda w: self.score(w).streak >= PROBATION, notify=lambda: None)
        self.publish = self.event = lambda *a, **k: None
        self.records = Records()
        self.join(lines, proven)

    def join(self, lines: list[int], proven: bool):
        for n in lines:
            self.lines.append([Worker(None, {"name": f"{len(self.lines)}-{i}"}) for i in range(n)])
            for w in self.lines[-1]:
                w.uid = w.hotkey = w.name
                self.score(w).streak = PROBATION * proven

    def answered(self, line: list[Worker], work="honest", made=64):
        for i, w in enumerate(line):
            self.owe(w, 24 * i // len(line), 24 * (i + 1) // len(line), [(0, None, "h", work, 0)], made, {"id": 0, "kind": "validation"})
        self.credit = min(self.credit + self.a.audit_rate, 2.0)

    async def replay(self, l0, l1, calls):
        return calls[0][3] == "honest", "", {}

    async def next(self):  # as audit_loop does
        if s := self.draw():
            self.audits += 1
            work, s.sample, s.unseen, s.drawn_at = s.sample, None, 0.0, self.audits
            await self.audit(s, *work)
        return s


async def main():
    # a device cheats on a fifth of its work, in short requests and only when audits are rare: it gains nothing by it
    caught = 0
    for _ in range(2000):
        v = Auditor([1])
        for i in range(100):
            v.answered(v.lines[0], *(("cheat", 30) if i < 40 else ("honest", 80)))
        caught += (await v.next()).audits_failed
    assert 0.17 < caught / 2000 < 0.23, caught

    # 400 devices and 40 requests for each audit: every device is audited in turn, then paid for all it did before
    v, last = Auditor([2] * 200), {}
    for _ in range(2000):
        for line in rng.choices(v.lines, k=40):
            v.answered(line, made=rng.randrange(1, 128))
        s = await v.next()
        assert s.pending == 0 and v.audits - last.get(id(s), 0) <= 401, "forgotten"
        last[id(s)] = v.audits
    assert len(last) == 400 and not v.totals["caught"]

    # 30 new lines of 3: half of the audits stay for the devices at work, and the new lines serve one after the other
    old, start, paid, serving = v.lines[:], v.audits, 0, []
    v.join([3] * 30, False)
    new = v.lines[len(old):]
    while len(serving) < len(new):
        for line in rng.choices(old, k=20) + new:
            v.answered(line)
        s = await v.next()
        paid += s.streak > 3 * PROBATION or s.earned > 0
        serving += [v.audits - start] * (sum(all(map(v.router.trusted, line)) for line in new) - len(serving))
    print("new lines serve after", serving, "audits")
    assert 0.45 < paid / (v.audits - start) < 0.55 and serving[0] <= 20 and serving[-1] <= 2 * 3 * PROBATION * 30 + 2

    # a small network: no more audits than the traffic calls for
    v, n = Auditor([3]), 0
    for _ in range(1000):
        v.answered(v.lines[0])
        n += bool(await v.next())
    assert 295 <= n <= 301, n
    print(f"ok: {caught / 20:.1f} % of the audits catch a cheat on 20 % of the work")


if __name__ == "__main__":
    asyncio.run(main())
