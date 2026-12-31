"""Phones that join from the app, who may command a validator, and a client whose validator moves: uv run python tests/test_join.py"""

import asyncio
import json
import os
import sys
import tempfile
import time
from argparse import Namespace
from collections import deque
from pathlib import Path

import bittensor as bt
import numpy as np
from bittensor.wallet import Keypair
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin import devices
from blin.receipts import Receipts
from blin.validator import ED25519, JOINS_PER_HOUR, SR25519, Validator
from blin.wire import vector
from blin.worker import answer

me = Keypair.create_from_uri("//validator", crypto_type=SR25519)
v = Validator.__new__(Validator)
v.a = Namespace(demo=False, lab=None, sponsor="devices", model="m")
v.hotkey, v.netuid, v.event = me.ss58_address, 733, lambda *a, **k: None
v.uids, v.phones, v.joining, v.joins, v.receipts = {}, {}, {}, deque(maxlen=JOINS_PER_HOUR), Receipts(v)
v.phones_file = Path(tempfile.mkdtemp()) / "phones.json"
paid = []


async def refresh():
    pass


async def chain(call):  # no chain here: the registration succeeds at once
    return await call(None)


async def register(c, coldkey, hotkey, name):
    paid.append(hotkey)
    v.uids[hotkey] = 40 + len(paid)
    return f"{name}: registered, uid {v.uids[hotkey]}"


v.refresh, v.chain, devices.register = refresh, chain, register
v.sponsor = Namespace(get_coldkey=lambda: None)


def ask(key, body=b'{"name": "iPhone"}', to=me.ss58_address, signed=None):
    headers = bt.http_auth.sign(key, body=signed or body, method="POST", path="/api/join", receiver_ss58=to)
    return client.post("/api/join", content=body, headers=headers)


with TestClient(v.app()) as client:
    phone = Keypair.create_from_uri("//phone", crypto_type=ED25519)
    assert ask(phone).json() == {"status": "registering"}
    time.sleep(0.1)
    assert ask(phone).json() == {"status": "ready", "uid": 41} and paid == [phone.ss58_address]
    assert json.loads(v.phones_file.read_text()) == {phone.ss58_address: "iPhone"}

    # refused: another key, another body than the signed one, a message meant for another validator
    assert ask(Keypair.create_from_uri("//phone", crypto_type=SR25519)).status_code == 401
    assert ask(phone, signed=b"{}").status_code == 401
    assert ask(phone, to=phone.ss58_address).status_code == 401
    assert ask(phone, body=b"[]").status_code == 400

    # a hotkey that is on the subnet with a normal key cannot become a phone
    other = Keypair.create_from_uri("//other", crypto_type=ED25519)
    v.uids[other.ss58_address] = 3
    assert ask(other).status_code == 403 and other.ss58_address not in v.phones

    # the subnet pays for a limited number of phones each hour
    v.joins.extend([time.time()] * JOINS_PER_HOUR)
    assert ask(Keypair.create_from_uri("//late", crypto_type=ED25519)).status_code == 429 and len(paid) == 1

# on a real network, only someone at the validator's own computer commands it: not a visitor, nor one who
# comes through the tunnel, which also connects from this computer
here, tunnel = Namespace(host="127.0.0.1"), {"cf-connecting-ip": "203.0.113.9"}
assert v.operator(Namespace(client=here, headers={}))
assert not v.operator(Namespace(client=here, headers=tunnel))
assert not v.operator(Namespace(client=Namespace(host="192.168.1.9"), headers={}))
v.a.demo = True
assert v.operator(Namespace(client=here, headers=tunnel)), "a simulation is everyone's"
v.a.demo = False
client = TestClient(v.app())
for path, body in (("testing", {"on": False}), ("pause", {"on": True}), ("lines", {"lines": None}), ("curve", {}), ("lab", {})):
    assert client.post(f"/api/{path}", json=body).status_code == 403, path

# a client whose validator has moved (its tunnel gets another address each time it starts) looks it up on chain again
os.environ["BLIN_HOME"] = tempfile.mkdtemp()
from blin import client as terminal

EMPTY = {"devices": [], "lines": [], "requests": [], "stats": {"tok_s": 0}}
at, joined, served, pause = iter(("ws://gone/ws", "ws://old/ws", "ws://new/ws")), [], [], asyncio.sleep


async def find(netuid, url):
    return next(at), me.ss58_address


def join(base, *_):
    joined.append(base)
    if base == "http://gone":
        raise ConnectionError("no validator at this address any more")


async def serve(url, *_, **k):
    served.append(url)
    raise ConnectionError("nobody there") if len(served) < 2 else KeyboardInterrupt


terminal.find_validator, terminal.serve, terminal.join, terminal.download = find, serve, join, lambda *a: None
terminal.get, terminal.capabilities = lambda url: {"model": "m", "quant": "q", **EMPTY, "n_layer": 1}, lambda *a: {}
terminal.asyncio = Namespace(**{**vars(asyncio), "sleep": lambda s: pause(0)})
try:
    asyncio.run(terminal.run(Namespace(plain=True, name="Test", memory=512, cpu=True, card=None, threads=1, validator=None, port=0), terminal.View(True, "Test")))
