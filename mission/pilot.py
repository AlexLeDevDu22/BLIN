"""The pilot of a mission: one command on one computer, and everything else happens by itself (mission/README.md).

    uv run python -m mission.pilot            waits for the computers, measures, chooses the models, runs the tests, notes everything, then cleans
    uv run python -m mission.pilot clean      only asks the computers that are still there to remove everything

It runs no part of the model. It says to each computer what to do (mission/agent.py), one of them being the validator (mission/chief.py)."""

import argparse
import asyncio
import base64
import contextlib
import json
import os
import secrets
import select
import shutil
import socket
import statistics
import subprocess
import sys
import termios
import time
import traceback
import tty
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from rich.columns import Columns
from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from mission import ladder, screen, wire
from mission.agent import local_ip

ROOT = Path(__file__).resolve().parent.parent
HOME = Path(os.environ.get("BLIN_MISSION", ROOT / ".localnet/mission"))
DOORS = "/opt/blin/public/m"  # on the server of the site, which leads there what comes to /mission and to /chief (site/Caddyfile)
SSH = ("-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=3")
GONE_S = 60  # without news, a computer is away: one that downloads at full speed may be late
SETTLE_S = 180  # without a new computer, the mission starts: time to walk from one to the next. Enter does not wait
WARM_MIB = 800  # what each lends to the small model: little, so that three of them are needed to hold it
SHARE = 0.96  # of the free memory of a computer that the choice of a model counts on: it changes while it works


def code() -> str:
    f = HOME / "code"
    if not f.exists():
        HOME.mkdir(parents=True, exist_ok=True)
        f.write_text(secrets.token_hex(10) + "\n")
        f.chmod(0o600)
    return f.read_text().strip()


class Machine:
    def __init__(self, no: int):
        self.no, self.d, self.t, self.orders, self.sent, self.clean = no, {}, 0.0, [], 0, None

    @property
    def here(self) -> bool:
        return time.time() - self.t < GONE_S and self.clean is None

    @property
    def ready(self) -> bool:
        return self.here and bool(self.d.get("facts"))

    @property
    def name(self) -> str:
        return (self.d.get("facts") or {}).get("host") or f"PC {self.no}"

    def calls(self, who: str) -> bool:
        """Can it call this other computer, or the pilot, without going out of the building?"""
        return (self.d.get("reach") or {}).get(who) is not None

    @property
    def mib(self) -> float:
        return min(self.d.get("free_mib", 0) * SHARE, self.d.get("disk_mib", 0) - 1000)

    @property
    def disk(self) -> float:
        """GB for a model, if it is the validator."""
        return self.d.get("disk_mib", 0) * 2**20 / 1e9 - 4  # what stays free (blin/weights.py), and the small model


