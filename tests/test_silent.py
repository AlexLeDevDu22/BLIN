"""A device that goes silent in the middle of an answer, without closing its connection (a network that freezes, a laptop
that sleeps): the router must notice within seconds, the answer must go on on another line, and the device must come back
by itself when it wakes up. And one whose engine dies, or hangs, starts another.

Two lines of two devices on this machine's CPU, a standalone router; the device is frozen with SIGSTOP, as a frozen network
would leave it: its connection open, nothing coming from it, not even a goodbye.

    uv run python tests/test_silent.py        exit code 0 = pass
"""
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from blin.worker import Holder  # noqa: E402

NOTICED_S, BACK_S = 10.0, 30.0  # a silent device is gone within NOTICED_S; once awake, it serves again within BACK_S


def get(url: str) -> dict:
    return json.load(urllib.request.urlopen(url, timeout=10))


def up(url: str) -> dict | None:
    try:
        return get(url)
    except OSError:  # not listening yet
        return None


def wait(what: str, check, timeout: float, every: float = 0.2):
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        if value := check():
            return value
        time.sleep(every)
    raise TimeoutError(f"{what}: nothing after {timeout:.0f} s")


def engine_lost():
    """The engine dies just as it is asked to stop, or does not answer any more: the device drops it and loads its next layers."""
    holder, layers = Holder(threads=2, gpu_layers=0), ("qwen3.5-0.8b", "Q8_0", 8, 12)
    holder.load(*layers)
    for how in (signal.SIGKILL, signal.SIGSTOP):
        p = holder.engine.p
        p.send_signal(how)
        if how == signal.SIGKILL:
            p.wait()
            p.poll = lambda: None  # not known yet
        assert holder.load(*layers)["l0"] == 8 and holder.engine.p is not p
    holder.unload()


def main() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url, env = f"http://127.0.0.1:{port}", {**os.environ, "HF_HUB_OFFLINE": "1"}
    run = lambda *args: subprocess.Popen([sys.executable, "-m", *args], cwd=ROOT, env=env, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL)
    procs = {"router": run("blin.router", "--port", str(port), "--quant", "Q8_0")}
    failures = []
    engine_lost()
    print("  PASS  an engine that dies or hangs is replaced")

    def check(ok: bool, what: str):
        print(("  PASS  " if ok else "  FAIL  ") + what, flush=True)
        if not ok:
            failures.append(what)

    try:
        wait("the router", lambda: up(f"{url}/status"), 60, 0.5)
        for name, layers in (("a0", "0:12"), ("a1", "12:-1"), ("b0", "0:12"), ("b1", "12:-1")):
            procs[name] = run("blin.worker", "--router", f"ws://127.0.0.1:{port}/ws", "--layers", layers, "--quant", "Q8_0",
                              "--gpu-layers", "0", "--threads", "2", "--name", name)
        wait("two lines", lambda: len(get(f"{url}/status")["chains"]) == 2, 300, 1)
        names = lambda: {w["name"]: w for w in get(f"{url}/status")["workers"]}

        answer = {}
        body = json.dumps({"prompt": "Write a long story about a lighthouse keeper and his cat.", "max_tokens": 200}).encode()
        request = urllib.request.Request(f"{url}/v1/generate", body, {"content-type": "application/json"})
        thread = threading.Thread(target=lambda: answer.update(json.load(urllib.request.urlopen(request, timeout=600))))
        t_ask = time.perf_counter()
        thread.start()
        frozen = wait("a device at work", lambda: next((n for n, w in names().items() if w["busy"]), None), 60, 0.05)
        time.sleep(1.0)  # well into the answer
        procs[frozen].send_signal(signal.SIGSTOP)
        t0 = time.perf_counter()
        try:
            noticed = wait("the router noticing", lambda: frozen not in names() and time.perf_counter() - t0, 120)
        except TimeoutError:
            noticed = float("inf")
        thread.join(600)
        took = time.perf_counter() - t_ask
        check(noticed <= NOTICED_S, f"{frozen} frozen mid-answer: the router lets it go after {noticed:.1f} s "
                                    f"(at most {NOTICED_S:.0f})")
        check(answer.get("tokens") == 200 and answer.get("failovers", 0) >= 1,
              f"the answer goes on on the other line: {answer.get('tokens')} of 200 tokens, {answer.get('failovers')} "
              f"failover, in {took:.1f} s")

        procs[frozen].send_signal(signal.SIGCONT)
        t1 = time.perf_counter()
        try:
            back = wait("its return", lambda: frozen in names() and time.perf_counter() - t1, 120)
        except TimeoutError:
            back = float("inf")
        check(back <= BACK_S, f"{frozen} awake again: it serves again after {back:.1f} s (at most {BACK_S:.0f})")
        wait("two lines again", lambda: len(get(f"{url}/status")["chains"]) == 2, 60)
    finally:
        for p in procs.values():
            p.send_signal(signal.SIGCONT)
            p.terminate()
        for p in procs.values():
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
    print("ALL PASSED" if not failures else f"{len(failures)} FAILED")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
