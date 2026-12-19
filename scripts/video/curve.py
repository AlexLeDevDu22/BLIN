"""Draws what each optimization brings, from the measures of scripts/bench_network.py: docs/perf/curve.jpg.

    uv run python scripts/video/curve.py
"""
import asyncio
import json
from pathlib import Path

from cdp import Chrome

PERF = Path(__file__).resolve().parents[2] / "docs/perf"
NAMES = {"00-start": "Start", "01-planner": "Planner", "02-cpu-kernels": "CPU / kernels", "03-mtp": "MTP / speculation",
         "04-prompt-lookup": "Prompt / lookup", "05-adaptive-length": "Adaptive / length", "06-int8": "int8 / on the wire",
         "07-chunked-prefill": "Chunked / prefill", "08-batching": "Continuous / batching", "09-conversation-cache": "Conversation / cache"}


async def main():
    steps = [{"name": name} | json.loads((PERF / f"{file}.json").read_text())["summary"] for file, name in NAMES.items()]
    first, last = steps[0], steps[-1]
    data = {"steps": steps, "title": f"{last['tok_s_one'] / first['tok_s_one']:.1f} times faster for one user, "
                                     f"{last['tok_s_full'] / first['tok_s_full']:.1f} times more work from the same devices",
            "text": "Qwen3.5-0.8B split between six simulated devices. Each point keeps every optimization before it and adds one."}
    async with Chrome(1920, 1080, 2) as c:
        await c.send("Page.addScriptToEvaluateOnNewDocument", source=f"const DATA = {json.dumps(data)};")
        await c.goto((Path(__file__).parent / "curve.html").as_uri(), settle=1)
        (PERF / "curve.jpg").write_bytes(await c.shot(quality=90))


if __name__ == "__main__":
    asyncio.run(main())
