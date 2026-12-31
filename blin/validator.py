"""BLIN validator (stage 2): runs the network and pays the miners.

Miners dial in over a WebSocket and prove their hotkey; the validator proves its own back. Then it
  1. measures each new device on the real model and splits the model across the devices
     (blin/planner.py): each miner is told which layers to load;
  2. routes user requests and its own validation requests through chains of miners;
  3. audits miners one after the other, by replaying a request drawn at random among all they did
     since their last audit, on its own copy of the layers (blin/audit.py);
  4. pays each miner for that work, in layers x generated tokens, once the audit has passed, and
     writes the weights on chain; a miner caught cheating loses its score and what it was owed, and
     is banned for longer each time;
  5. serves a live dashboard of all this at http://HOST:PORT.

    uv run python -m blin.validator
"""

import argparse
import asyncio
import contextlib
import hmac
import itertools
import json
import math
import os
import random
import secrets
import statistics
import time
import urllib.error
import urllib.request
from collections import deque
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
from multiprocessing import get_context
from pathlib import Path
from urllib.parse import quote

import bittensor as bt
import numpy as np
import uvicorn
from fastapi import Body, Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import ValidationError
from starlette.requests import HTTPConnection

from blin import api, common, devices, service
from blin.assembly import Assembly
from blin.audit import RNG, Auditor
from blin.engines import MAX_DRAFT, crossing, model_profile
from blin.paydays import TURN, Paydays
from blin.planner import CTX_PER_SEQ, SEARCH_MAX, SLOTS, balance, capacity, depth, held, keep, line_slots, plan, shard_mib, units, value
from blin.links import NEAR, knock, locate
from blin.receipts import Receipt, Receipts
from blin.relays import CALM, MOVED, ROOM, SHARE, Relays, Report
from blin.router import OPTIMIZATIONS, READ_PAID, GenerateRequest, LocalWorker, Refused, Router, Worker
from blin.second import Records, answers, blind, pack_work, question, unpack_work
from blin.timing import Timing
from blin.weights import MODELS, gguf_path, pinned, title
from blin.wire import PING_S, SILENT_S, Packed, Part, pack, unpack

ALPHA = 0.3  # weight of the last epoch in a miner's score: one lucky epoch must not swing weights
PROBATION = 3  # audits a device must pass in a row before it is paid and serves users
RETRY_S = 60  # a device that failed is measured again after this long
BACK_S = 300  # a machine that vanished may take its place again for so long, or for the time that its layers take to load
START_S = 30  # and a little longer when it is the validator that starts again
SEEN = "unit_ms", "base_ms", "floor_ms", "engine_ms", "rtt_ms", "kb_ms", "up_ms", "load_ms", "slow", "at", "high", "addr"  # what we measured of it
DROPS = 2  # times in an hour a device may let its line down; then it waits RETRY_S, twice as long each time
MEASURED_S = 3600  # how long the speed a device had in service is remembered after it left
LOCATED_S = 600  # where a device is on the network is measured again this often
AHEAD = 3  # audits prepared at once: while the devices send what they have to show, the auditor computes another one
IDLE_AUDIT_S = 10  # however few the requests, a paid device is audited this often, so that pay is released steadily
REOPTIMIZE_S = 300  # replans for a gain alone (no device joined or broke) at most this often: a reload costs
JOIN_GAIN, REOPTIMIZE_GAIN = 1.10, 1.25  # capacity gain that pays for moving layers: a device joined, or nothing did
WORK_GAIN = 1.02  # the same, when it gives work to a device that had none
SAG, SAG_S = 0.8, 10  # a line that makes less than this share of what its plan promised, for this long, is cut again
PROBES = 32  # new devices measured at once
PARTS = 64  # machines of one key: the graphics cards of a server, or several computers. They share its reputation, its pay and its bans
NTH = 10_001  # the second machine of the key with uid 7 is number 10008 on the map and in the API, the third one 20009: not the same colour
VALIDATION_TOKENS = 64  # per validation request: long enough to fill a line, short enough to vary prompts
RIGHT, WEEK_S = 0.5, 7 * 86400  # a miner may ask for this share of the tokens it computed; what it does not use fades over a week
PROBATION_TOKENS = 16  # on a line with a device on probation: its 3 audits come 4 times sooner (it is unpaid)
JOINS_PER_HOUR = 20  # phones registered on chain at the subnet's expense, at most: a registration costs 0.0005 test TAO
CURVE = [1, 2, 3, 4, 6, 8, 12, 16, 24]  # questions asked at once when measuring how the network takes load
CURVE_TOKENS = 32
ED25519, SR25519 = 0, 1  # signature schemes of the hotkeys
KEPT = "name", "device", "score", "audits_ok", "audits_failed", "streak", "banned_until", "drops", "wait_until", "measured", "right", "right_at", "made", "due"
STATIC = Path(__file__).parent / "static"
FRESH = {"Cache-Control": "no-cache"}  # or a browser keeps an old version
# validation traffic: random task and topic, sampled with a fresh seed. Short questions people ask, in matched languages:
# they are also what the dashboard shows. The list is public: who knows the answers by heart is paid no more than who
# computes them (Worker.credit)
PROMPTS = {
    "en": (["Explain {} to a child in one short sentence.", "Tell me one surprising fact about {}, in one sentence.",
            "Write a haiku about {}.", "Why do people love {}? Answer in one sentence.", "Describe {} in one vivid sentence.",
            "Give me one catchy title for a podcast about {}.", "Write the first line of a novel about {}."],
           ["rainbows", "black holes", "honey bees", "volcanoes", "jazz", "the Moon", "deep sea creatures", "coffee",
            "old computers", "lighthouses", "thunderstorms", "chess", "bread", "the Roman Empire", "octopuses",
            "bicycles", "northern lights", "cats", "time zones", "paper maps", "trains", "coral reefs"]),
    "fr": (["Écris un haïku sur {}.", "Explique en une phrase ce que sont {}."],
           ["les volcans", "les abeilles", "les trains", "les phares", "les nuages", "les étoiles"]),
    "es": (["Escribe un haiku sobre {}.", "Cuéntame en una frase un dato curioso sobre {}."],
           ["el mar", "las estrellas", "el café", "los gatos", "la Luna"]),
}


@dataclass
class Score:
    """What the validator knows about a miner's hotkey, kept across reconnections."""
    uid: int | None = None
    name: str = ""
    device: str = ""
    earned: float = 0.0  # layers x tokens of completed requests, since the start
    released: float = 0.0  # part of `earned` cleared by a passed audit (or wiped by a failed one)
    work: float = 0.0  # layers x tokens released since the last epoch: what the score counts
    score: float = 0.0  # moving average of work per second
    made: float = 0.0  # layers x tokens released in this turn of the paydays (blin/paydays.py), which the next one pays
    due: float = 0.0  # and in the turn before: what this one pays
    audits_ok: int = 0
    audits_failed: int = 0
    streak: int = 0  # audits passed since joining or since the last failure
    drawn_at: float = 0.0  # time of its last audit
    unseen: float = 0.0  # layers x tokens it has computed since
    sample: tuple | None = None  # one of the requests it was for, drawn at random: what the next audit replays
    looked: tuple | None = None  # the one that an audit is looking at now
    banned_until: float = 0.0
    drops: list[float] = field(default_factory=list)  # when it let its line down, in the last hour
    down: tuple[float, set] = (0.0, frozenset())  # the last time, and which of its machines left then
    had: int = 0  # its streak before that
    wait_until: float = 0.0  # it does it too often
    measured: dict[str, tuple[float, float]] = field(default_factory=dict)  # for each of its machines (Worker.part): time of a layer when it was last in service, and when that was
    doubt: bool = False  # its last audit found what lighter weights look like
    right: float = 0.0  # tokens that it may ask the network for, at that time: they fade (left)
    right_at: float = 0.0

    @property
    def pending(self) -> float:
        return self.earned - self.released

    @property
    def banned(self) -> bool:
        return time.time() < self.banned_until

    def left(self) -> float:
        return self.right * math.exp((self.right_at - time.time()) / WEEK_S)

    def release(self, work: float):
        self.work, self.made = self.work + work, self.made + work

    def wipe(self):
        self.released, self.score, self.work, self.made, self.due, self.sample, self.right = self.earned, 0.0, 0.0, 0.0, 0.0, None, 0.0

    def add_right(self, tokens: float):
        self.right, self.right_at = max(self.left() + tokens, 0.0), time.time()

    def doubtful(self, ok: bool, seen: dict, own: bool) -> bool:
        """Whether this audit says neither yes nor no: small errors everywhere are lighter weights, or a text that suits no
        chip. What it was drawn from is not paid, whoever asked: a device may know our questions, and work well on these only.
        It is a failure the second time in a row, on a question of the validator (own): nobody can write one that gets honest
        devices banned."""
        again, self.doubt = self.doubt, not ok
        return not ok and seen.get("light", False) and not (again and own)


class ApiRequest(GenerateRequest):
    compare: bool = False  # also run the validator's copy of the whole model, to compare
    line: list[int] | None = None  # miner uids of the line to ride, as on the map (default: the fastest free)


def sse(kind: str, data) -> str:
    return f"event: {kind}\ndata: {json.dumps(data)}\n\n"


def message(kind: str, data) -> str:
    """The same over a WebSocket, which unlike server-sent events goes through every tunnel and proxy."""
    return f"{kind}\n{json.dumps(data)}"


