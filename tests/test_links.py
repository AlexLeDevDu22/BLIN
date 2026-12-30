"""Machines that hand their states straight to each other answer like a line whose states go through the validator, are audited all
the same, and a link that breaks or a neighbour that lies changes no word. Real engines and tiny models of the giants, real
connections between the machines, on this computer.

    uv run python tests/test_links.py      exit code 0 = pass
"""
import asyncio
import json
import math
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import websockets

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
from blin import links, planner, router as routing  # noqa: E402
from blin.audit import Auditor  # noqa: E402
from blin.links import SUMS, Peers, Remote  # noqa: E402
from blin.router import GenerateRequest, Router, Worker  # noqa: E402
from blin.timing import Timing  # noqa: E402
from blin.validator import Validator  # noqa: E402
from blin.weights import layers, table  # noqa: E402
from blin.wire import Part, unpack  # noqa: E402
from blin.worker import Batcher, Holder, session, shard_info  # noqa: E402
from test_architectures import ROOT, Tok as Words, shard  # noqa: E402
from test_speculation import Pipe  # noqa: E402

TINY = ROOT / ".localnet/tiny"
MODELS = {"kimi-k31-moe": "Kimi K3.1", "deepseek4-moe": "DeepSeek V4", "glm-dsa-moe": "GLM 5.3"}


class Tok(Words):
    close = "\0"


class Counted(Pipe):
    """The connection of a machine to the validator: what goes through it."""
    states = 0

    async def send_bytes(self, data):
        h, body = unpack(data)
        self.states += len(body) if h["op"] in ("forward", "states") else 0
        await super().send_bytes(data)

    async def send(self, data):
        h, body = unpack(data)
        self.states += len(body)
        await super().send(data)


