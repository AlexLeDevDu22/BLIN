"""BLIN worker: holds a range of layers of a model and serves it to a router or a validator.

The worker dials out over a WebSocket (never the other way round), so it runs behind NAT, on a home
connection or a phone network, with no port to open. It either loads fixed layers at start
(standalone router, benchmarks) or waits for the validator to tell it which layers to load.

    uv run python -m blin.worker --router ws://HOST:8765/ws --engine llama --layers 0:12
"""

import argparse
import asyncio
import os
import platform
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import websockets

from blin.engines import DRAFT_VOCAB, MODELS, TOP_K, LlamaCppShard, MlxShard, gguf_path
from blin.timing import Timing
from blin.wire import from_bytes, pack, to_bytes, unpack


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


def capabilities(label: str | None, mem_mib: float | None) -> dict:
    """What the device announces to the validator."""
    cpus, mem, limited = device_resources()
    if mem_mib is None:
        # a container is a whole simulated device; a real machine keeps half its memory for its owner
        mem_mib = mem * 0.95 if limited else mem * 0.5
    apple = platform.system() == "Darwin" and platform.machine() == "arm64"
    return {"name": label or platform.node(), "device": device_name(), "os": platform.system(),
            "arch": platform.machine(), "cpus": round(cpus, 2), "ram_mib": round(mem), "mem_mib": round(mem_mib),
            "gpu": "metal" if apple else None}


def load_shard(engine: str, model: str, quant: str, l0: int, l1: int, threads: int, gpu_layers: int,
               n_ctx: int = 4096, n_seq: int = 1):
    """Loads layers [l0, l1) with n_seq sequence slots sharing n_ctx tokens; returns (engine, backend)."""
    if engine == "mlx":
        if n_seq > 1:
            raise ValueError("the mlx engine serves one sequence at a time")
        return MlxShard(MODELS[model]["mlx"], l0, l1), "mlx 4-bit"
    log = open(Path(tempfile.gettempdir()) / f"blin-shard-{os.getpid()}.log", "w")
    shard = LlamaCppShard(gguf_path(model, quant), l0, l1, n_ctx=n_ctx, gpu_layers=gpu_layers, threads=threads,
                          log=log, n_seq=n_seq, draft_vocab=DRAFT_VOCAB)
    gpu = gpu_layers > 0 and platform.system() == "Darwin"
    return shard, f"llama.cpp {quant} " + ("metal" if gpu else f"cpu ×{threads or os.cpu_count()}")


def self_benchmark(engine, n_tokens=16) -> float:
    """Decode speed of this shard alone, in ms per token."""
    x0 = np.zeros(8, np.int32) if engine.first else np.zeros((8, engine.n_embd), np.float32)
    out = "k" if engine.last else "h"
    step = lambda pos, x: engine.run([{"seq": 0, "pos": pos, "x": x, "out": out}])
    step(0, x0)
    t0 = time.perf_counter()
    for i in range(n_tokens):
        step(8 + i, x0[:1])
    engine.reset(0)
    return (time.perf_counter() - t0) * 1000 / n_tokens


def shard_info(engine, backend: str, model: str, quant: str, ms: float, n_seq: int = 1) -> dict:
    return {"model": model, "quant": quant, "engine": backend, "l0": engine.l0, "l1": engine.l1,
            "n_layer": engine.n_layer, "n_embd": engine.n_embd, "first": engine.first, "last": engine.last,
            "max_draft": getattr(engine, "max_draft", 0), "drafts": getattr(engine, "drafts", False),
            "n_seq": n_seq, "ms_per_token": round(ms, 2)}


