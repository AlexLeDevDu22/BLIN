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
import itertools
import math
import random
import time
from collections import deque

import numpy as np
import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from blin.engines import MAX_DRAFT, MODELS, TOP_K, Spec
from blin.planner import Device, chain_ms, pass_ms, stage_ms, units
from blin.timing import Timing
from blin.wire import from_bytes, pack, row_bytes, to_bytes, unpack
from blin.worker import forward_frame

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
}
CHUNKS = (32, 64, 128, 256, 512)  # tokens of a piece of prompt
MIN_COPY = 3  # tokens that must match for the text after them to be proposed
LONG_COPY = 9  # after a match of this many tokens, the copy goes on by itself: the last device drafts nothing
COPY_P = [0, .20, .48, .57, .62, .66, .71, .74, .77, .80, .82, .84, .86, .88, .90, .92, .95]  # chance that a copied token
# is right after a match of this many (measured on 40 answers of Qwen3.5-0.8B, scripts/bench_prompts.json not included)
_ids = itertools.count()


def ema(old: float | None, new: float) -> float:
    return new if old is None else (1 - ALPHA) * old + ALPHA * new

WAKE_AFTER_S = 20  # a device without work for this long may have freed its weights

class HopError(Exception):
    def __init__(self, worker, error: Exception):
        super().__init__(f"{worker.name}: {type(error).__name__} {error}".strip())
        self.worker = worker


class Worker:
    """A connected device, seen from the router."""

    def __init__(self, ws, hello: dict):
        self.ws, self.hello, self.name = ws, hello, str(hello.get("name") or "device")[:40]  # chosen by the miner
        self.pending: dict[int, asyncio.Future] = {}
        self.uid = self.hotkey = None
        self.seqs: set[int] = set()  # sequence slots taken by requests in flight
        self.moving = False  # about to hold other layers: the answers it is writing go on elsewhere
        self.role = "new"  # new, probing, loading, serve, standby, banned
        self.ms = self.unit_ms = None  # decode hop time; time of one more layer
        self.base_ms = 0.0  # time of a hop besides its layers: network, engine overhead (a GPU's is large)
        self.floor_ms = 0.01  # time of a layer measured by the validator itself: in service, never less
        self.engine_ms = 0.0  # compute time of a hop besides its layers, as the device reports it
        self.rtt_ms = 0.0
        self.kb_ms = 0.0  # time of one more KB on its link, seen on prompts
        self.timing = Timing("gpu" if hello.get("gpu") else "cpu")  # how the time of a pass grows with its tokens
        self.failed_at = 0.0
        self.work = deque(maxlen=4000)  # (time, compute ms) of its recent hops, for the dashboard
        self.line = None  # the line of the plan it belongs to
        self.shard = None
        self.set_shard(hello.get("shard"))

    def set_shard(self, shard: dict | None, role: str | None = None):
        self.shard = shard
        if shard:
            if self.unit_ms is None:  # nothing measured yet: the worker's own benchmark, plus 1 ms of network
                self.unit_ms = (shard["ms_per_token"] + 1.0) / self.units
            self.ms = self.base_ms + self.unit_ms * self.units
        self.role = role or ("serve" if shard else self.role)

    @property
    def first(self):
        return self.shard["first"]

    @property
    def last(self):
        return self.shard["last"]

    @property
    def units(self) -> int:
        return units(self.shard["l0"], self.shard["l1"], self.shard["n_layer"])

    async def call(self, header: dict, payload: bytes = b"", timeout: float | None = None) -> tuple[dict, bytes]:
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
            raise RuntimeError(h["error"])
        return h, body

    def compute_ms(self, n: int, check: int = 0, draft: int = 0) -> float:
        """Compute time expected for a pass of n tokens, `check` of them drafts, that proposes `draft` more."""
        s = self.shard
        return self.engine_ms + self.unit_ms / self.timing.unit_ms * self.timing.pass_ms(
            s["l1"] - s["l0"], [n], check + 1 if self.last else 0, [draft] if draft and self.last else [])

    def record(self, hop_ms: float, compute_ms: float, n: int = 1, check: int = 0, draft: int = 0, kb: float = 0.0):
        """A hop, timed by the router. Its layers cost what the device computed, never less than
        the validator measured itself (a device can look slower than it is, never faster); the rest of
        the hop (network, the validator's own work) is a cost per hop, not per layer, else devices
        holding few layers would be charged the validator's overhead many times over."""
        compute, rest = min(compute_ms, hop_ms), max(hop_ms - compute_ms, 0.0)
        if n > MAX_DRAFT + 1:  # a prompt: how long its link takes for many bytes
            if kb:
                self.kb_ms = ema(self.kb_ms or None, max(rest - self.rtt_ms, 0.0) / kb)
            return
        expected = self.compute_ms(n, check, draft) - self.engine_ms
        self.unit_ms = ema(self.unit_ms, max(self.unit_ms * max(compute - self.engine_ms, 0.0) / expected, self.floor_ms))
        self.rtt_ms = ema(self.rtt_ms, max(rest - self.kb_ms * kb, 0.0))
        self.base_ms = ema(self.base_ms, self.engine_ms + self.rtt_ms)
        self.ms = self.base_ms + self.unit_ms * self.units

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

    async def call(self, header, payload=b"", timeout=None):
        loop, t0 = asyncio.get_running_loop(), time.perf_counter()
        if header["op"] == "reset":
            await loop.run_in_executor(self.pool, self.engine.reset, header["seq"])
            body = b""
        else:
            body = await loop.run_in_executor(self.pool, forward_frame, self.engine, header, payload)
        return {"ok": True, "ms": (time.perf_counter() - t0) * 1000}, body