class Pilot:
    def __init__(self, a):
        self.a, self.code = a, code()
        self.machines: dict[str, Machine] = {}
        self.dir = HOME / time.strftime("%Y-%m-%d_%Hh%M")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.log_file = (self.dir / "log.txt").open("a")
        self.t0, self.title, self.detail = time.time(), "Waiting for the computers", "Plug the key in each computer and start the script."
        self.events, self.steps = deque(maxlen=200), deque(maxlen=60)
        self.live, self.question, self.answer, self.crowd = {}, "", "", []
        self.results, self.stage, self.chief, self.hotkey, self.up = [], None, None, None, None
        self.last_result = None
        self.speeds, self.ssh, self.keys = {}, None, deque()
        self.gb_s, self.pace = 0.05, deque(maxlen=20)  # what they download together: measured at the start, then what is seen
        self.ask_now, self.plan_text = "", ""
        self.need: dict = {}
        self.disk = None  # GB free on the validator, once it is chosen
        self.menu: list[dict] = []  # every model, and what the computers that are here can do with it
        self.phones: list[str] = []
        self.host = (HOME / "host").read_text().strip() if (HOME / "host").exists() and not a.local else ""  # the server of the site, for ssh
        self.public = a.chief_at or (wire.CHIEF if self.host else f"http://PILOT:{a.port + 1}")  # of the validator, for those that cannot call it: this computer
        self.direct, self.calls = True, asyncio.Queue()  # does this computer reach the validator? If not, the calls of the validator that wait here

    # ---- the computers ------------------------------------------------------------------------

    def say(self, text: str, step=False):
        self.events.append((time.time(), text))
        if step:
            self.steps.append((time.time(), text))
        self.log_file.write(f"{time.strftime('%H:%M:%S')}  {text}\n")
        self.log_file.flush()
        if self.a.plain:
            print(f"{time.strftime('%H:%M:%S')}  {text}", flush=True)

    def order(self, m: Machine, op: str, **d):
        m.sent += 1
        m.orders.append({"op": op, "no": m.sent, **d})

    def hear(self, d: dict) -> dict:
        m = self.machines.get(d["id"])
        if not m:
            m = self.machines[d["id"]] = Machine(len(self.machines) + 1)
            if d.get("done"):  # it obeyed a pilot before this one
                m.sent = d["done"]
                self.order(m, "idle")
        if "clean" in d:
            m.clean, m.t = d["clean"], time.time()
            self.say(f"{m.name}: " + ("everything is removed" if d["clean"] else d["doing"]))
            return {"orders": []}
        new = not m.d.get("facts") and d.get("facts")
        m.d, m.t = {k: v for k, v in d.items() if k != "said"}, time.time()
        if new:
            f = d["facts"]
            self.say(f"{m.name} is here: {f['cpu']}, {f['cores']} cores, {f['ram_mib'] / 1024:.0f} GB of memory" + (f", {f['gpu'][0]}" if f["gpu"] else ""))
        m.orders = [o for o in m.orders if o["no"] > d.get("done", 0)]
        for line in d.get("said", []):
            with contextlib.suppress(ValueError, KeyError):
                self.told(m, json.loads(line[1:]))
        return {"orders": m.orders, "news": self.news()}

    def news(self) -> dict:
        """What each computer shows (mission/screen.py)."""
        def state(m):
            doing = m.d.get("doing", "")
            return "away" if not m.here else "chief" if m is self.chief and self.stage else "work" if doing in ("computing", "cheating on purpose") else "load" if m.d.get("layers") else "here"
        crowd = [m for m in self.machines.values() if m.d.get("facts") and m.clean is None]
        s = time.time() - self.t0
        news = {"machines": len(self.here()), "gb": round(sum(m.d.get("free_mib", 0) for m in crowd if m.here) / 1024), "crowd": [[m.name, state(m)] for m in crowd],
                "title": self.title, "clock": f"{s // 60:.0f} min {s % 60:02.0f} s"}
        if self.stage:
            return news | {"model": self.stage["name"], "params_b": self.stage["params_b"], "question": self.question[:200], "answer": self.answer[-600:],
                           **{k: self.live[k] for k in ("tok_s", "n_layer", "lines", "audits", "caught") if k in self.live}}
        return news | {"menu": [{k: x.get(k) for k in ("name", "params_b", "gb", "lines", "minutes", "why", "state")} for x in self.menu]}

    def here(self) -> list[Machine]:
        return [m for m in self.machines.values() if m.here]

    def by_key(self, key: str) -> Machine | None:
        return next((m for m in self.machines.values() if m.d.get("key") == key), None)

    def told(self, m: Machine, d: dict):
        """What the validator says."""
        kind = d.pop("kind")
        if m is not self.chief:
            return
        if kind == "state":
            self.live = d
        elif kind == "event":
            self.say(f"validator: {d['text']}") if d["what"] not in ("audit", "probe") else self.events.append((time.time(), d["text"]))
        elif kind == "step":
            self.title = d["text"]
            self.say(d["text"], step=True)
        elif kind == "question":
            self.question, self.answer = d["text"], ""
        elif kind == "word":
            self.answer += d["text"]
        elif kind == "crowd":
            self.crowd.append(d)
            self.say(f"{d['people']} at once: {d['tok_s']} tokens per second in all, {d['each']} for each")
        elif kind == "absent":
            for m in self.crew():
                if m.d["key"] not in d["here"]:
                    self.say(f"{m.name} did not join: {m.d.get('why') or ' | '.join(m.d.get('log', [])[-2:]) or m.d.get('doing')}")
        elif kind == "want":
            if who := self.by_key(d["key"]):
                self.say(f"{who.name} is {'killed' if d['what'] == 'cut' else 'told to cheat'}")
                self.order(who, d["what"], **({"s": 12} if d["what"] == "cut" else {}))
        elif kind == "cut":
            self.say(f"The other line took over {d['characters_before']} characters into the answer and went on without a gap: {d['longest_wait_s']} s of waiting at most"
                     if d["moved"] and d["right_next_word"] else f"The machine was killed, and the answer did not go on as it should: {d}"
                     if d["moved"] else "The answer was over before the machine was killed: nothing was tested")
        elif kind == "cheat":
            self.say(f"The cheater is caught in {d['seconds']} s, and {d['others_accused'] or 'nobody'} else is accused" if d["caught"] else f"The cheater was not caught: {d}")
        elif kind == "evidence":
            (self.dir / "audits").mkdir(exist_ok=True)
            n = sum(1 for _ in (self.dir / "audits").glob("*.bin")) + 1
            (self.dir / "audits" / f"{n}.bin").write_bytes(base64.b64decode(d["data"]))
            about = {k: v for k, v in d["about"].items() if k not in ("name", "hotkey")} | {"file": f"{n}.bin", "model": self.stage["model"], "quant": self.stage["quant"]}
            with (self.dir / "audits" / "list.jsonl").open("a") as f:
                f.write(json.dumps(about) + "\n")
        elif kind == "receipt":
            folder = self.dir / "receipts" / f"{self.stage['name']} {self.stage['quant']}".replace(" ", "-")
            folder.mkdir(parents=True, exist_ok=True)
            (folder / Path(d["file"]).name).write_bytes(base64.b64decode(d["data"]))
        elif kind == "phone":
            self.phones.append(d["key"])  # known for the next models too
        elif kind == "up":
            self.up = d["hotkey"]
        elif kind == "result":
            self.last_result = d

    # ---- the ways in --------------------------------------------------------------------------

    def app(self) -> FastAPI:
        app = FastAPI()

        @app.post("/machine")
        async def machine(r: Request):
            data = await r.body()
            try:
                d = wire.heard(self.code, data, r.headers.get("x-blin", ""))
            except (PermissionError, ValueError, KeyError):
                return Response(status_code=403)
            said = json.dumps(self.hear(d)).encode()
            return Response(said, media_type="application/json", headers={"X-Blin": wire.sign(self.code, d["nonce"], said)})

        @app.websocket("/door")
        async def door(ws: WebSocket):
            try:
                d = wire.heard(self.code, ws.headers["x-data"].encode(), ws.headers["x-blin"])
            except (PermissionError, ValueError, KeyError):
                return await ws.close()
            await ws.accept()
            over = asyncio.Event()
            self.calls.put_nowait((d["id"], ws, over))
            with contextlib.suppress(asyncio.CancelledError):  # the pilot stops
                await over.wait()
        return app

    async def open(self):
        """The computers find this one at the address of the site, wherever it is: ssh brings here what comes to the doors of the server."""
        asyncio.create_task(uvicorn.Server(uvicorn.Config(self.app(), host="0.0.0.0", port=self.a.port, log_level="error", lifespan="off", timeout_graceful_shutdown=1)).serve())
        await asyncio.start_server(self.relay, "0.0.0.0", self.a.port + 1)
        if not self.host:
            return self.say(f"on each computer, before the start:  export BLIN_AT=http://{local_ip()}:{self.a.port}")
        said, doors = False, {"pilot": self.a.port, "chief": self.a.port + 1}
        while True:
            await asyncio.to_thread(subprocess.run, ["ssh", *SSH, self.host, f"mkdir -p {DOORS} && rm -f " + " ".join(f"{DOORS}/{d}.sock" for d in doors)],
                                    stdin=subprocess.DEVNULL, capture_output=True)
            self.ssh = subprocess.Popen(["ssh", *SSH, "-N", "-o", "ExitOnForwardFailure=yes", *(x for d, port in doors.items() for x in ("-R", f"{DOORS}/{d}.sock:127.0.0.1:{port}")),
                                         self.host], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            while self.ssh.poll() is None:
                if not said and (said := await asyncio.to_thread(self.status, wire.SITE + "/machine") == 405):  # it only takes messages
                    self.say("the computers can find this Mac")
                await asyncio.sleep(2)
            self.say("the way through the server is cut: opening it again")
            await asyncio.sleep(2)

    async def relay(self, reader, writer):
        """A machine that cannot call the validator speaks to it through this computer."""
        async def pour(a, b):
            try:
                while data := await a.read(1 << 16):
                    b.write(data)
                    await b.drain()
            finally:
                b.close()

        async def up(ws):
            while data := await reader.read(1 << 16):
                await ws.send_bytes(data)
            await ws.close()

        async def down(ws):
            try:
                while True:
                    writer.write(await ws.receive_bytes())
                    await writer.drain()
            finally:
                writer.close()
        try:
            if self.direct:
                there, back = await asyncio.open_connection(self.chief.d["facts"]["ip"], self.chief.d["port"] + 1)
                await asyncio.gather(pour(reader, back), pour(there, writer), return_exceptions=True)
            elif first := await reader.read(1 << 16):
                while True:  # one of the calls of the validator, which wait here; some may be dead
                    who, ws, over = await asyncio.wait_for(self.calls.get(), 10)
                    try:
                        if who == self.chief.d["id"]:
                            await ws.send_bytes(first)
                            await asyncio.gather(up(ws), down(ws), return_exceptions=True)
                            break
                    except (RuntimeError, WebSocketDisconnect):
                        continue
                    finally:
                        over.set()
        except (OSError, AttributeError, TimeoutError):  # there is no validator now
            pass
        writer.close()

    async def reaches(self, m: Machine) -> bool:
        try:
            _, w = await asyncio.wait_for(asyncio.open_connection(m.d["facts"]["ip"], m.d["port"]), 3)
            w.close()
            return True
        except (OSError, TimeoutError):
            return False

    def status(self, url: str) -> int:
        """What an address of the site answers. 0: nothing."""
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "BLIN"}), timeout=5).status
        except urllib.error.HTTPError as e:
            return e.code
        except OSError:
            return 0

    # ---- the mission --------------------------------------------------------------------------

    async def until(self, check, seconds=float("inf"), every=0.3):
        t0 = time.time()
        while not (v := check()):
            if time.time() - t0 > seconds:
                return v
            await asyncio.sleep(every)
        return v

    def key(self) -> str | None:
        return self.keys.popleft() if self.keys else None

    async def confirm(self, text: str, keys: str, auto: str) -> str:
        """Waits for one of these keys. --yes answers by itself."""
        self.ask_now = text
        self.keys.clear()
        if self.a.yes:
            self.ask_now = ""
            return auto
        while True:
            if (k := self.key()) and k.lower() in keys:
                self.ask_now = ""
                return k.lower()
            await asyncio.sleep(0.1)

    async def muster(self):
        """Everybody is here: nobody new for a while, or Enter."""
        last, seen = time.time(), 0
        self.ask_now = "Enter: start now, with those that are here"
        while True:
            n = sum(m.ready for m in self.machines.values())
            if n != seen:
                seen, last = n, time.time()
                self.detail = self.forecast()
            if n >= max(self.a.least, 2):
                left = SETTLE_S - (time.time() - last)
                self.detail = f"{self.forecast()}\nStart in {max(left, 0):.0f} s if nobody else comes."
                if left <= 0 or n >= (self.a.expect or 1e9) or self.key() == "\n":
                    break
            await asyncio.sleep(0.3)
        self.ask_now = ""

    def crew(self) -> list[Machine]:
        """Those that hold the model."""
        return [m for m in self.machines.values() if m.ready and m is not self.chief]

    def machines_for(self, crew: list[Machine]) -> list[dict]:
        return [{"id": m.d["id"], "mib": m.mib} for m in crew]

    def forecast(self) -> str:
        some = self.machines_for([m for m in self.machines.values() if m.ready])
        some = sorted(some, key=lambda m: -m["mib"])[:-1]  # one is the validator
        if not some:
            return self.detail
        self.look()
        fits = [m for m in self.menu if not m["why"]]
        text = f"Together they lend {sum(m['mib'] for m in some) / 1024:.0f} GB of memory: enough for {fits[-1]['name']}." if fits else "Not enough memory for a model yet."
        if more := ladder.missing(some):
            self.need = {"name": more[0]["name"], "params_b": more[0]["params_b"], "more": more[1]}
            text += f" With {more[1]} more like these: {more[0]['name']} ({more[0]['params_b']:g} billion numbers)."
        return text

    def look(self, coming=()):
        """What the computers that are here can run, from what each of them gives. coming: the names of the models that will run without asking."""
        crowd = [m for m in self.machines.values() if m.ready and m is not self.chief]
        crew = self.crew() if self.chief else sorted(crowd, key=lambda m: -m.mib)[:-1]
        disk = self.disk if self.disk is not None else max((m.disk for m in crowd), default=0)  # the validator goes where the room is
        was = {r["name"]: "done" if r.get("ok") else "failed" for r in self.results}
        speeds = (max(self.gb_s, 0.01), self.chief_gb_s()) if self.chief else ()
        self.menu = [m | {"state": was.get(m["name"]) or ("next" if m["name"] in coming else None)} for m in ladder.menu(self.machines_for(crew), *speeds, disk=disk)]

    async def knocks(self) -> list[Machine]:
        """Each finds out which of the others it reaches without going out of the building."""
        self.title = "Who can reach whom?"
        self.say("Each computer knocks on the door of all the others, to find the ones that talk directly.", step=True)
        crowd = [m for m in self.machines.values() if m.ready]
        them = [[m.d["id"], m.d["facts"]["ip"], m.d["port"]] for m in crowd] + [["pilot", local_ip(), self.a.port]]
        for m in crowd:
            self.order(m, "knock", them=[t for t in them if t[0] != m.d["id"]])
        await self.until(lambda: all(len(m.d.get("reach") or {}) >= len(crowd) or not m.here for m in crowd), 60)
        ways = [ms for m in crowd for who, ms in (m.d.get("reach") or {}).items() if who != "pilot"]
        ok = [ms for ms in ways if ms is not None]
        self.links = {"tried": len(ways), "open": len(ok), "median_ms": round(statistics.median(ok), 2) if ok else None}
        self.say(f"{len(ok)} direct ways out of {len(ways)}" + (f", {self.links['median_ms']} ms each" if ok else ""), step=True)
        return [m for m in crowd if m.here]

    async def pick(self):
        """The validator goes on the computer that the most others can reach directly, among these on one whose disk holds the largest model, and then on the one with
        the least memory to lend."""
        if self.a.chief_at:  # they share nothing but the internet, and may all have the same address in their own network
            crowd, self.links = [m for m in self.machines.values() if m.ready], None
        else:
            crowd = await self.knocks()
        reached = lambda m: sum(o.calls(m.d["id"]) for o in crowd if o is not m)
        most = max(map(reached, crowd))
        them = self.machines_for(sorted(crowd, key=lambda m: m.mib)[1:])
        top = max((b[0]["gb"] for m in ladder.ladder() if (b := ladder.best(m, them))), default=0)
        self.chief = min((m for m in crowd if (m.name == "validator" if self.a.chief_at else reached(m) == most)), key=lambda m: (-min(m.disk, top), m.mib))
        self.disk = self.chief.disk
        self.say(f"{self.chief.name} becomes the validator.", step=True)
        if self.disk < top:
            self.say(f"Its disk has {self.disk:.0f} GB free, and the largest model that they could hold has {top:.0f}: free some there, or add a computer that has more.", step=True)
        if not self.a.small:
            self.title = "How fast do they download, all together?"
            for m in crowd:
                self.order(m, "fetch", model=ladder.ladder()[1]["files"][0]["model"], s=6)
            await self.until(lambda: all(m.d.get("speed") is not None or not m.here for m in crowd), 60)
            self.gb_s = sum(m.d.get("speed") or 0 for m in crowd) / 1e9
            self.say(f"All together they download {self.gb_s * 1000:.0f} MB per second.", step=True)
        # those that cannot call the validator, elsewhere or behind a firewall, go through this computer. If it cannot call it either, the validator does
        self.direct = await self.reaches(self.chief)
        near = self.direct or self.chief.calls("pilot")
        if not self.direct:
            self.order(self.chief, "doors", at=f"http://{local_ip()}:{self.a.port}" if near else None)
        if self.a.chief_at:
            return
        far = [m for m in crowd if m is not self.chief and not m.calls(self.chief.d["id"])]
        if far:
            self.say(f"{len(far)} of them cannot call the validator: what they say goes through this Mac.")
        if slow := [m.name for m in far if not near or not m.calls("pilot")]:
            self.say(f"Very slow, because it goes by the site: {', '.join(slow)}. If they are in this building, put this Mac on their network and start again.", step=True)

    def chief_gb_s(self) -> float:
        """What the validator downloads alone. Not measured: 100 Mbit/s."""
        return max((self.chief.d.get("speed") or 0) / 1e9, 0.0125)

    async def run_stage(self, s: dict):
        crew = self.crew()
        self.stage, self.live, self.crowd, self.question, self.answer, self.up, self.last_result = s, {}, [], "", "", None, None
        self.say(f"{s['name']}: {s['params_b']:g} billion numbers, {s['gb']:.0f} GB, on {len(crew)} machines", step=True)
        self.title, small = f"Starting {s['name']}", s["params_b"] < 5
        self.order(self.chief, "chief", stage={**{k: s[k] for k in ("model", "quant")}, "secret": self.code, "machines": len(crew), "keys": [m.d["key"] for m in crew],
                                               "speeds": self.speeds, "slots": ladder.SLOTS, "cheat": small, "phones": self.phones if self.a.phones else None,
                                               "load_s": max(self.a.hours * 3600 - (time.time() - self.t0), 1800),
                                               "skip": self.a.skip.split(",")})
        first = s["gb"] / self.chief_gb_s()
        if first > 60:
            self.say(f"The validator first downloads the whole model, to check any part of it: about {first / 60:.0f} min.")
        if not await self.until(lambda: self.up or self.chief.d.get("crashed") or not self.chief.here, 300 + 3 * first) or not self.up:
            return self.lost(s, "the validator did not start: " + " | ".join(self.chief.d.get("log", [])[-3:]))
        ip, port = self.chief.d["facts"]["ip"], self.chief.d["port"] + 1
        for m in crew:
            to = f"http://{ip}:{port}" if m.calls(self.chief.d["id"]) else f"http://{local_ip()}:{self.a.port + 1}" if m.calls("pilot") else self.public
            url = to.replace("http", "ws", 1) + "/ws"
            self.order(m, "lend", url=url, hotkey=self.up, model=s["model"], label=m.name, **({"lend_mib": WARM_MIB} if small else {}))
        self.dashboard = (self.public if self.host or self.a.chief_at else f"http://{local_ip()}:{self.a.port + 1}") + "/"
        told = {m.d["key"] for m in crew}
        while not self.last_result:
            if not self.chief.here or self.chief.d.get("crashed"):
                await asyncio.sleep(3)
                if not self.last_result:
                    return self.lost(s, f"the validator, {self.chief.name}, stopped: " + " | ".join(self.chief.d.get("log", [])[-3:]))
            if new := {m.d["key"] for m in self.crew()} - told:  # they wait for the next model, but are known
                told |= new
                self.order(self.chief, "tell", what={"keys": [*new]})
            if self.key() == "s":
                return self.lost(s, "skipped")
            await asyncio.sleep(0.3)
        r = {k: v for k, v in s.items()} | self.last_result
        if r["ok"]:
            self.speeds |= r.pop("speeds")
        self.keep(r)
        self.say(f"{s['name']}: done" if r["ok"] else f"{s['name']}: {r['error']}", step=True)

    def lost(self, s: dict, why: str):
        self.say(f"{s['name']}: {why}", step=True)
        self.keep({**s, "ok": False, "error": why})

    def keep(self, r: dict):
        r["when"] = time.strftime("%H:%M")
        self.results.append(r)
        self.title = f"{r['name']}: {'tested' if r['ok'] else 'it did not run'}"
        self.stage = None
        self.look()
        for m in self.here():
            self.order(m, "idle")
        self.write()

    async def rate(self):
        """What all of them download in a second, from what each says."""
        was, t = {}, time.time()
        while True:
            await asyncio.sleep(3)
            now = {m.d["id"]: m.d.get("got", (0, 0))[0] for m in self.crew() if m.d.get("got")}
            made, dt = sum(max(v - was.get(k, 0), 0) for k, v in now.items()), time.time() - t
            was, t = now, time.time()
            self.pace.append(made / dt / 1e9)

    async def mission(self):
        await self.muster()
        await self.pick()
        done = set()
        first = ladder.ladder()[0]
        await self.run_stage({"name": first["name"], "params_b": first["params_b"], "maker": first["maker"], **{k: first["files"][0][k] for k in ("model", "quant", "gb")},
                              "minutes": 5, "lines": None})
        done.add(first["name"])
        while True:
            await self.until(lambda: all(m.d.get("doing") == "waiting" and not m.orders for m in self.crew()), 40)
            await asyncio.sleep(2)  # their memory is free again, and they said so
            if not self.chief.here:
                await self.pick()
            elif not self.a.chief_at and any(self.chief.d["id"] not in (m.d.get("reach") or {}) for m in self.crew()):  # new ones
                await self.knocks()
            crew = self.machines_for(self.crew())
            todo = [s for s in ladder.choose(crew, max(self.gb_s, 0.01), self.a.hours - (time.time() - self.t0) / 3600, self.a.only, self.disk, self.chief_gb_s()) if s["name"] not in done]
            self.look([s["name"] for s in todo])
            if todo and not self.a.small:
                self.say("Next: " + ", then ".join(f"{s['name']} ({s['quant']}, {s['gb']:.0f} GB, {s['lines']} cop{'ies' if s['lines'] > 1 else 'y'}, about {s['minutes']} min)" for s in todo), step=True)
                done.add(todo[0]["name"])
                await self.run_stage(todo[0])
                continue
            self.title, self.detail = "The tests are over", self.forecast()
            self.say(self.detail, step=True)
            can = {str(i + 1): m for i, m in enumerate(self.menu) if not m["why"]}
            k = await self.confirm("f: finish and clean the computers      a: I added computers, look again      a number: test this AI", "fa" + "".join(can), "f")
            if k == "f":
                break
            if k in can:
                done.add(can[k]["name"])
                await self.run_stage({x: v for x, v in can[k].items() if x not in ("why", "state")})
            await asyncio.sleep(3)

    async def clean(self):
        self.title = "Cleaning"
        there = self.here()
        if await self.confirm(f"y: remove everything from the {len(there)} computers now      n: leave them, and stop the pilot", "yn", "y") == "n":
            return self.say("nothing was removed: `python -m mission.pilot clean` does it later")
        self.say("Every computer stops its programs, frees its memory and deletes its files.", step=True)
        for m in there:
            m.orders = []
            self.order(m, "wipe")
        await self.until(lambda: all(m.clean is not None for m in there), 90)
        silent = [m.name for m in self.machines.values() if m.clean is None]
        dirty = [m.name for m in self.machines.values() if m.clean is False]
        self.title = f"{sum(bool(m.clean) for m in self.machines.values())} of {len(self.machines)} computers say that nothing is left"
        self.say(self.title, step=True)
        if silent or dirty:
            self.say(f"to check by hand (sh start.sh clean): {', '.join(silent + dirty)}", step=True)
        self.write(silent + dirty)

    # ---- what stays ---------------------------------------------------------------------------

    def write(self, unsure=None):
        """results.json has everything, report.md what one reads. No name of a computer nor address in either: PC 1, PC 2..."""
        crowd = [m for m in self.machines.values() if m.d.get("facts") or m.clean is not None]
        no = {m.d.get("key"): f"PC {m.no}" for m in crowd}
        plain = lambda v: ({no.get(k, k): plain(x) for k, x in v.items()} if isinstance(v, dict) else [plain(x) for x in v] if isinstance(v, list | tuple) else no.get(v, v) if isinstance(v, str) else v)
        facts = [{"name": f"PC {m.no}", **{k: v for k, v in (m.d.get("facts") or {}).items() if k not in ("host", "ip")}, "validator": m is self.chief} for m in crowd]
        total = lambda k: sum(f.get(k) or 0 for f in facts)
        out = {"date": time.strftime("%Y-%m-%d"), "minutes": round((time.time() - self.t0) / 60), "machines": facts, "links": getattr(self, "links", None),
               "download_gb_s": round(self.gb_s, 3), "next": self.need, "models": plain(self.results)}
        if unsure is not None:
            out["cleaned"] = {"sure": len(self.machines) - len(unsure), "to_check": len(unsure)}
        (self.dir / "results.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
        rows = [f"# {len(facts)} computers, one AI at a time", "", f"{out['date']}. {total('cores')} cores, {total('ram_mib') / 1024:.0f} GB of memory, "
                f"{total('gflops') / 1000:.1f} trillion operations per second in all. No chain: the pay of each machine was computed, not written.", "",
                "| Model | Billions of numbers | File | Machines | Lines | Alone, tokens/s | Most, tokens/s | People at once | Layers checked | Right answers |", "|---|---:|---|---:|---|---:|---:|---:|---|---|"]
        for r in self.results:
            if not r.get("ok"):
                rows.append(f"| {r['name']} | {r['params_b']:g} | {r['gb']:.0f} GB, {r['quant']} | failed: {r.get('error', '')[:120]} | | | | | | |")
                continue
            top, a = max(r.get("crowd") or [{"tok_s": 0, "people": 0}], key=lambda c: c["tok_s"]), r.get("audits", {})
            rows.append(f"| {r['name']} | {r['params_b']:g} | {r['gb']:.0f} GB, {r['quant']} | {sum(r['lines'])} | {' + '.join(map(str, r['lines']))} | {r.get('alone', {}).get('tok_s', '')} | {top['tok_s']} | "
                        f"{top['people']} | {a.get('passed', 0)} of {a.get('machines', 0)} machines, {a.get('failed', 0)} refused | {sum(x['right'] for x in r.get('answers', []))} of {len(r.get('answers', []))} |")
        for r in self.results:
            if r.get("ok"):
                rows += ["", f"## {r['name']}", "", f"> {r.get('alone', {}).get('text', '').strip()}".replace("\n", "\n> "), "", f"- Loaded in {r['load_s']} s."]
                rows += [f"- Reading: {r['reading']['tokens']} tokens in {r['reading']['seconds']} s."] if r.get("reading") else []
                rows += [f"- A machine killed in the middle of an answer: { {k: v for k, v in r['cut'].items() if k != 'texts'} }."] if r.get("cut") else []
                rows += [f"- An answer with its receipt: a layer of {r['receipt']['passed']} machines of {r['receipt']['machines']} computed again, and right."] if r.get("receipt") else []
                rows += [f"- A cheater: {r['cheat']}."] if r.get("cheat") else []
                rows += [f"- Not measured: {e}." for e in r.get("errors", [])]
        (self.dir / "report.md").write_text("\n".join(plain(rows)) + "\n")

    # ---- the screen ---------------------------------------------------------------------------

    def screen(self, width: int, height: int):
        there = [m for m in self.machines.values() if m.d.get("facts") or m.clean is not None]
        f = [m.d["facts"] for m in there if m.here and m.d.get("facts")]
        head = Table.grid(expand=True)
        head.add_column(ratio=1)
        head.add_column(justify="right")
        head.add_row(Text("BLIN", "bold yellow") + Text("   many computers run one AI together", "dim"), Text(f"{(time.time() - self.t0) // 60:.0f} min {(time.time() - self.t0) % 60:02.0f} s", "dim"))
        big = Table.grid(expand=True, padding=(0, 2))
        cells = [(f"{len(f)}", "computers"), (f"{sum(x['cores'] for x in f)}", "cores"), (f"{sum(x['ram_mib'] for x in f) / 1024:.0f} GB", "memory"),
                 (f"{sum(x['gflops'] for x in f) / 1000:.1f} T", "operations/s"), (f"{self.pace[-1] * 1000 if self.pace else 0:.0f} MB/s", "downloading"),
                 (f"{self.live.get('tok_s', 0):.0f}", "tokens/s"), (f"{self.live.get('audits', 0)}", "audits passed"), (f"{self.live.get('caught', 0)}", "cheaters caught")]
        for _ in cells:
            big.add_column(justify="center")
        big.add_row(*(Text(v, "bold") for v, _ in cells))
        big.add_row(*(Text(k, "dim") for _, k in cells))
        now = [Text(self.title, "bold cyan")]
        if self.stage:
            now.append(Text(f"{self.stage['name']}: {self.stage['params_b']:g} billion numbers, {self.stage['gb']:.0f} GB" + (f"      map: {self.dashboard}" if getattr(self, "dashboard", None) else ""), "dim"))
            got = [m.d.get("got", (0, 0)) for m in self.crew()]
            if (total := sum(t for _, t in got)) > sum(d for d, _ in got):
                done, speed = sum(d for d, _ in got), statistics.mean(list(self.pace)[-5:] or [0])
                left = f", {(total - done) / 1e9 / speed / 60:.0f} min left" if speed > 1e-3 else ""
                now.append(Text("█" * int(40 * done / total) + "░" * (40 - int(40 * done / total)) + f"  {done / 1e9:.1f} of {total / 1e9:.1f} GB{left}", "yellow"))
        else:
            now += [Text(self.detail, "dim"), Text(""), *(screen.menu(self.menu, width - 4, keys=bool(self.results)))]
        grid = []
        for m in there:
            live = self.live.get("machines", {}).get(m.d.get("key"), {})
            part = m.d.get("layers")
            done, total = m.d.get("got", (0, 0))
            doing = "clean" if m.clean else "not clean" if m.clean is False else "away" if not m.here else "validator" if m is self.chief and self.stage else m.d.get("doing", "")
            if doing.startswith("downloading") and total:
                doing = f"{100 * done / total:.0f} %, {done / 1e9:.1f} GB"
            elif doing == "computing" and part:
                doing = f"layers {part[0]}-{part[1] - 1}" + (" ✓" if live.get("audits") else "")
            color = {"clean": "green", "away": "red", "not clean": "red", "validator": "magenta"}.get(doing, "green" if "layers" in doing else "yellow" if "%" in doing else "dim")
            grid.append(Text(f"{m.name[:12]:12} ", "bold") + Text(f"{m.d.get('free_mib', 0) / 1024:4.0f} GB ", "dim") + Text(f"{doing[:22]:22}", color))
        rows = max(height - 27 - (0 if self.stage else len(self.menu)), 4)
        parts = [head, Panel(big, border_style="dim"), Panel(Group(*now), title="now", title_align="left", border_style="cyan"),
                 Panel(Columns(grid[:rows * max((width - 4) // 43, 1)], padding=(0, 1)), title="the computers", title_align="left", border_style="dim")]
        if self.question:
            parts.append(Panel(Text(self.question[:200] + "\n", "dim") + Text(self.answer[-400:]), title="a question, and the answer that they write together", title_align="left", border_style="dim"))
        if self.results:
            t = Table(expand=True, box=None, header_style="dim")
            for c in ("tested", "size", "machines", "alone", "all at once", "checked"):
                t.add_column(c)
            for r in self.results[-5:]:
                top = max((c["tok_s"] for c in r.get("crowd", [])), default=0)
                t.add_row(r["name"], f"{r['gb']:.0f} GB", str(sum(r["lines"])) if r.get("ok") else "failed", f"{r.get('alone', {}).get('tok_s', 0)} tokens/s", f"{top} tokens/s",
                          f"{r.get('audits', {}).get('passed', 0)} machines")
            parts.append(t)
        parts += [Text(f"{time.strftime('%H:%M:%S', time.localtime(t))}  {x}"[:width - 2], "dim") for t, x in list(self.events)[-6:]]
        if self.ask_now:
            parts.append(Panel(Text(self.ask_now, "bold"), border_style="yellow"))
        return Group(*parts)

    async def draw(self):
        console = Console()
        with Live(console=console, screen=True, auto_refresh=False) as live:
            while True:
                try:
                    live.update(self.screen(*console.size), refresh=True)
                except Exception as e:  # a drawing must not stop the mission
                    self.log_file.write(f"screen: {type(e).__name__} {e}\n")
                await asyncio.sleep(0.5)

    async def listen(self):
        """Keys, without Enter."""
        fd, was = sys.stdin.fileno(), termios.tcgetattr(sys.stdin)
        tty.setcbreak(fd)
        try:
            while True:
                while select.select([fd], [], [], 0)[0]:
                    self.keys.append(os.read(fd, 1).decode(errors="ignore"))
                await asyncio.sleep(0.1)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, was)

    async def run(self):
        awake = subprocess.Popen(["caffeinate", "-dis", "-w", str(os.getpid())]) if shutil.which("caffeinate") else None
        tasks = [asyncio.create_task(c) for c in (self.open(), self.rate(), *(() if self.a.plain else (self.draw(), self.listen())))]
        try:
            if self.a.part == "clean":
                self.title = "Looking for the computers that are still there"
                await asyncio.sleep(25)
            else:
                try:
                    await self.mission()
                except Exception as e:  # whatever happens here, the computers are cleaned
                    self.log_file.write(traceback.format_exc())
                    self.say(f"the mission stopped: {type(e).__name__} {e}", step=True)
            await self.clean()
            await self.confirm("Enter: close", "\n", "\n")
        finally:
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            for p in (self.ssh, awake):
                if p:
                    p.terminate()
            print(f"\nThe report: {self.dir / 'report.md'}\nAll the numbers: {self.dir / 'results.json'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("part", nargs="?", choices=["clean"])
    ap.add_argument("--expect", type=int, help="start as soon as this many computers are here")
    ap.add_argument("--least", type=int, default=3, help="never start with fewer")
    ap.add_argument("--hours", type=float, default=2.0, help="time for the tests: the models are chosen to fit in it")
    ap.add_argument("--phones", action="store_true", help="a phone may join with the address of the map, typed in its settings")
    ap.add_argument("--small", action="store_true", help="only the small model: a rehearsal")
    ap.add_argument("--only", help="the name of the one model to run after the small one (mission/ladder.py)")
    ap.add_argument("--chief-at", metavar="URL", help="the computers are far from each other: the one labelled \"validator\" (BLIN_LABEL), which is this one, is the "
                    "validator, and the others reach it at this address, a tunnel to the port after --port")
    ap.add_argument("--skip", default="", help="tests to leave out: alone, reading, crowd, cut, audits, receipt, cheat")
    ap.add_argument("--port", type=int, default=wire.PORT)
    ap.add_argument("--local", action="store_true", help="without the site: only the network around this computer")
    ap.add_argument("--plain", action="store_true", help="lines of text instead of a screen")
    ap.add_argument("--yes", action="store_true", help="answer yes to everything, the cleaning included")
    a = ap.parse_args()
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", a.port)) == 0:
            raise SystemExit("A pilot already runs on this computer: stop it first, or give this one another --port.")
    asyncio.run(Pilot(a).run())


if __name__ == "__main__":
    main()