class Cheat:
    """Test and demo only: answers without computing its layers. The validator's audits must catch it."""

    def __init__(self, engine, at=0.0):
        self.engine, self.at = engine, at  # honest until time.monotonic() reaches `at`
        self.rng = np.random.default_rng()

    def __getattr__(self, name):
        return getattr(self.engine, name)

    def run(self, jobs):
        return self.engine.run(jobs) if time.monotonic() < self.at else list(map(self.fake, jobs))

    def fake(self, job):
        x, out = job["x"], job["out"]
        if out == "h":  # skips its layers: hands the input on (or noise, for the first shard)
            return x if not self.engine.first else self.rng.normal(0, 1, (len(x), self.engine.n_embd)).astype(np.float32)
        ids = self.rng.choice(self.engine.n_vocab, TOP_K, replace=False).astype(np.float32)
        top = np.concatenate([ids, np.sort(self.rng.normal(10, 2, TOP_K))[::-1].astype(np.float32)])
        return top if out == "k" else np.concatenate([np.zeros(2, np.float32), top])


def pass_ms(timing: Timing, engine, jobs: list[dict], results: list) -> float:
    """How long a simulated device takes for a pass that gave these results."""
    sizes, outputs, drafts, reading = [len(j["x"]) for j in jobs], 0, [], 0.0
    if engine.last:
        outputs = sum(1 + j.get("check", 0) for j in jobs)
        for j, y in zip(jobs, results):
            if want := j.get("draft", 0):
                drafts.append(min(want, int(y[1]) + 1))  # it stops one draft after the last good one
                reading += timing.layer_ms(len(j["x"])) if j["pos"] == 0 else 0.0  # the draft head reads the prompt too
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


SPEC = ("check", "draft", "min_p", "temperature", "seed")  # speculation, blin_engine.h


def read_job(engine, h: dict, payload: bytes) -> dict:
    """The work a forward frame asks for (the arguments of engine.run)."""
    job = {"seq": h["seq"], "pos": h["pos"], "out": h["out"], **{k: h[k] for k in SPEC if k in h}}
    if engine.first:
        return job | {"x": np.frombuffer(payload, np.int32)}
    if h["out"] == "s":  # the token ids follow the hidden states
        payload, ids = payload[:-4 * h["n"]], payload[-4 * h["n"]:]
        job["ids"] = np.frombuffer(ids, np.int32)
    return job | {"x": from_bytes(payload, h["dtype"], (h["n"], engine.n_embd))}


def forward_frame(engine, h: dict, payload: bytes) -> bytes:
    """Runs one forward frame: decodes the input, computes, encodes the output."""
    y, = engine.run([read_job(engine, h, payload)])
    if isinstance(y, Exception):
        raise y
    return to_bytes(y, h["dtype"] if h["out"] == "h" else "float32")


class Holder:
    """The shard this worker holds, if any, and how to load another one."""

    def __init__(self, engine_kind="llama", threads=0, gpu_layers=99, cheat: float | None = None,
                 timing: Timing | None = None, idle: float = 0.0):
        self.kind, self.threads, self.gpu_layers, self.timing = engine_kind, threads, gpu_layers, timing
        self.idle = idle  # seconds without work after which the weights leave the memory (0: never)
        self.args, self.active, self.used = None, set(), time.monotonic()
        self.cheat_at = None if cheat is None else time.monotonic() + cheat  # test only: when cheating starts
        self.engine, self.info = None, None

    def load(self, model, quant, l0, l1, n_ctx=4096, n_seq=1) -> dict | None:
        self.unload()
        if l0 is None:
            return None
        self.args = (self.kind, model, quant, l0, l1, self.threads, self.gpu_layers, n_ctx, n_seq)
        engine, backend = self._open()
        ms = self_benchmark(engine)
        self.engine = engine if self.cheat_at is None else Cheat(engine, self.cheat_at)
        self.info = shard_info(engine, backend, model, quant, ms, n_seq)
        self.used = time.monotonic()
        return self.info

    def _open(self):
        engine, backend = load_shard(*self.args)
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
        """Frees the weights of an idle device. It keeps its layers: the next request brings them back."""
        if self.idle and self.engine and not self.active and time.monotonic() - self.used > self.idle:
            self.engine.close()
            self.engine = None
            print("idle: layers out of memory until the next request", flush=True)

    def forward(self, h: dict, payload: bytes) -> bytes:
        engine = self.wake()
        self.active.add(h["seq"])
        return forward_frame(engine, h, payload)

    def reset(self, seq: int):
        self.active.discard(seq)
        if self.engine:
            self.engine.reset(seq)


