"""BLIN worker: holds a range of layers of a model and serves it to a router.

The worker dials the router over a WebSocket (never the other way round), so it runs behind NAT,
on a home connection or a phone network, with no port to open.

    uv run python -m blin.worker --router ws://HOST:8765/ws --engine llama --layers 0:12
"""

import argparse
import asyncio
import platform
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import websockets

from blin.engines import MODELS, LlamaCppShard, MlxShard, gguf_path
from blin.wire import from_bytes, pack, to_bytes, unpack


def device_name() -> str:
    try:
        if platform.system() == "Darwin":
            return subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
        return Path("/proc/device-tree/model").read_text().strip("\0\n ")
    except (OSError, subprocess.CalledProcessError):
        return platform.machine()


def self_benchmark(engine, n_tokens=16) -> float:
    """Decode speed of this shard alone, in ms per token: the router's first latency estimate."""
    x0 = np.zeros(8, np.int32) if engine.first else np.zeros((8, engine.n_embd), np.float32)
    out = "k" if engine.last else "h"
    engine.forward(0, 0, x0, out)
    x1 = x0[:1]
    t0 = time.perf_counter()
    for i in range(n_tokens):
        engine.forward(0, 8 + i, x1, out)
    engine.reset(0)
    return (time.perf_counter() - t0) * 1000 / n_tokens


async def serve(url: str, engine, info: dict):
    compute = ThreadPoolExecutor(max_workers=1)  # one compute thread: engines are not re-entrant
    loop = asyncio.get_running_loop()
    async for ws in websockets.connect(url, max_size=None):  # reconnects with backoff
        try:
            await ws.send(pack({"op": "hello", **info}))
            print(f"connected to {url}", flush=True)
            async for frame in ws:
                h, payload = unpack(frame)
                reply = {"id": h.get("id"), "ok": True}
                body = b""
                t0 = time.perf_counter()
                try:
                    if h["op"] == "forward":
                        if engine.first:
                            x = np.frombuffer(payload, np.int32)
                        else:
                            x = from_bytes(payload, h["dtype"], (h["n"], engine.n_embd))
                        y = await loop.run_in_executor(compute, engine.forward, h["seq"], h["pos"], x, h["out"])
                        body = to_bytes(y, h["dtype"]) if h["out"] == "h" else to_bytes(y, "float32")
                    elif h["op"] == "reset":
                        await loop.run_in_executor(compute, engine.reset, h["seq"])
                    else:
                        raise ValueError(f"unknown op {h['op']}")
                except Exception as e:  # report to the router, keep serving
                    reply = {"id": h.get("id"), "ok": False, "error": f"{type(e).__name__}: {e}"}
                reply["ms"] = (time.perf_counter() - t0) * 1000
                await ws.send(pack(reply, body))
        except websockets.ConnectionClosed:
            print("router connection lost, reconnecting", flush=True)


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
    if args.engine == "mlx":
        engine = MlxShard(MODELS[args.model]["mlx"], a, b)
        backend = "mlx"
    else:
        engine = LlamaCppShard(gguf_path(args.model, args.quant), a, b, gpu_layers=args.gpu_layers,
                               threads=args.threads, log=open(Path(tempfile.gettempdir()) / f"blin-shard-{a}-{b}.log", "w"))
        backend = f"llama.cpp {args.quant} " + ("cpu" if args.gpu_layers == 0 or platform.system() != "Darwin" else "metal")
    ms = self_benchmark(engine)
    info = {"name": args.name, "device": device_name(), "engine": backend, "model": args.model,
            "l0": engine.l0, "l1": engine.l1, "n_layer": engine.n_layer, "n_embd": engine.n_embd,
            "first": engine.first, "last": engine.last, "ms_per_token": round(ms, 2)}
    print(f"shard ready: {info}", flush=True)
    asyncio.run(serve(args.router, engine, info))


if __name__ == "__main__":
    main()
