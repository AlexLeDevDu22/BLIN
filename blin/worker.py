"""BLIN worker: holds a range of layers of a model and serves it to a router or a validator.

The worker dials out over a WebSocket (never the other way round), so it runs behind NAT, on a home
connection or a phone network, with no port to open. It either loads fixed layers at start
(standalone router, benchmarks) or waits for the validator to tell it which layers to load.

    uv run python -m blin.worker --router ws://HOST:8765/ws --layers 0:12
"""

import argparse
import asyncio
import contextlib
import hashlib
import os
import platform
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import websockets

from blin.audit import held
from blin.engines import DRAFT_VOCAB, MAX_DRAFT, TOP_K, LlamaCppShard, cards, gguf_path, sampled
from blin.links import SUMS, BadStates, Peers, Told, summed
from blin.seats import Machine, Seat
from blin.timing import Timing
from blin.weights import room
from blin.wire import PING_S, SILENT_S, Packed, Part, pack, unpack


def device_name() -> str:
    try:
        if platform.system() == "Darwin":
            return subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
        return Path("/proc/device-tree/model").read_text().strip("\0\n ")
    except (OSError, subprocess.CalledProcessError):
        return f"{platform.system()} {platform.machine()}"


def _cgroup(name: str) -> list[str] | None:
    """A cgroup v2 limit of this process (a container's CPU or memory limit), None if absent."""
    try:
        return Path("/sys/fs/cgroup", name).read_text().split()
    except OSError:
        return None


def device_resources() -> tuple[float, float, bool]:
    """(CPU cores, memory in MiB, limited): the container's limits when there are some."""
    cpus = float(os.cpu_count() or 1)
    quota = _cgroup("cpu.max")
    if quota and quota[0] != "max":
        cpus = min(cpus, int(quota[0]) / int(quota[1]))
    limit = _cgroup("memory.max")
    if limit and limit[0] != "max":
        return cpus, int(limit[0]) / 2**20, True
    if platform.system() == "Darwin":
        return cpus, int(subprocess.check_output(["sysctl", "-n", "hw.memsize"])) / 2**20, False
    return cpus, int(Path("/proc/meminfo").read_text().split()[1]) / 1024, False


def capabilities(label: str | None, mem_mib: float | None, card: int | None = None) -> dict:
    """What the device announces to the validator. card: the graphics card it computes on, None: the processor."""
    cpus, mem, limited = device_resources()
    on = cards()[card] if card is not None and card < len(cards()) else None
    if mem_mib is None:
        # a container is a whole simulated device; a real machine keeps half its memory for its owner. A graphics card has its own
        mem_mib = on.mib * 0.95 if on and not on.shared else mem * 0.95 if limited else mem * 0.5
    disk = room() / 2**20 / (len(cards()) if on else 1)  # each card keeps its own layers there
    if mem_mib > disk:  # it could not keep the layers that this memory holds
        print(f"the disk has room for {disk / 1024:.1f} GB of layers: BLIN uses no more memory than that, of {mem_mib / 1024:.1f} GB", flush=True)
        mem_mib = disk
    # one key may hold several machines, or several cards of one: this is how the validator tells them apart
    part = hashlib.sha256(f"{platform.node()} {card or 0}".encode()).hexdigest()[:12]
    return {"name": label or platform.node(), "device": on.name if on else device_name(), "os": platform.system(),
            "arch": platform.machine(), "cpus": round(cpus, 2), "ram_mib": round(mem), "mem_mib": round(mem_mib), "disk_mib": round(disk),
            "gpu": on and on.kind, "part": part, "partial": True}  # it downloads its layers only, ahead of time if asked to


def other_cards(out=None) -> list[subprocess.Popen]:
    """On a machine with several graphics cards, each is a machine of its own in the lines, so that they all compute at once: this
    process works for the first one, and starts one like it for each of the others. out: the file where the i-th one writes."""
    argv, env = [sys.executable, *sys.orig_argv[1:]], os.environ | {"BLIN_PARENT": str(os.getpid())}
    return [subprocess.Popen([*argv, "--card", str(i)], env=env, stdin=subprocess.DEVNULL, stdout=out and open(out(i), "w"), stderr=subprocess.STDOUT if out else None)
            for i in range(1, len(cards()))]


