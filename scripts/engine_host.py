"""Lends this computer's GPU to the simulated devices: containers on a Mac cannot see it.

    uv run python scripts/engine_host.py      # scripts/demo.sh starts and stops it

A container that sets BLIN_ENGINE asks for a blin-shard process over TCP and talks to it as if it ran
there. The process ends with the connection, and its memory goes back to the system. Listens on this
machine only, and runs nothing but blin-shard on the demo's model, or another one of the same folder.
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.engines import SHARD_BIN, gguf_path  # noqa: E402


async def pipe(reader, writer):
    while data := await reader.read(1 << 16):
        writer.write(data)
        await writer.drain()


async def serve(gguf: str, reader, writer):
    p = None
    try:
        path, *numbers = json.loads(await reader.readline())
        file = Path(gguf).with_name(Path(path).name)
        if file.suffix != ".gguf" or not file.exists() or len(numbers) != 7:
            raise ValueError(f"{file.name}: no such model next to {Path(gguf).name}")
        p = await asyncio.create_subprocess_exec(str(SHARD_BIN), str(file), *(str(int(v)) for v in numbers), limit=1 << 20,
                                                 stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                                                 stderr=asyncio.subprocess.DEVNULL)
        ways = [asyncio.create_task(pipe(reader, p.stdin)), asyncio.create_task(pipe(p.stdout, writer))]
        await asyncio.wait(ways, return_when=asyncio.FIRST_COMPLETED)
        for w in ways:
            w.cancel()
    except (OSError, ValueError) as e:
        print(f"refused: {e}", flush=True)
    finally:
        if p and p.returncode is None:
            p.kill()
            await p.wait()
        writer.close()


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=9933)
    ap.add_argument("--model", default="qwen3.5-0.8b")
    ap.add_argument("--quant", default="Q8_0")
    a = ap.parse_args()
    gguf = gguf_path(a.model, a.quant)
    server = await asyncio.start_server(lambda r, w: serve(gguf, r, w), "127.0.0.1", a.port, limit=1 << 20)
    print(f"engine host on 127.0.0.1:{a.port}: {Path(gguf).name}", flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
