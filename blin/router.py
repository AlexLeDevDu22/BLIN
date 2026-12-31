"""BLIN router: the routing core of the validator, also usable alone for benchmarks.

Workers dial in. The router finds chains of workers that together cover every layer of the model
(shortest paths over layer boundaries, weighted by measured hop times), runs each generation
through one chain, and moves it to another chain if a worker fails: every activation goes through
the router (star topology), so it can restart the request anywhere from the tokens already made.
A chain (a line) carries up to `slots` requests at once, one per sequence slot of its shards: while
one device computes a token of a request, the next computes a token of another (blin/planner.py).

    uv run python -m blin.router --port 8765
    curl -s localhost:8765/v1/generate -H 'content-type: application/json' -d '{"prompt": "Hello"}'
"""

import argparse
import asyncio
import contextlib
import heapq
import itertools
import math
import random
import secrets
import time
import weakref
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Annotated, Literal

import numpy as np
import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, model_validator

from blin.audit import Inside, held
from blin.engines import MAX_DRAFT, TOP_K, Spec, sampled
from blin.links import Remote, Told, digest, summed
from blin.planner import MAX_SLOTS, Device, chain_ms, pass_ms, stage_ms, units
from blin.timing import DRAFTED, Timing
from blin.wire import PING_S, SILENT_S, Packed, Part, pack, row_bytes, unpack
from blin.worker import AGAIN, forward_frame, rounds
from blin.words import words

ALPHA = 0.2  # weight of a new sample in the moving averages of hop times
ANSWER, PER_PASS = 256, 2.5  # tokens of an answer, and of a pass, when a line is chosen: none of them is known yet
# What makes the network faster (docs/PERFORMANCE.md). Each one can be switched off, to measure what it brings
OPTIMIZATIONS = {
    "mtp": "the last device of a line proposes the next tokens with the model's own draft head",
    "lookup": "text that repeats the prompt or the answer itself is proposed again",
    "adaptive": "a pass carries the number of proposals that makes the most tokens per second on its line",
    "int8": "hidden states travel as 8-bit integers",
    "chunks": "a prompt goes through the line in pieces: a device reads one while the next device reads the one before",
    "batching": "a device computes the passes that wait for it together",
    "cache": "a conversation goes on from what its line still holds: only the new question is read",
    "direct": "a device hands its states to the next one of its line, not to the validator (blin/links.py)",
}
CHUNKS = (32, 64, 128, 256, 512)  # tokens of a piece of prompt
LATE = 0.05  # validation may make a user wait, on a device, for this share of a pass. A user alone then has 84 % of the speed
# of a line without validation, and that line makes 83 % (asks all the time) to 97 % of what validation alone has it make
STINT_MS = 5000  # work of a device with a queue, on which its speed is checked
CHARS = 32  # of a text, for each token of a request: any that is longer does not fit
CREDIT_S = 600  # requests are paid when they end: those of the last minutes may all end now
READ_PAID = 10  # a decision writes nothing: so many tokens of its question pay what one of an answer does. To read them costs a device 6 to 8 times less
KEEP_S = 600  # a conversation is kept this long after its last answer, if no other request needs its place
GAP = "a gap"  # what an engine says when it no longer holds the text a pass goes on from (blin_engine.cpp)
SAMPLE, SHORT = 64, 4  # lines looked at for a request, and weighed in full: the best of 64 is almost the best of a thousand
MIN_COPY = 3  # tokens that must match for the text after them to be proposed
REST = 16  # passes without drafts, once those of a request have taken more time from its line than their words are worth
LONG_COPY = 9  # after a match of this many tokens, the copy goes on by itself: the last device drafts nothing
COPY_P = [0, .20, .48, .57, .62, .66, .71, .74, .77, .80, .82, .84, .86, .88, .90, .92, .95]  # chance that a copied token
# is right after a match of this many (measured on 40 answers of Qwen3.5-0.8B, scripts/bench_prompts.json not included)
_ids = itertools.count(secrets.randbits(50))  # a machine works for several validators: their passes and links must not have the same numbers


def ema(old: float | None, new: float) -> float:
    return new if old is None else (1 - ALPHA) * old + ALPHA * new

WAKE_AFTER_S = 20  # a device without work for this long may have freed its weights

LINK_RETRY_S = 60  # a link that could not be made, or that broke, is tried again after this
SHOWN = 2**23  # bytes of states that a device shows at once, for an audit

class HopError(Exception):
    def __init__(self, worker, error: Exception):
        super().__init__(f"{worker.name}: {type(error).__name__} {error}".strip())
        self.worker = worker


class LinkError(HopError):
    """Something went wrong between two devices that talk directly, and nobody can say which one failed."""

    def __init__(self, before, worker, error: Exception):
        super().__init__(worker, error)
        self.before = before


class Refused(RuntimeError):
    """A device answered that it could not do it."""

    def __init__(self, header: dict):
        super().__init__(header.get("error"))
        self.header = header


@dataclass
class Way:
    """The direct link from a device to the next one."""
    to: "Worker"
    id: int = 0
    up: bool = False
    retry: float = 0.0  # when to try again, if it is not up
    trying: asyncio.Task | None = None
    rtt_ms: float = 0.0


