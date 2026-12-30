"""One network, several models: where the machines go, that work is paid once, and then the whole of it, with nothing fake but the
chain. A main validator and a relay run two models (the same small one, in 8 and in 4 bits), five miners arrive at the main one and
are shared out, both models answer, one set of weights pays everybody, a ban holds everywhere, and when the relay stops its machines come
back. Needs both files on disk: uv run python tests/test_relays.py [rules]   (rules: without the network)"""

import asyncio
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from argparse import Namespace
from pathlib import Path

os.environ["HF_HUB_OFFLINE"], os.environ["BLIN_NETUID"] = "1", "2"
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import bittensor as bt
import uvicorn
from bittensor.wallet import Keypair

from blin import common, miner, relays, worker
from blin.engines import model_profile
from blin.planner import CTX_PER_SEQ
from blin.relays import ROOM, Relays, Report, place, price
from blin.validator import SR25519, Score, Validator
from blin.weights import gguf_path
from giants import giants

BIG, SMALL = "qwen3.5-0.8b", "ggml-org/Qwen3.5-0.8B-GGUF@{}/Qwen3.5-0.8B-Q4_0.gguf"


def rules():
    net = lambda lines=0, mib=0, busy=0.0, need=1000, least=50: {"lines": lines, "mib": mib, "busy": busy, "need_mib": need, "least_mib": least}
    # first a line for each model, in their order
    seen, nets = [], [net(), net(need=500), net(need=4000, least=300)]
    for _ in range(40):
        seen.append(i := place(200, nets))
        nets[i]["mib"] += 200
    assert seen[:11] == [0] * 7 + [1] * 4 and 2 not in seen, seen  # too small for the third one
    assert place(400, nets) == 2 and place(20, nets) is None
    # then where people wait, or where there are the fewest copies
    assert place(400, [net(3, 3000, 0.9), net(3, 3000, 0.2), net(9, 9000, 0.2)]) == 0
    assert place(400, [net(3, 3000, 0.2), net(2, 2000, 0.2), net(9, 9000, 0.2)]) == 1
    # a machine that works leaves for a clear reason only
    assert place(400, [net(3, 3000, 0.2), net(1, 1000, 0.4)], now=0) == 0
    assert place(400, [net(3, 3000, 0.2), net(1, 1000, 0.6)], now=0) == 1
    assert place(400, [net(3, 3000, 0.2), net()], now=0) == 1
    print("ok    machines go where a model lacks a line, then where people wait")

    big, small = (model_profile(BIG, q, CTX_PER_SEQ * 4, 4) for q in ("Q8_0", "Q4_0"))
    scores, bans = {}, []

    class Fake:
        council = None
        a, url, prof = Namespace(model="a", demo=False), "main", big
        known = staticmethod(lambda hk: scores.setdefault(hk, type("Known", (Score,), {"banned": False})()))
        event, ban, bans, phones = staticmethod(lambda *a: None), staticmethod(lambda *a: bans.append(a)), staticmethod(dict), {}
        standing = staticmethod(lambda: {"url": "main", **net(1, 1000)})

    class Far(Fake):
        prof, spare, router = small, staticmethod(dict), Namespace(workers=[Namespace(hotkey="x")])
        standing = staticmethod(lambda: {"url": "far", "model": "b", "name": "B", "machines": 1, "tok_s": 0, **net(1, 500)})

    main, far = Relays(Fake), Report(Far, "http://nowhere")
    far.add("x", 100.0)
    first = far.next()
    far.add("x", 50.0)  # while the answer is on its way
    for _ in range(3):  # the answer is lost: it says the same thing again
        assert far.next()["work"] == first["work"]
        main.report(far.next())
    main.report(far.next() | {"no": 0})  # an older one, heard and sent again
    share = price(Far.prof) / price(Fake.prof)
    assert abs(scores["x"].work - 100 * share) < 1e-6 and 0.2 < share < 0.8, (scores, share)
    far.waits = None
    main.report(far.next())
    assert abs(scores["x"].work - 150 * share) < 1e-6
    scores["x"].banned = True
    far.waits = None
    far.add("x", 10.0)
    main.report(far.next() | {"bans": {"x": (9e9, 1)}})
    assert abs(scores["x"].work - 150 * share) < 1e-6 and bans == [("x", 9e9, 1)]
    assert main.menu() == {"b": "far"} and main.home("y", 400) == "far"
    main.of["far"]["t"] -= 1e3
    assert main.menu() == {} and main.home("z", 400) is None
    # one that serves leaves, then not again for an hour; one that has no work goes when it is needed
    main.of["far"] |= {"t": time.time(), "busy": 0.9}
    assert main.moves({"m": (400, True)}, "main") == {"m": "far"} and main.moves({"m": (400, True)}, "main") == {}
    assert main.moves({"m": (400, False)}, "main") == {"m": "far"}
    print("ok    a report that comes twice pays once, a lost relay gets nobody, a banned machine earns nothing")


