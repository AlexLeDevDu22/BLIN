"""BLIN test client: lend this computer to BLIN's test network, from a terminal (Linux or macOS).

    blin                  join, with a live view of this device and of the network
    blin --plain          the same as plain log lines (a server, a Raspberry Pi over SSH)
    blin --memory 2048    memory lent to BLIN, in MiB (default 1024; that of the graphics card, if it has its own)

No wallet and no password: the client makes its own key (in ~/.config/blin) and the validator registers it
on the test subnet for you, like the iPhone and Mac app. Ctrl+C leaves the network. Installed with
scripts/install.sh, it keeps itself up to date.
This is the test version: the points it earns have no value.
"""

import argparse
import asyncio
import contextlib
import json
import math
import os
import platform
import random
import re
import signal
import subprocess
import sys
import threading
import time
import tomllib
import urllib.error
import urllib.request
from collections import deque
from pathlib import Path

os.environ.setdefault("BLIN_NETWORK", "test")  # the client only ever joins BLIN's test subnet
os.environ.setdefault("BLIN_NETUID", "733")

import bittensor as bt  # noqa: E402
from bittensor.sp_core import Keypair  # noqa: E402

from blin.common import around  # noqa: E402
from blin.engines import cards  # noqa: E402
from blin.miner import ask_key, find_validator, handshake  # noqa: E402
from blin.worker import Holder, capabilities, device_name, device_resources, other_cards, serve, with_parent  # noqa: E402

HOME = Path(os.environ.get("BLIN_HOME", Path.home() / ".config" / "blin"))
ROOT = Path(__file__).resolve().parent.parent
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
LATEST = "https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/pyproject.toml"
INSTALLED = ROOT / ".git" / "blin-version"  # written by scripts/install.sh when it is done; a developer's copy has none
AGENT = {"User-Agent": f"blin-client/{VERSION}"}
COLORS = ["#2FC4AE", "#C9DA62", "#4FC3F7", "#FF9A5A", "#A98BF5", "#6CCB6A", "#F07FB0", "#5C82F5"]  # by uid, as the dashboard
TITLE, GREY = "bold #F4EBDA", "#7F8EA6"


def identity() -> Keypair:
    """This computer's ed25519 key, made once. It only signs for BLIN's test network."""
    key = HOME / "key"
    if not key.exists():
        HOME.mkdir(parents=True, exist_ok=True)
        fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.write(fd, os.urandom(32).hex().encode())
        os.close(fd)
    return Keypair.create_from_seed(bytes.fromhex(key.read_text().strip()), crypto_type=0)


def default_name() -> str:
    hw = device_name()
    return "Raspberry Pi" if "Raspberry" in hw else "Mac" if platform.system() == "Darwin" else "Linux PC"


def clean(text: str) -> str:
    """Words that come from others, on one line, without what a terminal would obey."""
    return "".join(c for c in " ".join(str(text).split()) if c.isprintable())


def get(url: str) -> dict:
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=15))