class Worker:
    """A connected device, seen from the router."""
    changes = 0  # of role, layers or line, in all: until the next one the lines stay the same

    def __init__(self, ws, hello: dict):
        self.ws, self.hello, self.name = ws, hello, str(hello.get("name") or "device")[:40]  # chosen by the miner
        self.pending: dict[int, asyncio.Future] = {}
        self.heard = 0.0  # when it last answered
        self.uid = self.hotkey = None  # uid: the number of its key on the subnet, then blin/validator.py, NTH
        self.part = str(hello.get("part") or "")[:16]  # which of the machines of its key, if there are several
        self.seqs: set[int] = set()  # sequence slots taken by requests in flight
        self.runs: dict[int, asyncio.Task] = {}  # what writes the answer of each of them
        self.holds: dict[int, Kept] = {}  # free slots that still hold a conversation
        self.users: dict[int, float] = {}  # slots of users' requests -> when their next pass should come here (perf_counter)
        # validation passes that wait for a moment without users: compute time of each (s), alone and after another one
        self.door: deque[tuple[float, float, asyncio.Future]] = deque()
        self.ahead = 0.0  # compute time of those that went in and are not over (s)
        self.role = "new"  # new, probing, loading, serve, standby, banned
        self.ms = self.unit_ms = None  # decode hop time; time of one more layer
        self.base_ms = 0.0  # time of a hop besides its layers: network, engine overhead (a GPU's is large)
        self.floor_ms = 0.01  # time of a layer measured by the validator itself: in service, never less
        self.engine_ms = 0.0  # compute time of a hop besides its layers, as the device reports it
        self.most = math.inf  # passes per second that its line proved it can compute
        self.unpaid, self.since = 0.0, time.time()  # passes it had the time to compute until then, and was not paid for
        self.rtt_ms = 0.0
        self.kb_ms = 0.0  # time of one more KB on its link, seen on prompts: a burst, after a pause
        self.up_ms = 0.0  # the same on a link that is busy, measured as it joins. 0: not known
        self.slow = 1.0  # how many times longer it takes when it has a queue, on our clock
        self.heard, self.stint = 0.0, (0.0, 0.0, 0)  # its last answer; time taken, time expected and passes, since that was seen
        self.timing = Timing("gpu" if hello.get("gpu") else "cpu")  # how the time of a pass grows with its tokens
        self.at, self.high = (), 0.0  # where it is on the network, once measured, and what it takes to reach it (blin/links.py, locate)
        self.trips, self.located = {None: 0.0}, 0.0  # round trips to other devices, None being the validator, and when they were measured
        self.load_ms = 0.0  # per MiB of the last layers that it did not have, their download included
        self.fetch_ms = 0.0  # what it took to download the next ones, while it went on working
        self.addr = None  # (host, port) where the device before it may call it, if it opened a port
        self.showing = asyncio.Lock()  # held while it shows its work for an audit: its layers must stay until then
        self.due: list[list] = []  # its part of the answers whose clients want a check: [it, l0, l1, calls] (blin/receipts.py)
        self.way: Way | None = None  # its link to the device after it
        self.way_ms = None  # network time of a hop to it on a direct link, from the device before: seen on its present line
        self.failed_at = 0.0
        self.work = deque(maxlen=4000)  # (time, compute ms) of its recent hops, for the dashboard
        self.line = None  # the line of the plan it belongs to
        # several validators (blin/assembly.py): our share of its places, the order it obeys, the layers it has downloaded for the next one, orders it refused in a row
        self.share, self.leaf, self.fetched, self.refused = 1.0, None, None, 0
        self.shard = None
        self.set_shard(hello.get("shard"))

    def __setattr__(self, name, value):
        Worker.changes += name in ("role", "shard", "line")
        super().__setattr__(name, value)

    def set_shard(self, shard: dict | None, role: str | None = None):
        self.shard, self.holds, self.takes, self.gives, self.way_ms, self.marks, self.keeps = shard, {}, (), (), None, (), "float16"
        if shard:
            self.marks = tuple(tuple(Part(*p) for p in parts) for _, parts in shard.get("marks") or ())  # what it keeps inside (Told)
            self.keeps = "wide16" if shard.get("keeps") == "wide16" else "float16"  # and how
            self.takes, self.gives = (tuple(Part(*p) for p in shard[k]) for k in ("in", "out"))  # from the devices before, to those after
            if self.unit_ms is None:  # nothing measured yet: the worker's own benchmark, plus 1 ms of network
                self.unit_ms = (shard["ms_per_token"] + 1.0) / self.units
            self.ms = self.base_ms + self.unit_ms * self.units
        self.role = role or ("serve" if shard else self.role)

    def opened(self, host: str):
        """Where the device before it may call it: the port it says it opened, at the address its connection comes from."""
        port = self.hello.get("port")
        self.addr = (host, port) if type(port) is int and 0 < port < 65536 and host else None

    @property
    def first(self):
        return self.shard["first"]

    @property
    def last(self):
        return self.shard["last"]

    @property
    def units(self) -> int:
        return units(self.shard["l0"], self.shard["l1"], self.shard["n_layer"], self.timing.end)

    def kb(self, dtype: str) -> float:
        """KB that it sends on for each token."""
        return row_bytes(dtype, self.gives) / 1024

    def interrupt(self):
        """Its line stops here: the answers in progress leave it at once, without waiting for the passes on their way."""
        for run in self.runs.values():
            run.cancel()

    def let_in(self):
        """Users first: a validation pass goes in if it should be over before the next pass of a user comes."""
        while self.door:
            alone, after, turn = self.door[0]
            s = after if self.ahead else alone
            if self.users and time.perf_counter() + self.ahead + s > min(self.users.values()):
                break
            self.door.popleft()
            if not turn.done():
                self.ahead += s
                turn.set_result(s)

    @contextlib.asynccontextmanager
    async def between_users(self, s: float, batch: bool = False):
        """Waits for a moment without users long enough for a validation pass of s seconds."""
        turn = asyncio.get_running_loop().create_future()
        self.door.append((s, s / self.timing.lone if batch else s, turn))
        self.let_in()
        try:
            await turn
            yield
        finally:
            if turn.done() and not turn.cancelled():
                self.ahead -= turn.result()
            self.let_in()

    async def forget(self, seq: int, keep: bool = False):
        """The request of a slot is over; the device keeps its text if it may go on. Nobody waits for the reply: the next
        request of the slot comes after this on the connection."""
        try:
            await self.ws.send_bytes(pack({"op": "reset", "seq": seq, "keep": keep, "id": next(_ids)}))
        except Exception:  # a device that is gone has nothing left to forget
            pass

    async def call(self, header: dict, payload: bytes = b"", timeout: float | None = None) -> tuple[dict, bytes]:
        if self.role == "gone":  # nobody would ever answer
            raise ConnectionError(f"{self.name} disconnected")
        rid = next(_ids)
        fut = asyncio.get_running_loop().create_future()
        self.pending[rid] = fut
        try:
            try:
                await self.ws.send_bytes(pack({**header, "id": rid}, payload))
            except Exception as e:  # the socket closed under us
                raise ConnectionError(f"{self.name} disconnected") from e
            h, body = await asyncio.wait_for(fut, timeout)
        finally:
            self.pending.pop(rid, None)
        if not h["ok"]:
            raise Refused(h)
        return h, body

    @contextlib.asynccontextmanager
    async def patiently(self, limit: float):
        """Waits so long for an answer. A device with many requests before this one is late, not gone, as long as it answers the
        others: it has six times longer. A timer looks at it: one more task here would delay every pass by a turn of the loop."""
        loop, start = asyncio.get_running_loop(), time.perf_counter()

        def look():
            nonlocal timer
            more = min(self.heard + limit, start + 6 * limit) - time.perf_counter()
            if more > 0:
                timer = loop.call_later(more, look)
            else:
                deadline.reschedule(loop.time())
        async with asyncio.timeout(None) as deadline:
            timer = loop.call_later(limit, look)
            try:
                yield
            finally:
                timer.cancel()

    @staticmethod
    def kept(calls: list | tuple) -> list[int]:
        """The passes of a request of which only the device has all the states."""
        return sorted({v.at for c in calls for v in c if isinstance(v, (Remote, Told))}) if isinstance(calls, list) else []

    async def shown(self, want: list) -> dict:
        """What this device kept (Remote, Told): its digests say that it is what it used."""
        want, found = list(dict.fromkeys(want)), {}
        while want:
            some = [want.pop(0)]
            while want and sum(r.size for r in some) + want[0].size <= SHOWN:
                some.append(want.pop(0))
            _, body = await self.call({"op": "show", "what": [[r.at, r.side] for r in some]}, timeout=120)
            at = 0
            for r in some:
                found[r] = r.opened(body[at:at + r.size])
                at += r.size
        return found

    async def show(self, calls: list) -> list:
        """The calls of a request with the states that went straight from a device to the next."""
        found = await self.shown([v for _, x, _, y, *_ in calls for v in (x, y) if isinstance(v, Remote)])
        seen = lambda v: found[v] if isinstance(v, Remote) else v
        return [(pos, seen(x), out, seen(y), check) for pos, x, out, y, check, *_ in calls]

    async def look(self, calls: list, ends: tuple[int, int], places: list, piece: tuple[int, int], cut: tuple) -> tuple[list, Inside]:
        """The work of some of its layers only (piece), among those it held (ends), for a request. places: [(layer, parts)], what it makes
        of what crosses each place where it kept what it had. cut: what these layers take and give. What went into them is what it
        kept, for some of the tokens; for the others, it computes the text again. Returns the calls of a device that would hold these
        layers alone, and what this one said it had before and after them, for Auditor.replay."""
        (l0, l1), (a, b), (takes, gives) = ends, piece, cut
        made, total = dict(places), calls[-1][0] + calls[-1][5].n
        mine = tuple(p for p in takes if a != l0 and p.name in {q.name for q in made[a]})  # what its layers before these ones made of it
        came = tuple(p for p in takes if p not in mine)
        want = {l: [c[5]._replace(side=k) for c in calls] for k, l in enumerate(made) if l in piece}
        found = await self.shown([*itertools.chain(*want.values()), *(v for c in calls for v in (c[1],) * bool(came or a == l0) + (c[3],) * (b == l1)
                                                                      if isinstance(v, Remote))])

        def said(l, parts):  # the sums of these parts for every token, and the numbers of some
            sums = held([(c[0], found[t][0]) for c, t in zip(calls, want[l])], total)
            rows = held([(len(sampled(0, c[0])), found[t][1]) for c, t in zip(calls, want[l])], len(sampled(0, total)))
            return [np.hstack([by_name(v, some)[p.name] for p in parts]) for v, some in ((sums, summed(made[l])), (rows, made[l]))]

        def edge(v, parts):  # what came in or went out of all its layers: tokens and scores are as they are
            v = found[v] if isinstance(v, Remote) else v
            return v.pick(parts) if isinstance(v, Packed) else v
        x, sums = [edge(c[1], came) if came or a == l0 else None for c in calls], None
        if mine:
            again, first = [], next((c[1] for c in calls if not isinstance(c[1], np.ndarray)), None)
            for i in range(0, total, AGAIN):  # piece by piece, so that the passes of the others go in between
                n = min(AGAIN, total - i)
                _, body = await self.call({"op": "again", "at": a, "pos": i, "n": n, "of": total, "dtype": first and first.dtype, "passes": [
                    [c[5].at, c[0], c[5].n, [] if first is None else c[1].parts] for c in calls if c[0] < i + n and c[0] + c[5].n > i]}, timeout=120)
                again.append(Packed(body, self.keeps, made[a]).check(n).pick(mine).read())
            again = np.concatenate(again)
            sums, again[sampled(0, total)] = said(a, mine)
            for i, c in enumerate(calls):
                rows = again[c[0]:c[0] + c[5].n]
                rows = by_name(np.pad(rows, ((0, c[5].n - len(rows)), (0, 0))), mine) | (by_name(x[i].read(), came) if came else {})  # refused drafts: nothing
                x[i] = np.hstack([rows[p.name] for p in takes])
        return [(c[0], v, c[2] if b == l1 else "h", edge(c[3], gives) if b == l1 else None, c[4]) for c, v in zip(calls, x)], Inside(
            l1 - l0, mine, sums, b != l1, *(said(b, gives) if b != l1 else ()))

    def credit(self, passes: int) -> float:
        """The share of these passes that it had the time to compute since the last ones, at the speed its line proved. An
        answer that the device knew by heart comes faster, and is not worth more."""
        if not passes or self.most == math.inf:
            return 1.0
        now = time.time()
        self.unpaid, self.since = min(self.unpaid + (now - self.since) * self.most, CREDIT_S * self.most), now
        paid = min(passes, self.unpaid)
        self.unpaid -= paid
        return paid / passes

    def compute_ms(self, n: int, check: int = 0, draft: int = 0, together: int = 1) -> float:
        """Compute time expected for a pass of n tokens, `check` of them drafts, that proposes `draft` more. together: the share
        of each of so many requests that are computed at once."""
        s, b = self.shard, together
        return (self.engine_ms + self.unit_ms / self.timing.unit_ms * self.timing.pass_ms(
            s["l1"] - s["l0"], [n] * b, (check + 1) * b if self.last else 0, [draft] * b if draft and self.last else [])) / b

    def record(self, hop_ms: float, compute_ms: float, n: int = 1, check: int = 0, draft: int = 0, kb: float = 0.0,
               sending_ms: float | None = None):
        """A hop, timed by the router. Its layers cost what the device computed, never less than
        the validator measured itself (a device can look slower than it is, never faster); the rest of
        the hop (network, the validator's own work) is a cost per hop, not per layer, else devices
        holding few layers would be charged the validator's overhead many times over.
        sending_ms: on a direct link, what the bytes took on the connection of the device before."""
        compute, rest = min(compute_ms, hop_ms), max(hop_ms - compute_ms, 0.0)
        if sending_ms is not None:
            if n > MAX_DRAFT + 1:
                return
            self.way_ms = ema(self.way_ms, max(rest - sending_ms, 0.0))
        if n > MAX_DRAFT + 1:  # a prompt: how long its link takes for many bytes
            if kb:
                self.kb_ms = ema(self.kb_ms or None, max(rest - self.rtt_ms, 0.0) / kb)
            return
        expected = self.compute_ms(n, check, draft) - self.engine_ms
        self.unit_ms = ema(self.unit_ms, max(self.unit_ms * max(compute - self.engine_ms, 0.0) / expected, self.floor_ms))
        if sending_ms is None:
            self.rtt_ms = ema(self.rtt_ms, max(rest - self.kb_ms * kb, 0.0))
        self.base_ms = ema(self.base_ms, self.engine_ms + self.rtt_ms)
        self.ms = self.base_ms + self.unit_ms * self.units

    def answered(self, sent: float, n: int, check: int, draft: int):
        """A device with a queue computes without a pause: the time between two of its answers is what a pass takes it, on our
        clock and whatever it says, several computed together included. One that gets slower under load shows here only."""
        before, self.heard = self.heard, time.perf_counter()
        # a prompt says more of its link than of its layers, and this pass may not have been there when it ended the one before
        if n > MAX_DRAFT + 1 or before - sent <= self.rtt_ms / 1000:
            return
        took, expected, passes = self.stint
        # between two of our passes, those of the other validators
        self.stint = took + (self.heard - before) * 1000, expected + self.compute_ms(n, check, draft) / self.share, passes + 1
        if self.stint[0] > STINT_MS and passes > 20:
            self.slow, self.stint = max(self.stint[0] / self.stint[1], 1.0), (0.0, 0.0, 0)

    @property
    def net_ms(self) -> float:
        """What the network takes of a hop to it, on its present line."""
        return self.base_ms - self.engine_ms if self.way_ms is None else self.way_ms

    @property
    def id(self) -> str:
        return f"{self.hotkey or self.name}/{self.part}" if self.part else self.hotkey or self.name

    def describe(self) -> dict:
        s = self.shard
        r = lambda v: None if v is None else round(v, 2)
        return {**{k: self.hello.get(k) for k in ("name", "device", "os", "arch", "cpus", "ram_mib", "mem_mib", "gpu")},
                "uid": self.uid, "hotkey": self.hotkey, "role": self.role, "busy": len(self.seqs),
                "engine": s and s["engine"], "layers": s and [s["l0"], s["l1"]],
                "hop_ms": r(self.ms), "unit_ms": r(self.unit_ms), "base_ms": r(self.base_ms), "rtt_ms": r(self.rtt_ms)}


