"""Several validators, one network, and nobody at its head: four validators and three machines, each in its own process, with nothing fake but the chain.
    faults   they agree on the lines, share the places of each, and answer users. Then they are killed one after the other, the largest first
    pay      they agree on what each machine is owed and on the payday of each epoch. One of them says that its friend did everything
    models   a second model sleeps until enough machines are there: the council wakes it up, sends it some, and it answers at the same address

Needs the small model on disk. Two minutes each: uv run python tests/test_together.py [faults|pay|models]"""

import asyncio
import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from argparse import Namespace
from pathlib import Path

os.environ["HF_HUB_OFFLINE"], os.environ["BLIN_NETUID"] = "1", "2"
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import bittensor as bt
from bittensor.sp_core import Keypair

from blin import paydays

TURN = paydays.TURN = 4  # epochs, or this would last too long
from blin import assembly, common, council, miner, seats, validator, weights
from blin.paydays import Paydays

STAKES = {"ada": 300, "bob": 250, "cat": 250, "dan": 200}
MINERS = ["m1", "m2", "m3"]
MORE = ["n1", "n2", "n3"]  # those that wake up a second model
KEYS = {n: Keypair.create_from_uri(f"//{n}", crypto_type=1) for n in [*STAKES, *MINERS, *MORE]}
UIDS = {k.ss58_address: i for i, k in enumerate(KEYS.values())}
AWAY_S = 15
LIE = 10**12  # the work that a validator says its friend did: far more than all of them can do here
EPOCH_S = 8  # of the fake chain. The council needs a few seconds to write down what the last one paid