def fair():
    """What a machine earns on each giant, in the simulation of the Earth."""
    world, every = json.loads((ROOT / "docs/perf/world.json").read_text()), giants()
    pay = {r["model"]: r["passes_s"] / r["devices"] * (every[r["model"]]["n_layer"] + every[r["model"]]["head_units"]) * price(every[r["model"]])
           for r in (world if isinstance(world, list) else world["world"]) if r["devices"] == 10_000}
    kimi, others = pay.pop("kimi-k3.1-pro"), list(pay.values())
    assert len(others) == 3 and max(others) / min(others) < 1.025 and round(1 - kimi / pay["deepseek-v4-pro"], 2) == 0.26, (kimi, pay)
    print("ok    a machine earns about the same on every giant, 26 % less on Kimi")


def port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def post(url: str, body: dict) -> tuple[int, dict, dict]:
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, dict(r.headers), json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), {}


SAID = []  # by both validators


async def until(what: str, check, timeout: float = 90):
    t0 = time.time()
    while not (value := check()):
        assert time.time() - t0 < timeout, "\n".join([f"{what}: nothing after {timeout:.0f} s", *[x for x in SAID if "audit passed" not in x][-60:]])
        await asyncio.sleep(0.2)
    return value


def alone(key: Keypair, url: str):
    """The council of a single validator: it has all the stake."""
    async def members(client, netuid):
        return {key.ss58_address: (url, 100)}

    async def block_hash(client, block):
        return f"{block:064x}"
    common.members, common.block_hash = members, block_hash


def stage(names: str):
    """Keys for a validator and these miners, and what makes a validator, with nothing fake but the chain."""
    keys = {name: Keypair.create_from_uri(f"//{name}", crypto_type=SR25519) for name in ("validator", *names)}
    uids = {k.ss58_address: i for i, k in enumerate(keys.values())}
    common.wallet = miner.common.wallet = lambda name, hotkey: Namespace(hotkey=keys[hotkey], coldkey=None, coldkeypub=None)
    miner.print = worker.print = lambda *a, **k: SAID.append(" ".join(map(str, a)))
    relays.REPORT_S, relays.LOST_S = 0.5, 3.0
    written, servers = [], {}

    class Server(uvicorn.Server):
        def __init__(self, config):
            super().__init__(config)
            servers[config.port] = self
    uvicorn.Server = Server

    class Chain:
        class hyperparameters:
            async def weights_rate_limit(netuid):
                return 0

        async def execute(op, wallet):
            written.append(dict(zip(op.uids, op.weights)))
            return Namespace(success=True)

    def validator(model: str, quant: str, at: int, main: str | None) -> Validator:
        v = Validator(Namespace(model=model, quant=quant, port=at, main=main, wallet="", hotkey="validator", slots=4, wire="float16", without="", demo=False, tests="on",
                                sponsor=None, audit_threads=2, audit_rate=0.3, ban=600, epoch=1, public_url=None, external_ip="127.0.0.1", external_port=None, host="127.0.0.1",
                                lab=None))
        v.scores_file, v.scores, v.block = None, {}, 0

        async def refresh():
            v.uids, v.my_uid, v.block = uids, 0, v.block + 1

        async def chain(call):
            return await call(Chain)

        async def nothing():
            pass
        v.refresh, v.chain, v.serve_endpoint, v.event = refresh, chain, nothing, lambda text, *a, **k: SAID.append(f"{quant} {text}")
        return v
    return keys, uids, written, servers, validator