class LocalWorker(Worker):
    """A shard in the router's own process: the validator's copy of the whole model."""

    def __init__(self, engine, shard: dict, pool):
        super().__init__(None, {"name": "validator (whole model)", "shard": shard})
        self.engine, self.pool = engine, pool

    async def forget(self, seq, keep=False):
        await asyncio.get_running_loop().run_in_executor(self.pool, self.engine.reset, seq)

    async def call(self, header, payload=b"", timeout=None):
        t0 = time.perf_counter()
        body = await asyncio.get_running_loop().run_in_executor(self.pool, forward_frame, self.engine, header, payload)
        return {"ok": True, "ms": (time.perf_counter() - t0) * 1000}, body


@dataclass
class Kept:
    """A conversation that the devices of a line still hold, in the slot of its last request."""
    line: list[Worker]
    slot: int
    text: str  # all of it, the last answer included
    ids: list[int]
    held: int  # how many of these tokens the devices hold: the last one may never have been computed
    log: dict | None  # what each device was given for them: an audit of the next answer starts from there
    t: float = field(default_factory=lambda: time.time())

    def alive(self) -> bool:
        return all(w.holds.get(self.slot) is self for w in self.line)


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class GenerateRequest(BaseModel):
    prompt: str = ""
    messages: list[Message] | None = None  # a conversation, instead of a prompt
    max_tokens: int | None = Field(64, ge=1)  # None: until the model stops, or its context is full
    temperature: float = Field(0.0, ge=0.0, le=2.0)
    top_p: float = Field(1.0, gt=0.0, le=1.0)
    stop: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field([], max_length=4)  # the answer ends before one of these
    seed: int | None = None
    chat: bool = True
    options: list[Annotated[str, Field(min_length=1, max_length=8)]] | None = Field(None, min_length=2, max_length=TOP_K // 2)
    # a decision: nothing is written, the answer is how likely each of these is to be the next word

    @model_validator(mode="after")
    def question(self):
        if self.options:
            self.max_tokens, self.temperature = 1, 0.0
        if self.messages is not None:
            roles = [m.role for m in self.messages]
            roles = roles[1:] if roles[:1] == ["system"] else roles
            if roles != (["user", "assistant"] * len(roles))[:len(roles)] or not len(roles) % 2:
                raise ValueError("a conversation is the user and the assistant in turn, from the user to the user, "
                                 "maybe after a system message")
            self.prompt = self.messages[-1].content
        elif not self.prompt:
            raise ValueError("a prompt or messages are needed")
        return self


def check_topk(y: np.ndarray):
    """Rejects output no honest shard returns; whether the numbers are right is for the audits."""
    ids, logits = y[..., :TOP_K], y[..., TOP_K:2 * TOP_K]
    if y.shape[-1] < 2 * TOP_K or not np.isfinite(y).all() or (ids < 0).any() or (ids != np.floor(ids)).any() \
            or (np.diff(logits) > 0).any() or (np.diff(np.sort(ids)) == 0).any():
        raise ValueError(f"malformed top-{TOP_K}")


def read_last(y: np.ndarray, out: str, check: int, draft: int) -> Spec:
    """The answer of the last device of a line, whatever it was asked: malformed, it is refused."""
    if out == "k":
        check_topk(y)
        return Spec(0, y[None], np.empty(0, np.int32), np.empty(0, np.float32))
    if check < 0:  # a piece of prompt: nothing to say yet
        if len(y) != 2 or y.any():
            raise ValueError("malformed speculation")
        return None
    if len(y) < 2 or not 0 <= y[0] <= check or not 0 <= y[1] <= draft or len(y) != 2 + (y[0] + 1) * 2 * TOP_K + 2 * y[1]:
        raise ValueError("malformed speculation")
    r = Spec.read(y)
    check_topk(r.topk)
    if not np.isfinite(r.p).all() or (r.drafts < 0).any():
        raise ValueError("malformed drafts")
    return r


def shortest_chain(workers: list[Worker]) -> list[Worker] | None:
    """Fastest chain covering [0, n_layer): shortest path over layer boundaries, edge = worker."""
    if not workers:
        return None
    n_layer = workers[0].shard["n_layer"]
    best = {0: (0.0, [])}
    for a in sorted({0} | {w.shard["l0"] for w in workers}):
        if a not in best:
            continue
        for w in workers:
            if w.shard["l0"] == a:
                cost = best[a][0] + w.ms
                if w.shard["l1"] not in best or cost < best[w.shard["l1"]][0]:
                    best[w.shard["l1"]] = (cost, best[a][1] + [w])
    return best.get(n_layer, (0, None))[1]


def by_name(rows: np.ndarray, parts) -> dict[str, np.ndarray]:
    ends = np.cumsum([0, *(p.width for p in parts)]).tolist()
    return {p.name: rows[:, a:b] for p, a, b in zip(parts, ends, ends[1:])}


def crossings(chain: list[Worker]) -> list[tuple[Part, ...]]:
    """All that goes with a token before each device of a line, and after the last: the parts made so far that a device still reads."""
    made, cuts = [], [()]
    for i, w in enumerate(chain[:-1]):
        made += w.gives
        read = {p for later in chain[i + 1:] for p in later.takes}
        cuts.append(tuple(p for p in made if p in read))
    return [*cuts, ()]


def disjoint_chains(workers: list[Worker]) -> list[list[Worker]]:
    """Chains that share no worker, fastest first: requests on different chains run in parallel."""
    chains, left = [], list(workers)
    while (c := shortest_chain(left)) is not None:
        chains.append(c)
        left = [w for w in left if w not in c]
    return chains


class Copy:
    """Finds where the last tokens of a text were already written, to propose what came next there: code that is
    edited, lists, quotes."""

    def __init__(self):
        self.text: list[int] = []
        self.ends: dict[tuple, list[int]] = {}  # each run of MIN_COPY tokens -> the positions after it

    def add(self, tokens):
        for t in tokens:
            self.text.append(int(t))
            if len(self.text) >= MIN_COPY:
                self.ends.setdefault(tuple(self.text[-MIN_COPY:]), []).append(len(self.text))

    def after(self, drafts: list[int], most: int) -> tuple[int, list[int]]:
        """(tokens that match, up to `most` tokens to propose) after the text and these drafts."""
        t, best, at = self.text + drafts, 0, 0
        for end in reversed(self.ends.get(tuple(t[-MIN_COPY:]), [])[-32:]):
            n = MIN_COPY
            while n < end and n < 64 and t[end - 1 - n] == t[-1 - n]:
                n += 1
            if end < len(t) and n > best:  # the latest of the longest
                best, at = n, end
        size = len(t)
        for i in range(most if best else 0):
            t.append(t[at + i])  # the copy may run into itself: a text that repeats goes on
        return best, t[size:]


MASK = (1 << 64) - 1


def mix(x):
    """splitmix64, on an int or an array of uint64."""
    if isinstance(x, int):
        return int(mix(np.array([x & MASK], np.uint64))[0])
    with np.errstate(over="ignore"):
        x = x + np.uint64(0x9E3779B97F4A7C15)
        x = (x ^ (x >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        x = (x ^ (x >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
        return x ^ (x >> np.uint64(31))


def scores(topk: np.ndarray, temperature: float, seed: int, pos: int) -> tuple[np.ndarray, np.ndarray]:
    """The candidates for position `pos`, from the top-K before it, and their logits, noise included. The noise comes
    from the seed, the position and the token id alone (Gumbel-max sampling): a request gets the same answer whoever
    draws it, on any line, and however many drafted tokens a pass checks. Same function in blin_engine.cpp."""
    ids, logits = topk[:TOP_K], topk[TOP_K:2 * TOP_K].astype(np.float64)
    if temperature <= 0:
        return ids, logits
    u = ((mix(np.uint64(mix(seed ^ mix(pos))) ^ ids.astype(np.uint64)) >> np.uint64(11)).astype(np.float64) + 0.5) / 2**53
    return ids, logits - temperature * np.log(-np.log(u))


def choose(topk: np.ndarray, temperature: float, seed: int, pos: int, top_p: float = 1.0) -> int:
    ids, s = scores(topk, temperature, seed, pos)
    if top_p < 1 and temperature > 0:  # only the likeliest words, until they make this share. The last device ignores it
        p = np.exp((topk[TOP_K:2 * TOP_K] - topk[TOP_K]) / temperature)
        s[np.cumsum(p) - p >= top_p * p.sum()] = -np.inf
    return int(ids[np.argmax(s)])


def shown(answer: str, stop: list[str]) -> tuple[str, bool]:
    """What a user may see of an answer that goes on, without what may begin a stop string; and whether it met one."""
    if at := [i for s in stop if (i := answer.find(s)) >= 0]:
        return answer[:min(at)], True
    return answer[:len(answer) - max((n for s in stop for n in range(1, len(s)) if answer.endswith(s[:n])), default=0)], False


class Router:
    def __init__(self, model: str, wire: str = "float16", slots: int = 1, without=(), quant: str = "Q8_0"):
        self.model, self.wire, self.tok = model, wire, words(model, quant)
        self.workers: list[Worker] = []
        # who waits for a place: users in order, those whose answer has begun first (begun or not, rank, what wakes them,
        # what finds them a place); and the requests for one line or of the validator
        self.users: list[tuple[bool, int, asyncio.Future, Callable]] = []
        self.others: list[tuple[asyncio.Future, Callable]] = []
        self.slots = slots  # requests a line carries at once, at least (blin/planner.py)
        self.max_ctx = 4096  # tokens per request, prompt and answer
        self.waiting = 0  # requests of users that wait for a line
        self.on_failure = None  # callback(worker, error) when a worker fails a request
        self.trusted = lambda w: True  # whether a worker may serve user requests
        self.testing = True  # the validator's own requests, which a demo can switch off
        if unknown := set(without) - set(OPTIMIZATIONS):
            raise ValueError(f"no such optimization: {', '.join(unknown)}")
        self.on = set(OPTIMIZATIONS) - set(without)
        # tokens the last device of a line may propose for the next pass. It stops when the chance that all its
        # proposals are right falls below min_p
        self.draft, self.min_p = 4 if "mtp" in self.on else 0, 0.2
        self.costs: dict[tuple, tuple] = {}  # time of a pass of 1, 2... tokens on a line
        self.paces: dict[tuple, tuple] = {}  # line -> what line_ms and pace say of it, until when
        self.lines = -1, []  # the lines, and how many changes there had been then
        self.kept = weakref.WeakValueDictionary()  # text -> the conversation that a line still holds (Worker.holds)

    def tests_on(self, line: list[Worker]) -> bool:
        """Switched off, tests still prove a line with a new device: before that, it cannot serve users."""
        return self.testing or not all(map(self.trusted, line))

    def ready(self) -> list[Worker]:
        return [w for w in self.workers if w.role == "serve" and w.shard and w.shard["model"] == self.model]

    def chains(self) -> list[list[Worker]]:
        if self.lines[0] != Worker.changes:
            by_line = {}  # the lines of a plan never swap members; without a plan (line None) any chain will do
            for w in self.ready():
                by_line.setdefault(w.line, []).append(w)
            self.lines = Worker.changes, [c for k in sorted(by_line, key=lambda k: (k is None, k or 0))
                                          for c in disjoint_chains(by_line[k])]
            self.paces, self.costs = {}, {}  # of lines that may be gone
        return list(self.lines[1])

    def notify(self, places: float = math.inf):
        """Gives the free places (this many at most) to the requests that wait: users first, in their order. A place is
        theirs at once: a question asked in the meantime cannot take it, or someone could wait for ever."""
        while self.users and places > 0:
            _, _, turn, take = self.users[0]
            if not turn.done():
                if not (place := take()):
                    break
                turn.set_result(place)
                places -= 1
            heapq.heappop(self.users)
        waiting, self.others = self.others, []
        for turn, take in waiting:
            if not turn.done():
                if place := take():
                    turn.set_result(place)
                else:
                    self.others.append((turn, take))

    async def pump(self, w: Worker):
        """Delivers a worker's replies until it disconnects, then forgets it."""
        self.workers.append(w)
        Worker.changes += 1
        self.notify()
        try:
            while True:
                h, body = unpack(await w.ws.receive_bytes())
                w.heard = time.perf_counter()
                fut = w.pending.get(h.get("id"))
                if fut and not fut.done():
                    fut.set_result((h, body))
        except WebSocketDisconnect:
            pass
        finally:
            self.workers.remove(w)
            w.role = "gone"
            w.interrupt()
            for fut in w.pending.values():
                if not fut.done():
                    fut.set_exception(ConnectionError(f"{w.name} disconnected"))
            self.notify()

    def device(self, w: Worker, proved: bool = False) -> Device:
        """A device as the planner sees it: what the passes of this network cost it, now or in its speed test."""
        layer, *rest = w.timing.usual("mtp" in self.on, 3 if "batching" in self.on and self.slots > 1 else 1)
        return Device(w.id, w.hello.get("mem_mib") or 0,
                      (w.floor_ms if proved else w.unit_ms * w.slow) * layer / w.timing.unit_ms, w.base_ms, *rest, kb_ms=w.up_ms,
                      at=w.at, mib_ms=w.load_ms, port="direct" in self.on and w.addr is not None,
                      disk_mib=w.hello.get("disk_mib") or math.inf)

    def line_slots(self, chain: list[Worker]) -> int:
        """Requests this line carries at once: the sequence slots of its shards."""
        return min(w.shard.get("n_seq", self.slots) for w in chain)

    def line(self, chain: list[Worker]) -> list[tuple[Device, int, int]]:
        return [(replace(self.device(w), rtt_ms=w.engine_ms + w.net_ms, at=()), w.shard["l0"], w.shard["l1"]) for w in chain]

    def linked(self, a: Worker, b: Worker) -> int:
        """The link by which a may hand its states straight to b, the next one of its line. 0: none yet, but they are being linked, if they can."""
        if "direct" not in self.on or not b.addr or not a.hello.get("direct") or self.dtype(a) != self.dtype(b):
            return 0
        if a.way is None or a.way.to is not b:
            a.way = Way(b)
        if not a.way.up and not a.way.trying and time.perf_counter() > a.way.retry:
            a.way.trying = asyncio.create_task(self.link(a, a.way))
        return a.way.id if a.way.up else 0

    @staticmethod
    async def blame(a: Worker, b: Worker, e: Exception, x: Remote) -> HopError:
        """Whose failure it is when b fails on states that a handed to it."""
        said = e.header if isinstance(e, Refused) else {}
        if isinstance(e, TimeoutError) or said and said.get("x") != x.digest:
            return LinkError(a, b, e)
        if said.get("bad"):  # it says that they cannot be read. We look at them ourselves
            try:
                await a.show([(0, None, "h", x._replace(side="y", of=x.parts), 0)])
            except Exception as why:
                return HopError(a, why)
        return HopError(b, e)

    @staticmethod
    def unlink(a: Worker):
        if a.way:
            a.way.up, a.way.retry = False, time.perf_counter() + LINK_RETRY_S

    @staticmethod
    async def link(a: Worker, way: Way):
        """Introduces two devices: the same secret for both, then the first calls the second."""
        both, (host, port) = {"link": next(_ids), "key": secrets.token_hex(32)}, way.to.addr
        try:
            await way.to.call({"op": "meet", **both}, timeout=10)
            h, _ = await a.call({"op": "dial", **both, "host": host, "port": port}, timeout=20)
            way.id, way.up, way.rtt_ms = both["link"], True, float(h["rtt_ms"])
        except Exception:  # no way through: the validator goes on carrying the states
            way.retry = time.perf_counter() + LINK_RETRY_S
        finally:
            way.trying = None

    def _times(self, chain: list[Worker]) -> tuple[float, float, np.ndarray]:
        key, now = tuple((id(w), w.shard["l0"]) for w in chain), time.perf_counter()
        until, times = self.paces.get(key, (-1e9, None))
        if now > until:  # measured times move slowly, and a choice among hundreds of lines asks for all of them
            line, prof = self.line(chain), {"n_layer": chain[0].shard["n_layer"], "cuts": {w.shard["l1"]: w.gives for w in chain}, "head_ctx_mib": "mtp" in self.on,
                                             "moe": chain[0].timing.like == "moe"}
            times = stage_ms(line, prof), chain_ms(line, prof), pass_ms(line, prof, np.arange(1, MAX_SLOTS + 1))
            self.paces[key] = now + random.uniform(2, 6), times
        return times

    def line_ms(self, chain: list[Worker]) -> tuple[float, float]:
        """(stage, latency) of a line from measured times: it makes a pass every `stage` ms when full,
        and a pass of one request takes `latency` ms (blin/planner.py)."""
        return self._times(chain)[:2]

    def pace(self, chain: list[Worker]) -> float:
        """ms of a pass of one more user on this line: validation only fills the time they leave."""
        return self._times(chain)[2][min(self.used(chain, users=True), MAX_SLOTS - 1)]

    def dtype(self, w: Worker) -> str:
        """How hidden states travel to and from a device."""
        return "int8" if "int8" in self.on and w.shard.get("int8") else self.wire

    def pass_cost(self, chain: list[Worker], user: bool = False) -> tuple[np.ndarray, float, np.ndarray]:
        """(ms of a pass of 1, 2... tokens, ms of one more round of drafts, ms of a pass by its number of tokens and of rounds) for
        a request on this line. Alone, it waits for the whole line; with others, for its turn on the slowest device, which computes
        together those that wait there. All of them wait for a round."""
        busy, now = max(len(w.users if user else w.seqs) for w in chain) or 1, time.perf_counter()
        b = min(max(busy // len(chain), 1), 8) if "batching" in self.on else 1
        key = busy, *map(id, chain)
        at, cost = self.costs.get(key, (-1e9, None))
        if now - at > 2:
            kb = [w.kb(self.dtype(w)) for w in chain]
            alone, shared = (np.array([[w.compute_ms(n, n - 1, 0, k) for n in range(1, MAX_DRAFT + 2)] for w in chain]) for k in (1, b))
            rest = np.array([[w.net_ms + n * size * (w.up_ms or w.kb_ms) for n in range(1, MAX_DRAFT + 2)]
                             for w, size in zip(chain, kb)])
            one, each = (chain[-1].compute_ms(1, 0, 1, k) - chain[-1].compute_ms(1, 0, 0, k) for k in (1, b))
            line, rounds, sizes = (alone + rest).sum(0), np.arange(2 * self.draft + 1), np.arange(MAX_DRAFT + 1)
            turn = busy * np.maximum(shared[:-1].max(0, initial=0)[:, None], shared[-1][:, None] + each * rounds)
            cost = np.maximum(line, turn[sizes, sizes.clip(max=rounds[-1])]), busy * each, np.maximum(line[:, None] + one * rounds, turn)
            self.costs[key] = now, cost
        return cost

    def reading(self, chain: list[Worker], n: int) -> tuple[float, int]:
        """(ms before the first word, into how many pieces the prompt is cut) for a prompt of n tokens, at best. The
        first piece goes through the whole line; the others follow it at the pace of the slowest device, or link."""
        def ms(k):
            size = math.ceil(n / k)
            compute = [w.compute_ms(size) for w in chain]
            links = [size * w.kb(self.dtype(w)) * w.kb_ms for w in chain]
            return sum(w.rtt_ms if w.way_ms is None else w.way_ms for w in chain) + sum(compute) + sum(links) + (k - 1) * max(compute + links)
        # every device must know how to say nothing (out "s", check -1), or a whole answer would come after each piece
        if "chunks" not in self.on or not all(w.shard.get("max_draft") for w in chain):
            return ms(1), 1
        return min((ms(k), k) for k in {1, *(math.ceil(n / size) for size in CHUNKS)})

    def choose_drafts(self, cost: np.ndarray, text: Copy, drafts: list[int], p: list[float], room: int) -> tuple[list[int], bool]:
        """What the next pass proposes: the drafts of the last device, then a copy of what followed the same words
        before. Returns them, and whether they come from a long copy, which needs no drafts."""
        match = 0
        if "lookup" in self.on:
            match, more = text.after(drafts, room - len(drafts))
            drafts, p = drafts + more, p + [COPY_P[min(match + i, 16)] for i in range(len(more))]
        drafts, chance = drafts[:room], np.cumprod(p[:room])
        if "adaptive" in self.on:
            tokens = 1 + np.concatenate([[0.0], np.cumsum(chance)])  # expected from a pass with 0, 1, 2... drafts
            n = int(np.argmax(tokens / cost[:len(tokens)]))
        else:
            n = int((chance >= self.min_p).sum())
        return drafts[:n], match - len(drafts) >= LONG_COPY

    @staticmethod
    def used(chain: list[Worker], users: bool = False) -> int:
        return len(set().union(*(w.users if users else w.seqs for w in chain)))

    @staticmethod
    def free_slot(chain: list[Worker], top: int) -> int | None:
        """A free slot of a line: one that holds no conversation, else the one whose conversation ended first."""
        used = set().union(*(w.seqs for w in chain))
        age = lambda k: max((w.holds[k].t for w in chain if k in w.holds), default=0.0)
        return min((k for k in range(top) if k not in used), key=age, default=None)

    def recall(self, text: str) -> Kept | None:
        """The longest conversation that this text goes on with and that a line still holds."""
        end = len(text) if self.tok.close else 0
        while end and (end := text.rfind(self.tok.close, 0, end)) > 0:
            if (c := self.kept.get(text[:end])) and c.alive():
                return c
        return None

    def keep(self, c: Kept):
        self.kept[c.text] = c
        for w in c.line:
            w.holds[c.slot] = c
        loop, ref = asyncio.get_running_loop(), weakref.ref(c)  # once its slot is taken, nothing else keeps it in memory

        async def drop():
            for w in c.line if (c := ref()) else ():
                if w.holds.get(c.slot) is c:
                    del w.holds[c.slot]
                    await w.forget(c.slot)
        loop.call_later(KEEP_S, lambda: loop.create_task(drop()))

    async def acquire(self, organic: bool = True, timeout: float = 60.0, want: list[int] | None = None, prompt: int = 32,
                      answer: int = ANSWER, kept: Kept | None = None, begun: bool = False) -> tuple[list[Worker], int, Kept | None]:
        """Takes a free slot on a line: the line asked for (by miner uids) if it still exists; else, for
        a user, the proven line that will end its answer first, for validation a random line.
        Validation never takes the last slot of a line, and gives its own when users need more.
        kept: the conversation the request goes on with; returned if the line taken is the one that holds it.
        begun: its user is already reading the answer, it goes first."""
        def top(line):
            return self.line_slots(line) if organic else max(self.line_slots(line) - 1, 1)

        def gives(line):  # a validation request that can end for a user, paid for what it made
            return next((run for i, run in line[0].runs.items() if i not in line[0].users and not run.cancelling()), None)

        def free(lines, arrives):
            if not want and organic and any(all(map(self.trusted, c)) for c in lines):
                lines = [c for c in lines if all(map(self.trusted, c))]  # users ride proven lines
            return [c for c in lines if self.used(c) < top(c) or arrives and gives(c)]

        def slot(line):  # the one that holds the conversation, if it is still there and free
            if kept and kept.line == line and kept.alive():
                return line, kept.slot, kept
            return line, self.free_slot(line, top(line)), None

        def eta(choice):  # expected ms of the whole answer, with the requests already in flight on that line
            line, _, mine = choice
            return self.reading(line, prompt - (mine.held if mine else 0))[0] + min(answer, ANSWER) / PER_PASS * self.pace(line)

        def take(arrives=False):  # a place, if there is one; a user who arrives may have one that validation gives
            nonlocal want
            lines = self.chains()
            if want:
                line = next((c for c in lines if [w.uid for w in c] == want), None)
                lines = [line] if line else lines
                want = want if line else None  # that line is gone (new plan): any line will do
            if not (found := len(lines) > SAMPLE and free(random.sample(lines, SAMPLE), arrives) or free(lines, arrives)):
                return None
            if organic:
                best = heapq.nsmallest(SHORT, found, key=self.pace)
                best += [kept.line] if kept and kept.alive() and kept.line in lines else []
                chain, k, mine = min(map(slot, best), key=eta)
                if k is None:
                    gives(chain).cancel()
                    return None
            else:
                chain, k, mine = slot(random.choice(found))
            for w in chain:
                w.seqs.add(k)
                w.holds.pop(k, None)
                if organic:
                    w.users[k] = 0.0  # it may come at any time
            return chain, k, mine

        if place := take(arrives=organic):
            return place
        turn = asyncio.get_running_loop().create_future()
        if organic and not want:
            heapq.heappush(self.users, (not begun, next(_ids), turn, take))
        else:
            self.others.append((turn, take))
        self.waiting += organic
        given = lambda: turn.done() and not turn.cancelled()
        try:
            return await asyncio.wait_for(turn, timeout)
        except TimeoutError:
            if given():  # at the last moment
                return turn.result()
            raise HTTPException(503, "every line is busy: ask again in a minute" if self.chains() else "no complete chain of miners is available") from None
        except asyncio.CancelledError:
            if given():
                self.release(*turn.result()[:2])
            raise
        finally:
            self.waiting -= organic

    def release(self, chain: list[Worker], k: int):
        for w in chain:
            w.seqs.discard(k)
            w.runs.pop(k, None)
            w.users.pop(k, None)
            w.let_in()
        self.notify(1)  # one place, one user: to wake all of them, when hundreds wait, would stop everything else

    def text(self, req: GenerateRequest) -> str:
        """What the model reads. Each answer of a conversation follows what the model read before it, as when it wrote it
        (the model's own template may take back its empty thoughts): a line that still holds the text goes on from there."""
        if not req.chat:
            return req.prompt
        text, turn = "", []
        for m in req.messages or [Message(role="user", content=req.prompt)]:
            if m.role == "assistant":
                text += m.content
                continue
            turn.append(m.model_dump())
            if m.role == "user":
                text += self.tok.chat(turn, more=bool(text))
                turn = []
        return text

    def likely(self, options: list[str], row: np.ndarray) -> list[float]:
        """How likely each option is to be the next word, among the TOP_K words that the last device tells: 0 for one that is not."""
        ids, p = row[:TOP_K].astype(int), np.exp(row[TOP_K:2 * TOP_K] - row[TOP_K])
        same = lambda o: [t for v in (o, " " + o) if len(t := self.tok.encode(v, start=False)) == 1]
        return [round(float(p[np.isin(ids, same(o))].sum() / p.sum()), 6) for o in options]

    def encode(self, req: GenerateRequest) -> list[int]:
        return self.tok.encode(self.text(req))

    async def generate(self, req: GenerateRequest, emit=None, audit: list | None = None, organic: bool = True,
                       chain: list[Worker] | None = None, want: list[int] | None = None) -> dict:
        """Runs one generation. emit(kind, **data) streams progress; `audit`, if given, receives the work of every
        device on the lines that wrote the answer: (worker, l0, l1, calls, tokens the line made after the first),
        each call being (pos, input, out, output, drafts to check, what it had between its layers: Told, or None)."""
        emit = emit or (lambda kind, **data: None)
        text = self.text(req)
        if len(text) > CHARS * self.max_ctx:  # before anything reads it
            raise HTTPException(400, f"this text is too long: a request holds {self.max_ctx} tokens")
        kept = self.recall(text) if organic and not chain and "cache" in self.on else None
        ids = [*kept.ids, *self.tok.encode(text[len(kept.text):], start=False)] if kept else self.tok.encode(text)
        if req.max_tokens is None:
            req = req.model_copy(update={"max_tokens": max(self.max_ctx - len(ids), 1)})
        if len(ids) + req.max_tokens > self.max_ctx:  # before any miner sees it: a full context is not their fault
            raise HTTPException(400, f"the prompt ({len(ids)} tokens) and max_tokens ({req.max_tokens}) exceed "
                                     f"the {self.max_ctx} tokens of a request")
        seed = (random.getrandbits(63) if req.seed is None else req.seed) & MASK
        out: list[int] = []
        timing = {"t0": time.perf_counter(), "t_first": None, "decode_s": 0.0, "decoded": 0, "passes": 0, "cached": 0, "held": 0}
        failovers = stuck = 0  # devices lost in all, and in a row without a new word
        while True:
            c, k, kept = (chain, 0, None) if chain else await self.acquire(
                organic, want=want, prompt=len(ids) + len(out), answer=req.max_tokens - len(out), kept=kept, begun=bool(out))
            log, kept_now, hops = {} if audit is not None else None, None, {w: [] for w in c}
            emit("chain", chain=[w.describe() for w in c], slot=k)
            stop = None if organic else lambda c=c: not self.tests_on(c)
            if not chain:  # idle devices may have freed their weights: all of them load at once, not in turn
                for w in c:
                    if not w.work or time.time() - w.work[-1][0] > WAKE_AFTER_S:
                        asyncio.create_task(self._wake(w))
            before, had, timing["read"] = timing["decoded"], len(out), 0

            def owed(*but: Worker):
                if audit is not None:
                    made = timing["decoded"] - before + (timing["read"] / READ_PAID if req.options else 0)
                    audit.extend((w, w.shard["l0"], w.shard["l1"], calls, made) for w, calls in log.items() if w not in but)
            run = asyncio.ensure_future(self._run(c, k, ids, out, req, seed, emit, log, timing, hops, organic, stop, kept))
            for w in c:
                w.runs[k] = run
            try:
                try:
                    done = await run
                except asyncio.CancelledError:
                    if asyncio.current_task().cancelling():  # nobody waits for the answer any more
                        owed()
                        raise
                    # Its line stops (Worker.interrupt). A validation request ends there, and a user's goes on on another line:
                    # the devices never wait for an answer to end before they take their new layers
                    done = False
                    if gone := next((w for w in c if w not in self.workers), None):
                        raise HopError(gone, ConnectionError("disconnected"))
                if done and organic and not chain and not req.options and "cache" in self.on and all(w.shard.get("max_draft") for w in c):
                    kept_now = Kept(c, k, text + self.tok.decode(out), ids + out, timing["held"], log)
                owed()
                if done or not organic:
                    break
                emit("moved", tokens=len(out))
            except HopError as e:
                between = isinstance(e, LinkError)
                owed(e.worker, *([e.before] if between else []))  # the answer goes on with what the others made
                failovers += 1
                stuck = stuck + 1 if len(out) == had else 0
                if between:  # the validator carries their states again, and will see
                    self.unlink(e.before)
                elif self.on_failure:
                    self.on_failure(e.worker, e)
                emit("failover", worker=e.worker.name, uid=e.worker.uid, error=str(e), tokens=len(out))
                want = None  # the line asked for is broken: continue on any line
                if chain or stuck > 3:
                    raise HTTPException(502, f"generation failed: {e}") from e
            finally:
                for w in c:
                    await w.forget(k, keep=kept_now is not None)
                if kept_now:
                    self.keep(kept_now)
                if not chain:
                    self.release(c, k)
        per_worker = []
        for w in c:
            hs = hops[w] or [(0.0, 0.0)]
            hop, comp = float(np.mean([h for h, _ in hs])), float(np.mean([x for _, x in hs]))
            per_worker.append({"name": w.name, "uid": w.uid, "device": w.hello.get("device"), "engine": w.shard["engine"],
                               "layers": [w.shard["l0"], w.shard["l1"]], "hop_ms": round(hop, 2),
                               "compute_ms": round(comp, 2), "network_ms": round(hop - comp, 2)})
        t_first = timing["t_first"] or time.perf_counter()
        answer, stopped = shown(self.tok.decode(out), req.stop)
        return {
            "text": answer if stopped else self.tok.decode(out),
            "token_ids": out,
            "prompt_tokens": len(ids),
            "cached_tokens": timing["cached"],
            "tokens": len(out),
            "cut": (len(out) >= req.max_tokens or not done) and not stopped,
            "ttft_ms": round((t_first - timing["t0"]) * 1000, 1),
            "decode_tok_s": round(timing["decoded"] / timing["decode_s"], 2) if timing["decoded"] else None,
            "tokens_per_pass": round(timing["decoded"] / timing["passes"], 2) if timing["passes"] else None,
            "wire_bytes_per_token_per_hop": round(max(w.kb(self.dtype(w)) for w in c) * 1024),
            "failovers": failovers,
            "chain": per_worker,
        } | ({"options": self.likely(req.options, timing["first"])} if req.options and "first" in timing else {})

    async def _run(self, chain, k, ids, out, req, seed, emit, log, timing, hops, user, stop=None, kept=None) -> bool:
        """Prefills the prompt and the tokens made so far, but for those the line holds already (kept), then decodes until
        done, or until stop() (False). It can be cancelled at any time: `out` and `timing` then tell what was made.

        A pass carries the last token and, behind it, drafts of the next ones (speculation): the line computes them
        together, for little more than one token and the same time on the network. The last device says which drafts
        were right and proposes the next ones; the router checks its choice on the scores. The next pass starts after
        the last right token: every device then takes back the drafts that were refused."""
        last = chain[-1]
        room = min(w.shard.get("max_draft") or 0 for w in chain)  # drafts a pass of this line can carry
        x, pos, drafts, text = np.array(ids + out, np.int32), 0, [], Copy()
        text.add(ids + out)
        copying, per_pass, prompt = False, 2.0, True
        # its passes with drafts: their words, and their time in passes without any. It starts as if 8 had brought a fifth more
        words, spent, rest, drafted = 9.6, 8.0, 0, False
        seen, told = shown(self.tok.decode(out), req.stop)[0], len(out)
        if kept:
            x, pos = x[kept.held:], kept.held
            if log is not None:  # an audit starts from what the devices held; their answers were open to one back then
                log.update({w: [(*call[:3], None, -1, call[5]) for call in kept.log[w]] for w in chain})
        timing["cached"] = pos
        away: dict[Worker, float] = {}  # s between two passes of a user on a device: validation may use it
        left: dict[Worker, float] = {}

        cuts = crossings(chain)

        async def forward(x, pos, check=0, draft=0, min_p=0.0, step=0.0) -> tuple[Spec | None, list[dict]]:
            """Takes tokens through the line. Returns what its last device says, and the time of each hop. Two devices that are
            linked hand the states to each other: the validator only says what to do with them. For a user, it tells all the
            devices at once, before the states get there."""
            n, detail, tokens, crossed, at = len(x), [], x, {}, next(_ids)  # crossed: the parts that we have, by name
            asked = {"check": check, "draft": draft, "min_p": min_p, "step": step}
            direct = [0, *(self.linked(a, b) for a, b in zip(chain, chain[1:])), 0]  # before each device, and after it
            given, ours = "", False  # digest of the states on their way to the next device, and whether we carry them after all

            def order(i: int) -> tuple[dict, bytes]:
                """What a device has to do, and the tokens it needs for it."""
                w = chain[i]
                h = {"op": "forward", "seq": k, "pos": pos, "n": n, "out": "h", "dtype": self.dtype(w), "batch": "batching" in self.on}
                if direct[i] or direct[i + 1]:
                    h |= {"pass": at, "from": direct[i], "to": direct[i + 1]}
                    h |= ({"got": cuts[i]} if cuts[i] != w.takes else {}) | ({"send": cuts[i + 1]} if cuts[i + 1] != w.gives else {})
                elif w.marks:
                    h["pass"] = at
                if w.last:
                    h |= {"out": "s", **asked, "temperature": req.temperature, "seed": seed} if room else {"out": "k"}
                return h, tokens.tobytes() if w.first or w.last and room else b""
            ahead = {i: asyncio.ensure_future(w.call(*order(i)))
                     for i, w in enumerate(chain) if user and direct[i]}
            for call in ahead.values():
                call.add_done_callback(lambda t: t.cancelled() or t.exception())  # one that fails before its turn says so then
            try:
                for i, w in enumerate(chain):
                    before, after, carried, ours, x = direct[i], direct[i + 1], ours, False, tokens
                    if before:
                        x = Remote(at, "x", given, n, self.dtype(w), cuts[i], w.takes)
                    elif not w.first:
                        x = Packed.join([crossed[p.name] for p in (cuts[i] if after else w.takes)], self.dtype(w))
                    header, payload = order(i)
                    if isinstance(x, Packed):
                        payload, x = x.data + payload, x.pick(w.takes)
                    if user:
                        if w in left:
                            away[w] = ema(away.get(w), time.perf_counter() - left.pop(w))
                        w.users[k] = 0.0
                    async with (contextlib.nullcontext() if user else
                                w.between_users(w.compute_ms(n, max(check, 0), 2 * (w.last and draft > 0)) / 1000, header["batch"])):
                        queued = len(w.pending) > (i in ahead)  # frames of other requests ahead of this one: the hop time includes waiting
                        t0 = time.perf_counter()
                        try:
                            # a decode hop that waits behind other requests (a prompt being read takes long) gets more time
                            async with w.patiently(120 if prompt or queued else 20):
                                h, body = await (ahead[i] if i in ahead else w.call(header, payload))
                            if before and h.get("x") != given:
                                raise Refused({**h, "error": "it did not get what the device before says it sent"})
                            if w.last:
                                y = np.frombuffer(body, np.float32)
                                spec = read_last(y, header["out"], check, draft)
                            elif after and h.get("sent"):
                                given = str(h["y"])
                                y = Remote(at, "y", given, n, header["dtype"], cuts[i + 1], w.gives)
                            else:
                                y = Packed(body, header["dtype"], cuts[i + 1] if before or after else w.gives).check(n)
                                crossed |= {s.parts[0].name: s for s in y.split()}
                                if after:  # it could not reach the next one: its states go on through us
                                    self.unlink(w)
                                    if i + 1 in ahead:
                                        given, ours = digest(body), True
                                        await chain[i + 1].ws.send_bytes(pack({"op": "states", "pass": at}, body))
                                    else:
                                        direct[i + 1] = 0
                                y = y.pick(w.gives)
                        except Exception as e:  # whatever goes wrong on a hop (gone, slow, garbled) is that worker's failure
                            raise (await self.blame(chain[i - 1], w, e, x) if before and not carried else HopError(w, e)) from e
                    dt = (time.perf_counter() - t0) * 1000
                    alone, drafted = h.get("b", 1) == 1, sum(rounds([asked], [y])) if w.last and room else 0
                    w.answered(t0, n, max(check, 0), drafted)
                    if user and not prompt:
                        left[w] = time.perf_counter()
                        w.users[k] = left[w] + away[w] + LATE * (away[w] + dt / 1000) if w in away else 0.0
                        w.let_in()
                    w.work.append((time.time(), min(dt, float(h.get("ms") or dt)) / h.get("b", 1)))
                    if log is not None:
                        inside = Told(at, str(h["inside"]), pos, n, w.marks, dtype=w.keeps) if w.marks and "inside" in h else None
                        log.setdefault(w, []).append((pos, x, header["out"], y, check, inside))
                    if not queued and alone and (check >= 0 or n > MAX_DRAFT + 1):  # a small piece of prompt has no scores
                        sending = n * row_bytes(header["dtype"], cuts[i]) / 1024 * chain[i - 1].up_ms if before else None
                        w.record(dt, h["ms"], n, max(check, 0), drafted, 0 if w.last else len(body) / 1024, sending)
                    if not prompt:
                        hops[w].append((dt, h["ms"]))
                    detail.append({"uid": w.uid, "ms": round(dt, 1), "compute": round(float(h.get("ms") or 0.0), 1)})
            finally:
                for call in ahead.values():
                    call.cancel()
            return spec, detail

        while len(out) < req.max_tokens:
            if stop and stop():
                return False
            n, t_step = len(x), time.perf_counter()
            draft, min_p, step = self.draft if last.shard.get("drafts") and not copying and not rest else 0, self.min_p, 0.0
            rest = max(rest - 1, 0)
            if "adaptive" in self.on:
                # one more draft is worth its time, to make it and to check it, if its chance to count beats what that
                # time makes elsewhere
                cost, draft_ms, whole = self.pass_cost(chain, user)
                # passes of the same length are computed together, so a line drafts for everyone or for no one: on a full line
                # of a mixture of experts, three words take longer than the 2.1 they bring are worth
                if draft and DRAFTED * whole[0, 0] < whole[2, 3]:
                    draft = 0
                worth = per_pass / cost[2]
                draft, min_p, step = 2 * draft, float(np.clip((cost[7] - cost[0]) / 7 * worth, 0.03, 0.9)), float(draft_ms * worth)
            draft = max(0, min(draft, room, req.max_tokens - len(out) - 2))
            if not prompt:
                spec, detail = await forward(x, pos, len(drafts), draft, min_p, step)
            else:  # the prompt. Its pieces follow each other: a connection keeps their order
                parts = np.array_split(x, self.reading(chain, n)[1])
                at = [pos, *(pos + np.cumsum([len(p) for p in parts])).tolist()]
                calls = [asyncio.ensure_future(forward(p, i, -1, draft)) for i, p in zip(at, parts[:-1])]
                calls.append(asyncio.ensure_future(forward(parts[-1], at[-2], 0, draft, min_p, step)))
                try:
                    done = await asyncio.gather(*calls)
                except HopError as e:
                    if not pos or GAP not in str(e):
                        raise
                    x, pos = np.array(ids + out, np.int32), 0  # a device rested meanwhile, and forgot: the line reads it all
                    timing["cached"] = 0
                    if log is not None:
                        log.clear()
                    continue
                finally:
                    for c in calls:
                        c.cancel()
                spec, detail = done[-1]
                emit("prefill", n=n, cached=pos, detail=[{**d, "compute": round(sum(hop[i]["compute"] for _, hop in done), 1)}
                                                         for i, d in enumerate(detail)])
            # the tokens this pass proved: the drafts that were right, and the one that follows them
            timing["read"] += n if prompt else 0
            at, made, end = pos + n - len(drafts), [], False
            for i, row in enumerate(spec.topk):
                tok = choose(row, req.temperature, seed, at + i, req.top_p)
                end = tok in self.tok.ends
                if end:
                    break
                made.append(tok)
                if i == len(drafts) or tok != drafts[i]:
                    break
            # else its proposals continue something else
            agreed = len(made) == spec.kept + 1 and (req.top_p == 1 or made[-1] == choose(row, req.temperature, seed, at + i))
            made = made[:req.max_tokens - len(out)]
            timing["held"] = at + sum(t == d for t, d in zip(made, drafts))
            if timing["t_first"] is None:
                timing["t_first"], timing["first"] = time.perf_counter(), spec.topk[0]
            elif not prompt:
                timing["decode_s"] += time.perf_counter() - t_step
                timing["decoded"] += len(made) + end
                timing["passes"] += 1
                per_pass = ema(per_pass, len(made) + end)
                if drafted and "adaptive" in self.on:
                    words, spent = words + len(made) + end, spent + whole[n - 1, min(len(spec.drafts) + 1, draft)] / whole[0, 0]
                    rest = REST * (words < spent)
            drafted = draft > 0
            prompt = False
            out += made
            text.add(made)
            if made:
                answer, stopped = shown(self.tok.decode(out), req.stop)
                if not answer.endswith("\ufffd"):  # wait for the rest of a multi-byte character
                    emit("token", text=answer[len(seen):], detail=detail, n=n, made=len(out) - told)
                    seen, told = answer, len(out)
                end |= stopped
            if end or not made:
                break
            pos = at + len(made) - 1
            drafts, chance = ([int(t) for t in spec.drafts], spec.p.tolist()) if agreed else ([], [])
            cost = self.pass_cost(chain, user)[0] if "adaptive" in self.on else None
            drafts, copying = self.choose_drafts(cost, text, drafts, chance, min(room, max(0, req.max_tokens - len(out) - 1)))
            x = np.array([out[-1], *drafts], np.int32)
        return True

    @staticmethod
    async def _wake(w: Worker):
        try:
            await w.call({"op": "wake"}, timeout=120)
        except Exception:  # the request itself will meet the failure, and report it
            pass


def make_app(router: Router) -> FastAPI:
    """Standalone router (no blockchain): any worker may connect. Used by the stage-1 benchmarks."""
    app = FastAPI(title="BLIN router")

    @app.websocket("/ws")
    async def worker_socket(ws: WebSocket):
        await ws.accept()
        hello, _ = unpack(await ws.receive_bytes())
        w = Worker(ws, hello)
        w.opened(ws.client.host if ws.client else "")
        s = w.shard
        print(f"+ {w.name} ({hello['device']}, {s and s['engine']}) layers {s and [s['l0'], s['l1']]}", flush=True)
        await router.pump(w)
        print(f"- {w.name}", flush=True)

    @app.get("/status")
    def status():
        return {"model": router.model, "workers": [w.describe() for w in router.workers],
                "chains": [[w.name for w in c] for c in router.chains()]}

    @app.post("/v1/generate")
    async def generate(req: GenerateRequest):
        return await router.generate(req)

    return app


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--model", default="qwen3.5-0.8b", help="see blin/weights.py")
    ap.add_argument("--quant", default="Q4_0", help="as the workers: GGUF quantization, for a model of our list")
    ap.add_argument("--wire", default="float16", choices=["float16", "float32"])
    args = ap.parse_args()
    uvicorn.run(make_app(Router(args.model, args.wire, quant=args.quant)), host=args.host, port=args.port, log_level="warning",
                ws_max_size=64 * 1024 * 1024, ws_ping_interval=PING_S, ws_ping_timeout=SILENT_S, ws_per_message_deflate=False)


if __name__ == "__main__":
    main()
