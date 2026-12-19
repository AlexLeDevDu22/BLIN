"""Measures a running BLIN network from the outside, as a user: the same questions, every time.

    uv run python scripts/bench_network.py --label start                       # the Docker simulation (scripts/demo.sh up)
    uv run python scripts/bench_network.py --url http://localhost:8766 --label testnet

First one question at a time, then a conversation, then a full network: every slot taken, a new question as soon as one
ends. Until then the validator asks nothing itself; last, one question at a time while it does, as on the real network.
Greedy answers, so that two runs of the same network write the same text. Results go to docs/perf/<label>.json
(docs/PERFORMANCE.md explains them).
"""
import argparse
import asyncio
import itertools
import json
import statistics
import subprocess
import time
import urllib.request
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parent.parent
PROMPTS = json.loads((ROOT / "scripts/bench_prompts.json").read_text())
LONG = "long"  # the prompt that times how fast a long text is read
CHAT = ["I want to start running. I am 35 and I have not done any sport for years. How should I begin?",
        "How many times per week should I go?", "What should I eat before a run?",
        "My knees hurt a little after the second run. What should I do?", "Write me a short plan for the first month."]
TOKENS = 128  # per answer
WARM_S, FULL_S = 20, 60  # the full network: seconds before counting, then seconds counted


async def ask(url: str, prompt: str | list[dict], tokens: int, count=None) -> dict:
    async with websockets.connect(url.replace("http", "ws", 1) + "/api/generate", max_size=None, open_timeout=60) as ws:
        await ws.send(json.dumps({"prompt" if isinstance(prompt, str) else "messages": prompt, "max_tokens": tokens, "temperature": 0}))
        async for m in ws:
            kind, data = m.split("\n", 1)
            if count and kind == "token":
                count(json.loads(data).get("made", 1))
            if kind == "done":
                return json.loads(data)
            if kind == "error":
                raise RuntimeError(data)
    raise RuntimeError("the validator closed the connection without an answer")


