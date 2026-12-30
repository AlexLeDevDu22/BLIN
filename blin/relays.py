"""One network, several models. Each model has its relay: a validator program with its own machines, lines, audits and queue, on the
same computer or near other machines. The first one, whose address is on chain, is the main one:

    machine  > main          "here I am"             it answers: work here, or go to that relay (place)
    relay    > main          every few seconds       the work it has checked, whom it caught, how busy it is; main tells it whom to
                                                     ban too, and which machines to send elsewhere (Relays.report)
    client   > main          a question for a model  main answers with the address of the relay that runs it

Main alone writes the weights, for all the work. A layer of one model is not worth a layer of another: work is counted in bytes that
a machine has to read for it (price), so that the same machine earns about the same whatever it is given.

Relays belong to one operator: they sign with the validator's own key, and a machine checks it wherever it is sent.
"""
import asyncio
import json
import secrets
import statistics
import time
import urllib.request

import bittensor as bt

from blin.timing import Timing

REPORT_S = 10  # a relay reports to the main one this often
LOST_S = 4 * REPORT_S  # a relay that says nothing for so long gets no more machines, nor questions
ROOM = 1.3  # memory gathered for the first line of a model, in times what it needs: machines are never cut to size
BUSIER = 0.3  # places taken by users: a machine goes where this share more of them is taken, once settled
SETTLED_S = 3600  # a machine that serves is not sent away before that: it has just downloaded its layers
CALM = 0.02  # how much each report moves the number of users it goes by: a busy moment moves nobody
SHARE = 1 / 20  # of a model: a machine that cannot hold so much would make its lines too long
MOVED = 4002  # why a connection is closed: its machine goes to another relay


def price(prof: dict) -> float:
    """What a layer costs a machine for one word on a full line, in MiB read from its memory: words computed together share most of
    what is read in a model that reads all its weights, and little in a mixture of experts."""
    like = Timing("moe" if prof["moe"] else "gpu")
    return statistics.mean(prof["reads_mib"]) * like.usual(bool(prof["head_ctx_mib"]), 3)[0] / like.unit_ms


def place(mem_mib: float, networks: list[dict], now: int | None = None) -> int | None:
    """Which model a machine is for. Each model first gets the memory of a line, in the order they are given; then the machines go where
    the most people wait, or where the model has the fewest copies. now: the one it works for, which it leaves only for a clear reason.
    None: it is too small for all of them."""
    fits = [i for i, n in enumerate(networks) if mem_mib >= n["least_mib"]]
    copies = lambda i: networks[i]["mib"] / networks[i]["need_mib"]
    for i in fits:
        if not networks[i]["lines"] and copies(i) < ROOM:
            return i
    if now in fits:
        fits = [now] + [i for i in fits if networks[i]["busy"] >= networks[now]["busy"] + BUSIER]
    return max(fits, key=lambda i: (round(networks[i]["busy"], 1), -copies(i)), default=None)