class Line:
    """The machines of a line, each with its engine, and the router they serve."""

    def __init__(self, path: Path, without=(), marks=False, keeps="float16"):
        self.marks, self.keeps = marks, keeps  # whether its machines tell what they have between their layers, and how they write it
        self.path, self.router, self.failed = str(path), Router("qwen3.5-0.8b", slots=2, without=without), []
        self.router.model, self.router.tok, self.router.max_ctx = "m", Tok(), 128
        self.router.on_failure = lambda w, e: self.failed.append(w.name)

    async def __aenter__(self):
        whole = shard(self.path, 0, 0)
        n, cuts = whole.n_layer, [c for c, (*_, p) in enumerate(whole.costs()[1:-1]) if p and not any(ids for _, _, ids in p)]
        whole.close()
        ends = [0, *sorted({cuts[0], cuts[len(cuts) // 2], cuts[-1]} if not self.marks else {cuts[len(cuts) // 2]}), n]
        self.machines, self.peers, self.tasks, self.pool, self.holders = [], [], [], ThreadPoolExecutor(1), []
        for a, b in zip(ends, ends[1:]):
            engine, holder, peers = shard(self.path, a, b), Holder(), Peers()
            if self.marks:
                engine.close()
                engine, holder.marks, holder.args = shard(self.path, a, b, n_seq=3), [c for c in cuts if a < c < b], (3,)
                engine.mark(holder.marks, SUMS)
            holder.engine, holder.info = engine, shard_info(engine, "cpu", "m", "F32", 1.0, 2, self.keeps)
            holder.keeps, holder.batcher = self.keeps, Batcher(Timing("cpu"), engine, 2)
            peers.server = await websockets.serve(peers.called, "127.0.0.1", 0, compression=None, logger=links.quiet)
            port = peers.server.sockets[0].getsockname()[1]
            w = Worker(Counted(), {"name": f"[{a},{b})", "shard": holder.info, "direct": True, "port": port})
            w.opened("127.0.0.1")
            run = lambda fn, *args: asyncio.get_running_loop().run_in_executor(self.pool, fn, *args)
            self.tasks += [asyncio.create_task(self.router.pump(w)), asyncio.create_task(session(w.ws, holder, run, None, peers))]
            self.machines.append(w)
            self.holders.append(holder)
            self.peers.append(peers)
        await asyncio.sleep(0)
        return self

    async def __aexit__(self, *_):
        for t in self.tasks:
            t.cancel()
        for p in self.peers:
            p.close()
        self.pool.shutdown()

    async def linked(self):
        """The first request goes through the validator, and has the machines linked."""
        await self.ask("hello")
        for _ in range(100):
            if all(w.way and w.way.up for w in self.machines[:-1]):
                return
            await asyncio.sleep(0.02)
        raise AssertionError([w.way for w in self.machines])

    async def ask(self, text: str, log: list | None = None, organic=True, words=40) -> list[int]:
        r = await self.router.generate(GenerateRequest(prompt=text, chat=False, max_tokens=words, temperature=0.8, seed=1), audit=log, organic=organic)
        self.failovers = r["failovers"]
        return r["token_ids"]


async def where(line: Line):
    """The machines measure their round trips to one another, and the validator says where each of them is."""
    v = SimpleNamespace(router=SimpleNamespace(workers=line.machines))
    for w in line.machines:
        await Validator.locate(v, w)
    a, b = line.machines[0], line.machines[1]
    assert all(len(w.at) == 3 and math.hypot(*w.at) + w.high < 100 and len(w.trips) == len(line.machines) for w in line.machines)
    d = line.router.device(b)
    assert d.at == b.at and d.port and abs(planner.shortcut_ms(line.router.device(a), d)) < 100
    h, _ = await a.call({"op": "knock", "to": [["127.0.0.1", 1], b.addr]}, timeout=10)
    assert h["ms"][0] is None and h["ms"][1] < 100, "a closed port"
    for w in line.machines:
        w.at = ()


async def same_answers(path: Path) -> str:
    texts = ["a line of machines", "that talk to each other", "and nobody in between"]
    async with Line(path, without=["direct"]) as line:
        want = [await line.ask(t) for t in texts]
        assert not any(w.way for w in line.machines)
        before = [w.ws.states for w in line.machines]
    async with Line(path) as line:
        await line.linked()
        start, log = [w.ws.states for w in line.machines], []
        got = await asyncio.gather(*(line.ask(t, log) for t in texts))  # more than the line has places for
        assert got == want, (got, want)
        after = [w.ws.states - s for w, s in zip(line.machines, start)]
        assert not any(after[1:-1]) and after[0] < before[0] / 5, f"states still go through the validator: {after}, {before} without links"
        assert (await line.ask(texts[0], organic=False)) == want[0], "a request of the validator"
        assert not line.failed and not line.failovers
        await where(line)
        # the audits: each machine shows what it kept
        auditor = Auditor(line.path, threads=1)
        for w, l0, l1, calls, _ in log[:len(line.machines)]:
            assert any(isinstance(v, Remote) for c in calls for v in (c[1], c[3])), "nothing was kept"
            ok, why, _ = auditor.replay(l0, l1, await w.show(calls))
            assert ok, f"honest layers {l0} to {l1}: {why}"
        # one that shows something else than what it used
        w, _, _, calls, _ = log[1]
        peers = line.peers[1]
        peers.states = {p: (x and bytes(len(x)), y and bytes(len(y)), s) for p, (x, y, s) in peers.states.items()}
        try:
            await w.show(calls)
            raise AssertionError("other states pass for the ones it used")
        except ValueError:
            pass
        auditor.close()
        return f"{len(line.machines)} machines, {sum(after) / 1024:.0f} KB through the validator instead of {sum(before) / 1024:.0f}"


async def one_layer(path: Path, older="float16") -> str:
    """An audit looks at one layer of a machine: it computes the text again, and shows what it had before and after this layer.
    older: how the machines of the second line write what they keep, those of an older client."""
    checked, auditor = 0, Auditor(str(path), threads=1)
    for without, keeps in (([], "wide16"), (["direct"], older)):
        async with Line(path, without, marks=True, keeps=keeps) as line:
            await (line.ask("hello") if without else line.linked())
            log = []
            await asyncio.gather(*(line.ask(t, log) for t in ("a line of machines", "that talk to each other")))
            for w, l0, l1, calls, _ in log[:len(line.machines)]:
                marks = marks_of(w)
                at = [l0, *(l for l, _ in marks), l1]
                for piece in zip(at, at[1:]):
                    e = auditor.layers(*piece)
                    ok, why, _ = auditor.replay(*piece, *await w.look(calls, (l0, l1), marks, piece, (e.takes, e.gives)))
                    assert ok, f"{piece} of [{l0}, {l1}): {why}"
                    checked += 1
                assert await line.ask("still there?"), "it goes on serving"
            # one that says something else than what it had
            w, l0, l1, _, _ = log[0]
            holder, log = line.holders[0], []
            honest = holder.forward

            def invents(frames):
                y = honest(frames)
                holder.inside = {p: [np.random.default_rng(p).normal(0, 1, len(one) // 4).astype(np.float32).tobytes() for one in inside]
                                 for p, inside in holder.inside.items()}
                return y
            holder.forward = invents
            await line.ask("a line of machines", log)
            calls, marks = next(c for x, _, _, c, _ in log if x is w), marks_of(w)
            e = auditor.layers(*(piece := (l0, marks[0][0])))
            try:
                assert not auditor.replay(*piece, *await w.look(calls, (l0, l1), marks, piece, (e.takes, e.gives)))[0], "it said anything, and passes"
            except ValueError:  # not even numbers
                pass
            # and one that changes it afterwards
            line.peers[0].states = {p: (x, y, [bytes(len(one)) for one in inside]) for p, (x, y, inside) in line.peers[0].states.items()}
            try:
                await w.look(calls, (l0, l1), marks, piece, (e.takes, e.gives))
                raise AssertionError("something else passes for what it had")
            except ValueError:
                pass
    auditor.close()
    return f"{checked} layers checked alone"


def loud(path: Path, to: str) -> Path:
    """The same model, whose second half has numbers that 16 bits cannot write, like the last layers of the true DeepSeek V4 Flash."""
    data = path.read_bytes()
    t, out = table(data, len(data)), Path(to) / path.name
    out.write_bytes(data)
    name, a, b = next(x for x in t.tensors if x[0] == f"blk.{layers(t.facts) // 2}.attn_output.weight")
    np.memmap(out, np.float32, "r+", a, (b - a) // 4)[:] *= 1e6  # they reach 780,000
    return out


def marks_of(w: Worker) -> list:
    return [(l, tuple(Part(*p) for p in parts)) for l, parts in w.shard["marks"]]


async def troubles(path: Path):
    text = "a line of machines"
    async with Line(path) as line:
        want = await line.ask(text)
        await line.linked()
        a, b, c = line.machines[:3]

        async def during(event):
            """An answer in the middle of which something happens."""
            hop, seen = b.ws.send, []

            async def send(data):
                seen.append(1)
                if len(seen) == 10:
                    event()
                await hop(data)
            b.ws.send = send
            log = []
            try:
                got = await asyncio.wait_for(line.ask(text, log), 30)
            finally:
                b.ws.send = hop
            assert got == want, "another answer"
            return log

        # the link is cut: the machine hands its states to the validator, and the reader sees nothing
        log = await during(lambda: line.peers[1].leave())
        assert not b.way.up and not line.failed and not line.failovers, (line.failed, line.failovers)
        assert Auditor(line.path, threads=1).replay(c.shard["l0"], c.shard["l1"], await c.show(next(x for x in log if x[0] is c)[3]))[0]
        assert await line.ask(text) == want and not b.way.up  # not tried again at once
        b.way.retry = 0
        await line.linked()

        # a machine says it received something else: nobody is blamed, their states go through the validator, which will see
        def lies():
            hand = line.peers[2].hand
            line.peers[2].hand = lambda h, x, y, *more: (lambda told, body: (told | ({"x": "0" * 32} if "x" in told else {}), body))(*hand(h, x, y, *more))
        await during(lies)
        assert line.failovers == 1 and not line.failed and not b.way.up
        del line.peers[2].hand
        b.way.retry = 0
        await line.linked()

        # states that cannot be read: the one that sent them fails, not the one that says so
        hand = line.peers[1].hand

        def breaks():
            line.peers[1].hand = lambda h, x, y, *more: hand(h, x, b"\xff" * len(y) if h.get("to") else y, *more)
        try:
            await during(breaks)
            raise AssertionError("no other line could answer")
        except (routing.HTTPException, TimeoutError):
            pass
        assert line.failed and set(line.failed) == {b.name}, line.failed

    # a stranger: no secret, no answer, nothing read. And a machine that is not the one the validator named
    peers = Peers()
    peers.server = await websockets.serve(peers.called, "127.0.0.1", 0, compression=None, logger=links.quiet)
    port, peers.caller = peers.server.sockets[0].getsockname()[1], (7, os.urandom(32))
    peers.deliver = lambda f: (_ for _ in ()).throw(AssertionError("a stranger was obeyed"))
    async with websockets.connect(f"ws://127.0.0.1:{port}") as ws:
        await ws.send(json.dumps({"link": 7, "nonce": "00"}))
        await ws.recv()
        peers.parked[1] = [({"seq": 0}, b""), None, 0.0]
        await ws.send(links.seal(os.urandom(32), links.pack({"pass": 1}, b"states")))
        try:
            await asyncio.wait_for(ws.recv(), 5)
            raise AssertionError("still open")
        except websockets.ConnectionClosed:
            pass
    assert peers.parked[1][1] is None
    try:
        await Peers().dial({"link": 7, "key": os.urandom(32).hex(), "host": "127.0.0.1", "port": port})
        raise AssertionError("took a stranger for its neighbour")
    except ValueError:
        pass
    peers.close()

    # a machine forgets the states of a request some time after its end, and those of a text that goes on only then
    peers = Peers()
    for p, seq, pos in ((1, 0, 0), (2, 0, 9), (3, 1, 0)):
        peers.hand({"pass": p, "seq": seq, "pos": pos, "n": 1, "out": "h", "from": 5}, b"x", b"y")
    peers.forget(0, keep=True)
    peers.forget(1)
    was, links.time.monotonic = links.time.monotonic, lambda: was() + links.KEPT_S + 1
    peers.forget(2)
    assert set(peers.states) == {1, 2} and peers.show([[1, "x"], [2, "x"]]) == b"xx"
    peers.hand({"pass": 4, "seq": 0, "pos": 0, "n": 1, "out": "h", "from": 5}, b"x", b"y")  # another text takes its place
    links.time.monotonic = lambda: was() + 3 * links.KEPT_S
    peers.forget(2)
    assert set(peers.states) == {4}
    links.time.monotonic = was


async def late_or_gone():
    """A machine with a long queue is late, and has more time as long as it answers the others. One that says nothing is gone."""
    w = Worker(None, {"name": "busy"})

    async def waits(answers: int, after: float) -> str:
        beat = asyncio.create_task(beats(answers))
        try:
            async with w.patiently(0.05):
                return await asyncio.sleep(after, "done")
        except TimeoutError:
            return "gone"
        finally:
            beat.cancel()

    async def beats(n):
        for _ in range(n):
            w.heard = time.perf_counter()
            await asyncio.sleep(0.02)
    assert [await waits(0, 0.01), await waits(0, 0.2), await waits(20, 0.2), await waits(99, 1.0)] == ["done", "gone", "done", "gone"]


async def main():
    await late_or_gone()
    if not (TINY / "kimi-k31-moe.gguf").exists():
        sys.exit("no model: scripts/tiny_models.sh makes them")
    for file, name in MODELS.items():
        print(f"{name:14}{await same_answers(TINY / f'{file}.gguf')}, {await one_layer(TINY / f'{file}.gguf')}", flush=True)
    with tempfile.TemporaryDirectory() as d:
        print(f"{'large numbers':14}{await one_layer(loud(TINY / 'glm-dsa-moe.gguf', d), 'wide16')}", flush=True)
    await troubles(TINY / "kimi-k31-moe.gguf")
    print("ok")


asyncio.run(main())