except KeyboardInterrupt:
    pass

# a client that comes back is still listed as offline, without its points: the live view must go on
from rich.console import Console
from rich.spinner import Spinner
view = terminal.View(False, "Test")
view.me, view.console, view.spinner = "me", Console(file=open(os.devnull, "w"), width=80), Spinner("dots")
view.say("Connecting")
view.follow({**EMPTY, "n_layer": 24, "devices": [{"name": "Mac", "device": "M5", "uid": 1, "hotkey": "me", "role": "offline",
             "score": 0, "audits_ok": 3, "audits_failed": 0, "banned": False, "weight": None, "incentive": None}]})
view.console.print(view.panel())
assert view.title == "Connecting"
assert "this is a demo" in "".join(getattr(r, "plain", "") for r in view.panel().renderable.renderables), "the notice shows while it connects"
gone = {"name": "Mac", "uid": 1, "hotkey": "me", "role": "failed", "layers": None, "audits_ok": 3, "earned": 5}
view.follow({**EMPTY, "n_layer": 24, "devices": [{**gone, "wait_s": 61}]})
assert view.title == "Waiting 2 min for a place"
view.console.print(view.panel())
view.follow({**EMPTY, "n_layer": 24, "devices": [gone]})  # a validator older than the client
assert view.title == "Waiting for a new place"

# three thousand devices, thirty on a line: the client gets and shows only what concerns it, nothing of what users ask, and
# no word of others can command the terminal
K, crowd = 30, 3000
devices = [{"name": f"server {i}", "uid": i, "hotkey": f"h{i}", "role": "serve", "layers": [2 * (i % K), 2 * (i % K) + 2], "busy": 1,
            "audits_ok": 9, "earned": 100 * i, "probation": 0, "busy_share": .8, "pay_share": i / crowd ** 2} for i in range(crowd)]
lines = [[{"uid": i, "l0": devices[i]["layers"][0], "l1": devices[i]["layers"][1]} for i in range(j, j + K)] for j in range(0, crowd, K)]
asked = [{"id": i, "kind": kind, "prompt": f"{kind} \x1b[31mprompt", "status": "running", "tokens": 5, "text": "so far " * 900, "chain": chain}
         for i, (kind, chain) in enumerate((("user", range(K)), ("validation", range(K)), ("other", range(K, 2 * K)), ("later", None)))]
whole = {"n_layer": 2 * K, "devices": devices, "lines": lines, "requests": [{**r, "chain": r["chain"] and list(r["chain"])} for r in asked], "stats": {"tok_s": 1}}
part = terminal.around(whole, "h14")
assert len(json.dumps(part)) < 20_000 and part["total"] == {"devices": crowd, "lines": 100, "rank": crowd - 14}
assert "user" not in "".join(r["prompt"] for r in part["requests"]) and terminal.around(part, "h14") is part
view.me, view.holder = "h14", terminal.Counting(1, 0)
view.holder.passes.extend([(time.monotonic() - 1, 50, 4.0), (time.monotonic(), 50, 6.0)])
assert view.holder.pace()[:2] == (10, 5)
for state, size in ((whole, (100, 40)), (part, (80, 24))):
    view.follow(state)
    view.console = Console(width=size[0], height=size[1])
    with view.console.capture() as shown:
        view.console.print(view.panel())
    shown = shown.get()
    assert len(shown.splitlines()) <= size[1] and "server 14 (you)" in shown and "devices before" in shown, shown
    assert "A user's question" in shown and "user \x1b" not in shown and "\x1b[31m" not in shown and "server 29" not in shown, shown

# a client updates only when a higher version is published
latest = Path(tempfile.mkdtemp()) / "pyproject.toml"
terminal.LATEST = latest.as_uri()
assert not terminal.newer(), "no answer: this version goes on"
for version, want in (("0.0.9", False), (terminal.VERSION, False), ("0.10.0", True), ("what", False)):
    latest.write_text(f'[project]\nversion = "{version}"\n')
    assert terminal.newer() == want, version

# what this client does with the frames of the validator, several at once, on layers that return zeros
shard = terminal.Counting(1, 0)
shard.engine = Namespace(first=True, gives=vector(12, 24, 32), run=lambda jobs: [np.zeros((len(j["x"]), 32), np.float32) for j in jobs])
frames = [({"op": "forward", "seq": k, "pos": 0, "n": n, "out": "h", "dtype": "int8"}, np.zeros(n, np.int32).tobytes()) for k, n in enumerate((3, 2))]
sent = asyncio.run(answer(shard, asyncio.to_thread, frames))
assert [len(y) for y in sent] == [3 * 34, 2 * 34] and shard.tokens == 5, (sent, shard.tokens)

assert joined == ["http://gone", "http://old", "http://new"] and served == ["ws://old/ws", "ws://new/ws"], (joined, served)
print("ok")