async def network():
    keys, uids, written, servers, validator = stage("abcde")
    at, there = port(), port()
    small = SMALL.format(Path(gguf_path(BIG, "Q4_0")).parts[-2])
    main = validator(BIG, "Q8_0", at, None)
    far = validator(small, "Q4_0", there, f"http://127.0.0.1:{at}")
    asyncio.create_task(main.run())
    running = asyncio.create_task(far.run())
    await until("the relay reports", lambda: main.relays.live(), 10)

    async def find(netuid, url):
        return f"ws://127.0.0.1:{at}/ws", keys["validator"].ss58_address
    miner.find_validator = find
    alone(keys["validator"], f"http://127.0.0.1:{at}")
    for name in "abcde":
        asyncio.create_task(miner.run(Namespace(wallet="", hotkey=name, key=False, validator="this one", threads=2, like=None, slow=1.0, cheat=None, label=name, mem_mib=900.0,
                                                cpu=False, card=None, port=0)))
        await asyncio.sleep(0.3)
    names = lambda v: sorted(w.name for w in v.router.workers)
    proven = lambda v: v.router.chains() and all(map(v.router.trusted, v.router.chains()[0]))
    await until("both models have a proven line", lambda: proven(main) and proven(far), 150)
    need = main.standing()["need_mib"]
    first = next(i for i in range(1, 6) if 900 * i >= ROOM * need)
    assert names(main) == [*"abcde"[:first]] and names(far) == [*"abcde"[first:]], (names(main), names(far))
    print(f"ok    five machines arrive at one address: {', '.join(names(main))} run a model there, {', '.join(names(far))} another one on its relay")

    base, ask = f"http://127.0.0.1:{at}", {"messages": [{"role": "user", "content": "Name three colours."}], "max_tokens": 16}
    models = await asyncio.to_thread(lambda: json.load(urllib.request.urlopen(f"{base}/v1/models")))
    assert [m["id"] for m in models["data"] if m["status"] == "awake"] == [BIG, small]
    status, _, said = await asyncio.to_thread(post, f"{base}/v1/chat/completions", {"model": BIG, **ask})
    assert status == 200 and said["choices"][0]["message"]["content"]
    status, headers, _ = await asyncio.to_thread(post, f"{base}/v1/chat/completions", {"model": small, **ask})
    to = {k.lower(): v for k, v in headers.items()}["location"]
    assert status == 307 and to == f"http://127.0.0.1:{there}/v1/chat/completions", (status, to)
    status, _, said = await asyncio.to_thread(post, to, {"model": small, **ask})
    assert status == 200 and said["choices"][0]["message"]["content"]
    assert (await asyncio.to_thread(post, f"{base}/v1/chat/completions", {"model": "none", **ask}))[0] == 404
    body = json.dumps(far.reports.next() | {"no": 10**6, "work": {keys["e"].ss58_address: 1e9}}).encode()
    for signer, code in ((None, 401), (keys["e"], 403)):  # a machine that would write itself work
        h = bt.http_auth.sign(signer, body=body, method="POST", path="/api/relay", receiver_ss58=main.hotkey) if signer else {}
        try:
            await asyncio.to_thread(urllib.request.urlopen, urllib.request.Request(f"{base}/api/relay", body, dict(h)))
        except urllib.error.HTTPError as e:
            assert e.code == code, e.code
        else:
            raise AssertionError("a false report was believed")
    told = await asyncio.to_thread(miner.ask_key, f"ws://127.0.0.1:{at}/ws", keys["e"], keys["validator"].ss58_address)
    assert f"{there}" in told and "blin-" in told, told
    print("ok    the main address lists both models and sends each question, and each miner's key, to the right relay")

    paid = await until("weights for all", lambda: written and len(written[-1]) == 5 and written[-1], 60)
    print(f"ok    one set of weights pays everybody: {', '.join(f'{n} {paid[uids[keys[n].ss58_address]] / sum(paid.values()):.0%}' for n in 'abcde')}")

    e, a = keys["e"].ss58_address, keys["a"].ss58_address
    far.ban(e, time.time() + 600, 1)
    main.ban(a, time.time() + 600, 1)
    await until("bans are shared", lambda: main.known(e).banned and far.known(a).banned, 10)
    assert e in main.bans() and main.known(e).score == 0.0
    await until("no pay for them", lambda: not {uids[e], uids[a]} & set(written[-1]), 40)
    print("ok    a machine caught on one relay is out everywhere, and is paid by nobody")

    for t in asyncio.all_tasks():  # the relay's computer stops
        if t is not running and (frame := t.get_coro().cr_frame) and frame.f_locals.get("self") in (far, far.reports):
            t.cancel()
    servers[there].should_exit = True
    await until("its machines come back", lambda: names(main) == [*"abcde"], 60)
    print("ok    when a relay stops, its machines come back to the main validator")


if __name__ == "__main__":
    rules()
    fair()
    if sys.argv[1:] != ["rules"]:
        t0 = time.time()
        try:
            asyncio.run(network())
        finally:
            print(f"{time.time() - t0:.0f} s", flush=True)
        os._exit(0)
