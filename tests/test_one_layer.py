"""An audit looks at one layer of a machine, drawn after the work: with the validator's own code, two machines on a real model and
nothing fake but the network. Honest machines pass, on their chip or another. One that runs lighter weights is caught, even if it has the right ones to
show its work; and to refuse to show costs all the unchecked pay: uv run python tests/test_one_layer.py [layers on the GPU, 99 by default] [rounds of honest audits, 12]"""

import asyncio
import hashlib
import sys
import tempfile
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
from blin import worker
from blin.audit import Auditor
from blin.engines import gguf_path, model_profile
from blin.links import Peers, Remote
from blin.planner import CTX_PER_SEQ
from blin.router import GenerateRequest, Router, Worker
from blin.receipts import Receipts
from blin.second import Records, unpack_work
from blin.validator import PROBATION, Validator
from test_audit import lighter
from test_speculation import Pipe

MODEL, QUANT, SLOTS, CUT = "qwen3.5-0.8b", "Q8_0", 4, 9
TEXTS = ["Why is the sky blue?", "Write a short poem about the sea.", "Explain how a car engine works.", "List five facts about the Moon."]


class Skips:
    """An engine that answers with lighter weights, and has the right ones when it computes a text again."""

    def __init__(self, engine, light):
        self.engine, self.light = engine, light

    def __getattr__(self, name):
        return getattr(self.engine if self.engine.sums == 0 else self.light, name)

    def mark(self, layers, sums=0):
        self.engine.mark(layers, sums)

    def reset(self, seq):
        self.engine.reset(seq)
        self.light.reset(seq)

    def close(self):
        self.engine.close()
        self.light.close()


async def network(gpu: int, v: Validator):
    v.a = Namespace(model=MODEL, quant=QUANT, slots=SLOTS, wire="float16", demo=False, audit_rate=0.3, ban=600)
    v.prof = model_profile(MODEL, QUANT, CTX_PER_SEQ * SLOTS, SLOTS)
    v.router, v.scores, v.lines, v.manual = Router(MODEL, slots=SLOTS), {}, [], None
    v.router.tok  # noqa: B018 - read once, before the clock runs
    v.paused = v.broken = v.auditing = v.paid_turn = False
    v.credit, v.paid_draw, v.used, v.totals = 0.0, 0.0, 0.0, {"audits": 0, "caught": 0}
    v.replan, v.unseen, v.ref_lock, v.events = asyncio.Event(), asyncio.Event(), asyncio.Lock(), []
    v.auditor, v.audit_pool, v.scores_file = Auditor(gguf_path(MODEL, QUANT), threads=4), ThreadPoolExecutor(1), None
    v.event, v.publish, v.records = lambda text, *a, **k: v.events.append(text), lambda *a, **k: None, Records()
    v.receipts = Receipts(v)
    loop, tasks, pool, v.holders = asyncio.get_running_loop(), [], ThreadPoolExecutor(1), []
    for name in ("a", "b"):
        w = Worker(Pipe(), {"name": name, "mem_mib": 1300, "marks": True})
        w.uid = w.hotkey = name
        v.holders.append(worker.Holder(threads=4, gpu_layers=gpu))
        tasks += [asyncio.create_task(v.router.pump(w)), asyncio.create_task(worker.session(
            w.ws, v.holders[-1], lambda fn, *args: loop.run_in_executor(pool, fn, *args), None, Peers()))]
    await asyncio.sleep(0)
    a, b = v.router.workers
    for w, want in ((a, (0, CUT, SLOTS)), (b, (CUT, 24, SLOTS))):
        await v.reassign(w, want)
        assert w.role == "serve" and w.marks, v.events
        w.line, w.most = 0, 1e9
    return a, b, tasks


async def ask(v: Validator, texts=TEXTS):
    """Some questions at once: what each machine did for them waits for its audit."""
    async def one(i, text):
        audit = []
        await v.router.generate(GenerateRequest(prompt=text, max_tokens=48, seed=i, temperature=0.8), audit=audit)
        for work in audit:
            v.owe(*work, {"id": i, "kind": "validation"})
    await asyncio.gather(*(one(i, t) for i, t in enumerate(texts)))


