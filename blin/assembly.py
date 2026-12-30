"""A validator among the others: it takes part in the council (blin/council.py), and does what the council decides.

    it says         what it measured of the machines that are connected to it, and which ones it caught
    it hears        what the others say, over a connection to each of them, with its hotkey as proof
    it applies      the last decision: for each line, its own places, for its own users, its own tests and its own audits

    it is paid for  its work: it computes again some audits of each of the others, which then give it their secret for the next payday (trade)

Nothing else is shared. A validator that stops takes nothing with it but the questions it was carrying: the others have the same plan, the same
machines and their own places on every line. One that has been away for AWAY_S no longer counts, until it is back.
"""

import asyncio
import contextlib
import hashlib
import hmac
import json
import random
import secrets
import time
import urllib.parse
import urllib.request
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from multiprocessing import get_context

import bittensor as bt
import websockets

from blin import common
from blin.council import Council, decide, digest, orders, roster, told
from blin.paydays import TURN, together
from blin.planner import SEARCH_MAX
from blin.seats import signed
from blin.second import frame, unpack_work, whole
from blin.wire import PING_S, SILENT_S

TICK_S, MEMBERS_S, TRADE_S = 0.5, 300, 5
AWAY_S = 600  # as for the machines (blin/miner.py)
EVERY, RECENT = 5, 15  # the draws come from the hash of one block in five, among the last ones: whoever proposes has little to choose from


