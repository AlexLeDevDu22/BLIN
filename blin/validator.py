"""BLIN validator (stage 2): runs the network and pays the miners.

Miners dial in over a WebSocket and prove their hotkey; the validator proves its own back. Then it
  1. measures each new device on the real model and splits the model across the devices
     (blin/planner.py): each miner is told which layers to load;
  2. routes user requests and its own validation requests through chains of miners;
  3. audits miners at random by replaying their work on its own copy of the layers (blin/audit.py);
  4. pays each miner for the work it did, in layers x generated tokens, and writes the weights on
     chain; a miner caught cheating loses its score and is banned for a while;
  5. serves a live dashboard of all this at http://HOST:PORT.

    uv run python -m blin.validator
"""

import argparse
import asyncio
import itertools
import json
import random
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import bittensor as bt
import numpy as np
import uvicorn
from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse, StreamingResponse

from blin import common
from blin.audit import Auditor
from blin.engines import MODELS, gguf_path, model_profile
from blin.planner import OVERHEAD_MIB, Device, chain_ms, plan
from blin.router import GenerateRequest, LocalWorker, Router, Worker
from blin.wire import pack, to_bytes, unpack

ALPHA = 0.3  # weight of the last epoch in a miner's score: one lucky epoch must not swing weights
PROBATION = 3  # audits a device must pass in a row before it serves users
STATIC = Path(__file__).parent / "static"
# validation traffic: random task and topic, sampled with a fresh seed, so that miners can neither
# precompute it nor tell it apart from user requests
TASKS = ["Explain {} in two sentences.", "Écris un court poème sur {}.", "Give three facts about {}.",
         "Résume en une phrase ce qu'est {}.", "¿Qué es {}? Responde en una frase.", "Write a haiku about {}.",
         "Why does {} matter? Answer briefly.", "Raconte une anecdote sur {}."]
TOPICS = ["the sky", "a Raspberry Pi", "volcanoes", "la photosynthèse", "black holes", "the Roman Empire", "bees",
          "les réseaux pair-à-pair", "the ocean", "prime numbers", "jazz", "le chocolat", "mountains", "rain",
          "the Moon", "coffee", "a lighthouse", "les trains", "autumn", "old laptops"]


@dataclass
class Score:
    """What the validator knows about a miner's hotkey, kept across reconnections."""
    uid: int | None = None
    name: str = ""
    device: str = ""
    work: float = 0.0  # layers x tokens served since the last epoch
    score: float = 0.0  # moving average of work per second
    audits_ok: int = 0
    audits_failed: int = 0
    streak: int = 0  # audits passed since joining or since the last failure
    banned_until: float = 0.0

    @property
    def banned(self) -> bool:
        return time.time() < self.banned_until


class ApiRequest(GenerateRequest):
    compare: bool = False  # also run the validator's copy of the whole model, to compare
    line: list[int] | None = None  # miner uids of the line to ride, as on the map (default: the fastest free)


def sse(kind: str, data) -> str:
    return f"event: {kind}\ndata: {json.dumps(data)}\n\n"