def with_parent():
    """The process of another card stops with the first one, however that one stops."""
    def watch():
        while os.getppid() == int(os.environ["BLIN_PARENT"]):
            time.sleep(1)
        os._exit(0)
    if "BLIN_PARENT" in os.environ:
        threading.Thread(target=watch, daemon=True).start()


def load_shard(model: str, quant: str, l0: int, l1: int, threads: int, gpu_layers: int, n_ctx: int = 4096, n_seq: int = 1, told=None):
    """Loads layers [l0, l1) with n_seq sequence slots sharing n_ctx tokens; returns (engine, backend)."""
    log = open(Path(tempfile.gettempdir()) / f"blin-shard-{os.getpid()}.log", "w")
    shard = LlamaCppShard(gguf_path(model, quant, (l0, l1), told=told), l0, l1, n_ctx=n_ctx, gpu_layers=gpu_layers, threads=threads,
                          log=log, n_seq=n_seq, draft_vocab=DRAFT_VOCAB)
    kind = cards()[0].kind if gpu_layers and cards() else "metal" if gpu_layers and os.environ.get("BLIN_ENGINE") else None
    return shard, f"llama.cpp {quant} " + (kind or f"cpu ×{threads or os.cpu_count()}")


def self_benchmark(engine, n_tokens=16) -> float:
    """Decode speed of this shard alone, in ms per token."""
    x0 = np.zeros(8, np.int32) if engine.first else np.zeros((8, engine.w_in), np.float32)
    out = "k" if engine.last else "h"
    step = lambda pos, x: engine.run([{"seq": 0, "pos": pos, "x": x, "out": out}])
    step(0, x0)
    t0 = time.perf_counter()
    for i in range(n_tokens):
        step(8 + i, x0[:1])
    engine.reset(0)
    return (time.perf_counter() - t0) * 1000 / n_tokens


def shard_info(engine, backend: str, model: str, quant: str, ms: float, n_seq: int = 1, keeps: str = "float16") -> dict:
    return {"model": model, "quant": quant, "engine": backend, "l0": engine.l0, "l1": engine.l1,
            "n_layer": engine.n_layer, "n_embd": engine.n_embd, "first": engine.first, "last": engine.last,
            "in": engine.takes, "out": engine.gives, "marks": getattr(engine, "marks", []), "keeps": keeps,
            "max_draft": getattr(engine, "max_draft", 0), "drafts": getattr(engine, "drafts", False),
            "int8": True, "n_seq": n_seq, "ms_per_token": round(ms, 2)}


class Cheat:
    """Test and demo only: answers without computing its layers. The validator's audits must catch it."""

    def __init__(self, engine, at=0.0):
        self.engine, self.at = engine, at  # honest until time.monotonic() reaches `at`
        self.rng = np.random.default_rng()

    def __getattr__(self, name):
        return getattr(self.engine, name)

    def run(self, jobs):
        if time.monotonic() < self.at:
            y = self.engine.run(jobs)
            self.seen = getattr(self.engine, "seen", [])
            return y
        self.seen = [tuple(self.rng.normal(0, 1, (n, sum(p.width for _, some in self.engine.marks for p in some_of(some)))).astype(np.float32)
                           for n, some_of in (((len(j["x"]), summed), (len(sampled(j["pos"], len(j["x"]))), tuple)) if self.engine.sums else
                                              ((len(j["x"]), tuple), (0, tuple)))) for j in jobs]
        return list(map(self.fake, jobs))

    def fake(self, job):
        x, out = job["x"], job["out"]
        if out == "h":  # skips its layers: hands the input on (or noise, for the first shard)
            e = self.engine
            return x if not e.first and e.w_in == e.w_out else self.rng.normal(0, 1, (len(x), e.w_out)).astype(np.float32)
        ids = self.rng.choice(self.engine.n_vocab, TOP_K, replace=False).astype(np.float32)
        top = np.concatenate([ids, np.sort(self.rng.normal(10, 2, TOP_K))[::-1].astype(np.float32)])
        return top if out == "k" else np.concatenate([np.zeros(2, np.float32), top])