class Assembly:
    def __init__(self, v):
        self.v, self.net = v, str(v.netuid) + (f"/{v.a.model}" if v.path else "")
        self.c = Council(self.net, v.hotkey, lambda data: v.wallet.hotkey.sign(data).hex(), signed, self.plan)
        self.c.seed = lambda block: self.hashes.get(block) if v.block and block % EVERY == 0 and v.block - RECENT <= block <= v.block + EVERY else None
        self.thread, self.pool = ThreadPoolExecutor(1), None  # everything of the council happens there, one thing after the other
        self.hashes: dict[int, str] = {}
        self.members: dict[str, tuple[str, int]] = {}  # hotkey -> (address, stake), on chain
        self.there: dict[str, int] = {}  # hotkey -> its connections to us
        self.away: dict[str, float] = {}  # hotkey -> since when it has none
        self.out: dict[str, asyncio.Queue] = {}  # what leaves for each of the others
        self.start = time.time()
        self.done, self.orders, self.want, self.share = None, {}, {}, {}  # the decision applied; and of each machine: its order, its layers for us, our share
        self.fetching: set[str] = set()  # machines that download what they will hold: they go on with their present work meanwhile
        self.agreed: dict = {}  # the machines as the council sees them
        file = v.scores_file and v.scores_file.with_name(v.scores_file.name.replace("scores", "secret"))
        if file and not file.exists():
            file.write_text(secrets.token_hex(32))
            file.chmod(0o600)
        self.secret = (file.read_text() if file else secrets.token_hex(32)).encode()
        self.shares: dict[str, dict[str, str]] = {}  # epoch -> validator -> its secret for the payday, as far as we have it
        self.seen_audits: dict[str, tuple[str, int]] = {}  # validator -> (its last start, the last audit of it that we have looked at)
        self.checked = {"agreed": 0, "not": 0}  # audits of the others that we computed again

    # ---- 1. in the thread of the council ------------------------------------------------------------------------------------------------

    def plan(self, last, height, said, stakes, seed) -> dict:
        args = last, height, said, stakes, seed, self.v.prof, self.v.a.slots, self.v.menu
        if max((len(s["machines"]) for s in said.values()), default=0) <= SEARCH_MAX:
            return decide(*args)
        self.pool = self.pool or ProcessPoolExecutor(1, get_context("spawn"))  # a large plan takes seconds: the requests go on meanwhile
        return self.pool.submit(decide, *args).result()

    def turn(self, stakes: dict, near: dict, machines: dict, pay: dict | None, models: dict) -> list:
        c, now = self.c, time.time()
        c.stakes, c.near, c.block = stakes, near, max((b for b in self.hashes if c.seed(b)), default=0)
        return c.see(machines, pay, now, models) + c.tick(now)

    # ---- 2. with the others ------------------------------------------------------------------------------------------------------------

    def live(self) -> dict[str, int]:
        """The stakes that count: of the validators that have not been silent for long."""
        now = time.time()
        return {hk: stake for hk, (_, stake) in self.members.items()
                if hk == self.v.hotkey or self.there.get(hk) or now - self.away.get(hk, self.start) < AWAY_S}

    def post(self, some: list):
        for to, m in some:
            text = json.dumps(m, separators=(",", ":"))
            for hk in list(self.out) if to is None else [to] if to in self.out else []:
                self.out[hk].put_nowait(text)

    async def carry(self, hk: str):
        """Our connection to another validator: what we have to tell it leaves there."""
        queue = self.out[hk]
        while hk in self.members:
            try:
                h = bt.http_auth.sign(self.v.wallet, method="GET", path="/api/council", receiver_ss58=hk)
                async with websockets.connect(self.members[hk][0].replace("http", "ws", 1) + "/api/council", additional_headers=h, compression=None, open_timeout=10,
                                              ping_interval=PING_S, ping_timeout=SILENT_S) as ws:
                    while not queue.empty():  # what it missed is old by now
                        queue.get_nowait()
                    self.c.sent = -1e9, None  # say again what we see
                    while True:
                        await ws.send(await queue.get())
            except (OSError, TimeoutError, websockets.WebSocketException):
                await asyncio.sleep(5)
                while not queue.empty():  # or it grows for as long as that one is away
                    queue.get_nowait()
        self.out.pop(hk, None)

    @contextlib.contextmanager
    def present(self, who: str):
        self.there[who] = self.there.get(who, 0) + 1
        try:
            yield
        finally:
            self.there[who] -= 1
            self.away[who] = time.time()

    async def hear(self, text: str):
        m = json.loads(text)
        if type(m) is not dict:
            return
        if m.get("kind") == "propose" and type(b := m.get("block")) is int:
            await self.block(b)
        self.post(await self.run(self.c.hear, m, time.time()))

    def run(self, fn, *args):
        return asyncio.get_running_loop().run_in_executor(self.thread, fn, *args)

    async def block(self, b: int):
        """The hash of a recent block."""
        if b not in self.hashes and b % EVERY == 0 and self.v.block and abs(b - self.v.block) <= RECENT:
            self.hashes = {n: h for n, h in self.hashes.items() if n > b - 100} | {b: await self.v.chain(lambda c: common.block_hash(c, b))}

    # ---- the paydays (blin/paydays.py) --------------------------------------------------------------------------------------------------

    def pay(self) -> dict | None:
        """Our word about the pay: what each machine did in the last turn, the digest of our next secrets, those of the others that we have,
        and what was paid in the last epochs."""
        epoch, v = self.v.epoch_no, self.v
        if epoch is None:
            return None
        self.shares = {e: some for e, some in self.shares.items() if int(e) >= epoch - TURN}
        for e in (str(epoch), str(epoch + 1)):
            self.shares.setdefault(e, {})[v.hotkey] = hmac.new(self.secret, f"{self.net} {e}".encode(), hashlib.sha256).hexdigest()
        paid = {e: parts[0] for e in map(str, range(epoch // TURN * TURN, epoch)) if (parts := self.draw(int(e)))}
        return {"epoch": epoch, "work": {hk: round(1000 * s.due) for hk, s in v.scores.items() if s.due > 0 and not s.banned},
                "mark": {e: hashlib.sha256(self.shares[e][v.hotkey].encode()).hexdigest() for e in (str(epoch), str(epoch + 1))},
                "has": {e: sorted(self.shares[e]) for e in (str(epoch), str(epoch + 1))}, "paid": paid}

    def draw(self, epoch: int) -> tuple[list[int], dict[str, float]] | None:
        """What this epoch pays, if we have the secrets that count, and know what the ones before it paid."""
        pay = self.c.last and self.c.last["body"]["pay"]
        if not pay or pay["turn"] != epoch // TURN or epoch % TURN < pay["since"] or not (keys := pay["keys"].get(str(epoch))):
            return None
        paid = dict(pay["paid"])
        for e in range(pay["turn"] * TURN + pay["since"], epoch):
            if str(e) not in paid:  # not written down yet: the same secrets say it
                if not (before := self.draw(e)):
                    return None
                paid[str(e)] = before[0]
        have = self.shares.get(str(epoch), {})
        return together({**pay, "paid": paid}, epoch, [have[by] for by in keys]) if all(by in have for by in keys) else None

    def payday(self) -> dict[str, float] | None:
        """What each machine is to be paid in this epoch, for the chain. None: the council has not said yet."""
        pay, epoch = self.c.last and self.c.last["body"]["pay"], self.v.epoch_no
        if not pay or not pay["due"] or epoch is None or pay["turn"] != epoch // TURN:
            return None
        drawn = self.draw(epoch)
        return {hk: x * (drawn[1][hk] if drawn else 1.0) for hk, x in pay["due"].items()}

    def ask(self, hk: str, path: str, body: bytes | None = None) -> bytes:
        method = "GET" if body is None else "POST"
        url = self.members[hk][0] + path
        h = bt.http_auth.sign(self.v.wallet, body=body or b"", method=method, path=urllib.parse.urlsplit(url).path, receiver_ss58=hk)
        r = urllib.request.Request(url, body, {**h, "User-Agent": "BLIN", "Content-Type": "application/json"}, method=method)
        return urllib.request.urlopen(r, timeout=60).read()

    async def trade(self):
        """Gets the secrets of the others: each one gives its own to whoever has computed enough of its audits again."""
        turn = 0
        while True:
            await asyncio.sleep(TRADE_S)
            others, epoch = sorted(hk for hk in self.members if hk != self.v.hotkey and self.there.get(hk)), self.v.epoch_no
            if not others or epoch is None:
                continue
            turn += 1
            hk = others[turn % len(others)]
            try:
                if self.v.path:  # the secrets are those of the main network
                    if random.random() < 0.1:
                        await self.check(hk)
                    continue
                d = json.loads(await asyncio.to_thread(self.ask, hk, "/api/share"))
                marks = {by: m["pay"]["mark"] for by, m in self.c.said.items() if m.get("pay")}
                for e in (str(epoch), str(epoch + 1)):
                    for by, secret in d["shares"].get(e, {}).items():
                        if hashlib.sha256(secret.encode()).hexdigest() == marks.get(by, {}).get(e):
                            self.shares.setdefault(e, {})[by] = secret
                if d["lacks"] or random.random() < 0.1:  # and now and then, for the sake of it
                    await self.check(hk)
            except Exception as e:  # it is away for a moment, or older than the council
                if turn % 60 < len(others):
                    self.v.event(f"nothing from the validator {hk[:8]}: {type(e).__name__} {e}", "warn")

    async def check(self, hk: str):
        """Computes one of the audits of another validator again: first what we find, then what the machine had answered, and what it said of it."""
        boot, last = self.seen_audits.get(hk, ("", 0))
        d = json.loads(await asyncio.to_thread(self.ask, hk, f"/api/audits?since={last}"))
        if d["boot"] != boot:
            last, d = 0, json.loads(await asyncio.to_thread(self.ask, hk, "/api/audits?since=0"))
        some = [one for one in d["audits"] if one["blind"]]
        if not some:
            return
        one, v = random.choice(some[-20:]), self.v
        self.seen_audits[hk] = d["boot"], one["no"]
        asked = unpack_work(await asyncio.to_thread(self.ask, hk, f"/api/audits/{one['no']}/question"))
        mine, _ = await v.computing(v.auditor.told, *asked)
        work = whole(asked, unpack_work(await asyncio.to_thread(self.ask, hk, f"/api/audits/{one['no']}/question", frame([mine]))))
        ok, why, seen = await v.computing(v.auditor.replay, *work)
        same = (one["status"] == "pass") == ok or one["status"] == "doubt" and "light" in seen
        self.checked["agreed" if same else "not"] += 1
        if not same:
            v.event(f"NOT AGREED: the validator {hk[:8]} says {one['status']} of {one['name']}, we find: {why}", "warn")
        await asyncio.to_thread(self.ask, hk, f"/api/audits/{one['no']}", json.dumps({"same": same}).encode())

    async def loop(self):
        looked = 0.0
        self.v.spawn(self.trade())
        while True:
            try:
                if self.v.path or time.time() - looked > (MEMBERS_S if self.members else 15):
                    looked = time.time()
                    self.members = {hk: (url + self.v.path, stake) for hk, (url, stake) in self.v.parent.council.members.items()} if self.v.path else (
                        await self.v.chain(lambda c: common.members(c, self.v.netuid)))
                    for hk in self.members.keys() - self.out.keys() - {self.v.hotkey}:
                        self.out[hk] = asyncio.Queue()
                        self.v.spawn(self.carry(hk))
                if self.v.hotkey in self.members:
                    await self.block((self.v.block or 0) // EVERY * EVERY)
                    self.post(await self.run(self.turn, self.live(), {hk: s for hk, (_, s) in self.members.items() if self.there.get(hk)}, self.seen(),
                                             None if self.v.path else self.pay(), self.v.models()))
                    self.apply()
            except Exception as e:  # the chain may be away: what is decided stays
                self.v.event(f"council: {type(e).__name__} {e}", "warn")
                await asyncio.sleep(5)
            await asyncio.sleep(TICK_S)

    # ---- 3. what we see, and what we do ------------------------------------------------------------------------------------------------

    def seen(self) -> dict[str, dict | None]:
        """The machines that are connected to us, as we measured them. None: caught cheating."""
        v, out = self.v, {}
        for w in v.router.workers:
            if v.score(w).banned:
                out[w.id] = None
            elif w.unit_ms is not None and w.role in ("serve", "standby", "loading"):
                out[w.id] = told(v.router.device(w))
        return out

    def adopt(self, w) -> bool:
        """A machine that has a place is not taken away from it to be measured: we go by what most of the stake measured, then by its passes."""
        if not self.done or not any(w.id == id for line in self.v.lines for id, _, _ in line) or not (d := self.agreed.get(w.id)):
            return False
        layer = w.timing.usual("mtp" in self.v.router.on, 3 if self.v.a.slots > 1 else 1)[0]
        w.unit_ms = w.floor_ms = d.unit_ms * w.timing.unit_ms / layer
        w.base_ms = w.rtt_ms = d.rtt_ms
        w.up_ms, w.load_ms, w.at, w.slow = d.kb_ms, d.mib_ms, d.at, 1.0
        w.addr = w.addr if d.port else None
        return True

    def apply(self):
        """Gives each machine the place that the last decision says, for what is ours of it."""
        v, done = self.v, self.c.last
        if done is None:
            return
        if done is not self.done:
            first, self.done, body = self.done is None, done, done["body"]
            self.orders = orders(self.net, done)
            self.agreed = {d.id: d for d in roster(self.c.fresh(time.time()), self.c.stakes, "")}  # shortcut: measures of this moment; ask for those of the vote if it is a problem
            ours = [(line, line["seats"][v.hotkey][1]) for line in body["lines"] if v.hotkey in line["seats"]]
            self.want = {id: (a, b, many) for line, many in ours for id, a, b in line["parts"]}
            self.share = {id: many / line["slots"] for line, many in ours for id, *_ in line["parts"]}
            was, v.lines = v.lines, [[(id, a, b) for id, a, b in line["parts"]] for line in body["lines"]]
            if self.v.menu:
                self.v.keep_awake(set(body["awake"]))
            if first or was != v.lines:
                v.event(f"the council decided (no {done['head']['height']}, {len(done['votes'])} validators signed): {len(body['lines'])} line(s), "
                        f"{len(body['idle'])} machine(s) without work, places for us on {len(ours)}", "plan")
        line_of = {id: i for i, line in enumerate(v.lines) for id, _, _ in line}
        for w in v.router.workers:
            if w.line != line_of.get(w.id):
                w.line = line_of.get(w.id)
            if w.role not in ("serve", "standby") or w.unit_ms is None or w.id in self.fetching:
                continue
            want, w.share = self.want.get(w.id), self.share.get(w.id, 1.0)
            if (to := done["body"]["go"].get(w.id)) and w.leaf != (leaf := digest(self.orders[w.id]["leaf"])):  # another model needs it
                w.leaf = leaf
                v.event(f"{w.name} goes to {to[0] or 'the main network'}", "leave", uid=w.uid)
                if w.hello.get("moves"):  # it works for us alone, and goes where we say
                    v.send_away({w.id: v.home + (f"/m/{to[0]}" if to[0] else "")})
                else:
                    w.role = "loading"
                    asyncio.create_task(v.reassign(w, None))
                continue
            if want is None and w.shard is None or want and w.shard and w.leaf == digest(self.orders[w.id]["leaf"]):
                continue
            if want and w.shard and want[:2] != (w.shard["l0"], w.shard["l1"]) and w.hello.get("partial") and w.fetched != want[:2]:
                self.fetching.add(w.id)
                asyncio.create_task(self.fetch(w, want))
                continue
            w.role, w.leaf = "loading", want and digest(self.orders[w.id]["leaf"])
            asyncio.create_task(v.reassign(w, want))

    async def fetch(self, w, want):
        """It downloads its next layers while it goes on with those it has."""
        try:
            await self.v.fetch(w, want)
        except Exception as e:
            self.v.event(f"{w.name} could not download its next layers yet: {e}", "warn", uid=w.uid)
        finally:
            w.fetched = want[:2]
            self.fetching.discard(w.id)

    def order(self, w, l0, l1, slots) -> dict:
        """What proves to a machine that the council gave it these layers, or sent it to another model."""
        order = self.orders.get(w.id)
        return {"order": order} if order and ("go" in order["leaf"] if l0 is None else self.want.get(w.id) == (l0, l1, slots)) else {}