def call(url: str, path: str, body=None) -> dict:
    req = urllib.request.Request(url + path, None if body is None else json.dumps(body).encode(), {"content-type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))


async def ready(url: str, devices: int, timeout: float = 1800) -> dict:
    """Waits until every device is on a line, proven, and quiet; the validator's own questions stop."""
    end, quiet = time.time() + timeout, False
    while time.time() < end:
        st = await asyncio.to_thread(call, url, "/api/state")
        on = [d for d in st["devices"] if d.get("chain") is not None]
        if st["devices"] and all(d["role"] == "failed" for d in st["devices"]):
            raise RuntimeError(f"every device failed: {st['events'][-1]}")
        if len(on) >= devices and all(d["probation"] == 0 for d in on):
            if st["validator"]["testing"]:
                await asyncio.to_thread(call, url, "/api/testing", {"on": False})
            elif quiet and not any(d["in_flight"] for d in on) and not st["validator"]["auditing"]:
                return st
            quiet = True
        await asyncio.sleep(2)
    raise TimeoutError("the network is not ready: see its dashboard")


async def fill(url: str, users: int, tokens: int) -> float:
    """Tokens per second of a network whose slots are all taken."""
    questions, start, made = itertools.cycle(PROMPTS.values()), time.perf_counter() + WARM_S, 0

    def count(n):
        nonlocal made
        made += n if start <= time.perf_counter() < start + FULL_S else 0

    async def user():
        while True:
            await ask(url, next(questions), tokens, count)

    tasks = [asyncio.create_task(user()) for _ in range(users)]
    await asyncio.wait(tasks, timeout=WARM_S + FULL_S, return_when=asyncio.FIRST_EXCEPTION)
    for t in tasks:
        t.cancel()
    for r in await asyncio.gather(*tasks, return_exceptions=True):
        if isinstance(r, Exception):
            raise r
    return made / FULL_S


async def talk(url: str, tokens: int) -> list[dict]:
    """A conversation: each question is asked with all that was said before."""
    said, answers = [], []
    for q in CHAT:
        said.append({"role": "user", "content": q})
        answers.append(r := await ask(url, said, tokens))
        said.append({"role": "assistant", "content": r["text"]})
        print(f"conversation, question {len(answers)}: first word after {r['ttft_ms'] / 1000:5.2f} s ({r['prompt_tokens']} tokens, "
              f"{r.get('cached_tokens', 0)} of them already read)", flush=True)
    return answers


def speed(runs: list[dict]) -> float:
    return round(sum(r["tokens"] - 1 for r in runs) / sum((r["tokens"] - 1) / r["decode_tok_s"] for r in runs), 2)


def summary(single: dict, chat: list[dict], full: float, tested: list[dict]) -> dict:
    """The numbers of docs/PERFORMANCE.md."""
    short = [r["ttft_ms"] for k, rs in single.items() if k != LONG for r in rs]
    return {"tok_s_one": speed([r for rs in single.values() for r in rs]), "tok_s_one_tested": speed(tested),
            "tok_s_by_prompt": {k: round(statistics.mean(r["decode_tok_s"] for r in rs), 2) for k, rs in single.items()},
            "tok_s_full": round(full, 2),
            "ttft_ms": round(statistics.median(short)), "ttft_long_ms": round(statistics.median(r["ttft_ms"] for r in single[LONG])),
            "ttft_chat_ms": round(statistics.median(r["ttft_ms"] for r in chat[1:]))}


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="http://localhost:8765")
    ap.add_argument("--label", required=True)
    ap.add_argument("--devices", type=int, default=6, help="devices that must be on a line before measuring")
    ap.add_argument("--tokens", type=int, default=TOKENS)
    ap.add_argument("--runs", type=int, default=2)
    a = ap.parse_args()
    st = await ready(a.url, a.devices)
    await ask(a.url, "Say hello.", 8)  # devices that rested load their layers again
    single = {k: [] for k in PROMPTS}
    for run in range(a.runs):
        for k, p in PROMPTS.items():
            r = await ask(a.url, p, a.tokens)
            single[k].append({x: r.get(x) for x in ("tokens", "prompt_tokens", "decode_tok_s", "ttft_ms", "text", "failovers", "chain", "tokens_per_pass")})
            print(f"run {run + 1} {k:>10}: {r['decode_tok_s']:6.2f} tok/s, first word after {r['ttft_ms'] / 1000:5.2f} s "
                  f"({r['prompt_tokens']} tokens read, {r['tokens']} written)", flush=True)
    chat = await talk(a.url, a.tokens)
    users = sum(c["slots"] for c in st["chains"])
    full = await fill(a.url, users, a.tokens)
    print(f"full, {users} questions at once: {full:.2f} tok/s in all", flush=True)
    call(a.url, "/api/testing", {"on": True})
    await asyncio.sleep(WARM_S)
    tested = [await ask(a.url, p, a.tokens) for p in PROMPTS.values()]
    print(f"one question at a time while the validator tests the devices: {speed(tested)} tok/s", flush=True)
    out = {"label": a.label, "date": time.strftime("%Y-%m-%d %H:%M"),
           "commit": subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip(),
           "model": st["model_name"], "quant": st["quant"], "network": st["network"],
           "devices": [{k: d.get(k) for k in ("name", "device", "engine", "layers", "unit_ms", "base_ms", "rtt_ms", "mem_mib")}
                       for d in st["devices"] if d.get("chain") is not None],
           "summary": summary(single, chat, full, tested), "single": single,
           "chat": [{x: r.get(x) for x in ("tokens", "prompt_tokens", "cached_tokens", "decode_tok_s", "ttft_ms", "text")} for r in chat]}
    path = ROOT / "docs/perf" / f"{a.label}.json"
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps(out["summary"], indent=1), f"\nwritten to {path.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