class Validator:
    def __init__(self, a):
        self.a = a
        self.wallet = common.wallet(a.wallet, a.hotkey)
        self.hotkey = self.wallet.hotkey.ss58_address
        self.netuid = common.netuid()
        self.router = Router(a.model, a.wire)
        self.router.on_hop = self.paid
        self.router.on_failure = self.failed
        self.router.trusted = lambda w: self.score(w).streak >= PROBATION
        self.prof = model_profile(a.model, a.quant)
        self.auditor = Auditor(gguf_path(a.model, a.quant), threads=a.audit_threads)
        self.pending_audits = 0
        self.audit_pool = ThreadPoolExecutor(max_workers=1)
        self.ref_lock = asyncio.Lock()  # audits and whole-model comparisons share the reference shards
        self.scores: dict[str, Score] = {}
        self.uids: dict[str, int] = {}
        self.incentive: dict[int, float] = {}
        self.onchain: dict[int, float] = {}
        self.block = self.my_uid = None
        self.weights_block = None
        self.events = deque(maxlen=80)
        self.requests = deque(maxlen=30)
        self.tok_times = deque(maxlen=20000)
        self.totals = {"requests": 0, "tokens": 0, "audits": 0}
        self.subs: set[asyncio.Queue] = set()
        self.replan = asyncio.Event()
        self.probe_lock = asyncio.Lock()
        self.started = self.last_epoch = time.time()
        self.ids = itertools.count(1)

    # ---- live updates -------------------------------------------------------------------------

    def publish(self, kind: str, data):
        for q in list(self.subs):
            try:
                q.put_nowait((kind, data))
            except asyncio.QueueFull:
                pass

    def event(self, text: str, kind: str = "info", **data):
        e = {"t": time.time(), "kind": kind, "text": text, **data}
        self.events.append(e)
        self.publish("event", e)
        print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True)

    # ---- chain ---------------------------------------------------------------------------------

    async def chain(self, fn):
        async with bt.Subtensor(common.NETWORK) as client:
            return await fn(client)

    async def refresh(self):
        async def read(c):
            return await c.subnets.metagraph(netuid=self.netuid), await c.weights.weights(self.netuid)
        mg, rows = await self.chain(read)
        self.block = mg.block
        self.uids = {n.hotkey: n.uid for n in mg}
        self.incentive = {n.uid: round(n.incentive, 4) for n in mg}
        self.my_uid = self.uids.get(self.hotkey)
        self.onchain = {int(k): round(v, 4) for k, v in rows.get(self.my_uid, {}).items()}
        for hk, s in self.scores.items():
            s.uid = self.uids.get(hk)
        for w in self.router.workers:
            w.uid = self.uids.get(w.hotkey)

    async def serve_endpoint(self):
        ip = self.a.external_ip or common.local_ip()
        port = self.a.external_port or self.a.port
        r = await self.chain(lambda c: c.execute(bt.ServeAxon(netuid=self.netuid, ip=ip, port=port), self.wallet))
        self.event(f"endpoint {ip}:{port} published on chain" if r.success
                   else f"endpoint not republished ({r.error.code}): the chain keeps the previous one")

    async def chain_loop(self):
        rate = await self.chain(lambda c: c.hyperparameters.weights_rate_limit(self.netuid))
        while True:
            try:
                await self.refresh()
                due = self.weights_block is None or self.block - self.weights_block > rate  # chain rate limit
                if due and time.time() - self.last_epoch >= self.a.epoch:
                    await self.epoch()
            except Exception as e:  # the chain may be briefly unreachable: keep serving
                self.event(f"chain unreachable: {type(e).__name__} {e}", "warn")
            await asyncio.sleep(12)  # one testnet block; public RPC nodes allow about 1 request/s

    async def epoch(self):
        """Turns the work of the epoch into scores, then into weights on chain."""
        now = time.time()
        dt, self.last_epoch = now - self.last_epoch, now
        for s in self.scores.values():
            s.score = 0.0 if s.banned else ALPHA * (s.work / dt) + (1 - ALPHA) * s.score
            s.work = 0.0
        weights = {s.uid: s.score for s in self.scores.values()
                   if s.uid is not None and s.uid != self.my_uid and s.score > 1e-3}
        if not weights:
            return
        try:
            r = await self.chain(lambda c: c.execute(
                bt.SetWeights(netuid=self.netuid, uids=list(weights), weights=list(weights.values()),
                              version_key=common.SPEC_VERSION), self.wallet))
            if r.success:
                self.weights_block = self.block
                self.event(f"weights written on chain for {len(weights)} miners", "weights")
            else:
                self.event(f"weights not written: {r.error.code}", "warn")
        except bt.ChainError as e:  # retried at the next epoch
            self.event(f"weights not written: {e}", "warn")

    # ---- miners --------------------------------------------------------------------------------

    def score(self, w: Worker) -> Score:
        return self.scores.setdefault(w.hotkey, Score())

    async def admit(self, ws: WebSocket) -> tuple[str | None, str]:
        try:
            caller = bt.http_auth.verify(ws.headers, b"", method="GET", path="/ws",
                                         self_hotkey_ss58=self.hotkey, expected_crypto_type=1)
        except bt.http_auth.AuthError as e:
            return None, f"authentication failed: {e}"
        hk = caller.hotkey_ss58
        if hk not in self.uids:
            await self.refresh()  # it may have registered a moment ago
        if hk not in self.uids:
            return None, "this hotkey is not registered on the subnet"
        if any(w.hotkey == hk for w in self.router.workers):
            return None, "this hotkey is already connected"
        return hk, ""

    async def miner_socket(self, ws: WebSocket):
        hk, why = await self.admit(ws)
        await ws.accept()
        if hk is None:  # accepted first, so that the miner can read why it is refused
            await ws.close(code=4003, reason=why)
            return
        hello, _ = unpack(await ws.receive_bytes())
        w = Worker(ws, {**hello, "shard": None})  # whatever it holds, it is measured and assigned again
        w.hotkey, w.uid = hk, self.uids[hk]
        s = self.score(w)
        s.uid, s.name, s.device = w.uid, w.name, hello.get("device", "")
        if s.banned:
            w.role = "banned"
        # prove our identity: sign the nonce of the miner's own signed request
        nonce = ws.headers.get(bt.http_auth.HEADER_NONCE, "")
        auth = bt.http_auth.sign(self.wallet, method="WELCOME", path="/ws", body=nonce.encode(), receiver_ss58=hk)
        await ws.send_bytes(pack({"op": "welcome", "uid": w.uid, "netuid": self.netuid, "model": self.a.model,
                                  "quant": self.a.quant, "auth": auth}))
        self.event(f"{w.name} joined (uid {w.uid}): {hello.get('device')}, {hello.get('cpus')} CPU, "
                   f"{hello.get('mem_mib')} MiB for BLIN", "join", uid=w.uid)
        self.replan.set()
        try:
            await self.router.pump(w)
        finally:
            self.event(f"{w.name} left (uid {w.uid})", "leave", uid=w.uid)
            self.replan.set()

    @staticmethod
    def fail(w: Worker):
        if w.role != "gone":
            w.role, w.failed_at = "failed", time.time()

    def paid(self, w: Worker):
        """A decode hop done: the miner earns its layers (the output head counts as ten layers)."""
        if w.hotkey:  # not the validator's own copy of the model, when it compares
            self.score(w).work += w.units

    def failed(self, w: Worker, error: Exception):
        self.fail(w)
        self.event(f"{w.name} failed a request ({error}): the request moves to another chain", "fail", uid=w.uid)
        self.replan.set()

    async def probe(self, w: Worker):
        """Measures a new device on real layers before giving it work: one layer, then up to eight,
        which separates the cost of each layer from the fixed cost of a hop. The wider the gap, the
        less the network's jitter blurs the cost of a layer."""
        per_layer = self.prof["layer_mib"][1] + self.prof["ctx_mib"][1]
        k = int(min(8, self.prof["n_layer"] - 2, max(2, (w.hello["mem_mib"] - OVERHEAD_MIB) / 2 / per_layer)))
        self.event(f"measuring {w.name} on layers 1–{k} of the model", "probe", uid=w.uid)
        try:
            t = {}
            for n in (1, k):
                h, _ = await w.call({"op": "assign", "model": self.a.model, "quant": self.a.quant,
                                     "l0": 1, "l1": 1 + n}, timeout=1800)
                w.set_shard(h["shard"], role="probing")
                async with self.probe_lock:  # one at a time: devices sharing a host slow each other down
                    t[n] = await self.measure(w)
            w.unit_ms = max((t[k] - t[1]) / (k - 1), 0.01)
            w.base_ms = max(t[1] - w.unit_ms, 0.0)
            w.ms, w.role = t[k], "standby"
            self.event(f"{w.name}: {w.unit_ms:.2f} ms per layer, plus {w.base_ms:.1f} ms per hop", "probe", uid=w.uid)
        except Exception as e:
            self.fail(w)
            self.event(f"{w.name} could not load the model: {e}", "fail", uid=w.uid)
        self.replan.set()

    async def measure(self, w: Worker, n: int = 8) -> float:
        """Decode time of a worker's shard, on our clock: its own benchmark is not trusted."""
        x = np.random.default_rng(0).normal(0, 0.1, (n, w.shard["n_embd"]))  # the probe shard takes hidden states
        step = lambda pos, rows: w.call({"op": "forward", "seq": 0, "pos": pos, "n": len(rows), "out": "h",
                                         "dtype": self.a.wire}, to_bytes(rows, self.a.wire), timeout=60)
        await step(0, x)  # prefill
        times = []
        for i in range(2 * n):  # the first half warms up the device (a GPU clocks down when idle)
            t0 = time.perf_counter()
            await step(n + i, x[i % n:i % n + 1])
            times.append((time.perf_counter() - t0) * 1000)
        times = times[n:]
        await w.call({"op": "reset", "seq": 0}, timeout=10)
        return float(np.median(times))

    async def planner_loop(self):
        last = 0.0
        while True:
            try:
                await asyncio.wait_for(self.replan.wait(), 15)
            except TimeoutError:
                pass
            await asyncio.sleep(1.0)  # devices that join together are planned together
            for w in self.router.workers:
                if w.role == "banned" and not self.score(w).banned or w.role == "failed" and time.time() - w.failed_at > 60:
                    w.role = "new"  # the ban is over, or it may have recovered: measure it again
                if w.role == "new":
                    w.role = "probing"
                    asyncio.create_task(self.probe(w))
            if any(w.role in ("probing", "loading") for w in self.router.workers):
                continue  # plan with every device measured and loaded; the request to replan stays set
            forced = self.replan.is_set()
            self.replan.clear()
            if forced or time.time() - last > 60:
                last = time.time()
                try:
                    await self.apply_plan(forced)
                except Exception as e:
                    self.event(f"planning failed: {type(e).__name__} {e}", "warn")

    async def apply_plan(self, forced: bool):
        devs = [w for w in self.router.workers
                if w.unit_ms is not None and w.role in ("serve", "standby") and not self.score(w).banned]
        if not devs:
            return
        chains, standby = plan([Device(w.hotkey, w.hello["mem_mib"], w.unit_ms, w.base_ms) for w in devs], self.prof)
        target = {d.id: (a, b) for c in chains for d, a, b in c}
        current = {w.hotkey: (w.shard["l0"], w.shard["l1"]) for w in devs if w.role == "serve"}
        if target == current:
            return
        n = self.prof["n_layer"]
        if not forced:  # moving layers costs a reload: only for a clear gain
            now = sum(1000 / sum(w.ms for w in c) for c in self.router.chains())
            if sum(1000 / chain_ms(c, n) for c in chains) < 1.25 * now:
                return
        by = {w.hotkey: w for w in devs}
        names = lambda c: " → ".join(f"{by[d.id].name} [{a},{b})" for d, a, b in c)
        self.event(f"new plan: {len(chains)} chain(s)" + "".join(f"; {names(c)}" for c in chains)
                   + (f"; standby: {', '.join(by[d.id].name for d in standby)}" if standby else ""), "plan")
        for hk, w in by.items():
            want = target.get(hk)
            if current.get(hk) != want and not (want is None and w.role == "standby"):
                asyncio.create_task(self.reassign(w, want))

    async def reassign(self, w: Worker, want: tuple[int, int] | None):
        w.role = "loading"  # leaves the chains now; a request it is serving finishes first
        while w.busy:
            await asyncio.sleep(0.2)
        w.busy = True
        try:
            h, _ = await w.call({"op": "assign", "model": self.a.model, "quant": self.a.quant,
                                 "l0": want and want[0], "l1": want and want[1]}, timeout=1800)
            if h["shard"]:
                w.set_shard(h["shard"], role="serve")
                self.event(f"{w.name} serves layers [{want[0]},{want[1]})"
                           + (" + output head" if want[1] == self.prof["n_layer"] else ""), "assign", uid=w.uid)
            else:
                w.shard, w.role = None, "standby"
                self.event(f"{w.name} on standby", "assign", uid=w.uid)
        except Exception as e:
            self.fail(w)
            self.event(f"{w.name} could not load layers {want}: {e}", "fail", uid=w.uid)
        finally:
            w.busy = False
            await self.router.notify()

    # ---- requests ------------------------------------------------------------------------------

    async def run_request(self, req: GenerateRequest, organic: bool, emit=None, want: list[int] | None = None) -> dict:
        entry = {"id": next(self.ids), "t": time.time(), "kind": "user" if organic else "validation",
                 "prompt": req.prompt[:120], "status": "running"}
        self.requests.appendleft(entry)
        self.publish("request", entry)
        audit = {}  # every call is recorded; which miner, if any, is audited is drawn once the request is over

        def on(kind, **d):
            if kind == "chain":
                entry["chain"] = [x["uid"] for x in d["chain"]]
                self.publish("request", entry)
            elif kind == "token":
                self.tok_times.append(time.time())
                self.publish("pulse", {"chain": entry.get("chain"), "hops": d["hops"]})
            elif kind == "failover":
                entry["failovers"] = entry.get("failovers", 0) + 1
            if emit:
                emit(kind, **d)

        try:
            res = await self.router.generate(req, on, audit, organic, want=want)
        except Exception as e:
            entry.update(status="failed", error=str(getattr(e, "detail", e)))
            self.publish("request", entry)
            raise
        self.totals["requests"] += 1
        self.totals["tokens"] += res["tokens"]
        entry.update(status="done", tokens=res["tokens"], tok_s=res["decode_tok_s"], ttft_ms=res["ttft_ms"],
                     text=res["text"][:200])
        new = [w for w in audit if not self.router.trusted(w)]
        # devices on probation are audited whenever the auditor has time, the least proven first
        if self.pending_audits < 2 and (new or random.random() < self.a.audit_rate):
            w = min(new, key=lambda w: (self.score(w).streak, random.random())) if new else random.choice(list(audit))
            self.pending_audits += 1
            entry["audit"] = {"uid": w.uid, "status": "running"}
            asyncio.create_task(self.audit(w, w.shard["l0"], w.shard["l1"], audit[w], entry))
        self.publish("request", entry)
        return res

    async def audit(self, w: Worker, l0: int, l1: int, calls: list, entry: dict):
        try:
            async with self.ref_lock:
                ok, why = await asyncio.get_running_loop().run_in_executor(
                    self.audit_pool, self.auditor.replay, l0, l1, calls)
        except Exception as e:  # our reference failed, not the miner: no verdict
            entry["audit"] = {"uid": w.uid, "status": "error", "why": str(e)}
            self.event(f"audit of {w.name} could not run: {e}", "warn", uid=w.uid)
            return
        finally:
            self.pending_audits -= 1
        s = self.score(w)
        self.totals["audits"] += 1
        entry["audit"] = {"uid": w.uid, "status": "pass" if ok else "fail", "why": why}
        self.publish("request", entry)
        if ok:
            s.audits_ok += 1
            s.streak += 1
            self.event(f"audit passed: {w.name} layers [{l0},{l1}): {why}"
                       + (" (probation over: it now serves users)" if s.streak == PROBATION else ""), "audit", uid=w.uid)
            return
        s.audits_failed += 1
        s.streak = 0
        s.banned_until = time.time() + self.a.ban
        s.score = s.work = 0.0
        if w.role != "gone":
            w.role = "banned"
        self.event(f"AUDIT FAILED: {w.name} layers [{l0},{l1}): {why}. Score reset, banned for "
                   f"{self.a.ban // 60:.0f} min", "cheat", uid=w.uid)
        self.replan.set()

    async def reference(self, req: GenerateRequest) -> dict:
        """The same request on the validator's own copy of the whole model."""
        n = self.prof["n_layer"]
        async with self.ref_lock:
            loop = asyncio.get_running_loop()
            engine = await loop.run_in_executor(self.audit_pool, self.auditor.shard, 0, n)
            shard = {"model": self.a.model, "quant": self.a.quant, "engine": f"llama.cpp {self.a.quant} cpu",
                     "l0": 0, "l1": n, "n_layer": n, "n_embd": self.prof["n_embd"], "first": True, "last": True,
                     "ms_per_token": 1.0}
            return await self.router.generate(req, chain=[LocalWorker(engine, shard, self.audit_pool)])

    async def synthetic_loop(self):
        """Validation traffic: keeps every chain busy enough to measure, pay and audit its miners."""
        running: set[asyncio.Task] = set()
        while True:
            await asyncio.sleep(self.a.synthetic)
            running = {t for t in running if not t.done()}
            if self.router.waiting or len(running) >= len(self.router.chains()):
                continue
            req = GenerateRequest(prompt=random.choice(TASKS).format(random.choice(TOPICS)), max_tokens=24,
                                  temperature=0.8, seed=random.getrandbits(32))
            running.add(asyncio.create_task(self.quiet(self.run_request(req, organic=False))))

    @staticmethod
    async def quiet(coro):
        try:
            await coro
        except Exception:  # failures are already in the request log
            pass

    # ---- dashboard -----------------------------------------------------------------------------

    def snapshot(self) -> dict:
        now = time.time()
        chains = self.router.chains()
        where = {w: i for i, c in enumerate(chains) for w in c}
        devices = []
        for w in self.router.workers:
            s = self.score(w)
            devices.append({**w.describe(), "chain": where.get(w), "score": round(s.score, 2),
                            "audits_ok": s.audits_ok, "audits_failed": s.audits_failed, "banned": s.banned,
                            "probation": max(PROBATION - s.streak, 0),
                            "weight": self.onchain.get(w.uid), "incentive": self.incentive.get(w.uid)})
        online = {w.hotkey for w in self.router.workers}
        for hk, s in self.scores.items():  # miners that left keep their score until it decays
            if hk not in online:
                devices.append({"name": s.name, "device": s.device, "uid": s.uid, "hotkey": hk, "role": "offline",
                                "score": round(s.score, 2), "audits_ok": s.audits_ok,
                                "audits_failed": s.audits_failed, "banned": s.banned,
                                "weight": self.onchain.get(s.uid), "incentive": self.incentive.get(s.uid)})
        recent = [t for t in self.tok_times if now - t < 10]
        return {
            "network": common.NETWORK, "netuid": self.netuid, "block": self.block, "model": self.a.model,
            "model_name": MODELS[self.a.model]["hf"].split("/")[-1], "quant": self.a.quant,
            "n_layer": self.prof["n_layer"], "wire": self.a.wire, "validator": {"hotkey": self.hotkey, "uid": self.my_uid},
            "devices": devices, "chains": [{"uids": [w.uid for w in c], "ms": round(sum(w.ms for w in c), 1)} for c in chains],
            "requests": list(self.requests)[:20], "events": list(self.events)[-40:],
            "stats": {**self.totals, "tok_s": round(len(recent) / 10, 1), "weights_block": self.weights_block,
                      "uptime_s": round(now - self.started)},
        }

    def app(self) -> FastAPI:
        app = FastAPI(title="BLIN validator")

        @app.websocket("/ws")
        async def ws(ws: WebSocket):
            await self.miner_socket(ws)

        @app.get("/")
        def index():
            return FileResponse(STATIC / "index.html")

        @app.get("/api/identity")
        def identity():
            return {"hotkey": self.hotkey, "netuid": self.netuid, "model": self.a.model, "quant": self.a.quant}

        @app.get("/api/state")
        def state():
            return self.snapshot()

        @app.get("/api/stream")
        async def stream():
            q: asyncio.Queue = asyncio.Queue(maxsize=1000)
            self.subs.add(q)

            async def gen():
                try:
                    yield sse("state", self.snapshot())
                    next_state = time.time() + 1
                    while True:
                        try:
                            kind, data = await asyncio.wait_for(q.get(), max(next_state - time.time(), 0.01))
                            yield sse(kind, data)
                        except TimeoutError:
                            yield sse("state", self.snapshot())
                            next_state = time.time() + 1
                finally:
                    self.subs.discard(q)

            return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

        @app.post("/api/generate")
        async def generate(req: ApiRequest):
            q: asyncio.Queue = asyncio.Queue()

            async def run():
                try:
                    res = await self.run_request(req, organic=True, emit=lambda kind, **d: q.put_nowait((kind, d)),
                                                 want=req.line)
                    q.put_nowait(("done", res))
                    if req.compare:
                        q.put_nowait(("reference", await self.reference(req)))
                except Exception as e:
                    q.put_nowait(("error", {"message": str(getattr(e, "detail", e)) or type(e).__name__}))
                finally:
                    q.put_nowait(None)

            asyncio.create_task(run())

            async def gen():
                while (item := await q.get()) is not None:
                    yield sse(*item)

            return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

        return app

    async def run(self):
        await self.refresh()
        if self.my_uid is None:
            raise SystemExit(f"validator hotkey {self.hotkey} is not registered on subnet {self.netuid}")
        await self.serve_endpoint()
        for coro in (self.chain_loop(), self.planner_loop(), self.synthetic_loop()):
            asyncio.create_task(coro)
        self.event(f"validator uid {self.my_uid} on subnet {self.netuid}: dashboard on port {self.a.port}")
        config = uvicorn.Config(self.app(), host=self.a.host, port=self.a.port, log_level="warning",
                                ws_max_size=64 * 1024 * 1024, timeout_graceful_shutdown=2)  # SSE streams never end
        try:
            await uvicorn.Server(config).serve()
        finally:
            self.auditor.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wallet", default="validator")
    ap.add_argument("--hotkey", default="default")
    ap.add_argument("--model", default="qwen3.5-0.8b", choices=list(MODELS))
    ap.add_argument("--quant", default="Q8_0", help="GGUF weights every miner serves (8-bit: 99 %% agreement)")
    ap.add_argument("--wire", default="float16", choices=["float16", "float32"])
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--external-ip", help="address published on chain (default: this machine's)")
    ap.add_argument("--external-port", type=int)
    ap.add_argument("--epoch", type=float, default=30, help="minimum seconds between weight updates (the "
                                                            "chain's rate limit applies on top)")
    ap.add_argument("--audit-rate", type=float, default=0.3, help="share of requests audited")
    ap.add_argument("--ban", type=float, default=600, help="seconds a cheater is excluded")
    ap.add_argument("--synthetic", type=float, default=1.0, help="seconds between validation requests (per idle chain)")
    ap.add_argument("--audit-threads", type=int, default=2)
    asyncio.run(Validator(ap.parse_args()).run())


if __name__ == "__main__":
    main()