class GenerateRequest(BaseModel):
    prompt: str
    max_tokens: int | None = Field(64, ge=1)  # None: until the model stops, or its context is full
    temperature: float = Field(0.0, ge=0.0, le=2.0)
    seed: int | None = None
    chat: bool = True


def check_topk(y: np.ndarray):
    """Rejects output no honest shard returns; whether the numbers are right is for the audits."""
    ids, logits = y[..., :TOP_K], y[..., TOP_K:2 * TOP_K]
    if y.shape[-1] < 2 * TOP_K or not np.isfinite(y).all() or (ids < 0).any() or (ids != np.floor(ids)).any() \
            or (np.diff(logits) > 0).any():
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


def choose(topk: np.ndarray, temperature: float, seed: int, pos: int) -> int:
    ids, s = scores(topk, temperature, seed, pos)
    return int(ids[np.argmax(s)])


class Router:
    def __init__(self, model: str, wire: str = "float16", slots: int = 1, without=()):
        from transformers import AutoTokenizer

        self.model, self.wire = model, wire
        self.tok = AutoTokenizer.from_pretrained(MODELS[model]["hf"])
        self.eos = {self.tok.eos_token_id, self.tok.convert_tokens_to_ids("<|endoftext|>")}
        self.workers: list[Worker] = []
        self.changed = asyncio.Condition()
        self.slots = slots  # requests a line carries at once, at least (blin/planner.py)
        self.max_ctx = 4096  # tokens per request, prompt and answer
        self.waiting = 0  # user requests waiting for a chain: with one slot, synthetic traffic yields to them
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

    def tests_on(self, line: list[Worker]) -> bool:
        """Switched off, tests still prove a line with a new device: before that, it cannot serve users."""
        return self.testing or not all(map(self.trusted, line))

    def ready(self) -> list[Worker]:
        return [w for w in self.workers if w.role == "serve" and w.shard and w.shard["model"] == self.model]

    def chains(self) -> list[list[Worker]]:
        by_line = {}  # the lines of a plan never swap members; without a plan (line None) any chain will do
        for w in self.ready():
            by_line.setdefault(w.line, []).append(w)
        return [c for k in sorted(by_line, key=lambda k: (k is None, k or 0)) for c in disjoint_chains(by_line[k])]

    async def notify(self):
        async with self.changed:
            self.changed.notify_all()

    async def pump(self, w: Worker):
        """Delivers a worker's replies until it disconnects, then forgets it."""
        self.workers.append(w)
        await self.notify()
        try:
            while True:
                h, body = unpack(await w.ws.receive_bytes())
                fut = w.pending.get(h.get("id"))
                if fut and not fut.done():
                    fut.set_result((h, body))
        except WebSocketDisconnect:
            pass
        finally:
            self.workers.remove(w)
            w.role = "gone"
            for fut in w.pending.values():
                if not fut.done():
                    fut.set_exception(ConnectionError(f"{w.name} disconnected"))
            await self.notify()

    def device(self, w: Worker) -> Device:
        """A device as the planner sees it: what the passes of this network cost it."""
        spec, together = "mtp" in self.on, 3 if "batching" in self.on and self.slots > 1 else 1
        layer, lone, head = w.timing.typical(3 if spec else 1, 3 if spec else 0, together)
        return Device(w.hotkey or w.name, w.hello.get("mem_mib") or 0, w.unit_ms * layer / w.timing.unit_ms, w.base_ms, lone, head)

    def line_slots(self, chain: list[Worker]) -> int:
        """Requests this line carries at once: the sequence slots of its shards."""
        return min(w.shard.get("n_seq", self.slots) for w in chain)

    def line(self, chain: list[Worker]) -> list[tuple[Device, int, int]]:
        return [(self.device(w), w.shard["l0"], w.shard["l1"]) for w in chain]

    def line_ms(self, chain: list[Worker]) -> tuple[float, float]:
        """(stage, latency) of a line from measured times: it makes a pass every `stage` ms when full,
        and a pass of one request takes `latency` ms (blin/planner.py)."""
        line, n = self.line(chain), chain[0].shard["n_layer"]
        return stage_ms(line, n), chain_ms(line, n)

    def dtype(self, w: Worker) -> str:
        """How hidden states travel to and from a device."""
        return "int8" if "int8" in self.on and w.shard.get("int8") else self.wire

    def pass_cost(self, chain: list[Worker]) -> tuple[np.ndarray, float]:
        """(ms of a pass of 1, 2... tokens, ms of one more token proposed) for a request on this line. Alone, it waits
        for the whole line; with others, for its turn on the slowest device, the last one drafting as well."""
        busy, key, now = max(len(w.seqs) for w in chain) or 1, tuple(id(w) for w in chain), time.perf_counter()
        at, old_busy, cost = self.costs.get(key, (-1e9, 0, None))
        if now - at > 2 or busy != old_busy:
            kb = [0 if w.last else row_bytes(self.dtype(w), w.shard["n_embd"]) / 1024 for w in chain]
            compute = np.array([[w.compute_ms(n, n - 1) for n in range(1, MAX_DRAFT + 2)] for w in chain])
            rest = np.array([[w.base_ms - w.engine_ms + n * size * w.kb_ms for n in range(1, MAX_DRAFT + 2)]
                             for w, size in zip(chain, kb)])
            draft_ms, line = chain[-1].compute_ms(1, 0, 1) - chain[-1].compute_ms(1), (compute + rest).sum(0)
            compute[-1] += draft_ms * np.arange(MAX_DRAFT + 1).clip(max=2 * self.draft)
            cost = (np.maximum(line, busy * compute.max(0)), draft_ms)
            self.costs[key] = (now, busy, cost)
        return cost

    def reading(self, chain: list[Worker], n: int) -> tuple[float, int]:
        """(ms before the first word, into how many pieces the prompt is cut) for a prompt of n tokens, at best. The
        first piece goes through the whole line; the others follow it at the pace of the slowest device, or link."""
        def ms(k):
            size = math.ceil(n / k)
            compute = [w.compute_ms(size) for w in chain]
            links = [0 if w.last else size * row_bytes(self.dtype(w), w.shard["n_embd"]) / 1024 * w.kb_ms for w in chain]
            return sum(w.rtt_ms for w in chain) + sum(compute) + sum(links) + (k - 1) * max(compute + links)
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
    def free_slot(chain: list[Worker], top: int) -> int | None:
        used = set().union(*(w.seqs for w in chain))
        return next((k for k in range(top) if k not in used), None)

    async def acquire(self, organic: bool = True, timeout: float = 60.0, want: list[int] | None = None,
                      prompt: int = 32, answer: int = ANSWER) -> tuple[list[Worker], int]:
        """Takes a free slot on a line: the line asked for (by miner uids) if it still exists; else, for
        a user, the proven line that will end its answer first, for validation a random line.
        Validation never takes the last slot of a line, so a user always finds one."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout

        def top(line):
            return self.line_slots(line) if organic else max(self.line_slots(line) - 1, 1)

        def eta(line_slot):  # expected ms of the whole answer, with the requests already in flight on that line
            line, n = line_slot[0], line_slot[0][0].shard["n_layer"]
            busy = max(len(w.seqs) for w in line)
            return self.reading(line, prompt)[0] + min(answer, ANSWER) / PER_PASS * pass_ms(self.line(line), n, busy + 1)

        self.waiting += organic
        try:
            async with self.changed:
                while True:
                    lines = self.chains()
                    if want:
                        line = next((c for c in lines if [w.uid for w in c] == want), None)
                        lines = [line] if line else lines
                        want = want if line else None  # that line is gone (new plan): any line will do
                    if not want and organic and any(all(map(self.trusted, c)) for c in lines):
                        lines = [c for c in lines if all(map(self.trusted, c))]  # users ride proven lines
                    free = [(c, k) for c in lines if (k := self.free_slot(c, top(c))) is not None]
                    if free:
                        chain, k = min(free, key=eta) if organic else random.choice(free)
                        for w in chain:
                            w.seqs.add(k)
                        return chain, k
                    left = deadline - loop.time()
                    if left <= 0:
                        raise HTTPException(503, "no complete chain of miners is available")
                    try:
                        await asyncio.wait_for(self.changed.wait(), left)
                    except TimeoutError:
                        pass
        finally:
            self.waiting -= organic

    async def release(self, chain: list[Worker], k: int):
        for w in chain:
            w.seqs.discard(k)
        await self.notify()

    def encode(self, req: GenerateRequest) -> list[int]:
        text = req.prompt
        if req.chat:
            text = self.tok.apply_chat_template([{"role": "user", "content": req.prompt}], tokenize=False,
                                                add_generation_prompt=True, enable_thinking=False)
        return self.tok(text)["input_ids"]

    async def generate(self, req: GenerateRequest, emit=None, audit: list | None = None, organic: bool = True,
                       chain: list[Worker] | None = None, want: list[int] | None = None) -> dict:
        """Runs one generation. emit(kind, **data) streams progress; `audit`, if given, receives the work of every
        device on the lines that wrote the answer: (worker, l0, l1, calls, tokens the line made after the first),
        each call being (pos, input, out, output, drafts to check)."""
        emit = emit or (lambda kind, **data: None)
        ids = self.encode(req)
        if req.max_tokens is None:
            req = req.model_copy(update={"max_tokens": max(self.max_ctx - len(ids), 1)})
        if len(ids) + req.max_tokens > self.max_ctx:  # before any miner sees it: a full context is not their fault
            raise HTTPException(400, f"the prompt ({len(ids)} tokens) and max_tokens ({req.max_tokens}) exceed "
                                     f"the {self.max_ctx} tokens of a request")
        seed = (random.getrandbits(63) if req.seed is None else req.seed) & MASK
        out: list[int] = []
        timing = {"t0": time.perf_counter(), "t_first": None, "decode_s": 0.0, "decoded": 0, "passes": 0}
        failovers = 0
        while True:
            c, k = (chain, 0) if chain else await self.acquire(organic, want=want, prompt=len(ids) + len(out),
                                                               answer=req.max_tokens - len(out))
            log = {} if audit is not None else None
            emit("chain", chain=[w.describe() for w in c], slot=k)
            # when its line is replanned a validation request ends there, and a user's goes on on another line:
            # the devices never wait for an answer to end before they take their new layers
            stop = (lambda c=c: any(w.moving for w in c)) if organic else (
                lambda c=c: not self.tests_on(c) or any(w.role != "serve" for w in c))
            if not chain:  # idle devices may have freed their weights: all of them load at once, not in turn
                for w in c:
                    if not w.work or time.time() - w.work[-1][0] > WAKE_AFTER_S:
                        asyncio.create_task(self._wake(w))
            before = timing["decoded"]
            try:
                hops, done = await self._run(c, k, ids, out, req, seed, emit, log, timing, stop)
                if audit is not None:
                    made = timing["decoded"] - before
                    audit += [(w, w.shard["l0"], w.shard["l1"], calls, made) for w, calls in log.items()]
                if done or not organic:
                    break
                emit("moved", tokens=len(out))
            except HopError as e:
                failovers += 1
                if self.on_failure:
                    self.on_failure(e.worker, e)
                emit("failover", worker=e.worker.name, uid=e.worker.uid, error=str(e), tokens=len(out))
                want = None  # the line asked for is broken: continue on any line
                if chain or failovers > 3:
                    raise HTTPException(502, f"generation failed: {e}") from e
            finally:
                await self._reset(c, k)
                if not chain:
                    await self.release(c, k)
        per_worker = []
        for w in c:
            hs = hops[w] or [(0.0, 0.0)]
            hop, comp = float(np.mean([h for h, _ in hs])), float(np.mean([x for _, x in hs]))
            per_worker.append({"name": w.name, "uid": w.uid, "device": w.hello.get("device"), "engine": w.shard["engine"],
                               "layers": [w.shard["l0"], w.shard["l1"]], "hop_ms": round(hop, 2),
                               "compute_ms": round(comp, 2), "network_ms": round(hop - comp, 2)})
        t_first = timing["t_first"] or time.perf_counter()
        return {
            "text": self.tok.decode(out),
            "token_ids": out,
            "prompt_tokens": len(ids),
            "tokens": len(out),
            "cut": len(out) >= req.max_tokens,
            "ttft_ms": round((t_first - timing["t0"]) * 1000, 1),
            "decode_tok_s": round(timing["decoded"] / timing["decode_s"], 2) if timing["decoded"] else None,
            "tokens_per_pass": round(timing["decoded"] / timing["passes"], 2) if timing["passes"] else None,
            "wire_bytes_per_token_per_hop": row_bytes(self.dtype(c[0]), c[0].shard["n_embd"]),
            "failovers": failovers,
            "chain": per_worker,
        }

    async def _run(self, chain, k, ids, out, req, seed, emit, log, timing, stop=None) -> tuple[dict, bool]:
        """Prefills the prompt and the tokens made so far, then decodes until done, or until stop() (False).

        A pass carries the last token and, behind it, drafts of the next ones (speculation): the line computes them
        together, for little more than one token and the same time on the network. The last device says which drafts
        were right and proposes the next ones; the router checks its choice on the scores. The next pass starts after
        the last right token: every device then takes back the drafts that were refused."""
        n_embd, last = chain[0].shard["n_embd"], chain[-1]
        room = min(w.shard.get("max_draft") or 0 for w in chain)  # drafts a pass of this line can carry
        x, pos, drafts, text = np.array(ids + out, np.int32), 0, [], Copy()
        text.add(ids + out)
        hops, copying, per_pass = {w: [] for w in chain}, False, 2.0
        shown = self.tok.decode(out)

        async def forward(x, pos, check=0, draft=0, min_p=0.0) -> tuple[Spec | None, list[dict]]:
            """Takes x through the line. Returns what its last device says, and the time of each hop."""
            n, detail, tokens = len(x), [], x
            for w in chain:
                dtype = self.dtype(w)
                header = {"op": "forward", "seq": k, "pos": pos, "n": n, "out": "h", "dtype": dtype, "batch": "batching" in self.on}
                payload = to_bytes(x, "int32" if w.first else dtype)
                if w.last:
                    header["out"] = "s" if room else "k"
                    if room:
                        header |= {"check": check, "draft": draft, "min_p": min_p, "temperature": req.temperature, "seed": seed}
                        payload += b"" if w.first else to_bytes(tokens, "int32")
                queued = bool(w.pending)  # frames of other requests ahead of this one: the hop time includes waiting
                t0 = time.perf_counter()
                try:
                    # a decode hop that waits behind other requests (a prompt being read takes long) gets more time
                    h, body = await w.call(header, payload, timeout=120 if pos == 0 or queued else 20)
                    if w.last:
                        y = np.frombuffer(body, np.float32)
                        spec = read_last(y, header["out"], check, draft)
                    else:
                        y = from_bytes(body, dtype, (n, n_embd))
                        if not np.isfinite(y).all():
                            raise ValueError("non-finite output")
                except Exception as e:  # whatever goes wrong on a hop (gone, slow, garbled) is that worker's failure
                    raise HopError(w, e) from e
                dt = (time.perf_counter() - t0) * 1000
                alone = h.get("b", 1) == 1
                w.work.append((time.time(), min(dt, float(h.get("ms") or dt)) / h.get("b", 1)))
                if log is not None:
                    log.setdefault(w, []).append((pos, x, header["out"], y, check))
                if not queued and alone:
                    w.record(dt, h["ms"], n, max(check, 0), min(draft, len(spec.drafts) + 1) if w.last and spec else 0,
                             0 if w.last else len(body) / 1024)
                if pos:
                    hops[w].append((dt, h["ms"]))
                detail.append({"uid": w.uid, "ms": round(dt, 1), "compute": round(float(h.get("ms") or 0.0), 1)})
                x = y
            return spec, detail

        while len(out) < req.max_tokens:
            if stop and stop():
                return hops, False
            n, t_step = len(x), time.perf_counter()
            draft, min_p = self.draft if last.shard.get("drafts") and not copying else 0, self.min_p
            if "adaptive" in self.on:
                cost, draft_ms = self.pass_cost(chain)
                # one more draft is worth its time if the chance that it counts beats what that time makes elsewhere
                draft, min_p = 2 * draft, float(np.clip(((cost[7] - cost[0]) / 7 + draft_ms) * per_pass / cost[2], 0.03, 0.9))
            draft = max(0, min(draft, room, req.max_tokens - len(out) - 2))
            if pos:
                spec, detail = await forward(x, pos, len(drafts), draft, min_p)
            else:  # the prompt. Its pieces follow each other: a connection keeps their order
                parts = np.array_split(x, self.reading(chain, n)[1])
                at = [0, *itertools.accumulate(map(len, parts))]
                calls = [asyncio.ensure_future(forward(p, i, -1)) for i, p in zip(at, parts[:-1])]
                calls.append(asyncio.ensure_future(forward(parts[-1], at[-2], 0, draft, min_p)))
                try:
                    done = await asyncio.gather(*calls)
                finally:
                    for c in calls:
                        c.cancel()
                spec, detail = done[-1]
                emit("prefill", n=n, detail=[{**d, "compute": round(sum(hop[i]["compute"] for _, hop in done), 1)}
                                             for i, d in enumerate(detail)])
            # the tokens this pass proved: the drafts that were right, and the one that follows them
            at, made, end = pos + n - len(drafts), [], False
            for i, row in enumerate(spec.topk):
                tok = choose(row, req.temperature, seed, at + i)
                end = tok in self.eos
                if end:
                    break
                made.append(tok)
                if i == len(drafts) or tok != drafts[i]:
                    break
            agreed = len(made) == spec.kept + 1  # else its proposals continue something else
            made = made[:req.max_tokens - len(out)]
            if timing["t_first"] is None:
                timing["t_first"] = time.perf_counter()
            elif pos:
                timing["decode_s"] += time.perf_counter() - t_step
                timing["decoded"] += len(made) + end
                timing["passes"] += 1
                per_pass = ema(per_pass, len(made) + end)
            out += made
            text.add(made)
            if made:
                answer = self.tok.decode(out)
                if not answer.endswith("\ufffd"):  # wait for the rest of a multi-byte character
                    emit("token", text=answer[len(shown):], detail=detail, n=n, made=len(made))
                    shown = answer
            if end or not made:
                break
            pos = at + len(made) - 1
            drafts, chance = ([int(t) for t in spec.drafts], spec.p.tolist()) if agreed else ([], [])
            cost = self.pass_cost(chain)[0] if "adaptive" in self.on else None
            drafts, copying = self.choose_drafts(cost, text, drafts, chance, min(room, max(0, req.max_tokens - len(out) - 1)))
            x = np.array([out[-1], *drafts], np.int32)
        return hops, True

    @staticmethod
    async def _wake(w: Worker):
        try:
            await w.call({"op": "wake"}, timeout=120)
        except Exception:  # the request itself will meet the failure, and report it
            pass

    @staticmethod
    async def _reset(chain: list[Worker], k: int):
        for w in chain:
            try:
                await w.call({"op": "reset", "seq": k}, timeout=10)
            except Exception:  # a worker that failed is dropped anyway
                pass


def make_app(router: Router) -> FastAPI:
    """Standalone router (no blockchain): any worker may connect. Used by the stage-1 benchmarks."""
    app = FastAPI(title="BLIN router")

    @app.websocket("/ws")
    async def worker_socket(ws: WebSocket):
        await ws.accept()
        hello, _ = unpack(await ws.receive_bytes())
        w = Worker(ws, hello)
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
    ap.add_argument("--model", default="qwen3.5-0.8b", choices=list(MODELS))
    ap.add_argument("--wire", default="float16", choices=["float16", "float32"])
    args = ap.parse_args()
    uvicorn.run(make_app(Router(args.model, args.wire)), host=args.host, port=args.port, log_level="warning",
                ws_max_size=64 * 1024 * 1024)


if __name__ == "__main__":
    main()