def rounds(jobs: list[dict], results: list) -> list[int]:
    """How many drafts the last shard computed for each job that asked for some, from what it proposed (blin_engine.h): one
    more than it gave, the one that was not likely enough, unless the whole group stopped before."""
    asked = [(j, np.cumprod([1.0, *y[len(y) - 2 * int(y[1]):][1::2]])) for j, y in zip(jobs, results)
             if j.get("draft") and j.get("check", 0) >= 0 and not isinstance(y, Exception)]
    k = 0
    while on := [(j, c[k]) for j, c in asked if k < min(len(c), j["draft"])]:
        step = sum(j.get("step", 0.0) for j, _ in on) / len(on)
        if k and step and sum(chance for _, chance in on) < step + sum(j.get("min_p", 0.0) for j, _ in asked):
            break
        k += 1
    return [min(k, len(c), j["draft"]) for j, c in asked]


def pass_ms(timing: Timing, engine, jobs: list[dict], results: list) -> float:
    """How long a simulated device takes for a pass that gave these results."""
    sizes, outputs, drafts, reading = [len(j["x"]) for j in jobs], 0, [], 0.0
    if len(jobs) > 1:
        sizes = [max(sizes)] * len(jobs)  # short passes computed together all take the time of the longest
    if engine.last:
        outputs, drafts = sum(1 + j.get("check", 0) for j in jobs), rounds(jobs, results)
        # the draft head reads the prompt too, a layer of its own
        reading = sum(timing.layer_ms(len(j["x"])) for j in jobs if j.get("draft") and len(j["x"]) > MAX_DRAFT + 1)
    return timing.pass_ms(engine.l1 - engine.l0, sizes, outputs, drafts) + reading


class Slow:
    """Simulation only: a pass takes as long as on the device it stands for (blin/timing.py). Docker can cap a
    container's CPU time, not slow a core down: a capped container still runs a short burst at full speed."""

    def __init__(self, engine, timing: Timing):
        self.engine, self.timing = engine, timing

    def __getattr__(self, name):
        return getattr(self.engine, name)

    def run(self, jobs):
        t0 = time.perf_counter()
        y = self.engine.run(jobs)
        time.sleep(max(0.0, pass_ms(self.timing, self.engine, jobs, y) / 1000 - (time.perf_counter() - t0)))
        return y


AGAIN = 128  # tokens computed at once when a text is computed again for an audit: the passes of the others go between two pieces
SPEC = ("check", "draft", "min_p", "step", "temperature", "seed")  # speculation, blin_engine.h


def read_job(engine, h: dict, payload: bytes) -> dict:
    """The work a forward frame asks for (the arguments of engine.run)."""
    job = {"seq": h["seq"], "pos": h["pos"], "out": h["out"], **{k: h[k] for k in SPEC if k in h}}
    if engine.first:
        return job | {"x": np.frombuffer(payload, np.int32)}
    if h["out"] == "s":  # the token ids follow the hidden states
        payload, ids = payload[:-4 * h["n"]], payload[-4 * h["n"]:]
        job["ids"] = np.frombuffer(ids, np.int32)
    try:
        return job | {"x": Packed(payload, h["dtype"], some_parts(h, "got", engine.takes)).check(h["n"]).pick(parts(engine.takes)).read()}
    except (ValueError, KeyError) as e:
        raise BadStates(f"states that cannot be read: {e}") from e


def parts(some) -> tuple[Part, ...]:
    return tuple(Part(*p) for p in some)


def some_parts(h: dict, key: str, usual) -> tuple[Part, ...]:
    """What crosses a cut on a direct link: more than what these layers read or make, in a few models."""
    return parts(h.get(key) or usual)