class Relays:
    """What the main validator knows of the others."""

    def __init__(self, v):
        self.v, self.of, self.counted, self.sent = v, {}, {}, {}

    def live(self) -> list[dict]:
        return [d for d in self.of.values() if time.time() - d["t"] < LOST_S]

    def networks(self) -> list[dict]:
        return [self.v.standing(), *self.live()]

    def menu(self) -> dict[str, str]:
        """The other models, and where they run."""
        # shortcut: two relays of one model share its machines, not its users; send users to the nearest one with several regions
        return {d["model"]: d["url"] for d in self.live() if d["model"] != self.v.a.model}

    def home(self, id: str, mem_mib: float) -> str | None:
        """Where a machine that arrives goes: the address of a relay, None to stay here."""
        networks = self.networks()
        i = place(mem_mib, networks)
        self.sent[id] = time.time()
        if not i:
            return None
        networks[i]["mib"] += mem_mib  # the next ones to arrive must know, before the relay says it
        return networks[i]["url"]

    def moves(self, spare: dict[str, tuple[float, bool]], here: str) -> dict[str, str]:
        """Which of the machines that a network can do without go to another one, and where. spare: their memory, and whether they
        serve. here: its address."""
        networks, out = self.networks(), {}
        now = next((i for i, n in enumerate(networks) if n["url"] == here), None)
        for id, (mib, serves) in spare.items():
            if now is None or serves and time.time() - self.sent.get(id, 0.0) < SETTLED_S * (not self.v.a.demo):
                continue
            if (i := place(mib, networks, now)) not in (None, now):
                networks[i]["mib"] += mib
                networks[now]["mib"] -= mib
                self.sent[id], out[id] = time.time(), networks[i]["url"]
        return out

    def report(self, d: dict) -> dict:
        """What a relay says, and what it has to do. The same work is never counted twice: until its report is answered, a relay sends
        the same one again."""
        if d["no"] > self.counted.get(d["boot"], 0):
            self.counted[d["boot"]] = d["no"]
            unit = price(self.v.prof)
            for hk, work in d["work"].items():
                if not (s := self.v.known(hk)).banned:
                    s.release(work / unit)
        for hk, (until, failed) in d["bans"].items():
            self.v.ban(hk, until, failed)
        if new := d["url"] not in self.of or time.time() - self.of[d["url"]]["t"] > LOST_S:
            self.v.event(f"a relay serves {d['name']} at {d['url']}", "join")
        self.of[d["url"]] = {k: d[k] for k in ("url", "model", "name", "machines", "lines", "mib", "need_mib", "least_mib", "busy", "tok_s")} | {
            "t": time.time(), "who": set(d["who"])}
        return {"bans": self.v.bans(), "phones": self.v.phones, "go": {} if new or self.v.council else self.moves(d["spare"], d["url"])}

    async def loop(self):
        while True:
            await asyncio.sleep(REPORT_S)
            self.v.look()
            if self.live() and not self.v.council:  # with the others, the council says who goes where (blin/council.py, share_out)
                self.v.send_away(self.moves(self.v.spare(), self.v.url))


class Report:
    """What a relay says to the main validator."""

    def __init__(self, v, main: str):
        self.v, self.main, self.boot = v, main.rstrip("/"), secrets.token_hex(8)
        self.no, self.work, self.waits = 0, {}, None  # reports sent; work to tell; what the last one told, until it is answered

    def add(self, hotkey: str, work: float):
        self.work[hotkey] = self.work.get(hotkey, 0.0) + work * price(self.v.prof)

    def next(self) -> dict:
        if self.waits is None:
            self.no, self.waits, self.work = self.no + 1, self.work, {}
        return {**self.v.standing(), "boot": self.boot, "no": self.no, "work": self.waits, "bans": self.v.bans(),
                "spare": self.v.spare(), "who": [w.hotkey for w in self.v.router.workers]}

    def send(self, report: dict) -> dict:
        body = json.dumps(report).encode()
        h = bt.http_auth.sign(self.v.wallet, body=body, method="POST", path="/api/relay", receiver_ss58=self.v.hotkey)
        r = urllib.request.Request(f"{self.main}/api/relay", body, {**h, "User-Agent": "BLIN", "Content-Type": "application/json"})
        return json.load(urllib.request.urlopen(r, timeout=20))

    async def loop(self):
        silent = False
        while True:
            self.v.look()
            try:
                told = await asyncio.to_thread(self.send, self.next())
                self.waits, silent = None, False
                self.v.phones |= told["phones"]  # who signs with another kind of key
                for hk, (until, failed) in told["bans"].items():
                    self.v.ban(hk, until, failed)
                self.v.send_away(told["go"])
            except Exception as e:  # its work waits for the main one to come back
                if not silent:
                    self.v.event(f"the main validator does not answer: {type(e).__name__} {e}", "warn")
                silent = True
            await asyncio.sleep(REPORT_S)