async def session(ws, holder: Holder, run, on_welcome=None):
    """Answers the frames of a connection, in order. run(fn, *args): calls fn where the device computes."""
    async for frame in ws:
        h, payload = unpack(frame)
        if h["op"] == "welcome":
            if on_welcome:
                on_welcome(h)
            continue
        reply, body, t0 = {"id": h.get("id"), "ok": True}, b"", time.perf_counter()
        try:
            if h["op"] == "forward":
                body = await run(holder.forward, h, payload)
            elif h["op"] == "reset":
                await run(holder.reset, h["seq"])
            elif h["op"] == "wake":
                await run(holder.wake)
            elif h["op"] == "assign":
                print(f"assigned layers [{h['l0']}, {h['l1']}) of {h['model']} {h['quant']}"
                      if h["l0"] is not None else "standby", flush=True)
                reply["shard"] = await run(holder.load, h["model"], h["quant"], h["l0"], h["l1"],
                                           h.get("n_ctx", 4096), h.get("n_seq", 1))
            else:
                raise ValueError(f"unknown op {h['op']}")
        except Exception as e:  # report to the validator, keep serving
            reply = {"id": h.get("id"), "ok": False, "error": f"{type(e).__name__}: {e}"}
        reply["ms"] = (time.perf_counter() - t0) * 1000
        await ws.send(pack(reply, body))


async def serve(url: str, hello: dict, holder: Holder, headers=None, on_welcome=None, stop_after_errors=0):
    """Serves the router or validator at `url`, reconnecting forever.

    headers(): fresh authentication headers for each connection. on_welcome(frame): checks the
    validator's identity, raises to refuse it.
    """
    compute = ThreadPoolExecutor(max_workers=1)  # one compute thread: engines are not re-entrant
    loop = asyncio.get_running_loop()

    async def rest():
        while True:
            await asyncio.sleep(5)
            await loop.run_in_executor(compute, holder.rest)

    resting = asyncio.create_task(rest())
    try:
        await _serve(url, hello, holder, headers, on_welcome, stop_after_errors, compute, loop)
    finally:
        resting.cancel()


async def _serve(url, hello, holder, headers, on_welcome, stop_after_errors, compute, loop):
    failures = 0
    while True:
        try:
            extra = headers() if headers else None
            async with websockets.connect(url, max_size=None, additional_headers=extra, open_timeout=20) as ws:
                await ws.send(pack({"op": "hello", **hello, "shard": holder.info}))
                print(f"connected to {url}", flush=True)
                failures = 0
                holder.active.clear()  # requests of a lost connection never come back
                await session(ws, holder, lambda fn, *args: loop.run_in_executor(compute, fn, *args), on_welcome)
        except (OSError, TimeoutError, websockets.WebSocketException) as e:
            failures += 1
            print(f"connection to {url} lost ({type(e).__name__}: {e}), retrying in 5 s", flush=True)
            if stop_after_errors and failures >= stop_after_errors:
                raise
            await asyncio.sleep(5)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--router", default="ws://127.0.0.1:8765/ws")
    ap.add_argument("--model", default="qwen3.5-0.8b", choices=list(MODELS))
    ap.add_argument("--engine", default="llama", choices=["llama", "mlx"])
    ap.add_argument("--layers", required=True, help="a:b, layers [a, b); b = -1 for the last layer")
    ap.add_argument("--quant", default="Q4_0", help="llama engine: GGUF quantization")
    ap.add_argument("--gpu-layers", type=int, default=99, help="llama engine: 0 = CPU only")
    ap.add_argument("--threads", type=int, default=0, help="llama engine: 0 = all cores")
    ap.add_argument("--name", default=platform.node())
    args = ap.parse_args()

    a, b = (int(v) for v in args.layers.split(":"))
    holder = Holder(args.engine, args.threads, args.gpu_layers)
    info = holder.load(args.model, args.quant, a, b)
    print(f"shard ready: {info}", flush=True)
    asyncio.run(serve(args.router, capabilities(args.name, None), holder))


if __name__ == "__main__":
    main()
