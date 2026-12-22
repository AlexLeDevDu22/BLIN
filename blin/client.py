"""BLIN test client: lend this computer to BLIN's test network, from a terminal (Linux or macOS).

    blin                  join, with a live view of this device and of the network
    blin --plain          the same as plain log lines (a server, a Raspberry Pi over SSH)
    blin --memory 2048    memory lent to BLIN, in MiB (default 1024)

No wallet and no password: the client makes its own key (in ~/.config/blin) and the validator registers it
on the test subnet for you, like the iPhone and Mac app. Ctrl+C leaves the network. Installed with
scripts/install.sh, it keeps itself up to date.
This is the test version: the points it earns have no value.
"""

import argparse
import asyncio
import contextlib
import glob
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
from pathlib import Path

os.environ.setdefault("BLIN_NETWORK", "test")  # the client only ever joins BLIN's test subnet
os.environ.setdefault("BLIN_NETUID", "733")

import bittensor as bt  # noqa: E402
from bittensor.sp_core import Keypair  # noqa: E402

from blin.engines import gguf_path  # noqa: E402
from blin.miner import find_validator, handshake  # noqa: E402
from blin.worker import Holder, capabilities, device_name, device_resources, serve  # noqa: E402

HOME = Path(os.environ.get("BLIN_HOME", Path.home() / ".config" / "blin"))
ROOT = Path(__file__).resolve().parent.parent
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
LATEST = "https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/pyproject.toml"
INSTALLED = ROOT / ".git" / "blin-version"  # written by scripts/install.sh when it is done; a developer's copy has none
AGENT = {"User-Agent": f"blin-client/{VERSION}"}
COLORS = ["#2FC4AE", "#C9DA62", "#4FC3F7", "#FF9A5A", "#A98BF5", "#6CCB6A", "#F07FB0", "#5C82F5"]  # by uid, as the dashboard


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


def get(url: str) -> dict:
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=15))


class Counting(Holder):
    """The worker's shard, plus what the view shows: tokens computed and the layers being loaded."""
    tokens, loading = 0, None

    def load(self, model, quant, l0, l1, *rest):
        self.loading = l0 is not None
        try:
            return super().load(model, quant, l0, l1, *rest)
        finally:
            self.loading = False

    def forward(self, frames):
        self.tokens += sum(h["n"] for h, _ in frames)
        return super().forward(frames)