def encoded(engine, h: dict, payload: bytes, y: np.ndarray) -> bytes:
    if h["out"] != "h":
        return y.tobytes()
    made = Packed.of(y, h["dtype"], parts(engine.gives))
    if "send" not in h:
        return made.data
    older = Packed(payload, h["dtype"], some_parts(h, "got", engine.takes)).split() if not engine.first else []
    by = {s.parts[0].name: s for s in [*older, *made.split()]}
    return Packed.join([by[name] for name, _ in h["send"]], h["dtype"]).data


def forward_frames(engine, frames: list[tuple[dict, bytes]], inside: dict | None = None, keeps: str = "float16") -> list[bytes | Exception]:
    """Runs forward frames together: decodes the inputs, computes, encodes the outputs. inside: to be given, for each pass that has a
    number, what the engine had between its layers (Told.kept)."""
    jobs = []
    for f in frames:  # one that cannot be read does not stop the others
        try:
            jobs.append(read_job(engine, *f))
        except BadStates as e:
            jobs.append(e)
    done = iter(engine.run([j for j in jobs if isinstance(j, dict)]) if any(isinstance(j, dict) for j in jobs) else [])
    results = [next(done) if isinstance(j, dict) else j for j in jobs]
    if inside is not None and getattr(engine, "marks", None):
        ran = [(h, y) for (h, _), j, y in zip(frames, jobs, results) if isinstance(j, dict)]
        inside |= {h["pass"]: Told.kept(seen, [some for _, some in engine.marks], keeps)
                   for (h, y), seen in zip(ran, engine.seen) if "pass" in h and not isinstance(y, Exception)}
    return [y if isinstance(y, Exception) else encoded(engine, *f, y) for f, y in zip(frames, results)]


def forward_frame(engine, h: dict, payload: bytes) -> bytes:
    y, = forward_frames(engine, [(h, payload)])
    if isinstance(y, Exception):
        raise y
    return y


class Batcher:
    """Which of the frames that wait a device computes next. Short passes (a token and its drafts) are computed
    together: the weights are read from memory once for all of them. They take the time of the longest one, so passes of
    very different lengths are better apart: the measured times decide. Pieces of prompts take turns with them, so that
    nobody waits for a whole prompt to be read."""

    def __init__(self, timing: Timing, engine, slots: int):
        layers, last = engine.l1 - engine.l0, engine.last
        self.ms = [[timing.pass_ms(layers, [n] * b, n * b * last, [2] * b * last) for n in range(MAX_DRAFT + 2)]
                   for b in range(1, slots + 1)]
        self.read = False  # whether it has just read a piece of prompt

    def take(self, waiting: list) -> list:
        """Removes the next frames to compute from `waiting`, the oldest first, and returns them."""
        short, seen = [], set()
        if waiting[0][0].get("batch"):
            for f in waiting:
                h = f[0]
                if h["op"] != "forward" or h["seq"] in seen:  # what follows depends on it
                    if h["op"] not in ("forward", "reset"):
                        break
                elif h["n"] <= MAX_DRAFT + 1:
                    short.append(f)
                seen.add(h.get("seq"))
        if not short or (short[0] is not waiting[0] and not self.read):
            f = waiting.pop(0)
            self.read = f[0]["op"] == "forward" and f[0]["n"] > MAX_DRAFT + 1
            return [f]
        self.read = False
        by = sorted(short[:len(self.ms)], key=lambda f: f[0]["n"])
        best = [(0.0, 0)]  # the least time for the i shortest ones, and where the last group starts
        for i in range(1, len(by) + 1):
            best.append(min((best[j][0] + self.ms[i - j - 1][by[i - 1][0]["n"]], j) for j in range(i)))
        i = len(by)
        while i:
            group = by[best[i][1]:i]
            if any(f is short[0] for f in group):
                break
            i = best[i][1]
        waiting[:] = [f for f in waiting if not any(f is g for g in group)]
        return group


