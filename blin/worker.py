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

from blin.engines import MODELS, TOP_K, LlamaCppShard, MlxShard, gguf_path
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


def load_shard(engine: str, model: str, quant: str, l0: int, l1: int, threads: int, gpu_layers: int):
    """Loads layers [l0, l1); returns (engine, backend description)."""
    if engine == "mlx":
        return MlxShard(MODELS[model]["mlx"], l0, l1), "mlx 4-bit"
    log = open(Path(tempfile.gettempdir()) / f"blin-shard-{os.getpid()}.log", "w")
    shard = LlamaCppShard(gguf_path(model, quant), l0, l1, gpu_layers=gpu_layers, threads=threads, log=log)
    gpu = gpu_layers > 0 and platform.system() == "Darwin"
    return shard, f"llama.cpp {quant} " + ("metal" if gpu else f"cpu ×{threads or os.cpu_count()}")


def self_benchmark(engine, n_tokens=16) -> float:
    """Decode speed of this shard alone, in ms per token."""
    x0 = np.zeros(8, np.int32) if engine.first else np.zeros((8, engine.n_embd), np.float32)
    out = "k" if engine.last else "h"
    engine.forward(0, 0, x0, out)
    x1 = x0[:1]
    t0 = time.perf_counter()
    for i in range(n_tokens):
        engine.forward(0, 8 + i, x1, out)
    engine.reset(0)
    return (time.perf_counter() - t0) * 1000 / n_tokens


def shard_info(engine, backend: str, model: str, quant: str, ms: float) -> dict:
    return {"model": model, "quant": quant, "engine": backend, "l0": engine.l0, "l1": engine.l1,
            "n_layer": engine.n_layer, "n_embd": engine.n_embd, "first": engine.first, "last": engine.last,
            "ms_per_token": round(ms, 2)}


class Cheat:
    """Test and demo only: answers without computing its layers. The validator's audits must catch it."""

    def __init__(self, engine, at=0.0):
        self.engine, self.at = engine, at  # honest until time.monotonic() reaches `at`
        self.rng = np.random.default_rng()

    def __getattr__(self, name):
        return getattr(self.engine, name)

    def forward(self, seq, pos0, x, out):
        if time.monotonic() < self.at:
            return self.engine.forward(seq, pos0, x, out)
        if out == "h":  # skips its layers: hands the input on (or noise, for the first shard)
            return x if not self.engine.first else self.rng.normal(0, 1, (len(x), self.engine.n_embd)).astype(np.float32)
        ids = self.rng.choice(self.engine.n_vocab, TOP_K, replace=False).astype(np.float32)
        return np.concatenate([ids, np.sort(self.rng.normal(10, 2, TOP_K))[::-1].astype(np.float32), [12.0]]).astype(np.float32)


class Slow:
    """Simulation only: computes `factor` times slower, as a slower device would. Docker can cap a
    container's CPU time, not slow a core down: a capped container still runs a short burst at full speed.

    A decode step is stretched from the best time seen on this host, so that the hiccups of other
    containers sharing the host are added once, not multiplied by the factor."""

    def __init__(self, engine, factor: float):
        self.engine, self.factor, self.best = engine, factor, float("inf")

    def __getattr__(self, name):
        return getattr(self.engine, name)

    def forward(self, seq, pos0, x, out):
        t0 = time.perf_counter()
        y = self.engine.forward(seq, pos0, x, out)
        dt = time.perf_counter() - t0
        if len(x) == 1:
            dt = self.best = min(self.best, dt)
        time.sleep(dt * (self.factor - 1))
        return y


def forward_frame(engine, h: dict, payload: bytes) -> bytes:
    """Runs one forward frame: decodes the input, computes, encodes the output."""
    if engine.first:
        x = np.frombuffer(payload, np.int32)
    else:
        x = from_bytes(payload, h["dtype"], (h["n"], engine.n_embd))
    y = engine.forward(h["seq"], h["pos"], x, h["out"])
    return to_bytes(y, h["dtype"]) if h["out"] == "h" else to_bytes(y, "float32")


class Holder:
    """The shard this worker holds, if any, and how to load another one."""

    def __init__(self, engine_kind="llama", threads=0, gpu_layers=99, cheat: float | None = None, slow=1.0):
        self.kind, self.threads, self.gpu_layers, self.slow = engine_kind, threads, gpu_layers, slow
        self.cheat_at = None if cheat is None else time.monotonic() + cheat  # test only: when cheating starts
        self.engine, self.info = None, None

    def load(self, model, quant, l0, l1) -> dict | None:
        self.unload()
        if l0 is None:
            return None
        engine, backend = load_shard(self.kind, model, quant, l0, l1, self.threads, self.gpu_layers)
        if self.slow > 1:
            engine = Slow(engine, self.slow)
        ms = self_benchmark(engine)
        self.engine = engine if self.cheat_at is None else Cheat(engine, self.cheat_at)
        self.info = shard_info(engine, backend, model, quant, ms)
        return self.info

    def unload(self):
        if self.engine is not None:
            self.engine.close()
        self.engine, self.info = None, None


async def serve(url: str, hello: dict, holder: Holder, headers=None, on_welcome=None, stop_after_errors=0):
    """Serves the router or validator at `url`, reconnecting forever.

    headers(): fresh authentication headers for each connection. on_welcome(frame): checks the
    validator's identity, raises to refuse it.
    """
    compute = ThreadPoolExecutor(max_workers=1)  # one compute thread: engines are not re-entrant
    loop = asyncio.get_running_loop()
    failures = 0
    while True:
        try:
            extra = headers() if headers else None
            async with websockets.connect(url, max_size=None, additional_headers=extra, open_timeout=20) as ws:
                await ws.send(pack({"op": "hello", **hello, "shard": holder.info}))
                print(f"connected to {url}", flush=True)
                failures = 0
                async for frame in ws:
                    h, payload = unpack(frame)
                    if h["op"] == "welcome":
                        if on_welcome:
                            on_welcome(h)
                        continue
                    reply, body, t0 = {"id": h.get("id"), "ok": True}, b"", time.perf_counter()
                    try:
                        if h["op"] == "forward":
                            body = await loop.run_in_executor(compute, forward_frame, holder.engine, h, payload)
                        elif h["op"] == "reset":
                            await loop.run_in_executor(compute, holder.engine.reset, h["seq"])
                        elif h["op"] == "assign":
                            print(f"assigned layers [{h['l0']}, {h['l1']}) of {h['model']} {h['quant']}"
                                  if h["l0"] is not None else "standby", flush=True)
                            reply["shard"] = await loop.run_in_executor(
                                compute, holder.load, h["model"], h["quant"], h["l0"], h["l1"])
                        else:
                            raise ValueError(f"unknown op {h['op']}")
                    except Exception as e:  # report to the validator, keep serving
                        reply = {"id": h.get("id"), "ok": False, "error": f"{type(e).__name__}: {e}"}
                    reply["ms"] = (time.perf_counter() - t0) * 1000
                    await ws.send(pack(reply, body))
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