def fake_chain(ports: dict[str, int]):
    """What every process reads on chain: the same thing."""
    async def members(client, netuid):
        return {KEYS[n].ss58_address: (f"http://127.0.0.1:{ports[n]}", s) for n, s in STAKES.items()}

    async def block_hash(client, block):
        return hashlib.sha256(f"block {block}".encode()).hexdigest()

    class Nothing:
        def __init__(self, *_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass
    common.members, common.block_hash, bt.Subtensor = members, block_hash, Nothing
    common.wallet = lambda name, hotkey: Namespace(hotkey=KEYS[hotkey], coldkey=None, coldkeypub=None)
    assembly.AWAY_S, seats.AWAY_S, miner.MEMBERS_S, assembly.TRADE_S = AWAY_S, AWAY_S - 3, 5, 0.5
    council.PERIOD_S = 60
    # the only other model of this test: the same file under another name. The real ones are read by scripts/catalogue.py
    weights.MODELS = {k: v for k, v in weights.MODELS.items() if "mib" not in v}
    weights.MODELS["other"] = {**weights.MODELS["qwen3.5-0.8b"], "gguf": ("ggml-org/Qwen3.5-0.8B-GGUF", "Qwen3.5-0.8B-Q8_0.gguf"), "mib": (900, 300)}
    validator.MODELS = weights.MODELS


async def one_validator(name: str, ports: dict[str, int], out: Path, liar: bool = False):
    fake_chain(ports)
    v = validator.Validator(Namespace(
        model="qwen3.5-0.8b", quant="Q8_0", port=ports[name], main=None, wallet="", hotkey=name, slots=8, wire="float16", without="", demo=False, tests="on", sponsor=None,
        audit_threads=1, audit_rate=0.3, ban=600, epoch=1e9, public_url=None, external_ip="127.0.0.1", external_port=None, host="127.0.0.1", lab=None))
    v.scores_file, v.scores, v.paydays = None, {}, Paydays()

    class Chain:
        class hyperparameters:
            async def weights_rate_limit(netuid):
                return 0

        async def execute(op, wallet):
            with open(out / f"weights-{name}", "a") as f:
                f.write(json.dumps({"epoch": v.epoch_no, "weights": dict(zip(op.uids, op.weights))}) + "\n")
            return Namespace(success=True)

    async def refresh():
        v.uids, v.my_uid, v.block, v.validators = UIDS, UIDS[v.hotkey], int(time.time() // 2), {KEYS[n].ss58_address for n in STAKES}
        v.epoch_no = int(time.time() // EPOCH_S)
        v.new_turn()

    async def faster():  # the epochs of the real chain last an hour
        while True:
            await asyncio.sleep(EPOCH_S - time.time() % EPOCH_S + 6)
            await refresh()
            await v.epoch()
            if liar and v.council and "bribed" not in v.__dict__:
                v.bribed, honest = True, v.council.pay
                v.council.pay = lambda: (p := honest()) and {**p, "work": {KEYS["m1"].ss58_address: LIE}}

    async def chain(call):
        return await call(Chain)

    async def nothing():
        pass
    v.refresh, v.chain, v.serve_endpoint = refresh, chain, nothing
    asyncio.create_task(faster())
    await v.run()


async def one_miner(name: str, ports: dict[str, int], memory: float = 1100.0):
    fake_chain(ports)
    await miner.run(Namespace(wallet="", hotkey=name, key=False, validator=None, threads=2, like=None, slow=1.0, cheat=None, label=name, mem_mib=memory, cpu=False, card=None,
                              port=0))


class World:
    def __init__(self):
        self.out = Path(tempfile.mkdtemp())
        self.ports, held = {}, []
        for n in STAKES:
            held.append(s := socket.socket())
            s.bind(("127.0.0.1", 0))
            self.ports[n] = s.getsockname()[1]
        for s in held:
            s.close()
        self.all: dict[str, subprocess.Popen] = {}

    def start(self, kind: str, name: str):
        self.all[name] = subprocess.Popen([sys.executable, __file__, kind, name, json.dumps(self.ports), str(self.out)], stdout=open(self.out / f"{name}.log", "a"),
                                          stderr=subprocess.STDOUT, env=os.environ | {"PYTHONUNBUFFERED": "1"})

    def kill(self, name: str):
        """As when somebody pulls the plug."""
        self.all.pop(name).send_signal(signal.SIGKILL)

    def get(self, name: str, path: str, body: dict | None = None, timeout: float = 60):
        r = urllib.request.Request(f"http://127.0.0.1:{self.ports[name]}{path}", body and json.dumps(body).encode(), {"Content-Type": "application/json"})
        return json.load(urllib.request.urlopen(r, timeout=timeout))

    def plan(self, name: str) -> dict | None:
        try:
            return self.get(name, "/api/council", timeout=5)
        except OSError:
            return None

    def agreed(self, names, machines: int) -> dict | None:
        """The decision in force, if these validators have the same, about so many machines, and each has places that work on every line."""
        done = [self.plan(n) for n in names]
        if not all(done) or len({json.dumps(d["head"], sort_keys=True) for d in done}) > 1 or len(done[0]["body"]["machines"]) != machines:
            return None
        lines = done[0]["body"]["lines"]
        for n in names:
            state = self.get(n, "/api/state")
            if len(state["lines"]) != sum(KEYS[n].ss58_address in line["seats"] for line in lines) or not state["lines"]:
                return None
        return done[0]

    def until(self, what: str, check, timeout: float):
        t0 = time.time()
        while not (got := check()):
            if time.time() - t0 > timeout:
                for f in sorted(self.out.glob("*.log")):
                    said = f.read_text().splitlines()
                    print(f"---- {f.name}\n" + "\n".join([x for x in said if "audit passed" not in x][-25:]))
                    print("audits passed: " + (", ".join(" ".join(x.split()[i] for i in (0, 3)) for x in said if "audit passed" in x) or "none"))
                raise AssertionError(f"{what}: nothing after {timeout:.0f} s")
            time.sleep(0.3)
        return got, time.time() - t0

    def ask(self, name: str, words: int = 12, model: str = "qwen3.5-0.8b") -> str:
        there = "/m/other" * (model == "other" and self.get(name, "/v1/models")["data"][1]["status"] == "awake")
        r = self.get(name, there + "/v1/chat/completions", {"model": model, "messages": [{"role": "user", "content": "Count from one to one hundred in words."}], "max_tokens": words, "temperature": 0})
        return r["choices"][0]["message"]["content"]


def pay(w: World, names: list[str]):
    for n in names:
        w.start("liar" if n == "dan" else "validator", n)
    for m in MINERS:
        w.start("miner", m)

    def owed():
        done = w.plan("ada")
        p = done and done["body"]["pay"]
        return p and len(p["due"]) == len(MINERS) and p["paid"] and p
    p, took = w.until("the council says what each machine is owed", owed, 110 + 2 * TURN * EPOCH_S)  # a machine that no audit saw in a turn is paid in the next: on a slow computer, wait for it
    due = {m: p["due"][KEYS[m].ss58_address] for m in MINERS}
    print(f"ok    after a whole turn, {took:.0f} s here, the council says what each machine is owed: {due}", flush=True)
    assert max(due.values()) < LIE / 1000, "the liar was believed"

    def written(n):
        f = w.out / f"weights-{n}"
        return {d["epoch"]: d["weights"] for d in map(json.loads, f.read_text().splitlines()) if d["epoch"] // TURN == p["turn"]} if f.exists() else {}
    last = p["turn"] * TURN + TURN - 1
    w.until("the turn is paid", lambda: all(last in written(n) for n in ("ada", "bob", "cat")), 60)
    all_ = [written(n) for n in ("ada", "bob", "cat")]
    known = set.intersection(*map(set, all_)) - {p["turn"] * TURN}  # at the first epoch, the council has just learnt the turn
    for e in sorted(known):
        shares = [[d[e].get(str(UIDS[KEYS[m].ss58_address]), 0.0) / sum(d[e].values()) for m in MINERS] for d in all_]
        assert max(abs(x - y) for one in shares for x, y in zip(one, shares[0])) < 1e-6, (e, shares)
        print(f"      epoch {e % TURN + 1} of {TURN}, the weights of all three: " + ", ".join(f"{m} {x:4.0%}" for m, x in zip(MINERS, shares[0])), flush=True)
    each = [tuple(round(d / sum(all_[0][e].values()), 2) for d in all_[0][e].values()) for e in sorted(known)]
    assert len(known) == TURN - 1 and len(set(each)) > 1, each
    print("ok    the three honest validators write the same weights at each epoch, which change with the payday; the friend of the liar gets nothing more", flush=True)
    assert w.plan("ada")["body"]["pay"]["keys"]


def faults(w: World, names: list[str]):
    for n in names:
        w.start("validator", n)
    for m in MINERS:
        w.start("miner", m)
    done, took = w.until("four validators agree", lambda: w.agreed(names, 3), 120)
    lines = done["body"]["lines"]
    assert len(done["votes"]) >= 3 and all(set(line["seats"]) == {KEYS[n].ss58_address for n in names} for line in lines), done
    print(f"ok    four validators agree {took:.0f} s after the start: {len(lines)} line(s), with places for each of them", flush=True)
    said = {n: w.until(f"{n} answers", lambda: attempt(lambda: w.ask(n)), 90)[0] for n in names}
    assert len(set(said.values())) == 1, said
    print(f"ok    a question to any of them gets the same answer from the same machines: {said['ada'][:50]!r}", flush=True)

    # the largest one is killed while another one writes an answer
    import threading
    got = {}
    t = threading.Thread(target=lambda: got.update(text=w.ask("bob", 150)))
    t.start()
    time.sleep(1.0)
    w.kill("ada")
    t.join()
    before = w.plan("bob")["head"]["height"]
    failed = [r for r in w.get("bob", "/api/state")["requests"] if r.get("failovers")]
    assert got.get("text") and got["text"].startswith(said["bob"][:20]) and not failed, (got, failed)
    print("ok    the validator with the most stake is killed: the answer that another one was writing goes on, on the same machines", flush=True)
    w.kill("m1")
    _, took = w.until("the others make the lines again", lambda: w.agreed(["bob", "cat", "dan"], 2), 90)
    assert w.plan("bob")["head"]["height"] > before and w.ask("cat")
    print(f"ok    then a machine is killed: the three others agree on new lines {took:.1f} s later, and answer", flush=True)

    # more than a third of the stake is gone: nothing moves, nothing stops; then the silent ones no longer count
    w.kill("dan")
    assert w.ask("bob") and w.ask("cat")
    w.start("miner", "m1")
    _, took = w.until("half of the stake is enough once the others have been silent for long", lambda: w.agreed(["bob", "cat"], 3), 150)
    assert w.ask("bob") and w.ask("cat")
    print(f"ok    half of the stake is gone: the lines go on; the two that are left decide again once the others have been silent for long ({took:.0f} s here)", flush=True)
    w.start("validator", "ada")
    _, took = w.until("the largest one is back", lambda: w.agreed(["ada", "bob", "cat"], 3), 120)
    w.until("it answers", lambda: attempt(lambda: w.ask("ada")), 60)
    print(f"ok    the largest one is back: it has its places again {took:.0f} s later", flush=True)


def models(w: World, names: list[str]):
    names = names[1:]  # one less: this makes six machines
    for n in names:
        w.start("validator", n)
    for m in MINERS[:2]:
        w.start("large", m)
    w.until("three validators agree", lambda: w.agreed(names, 2), 90)
    have = lambda n: {m["id"]: m["status"] for m in w.get(n, "/v1/models")["data"]}
    assert have("bob") == {"qwen3.5-0.8b": "awake", "other": "asleep"}
    try:
        w.ask("bob", model="other")
        raise AssertionError("a model that nobody holds answered")
    except urllib.error.HTTPError as e:
        assert e.code == 503 and "wakes up by itself" in e.read().decode()
    print("ok    two machines: one model works, the other one is offered, and says what it waits for", flush=True)
    for m in MORE:
        w.start("small", m)
    _, took = w.until("the second model wakes up everywhere", lambda: all(have(n)["other"] == "awake" for n in names), 80)
    said = {n: w.until(f"{n} answers", lambda: attempt(lambda: w.ask(n, model="other")), 90)[0] for n in names}
    assert len(set(said.values())) == 1, said
    w.until("the first model still answers", lambda: attempt(lambda: w.ask("cat")), 90)  # its machines have just been placed again
    print(f"ok    three more: the council wakes it up {took:.0f} s later, and sends them there; asked at any address, it gives the same answer: {said['bob'][:40]!r}", flush=True)
    lines = [json.dumps(w.get(n, "/m/other/api/council")["body"]["lines"]) for n in names]
    assert len(set(lines)) == 1 and {id.split("/")[0] for line in json.loads(lines[0]) for id, *_ in line["parts"]} <= {KEYS[m].ss58_address for m in [*MORE, *MINERS]}, lines


def play(scene):
    w = World()
    try:
        scene(w, list(STAKES))
    finally:
        for p in w.all.values():
            p.kill()
        if sys.exc_info()[0]:
            print(f"logs: {w.out}")


def attempt(f):
    try:
        return f()
    except OSError:
        return None


if __name__ == "__main__":
    if len(sys.argv) > 2:
        kind, name, ports, out = sys.argv[1:]
        asyncio.run(one_miner(name, json.loads(ports), {"large": 3000.0, "small": 500.0}.get(kind, 1100.0)) if kind in ("miner", "large", "small") else one_validator(name, json.loads(ports), Path(out), kind == "liar"))
    else:
        for scene in (faults, pay, models):
            if sys.argv[1:] in ([], [scene.__name__]):
                t0 = time.time()
                play(scene)
                print(f"{time.time() - t0:.0f} s", flush=True)