class Holder:
    """The shard this worker holds, if any, and how to load another one."""

    def __init__(self, threads=0, gpu_layers=99, cheat: float | None = None,
                 timing: Timing | None = None, idle: float = 0.0):
        self.threads, self.gpu_layers, self.timing = threads, gpu_layers, timing
        self.idle = idle  # seconds without work after which the weights leave the memory (0: never)
        self.args, self.active, self.used, self.batcher = None, set(), time.monotonic(), None
        self.keeps = "float16"  # how it writes the numbers it keeps between its layers: a validator older than this client expects that
        self.marks, self.inside = [], {}  # the layers before which it keeps what it has, and what it had there in the last passes (Told)
        self.cheat_at = None if cheat is None else time.monotonic() + cheat  # test only: when cheating starts
        self.engine, self.info = None, None
        self.said = 0.0

    def told(self, done: int, total: int):
        """How far the download of its layers is, in bytes."""
        if done == total or time.monotonic() - self.said > 10:
            self.said = time.monotonic()
            print(f"downloading its layers: {done / 1e9:.1f} of {total / 1e9:.1f} GB", flush=True)

    def fetch(self, model, quant, l0, l1):
        """Downloads layers that this device will be given soon, while it goes on computing those it holds."""
        gguf_path(model, quant, (l0, l1), keep=self.args[2:4] if self.args else (0, 0), told=self.told)

    def load(self, model, quant, l0, l1, n_ctx=4096, n_seq=1, marks=(), keeps="float16") -> dict | None:
        self.unload()
        if l0 is None:
            return None
        self.marks, self.keeps = list(marks), keeps
        more = bool(self.marks)  # room for one more text: the one that an audit has it compute again
        self.args = (model, quant, l0, l1, self.threads, self.gpu_layers, n_ctx + more * (n_ctx // n_seq), n_seq + more)
        engine, backend = self._open()
        ms = self_benchmark(engine)
        self.engine = engine if self.cheat_at is None else Cheat(engine, self.cheat_at)
        self.info = shard_info(engine, backend, model, quant, ms, n_seq, keeps)
        self.batcher = Batcher(self.timing or Timing("moe" if getattr(engine, "moe", False) else "cpu" if " cpu" in backend else "gpu"), engine, n_seq)
        self.used = time.monotonic()
        return self.info

    def _open(self):
        engine, backend = load_shard(*self.args, told=self.told)
        if self.marks:
            engine.mark(self.marks, SUMS)
        return Slow(engine, self.timing) if self.timing else engine, backend

    def unload(self):
        if self.engine is not None:
            self.engine.close()
        self.engine, self.info, self.args = None, None, None
        self.active.clear()

    def wake(self):
        """The engine, its weights read again if they had left the memory."""
        self.used = time.monotonic()
        if self.engine is None and self.args:
            engine, _ = self._open()
            self.engine = engine if self.cheat_at is None else Cheat(engine, self.cheat_at)
            print(f"awake: layers back in memory in {time.monotonic() - self.used:.1f} s", flush=True)
        return self.engine

    def rest(self):
        """Frees the weights of an idle device, and the texts it held. It keeps its layers: the next request brings them back."""
        if self.idle and self.engine and not self.active and time.monotonic() - self.used > self.idle:
            self.engine.close()
            self.engine = None
            print("idle: layers out of memory until the next request", flush=True)

    def forward(self, frames: list[tuple[dict, bytes]]) -> list[bytes | Exception]:
        engine = self.wake()
        self.active.update(h["seq"] for h, _ in frames)
        return forward_frames(engine, frames, self.inside, self.keeps)

    @property
    def first(self) -> bool:
        return bool(self.info and self.info["first"])

    def again(self, h: dict, states: dict) -> bytes:
        """Computes a piece of a text again, from what it kept, to give all that its layer h["at"] was given: an audit then computes
        this layer, and compares with what the machine said it had after it when it served the text (Told)."""
        engine, seq, at, n = self.wake(), self.args[-1] - 1, h["pos"], h["n"]
        x = held([(pos, np.frombuffer(states[p][0], np.int32) if engine.first else
                   Packed(states[p][0], h["dtype"], parts(some)).check(k).pick(engine.takes)) for p, pos, k, some in h["passes"]], at + n)[at:]
        if at == 0:
            engine.reset(seq)
        engine.mark([h["at"]])
        try:
            y, = engine.run([{"seq": seq, "pos": at, "x": x, "out": "k" if engine.last else "h"}])
            if isinstance(y, Exception):
                raise y
            return Packed.of(engine.seen[0][0], self.keeps, engine.marks[0][1]).data
        finally:
            engine.mark(self.marks, SUMS)

    def reset(self, seq: int, keep: bool):
        """A request is over. keep: its text may go on, with another question."""
        self.active.discard(seq)
        if self.engine and not keep:
            self.engine.reset(seq)


class Desk:
    """What a machine computes next: a single list for all the validators it works for, so that their passes are computed together.
    run(fn, *args): calls fn where the device computes. While it computes, the next frames arrive and the last answers leave."""

    def __init__(self, holder: Holder, run):
        self.holder, self.run, self.waiting, self.news = holder, run, [], asyncio.Event()
        self.task = asyncio.create_task(self.work())

    def put(self, h: dict, payload: bytes, seat: Seat):
        self.waiting.append((h, payload, seat))
        self.news.set()

    def drop(self, seat: Seat):
        """Nobody waits any more for what this validator asked."""
        self.waiting[:] = [f for f in self.waiting if f[2] is not seat]

    async def work(self):
        holder = self.holder
        while True:
            if not self.waiting:
                self.news.clear()
                await self.news.wait()
                continue
            frames = holder.batcher.take(self.waiting) if holder.batcher else [self.waiting.pop(0)]
            t0 = time.perf_counter()
            answers = await answer(holder, self.run, [f[:2] for f in frames], frames[0][2].peers)
            ms = (time.perf_counter() - t0) * 1000
            for (h, payload, seat), y in zip(frames, answers):  # report an error to the validator, keep serving
                extra, body = ({}, y) if isinstance(y, bytes) else (y, b"") if isinstance(y, dict) else (failure(y), b"")
                if seat.peers and "pass" in h:
                    told, body = seat.peers.hand(h, payload, y, holder.inside.pop(h["pass"], ()), holder.first)
                    extra = extra | told
                seat.replies.put_nowait(pack({"id": h.get("id"), "ok": True, "ms": ms, "b": len(frames), **extra}, body))


def failure(e: Exception) -> dict:
    return {"ok": False, "error": f"{type(e).__name__}: {e}"}


async def session(ws, holder: Holder, run, on_welcome=None, peers: Peers | None = None, desk: Desk | None = None, machine: Machine | None = None,
                  who: str | None = None):
    """Answers the frames of a connection. on_welcome(frame): nobody is obeyed before it has accepted them. peers: its direct links with the
    other machines of its line. desk, machine: what it shares with its connections to the other validators, this one being `who`."""
    seat, calls, own = Seat(peers, who), set(), desk is None
    desk, replies = desk or Desk(holder, run), seat.replies

    async def reach(h):
        try:
            if h["op"] == "fetch" and machine and "order" in h:
                machine.ordered(seat, h)
            elif h["op"] == "fetch" and machine:
                raise PermissionError("no order says to download this")
            if h["op"] == "assign":
                told = {"shard": await machine.assign(seat, h)}
            else:
                told = await (asyncio.to_thread(holder.fetch, h["model"], h["quant"], h["l0"], h["l1"]) if h["op"] == "fetch" else
                              peers.dial(h) if h["op"] == "dial" else peers.reach(h["to"]))
            told = {**(told or {}), "ok": True}
        except Exception as e:
            told = failure(e)
        replies.put_nowait(pack({"id": h.get("id"), **told}))

    async def again(h, payload):
        await machine.redo(seat, h)
        desk.put(h, payload, seat)

    def later(coro):
        calls.add(task := asyncio.create_task(coro))
        task.add_done_callback(calls.discard)

    def linked(h, payload) -> bool:
        """What concerns the links, or a download, does not wait for the computations."""
        if h["op"] == "assign":
            peers.forget(None)
            peers.drawn = {}
        elif h["op"] == "reset":
            peers.forget(h["seq"], h.get("keep", False))
        elif h["op"] == "forward" and h.get("from"):
            peers.arrive(h["pass"], 0, (h, payload))
            return True
        elif h["op"] == "states":  # their link is broken: they come through the validator
            peers.arrive(h["pass"], 1, payload)
            return True
        elif h["op"] == "meet":
            peers.caller = h["link"], bytes.fromhex(h["key"])
            replies.put_nowait(pack({"id": h.get("id"), "ok": True}))
            return True
        elif h["op"] in ("dial", "knock", "fetch"):
            later(reach(h))
            return True
        elif h["op"] in ("keep", "show"):
            try:
                told, body = {"ok": True}, peers.show(h["what"]) if h["op"] == "show" else peers.keep(h["passes"]) or b""
            except Exception as e:
                told, body = failure(e), b""
            replies.put_nowait(pack({"id": h.get("id"), **told}, body))
            return True
        return False
    if peers:
        peers.forget(None)
        peers.deliver = lambda frame: desk.put(*frame, seat)

    async def read():
        known = on_welcome is None
        async for frame in ws:
            h, payload = unpack(frame)
            if h["op"] == "welcome":
                if on_welcome:
                    on_welcome(h)
                    known = True
                    if machine:
                        machine.there.add(who)
                continue
            if not known:
                raise PermissionError("this validator did not say who it is")
            if h["op"] == "go" and not machine:
                raise Moved(h["url"])
            if h["op"] == "assign":  # whatever was asked of the layers it held, nobody waits for it any more
                desk.drop(seat)
            if machine and not machine.mine(seat, h):
                replies.put_nowait(pack({"id": h.get("id"), **failure(PermissionError("this validator has no such place here"))}))
            elif not peers or not linked(h, payload):
                if machine and h["op"] in ("assign", "again"):
                    later(reach(h) if h["op"] == "assign" else again(h, payload))
                else:
                    desk.put(h, payload, seat)

    async def send():
        while True:
            await ws.send(await replies.get())

    reader, sender = asyncio.create_task(read()), asyncio.create_task(send())
    try:
        await asyncio.wait({reader, desk.task}, return_when=asyncio.FIRST_COMPLETED)
        await (reader if reader.done() else desk.task)  # raises what ended the connection, if anything did
    finally:
        desk.drop(seat)
        if machine:
            machine.gone(seat)
        for task in (reader, sender, *calls, *[desk.task] * own):
            task.cancel()


async def answer(holder: Holder, run, frames: list[tuple[dict, bytes]], peers: Peers | None = None) -> list[bytes | dict | Exception]:
    """What each frame asked for: several only if they are passes computed together."""
    h = frames[0][0]
    try:
        if h["op"] == "forward":
            return await run(holder.forward, frames)
        if h["op"] == "reset":
            await run(holder.reset, h["seq"], h.get("keep", False))
        elif h["op"] == "again":
            return [await run(holder.again, h, peers.states | peers.drawn)]
        elif h["op"] == "wake":
            await run(holder.wake)
        elif h["op"] == "speed":  # of this connection
            return [os.urandom(1024 * min(h["kb"], 4096))]
        elif h["op"] == "assign":
            print(f"assigned layers [{h['l0']}, {h['l1']}) of {h['model']} {h['quant']}"
                  if h["l0"] is not None else "standby", flush=True)
            return [{"shard": await run(holder.load, h["model"], h["quant"], h["l0"], h["l1"],
                                        h.get("n_ctx", 4096), h.get("n_seq", 1), h.get("marks", ()), h.get("keeps", "float16"))}]
        else:
            raise ValueError(f"unknown op {h['op']}")
        return [b""]
    except Exception as e:
        return [e] * len(frames)


class Moved(Exception):
    """The validator sends this machine to another of its relays (blin/relays.py)."""


FEATURES = {"direct": True, "marks": True, "moves": True}  # what a validator may ask of this client


async def serve(url: str, hello: dict, holder: Holder, headers=None, on_welcome=None, stop_after_errors=0, port: int = 0, moved=None):
    """Serves the router or validator at `url`, reconnecting forever.

    headers(): fresh authentication headers for each connection. on_welcome(frame): checks the
    validator's identity, raises to refuse it. port: open to the other machines of its line, which then send it their states
    directly (blin/links.py). Without one, it can only call the next machine. moved(url): called when it is sent to another relay, which
    has to prove the same identity.
    """
    peers, hello = Peers(port), {**hello, **FEATURES, "port": port or None}
    try:
        async with computing(holder) as run:
            await peers.listen()
            await dial(url, hello, holder, headers, on_welcome, stop_after_errors, run, peers, moved)
    finally:
        peers.close()


@contextlib.asynccontextmanager
async def computing(holder: Holder):
    """Where a machine computes: run(fn, *args)."""
    compute = ThreadPoolExecutor(max_workers=1)  # one compute thread: engines are not re-entrant
    loop = asyncio.get_running_loop()
    run = lambda fn, *args: loop.run_in_executor(compute, fn, *args)

    async def rest():
        while True:
            await asyncio.sleep(5)
            await run(holder.rest)
    resting = asyncio.create_task(rest())
    try:
        yield run
    finally:
        resting.cancel()


async def dial(url, hello, holder, headers, on_welcome, stop_after_errors, run, peers, moved=None, **shared):
    """Keeps a connection to a validator. shared: what it has in common with those to the others (session)."""
    failures = 0
    while True:
        try:
            extra = headers() if headers else None
            async with websockets.connect(url, max_size=None, compression=None, additional_headers=extra, open_timeout=20,
                                          ping_interval=PING_S, ping_timeout=SILENT_S) as ws:
                await ws.send(pack({"op": "hello", **hello, "shard": holder.info}))
                print(f"connected to {url}", flush=True)
                failures = 0
                if not shared:
                    holder.active.clear()  # requests of a lost connection never come back
                await session(ws, holder, run, on_welcome, peers, **shared)
        except Moved as e:
            url = str(e)
            print(f"another relay needs this machine: {url}", flush=True)
            if moved:
                moved(url)
        except (OSError, TimeoutError, websockets.WebSocketException) as e:
            failures += 1
            print(f"connection to {url} lost ({type(e).__name__}: {e}), retrying in {min(failures, 5)} s", flush=True)
            if stop_after_errors and failures >= stop_after_errors:
                raise
            await asyncio.sleep(min(failures, 5))  # its line waits for it, for a moment (blin/validator.py, back)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--router", default="ws://127.0.0.1:8765/ws")
    ap.add_argument("--model", default="qwen3.5-0.8b", help="see blin/weights.py")
    ap.add_argument("--layers", required=True, help="a:b, layers [a, b); b = -1 for the last layer")
    ap.add_argument("--quant", default="Q4_0", help="GGUF quantization, for a model of our list")
    ap.add_argument("--gpu-layers", type=int, default=99, help="0 = CPU only")
    ap.add_argument("--threads", type=int, default=0, help="0 = all cores")
    ap.add_argument("--name", default=platform.node())
    ap.add_argument("--port", type=int, default=0, help="open to the other machines of the line (blin/links.py)")
    args = ap.parse_args()

    a, b = (int(v) for v in args.layers.split(":"))
    holder = Holder(args.threads, args.gpu_layers)
    info = holder.load(args.model, args.quant, a, b)
    print(f"shard ready: {info}", flush=True)
    asyncio.run(serve(args.router, capabilities(args.name, None, 0 if args.gpu_layers else None), holder, port=args.port))


if __name__ == "__main__":
    main()