class Counting(Holder):
    """The worker's shard, plus what the view shows: tokens computed and the layers being loaded."""
    tokens, loading, view = 0, None, None

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.passes = deque(maxlen=20_000)  # (when, tokens, ms) of the last minute

    def load(self, model, quant, l0, l1, *rest):
        self.loading = l0 is not None
        try:
            return super().load(model, quant, l0, l1, *rest)
        finally:
            self.loading = False

    def told(self, done, total):
        if self.view:
            self.view.say("Downloading its layers", f"{done / 1e9:,.2f} of {total / 1e9:,.2f} GB. Once: they stay on this computer.")

    def forward(self, frames):
        n, t0 = sum(h["n"] for h, _ in frames), time.monotonic()
        out = super().forward(frames)
        now = time.monotonic()
        self.tokens += n
        self.passes.append((now, n, (now - t0) * 1000))
        return out

    def pace(self) -> tuple[float, float, str]:
        """Tokens per second and ms per pass over the last 10 s, and the last minute as small bars of 3 s."""
        now, sums = time.monotonic(), [0] * 20
        passes = [p for p in list(self.passes) if now - p[0] < 60]
        for t, n, _ in passes:
            sums[19 - int((now - t) / 3)] += n
        recent = [p for p in passes if now - p[0] < 10]
        bars = "".join("▁▂▃▄▅▆▇█"[min(7, 8 * v // (max(sums) + 1))] for v in sums) if passes else ""
        return sum(n for _, n, _ in recent) / 10, sum(ms for *_, ms in recent) / max(len(recent), 1), bars


class View:
    """What the app shows, in a terminal: a live panel, or one line per change with --plain."""

    def __init__(self, plain: bool, name: str):
        self.plain, self.name, self.title, self.text, self.state, self.me = plain, name, "", "", None, None
        self.holder: Counting | None = None
        self.said, self.said_at = None, 0.0
        self.live = self.spinner = self.console = None
        self.earned: deque = deque()  # (when, points) over the last 5 minutes
        self.placed = False  # the network has given it its place once: the notice makes room for the numbers

    def open(self, console):
        """Takes the whole terminal, and gives it back as it was."""
        from rich.live import Live
        from rich.spinner import Spinner

        self.console, self.spinner = console, Spinner("dots", style="#EDBE4F")
        self.live = Live(get_renderable=self.panel, console=console, screen=True, refresh_per_second=10,
                         redirect_stdout=False, redirect_stderr=False)
        self.live.start()

    def say(self, title: str, text: str = ""):
        self.title, self.text = title, text
        kind = re.sub(r"\d+", "#", title + text)  # "Working on 3 questions" is not news after "on 2"
        if self.plain and (kind != self.said or time.monotonic() - self.said_at > 300):
            self.said, self.said_at = kind, time.monotonic()
            print(f"[{time.strftime('%H:%M:%S')}] {title}{': ' + text if text else ''}{self.totals()}", flush=True)

    def mine(self) -> dict | None:
        """This device, as the validator sees it. One that left stays listed for a while as offline, without most of its fields."""
        return next((d for d in self.state["devices"] if d["hotkey"] == self.me and d["role"] != "offline"), None) if self.state else None

    def totals(self) -> str:
        d = self.mine()
        return (f" ({self.holder.tokens:,} tokens computed, {self.holder.pace()[0]:,.0f} tokens/s, {d['audits_ok']:,} audits passed, "
                f"{d['earned']:,} test points)" if d and self.holder else "")

    def rate(self) -> float:
        """Test points per minute, over the last 5 minutes."""
        (t0, a), (t1, b) = (self.earned[0], self.earned[-1]) if self.earned else ((0, 0), (0, 0))
        return max(b - a, 0) / (t1 - t0) * 60 if t1 - t0 > 5 else 0.0

    def follow(self, state: dict):
        """The network's state, as the validator publishes it: says what this device does now."""
        self.state = state = around(state, self.me)
        d = self.mine()
        if d:
            self.earned.append((time.monotonic(), d["earned"]))
            while self.earned[-1][0] - self.earned[0][0] > 300:
                self.earned.popleft()
        model = state.get("model_name", "the model")
        if d is None or (self.holder and self.holder.loading):
            return
        a, b = d.get("layers") or (None, None)
        role = d["role"]
        self.placed |= role not in ("probing", "loading")
        if role == "probing":
            self.say("Measuring its speed", "The validator times it on a few layers, to give it the right amount of work.")
        elif role == "loading":
            self.say("Getting its layers", "The network shares the model out again, with this computer in it.")
        elif role == "serve" and d.get("busy"):
            self.say(f"Working on {d['busy']} question{'s' * (d['busy'] > 1)}", f"It runs layers {a + 1} to {b} of {model}.")
        elif role == "serve":
            self.say("Ready", f"It holds layers {a + 1} to {b} of {model} and waits for questions.")
        elif role == "standby":
            self.say("On standby", "The lines are full for now: it steps in when a device leaves or more questions come.")
        elif role == "banned":
            self.say("Left out for now", "Its answers failed a check. The validator measures it again later.")
        elif d.get("wait_s"):
            self.say(f"Waiting {math.ceil(d['wait_s'] / 60)} min for a place", "This computer left the network several times in an hour, "
                     "so the network waits a little before it counts on it again. Leave this open.")
        elif role == "failed":
            self.say("Waiting for a new place", "A request did not get through. The validator measures this computer again within a minute.")

    def status(self):
        """The title, with a sign that moves while there is something to wait for."""
        from rich.text import Text

        if self.title.startswith(("Ready", "Working")):
            return Text.assemble(("● ", "#5DD39E"), (self.title, "bold"))
        if self.title.startswith("Left out"):
            return Text.assemble(("● ", "#FF6363"), (self.title, "bold"))
        self.spinner.update(text=Text(self.title, style="bold"))
        return self.spinner

    def panel(self):
        from rich.console import Group
        from rich.panel import Panel
        from rich.table import Table
        from rich.text import Text

        tall = self.console.height >= 36  # a small terminal gets no blank lines and fewer questions
        gap = [Text("")] if tall else []
        head = Table.grid(expand=True)
        head.add_column()
        head.add_column(justify="right")
        head.add_row(Text.assemble(("BLIN", "bold #F4EBDA"), (f"  {VERSION}", GREY)), Text(" Test version. Points have no value. ", "#EDBE4F on #2A2412"))
        rows = [head, *gap, Text(f"My {self.name}", style=TITLE), self.status(), Text(self.text, style="#9AA8BE")]
        s, d = self.state, self.mine()
        if not self.placed:
            rows += [Text(""), Text(NOTICE.strip("\n"), style="#9AA8BE")]
        elif s and d:
            if d.get("layers"):
                rows += [self.layers(d["uid"], *d["layers"], s["n_layer"], 48)]
            rows += [*gap, self.work(s, min(max(self.console.height - 22, 1), 5)), *gap, self.mining(s, d), *gap, self.line(s, d, 5 if tall else 3)]
        rows += [*gap, Text("Ctrl+C leaves the network.", style=GREY)]
        return Panel(Group(*rows), border_style="#2C4162", padding=(int(tall), 2), width=min(100, self.console.width))

    @staticmethod
    def layers(uid: int, a: int, b: int, n: int, width: int):
        """Where its layers are in the model, in at most `width` signs however many layers there are."""
        from rich.text import Text
        cells = min(n, width)
        return Text.assemble(*(("▮", COLORS[uid % 8] if a < (i + 1) * n / cells and b > i * n / cells else "#2C4162") for i in range(cells)),
                             (f"  layers {a + 1}–{b} of {n}", "#9AA8BE"))

    def work(self, s: dict, most: int):
        """What it computes at this moment: its speed over the last minute, and the questions."""
        from rich.console import Group
        from rich.table import Table
        from rich.text import Text

        speed, ms, bars = self.holder.pace() if self.holder else (0, 0, "")
        title = Text.assemble(("What it computes   ", TITLE), (f"{speed:,.0f} tokens/s", "bold"), (f", {ms:.0f} ms for each pass  " if ms else "  ", "#9AA8BE"),
                              (bars, "#2FC4AE"))
        t = Table.grid(padding=(0, 2), expand=True)
        t.add_column(ratio=2, no_wrap=True, overflow="ellipsis")
        t.add_column(ratio=3, no_wrap=True, overflow="ellipsis")
        t.add_column(justify="right", no_wrap=True)
        asked = [r for r in s["requests"] if r["status"] == "running"]
        for r in asked[:most]:
            # a question of a user is not for the eyes of who computes it
            user, said = r["kind"] == "user", clean(r.get("text", ""))
            t.add_row(Text("A user's question" if user else clean(r["prompt"])),
                      Text("" if user else said if len(said) < 40 else "…" + said[-38:], style="#9AA8BE"), Text(f"{r['tokens']} tokens", style=GREY))
        if not asked:
            t.add_row(Text("No question at this moment.", style="#9AA8BE"))
        elif len(asked) > most:
            t.add_row(Text(f"and {len(asked) - most} more", style=GREY))
        return Group(title, t)

    def mining(self, s: dict, d: dict):
        from rich.console import Group
        from rich.table import Table
        from rich.text import Text

        t, share = Table.grid(padding=(0, 3)), d.get("pay_share") or 0
        facts = [("Test points", f"{d['earned']:,}", "#EDBE4F"), ("Per min", f"{self.rate():,.0f}", "#EDBE4F"),
                 ("Share", f"unpaid, {d['probation']} to go" if d.get("probation") else f"{share:.{1 if share >= 0.01 else 3}%}", ""),
                 ("Rank", f"{s['total']['rank']:,} of {s['total']['devices']:,}", ""),
                 ("Audits", f"{d['audits_ok']:,}", "#5DD39E"), ("Busy", f"{d.get('busy_share') or 0:.0%}", ""),
                 ("Tokens", f"{self.holder.tokens if self.holder else 0:,}", "")]
        for part in (facts[:4], facts[4:]):
            t.add_row(*(Text.assemble((f"{k}  ", "#9AA8BE"), (v, f"bold {c}")) for k, v, c in part))
        return Group(Text("Mining", style=TITLE), t)

    def line(self, s: dict, d: dict, most: int):
        """The network in one line, and the devices next to this one: never the thousands of others."""
        from rich.console import Group
        from rich.table import Table
        from rich.text import Text

        total, by = s["total"], {x["uid"]: x for x in s["devices"]}
        many = lambda n, what: f"{n:,} {what}{'s' * (n != 1)}"
        title = Text.assemble(("The network   ", TITLE), (f"{many(total['devices'], 'device')} in {many(total['lines'], 'line')}, "
                              f"{s['stats']['tok_s']:,.0f} tokens/s", "#9AA8BE"))
        t = Table.grid(padding=(0, 2))
        line = s["lines"][0] if s["lines"] else []
        at = next((i for i, p in enumerate(line) if p["uid"] == d["uid"]), 0)
        first = max(0, min(at - most // 2, len(line) - most))
        if first:
            t.add_row(Text(f"{many(first, 'device')} before", style=GREY))
        for p in line[first:first + most]:
            you = p["uid"] == d["uid"]
            t.add_row(Text(clean(by.get(p["uid"], {}).get("name", "?"))[:28] + " (you)" * you, style="bold" if you else ""),
                      self.layers(p["uid"], p["l0"], p["l1"], s["n_layer"], 24))
        if (after := len(line) - first - most) > 0:
            t.add_row(Text(f"{many(after, 'device')} after", style=GREY))
        return Group(title, *([t] if line else []))


NOTICE = """
  BLIN - this is a demo
  A way to try BLIN and to see how it works, before the real subnet.

  - On the test network: this computer joins BLIN's test subnet (733)
    on Bittensor's test network, not the real one.
  - Questions made by the network: the questions it answers are
    generated automatically, to test it.
  - Not stable yet: the test subnet can slow down, stop or restart
    at any time.
  - Nothing to earn: mining here earns no reward. Test points have
    no value and cannot be exchanged.
"""


OFFLINE = ("BLIN's network is offline", "No validator is running, so there is nothing to compute yet. This computer is fine: "
                                       "leave this open, it joins by itself when the network is back.")


def why(e: Exception, chain: bool) -> tuple[str, str]:
    """What to say when the network cannot be reached. chain: it is Bittensor's chain that did not answer, not the validator."""
    if chain and not isinstance(e, LookupError):
        return "Bittensor's test network does not answer", "Check this computer's internet connection. It tries again every 10 seconds."
    return OFFLINE


async def run(a, view: View):
    me = identity()
    view.me = me.ss58_address
    view.say("Looking for the network", f"On BLIN's test subnet {os.environ['BLIN_NETUID']}, this computer is {me.ss58_address}.")

    async def reach() -> tuple[str, str, str, dict]:
        """Finds the validator, whose address on chain may have changed, asks it for a place, and reads the network's state."""
        while True:
            chain = True
            try:
                url, validator = await find_validator(int(os.environ["BLIN_NETUID"]), a.validator)
                chain = False
                base = url.replace("ws", "http", 1).rsplit("/ws", 1)[0]
                await asyncio.to_thread(join, base, me, validator, view)
                return url, validator, base, await asyncio.to_thread(get, f"{base}/api/state?me={me.ss58_address}")
            except Exception as e:
                if not view.plain:  # the reason, for client.log
                    print(f"no network: {type(e).__name__}: {e}", flush=True)
                view.say(*why(e, chain and not a.validator))
                await asyncio.sleep(10)

    url, validator, base, _ = await reach()
    cpus = device_resources()[0]
    card = None if a.cpu or not cards() else a.card or 0
    os.environ["BLIN_CARD"] = str(card or 0)
    holder = Counting(a.threads or max(1, round(cpus)), 0 if card is None else 99)
    view.holder, holder.view = holder, view
    own = card is not None and not cards()[card].shared  # a card with its own memory lends it: the computer does not need it
    hello = capabilities(f"{view.name} card {a.card + 1}" if a.card else view.name, a.memory or (None if own else 1024), card)

    def poll():
        while True:
            try:
                view.follow(get(f"{base}/api/state?me={me.ss58_address}"))
            except (OSError, ValueError):
                if view.state:  # said once: what comes next is said by reach()
                    view.state = None
                    view.say("Connection lost", "The network stopped answering. This computer tries to come back.")
            # shortcut: each device asks for its state, less often in a large network; push the changes past 10,000 devices
            time.sleep(min(3 + (view.state or {"total": {"devices": 0}})["total"]["devices"] / 200, 30))
    threading.Thread(target=poll, daemon=True).start()
    view.say("Connecting", "The validator checks this computer's key, then measures it.")

    def moved(to: str):
        nonlocal url, base
        url, base = to, to.replace("ws", "http", 1).rsplit("/ws", 1)[0]
        view.say("Joining another model", "The network runs several models, and one of them needs this computer.")

    while True:
        try:
            await serve(url, hello, holder, *handshake(me, validator), stop_after_errors=3, port=a.port and a.port + (a.card or 0), moved=moved)
        except Exception as e:
            print(f"connection lost: {type(e).__name__}: {e}", flush=True)
            view.say("Connection lost", "This computer tries to come back.")
            await asyncio.sleep(5)
            url, validator, base, _ = await reach()


def join(base: str, me: Keypair, validator: str, view: View):
    """Asks the validator for a place on the subnet; it registers this key, paid by the subnet."""
    body = json.dumps({"name": view.name}).encode()
    while True:
        h = bt.http_auth.sign(me, method="POST", path="/api/join", body=body, receiver_ss58=validator)
        req = urllib.request.Request(f"{base}/api/join", body, {**h, **AGENT, "Content-Type": "application/json"})
        try:
            r = json.load(urllib.request.urlopen(req, timeout=30))
        except urllib.error.HTTPError as e:
            why = json.loads(e.read() or b"{}").get("detail", e.reason)
            if e.code in (401, 403):
                raise SystemExit(f"the validator refused this computer: {why}") from e
            view.say("Joining", f"{why} (trying again in a minute)")
            time.sleep(60)
            continue
        if r["status"] == "ready":
            view.say("Joined", f"uid {r['uid']} on the test subnet.")
            return
        view.say("Joining", "The validator registers this computer on the test subnet: about a minute.")
        time.sleep(4)


def newer() -> bool:
    """Whether a newer version is published. Without an answer, this one goes on."""
    number = lambda v: tuple(map(int, v.split(".")))
    try:
        with urllib.request.urlopen(urllib.request.Request(LATEST, headers=AGENT), timeout=5) as r:
            return number(tomllib.loads(r.read().decode())["project"]["version"]) > number(VERSION)
    except (OSError, ValueError, KeyError):
        return False


others: list[subprocess.Popen] = []  # the processes of the other graphics cards


def restart():
    for p in others:
        p.terminate()
    os.execv(sys.executable, [sys.executable, *sys.argv])


def update():
    """Installs the published version with the installer, then starts it in place of this one."""
    print(f"BLIN {VERSION}: a new version is out, updating", flush=True)
    uv = os.path.dirname(os.environ.get("UV", ""))  # set by the command that the installer writes
    env = {**os.environ, "BLIN_DIR": str(ROOT), "BLIN_UPDATE": "1", "PATH": os.pathsep.join(filter(None, [uv, os.environ["PATH"]]))}
    if subprocess.run(["sh", str(ROOT / "scripts" / "install.sh")], env=env, stdin=subprocess.DEVNULL).returncode == 0:
        restart()
    print(f"The update did not work: going on with version {VERSION}.", flush=True)


def follow_versions(view: View):
    """A client left open for days updates too. Not all of them at the same time: the network would stop."""
    while True:
        time.sleep(random.uniform(1, 3) * 3600)
        if newer():
            if view.live:
                view.live.stop()
            restart()  # it updates as it starts


def main():
    ap = argparse.ArgumentParser(prog="blin", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plain", action="store_true", help="plain log lines instead of the live view")
    ap.add_argument("--memory", type=float, metavar="MIB", help="memory lent to BLIN (default 1024; that of the graphics card, if it has its own)")
    ap.add_argument("--name", help="name shown on the network (default: Mac, Raspberry Pi or Linux PC)")
    ap.add_argument("--cpu", action="store_true", help="do not use the graphics card")
    ap.add_argument("--card", type=int, metavar="N", help="only use this graphics card, the first one being 0 (default: all of them)")
    ap.add_argument("--threads", type=int, default=0, help="CPU threads (default: all cores)")
    ap.add_argument("--port", type=int, default=0, help="a port of this machine that can be reached from the internet: the machines "
                                                       "of its line then talk to it directly, which is faster")
    ap.add_argument("--key", action="store_true", help="print a key to ask the network's model your own questions, while blin runs in "
                                                       "another window: half of the tokens this computer computed are yours")
    ap.add_argument("--version", action="version", version=f"BLIN {VERSION}")
    ap.add_argument("--validator", help="wss://HOST/ws, to skip looking the validator up on chain")
    a = ap.parse_args()
    if a.key:
        url, validator = asyncio.run(find_validator(int(os.environ["BLIN_NETUID"]), a.validator))
        return print(ask_key(url, identity(), validator))
    from rich.console import Console
    out = sys.stdout
    console = Console(file=out)  # not the current sys.stdout: the log lines go elsewhere
    a.plain = a.plain or not console.is_terminal
    view = View(a.plain, a.name or default_name())

    def leave(*_):
        """At once, whatever the threads wait for (a download, the network): the validator sees the connection close."""
        try:
            if view.live:
                view.live.stop()
            elif not a.plain:
                console.set_alt_screen(False)
            os.write(out.fileno(), b"\nLeft the network. Run blin again to come back.\n")
        finally:
            os._exit(0)
    if signal.getsignal(signal.SIGINT) != signal.SIG_IGN:  # ignored under nohup
        signal.signal(signal.SIGINT, leave)

    with_parent()
    if INSTALLED.exists() and "BLIN_PARENT" not in os.environ:
        if INSTALLED.read_text().strip() != VERSION or newer():  # the first: an update was stopped halfway
            update()
        threading.Thread(target=follow_versions, args=(view,), daemon=True).start()
    if a.card is None and not a.cpu:
        HOME.mkdir(parents=True, exist_ok=True)
        others.extend(other_cards(lambda i: HOME / f"card-{i + 1}.log"))
    if a.plain:
        print(f"BLIN {VERSION}\n{NOTICE}", flush=True)
        return asyncio.run(run(a, view))
    HOME.mkdir(parents=True, exist_ok=True)
    with open(HOME / "client.log", "w", buffering=1) as log, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
        view.open(console)
        try:
            asyncio.run(run(a, view))
        finally:
            view.live.stop()


if __name__ == "__main__":
    main()