class Validator:
    promised: dict[tuple, tuple] = {}  # line -> passes per second its plan promised, and since when it makes a lot less
    anew = False  # the next plan owes nothing to the present lines
    scores_file: Path | None = None
    relays = reports = None  # the only one of its network
    council = None  # it decides alone: a simulation, or a relay (blin/assembly.py)
    votes = True  # False: there is no chain, so nobody to decide with (mission/chief.py)
    credits = None  # what customers paid here, in gamma (blin/service.py)
    path, parent = "", None  # where the network of another model answers, at the address of the main one (open)
    leaving = frozenset()
    away: dict[str, tuple] = {}  # Worker.id -> a machine that vanished while it served, until when its line waits
    saved = None  # what save_lines wrote last
    proof = None  # what the last replay found, for the validators that have to find it as well (blin/second.py)
    epoch_no = None  # of the chain. None: it shows the weights at once, and there are no paydays

    def __init__(self, a):
        self.a = a
        self.wallet = common.wallet(a.wallet, a.hotkey)
        self.hotkey = self.wallet.hotkey.ss58_address
        self.netuid = common.netuid()
        self.prof = model_profile(a.model, a.quant, CTX_PER_SEQ * a.slots, a.slots)
        self.router = Router(a.model, a.wire, a.slots, [w for w in a.without.split(",") if w] + ["mtp"] * (not self.prof["head_ctx_mib"]), a.quant)
        self.router.max_ctx = CTX_PER_SEQ
        self.router.on_failure = self.failed
        self.router.trusted = lambda w: self.score(w).streak >= PROBATION
        self.auditor, self.auditing = Auditor(gguf_path(a.model, a.quant), threads=a.audit_threads), False
        self.credit = self.paid_draw = 0.0  # audits of paid devices the traffic allows; time of the last one
        self.paid_turn = False  # the last audit was of a paid device
        self.unseen = asyncio.Event()  # there is work to audit
        self.audit_pool = ThreadPoolExecutor(max_workers=1)
        self.ref_lock = asyncio.Lock()  # audits and whole-model comparisons share the reference shards
        self.scores: dict[str, Score] = {}
        self.seen, self.seen_at = {}, 0.0  # the state last given to devices
        self.nth: dict[str, int] = {}  # Worker.id -> which machine of its key it is, from 0
        self.uids: dict[str, int] = {}
        self.incentive: dict[int, float] = {}
        self.onchain: dict[int, float] = {}
        self.block = self.my_uid = self.owner_uid = None
        self.weights_block = None
        self.events = deque(maxlen=80)
        self.requests = deque(maxlen=30)
        self.tok_times = deque(maxlen=20000)
        self.totals = {"requests": 0, "tokens": 0, "audits": 0, "caught": 0}
        self.last_audit = None
        self.subs: set[asyncio.Queue] = set()
        self.replan = asyncio.Event()
        self.broken = False  # a device left, failed or was banned: replan whatever the gain
        self.lines: list[list[tuple[str, int, int]]] = []  # the plan in force: (Worker.id, l0, l1) of each device
        self.manual: list[list[str]] | None = None  # demo: lines composed by hand, as Worker.id
        self.paused = False  # demo: no device holds any layer, until the network is started again
        self.probes = asyncio.Semaphore(1 if a.demo else PROBES)  # simulated devices share a computer: one at a time
        self.planner, self.turn = None, 0  # the process that plans a large network; plans made, in all
        self.started = self.last_epoch = time.time()
        self.ids = itertools.count(1)
        self.path = getattr(a, "path", "")
        self.others: dict[str, Validator | None] = {}  # those that are awake here, None while one is being opened
        self.asked: dict[str, deque] = {}  # when users asked for the models that sleep
        self.tasks: set[asyncio.Task] = set()
        mine = f"-{self.path[3:] or a.port}" if a.main else ""  # relays on one computer have their own files
        # last measure of how the total time grows with the questions asked at once
        self.curve_file = common.ROOT / ".localnet" / f"curve-{self.netuid}{mine}.json"
        self.curve: dict | None = json.loads(self.curve_file.read_text()) if self.curve_file.exists() else None
        # Phones sign with ed25519 (the scheme iOS provides), other hotkeys with sr25519. An address does not
        # say which, and a request must not choose for itself: only the phones that joined here are on this list.
        self.phones_file = common.ROOT / ".localnet" / f"phones-{self.netuid}.json"
        self.phones: dict[str, str] = json.loads(self.phones_file.read_text()) if self.phones_file.exists() else {}
        # what miners have earned and proved, and their bans, outlive a restart; what waits for an audit does not
        self.scores_file = None if a.demo else common.ROOT / ".localnet" / f"scores-{self.netuid}{mine}.json"
        (common.ROOT / ".localnet").mkdir(exist_ok=True)  # on a new computer
        self.load()
        self.paydays = Paydays(self.scores_file and self.scores_file.with_name(self.scores_file.name.replace("scores", "paydays")))
        self.joining: dict[str, asyncio.Task] = {}
        self.joins, self.limits = deque(maxlen=JOINS_PER_HOUR), api.Limits()
        self.secret = secrets.token_bytes(32)  # seals the keys of the miners, which last an hour
        self.sponsor = common.wallet(a.sponsor, "mac") if a.sponsor else None
        self.router.testing = a.tests == "on"
        # other models, each with its relay (blin/relays.py): this validator is the main one, or reports to it
        self.relays, self.reports = (None, Report(self, a.main)) if a.main else (Relays(self), None)
        self.records, self.validators = Records(), set()  # for the other validators, which check this one (blin/second.py)
        self.receipts, self.credits = Receipts(self), service.Credits(self)  # for the clients
        self.askers, self.resting, self.leaving = 0.0, {}, set()  # what `look` finds; machines on their way to another relay
        self.idle = float(os.environ.get("BLIN_IDLE_UNLOAD") or 0)  # as for miners (blin/worker.py)
        self.used = time.time()  # last request or audit
        me = self.standing()  # and what the council chooses from: [name, MiB of a line, MiB that a machine must have], ours first
        self.menu = None if self.path else [[a.model, round(me["need_mib"]), round(me["least_mib"])],
                                            *([n, *m["mib"]] for n, m in MODELS.items() if "mib" in m and n != a.model)]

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
            await self.credits.read(c)
            return await c.subnets.metagraph(netuid=self.netuid), await c.weights.weights(self.netuid), await common.epoch_no(c, self.netuid)
        if self.parent:  # the main network has just read all of it
            for k in ("block", "uids", "incentive", "validators", "my_uid", "owner_uid", "onchain", "weights_block", "epoch_no"):
                setattr(self, k, getattr(self.parent, k))
        else:
            await self.read_chain(read)
        for hk, s in self.scores.items():
            s.uid = self.uids.get(hk)
        for w in self.router.workers:
            w.uid = self.number(w.id)
        self.new_turn()

    async def read_chain(self, read):
        mg, rows, self.epoch_no = await self.chain(read)
        self.block = mg.block
        self.uids = {n.hotkey: n.uid for n in mg}
        self.incentive = {n.uid: round(n.incentive, 4) for n in mg}
        self.validators = {n.hotkey for n in mg if n.validator_permit}
        self.my_uid, self.owner_uid = self.uids.get(self.hotkey), self.uids.get(mg.owner_hotkey)
        self.onchain = {int(k): round(v, 4) for k, v in rows.get(self.my_uid, {}).items()}
        if self.weights_block is None and self.onchain:  # it restarts: an epoch lasts as long as before, or the scores forget faster
            self.weights_block = next(n.last_update for n in mg if n.uid == self.my_uid)

    def new_turn(self):
        """At the first epoch of a turn: what was done in the last one is what is due in this one, and the wheel is drawn. With other
        validators, both are only our word, and the council draws (blin/council.py, calendar)."""
        if self.epoch_no is None or self.reports or self.paydays.turn == self.epoch_no // TURN:
            return
        for s in self.scores.values():
            s.due, s.made = s.made, 0.0
        self.paydays.draw(self.epoch_no, {hk: s.due for hk, s in self.scores.items()})
        self.save()

    async def serve_endpoint(self):
        ip = self.a.external_ip or common.local_ip()
        port = self.a.external_port or self.a.port
        r = await self.chain(lambda c: c.execute(bt.ServeAxon(netuid=self.netuid, ip=ip, port=port), self.wallet))
        self.event(f"endpoint {ip}:{port} published on chain" if r.success
                   else f"endpoint not republished ({r.error}): the chain keeps the previous one")

    async def chain_loop(self):
        rate = None
        while True:
            try:
                if rate is None:
                    rate = 0 if self.parent else await self.chain(lambda c: c.hyperparameters.weights_rate_limit(self.netuid))
                await self.refresh()
                due = self.weights_block is None or self.block - self.weights_block > rate  # chain rate limit
                if due and time.time() - self.last_epoch >= self.a.epoch:
                    await self.epoch()
            except Exception as e:  # the chain may be briefly unreachable: keep serving
                self.event(f"chain unreachable: {type(e).__name__} {e}", "warn")
            if self.idle and self.auditor.engine and not self.auditing and time.time() - self.used > self.idle:
                async with self.ref_lock:  # its copy of the model loads again at the next audit
                    await asyncio.get_running_loop().run_in_executor(self.audit_pool, self.auditor.close)
            await asyncio.sleep(12)  # one testnet block; public RPC nodes allow about 1 request/s

    def load(self):
        if self.scores_file and self.scores_file.exists():
            self.scores = {hk: Score(**s) for hk, s in json.loads(self.scores_file.read_text()).items()}
            for s in self.scores.values():
                s.measured = s.measured if isinstance(s.measured, dict) else {"": s.measured}  # written before 24 December 2026

    def load_lines(self):
        """The machines that a validator which starts again expects."""
        if self.scores_file and self.lines_file.exists():
            d = json.loads(self.lines_file.read_text())
            if d["model"] == [self.a.model, self.a.quant]:
                self.lines = [[tuple(x) for x in line] for line in d["lines"]]
                for id, (hello, shard, seen) in d["machines"].items():
                    old = Worker(None, {**hello, "shard": shard})
                    old.hotkey = id.split("/")[0]
                    for k, x in seen.items():
                        setattr(old, k, tuple(x) if isinstance(x, list) else x)
                    if self.prof["moe"]:
                        old.timing = Timing("moe")
                    self.away[id] = old, time.time() + min(BACK_S, START_S + old.load_ms * self.to_load(shard["l0"], shard["l1"]) / 1000)

    @property
    def lines_file(self) -> Path:
        return self.scores_file.with_name(self.scores_file.name.replace("scores", "lines"))

    async def save_lines(self):
        """Who holds what: a validator that starts again leaves everybody in place, or each machine would download other layers."""
        held = {x for line in self.lines for x in line}
        there = {w.id: w for w in self.router.workers if w.role == "serve" and (w.id, w.shard["l0"], w.shard["l1"]) in held}
        if not self.scores_file or not self.router.chains() or self.saved == (now := (self.lines, {*there})):
            return
        self.saved, new = now, self.lines_file.with_suffix(".new")
        d = {"model": [self.a.model, self.a.quant], "lines": self.lines,
             "machines": {id: (w.hello, w.shard, {k: getattr(w, k) for k in SEEN}) for id, w in there.items()}}
        await asyncio.to_thread(lambda: (new.write_text(json.dumps(d)), new.replace(self.lines_file)))

    def save(self):
        if self.scores_file:
            new = self.scores_file.with_suffix(".new")
            new.write_text(json.dumps({hk: {k: getattr(s, k) for k in KEPT} for hk, s in self.scores.items()}))
            new.replace(self.scores_file)

    async def epoch(self):
        """Turns the work of the epoch into scores, then into weights on chain."""
        now = time.time()
        dt, self.last_epoch = now - self.last_epoch, now
        for s in self.scores.values():
            s.score = 0.0 if s.banned else ALPHA * (s.work / dt) + (1 - ALPHA) * s.score
            s.work = 0.0
        self.save()
        if self.reports:  # the main validator writes the weights, for the work of all the relays
            self.weights_block = self.block
            return
        worth = {hk: s.score for hk, s in self.scores.items() if s.score > 1e-3}
        if self.council and (agreed := self.council.payday()) is not None:
            worth = {hk: x for hk, x in agreed.items() if not self.known(hk).banned}
        elif self.epoch_no is not None and (days := self.paydays.now(self.epoch_no)):
            worth = {hk: s.due * days.get(hk, 0.0) for hk, s in self.scores.items()}
        weights = {uid: x for hk, x in worth.items() if x > 0 and (uid := self.scores[hk].uid) is not None and uid != self.my_uid}
        burn = not weights and self.owner_uid is not None  # or the last ones would go on paying who left
        if burn:
            weights = {self.owner_uid: 1.0}
        if not weights:
            return
        try:
            r = await self.chain(lambda c: c.execute(
                bt.SetWeights(netuid=self.netuid, uids=list(weights), weights=list(weights.values()),
                              version_key=common.SPEC_VERSION), self.wallet))
            if r.success:
                self.weights_block = self.block
                self.event("nobody earned anything: the weight on chain goes to the owner of the subnet, which burns it"
                           if burn else f"weights written on chain for {len(weights)} miners", "weights")
            else:
                self.event(f"weights not written: {r.error}", "warn")
        except bt.ChainError as e:  # retried at the next epoch
            self.event(f"weights not written: {e}", "warn")

    # ---- miners --------------------------------------------------------------------------------

    def score(self, w: Worker) -> Score:
        return self.known(w.hotkey)

    def known(self, hotkey: str) -> Score:
        return self.scores.setdefault(hotkey, Score())

    async def admit(self, ws: WebSocket) -> tuple[str | None, str]:
        try:
            scheme = ED25519 if ws.headers.get(bt.http_auth.HEADER_HOTKEY) in self.phones else SR25519
            caller = bt.http_auth.verify(ws.headers, b"", method="GET", path="/ws",
                                         self_hotkey_ss58=self.hotkey, expected_crypto_type=scheme)
        except bt.http_auth.AuthError as e:
            return None, f"authentication failed: {e}"
        hk = caller.hotkey_ss58
        if hk not in self.uids:
            await self.refresh()  # it may have registered a moment ago
        if hk not in self.uids:
            return None, "this hotkey is not registered on the subnet"
        return hk, ""

    async def seat(self, w: Worker) -> str:
        """Its number among the machines of its key, or why it cannot come in."""
        for o in self.router.workers:
            if o.id == w.id:  # it came back before we noticed it had left: the newest connection wins
                await o.ws.close(code=4001, reason="replaced by a newer connection")
        for _ in range(50):
            if not any(o.id == w.id for o in self.router.workers):
                break
            await asyncio.sleep(0.1)
        else:
            return "this machine is already connected"
        mine = [i for i in self.nth if i.split("/")[0] == w.hotkey]
        if w.id not in self.nth:
            if len(mine) < PARTS:
                n = min({*range(PARTS)} - {self.nth[i] for i in mine})
            elif gone := {*mine} - {o.id for o in self.router.workers}:
                n = self.nth.pop(gone.pop())
            else:
                return f"{PARTS} machines of this hotkey are already connected"
            self.nth[w.id] = n
        w.uid = self.number(w.id)
        return ""

    def number(self, id: str) -> int | None:
        uid = self.uids.get(id.split("/")[0])
        return uid if uid is None else uid + NTH * self.nth.get(id, 0)

    async def join(self, headers, body: bytes) -> dict:
        """A phone asks for a place on the subnet. It proves its key; the sponsor wallet pays the registration."""
        try:
            hk = bt.http_auth.verify(headers, body, method="POST", path="/api/join", self_hotkey_ss58=self.hotkey,
                                     expected_crypto_type=ED25519).hotkey_ss58
        except bt.http_auth.AuthError as e:
            raise HTTPException(401, f"authentication failed: {e}") from e
        try:
            name = str(json.loads(body or b"{}").get("name") or "iPhone")[:40]
        except (ValueError, AttributeError) as e:
            raise HTTPException(400, "send a JSON object with the name of the device") from e
        if hk not in self.uids:
            await self.refresh()
        if hk in self.uids:
            if hk not in self.phones:
                raise HTTPException(403, "this address is on the subnet already, with another kind of key")
            return {"status": "ready", "uid": self.uids[hk]}
        task = self.joining.get(hk)
        if task and not task.done():
            return {"status": "registering"}
        if task and not task.cancelled() and (task.exception() or not task.result().startswith(f"{name}: registered")):
            self.joining.pop(hk)
            raise HTTPException(502, "the chain refused the registration: try again")
        if not self.sponsor:
            raise HTTPException(403, "this validator does not register phones")
        if len(self.joins) == JOINS_PER_HOUR and time.time() - self.joins[0] < 3600:
            raise HTTPException(429, "many phones joined in the last hour: try again later")
        self.joins.append(time.time())
        self.phones[hk] = name
        self.phones_file.parent.mkdir(exist_ok=True)
        self.phones_file.write_text(json.dumps(self.phones))
        self.event(f"{name} asks to join: registering it on subnet {self.netuid}", "join")
        self.joining[hk] = asyncio.create_task(
            self.chain(lambda c: devices.register(c, self.sponsor.get_coldkey(), hk, name)))
        return {"status": "registering"}

    async def miner_socket(self, ws: WebSocket):
        hk, why = await self.admit(ws)
        await ws.accept()
        if hk is None:  # accepted first, so that the miner can read why it is refused
            await ws.close(code=4003, reason=why)
            return
        hello, _ = unpack(await ws.receive_bytes())
        w = Worker(ws, {**hello, "shard": None})  # whatever it holds, it is measured and assigned again
        if self.prof["moe"]:
            w.timing = Timing("moe")
        w.opened(api.address(ws))
        w.hotkey = hk
        if why := await self.seat(w):
            await ws.close(code=4003, reason=why)
            return
        s = self.score(w)
        s.uid, s.name, s.device = self.uids[hk], w.name, hello.get("device", "")
        if s.banned:
            w.role = "banned"
        elif time.time() < s.wait_until:
            w.role = "failed"
        # prove our identity: sign the nonce of the miner's own signed request
        nonce = ws.headers.get(bt.http_auth.HEADER_NONCE, "")
        auth = bt.http_auth.sign(self.wallet, method="WELCOME", path="/ws", body=nonce.encode(), receiver_ss58=hk)
        await ws.send_bytes(pack({"op": "welcome", "uid": s.uid, "netuid": self.netuid, "model": self.a.model,
                                  "quant": self.a.quant, "auth": auth}))
        back = await self.back(w, hello.get("shard"))
        if not back and self.relays and hello.get("moves") and not s.banned and (url := self.relays.home(w.id, hello.get("mem_mib") or 0)):
            return await self.go(w, url)
        self.event(f"{w.name} is back (uid {s.uid}) and takes its place again" if back else f"{w.name} joined (uid {s.uid}): "
                   f"{hello.get('device')}, {hello.get('cpus')} CPU, {hello.get('mem_mib')} MiB for BLIN", "join", uid=w.uid)
        self.replan.set()
        try:
            await self.router.pump(w)
        finally:
            self.left(w)

    # ---- other models, on other relays (blin/relays.py) ----------------------------------------

    @property
    def url(self) -> str:
        return self.home + self.path

    @property
    def home(self) -> str:
        return self.a.public_url or f"http://{self.a.external_ip or common.local_ip()}:{self.a.external_port or self.a.port}"

    def spawn(self, coro):
        self.tasks.add(task := asyncio.create_task(coro))
        task.add_done_callback(self.tasks.discard)

    def models(self) -> dict[str, dict]:
        """How each model that runs here is, for the council (blin/council.py, share_out)."""
        if self.path:
            return {}
        like = {d["model"]: d for d in [*self.relays.live(), self.standing()]}
        return {n: {"mib": round((d := like.get(n, {})).get("mib", 0)), "lines": d.get("lines", 0), "busy": round(d.get("busy", 0.0), 2),
                    "asked": sum(time.time() - t < 3600 for t in self.asked.get(n, ()))} for n in {*like, *self.asked}}

    def asleep(self) -> dict[str, int]:
        """The other models that this network serves as soon as it has the machines for: the memory that each one takes, in MiB."""
        return {n: round(ROOM * need) for n, need, _ in (self.menu or [])[1:] if n not in self.relays.menu()}

    def keep_awake(self, names: set[str]):
        """Opens the networks of these models here, and closes the other ones."""
        for name in names - self.others.keys():
            self.others[name] = None
            self.spawn(self.open(name))
        for name in [n for n, v in self.others.items() if v and n not in names]:
            self.spawn(self.others.pop(name).close())

    async def open(self, name: str):
        """The network of another model, in this program and at this address: its own machines, lines, audits and council (blin/relays.py)."""
        try:
            v = await asyncio.to_thread(Validator, argparse.Namespace(**{**vars(self.a), "model": name, "quant": pinned(name, "")[1], "sponsor": None,
                                                                         "main": f"http://127.0.0.1:{self.a.port}", "path": f"/m/{name}"}))
            v.parent, v.credits = self, self.credits
            await v.start()
            self.http.mount(v.path, v.app())
            self.others[name] = v
            self.event(f"{title(name)} wakes up: enough machines are here to hold it", "plan")
        except Exception as e:
            self.event(f"{name} could not be opened here: {type(e).__name__} {e}", "fail")
            await asyncio.sleep(60)
            self.others.pop(name, None)

    async def close(self):
        """Nobody works on this model any more."""
        self.parent.http.router.routes = [r for r in self.parent.http.router.routes if getattr(r, "path", None) != self.path]
        for w in list(self.router.workers):
            with contextlib.suppress(Exception):
                await w.ws.close(code=MOVED, reason="this model goes back to sleep")
        for task in self.tasks - {asyncio.current_task()}:
            task.cancel()
        self.auditor.close()

    def look(self):
        """Every few seconds: how many users ask at once, on average, and since when each machine on standby has had no work."""
        now = time.time()
        self.askers += CALM * (self.router.waiting + sum(self.router.used(c, users=True) for c in self.router.chains()) - self.askers)
        self.resting = {w.id: self.resting.get(w.id, now) for w in self.router.workers if w.role == "standby" and w.unit_ms is not None}

    def crowd(self, lines: list[list[Worker]]) -> float:
        """The share of the places of these lines that its users take."""
        return min(self.askers / max(sum(map(self.router.line_slots, lines)), 1), 2.0)

    def standing(self) -> dict:
        """This relay, as the others see it."""
        p, workers = self.prof, [w for w in self.router.workers if w.role != "banned"]
        need, lines, now = shard_mib(p, 0, p["n_layer"], self.a.slots) + p["overhead_mib"], self.router.chains(), time.time()
        return {"url": self.url, "model": self.a.model, "name": f"{title(self.a.model)} {self.a.quant}", "machines": len(workers), "lines": len(lines),
                "mib": sum(w.hello.get("mem_mib") or 0 for w in workers), "need_mib": need, "least_mib": max(self.least(), need * SHARE),
                "busy": self.crowd(lines), "tok_s": round(sum(now - t < 60 for t in self.tok_times) / 60, 1)}

    def spare(self) -> dict[str, tuple[float, bool]]:
        """The machines that this model can do without: those that have been waiting for work, and the slowest line if the others can take its
        users twice. Never the last one: a model that is offered stays awake. {Worker.id: its memory, whether it serves}"""
        calm = time.time() - 60
        out = [w for w in self.router.workers if self.resting.get(w.id, calm) < calm]
        if len(lines := self.router.chains()) > 1:
            last = min(lines, key=lambda c: capacity(self.router.line(c), self.prof, self.router.line_slots(c)))
            out += last if self.crowd([c for c in lines if c is not last]) < 0.5 else []
        return {w.id: (w.hello.get("mem_mib") or 0, w.role == "serve") for w in out if w.hello.get("moves")}

    def send_away(self, go: dict[str, str]):
        for w in self.router.workers:
            if (url := go.get(w.id)) and w.role in ("serve", "standby") and w.id not in self.leaving:
                self.leaving.add(w.id)
                asyncio.create_task(self.part(w, url))

    async def part(self, w: Worker, url: str):
        """It finishes what it does, shows what an audit may still ask for, and goes."""
        try:
            await self.reassign(w, None)
            w.line = None  # it lets nobody down
            await self.go(w, url)
        finally:
            self.leaving.discard(w.id)

    async def go(self, w: Worker, url: str):
        self.event(f"{w.name} goes to the relay {url}", "leave", uid=w.uid)
        await w.ws.send_bytes(pack({"op": "go", "url": url.replace("http", "ws", 1) + "/ws"}))
        await w.ws.close(code=MOVED, reason="another relay needs this machine")

    def bans(self) -> dict[str, tuple[float, int]]:
        return {hk: (s.banned_until, s.audits_failed) for hk, s in self.scores.items() if s.banned}

    def ban(self, hotkey: str, until: float, failed: int):
        """Another relay caught it."""
        s = self.known(hotkey)
        if until <= s.banned_until:
            return
        s.banned_until, s.audits_failed, s.streak = until, max(s.audits_failed, failed), 0
        s.wipe()
        for w in self.router.workers:
            if w.hotkey == hotkey:
                w.role = "banned"
                self.broken = True
                self.replan.set()
        self.save()

    def left(self, w: Worker):
        """Its connection is over."""
        s, now = self.score(w), time.time()
        if w.line is not None and not self.paused and now - w.failed_at > RETRY_S:  # its line stops, and it had not failed before
            self.drop(w)
            if self.place(w) is not None and now > s.wait_until and not self.council:
                load_s = w.load_ms * self.to_load(w.shard["l0"], w.shard["l1"]) / 1000
                self.away = {id: self.away[id] for id in self.awaited()} | {w.id: (w, now + min(BACK_S, load_s))}
        lost = [o for o in self.scores.values() if o.drops and now - o.drops[-1] < 10]
        if len(lost) > 1 and not self.router.workers:  # all of them within seconds: it is our own network that went
            for o in lost:
                o.drops.pop()
                o.wait_until, o.streak = 0.0, o.had
        self.remember(w)
        if s.pending <= 0:  # nothing to pay: nobody will look at its work
            s.sample = None
        self.event(f"{w.name} left (uid {s.uid})", "leave", uid=w.uid)
        self.broken = True
        self.replan.set()

    def place(self, w: Worker) -> int | None:
        """The line that counts on the layers it holds."""
        return next((i for i, line in enumerate(self.lines) if w.shard and (w.id, w.shard["l0"], w.shard["l1"]) in line), None)

    def awaited(self) -> set[str]:
        """The machines that vanished a moment ago: their lines wait for them."""
        return {id for id, (_, until) in self.away.items() if time.time() < until}

    async def back(self, w: Worker, shard: dict | None) -> bool:
        """A machine that vanished has a part of the model on its disk, hundreds of GB for a giant, or even in its memory still: it
        gets the same place, without being measured. The break counts all the same (drop): it has to prove itself again, or whoever
        is asked for a layer that it skipped would only have to hang up. shard: what it says it holds."""
        old, until = self.away.get(w.id, (None, 0.0))
        self.away = {id: a for id, a in self.away.items() if id != w.id}  # its line waits no more, whatever comes next
        if w.role != "new" or time.time() > until or (line := self.place(old)) is None:
            return False
        want = l0, l1, slots = old.shard["l0"], old.shard["l1"], old.shard["n_seq"]
        try:
            self.check_shard(w, shard or {}, *want)
        except ValueError:  # it starts again, or holds something else by now
            shard = None
        if not shard and shard_mib(self.prof, l0, l1, slots) + self.prof["overhead_mib"] > (w.hello.get("mem_mib") or 0):
            return False
        for k in (*SEEN, "most", "timing", "trips", "located"):
            setattr(w, k, getattr(old, k) if k != "addr" else old.addr and w.addr)  # None: its port did not open
        if shard:
            for seq in range(slots):  # the answers it was making went on elsewhere
                await w.forget(seq)
            w.set_shard(shard, role="serve")
        else:
            w.shard, w.role = old.shard, "loading"  # on its disk
            asyncio.create_task(self.reassign(w, want))
        w.line = line
        return True

    def drop(self, w: Worker):
        """It let its line down, which has to be made again: it has to prove itself again, before it is paid and serves users.
        The third time in an hour, it waits before that, and longer each time."""
        s, now = self.score(w), time.time()
        streak, s.streak, s.drops = s.streak, 0, [t for t in s.drops if now - t < 3600]
        since, who = s.down
        if now - since < 10 and w.id not in who:  # the cards of a server leave together: that is once
            who.add(w.id)
        else:
            s.down, s.had = (now, {w.id}), streak
            s.drops.append(now)
        if len(s.drops) > DROPS and not self.a.demo:  # a demo unplugs devices to show what happens
            s.wait_until = now + min(RETRY_S * 2 ** (len(s.drops) - DROPS - 1), 3600)
            self.event(f"{w.name} let its line down {len(s.drops)} times in an hour: it waits {(s.wait_until - now) / 60:.0f} min", "warn", uid=w.uid)

    def remember(self, w: Worker):
        """Its speed in service: to come back does not make a slow device look faster."""
        if w.work:
            seen = {part: m for part, m in self.score(w).measured.items() if time.time() - m[1] < MEASURED_S}
            self.score(w).measured = seen | {w.part: (w.unit_ms * w.slow, time.time())}

    @staticmethod
    def fail(w: Worker):
        if w.role != "gone":
            w.role, w.failed_at = "failed", time.time()

    def assign(self, w: Worker, l0: int | None, l1: int | None, slots: int) -> dict:
        return {**(self.council.order(w, l0, l1, slots) if self.council else {}), "op": "assign", "model": self.a.model, "quant": self.a.quant, "l0": l0, "l1": l1,
                "n_ctx": CTX_PER_SEQ * slots, "n_seq": slots, "marks": [l for l, _ in self.marks(w, l0, l1)], "keeps": "wide16"}

    def marks(self, w: Worker, l0: int | None, l1: int | None) -> list:
        """Between which of its layers a device tells what it has, so that an audit can look at one of them alone: wherever the model
        can be cut. [[layer, what it makes of what crosses the cut before it]]. A client that cannot is checked on all its layers."""
        if l0 is None or not w.hello.get("marks"):
            return []
        cuts = self.prof["cuts"]
        came = {p.name for p in cuts[l0] or ()}
        return [[l, [list(p) for p in cuts[l] if p.name not in came]] for l in range(l0 + 1, l1) if cuts[l]]

    def patience(self, l0: int, l1: int) -> float:
        """How long a device may take to load these layers, in s: half an hour, or what 100 Mbit/s take to download them."""
        return max(1800.0, self.to_load(l0, l1) / 12)

    def to_load(self, l0: int, l1: int, shard: dict | None = None) -> float:
        """MiB that a device downloads to hold these layers, when it holds this shard."""
        had = range(shard["l0"], shard["l1"]) if shard else ()
        return sum(self.prof["layer_mib"][i] for i in range(l0, l1) if i not in had) + (l0 == 0 and 0 not in had) * self.prof.get("table_mib", 0)

    def check_shard(self, w: Worker, shard: dict, l0: int, l1: int, slots: int):
        """What the miner says it loaded must be what it was told to load: its pay is computed from it."""
        n, takes, gives = self.prof["n_layer"], *([list(p) for p in some] for some in crossing(self.a.model, self.a.quant, l0, l1))
        want = {"model": self.a.model, "quant": self.a.quant, "l0": l0, "l1": l1, "n_layer": n, "in": takes, "out": gives,
                "n_embd": self.prof["n_embd"], "first": l0 == 0, "last": l1 == n, "n_seq": slots}
        if marks := self.marks(w, l0, l1):
            want["marks"] = marks
        # shortcut: a client older than 0.4 says nothing of what it takes and gives, and only knows models where one vector
        # crosses the cuts. To remove once nobody runs one.
        if "in" not in shard and all(len(some) <= 1 for some in (takes, gives)):
            shard |= {"in": takes, "out": gives}
        wrong = {k: shard.get(k) for k, v in want.items() if shard.get(k) != v}
        if wrong:
            raise ValueError(f"loaded something else: {wrong}")

    def failed(self, w: Worker, error: Exception):
        if w.role not in ("failed", "gone", "banned"):
            self.drop(w)
            self.remember(w)
        self.fail(w)
        w.interrupt()  # the others of its line would wait for it too
        self.event(f"{w.name} failed a request ({error}): the request moves to another chain", "fail", uid=w.uid)
        self.broken = True
        self.replan.set()

    def trial(self, mem_mib: float) -> list[tuple[int, int]]:
        """The layers a new device is measured on: as few as can be, then up to eight, in half of its memory if possible. Not
        the first ones, which are smaller in many large models. A device with room for a single layer is measured on it."""
        first, ends, size = self.sizes()
        room = mem_mib - self.prof["overhead_mib"]
        fits = [c for c in ends if c <= first + 8 and size(c) <= room]
        if not fits:
            raise ValueError(f"{mem_mib:.0f} MiB cannot hold a layer")
        return [(first, fits[0]), (first, max(fits[:2] + [c for c in fits if size(c) <= room / 2]))]

    def sizes(self) -> tuple:
        """Where the layers of a speed test start, where they can end, and the memory they take."""
        p = self.prof
        ends = [c for c in range(1, p["n_layer"]) if p["cuts"][c]]
        first = next(c for c in ends if p["reads_mib"][c] > statistics.median(p["reads_mib"]) / 2)
        return first, [c for c in ends if c > first], lambda c: sum(p["layer_mib"][first:c]) + sum(p["ctx_mib"][first:c])

    def least(self) -> float:
        """The memory of a machine that holds a single layer."""
        _, ends, size = self.sizes()
        return size(ends[0]) + self.prof["overhead_mib"]

    async def probe(self, w: Worker):
        """Measures a new device on real layers before giving it work: one layer, then up to eight,
        which separates the cost of each layer from the fixed cost of a hop. The wider the gap, the
        less the network's jitter blurs the cost of a layer. The auditor checks the answers: this is the speed the device
        has proved, and its line is never paid for more (Worker.credit)."""
        while w.seqs:  # requests of a line it was on before it failed are still ending
            await asyncio.sleep(0.2)
        if self.council and self.council.adopt(w):
            w.shard, w.role = None, "standby"
            return
        try:
            few, many = self.trial(w.hello["mem_mib"])
            self.event(f"measuring {w.name} on layers {many[0]}–{many[1] - 1} of the model", "probe", uid=w.uid)
            j, k, t = few[1] - few[0], many[1] - many[0], {}
            for l0, l1 in (few, many):
                t0 = time.perf_counter()
                h, _ = await w.call(self.assign(w, l0, l1, self.a.slots), timeout=self.patience(l0, l1))
                w.load_ms = (time.perf_counter() - t0) * 1000 / self.to_load(l0, l1)
                self.check_shard(w, h["shard"], l0, l1, self.a.slots)
                w.set_shard(h["shard"], role="probing")
                async with self.probes:
                    *t[l1 - l0], calls = await self.measure(w)
                    w.up_ms = w.up_ms or await self.upload(w)
            if w.addr and await knock(*w.addr) is None:
                self.event(f"{w.name}: its port {w.addr[1]} does not open, its states go through the validator", "warn", uid=w.uid)
                w.addr = None
            await self.locate(w)
            ok, why, seen = await self.replay(*many, calls)
            if w.role != "probing":  # it left meanwhile
                return
            if not self.score(w).doubtful(ok, seen, own=True) and not ok:
                return self.caught(w, f"in the speed test, {why}")
            (h1, c1), (hk, ck) = t[j], t[k]
            # A few layers of a fast device cost less than the jitter of its network: our clock alone could
            # find them free, and hand it most of the model. Its own reports then set the cost (they can
            # only make it look slower), and at least half of what it computes on k layers is the layers.
            more = [(hk - h1) / (k - j), (ck - c1) / (k - j), ck / k / 2] if k > j else [ck / k]
            w.unit_ms = w.floor_ms = max(*more, 0.01)
            ms, when = self.score(w).measured.get(w.part, (0.0, 0.0))
            if time.time() - when < MEASURED_S:
                w.unit_ms = max(w.unit_ms, ms)
            w.base_ms = max(h1 - j * w.unit_ms, 0.0)
            w.engine_ms = max(min(c1 - j * w.unit_ms, ck - k * w.unit_ms), 0.0)  # its fixed compute cost, as it reports it
            w.rtt_ms = max(w.base_ms - w.engine_ms, 0.0)
            w.ms, w.slow, w.role = hk, 1.0, "standby"
            self.event(f"{w.name}: {w.unit_ms:.2f} ms per layer, plus {w.base_ms:.1f} ms per hop", "probe", uid=w.uid)
        except Exception as e:
            if self.council and isinstance(e, Refused) and w.refused < 5 and w.role != "gone":  # the others gave it a place meanwhile
                w.refused, w.role = w.refused + 1, "new"
            else:
                self.fail(w)
                self.event(f"{w.name} could not be measured: {e}", "fail", uid=w.uid)
        finally:
            if self.council and w.role != "gone":  # to the next validator
                with contextlib.suppress(Exception):
                    await w.call(self.assign(w, None, None, self.a.slots), timeout=60)
                w.shard = None
        self.replan.set()

    async def upload(self, w: Worker) -> float:
        """What one more KB takes on the connection of a device, in ms: of two answers that leave one behind the other, the
        second arrives when the connection has carried it. 0 if the device does not know how (a client older than 0.4)."""
        async def ask(kb):
            await w.call({"op": "speed", "kb": kb}, timeout=60)
            return time.perf_counter()
        try:
            before, after = await asyncio.gather(ask(256), ask(1024))
        except Exception:
            return 0.0
        return (after - before) * 1000 / 1024

    async def locate(self, w: Worker):
        """Where a device is on the network: its round trips to us and to a few others, by its own word. If it lies, its line is
        slower than its plan and is cut again."""
        w.located, ms = time.perf_counter(), []
        others = [x for x in self.router.workers if x is not w and x.addr and x.at]
        some = random.sample(others, min(len(others), NEAR))
        try:
            for to in ([], [], [], [x.addr for x in some]):
                t0 = time.perf_counter()
                h, _ = await w.call({"op": "knock", "to": to}, timeout=30)
                ms.append((time.perf_counter() - t0) * 1000)
            seen = {x: float(t) for x, t in zip(some, h["ms"], strict=True) if t}
            assert all(0 < t < 1e4 for t in seen.values())
        except Exception:  # an older client, or a wrong answer: its states go through the validator
            return
        w.trips = {x: t for x, t in w.trips.items() if x and x.role != "gone"} | seen | {None: min(ms[:3])}
        for x, t in seen.items():
            x.trips[w] = t

        def settle():  # the others too: all that was measured since they came makes them more exact
            for x in (w, *seen):
                known = [(y.at, y.high, t) for y, t in list(x.trips.items()) if y and y.at]
                x.at, x.high = locate([((0.0, 0.0, 0.0), 0.0, x.trips[None]), *random.sample(known, min(len(known), NEAR))])
        await asyncio.to_thread(settle)

    async def locate_loop(self):
        """The first devices to join had few others to compare with, and networks change."""
        while True:
            there = [w for w in self.router.workers if w.role in ("serve", "standby") and w.at]
            await asyncio.sleep(LOCATED_S / max(len(there), 10))
            if there:
                await self.locate(min(there, key=lambda w: w.located))

    async def measure(self, w: Worker, n: int = 8) -> tuple[float, float, list]:
        """Decode time of a worker's shard on our clock (its own benchmark is not trusted), the compute time it reports
        for it, and its answers, for the auditor."""
        wire, calls = self.a.wire, []
        # the probe shard takes hidden states: random ones, never the same twice, so that nobody knows the answers beforehand
        x = np.random.default_rng().normal(0, 0.1, (5 * n, sum(p.width for p in w.takes)))

        async def step(pos, rows):
            sent, t0 = Packed.of(rows, wire, w.takes), time.perf_counter()
            h, body = await w.call({"op": "forward", "seq": 0, "pos": pos, "n": len(rows), "out": "h", "dtype": wire},
                                   sent.data, timeout=60)
            ms = (time.perf_counter() - t0) * 1000
            calls.append((pos, sent, "h", Packed(body, wire, w.gives).check(len(rows)), 0))
            return ms, float(h.get("ms") or 0.0)
        await step(0, x[:n])  # prefill; then the first quarter warms up the device (a GPU clocks down when idle)
        times = [await step(i, x[i:i + 1]) for i in range(n, 5 * n)][n:]
        await w.call({"op": "reset", "seq": 0}, timeout=10)
        # the rest of the network goes on working meanwhile: its queues only ever add time
        return *(float(np.percentile(ms, 25)) for ms in zip(*times)), calls

    async def planner_loop(self):
        last = 0.0
        while True:
            try:
                await asyncio.wait_for(self.replan.wait(), 15)
            except TimeoutError:
                pass
            await asyncio.sleep(1.0)  # devices that join together are planned together
            try:
                await self.save_lines()
            except OSError as e:  # a full disk: the network works without this file
                self.event(f"the lines could not be saved: {e}", "warn")
            if self.paused:
                await self.empty()
                continue
            large = len(self.router.workers) > SEARCH_MAX
            for w in self.router.workers:
                s = self.score(w)
                if w.role in ("banned", "failed") and time.time() > max(s.banned_until, s.wait_until, w.failed_at + RETRY_S):
                    w.role = "new"  # the ban is over, or it may have recovered: measure it again
                if w.role == "new":
                    w.role = "probing"
                    asyncio.create_task(self.probe(w))
            if self.council:  # it is not for us to say who holds what
                self.replan.clear()
                continue
            if not large and (self.awaited() or any(w.role in ("probing", "loading") for w in self.router.workers)):
                continue  # plan with every device measured and loaded; the request to replan stays set
            # broken lines are replanned at once; a device that joined (or came back) is placed if that pays, and a line
            # that lost its speed is cut again
            forced = self.broken or not self.router.chains()
            due = not large and self.sagging() or self.replan.is_set()
            self.broken = False
            self.replan.clear()
            if forced or due or large or time.time() - last > REOPTIMIZE_S:  # each plan of a large network draws one window again
                last = time.time()
                try:
                    await self.apply_plan(0.0 if forced or self.manual is not None else JOIN_GAIN if due else REOPTIMIZE_GAIN)
                except Exception as e:
                    self.event(f"planning failed: {type(e).__name__} {e}", "warn")

    def sagging(self) -> bool:
        """Whether a line has lost a good part of the speed its plan promised, for more than a moment: a device got slower, on
        purpose or not. Each line is only told once: what it makes now is then what is expected of it."""
        was, now, found = self.promised, time.time(), False
        self.promised = {}
        for c in self.router.chains():
            key = tuple((w.id, w.shard["l0"], w.shard["l1"]) for w in c)
            speed = capacity(self.router.line(c), self.prof, self.router.line_slots(c))
            promised, since = was.get(key, (speed, None))
            since = (since or now) if speed < SAG * promised else None
            if since and now - since >= SAG_S:
                promised, since, found = speed, None, True
            self.promised[key] = promised, since
        return found

    async def apply_plan(self, gain: float):
        # in a large network some line is always loading its layers: the others are planned without it
        loading = {w.id for w in self.router.workers if w.role == "loading"} | self.awaited()
        busy = [line for line in self.lines if any(hk in loading for hk, _, _ in line)]
        apart = {hk for line in busy for hk, _, _ in line}
        devs = [w for w in self.router.workers if w.unit_ms is not None and w.role in ("serve", "standby")
                and w.id not in apart and w.id not in self.leaving and not self.score(w).banned]
        if busy and len(self.router.workers) <= SEARCH_MAX:
            self.replan.set()  # once they are ready. A large network is planned every 15 s anyway, and a giant takes an hour to load
        if not devs:
            self.lines = busy
            return
        dev, large = self.router.device, len(devs) > SEARCH_MAX
        serving = lambda: {w.id: (w.shard["l0"], w.shard["l1"], w.shard["n_seq"]) for w in devs if w.role == "serve"}
        if self.manual is None:
            planned, current = {w.id: dev(w) for w in devs}, serving()
            now = [[(planned[hk] if current.get(hk, ())[:2] == (a, b) else None, a, b) for hk, a, b in line]
                   for line in self.lines if line not in busy]
            now = [line for line in now if any(d for d, _, _ in line)]
            self.turn += 1
            has = held(now)
            chains, standby = await self.compute_plan(large, [*planned.values()], self.prof, self.a.slots, now, self.turn)
            anew, self.anew = self.anew, False
            if now and not gain and not large and not anew:  # a device left: the lines that work do not move for it, unless it pays a lot
                same, rest = keep([*planned.values()], self.prof, self.a.slots, now)
                more, rest = await self.compute_plan(False, rest, self.prof, self.a.slots)
                if value((chains, standby), self.prof, self.a.slots, has) < REOPTIMIZE_GAIN * value((same + more, rest), self.prof, self.a.slots, has):
                    chains, standby = same + more, rest
        else:  # a line that lost a device goes on without it if the others can hold the model
            lines = [balance([dev(w) for w in devs if w.id in line], self.prof, self.a.slots) for line in self.manual]
            chains = [c for c in lines if c]
            used = {d.id for c in chains for d, _, _ in c}
            standby = [dev(w) for w in devs if w.id not in used]
        if gone := {w.id for w in devs if w.role not in ("serve", "standby")}:  # one left while we planned: plan again
            self.broken = True
            self.replan.set()
            if not large:
                return
            lost = {d.id for c in chains if any(d.id in gone for d, _, _ in c) for d, _, _ in c} | gone
            devs = [w for w in devs if w.id not in lost]  # in a large network somebody always leaves: the others go on
            chains, standby = [c for c in chains if c[0][0].id not in lost], [d for d in standby if d.id not in lost]
            placed = {d.id for c in chains for d, _, _ in c}  # the next plan repairs the lines they were on
            busy += [line for line in self.lines if line not in busy and any(hk in lost for hk, _, _ in line)
                     and not any(hk in placed for hk, _, _ in line)]
        target, current = {}, serving()
        for c in chains:  # a device that keeps its layers also keeps about the same number of requests: it loads nothing
            s = line_slots(c, self.prof, self.a.slots)
            for d, a, b in c:
                l0, l1, had = current.get(d.id, (None, None, 0))
                target[d.id] = a, b, had if (l0, l1) == (a, b) and s / 2 < had < 2 * s else s
        # moving layers costs a reload: only for a clear gain, from the same measured values, or a smaller one if it gives
        # work to a device that has none. A large network weighs it as it plans (REDRAW_GAIN)
        if gain and not large and target != current:
            if len(standby) < sum(w.role == "standby" for w in devs):
                gain = min(gain, WORK_GAIN)
            now = [self.router.line(c) for c in self.router.chains()], [w for w in devs if w.role == "standby"]
            has = held(now[0])
            if value((chains, standby), self.prof, self.a.slots, has) < gain * value(now, self.prof, self.a.slots, has):
                return
        by = {w.id: w for w in devs}
        # a machine downloads only the layers it will hold: before anything moves, while the lines go on working. A line made of machines that
        # work nowhere, or on a line that is broken, has nothing to wait for: the next plans are made without it
        working = {w.id for c in self.router.chains() for w in c}
        moving = {d.id for c in chains if any(d.id in working for d, _, _ in c) for d, _, _ in c}
        fetch = [self.fetch(by[hk], want) for hk, want in target.items()
                 if hk in moving and by[hk].hello.get("partial") and current.get(hk, ())[:2] != want[:2]]
        if fetch:
            fetching = asyncio.gather(*fetch, return_exceptions=True)
            fetching.add_done_callback(lambda f: f.cancelled() or f.exception())  # given up: nobody else asks what became of it
            while not fetching.done() and not self.broken:
                await asyncio.sleep(0.2)
            fetching.cancel()
            if self.broken or any(w.role not in ("serve", "standby") for w in devs):
                self.broken = True
                self.replan.set()
                return
        self.lines = busy + [[(d.id, a, b) for d, a, b in c] for c in chains]
        line_of = {hk: i for i, line in enumerate(self.lines) for hk, _, _ in line}
        for w in self.router.workers:
            w.line = line_of.get(w.id)
        for c in chains:  # the passes that these devices proved they can compute in a second
            most = capacity([(dev(by[d.id], proved=True), a, b) for d, a, b in c], self.prof, min(target[d.id][2] for d, _, _ in c))
            for d, _, _ in c:
                by[d.id].most = most
        if target == current:
            return
        names = lambda c: " → ".join(f"{by[d.id].name} [{a},{b})" for d, a, b in c)
        shown = [c for c in chains if not large or any(target[d.id] != current.get(d.id) for d, _, _ in c)]
        self.event(f"new plan: {len(chains)} chain(s)" + (f", {len(shown)} new" if large else "") + "".join(f"; {names(c)}" for c in shown[:8])
                   + (f"; standby: {', '.join(by[d.id].name for d in standby)}" if standby else ""), "plan")
        for hk, w in by.items():
            want = target.get(hk)
            if current.get(hk) != want and not (want is None and w.role == "standby"):
                asyncio.create_task(self.reassign(w, want))

    async def compute_plan(self, large: bool, *args):
        """Out of the way of the requests: a thread for a few devices; for more, another process."""
        if not large:
            return await asyncio.to_thread(plan, *args)
        self.planner = self.planner or ProcessPoolExecutor(1, get_context("spawn"))
        return await asyncio.get_running_loop().run_in_executor(self.planner, plan, *args)

    async def empty(self):
        """Network stopped: every device drops its layers, the auditor its copy of the model."""
        self.lines = []
        for w in self.router.workers:
            if w.role in ("serve", "standby") and w.shard:
                w.role = "loading"
                asyncio.create_task(self.reassign(w, None))
        if self.auditor.engine and not self.auditing:
            async with self.ref_lock:
                await asyncio.get_running_loop().run_in_executor(self.audit_pool, self.auditor.close)

    def compose(self, lines: list[list[int]] | None):
        """Demo: replaces the planner's lines by these (miner uids), or gives the planner back its job."""
        if lines is None:
            self.manual, self.anew = None, True
        else:
            if self.router.testing:
                raise HTTPException(409, "switch the automatic requests off first")
            by = {w.uid: w for w in self.router.workers if w.unit_ms is not None and not self.score(w).banned}
            used = [u for line in lines for u in line]
            if len(used) != len(set(used)) or not set(used) <= set(by):
                raise HTTPException(409, "a device is missing, not measured yet, or on two lines")
            for i, line in enumerate(lines):
                devs = [self.router.device(by[u]) for u in line]
                if not devs or not balance(devs, self.prof, self.a.slots):
                    raise HTTPException(409, f"line {i + 1} cannot hold the model: add a device, or one with more "
                                             "memory (both ends of a line need some extra)")
            self.manual = [[by[u].id for u in line] for line in lines]
        self.broken = True
        self.replan.set()

    async def fetch(self, w: Worker, want: tuple[int, int, int]):
        w.fetch_ms, t0 = 0.0, time.perf_counter()
        await w.call({**self.assign(w, *want), "op": "fetch"}, timeout=self.patience(*want[:2]))
        w.fetch_ms = (time.perf_counter() - t0) * 1000

    async def reassign(self, w: Worker, want: tuple[int, int, int] | None):
        w.role = "loading"  # leaves the lines now
        if not self.paused:  # users' answers go on on another line; network stopped: none left, they finish here
            w.interrupt()
        while w.seqs or w.showing.locked():
            await asyncio.sleep(0.05)
        try:
            if (s := self.score(w)).sample and s.sample[0] is w and w.kept(s.sample[3]):  # it will have nothing to show once it has other layers
                _, l0, l1, calls, entry = s.sample
                s.sample = w, l0, l1, await self.shown(w, s, l0, l1, calls), entry
            for work in [*w.due]:
                if w.kept(work[3]):
                    work[3] = await self.shown(w, s, *work[1:])
            t0 = time.perf_counter()
            h, _ = await w.call(self.assign(w, *(want or (None, None, self.a.slots))), timeout=self.patience(*want[:2]) if want else 60)
            if h["shard"]:
                if new := self.to_load(*want[:2], w.shard):  # those that it had say nothing of its download
                    # shortcut: layers of long ago, still on its disk, make it look faster than its connection; the client would have to tell
                    w.load_ms = (w.fetch_ms + (time.perf_counter() - t0) * 1000) / new
                w.fetch_ms = 0.0
                self.check_shard(w, h["shard"], *want)
                w.set_shard(h["shard"], role="serve")
                w.refused = 0
                self.event(f"{w.name} serves layers [{want[0]},{want[1]})"
                           + (" + output head" if want[1] == self.prof["n_layer"] else ""), "assign", uid=w.uid)
            else:
                w.shard, w.role = None, "standby"
                self.event(f"{w.name} on standby", "assign", uid=w.uid)
        except Exception as e:
            if self.council and isinstance(e, Refused) and w.refused < 5:  # it has not seen yet what the others signed, or it knows better
                w.refused += 1
                await asyncio.sleep(3)
                w.shard, w.role = None, "standby" if w.role != "gone" else "gone"
                return
            if want and w.role != "gone":
                self.drop(w)
            self.fail(w)
            self.event(f"{w.name} could not load layers {want}: {e}", "fail", uid=w.uid)
        finally:
            self.router.notify()

    # ---- the right of the miners ---------------------------------------------------------------
    # A miner may ask the whole model its own questions, for half of the tokens it computed and that an audit cleared, over
    # about a week. Its questions take the place of the validator's own requests: paid and audited like them, so they change
    # nobody's pay, and stopped like them when a user needs the place. The right cannot be given or sold, and it fades.

    def key(self, headers, body: bytes) -> dict:
        """A key for the clients' API, for the hotkey that signed this request: it works for an hour, at the relay where the machine works."""
        scheme = ED25519 if headers.get(bt.http_auth.HEADER_HOTKEY) in self.phones else SR25519
        try:
            hk = bt.http_auth.verify(headers, body, method="POST", path="/api/key", self_hotkey_ss58=self.hotkey,
                                     expected_crypto_type=scheme).hotkey_ss58
        except bt.http_auth.AuthError as e:
            raise HTTPException(401, f"authentication failed: {e}") from e
        if there := next((d["url"] for d in self.relays.live() if hk in d["who"]), None) if self.relays else None:
            return {"relay": there}
        name = f"blin-{hk}-{int(time.time()) + 3600}"
        return {"key": f"{name}-{self.seal(name)}", "tokens": int(self.scores[hk].left()) if hk in self.scores else 0}

    def seal(self, name: str) -> str:
        return hmac.digest(self.secret, name.encode(), "sha256").hex()[:40]

    def asking(self, r: HTTPConnection) -> str | None:
        """The miner whose key comes with this request, if it has one: at work now, and with tokens left."""
        key = r.headers.get("authorization", "").removeprefix("Bearer ").strip()
        if not key.startswith("blin-"):
            return None
        name, _, seal = key.rpartition("-")
        if not hmac.compare_digest(seal.encode(), self.seal(name).encode()) or int(name.rpartition("-")[2]) < time.time():
            raise HTTPException(401, "this key is not valid any more: ask for another one")
        hk = name.split("-")[1]
        if not any(w.hotkey == hk and w.role in ("serve", "standby") for w in self.router.workers):
            raise HTTPException(403, "this machine is not at work on the network")
        if self.scores[hk].left() < 1:
            raise HTTPException(429, "no tokens left: they come back with the work of this machine", {"Retry-After": "600"})
        return hk

    async def ask_for(self, hk: str, req: GenerateRequest, emit, receipt: Receipt | None = None) -> dict:
        """A question of a miner, on a line that is proven and that it is not a part of, if there is one."""
        busy = HTTPException(503, "the network keeps its places for its users: try again later", {"Retry-After": "60"})
        lines = [c for c in self.router.chains() if all(map(self.router.trusted, c)) and self.router.tests_on(c)]
        if not lines:
            raise busy
        line = random.choice([c for c in lines if all(w.hotkey != hk for w in c)] or lines)
        res = await self.run_request(req, organic=False, emit=emit, want=[w.uid for w in line], miner=True, receipt=receipt)
        if res["cut"] and not res["tokens"]:  # a user took its place before the first word
            raise busy
        return res

    # ---- requests ------------------------------------------------------------------------------

    async def run_request(self, req: GenerateRequest, organic: bool, emit=None, want: list[int] | None = None, miner: bool = False,
                          receipt: Receipt | None = None) -> dict:
        entry = {"id": next(self.ids), "t": time.time(), "kind": "user" if organic else "miner" if miner else "validation",
                 "prompt": req.prompt[:400], "status": "running", "text": "", "tokens": 0}
        self.requests.appendleft(entry)
        self.publish("request", dict(entry))
        self.used = time.time()
        audit = []  # every call is recorded; what is audited is drawn once the request is over, or goes to another line

        def owed():
            while audit:
                w, l0, l1, calls, made = audit.pop(0)
                self.owe(w, l0, l1, calls, made, entry)
                if receipt:
                    self.receipts.made(receipt, w, l0, l1, calls)
                    self.pin(w)

        def on(kind, **d):
            if kind in ("failover", "moved"):  # at once: the others are about to get new layers, and must show this work before
                owed()
            if kind == "chain":
                entry["chain"] = [x["uid"] for x in d["chain"]]
                self.publish("request", dict(entry))
            elif kind == "token":
                self.tok_times.extend([time.time()] * d["made"])
                entry["text"] = (entry["text"] + d["text"])[-4000:]
                entry["tokens"] += d["made"]
                self.publish("pulse", {"req": entry["id"], "kind": entry["kind"], "chain": entry.get("chain"),
                                       "detail": d["detail"], "n": d["n"], "made": d["made"], "text": d["text"]})
            elif kind == "prefill":
                self.publish("prefill", {"req": entry["id"], "kind": entry["kind"], "chain": entry.get("chain"), **d})
            elif kind == "failover":
                entry["failovers"] = entry.get("failovers", 0) + 1
            if emit:
                emit(kind, **d)

        try:
            res = await self.router.generate(req, on, audit, organic, want=want)
        except (Exception, asyncio.CancelledError) as e:
            left = isinstance(e, asyncio.CancelledError)  # the one who asked
            entry.update({"status": "stopped"} if left else {"status": "failed", "error": str(getattr(e, "detail", e))})
            self.publish("request", dict(entry))
            raise
        finally:  # whatever became of the request, its devices are owed what they made for it
            owed()
            self.credit = min(self.credit + self.a.audit_rate, 2.0)
            self.unseen.set()
        self.totals["requests"] += 1
        self.totals["tokens"] += res["tokens"]
        entry.update(status="done", tokens=res["tokens"], tok_s=res["decode_tok_s"], ttft_ms=res["ttft_ms"],
                     text=res["text"][:4000])
        self.publish("request", dict(entry))
        return res

    def owe(self, w: Worker, l0: int, l1: int, calls: list, made: int, entry: dict):
        """The request is over: a device is owed its layers for every token made, unless it is on probation, or faster than
        it proved it can be (Worker.credit). Of all the requests it worked on since its last audit, one is kept for the next,
        drawn at random: each unit of work has the same chance to be the one checked, however rare the audits and whenever it
        was done."""
        s, work = self.score(w), units(l0, l1, self.prof["n_layer"], self.prof["head_units"]) * made
        if s.banned:
            return
        share = w.credit(max(sum(c[3] is not None for c in calls), made / (MAX_DRAFT + 1)))  # what a pass can make at most
        if self.router.trusted(w):
            s.earned += work * share / w.share  # what it does for all the validators, as far as we can tell
            if share < 1:
                self.event(f"{w.name} answers faster than its line proved it can: {1 - share:.0%} of this work is not paid", "warn", uid=w.uid)
        s.unseen += work
        if RNG.random() * s.unseen < work:
            s.sample = w, l0, l1, calls, entry
            self.pin(w)

    def pin(self, w: Worker):
        """Tells a device which passes it may still have to show: of the request drawn for its next audit, of the one that an audit is looking
        at, and of the answers whose clients want a check. The other machines of its key have their own."""
        s = self.score(w)
        if passes := sorted({p for work in (s.sample, s.looked, *w.due) if work and work[0] is w for p in w.kept(work[3])}):
            task = asyncio.ensure_future(w.call({"op": "keep", "passes": passes}, timeout=60))
            task.add_done_callback(lambda t: t.cancelled() or t.exception())  # if it did not, it will have nothing to show

    def piece(self, l0: int, l1: int) -> tuple[int, int]:
        """What an audit replays of the layers of a device: one of them, or as few as the model can be cut in, drawn now that it has told
        the digest of the sums of all that went through them. A layer has as many chances as it is paid: whoever skips a share of its
        work is caught with that probability at least, for the price of one layer."""
        at = [l0, *(l for l in range(l0 + 1, l1) if self.prof["cuts"][l]), l1]
        pieces = list(zip(at, at[1:]))
        return RNG.choices(pieces, [units(a, b, self.prof["n_layer"], self.prof["head_units"]) for a, b in pieces])[0]

    async def shown(self, w: Worker, s: Score, l0: int, l1: int, calls: list) -> tuple:
        """What an audit looks at (Auditor.replay), with what the device alone has seen, and kept. One that
        does not show it is not paid for anything we have not checked, and has to prove itself again: hiding a request is never
        worth more than being caught."""
        try:
            async with w.showing:
                if (piece := self.piece(l0, l1) if all(len(c) > 5 and c[5] for c in calls) else (l0, l1)) == (l0, l1):
                    return l0, l1, await w.show(calls)
                marks = [(l, tuple(Part(*p) for p in parts)) for l, parts in self.marks(w, l0, l1)]
                return *piece, *await w.look(calls, (l0, l1), marks, piece, crossing(self.a.model, self.a.quant, *piece))
        except Exception as e:
            s.released, s.streak, s.sample, s.unseen = s.earned, 0, None, 0.0
            self.event(f"{w.name} does not show the states of a request drawn for an audit ({e}): its unchecked work is not paid", "warn", uid=w.uid)
            raise

    def draw(self) -> Score | None:
        """Whose work the auditor looks at next: the paid device whose last audit is the oldest, or a device on probation,
        on the line that is the closest to serving users. In turn if there are both: newcomers never keep the others waiting."""
        now, left = time.time(), lambda w: max(PROBATION - self.score(w).streak, 0)
        new = next((self.score(w) for line in sorted(self.router.chains(), key=lambda line: sum(map(left, line)))
                    for w in line if left(w) and self.score(w).sample and self.score(w).looked is None), None)
        paid = [s for s in self.scores.values() if s.sample and s.pending > 0 and s.looked is None]
        if paid and not (new and self.paid_turn) and (self.credit >= 1 or now - self.paid_draw > IDLE_AUDIT_S):
            self.credit, self.paid_draw, self.paid_turn = max(self.credit - 1, 0.0), now, True
            return min(paid, key=lambda s: s.drawn_at)
        self.paid_turn = False
        return new

    async def audit_loop(self):
        """The auditor takes its work itself. When the network is too large for it, devices wait longer for their pay, and
        nothing else changes: no request is refused, and no work escapes the draw."""
        while True:
            if s := self.draw():
                work, s.sample, s.unseen, s.drawn_at, s.looked = s.sample, None, 0.0, time.time(), s.sample
                try:
                    await self.audit(s, *work)
                finally:
                    s.looked = None
                continue
            self.unseen.clear()
            try:
                await asyncio.wait_for(self.unseen.wait(), 1)
            except TimeoutError:
                pass

    async def computing(self, fn, *args):
        async with self.ref_lock:
            return await asyncio.get_running_loop().run_in_executor(self.audit_pool, fn, *args)

    async def replay(self, *work) -> tuple[bool, str, dict]:
        done = await self.computing(self.auditor.replay, *work)
        self.proof = await self.computing(self.auditor.told, *work[:3]) if blind(work) else None
        return done

    async def audit(self, s: Score, w: Worker, l0: int, l1: int, calls: list | tuple, entry: dict):
        """Replays one layer of a device for a whole request, or all of them if it cannot be checked on one. A pass releases what the
        device earned up to the draw, a doubt loses it; a failure wipes its score as well, and bans it, longer each time."""
        mark, work = s.earned, (l0, l1, calls)
        if isinstance(calls, tuple) or w.kept(calls):
            try:
                work = calls if isinstance(calls, tuple) else await self.shown(w, s, l0, l1, calls)
            except Exception:  # dealt with in `shown`
                return
            l0, l1 = work[:2]
        self.auditing = True
        entry["audit"] = {"uid": w.uid, "status": "running"}
        self.publish("audit", {"uid": w.uid, "l0": l0, "l1": l1, "status": "running", "req": entry["id"]})
        self.publish("request", dict(entry))
        try:
            ok, why, seen = await self.replay(*work)
        except Exception as e:  # our reference failed, not the miner: no verdict
            entry["audit"] = {"uid": w.uid, "status": "error", "why": str(e)}
            self.publish("audit", {"uid": w.uid, "l0": l0, "l1": l1, "status": "error", "req": entry["id"]})
            self.event(f"audit of {w.name} could not run: {e}", "warn", uid=w.uid)
            return
        finally:
            self.used, self.auditing = time.time(), False
        doubt = s.doubtful(ok, seen, own=entry["kind"] == "validation")
        entry["audit"] = {"uid": w.uid, "status": "doubt" if doubt else "pass" if ok else "fail", "why": why}
        self.publish("request", dict(entry))
        found = {"uid": w.uid, "name": w.name, "l0": l0, "l1": l1, "status": entry["audit"]["status"],
                 "why": why, "req": entry["id"], "t": time.time(), **seen}
        self.publish("audit", found)
        self.records.add({"hotkey": w.hotkey, **{k: found[k] for k in ("uid", "name", "l0", "l1", "status", "why")},
                          "paid": max(mark - s.released, 0.0) if ok else 0.0, "owed": max(mark - s.released, 0.0)}, work, self.proof)
        if doubt:
            s.released = max(s.released, mark)
            self.event(f"audit in doubt: {w.name} layers [{l0},{l1}): {why}. Its work since the last one is not paid", "warn", uid=w.uid)
            return
        self.last_audit = found
        self.totals["audits"] += 1
        if ok:
            s.audits_ok += 1
            s.streak += 1
            s.release(paid := max(mark - s.released, 0.0))
            if self.reports:
                self.reports.add(w.hotkey, paid)
            s.add_right(paid / units(0, self.prof["n_layer"], self.prof["n_layer"], self.prof["head_units"]) * RIGHT)
            s.released = max(s.released, mark)
            if s.streak == PROBATION:  # its line may serve users who wait
                self.router.notify()
            self.event(f"audit passed: {w.name} layers [{l0},{l1}): {why}"
                       + (" (probation over: from now on it is paid and serves users)" if s.streak == PROBATION else ""),
                       "audit", uid=w.uid)
            return
        self.caught(w, f"layers [{l0},{l1}): {why}")

    def caught(self, w: Worker, why: str):
        s = self.score(w)
        s.audits_failed += 1
        self.totals["caught"] += 1
        s.streak = 0
        ban = self.a.ban * 2 ** (s.audits_failed - 1)
        s.banned_until = time.time() + ban
        s.doubt = False
        s.wipe()
        for o in {w, *(o for o in self.router.workers if o.hotkey == w.hotkey)}:  # all the machines of its key
            if o.role != "gone":
                o.role = "banned"
        self.save()  # to restart the validator does not forgive it
        self.event(f"AUDIT FAILED: {w.name} {why}. Score and unpaid work wiped, banned for {ban / 60:.0f} min", "cheat", uid=w.uid)
        self.broken = True
        self.replan.set()

    async def measure_curve(self):
        """How long N questions asked at the same moment take in all, next to N times one question: a line
        works on several at once, each device on a different one."""
        was, self.router.testing = self.router.testing, False
        self.curve = {"points": [], "tokens": CURVE_TOKENS, "done": False, "t": time.time()}
        try:
            while any(w.seqs for w in self.router.workers):
                await asyncio.sleep(0.1)
            prompts = [f"Write a long article about {topic}." for topic in PROMPTS["en"][1]] * 4  # none ends early
            for n in CURVE:
                best = None
                for _ in range(3):  # the best of three runs: whatever else these devices do only adds time
                    t0 = time.perf_counter()
                    res = await asyncio.gather(*(self.run_request(GenerateRequest(
                        prompt=p, max_tokens=CURVE_TOKENS, temperature=0.8, seed=random.getrandbits(32)), organic=True)
                        for p in random.sample(prompts, n)))
                    s = (time.perf_counter() - t0) * CURVE_TOKENS * n / sum(r["tokens"] for r in res)  # some answers end early
                    best = min(best or s, s)
                self.curve["points"].append({"n": n, "s": round(best, 2)})
                self.publish("curve", self.curve)
        except Exception as e:
            self.event(f"load measure stopped: {getattr(e, 'detail', e)}", "warn")
        finally:
            self.curve["done"] = True
            self.curve_file.write_text(json.dumps(self.curve))
            self.router.testing = was
            self.publish("curve", self.curve)

    async def reference(self, req: GenerateRequest) -> dict:
        """The same request on the validator's own copy of the whole model."""
        n = self.prof["n_layer"]
        async with self.ref_lock:
            loop = asyncio.get_running_loop()
            engine = await loop.run_in_executor(self.audit_pool, self.auditor.layers, 0, n)
            shard = {"model": self.a.model, "quant": self.a.quant, "engine": f"llama.cpp {self.a.quant} cpu",
                     "l0": 0, "l1": n, "n_layer": n, "n_embd": self.prof["n_embd"], "first": True, "last": True,
                     "in": (), "out": (), "ms_per_token": 1.0}
            return await self.router.generate(req, chain=[LocalWorker(engine, shard, self.audit_pool)])

    async def synthetic_loop(self):
        """Validation traffic keeps every line at its depth when users do not: every device works all
        the time and earns what its speed allows. A user request takes the place of a validation one."""
        while True:
            await asyncio.sleep(0.2)
            if self.paused:
                continue
            for line in self.router.chains():
                inflight = max(len(w.seqs) for w in line)
                if not self.router.tests_on(line) or not self.router.testing and inflight:
                    continue  # switched off: one short test at a time, only to prove a new device
                if inflight >= depth(*self.router.line_ms(line), self.router.line_slots(line)):
                    continue
                tasks, topics = PROMPTS[random.choices(["en", "fr", "es"], weights=[6, 1, 1])[0]]
                size = PROBATION_TOKENS if not all(map(self.router.trusted, line)) else VALIDATION_TOKENS
                req = GenerateRequest(prompt=random.choice(tasks).format(random.choice(topics)),
                                      max_tokens=size, temperature=0.8)
                asyncio.create_task(self.quiet(self.run_request(req, organic=False, want=[w.uid for w in line])))

    @staticmethod
    async def quiet(coro):
        try:
            await coro
        except Exception:  # failures are already in the request log
            pass

    # ---- dashboard -----------------------------------------------------------------------------

    def operator(self, r: Request) -> bool:
        """Who may stop, plug or rewire the network: anyone on a simulation; on a real network, only someone at
        this computer, never a visitor who came through the public tunnel (it adds the headers below)."""
        local = r.client and r.client.host in ("127.0.0.1", "::1")
        return self.a.demo or bool(local and not {"cf-connecting-ip", "x-forwarded-for"} & set(r.headers))

    def snapshot(self, operator: bool = False) -> dict:
        now = time.time()
        chains = self.router.chains()
        where = {w: i for i, c in enumerate(chains) for w in c}
        listed = []
        speed = {w: 1000 / w.unit_ms for w in self.router.workers
                 if w.unit_ms and w.role in ("serve", "standby", "loading") and not self.score(w).banned}
        total_score = sum(s.score for s in self.scores.values()) or 1.0
        power = {}  # of all the machines of a key
        for w, v in speed.items():
            power[w.hotkey] = power.get(w.hotkey, 0.0) + v
        for w in self.router.workers:
            s = self.score(w)
            share = speed.get(w, 0.0) / power[w.hotkey] if w.hotkey in power else 1.0  # its part of what its key earns, as the map shows it
            listed.append({**w.describe(), "chain": where.get(w), "score": round(s.score, 2),
                            "audits_ok": s.audits_ok, "audits_failed": s.audits_failed, "banned": s.banned,
                            "wait_s": max(round(s.wait_until - now), 0),  # it left too often: until it gets a place again
                            "probation": max(PROBATION - s.streak, 0), "in_flight": len(w.seqs),
                            "pending": round(s.pending), "earned": round(s.earned), "right": round(s.left()),
                            "phone": w.hotkey in self.phones,
                            "busy_share": self.busy(w, now),
                            "pay_share": round(s.score / total_score * share, 4),
                            "compute_share": round(speed[w] / sum(speed.values()), 4) if w in speed else None,
                            "weight": self.onchain.get(s.uid), "incentive": self.incentive.get(s.uid)})
        relays = self.relays.live() if self.relays else []
        online = {w.hotkey for w in self.router.workers}.union(*(d["who"] for d in relays))
        for hk, s in self.scores.items():  # miners that left keep their score until it decays
            if hk not in online:
                listed.append({"name": s.name, "device": s.device, "uid": s.uid, "hotkey": hk, "role": "offline",
                                "score": round(s.score, 2), "audits_ok": s.audits_ok,
                                "audits_failed": s.audits_failed, "banned": s.banned,
                                "weight": self.onchain.get(s.uid), "incentive": self.incentive.get(s.uid)})
        recent = [t for t in self.tok_times if now - t < 5]
        by = {w.id: w for w in self.router.workers}
        # the plan, with the devices still loading their layers: how the lines form
        lines = [[{"uid": self.number(i), "l0": a, "l1": b,
                   "ready": (w := by.get(i)) is not None and w.role == "serve" and (w.shard["l0"], w.shard["l1"]) == (a, b)}
                  for i, a, b in line] for line in self.lines]
        return {
            "network": common.NETWORK, "netuid": self.netuid, "testnet_netuid": common.TESTNET_NETUID,
            "ui": max(int(p.stat().st_mtime) for p in STATIC.iterdir()),  # a page older than this reloads itself
            "host": os.environ.get("BLIN_HOST", ""), "lines": lines, "last_audit": self.last_audit, "validators": self.records.told(),
            "need_mib": round(shard_mib(self.prof, 0, self.prof["n_layer"], self.a.slots) + self.prof["overhead_mib"]),
            # the other models of the network, each at its own address, and this one
            "models": [{k: d[k] for k in ("name", "url", "machines", "lines", "busy", "tok_s")} for d in (self.standing(), *relays)] if relays else [],
            "main": self.reports.main if self.reports else None,
            "block": self.block, "model": self.a.model,
            "model_name": title(self.a.model), "quant": self.a.quant,
            "n_layer": self.prof["n_layer"], "wire": self.a.wire, "n_embd": self.prof["n_embd"],
            "validator": {"hotkey": self.hotkey, "uid": self.my_uid, "auditing": self.auditing,
                          "audit_rate": self.a.audit_rate, "probation": PROBATION, "slots": self.a.slots,
                          "demo": self.a.demo, "operator": operator, "testing": self.router.testing, "paused": self.paused,
                          "manual": self.manual is not None,
                          "lab": bool(self.a.lab)},
            "devices": listed, "curve": self.curve, "chains": [self.line_info(c) for c in chains],
            "requests": [r if operator else common.hidden(r) for r in list(self.requests)[:20]], "events": list(self.events)[-40:],
            "stats": {**self.totals, "tok_s": round(len(recent) / 5, 1), "weights_block": self.weights_block,
                      "uptime_s": round(now - self.started)},
        }

    @staticmethod
    def busy(w: Worker, now: float, window: float = 30.0) -> float:
        """Share of the last 30 s a device spent computing for its lines."""
        return round(min(sum(ms for t, ms in w.work if now - t < window) / 1000 / window, 1.0), 3)

    def line_info(self, line: list[Worker]) -> dict:
        c, L = self.router.line_ms(line)
        slots = self.router.line_slots(line)
        d = depth(c, L, slots)
        return {"uids": [w.uid for w in line], "ms": round(L, 1), "stage_ms": round(c, 1), "depth": d, "slots": slots,
                "in_flight": max(len(w.seqs) for w in line),
                "tok_s": round(min(d * 1000 / L, 1000 / c), 1)}

    def app(self) -> FastAPI:
        app = FastAPI(title="BLIN validator")

        @app.websocket("/ws")
        async def ws(ws: WebSocket):
            await self.miner_socket(ws)

        @app.get("/")
        def index():
            return FileResponse(STATIC / "index.html", headers=FRESH)

        @app.get("/static/{name}")
        def static(name: str):
            if name not in {p.name for p in STATIC.iterdir()}:
                raise HTTPException(404)
            return FileResponse(STATIC / name, headers=FRESH)

        @app.get("/api/identity")
        def identity():
            return {"hotkey": self.hotkey, "netuid": self.netuid, "model": self.a.model, "quant": self.a.quant}

        @app.get("/api/state")
        async def state(request: Request, me: str | None = None):  # on the event loop: a thread would read what requests are writing
            if me is None:
                return self.snapshot(self.operator(request))
            # a device asks for what concerns it: thousands may ask, each every few seconds
            if time.time() - self.seen_at > 1:
                self.seen, self.seen_at = {**self.snapshot(), "requests": list(self.requests)}, time.time()
            return common.around(self.seen, me)

        @app.websocket("/api/live")
        async def live(ws: WebSocket, every: float = 1.0):  # a phone on a mobile network takes fewer states
            op, every = self.operator(ws), min(max(every, 1.0), 30.0)
            q: asyncio.Queue = asyncio.Queue(maxsize=1000)
            await ws.accept()
            self.subs.add(q)
            gone, next_state = asyncio.create_task(ws.receive()), 0.0  # a viewer says nothing but that it leaves
            try:
                while not gone.done():
                    if time.time() >= next_state:
                        await ws.send_text(message("state", self.snapshot(op)))
                        next_state = time.time() + every
                    try:
                        kind, data = await asyncio.wait_for(q.get(), max(next_state - time.time(), 0.01))
                        await ws.send_text(message(kind, data if op else common.hidden(data)))
                    except TimeoutError:
                        pass
            except (WebSocketDisconnect, RuntimeError):
                pass
            finally:
                gone.cancel()
                self.subs.discard(q)

        def controls(request: Request):
            if not self.operator(request):
                raise HTTPException(403, "only the operator of this validator can do that, from its own computer")

        operator_only = [Depends(controls)]

        @app.post("/api/join")
        async def join(request: Request):
            return await self.join(request.headers, await request.body())

        @app.post("/api/key")
        async def key(request: Request):
            return self.key(request.headers, await request.body())

        # what another validator needs to check this one (blin/second.py)
        # shortcut: a relay only lists its own audits; gather them at the main one when a second validator checks several models
        def validator(request: Request, body: bytes = b"") -> str:
            """What a machine was sent is a part of what somebody asked: it is only shown to the validators of the subnet."""
            try:
                who = bt.http_auth.verify(request.headers, body, method=request.method, path=request.url.path, self_hotkey_ss58=self.hotkey,
                                          expected_crypto_type=SR25519).hotkey_ss58
            except bt.http_auth.AuthError as e:
                raise HTTPException(401, f"authentication failed: {e}") from e
            if who not in self.validators:
                raise HTTPException(403, "only for the validators of the subnet")
            return who

        @app.get("/api/audits")
        async def audits(since: int = 0):
            return self.records.after(since)

        def record(no: int) -> tuple:
            if (work := self.records.work(no)) is None:
                raise HTTPException(404, "this audit is no longer kept")
            return work

        @app.get("/api/audits/{no}")
        async def one_audit(no: int, request: Request):
            who, work = validator(request), record(no)
            self.records.show(who, no)
            return Response(await asyncio.to_thread(pack_work, work), media_type="application/octet-stream")

        @app.get("/api/audits/{no}/question")
        async def asked(no: int, request: Request):
            validator(request)
            return Response(await asyncio.to_thread(question, record(no)), media_type="application/octet-stream")

        @app.post("/api/audits/{no}/question")
        async def answered(no: int, request: Request):
            body = await request.body()
            who, work = validator(request, body), record(no)
            try:
                told, = unpack_work(body)
            except (ValueError, KeyError, TypeError, IndexError) as e:
                raise HTTPException(400, "not a result") from e
            return Response(await asyncio.to_thread(answers, work, self.records.prove(who, no, told)), media_type="application/octet-stream")

        @app.websocket("/api/council")
        async def council(ws: WebSocket):
            """What another validator tells the council."""
            try:
                who = bt.http_auth.verify(ws.headers, b"", method="GET", path="/api/council", self_hotkey_ss58=self.hotkey, expected_crypto_type=SR25519).hotkey_ss58
            except bt.http_auth.AuthError:
                who = None
            if not self.council or who not in self.council.members:
                return await ws.close(code=4003, reason="only for the validators of the subnet")
            await ws.accept()
            with contextlib.suppress(WebSocketDisconnect, ValueError), self.council.present(who):
                while True:
                    await self.council.hear(await ws.receive_text())

        @app.get("/api/share")
        def share(request: Request):
            """Our secrets for the next paydays, and those of the others, for a validator that has proved to us that it works."""
            who = validator(request)
            if not self.council:
                raise HTTPException(404, "this validator is alone")
            lacks = self.records.lacks(who, max(len(self.council.members) - 1, 1))
            return {"lacks": lacks, "shares": {} if lacks else self.council.shares}

        @app.get("/api/council")
        def decision():
            """The last decision, with the signatures that make it one."""
            return self.council and self.council.c.last

        @app.get("/api/paydays")
        async def paydays(request: Request):
            """The payday of this epoch, for the validators that check: who copies the weights of the others must not know it."""
            lacks = self.records.lacks(validator(request))
            known = self.epoch_no is not None and not lacks and (not self.council or len(self.council.members) < 2)
            return {"epoch": self.epoch_no, "lacks": lacks, "factors": self.paydays.now(self.epoch_no) if known else {}}

        @app.post("/api/audits/{no}")
        async def checked(no: int, request: Request):
            body = await request.body()
            who = validator(request, body)
            self.records.found(who, self.uids.get(who), no, bool(json.loads(body)["same"]))
            return {}

        @app.post("/api/relay")
        async def relay(request: Request):
            body = await request.body()
            try:
                who = bt.http_auth.verify(request.headers, body, method="POST", path="/api/relay", self_hotkey_ss58=self.hotkey, expected_crypto_type=SR25519)
            except bt.http_auth.AuthError as e:
                raise HTTPException(401, f"authentication failed: {e}") from e
            if who.hotkey_ss58 != self.hotkey or not self.relays:
                raise HTTPException(403, "only the relays of this validator report to it")
            return self.relays.report(json.loads(body))

        @app.post("/api/curve", dependencies=operator_only)
        async def curve(_: dict = Body()):
            if self.curve and not self.curve["done"]:
                raise HTTPException(409, "already measuring")
            asyncio.create_task(self.measure_curve())
            return {"ok": True}

        @app.post("/api/testing", dependencies=operator_only)
        async def testing(on: bool = Body(embed=True)):
            self.router.testing = on
            if on and self.manual is not None:
                self.compose(None)
            self.event(f"validator test requests switched {'on' if on else 'off'}")
            return {"on": on}

        @app.post("/api/lines", dependencies=operator_only)
        async def lines(lines: list[list[int]] | None = Body(embed=True)):
            self.compose(lines)
            return {"ok": True}

        @app.post("/api/pause", dependencies=operator_only)
        async def pause(on: bool = Body(embed=True)):
            self.paused = on
            self.event("network stopped: every device frees its memory" if on else "network started: devices load their layers")
            self.broken = True
            self.replan.set()
            return {"on": on}

        def lab(path: str, body=None):
            if not self.a.lab:
                raise HTTPException(404, "this network is not a simulation")
            req = urllib.request.Request(self.a.lab + path, None if body is None else json.dumps(body).encode(),
                                         {"content-type": "application/json"})
            try:
                return json.load(urllib.request.urlopen(req, timeout=300))
            except urllib.error.HTTPError as e:
                raise HTTPException(e.code, json.load(e).get("detail")) from e
            except OSError as e:
                raise HTTPException(502, f"the simulation lab does not answer: {e}") from e

        @app.get("/api/lab", dependencies=operator_only)
        def lab_list():
            return lab("/devices")

        @app.post("/api/lab", dependencies=operator_only)
        def lab_put(device: dict = Body()):  # checked by the lab
            return lab("/devices", device)

        @app.post("/api/lab/{name}/{action}", dependencies=operator_only)
        def lab_act(name: str, action: str, _: dict = Body()):  # a JSON body: other sites cannot send one
            return lab(f"/devices/{quote(name, safe='')}/{quote(action, safe='')}", {})

        def answer(req: ApiRequest, r: HTTPConnection, asked: str | None = None, check: bool = False, payer: str | None = None) -> asyncio.Queue:
            """Starts a request, for the one who asks through r: it ends if they leave. What happens to it comes in the queue,
            then None. asked: the digest of the question, for a receipt, which comes first. payer: the hotkey that pays for it."""
            if self.paused:
                raise HTTPException(409, "the network is stopped: start it first")
            miner, read, written, over, failed = self.asking(r), 0, 0, False, False
            payer = None if miner else payer
            operator, who = not miner and self.operator(r), miner or payer or api.client(r)
            if not operator:  # picking a line or running the whole model here are for tests
                req.line, req.compare = None, False
                self.limits.enter(who)
            q: asyncio.Queue = asyncio.Queue()
            try:
                receipt = self.receipts.open(asked, check) if asked else None
            except HTTPException:
                if not operator:
                    self.limits.leave(who, 0)
                raise
            if receipt:
                q.put_nowait(("receipt", receipt))

            def emit(kind, **d):
                nonlocal read, written  # tokens
                if "made" in d:
                    written += d["made"]
                else:
                    read += d.get("n", 0)
                q.put_nowait((kind, d))

            async def run():
                nonlocal over, failed
                try:
                    q.put_nowait(("done", await (self.ask_for(miner, req, emit, receipt) if miner else
                                                 self.run_request(req, organic=True, emit=emit, want=req.line, receipt=receipt))))
                    over = True
                    if req.compare:
                        q.put_nowait(("reference", await self.reference(req)))
                except Exception as e:
                    failed = not over
                    q.put_nowait(("error", {"message": str(getattr(e, "detail", e)) or type(e).__name__,
                                            "status": getattr(e, "status_code", 500)}))
                finally:
                    if receipt and not over:
                        self.receipts.drop(receipt)
                    if payer and not failed:  # who leaves in the middle pays for what was written
                        receipt.payer, receipt.price = payer, service.cost(self, read, written, check)
                        self.credits.settle(receipt)
                    if miner:  # a check costs as much as the answer: at worst, all of it is computed again
                        self.scores[miner].add_right(-(written + read / READ_PAID) * (1 + check))
                    if not operator:
                        self.limits.leave(who, 0 if payer else (read + written) * (1 + check))
                    gone.cancel()
                    q.put_nowait(None)

            task, gone = asyncio.create_task(run()), asyncio.create_task(r.receive())  # they say nothing more, but that they leave
            gone.add_done_callback(lambda _: task.cancel())
            return q

        def wanted(name: str):
            self.asked.setdefault(name, deque(maxlen=1000)).append(time.time())

        async def pays(r: Request) -> str | None:
            return await self.credits.payer(r) if self.credits and service.price(self) else None
        self.receipts.routes(app)
        service.add(app, self)
        api.add(app, self.a.model, lambda question, r, *paid: answer(ApiRequest(**question), r, *paid),
                lambda: self.relays.menu() if self.relays else {}, self.asleep if self.relays and self.council else dict, wanted, pays)

        @app.websocket("/api/generate")
        async def ask(ws: WebSocket):
            await ws.accept()
            with contextlib.suppress(WebSocketDisconnect, RuntimeError):  # they left
                try:
                    if len(text := await ws.receive_text()) > api.LARGEST:
                        raise HTTPException(413, "this question is too large")
                    q = answer(ApiRequest.model_validate_json(text), ws)
                    while (item := await q.get()) is not None:
                        await ws.send_text(message(*item))
                except ValidationError:
                    await ws.send_text(message("error", {"message": "this question is not valid"}))
                except HTTPException as e:
                    await ws.send_text(message("error", {"message": e.detail}))
                await ws.close()

        @app.post("/api/generate")
        async def generate(req: ApiRequest, request: Request):
            q = answer(req, request)

            async def gen():
                while (item := await q.get()) is not None:
                    yield sse(*item)

            return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

        return app

    async def start(self):
        await self.refresh()
        if self.my_uid is None:
            raise SystemExit(f"validator hotkey {self.hotkey} is not registered on subnet {self.netuid}")
        if not self.a.public_url and not self.reports:  # behind a tunnel, the address on chain is a name: no need for this one
            await self.serve_endpoint()
        if self.a.public_url and not self.reports:
            ok = await self.chain(lambda c: common.publish_url(c, self.wallet, self.a.public_url))
            self.event(f"public address {self.a.public_url} {'is' if ok else 'could NOT be written'} on chain")
        try:
            self.load_lines()  # now that they can come back
        except Exception as e:  # written by another version: the lines are made again
            self.lines, self.away = [], {}
            self.event(f"the last lines could not be read: {type(e).__name__} {e}", "warn")
        if self.votes and not self.a.demo and (self.path or not self.reports):
            self.council = Assembly(self)
            self.spawn(self.council.loop())
        for coro in ((self.reports or self.relays).loop(), self.chain_loop(), self.planner_loop(), self.synthetic_loop(), self.locate_loop(), self.receipts.loop(),
                     *(self.audit_loop() for _ in range(AHEAD))):
            self.spawn(coro)

    async def run(self):
        await self.start()
        self.event(f"validator uid {self.my_uid} on subnet {self.netuid}: dashboard on port {self.a.port}")
        self.http = self.app()
        config = uvicorn.Config(self.http, host=self.a.host, port=self.a.port, log_level="warning", ws_max_size=64 * 1024 * 1024,
                                ws_ping_interval=PING_S, ws_ping_timeout=SILENT_S,
                                ws_per_message_deflate=False,  # hidden states: 5 % smaller, for 70 times the work
                                timeout_graceful_shutdown=2)  # live feeds never end
        try:
            await uvicorn.Server(config).serve()
        finally:
            self.auditor.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wallet", default="validator")
    ap.add_argument("--hotkey", default="default")
    ap.add_argument("--model", default="qwen3.5-0.8b", help="a name of our list or any GGUF of Hugging Face, owner/repository/file.gguf "
                                                            "(the first file, if it is in several)")
    ap.add_argument("--quant", default="Q8_0", help="for a model of our list, the weights that every miner serves (8-bit: 99 %% agreement)")
    ap.add_argument("--wire", default="float16", choices=["float16", "float32"])
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--external-ip", help="address published on chain (default: this machine's)")
    ap.add_argument("--external-port", type=int)
    ap.add_argument("--public-url", help="https address of this validator (a tunnel), written on chain for the miners")
    ap.add_argument("--main", metavar="URL", help="run another model for the validator at this address, with the same hotkey: it sends "
                                                  "machines here, and pays them for their work (blin/relays.py)")
    ap.add_argument("--sponsor", metavar="WALLET", help="register the phones that ask to join, paid by this wallet "
                                                       "(test networks only, see blin/devices.py)")
    ap.add_argument("--epoch", type=float, default=30, help="minimum seconds between weight updates (the "
                                                            "chain's rate limit applies on top)")
    ap.add_argument("--audit-rate", type=float, default=0.3, help="audits of paid miners per completed request, at "
                                                                 "most (miners on probation: as many as it takes)")
    ap.add_argument("--ban", type=float, default=600, help="seconds a cheater is excluded, doubled at each new failure")
    ap.add_argument("--slots", type=int, default=SLOTS, help="requests a line carries at once, at least")
    ap.add_argument("--demo", action="store_true", help="let dashboard users pick a line and compare with the "
                                                       "whole model run here")
    ap.add_argument("--tests", choices=["on", "off"], default="on", help="with --demo: start without the validator's "
                                                                       "own requests, but those that prove new devices")
    ap.add_argument("--lab", help="with --demo: URL of the simulation's controls (blin/lab.py)")
    ap.add_argument("--audit-threads", type=int, default=2)
    ap.add_argument("--without", default="", help="switch optimizations off, to measure what they bring, separated by "
                                                  f"commas: {', '.join(OPTIMIZATIONS)}")
    a = ap.parse_args()
    a.model, a.quant = pinned(a.model, a.quant)
    asyncio.run(Validator(a).run())


if __name__ == "__main__":
    main()
