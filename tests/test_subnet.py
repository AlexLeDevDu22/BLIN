"""End-to-end test of the BLIN subnet, on the Docker demo with its local chain.

1. A request rides a line of several miners and answers like the whole model on the validator.
2. A device unplugged in the middle of an answer does not fail the request, and its weight on chain
   falls while it is away.
3. A miner that works honestly, then cheats, is caught by an audit and banned, and its weight on
   chain falls to 0.

    scripts/demo.sh up && uv run python tests/test_subnet.py
"""

import json
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "http://localhost:8765"


def state() -> dict:
    return json.load(urllib.request.urlopen(f"{URL}/api/state", timeout=10))


def generate(started: threading.Event | None = None, **body) -> dict[str, list]:
    """Sends a request to the network; returns its server-sent events, by kind. Sets `started` once
    5 tokens have arrived."""
    req = urllib.request.Request(f"{URL}/api/generate", json.dumps(body).encode(),
                                 {"content-type": "application/json"})
    events, kind = {}, None
    with urllib.request.urlopen(req, timeout=600) as r:
        for raw in r:
            line = raw.decode().rstrip("\n")
            if line.startswith("event: "):
                kind = line[7:]
            elif line.startswith("data: "):
                events.setdefault(kind, []).append(json.loads(line[6:]))
                if started and len(events.get("token", [])) == 5:
                    started.set()
    return events


def wait(what: str, check, timeout: float):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if value := check():
            return value
        time.sleep(2)
    raise TimeoutError(f"{what}: nothing after {timeout:.0f} s")


def demo(*args):
    subprocess.run([str(ROOT / "scripts/demo.sh"), *args], check=True, capture_output=True)


def device(name: str) -> dict | None:
    return next((d for d in state()["devices"] if d["name"] == name), None)


def proven_line() -> list[int] | None:
    """A line of several devices, all past their probation."""
    s = state()
    dev = {d["uid"]: d for d in s["devices"]}
    return next((c["uids"] for c in s["chains"]
                 if len(c["uids"]) > 1 and all(dev[u].get("probation") == 0 for u in c["uids"])), None)


def check(what: str, ok: bool, detail: str) -> bool:
    print(f"{'ok  ' if ok else 'FAIL'} {what}: {detail}", flush=True)
    return ok


def split_answer() -> bool:
    line = wait("a line of several proven devices", proven_line, 600)
    ev = generate(prompt="Explain in two sentences why the sky is blue.", max_tokens=40, line=line, compare=True)
    rode = [w["uid"] for w in ev["chain"][0]["chain"]]
    net, ref = ev["done"][0]["text"], ev["reference"][0]["text"]
    same = next((i for i, (a, b) in enumerate(zip(net, ref)) if a != b), min(len(net), len(ref)))
    # float16 activations between devices: a rare near-tie can flip a late token, never the start
    return check("several miners answer like the whole model", rode == line and same >= min(len(ref), 80),
                 f"line {rode}, {same} of {len(ref)} characters identical: {net[:60]!r}...")


def unplug_mid_answer() -> bool:
    line = wait("a line of several proven devices", proven_line, 600)
    victim = next(d["name"] for d in state()["devices"] if d["uid"] == line[-1])
    # it must have earned some weight on chain first, to lose it
    before = wait(f"{victim} earning weight on chain", lambda: device(victim).get("weight"), 300)
    result, started = {}, threading.Event()
    t = threading.Thread(target=lambda: result.update(generate(
        started, prompt="Write a long story about a lighthouse keeper and his cat.", max_tokens=200, line=line)))
    t.start()
    if not started.wait(120):
        return check("an unplugged device does not fail the request", False, "no token within 120 s")
    demo("unplug", victim)
    t.join(600)
    done = result.get("done", [{}])[0]
    ok = check("an unplugged device does not fail the request",
               "failover" in result and "error" not in result and done.get("tokens") == 200,
               f"{victim} unplugged mid-answer: {len(result.get('failover', []))} failover, "
               f"{done.get('tokens')} of 200 tokens, finished on {[w['name'] for w in done.get('chain', [])]}")
    try:  # no work while away: its score decays epoch after epoch, and so does its weight on chain
        after = wait("its weight falling", lambda: (w := device(victim).get("weight") or 0.0) < 0.8 * before and [w], 300)[0]
        ok &= check("an unplugged device loses weight on chain", True, f"{victim}: {before:.3f} -> {after:.3f}")
    except TimeoutError as e:
        ok = check("an unplugged device loses weight on chain", False, f"{victim}: {e}")
    demo("plug", victim)
    return ok


def cheater() -> bool:
    demo("cheat")
    try:
        wait("the cheater joining", lambda: device("cheater"), 300)
        peak, t0 = 0.0, time.time()

        def banned():
            nonlocal peak
            d = device("cheater")
            peak = max(peak, d.get("weight") or 0.0)
            return d["banned"]
        wait("the cheater caught", banned, 900)
        caught = time.time() - t0
        wait("the cheater's weight on chain back to 0", lambda: not device("cheater").get("weight"), 300)
        d = device("cheater")
        return check("a cheater is caught and loses its weight", d["audits_failed"] >= 1 and d["score"] == 0,
                     f"weight on chain up to {peak:.3f} while honest, caught {caught:.0f} s after joining, "
                     f"score {d['score']}, weight now {d.get('weight')}")
    finally:
        subprocess.run(["docker", "compose", "-f", str(ROOT / "docker/compose.yml"), "--profile", "cheat",
                        "rm", "-sf", "cheater"], capture_output=True)


if __name__ == "__main__":
    urllib.request.urlopen(urllib.request.Request(f"{URL}/api/testing", b'{"on": true}',
                                                  {"content-type": "application/json"})).close()
    results = [split_answer(), unplug_mid_answer(), cheater()]
    sys.exit(0 if all(results) else 1)
