"""A computer lent to BLIN for an hour or two, which must be left as it was found (mission/start.sh).

It obeys the pilot (mission/pilot.py): it lends its memory to the model of the moment, or runs the validator, and says what it does. All that it writes
is in one folder of the computer's own disk. It deletes this folder when the pilot asks, on Ctrl-C, when the session ends, or when it has heard nothing
of the pilot for a long time. Then it says what is left: nothing."""

import argparse
import asyncio
import contextlib
import json
import os
import platform
import random
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from argparse import Namespace
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import websockets

from mission import wire

MARK = "blin-mission-"  # what the name of the folder that will be deleted starts with
LOST_S, NEVER_S = 45 * 60, 4 * 3600  # without the pilot: after it was there, and if it never came
KEEP_MIB = 1536  # memory that stays free for the computer itself, or 10 % of what it has
RETRY = 1.0
SPARE = 6  # calls to the pilot that wait for somebody


def read(path: str) -> str:
    try:
        return Path(path).read_text(errors="replace")
    except OSError:
        return ""


def free_mib() -> float:
    """Memory that nobody uses now, without what the computer needs to stay comfortable."""
    if platform.system() == "Darwin":
        return int(subprocess.check_output(["sysctl", "-n", "hw.memsize"])) / 2**20 * 0.45
    said = {k: int(v) / 1024 for k, v in re.findall(r"^(\w+):\s+(\d+) kB", read("/proc/meminfo"), re.M)}
    total, free = said["MemTotal"], said["MemAvailable"]
    limit = read("/sys/fs/cgroup/memory.max").strip()
    if limit.isdigit():  # a container
        total = min(total, int(limit) / 2**20)
        used = re.search(r"^anon (\d+)", read("/sys/fs/cgroup/memory.stat"), re.M)
        free = min(free, total - (int(used[1]) / 2**20 if used else 0))
    return max(free - max(min(KEEP_MIB, total / 4), total * 0.1), 0.0)


def cores() -> int:
    """The real ones: two threads of the same core only get in each other's way."""
    if platform.system() == "Darwin":
        return int(subprocess.check_output(["sysctl", "-n", "hw.perflevel0.physicalcpu"]))
    pairs = set(re.findall(r"physical id\s*:\s*(\d+).*?core id\s*:\s*(\d+)", read("/proc/cpuinfo"), re.S))
    return max(min(len(pairs) or 10**6, len(os.sched_getaffinity(0))), 1)