class View:
    """What the app shows, in a terminal: a live panel, or one line per change with --plain."""

    def __init__(self, plain: bool, name: str):
        self.plain, self.name, self.title, self.text, self.state, self.me = plain, name, "", "", None, None
        self.holder: Counting | None = None
        self.said, self.said_at = None, 0.0
        self.live = self.spinner = self.console = None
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
        return f" ({self.holder.tokens:,} tokens computed, {d['audits_ok']} audits passed)" if d and self.holder else ""

    def follow(self, state: dict):
        """The network's state, as the validator publishes it: says what this device does now."""
        self.state = state
        d = self.mine()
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

        head = Table.grid(expand=True)
        head.add_column()
        head.add_column(justify="right")
        head.add_row(Text.assemble(("BLIN", "bold #F4EBDA"), (f"  {VERSION}", "#7F8EA6")), Text.assemble((" Test version. Points have no value. ", "#EDBE4F on #2A2412")))
        rows = [head, Text(""), Text(f"My {self.name}", style="bold #F4EBDA"), self.status(), Text(self.text, style="#9AA8BE")]
        s, d = self.state, self.mine()
        if not self.placed:
            rows += [Text(""), Text(NOTICE.strip("\n"), style="#9AA8BE")]
        elif s:
            n = s["n_layer"]
            if d and d.get("layers"):
                a, b = d["layers"]
                bar = Text()
                for i in range(n):
                    bar.append("▮", style=COLORS[d["uid"] % 8] if a <= i < b else "#2C4162")
                rows += [Text(""), bar + Text(f"  layers {a + 1}–{b} of {n}", style="#9AA8BE")]
            stats = Table.grid(padding=(0, 3))
            for _ in range(3):
                stats.add_column()
            stats.add_row(Text("Tokens computed", style="#9AA8BE"), Text("Audits passed", style="#9AA8BE"), Text("Test points", style="#9AA8BE"))
            stats.add_row(Text(f"{self.holder.tokens if self.holder else 0:,}", style="bold"),
                          Text(f"{d['audits_ok'] if d else 0}", style="bold #5DD39E"), Text(f"{d['earned'] if d else 0:,}", style="bold #EDBE4F"))
            rows += [Text(""), stats, Text(""), self.network(s)]
        rows += [Text(""), Text("Ctrl+C leaves the network.", style="#7F8EA6")]
        return Panel(Group(*rows), border_style="#2C4162", padding=(1, 2), width=min(78, self.console.width))

    def network(self, s: dict):
        from rich.console import Group
        from rich.table import Table
        from rich.text import Text

        by_uid = {d["uid"]: d for d in s["devices"]}
        lines = s.get("lines") or []
        t = Table.grid(padding=(0, 2))
        t.add_column()
        t.add_column()
        t.add_column()
        count = sum(len(line) for line in lines)
        title = Text.assemble(("The network, live   ", "bold #F4EBDA"), (
            f"{count} device{'s' * (count != 1)} run {s.get('model_name', 'one model')} together" if count else
            "no line yet: it waits for enough memory", "#9AA8BE"))
        n = s["n_layer"]
        for line in lines:
            for part in line:
                d = by_uid.get(part["uid"], {})
                bar = Text()
                for i in range(n):
                    bar.append("▮", style=COLORS[part["uid"] % 8] if part["l0"] <= i < part["l1"] else "#1A2638")
                you = " (you)" if d.get("hotkey") == self.me else ""
                t.add_row(Text(f"{d.get('name', '?')}{you}", style="bold" if you else ""), bar,
                          Text(f"{part['l0'] + 1}–{part['l1']}", style="#9AA8BE"))
        return Group(title, t)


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
                return url, validator, base, await asyncio.to_thread(get, f"{base}/api/state")
            except Exception as e:
                if not view.plain:  # the reason, for client.log
                    print(f"no network: {type(e).__name__}: {e}", flush=True)
                view.say(*why(e, chain and not a.validator))
                await asyncio.sleep(10)

    url, validator, base, state = await reach()
    model, quant = state["model"], state["quant"]
    await asyncio.to_thread(download, model, quant, view)

    cpus = device_resources()[0]
    gpu = platform.system() == "Darwin" and platform.machine() == "arm64" and not a.cpu
    holder = Counting("llama", a.threads or max(1, round(cpus)), 99 if gpu else 0)
    view.holder = holder
    hello = capabilities(view.name, a.memory)
    if not gpu:
        hello["gpu"] = None

    def poll():
        while True:
            try:
                view.follow(get(f"{base}/api/state"))
            except (OSError, ValueError):
                if view.state:  # said once: what comes next is said by reach()
                    view.state = None
                    view.say("Connection lost", "The network stopped answering. This computer tries to come back.")
            time.sleep(3)
    threading.Thread(target=poll, daemon=True).start()
    view.say("Connecting", "The validator checks this computer's key, then measures it.")

    while True:
        try:
            await serve(url, hello, holder, *handshake(me, validator), stop_after_errors=3)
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


def download(model: str, quant: str, view: View):
    """The model's weights, once, before serving: the validator does not wait for a download."""
    done = threading.Event()

    def watch():
        while not done.wait(1):
            part = sum(os.path.getsize(p) for p in glob.glob(str(Path.home() / ".cache/huggingface/hub/*/blobs/*.incomplete")))
            if part:
                view.say("Downloading the model", f"{part / 1e6:,.0f} MB so far. Once: it stays on this computer.")
    if not view.plain:
        from huggingface_hub.utils import disable_progress_bars
        disable_progress_bars()
    threading.Thread(target=watch, daemon=True).start()
    try:
        gguf_path(model, quant)
    finally:
        done.set()


def newer() -> bool:
    """Whether a newer version is published. Without an answer, this one goes on."""
    number = lambda v: tuple(map(int, v.split(".")))
    try:
        with urllib.request.urlopen(urllib.request.Request(LATEST, headers=AGENT), timeout=5) as r:
            return number(tomllib.loads(r.read().decode())["project"]["version"]) > number(VERSION)
    except (OSError, ValueError, KeyError):
        return False


def restart():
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
    ap.add_argument("--memory", type=float, default=1024, metavar="MIB", help="memory lent to BLIN (default 1024)")
    ap.add_argument("--name", help="name shown on the network (default: Mac, Raspberry Pi or Linux PC)")
    ap.add_argument("--cpu", action="store_true", help="do not use the GPU of a Mac")
    ap.add_argument("--threads", type=int, default=0, help="CPU threads (default: all cores)")
    ap.add_argument("--version", action="version", version=f"BLIN {VERSION}")
    ap.add_argument("--validator", help="wss://HOST/ws, to skip looking the validator up on chain")
    a = ap.parse_args()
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

    if INSTALLED.exists():
        if INSTALLED.read_text().strip() != VERSION or newer():  # the first: an update was stopped halfway
            update()
        threading.Thread(target=follow_versions, args=(view,), daemon=True).start()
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