async def looked(v: Validator, w: Worker) -> str:
    s, before = v.score(w), len(v.events)
    work, s.sample, s.unseen, s.looked = s.sample, None, 0.0, s.sample
    await v.audit(s, *work)
    s.looked = None
    return next(e for e in v.events[before:] if "audit" in e.lower())


async def main():
    gpu = int(sys.argv[1]) if len(sys.argv) > 1 else 99
    v = Validator.__new__(Validator)
    a, b, tasks = await network(gpu, v)
    layers, rounds = set(), int(sys.argv[2]) if len(sys.argv) > 2 else 12
    for i in range(rounds):
        await ask(v, TEXTS[:2])
        for w in (a, b):
            said = await looked(v, w)
            assert "audit passed" in said, said
            layers.add(said.split("[")[1].split(")")[0])
    assert len(layers) > rounds / 2 and v.score(a).streak == rounds > PROBATION, layers
    print(f"ok    honest: {2 * rounds} audits passed, on {len(layers)} different layers")

    # drawn, then asked for new layers before the audit: it shows its work first
    await ask(v)
    await v.reassign(a, (0, CUT, SLOTS))
    assert isinstance(v.score(a).sample[3], tuple) and "audit passed" in await looked(v, a), v.events[-3:]
    # another request is drawn while its audit goes on: it keeps both
    await ask(v)
    s = v.score(b)
    s.looked = first = s.sample
    s.unseen = 0.0
    await ask(v)
    await asyncio.sleep(0.1)
    v.events.clear()
    await v.audit(s, *first)
    assert "audit passed" in v.events[-1], v.events
    s.looked = None
    print("ok    a drawn request stays on the machine until its audit, and is shown before other layers come")

    # two machines of one key: while an audit looks at the work of one, a request is drawn on the other, which has its own passes only
    b.hotkey, s = a.hotkey, v.score(a)

    async def drawn(w):
        s.sample = None
        while not (s.sample and s.sample[0] is w):
            s.unseen = 0.0
            await ask(v, TEXTS[:1])
        return s.sample
    for w, other in ((a, b), (b, a)):
        s.looked = None
        s.looked = first = await drawn(w)
        await drawn(other)
        await asyncio.sleep(0.1)
        for work in first, s.sample:
            v.events.clear()
            await v.audit(s, *work)
            assert "audit passed" in v.events[-1], v.events
    b.hotkey, heard = "b", []
    # on different lines, neither has ever seen the passes of the other
    x, y = (Namespace(hotkey="k", due=[], kept=Worker.kept, call=lambda h, i=i, **k: heard.append((i, h["passes"])) or asyncio.sleep(0)) for i in range(2))
    done = lambda w, at: (w, 0, 9, [(0, None, "h", Remote(at, "y", "", 1, "int8", (), ()), 0)], {})
    v.score(x).sample, v.score(x).looked, y.due = done(x, 5), done(y, 9), [[*done(y, 7)][:4]]
    v.pin(x)
    v.pin(y)
    assert heard == [(0, [5]), (1, [7, 9])], heard
    print("ok    two machines of one key keep each its own work")

    # a client wants its answer checked: a layer of each machine, which another copy of the model finds right as well
    v.score(b).streak = PROBATION
    before, checking = [(x.released, x.streak, x.audits_ok, x.work) for x in map(v.score, (a, b))], asyncio.create_task(v.receipts.loop())
    receipts, theirs = [], Auditor(gguf_path(MODEL, QUANT), threads=4)
    for i, text in enumerate(TEXTS):
        audit, r = [], v.receipts.open("question", check=True)
        await v.router.generate(GenerateRequest(prompt=text, max_tokens=24, seed=i, temperature=0.8), audit=audit)
        for w, l0, l1, calls, _ in audit:
            v.receipts.made(r, w, l0, l1, calls)
            v.pin(w)
        r.close(b"answer", 1, 24)
        receipts.append(r)
    assert receipts[-1].status == "checking"
    await v.reassign(a, (0, CUT, SLOTS))  # and other layers come in the middle
    while any(r.status == "checking" for r in receipts):
        await asyncio.sleep(0.05)
    assert [m["check"]["verdict"] for r in receipts for m in r.machines] == ["pass"] * 8 and not a.due and not b.due, [r.machines for r in receipts]
    for r in receipts:
        assert [m["layers"] for m in r.machines] == [[0, CUT], [CUT, 24]] and all(m["check"]["layers"][1] - m["check"]["layers"][0] == 1 for m in r.machines), r.machines
        for frame, m in zip(r.work, r.machines):
            assert theirs.replay(*unpack_work(frame))[0] and hashlib.sha256(frame).hexdigest() == m["check"]["work_sha256"]
    assert before == [(x.released, x.streak, x.audits_ok, x.work) for x in map(v.score, (a, b))], "to pass there pays nothing, and proves nothing"
    theirs.close()
    print("ok    what a client asks to check is right, for its own copy of the model too, and pays nobody")

    with tempfile.TemporaryDirectory() as tmp:
        holder, honest = v.holders[0], v.holders[0].engine
        for bits in (6, 4):
            light = worker.LlamaCppShard(lighter(bits, tmp), 0, CUT, n_ctx=CTX_PER_SEQ * (SLOTS + 1), gpu_layers=gpu, threads=4, n_seq=SLOTS + 1)
            light.mark(holder.marks, worker.SUMS)
            for engine, how in ((light, "always"), (Skips(honest, light), "to answer, the right ones to show its work")):
                holder.engine, said = engine, []
                v.score(a).sample, v.score(a).unseen = None, 0.0  # what it did before was honest
                for _ in range(6):
                    v.score(a).banned_until, a.role = 0.0, "serve"
                    await ask(v)
                    said.append(await looked(v, a))
                caught, passed = (sum(x.startswith(how) for x in said) for how in ("AUDIT FAILED", "audit passed"))
                assert caught >= 3 and passed <= 1, said  # a small error is a doubt, two in a row are a failure
                print(f"ok    {bits}-bit weights {how}: {caught} audits of 6 caught it, {passed} passed. {said[-1][:200]}")
            holder.engine = honest
            light.close()

    # it computes nothing: the cheater of the demo
    holder, honest = v.holders[0], v.holders[0].engine
    holder.engine = worker.Cheat(honest)
    audit, r, a.role, v.score(a).banned_until = [], v.receipts.open("question", check=True), "serve", 0.0
    await v.router.generate(GenerateRequest(prompt=TEXTS[0], max_tokens=24), audit=audit)
    for w, l0, l1, calls, _ in audit:
        v.receipts.made(r, w, l0, l1, calls)
        v.pin(w)
    r.close(b"answer", 1, 24)
    while r.status == "checking":
        await asyncio.sleep(0.05)
    assert r.machines[0]["check"]["verdict"] == "fail" and v.score(a).banned and "checked for a client" in v.events[-1], r.machines
    print("ok    a client who asks for a check sees that nothing was computed, and the machine is banned")
    for _ in range(3):
        v.score(a).banned_until, v.score(a).sample, v.score(a).unseen, a.role = 0.0, None, 0.0, "serve"
        await ask(v)
        assert (said := await looked(v, a)).startswith("AUDIT FAILED"), said
    holder.engine, v.score(a).banned_until, v.score(a).sample, v.score(a).unseen, a.role = honest, 0.0, None, 0.0, "serve"
    print(f"ok    nothing computed: caught each time. {said[:200]}")

    # it does not show its work
    a.role, v.score(a).banned_until, v.score(b).streak = "serve", 0.0, PROBATION
    await ask(v)
    assert v.score(b).pending > 0
    call, b.call = b.call, lambda *a, **k: call({"op": "show", "what": [[-1, "x"]]})
    s = v.score(b)
    work, s.sample = s.sample, None
    await v.audit(s, *work)
    assert s.pending == 0 and s.streak == 0 and not s.banned and "does not show" in v.events[-1], v.events[-1]
    print("ok    one that does not show its work is not paid for it")
    checking.cancel()
    for t in tasks:
        t.cancel()
    for h in v.holders:
        h.unload()
    v.auditor.close()


if __name__ == "__main__":
    asyncio.run(main())