def graphics() -> list[str]:
    """What the computer has, even if this version does not compute on it."""
    try:
        said = subprocess.run(["lspci"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [line.split(": ", 1)[1][:70] for line in said.splitlines() if re.search(r"VGA|3D controller|Display controller", line)]


def bench() -> dict:
    """Billions of operations a second, and GB of memory copied in a second."""
    a, best = np.random.default_rng(0).random((1536, 1536), np.float32), 1e9
    for _ in range(3):
        t0 = time.perf_counter()
        a @ a
        best = min(best, time.perf_counter() - t0)
    n = min(os.cpu_count() or 1, 8)
    x, y = (np.zeros((n, 1 << 25), np.uint8) for _ in "xy")
    x[:] = y[:] = 1
    with ThreadPoolExecutor(n) as pool:
        t0 = time.perf_counter()
        for _ in range(3):
            list(pool.map(lambda i: np.copyto(y[i], x[i]), range(n)))
    return {"gflops": round(2 * len(a) ** 3 / best / 1e9), "copy_gb_s": round(3 * 2 * x.nbytes / (time.perf_counter() - t0) / 1e9, 1)}


def local_ip() -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("10.255.255.255", 1))  # nothing is sent
        return s.getsockname()[0]


def facts() -> dict:
    cpu = re.search(r"model name\s*:\s*(.+)", read("/proc/cpuinfo"))
    system = re.search(r'PRETTY_NAME="?([^"\n]+)', read("/etc/os-release"))
    total = re.search(r"MemTotal:\s+(\d+)", read("/proc/meminfo"))
    from blin.worker import device_name
    return {"host": socket.gethostname().split(".")[0][:24], "ip": local_ip(), "cpu": (cpu[1] if cpu else device_name()).strip()[:60], "cores": cores(),
            "threads": os.cpu_count(), "ram_mib": round(int(total[1]) / 1024 if total else free_mib() / 0.45), "gpu": graphics(),
            "os": system[1] if system else f"{platform.system()} {platform.release()}", **bench()}


class Child:
    """A program with all those that it starts. What it says on lines that begin with @ is for us."""

    def __init__(self, args: list[str], hear, env=None):
        self.p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                                  env=os.environ | (env or {}), start_new_session=True)
        threading.Thread(target=self.listen, args=(hear,), daemon=True).start()

    def listen(self, hear):
        for line in self.p.stdout:
            hear(line.rstrip())

    def tell(self, what: dict):
        try:
            self.p.stdin.write(json.dumps(what) + "\n")
            self.p.stdin.flush()
        except OSError:  # it is over
            pass

    def stop(self):
        for sig, wait in ((signal.SIGTERM, 4), (signal.SIGKILL, 4)):
            try:
                os.killpg(self.p.pid, sig)
            except (ProcessLookupError, PermissionError):
                break
            try:
                self.p.wait(wait)
            except subprocess.TimeoutExpired:
                continue
        try:  # what it started may outlive it
            os.killpg(self.p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass


class Agent:
    def __init__(self, code: str, at: str, home: Path, base: int, label: str | None):
        self.code, self.at, self.home, self.base, self.label = code, at, home, base, label
        self.id, self.seed = secrets.token_hex(4), secrets.token_bytes(32)
        from bittensor.wallet import Keypair
        self.key = Keypair.create_from_seed(self.seed, crypto_type=1).ss58_address
        self.models = Path(os.environ["BLIN_MODELS"])
        self.doing, self.why = "getting ready", ""
        self.got, self.layers, self.reach, self.speed, self.done, self.order = (0, 0), None, {}, None, 0, None
        self.said: deque[str] = deque(maxlen=3000)
        self.log: deque[str] = deque(maxlen=400)
        self.miner = self.chief = self.calls = None
        self.cheats = False
        self.started, self.heard, self.over, self.news = time.time(), None, False, {}
        self.facts, self.mem, self.eyes = {}, 0.0, None  # mem: GB that it lends

    # ---- what it does -------------------------------------------------------------------------

    def hear_miner(self, line: str):
        self.log.append(line)
        if line.startswith("@got "):
            done, total = map(int, line.split()[1:])
            self.got, self.doing = (done, total), "downloading its layers"
        elif m := re.match(r"assigned layers \[(\d+), (\d+)\)", line):
            self.layers, self.doing = (int(m[1]), int(m[2])), "loading its layers"
        elif line.startswith("@ready"):
            self.doing = "cheating on purpose" if self.cheats else "computing"
        elif line == "standby":
            self.layers, self.doing = None, "waiting"
        elif line.startswith("@why "):
            self.why = line[5:]

    def hear_chief(self, line: str):
        self.said.append(line) if line.startswith("@") else self.log.append(line)

    async def doors(self, at: str):
        """A firewall may let nobody call the validator: then it calls the pilot, which passes it those who come (Pilot.relay). A few calls wait in advance."""
        at, busy = at.replace("http", "ws", 1) + "/door", set()

        async def wait():
            while not self.over:
                try:
                    ws = await websockets.connect(at, max_size=None, compression=None, additional_headers=wire.ticket(self.code, self.id))
                    task = asyncio.create_task(self.pour(ws, await ws.recv()))
                    busy.add(task)  # asyncio forgets a task that nobody holds
                    task.add_done_callback(busy.discard)
                except (OSError, TimeoutError, websockets.WebSocketException):
                    await asyncio.sleep(2)
        await asyncio.gather(*(wait() for _ in range(SPARE)))

    async def pour(self, ws, first: bytes):
        """Somebody came by this call: it goes to the validator of this computer."""
        async with ws:
            with contextlib.suppress(OSError, websockets.WebSocketException):
                reader, writer = await asyncio.open_connection("127.0.0.1", self.base + 1)

                async def back():
                    while data := await reader.read(1 << 16):
                        await ws.send(data)
                    await ws.close()
                answers = asyncio.create_task(back())
                try:
                    writer.write(first)
                    async for data in ws:
                        writer.write(data)
                        await writer.drain()
                finally:
                    writer.close()
                    answers.cancel()

    def quiet(self, *which: str):
        for name in which:
            if child := getattr(self, name):
                child.stop()
                setattr(self, name, None)

    def lend(self, o: dict, cheat: bool = False):
        self.quiet("miner")
        self.layers, self.got, self.why, self.doing, self.cheats = None, (0, 0), "", "joining", cheat
        mem = min(free_mib(), o.get("lend_mib") or 1e9)
        keep = o["model"].split("@")[0].split("/")
        for old in self.models.glob("*--*"):  # the layers of the models before
            if old.name != "--".join(keep[:2]):
                shutil.rmtree(old, ignore_errors=True)
        to = o["url"].replace("PILOT", urllib.parse.urlsplit(self.at).hostname)
        args = [sys.executable, "-m", "mission.agent", "lend", "--to", to, "--hotkey", o["hotkey"], "--label", o["label"], "--mem", f"{mem:.0f}",
                "--port", str(self.base + 2), "--threads", str(cores()), *(["--cheat"] if cheat else [])]
        self.miner = Child(args, self.hear_miner, {"BLIN_MISSION_SEED": self.seed.hex()})

    def knock(self, them: list):
        """Which of the others it reaches without going out of the school, and in how many ms."""
        def one(m):
            best = None
            for _ in range(3):
                t0 = time.perf_counter()
                try:
                    socket.create_connection((m[1], m[2]), timeout=2).close()
                except OSError:
                    return m[0], None
                best = min(best or 1e9, (time.perf_counter() - t0) * 1000)
            return m[0], round(best, 2)
        with ThreadPoolExecutor(16) as pool:
            self.reach = dict(pool.map(one, them))

    def fetch(self, model: str, seconds: float):
        """How many bytes a second it downloads, while all the others do too. Nothing of it is kept."""
        from blin.weights import AT_ONCE, BLOCK, File, source
        file, end = File(*source(model)), time.time() + seconds

        def one(i):
            n = 0
            while time.time() < end:
                at = random.randrange(file.size // BLOCK) * BLOCK
                n += len(file.read(at, min(at + BLOCK, file.size)))
            return n
        t0 = time.time()
        with ThreadPoolExecutor(AT_ONCE) as pool:
            self.speed = sum(pool.map(one, range(AT_ONCE))) / (time.time() - t0)

    def obey(self, o: dict):
        op = o["op"]
        if op == "knock":
            self.knock(o["them"])
        elif op == "fetch":
            self.doing = "measuring its access to the internet"
            self.fetch(o["model"], o["s"])
            self.doing = "waiting"
        elif op == "chief":
            self.quiet("miner", "chief")
            self.doing, self.layers = "running the validator", None
            self.chief = Child([sys.executable, "-m", "mission.chief"], self.hear_chief)
            self.chief.tell(o["stage"] | {"port": self.base + 1, "threads": cores()})
        elif op == "tell" and self.chief:
            self.chief.tell(o["what"])
        elif op == "doors" and not self.calls:
            self.calls = threading.Thread(target=asyncio.run, args=(self.doors(o["at"] or self.at),), daemon=True)
            self.calls.start()
        elif op == "lend":
            self.quiet("chief")
            self.order = o
            self.lend(o)
        elif op == "cut" and self.miner:  # by force: the others only see that it is gone
            self.quiet("miner")
            self.doing = "killed on purpose"
            threading.Timer(o["s"], lambda: self.over or self.miner or self.lend(self.order)).start()
        elif op == "cheat" and self.miner:
            self.lend(self.order, cheat=True)
            self.doing = "cheating on purpose"
        elif op == "idle":
            self.quiet("miner", "chief")
            self.doing, self.layers = "waiting", None
        elif op == "wipe":
            self.over = True

    # ---- the pilot ----------------------------------------------------------------------------

    def state(self) -> dict:
        from blin.weights import room
        if not self.miner:  # what a model takes is lent too
            self.mem = free_mib() / 1024
        return {"id": self.id, "key": self.key, "facts": self.facts, "free_mib": round(free_mib()), "disk_mib": round(room() / 2**20),
                "doing": self.doing, "why": self.why, "got": self.got, "layers": self.layers, "reach": self.reach, "speed": self.speed, "done": self.done,
                "port": self.base, "crashed": bool(self.chief and self.chief.p.poll()), "log": list(self.log)[-6:]}

    def talk(self):
        """Tells the pilot what it does and obeys, until it is over."""
        there, orders = False, ThreadPoolExecutor(1)
        while not self.over:
            some = []
            while len(some) < min(len(self.said), 400) and sum(map(len, some)) < 3e6:
                some.append(self.said[len(some)])
            try:
                told = wire.post(self.at, self.code, self.state() | {"said": some})
            except Exception as e:
                there, self.why = False, f"no answer from the pilot yet ({e})"
            else:
                for _ in some:
                    self.said.popleft()
                if not there:
                    self.why = ""
                there, self.heard, self.news = True, time.time(), told.get("news", {})
                for o in told["orders"]:
                    if o["no"] > self.done:
                        self.done = o["no"]
                        orders.submit(self.safely, o) if o["op"] != "wipe" else self.obey(o)
            if time.time() - (self.heard or self.started) > (LOST_S if self.heard else NEVER_S):
                self.over = True
            time.sleep(RETRY if there else 3)
        self.leave(there)

    def safely(self, o: dict):
        try:
            self.over or self.obey(o)
        except Exception as e:
            self.why = f"{o['op']}: {type(e).__name__} {e}"
            self.speed = self.speed or (0 if o["op"] == "fetch" else None)

    def leave(self, there: bool):
        """Nothing stays: no program, no file. The folder that holds this very program goes with the rest."""
        self.doing = "removing BLIN"
        self.eyes.join(3)  # the terminal is back as it was
        print("\n  Removing BLIN from this computer...", flush=True)
        self.quiet("miner", "chief")
        os.chdir("/")
        for _ in range(3):
            shutil.rmtree(self.home, ignore_errors=True)
            if not self.home.exists():
                break
            time.sleep(0.5)
        left = sum(1 for _ in self.home.rglob("*")) + 1 if self.home.exists() else 0
        self.doing = "clean" if not left else f"{left} files could not be deleted in {self.home}"
        for _ in range(3 if there else 0):
            try:
                wire.post(self.at, self.code, {"id": self.id, "key": self.key, "clean": not left, "doing": self.doing}, timeout=5)
                break
            except Exception:
                time.sleep(1)

    # ---- the terminal -------------------------------------------------------------------------

    def look(self) -> dict:
        return {"host": self.facts.get("host", ""), "facts": self.facts, "mem": self.mem, "doing": self.doing, "got": self.got, "layers": self.layers, "why": self.why,
                "linked": bool(self.heard), "news": self.news}

    def show(self):
        if sys.stdout.isatty():
            from rich.console import Console, Group
            from rich.live import Live

            from mission import screen
            with Live(console=(console := Console()), screen=True, auto_refresh=False) as live:
                while not self.over:
                    try:
                        live.update(Group(*screen.face(self.look(), *console.size, time.time())), refresh=True)
                    except Exception as e:  # a drawing must not stop the computer
                        self.log.append(f"screen: {type(e).__name__} {e}")
                    time.sleep(0.12)
            return
        last = ""
        while not self.over:
            now = f"{self.doing} {self.got if 'download' in self.doing else ''} {self.why}"
            if now != last:
                print(now, flush=True)
            last = now
            time.sleep(1)

    def run(self):
        def stop(*_):
            self.over = True
        for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(s, stop)
        while True:
            try:
                door = socket.create_server(("0.0.0.0", self.base), backlog=64)  # the others knock on it, nothing else
                break
            except OSError:  # another program of this computer has it
                self.base += 10

        def answer():
            while True:
                door.accept()[0].close()
        threading.Thread(target=answer, daemon=True).start()
        awake = None
        if program := shutil.which("gnome-session-inhibit"):  # no sleep while it computes
            awake = Child([program, "--inhibit", "idle:suspend", "--inhibit-only"], lambda line: None)
        self.eyes = threading.Thread(target=self.show, daemon=True)
        self.eyes.start()
        self.doing = "measuring this computer"
        self.facts = facts() | ({"host": self.label} if self.label else {})
        self.doing = "waiting"
        self.talk()
        if awake:
            awake.stop()
        with contextlib.suppress(OSError):  # the terminal may be closed
            print("\n  \033[1;32m✓ clean\033[0m  Nothing of BLIN is left on this computer. Thank you!\n" if self.doing == "clean" else f"\nBLIN: {self.doing}", flush=True)
        os._exit(0 if self.doing == "clean" else 1)


# ---- a machine of the network, with a key of its own and no chain ------------------------------------------------------------------

def lend(a):
    from bittensor.wallet import Keypair

    from blin import miner, worker
    key = Keypair.create_from_seed(bytes.fromhex(os.environ["BLIN_MISSION_SEED"]), crypto_type=1)
    miner.common.wallet = lambda *_: Namespace(hotkey=key)
    os.environ.setdefault("BLIN_NETUID", "733")

    async def find(netuid, url):
        return a.to, a.hotkey
    miner.find_validator = find

    def told(self, done, total):
        if done == total or time.monotonic() - self.said > 1:
            self.said = time.monotonic()
            print(f"@got {done} {total}", flush=True)
    load = worker.Holder.load

    def loaded(self, *args, **kw):
        try:
            made = load(self, *args, **kw)
        except Exception as e:
            print(f"@why {type(e).__name__}: {e}", flush=True)
            raise
        if made:
            print("@ready", flush=True)
        return made
    worker.Holder.told, worker.Holder.load = told, loaded
    asyncio.run(miner.run(Namespace(wallet="", hotkey="mission", key=False, validator=None, threads=a.threads, like=None, slow=1.0, cheat=0.0 if a.cheat else None,
                                    label=a.label, mem_mib=a.mem, cpu=False, card=None, port=a.port)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--code", default=os.environ.get("BLIN_CODE"))
    ap.add_argument("--at", default=os.environ.get("BLIN_AT", wire.SITE), help="address of the pilot, when the site does not lead to it")
    ap.add_argument("--home", type=Path, help=f"the folder that it deletes at the end; its name starts with {MARK}")
    ap.add_argument("--ports", type=int, default=8764, help="the first of the three that it opens")
    ap.add_argument("--label", default=os.environ.get("BLIN_LABEL"))
    sub = ap.add_subparsers(dest="part")
    p = sub.add_parser("lend")
    for name, kind in (("to", str), ("hotkey", str), ("label", str), ("mem", float), ("port", int), ("threads", int)):
        p.add_argument(f"--{name}", type=kind)
    p.add_argument("--cheat", action="store_true")
    a = ap.parse_args()
    if a.part == "lend":
        return lend(a)
    if not a.code:
        raise SystemExit("the code of the mission is missing: it is in the file `code` of the USB key")
    home = (a.home or Path(tempfile.mkdtemp(prefix=MARK))).resolve()
    if not home.name.startswith(MARK):
        raise SystemExit(f"{home} will be deleted at the end: its name must start with {MARK}")
    os.environ["BLIN_MODELS"] = str(home / "models")  # never those of the owner of the computer
    os.environ["TMPDIR"] = tempfile.tempdir = str(home / "tmp")
    for d in ("models", "tmp"):
        (home / d).mkdir(exist_ok=True)
    Agent(a.code, a.at, home, a.ports, a.label).run()


if __name__ == "__main__":
    main()
