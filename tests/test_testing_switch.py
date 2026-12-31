"""The switch for the validator's own requests, and the memory an idle device frees: uv run python tests/test_testing_switch.py"""

import asyncio
import sys
import time
from argparse import Namespace
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin import worker
from blin.router import Router
from blin.receipts import Receipts
from blin.validator import Validator

router = Router.__new__(Router)  # no tokenizer, no network
proven = set()
router.testing, router.trusted = True, proven.__contains__
assert router.tests_on(["a", "b"])
router.testing = False
proven.add("a")
assert router.tests_on(["a", "b"]), "a new device on the line: it still has to prove itself"
proven.add("b")
assert not router.tests_on(["a", "b"])

# an idle device frees its weights, never in the middle of a request, and loads them back on the next one
holder = worker.Holder(idle=0.01)
loads = []


class Engine:
    first, last, n_embd, n_layer, l0, l1, takes, gives = True, True, 4, 24, 0, 24, (), ()

    def run(self, jobs):
        return [np.zeros(3, np.float32) for _ in jobs]

    def reset(self, seq):
        pass

    def close(self):
        pass


worker.load_shard = lambda *a, **how: (loads.append(a), (Engine(), "fake"))[1]
holder.load("m", "q", 0, 24)
frame = {"seq": 0, "pos": 0, "n": 1, "out": "k", "dtype": "float16"}, np.zeros(1, np.int32).tobytes()
holder.forward([frame])
time.sleep(0.02)
holder.rest()
assert holder.engine, "a request is in flight"
holder.reset(0, keep=True)  # the request is over: its text may go on, but not at the price of the memory
holder.rest()
assert holder.engine is None and holder.info
holder.forward([frame])
assert holder.engine and len(loads) == 2 and loads[0] == loads[1]

v = Validator.__new__(Validator)
v.router, v.a, v.event = router, Namespace(demo=True, lab=None, model="m"), lambda *a, **k: None
v.manual, v.paused, v.broken, v.replan, v.receipts = None, False, False, asyncio.Event(), Receipts(v)
client = TestClient(v.app())

# a device asks for what concerns it: the network's state is made once a second at most, however many ask
made = []
v.seen, v.seen_at, v.requests = {}, 0.0, [{"id": 1, "kind": "validation", "prompt": "p", "text": "t", "tokens": 1, "status": "done", "chain": [2]}]
v.snapshot = lambda *a: made.append(a) or {"devices": [{"uid": 2, "hotkey": "hk", "role": "serve"}], "lines": [[{"uid": 2, "l0": 0, "l1": 24}]],
                                           "requests": [], "stats": {}, "n_layer": 24, "events": ["not for a device"]}
mine = [client.get("/api/state?me=hk").json() for _ in range(5)][0]
assert len(made) == 1 and mine["total"] == {"devices": 1, "lines": 1, "rank": 1} and mine["requests"][0]["prompt"] == "p" and "events" not in mine
assert client.get("/api/state?me=nobody").json()["devices"] == [] and "events" in client.get("/api/state").json()

# lines composed by hand: refused when a device is unknown or on two lines, dropped when tests come back on
router.workers = []
assert client.post("/api/lines", json={"lines": [[1], [1]]}).status_code == 409 and v.manual is None
v.manual = [["a"]]
assert client.post("/api/testing", json={"on": True}).status_code == 200 and v.manual is None

# stopped: questions are refused
assert client.post("/api/pause", json={"on": True}).json() == {"on": True}
assert client.post("/api/generate", json={"prompt": "hi"}).status_code == 409
for question, why in (('{"prompt": "hi"}', "stopped"), ("{}", "not valid")):  # the same over a WebSocket
    with client.websocket_connect("/api/generate") as ws:
        ws.send_text(question)
        said = ws.receive_text()
        assert said.startswith("error\n") and why in said, said
router.testing = False
assert client.post("/api/testing", json={"on": True}).json() == {"on": True} and router.testing
v.a.demo = False
assert client.post("/api/testing", json={"on": False}).status_code == 403 and router.testing
print("ok")
