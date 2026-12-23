"""Films the raw footage of the BLIN demo video from the live dashboard, scene by scene.

    scripts/demo.sh up
    uv run python scripts/video/record.py                 # all scenes, into demo-video/raw (about 15 min)
    uv run python scripts/video/record.py --only ask      # film some scenes again
    uv run python scripts/video/record.py --only real     # the real network: run the validator on the testnet first
    uv run python scripts/video/record.py --phone app.mov join=2 download=9.5 work=31   # the app, filmed by the iPhone
    uv run python scripts/video/build.py                  # edits them into demo-video/blin-demo.mp4

Nothing is staged on the page: no caption, no camera, real devices, real answers. Titles, camera moves
and music are added by the edit (film.js), which finds its way with the marks written here: the moment
and the place of each thing that happened, in scenes.json. Start from a cool machine: a fanless laptop
slows down after a few minutes.
"""
import argparse
import asyncio
import json
import subprocess
import time
import os
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path

from cdp import Chrome

ROOT = Path(__file__).resolve().parents[2]
URL = os.environ.get("BLIN_URL", "http://localhost:8765")  # the real network: http://localhost:8766 (scripts/testnet.sh)
DEVICES = ["gpu-server", "cpu-server", "mini-pc", "workstation", "old-pc", "old-server"]  # in the order they join
SCENES = ["join", "ask", "proof", "flow", "grow", "unplug", "cheat"]  # on the simulation
QUESTION = "In two sentences, why is it useful to split a big task among many small computers?"
STORY = "Write a short story about an old laptop that learned to think."


def docker(*args):
    subprocess.run(["docker", *args], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def api(path: str, body=None) -> dict:
    data = None if body is None else json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(URL + path, data, {"content-type": "application/json"}), timeout=60) as r:
        return json.load(r)


async def until(cond, timeout: float, every: float = 0.25):
    """Polls the validator's state until cond(state) is truthy; returns that value (None on timeout)."""
    end = time.time() + timeout
    while time.time() < end:
        try:
            if v := cond(await asyncio.to_thread(api, "/api/state")):
                return v
        except OSError:
            pass
        await asyncio.sleep(every)
    print(f"  (timed out after {timeout:.0f} s)", flush=True)
    return None


def serving(*names):
    """All these devices, and no other, are on lines that work."""
    def check(s):
        uid = {d["name"]: d["uid"] for d in s["devices"]}
        lines = [x for line in s["lines"] for x in line]
        return all(x["ready"] for x in lines) and sorted(x["uid"] for x in lines) == sorted(uid.get(n, -1) for n in names)
    return check


def mine(since: float):
    return lambda s: next((r for r in s["requests"] if r["kind"] == "user" and r["t"] > since - 2), None)


class Film:
    def __init__(self, chrome: Chrome, out: Path):
        self.c, self.out = chrome, out
        self.index = out / "scenes.json"
        self.scenes = json.loads(self.index.read_text()) if self.index.exists() else {}

    @asynccontextmanager
    async def scene(self, name: str):
        folder = self.out / name
        for f in folder.glob("*.jpg"):
            f.unlink()
        print(f"scene {name}", flush=True)
        self.now = {"t0": time.time(), "marks": {}, "facts": {}}
        await self.c.record(folder)
        await asyncio.sleep(0.5)
        try:
            yield self.now["facts"]
        finally:
            await self.c.stop()
            self.now["t1"] = time.time()
            self.scenes[name] = self.now
            self.index.write_text(json.dumps(self.scenes, indent=1))

    async def mark(self, name: str, *selectors: str):
        """Remembers this moment, and where these elements are on the page (their union)."""
        box = None
        if selectors:
            box = await self.c.js(f"""(() => {{
              const r = {json.dumps(selectors)}.map(s => document.querySelector(s).getBoundingClientRect());
              const x = Math.min(...r.map(b => b.left)), y = Math.min(...r.map(b => b.top));
              return [x, y, Math.max(...r.map(b => b.right)) - x, Math.max(...r.map(b => b.bottom)) - y].map(Math.round); }})()""")
        self.now["marks"][name] = {"t": time.time(), "box": box}

    async def click(self, name: str, selector: str):
        await self.mark(name, selector)
        await self.c.click(selector)

    async def open(self, lab=False, settle=4.0):
        await self.c.goto("about:blank", settle=0.2)  # the same page with another #hash would not load again
        await self.c.goto(URL + ("/#lab" if lab else "/"), settle=settle)


async def join(f: Film):
    """The whole model, alone, then six devices join, are measured and share its layers."""
    docker("stop", "-t", "0", *(f"blin-{d}-1" for d in DEVICES))
    docker("restart", "-t", "0", "blin-validator-1")
    await until(lambda s: True, 120)
    await f.open(settle=5)
    async with f.scene("join") as facts:
        await f.mark("all", "#stage")
        await asyncio.sleep(2.5)
        start = time.time()
        for d in DEVICES:
            await f.mark(d)
            docker("start", f"blin-{d}-1")
            await asyncio.sleep(0.4)
        await until(lambda s: s["lines"], 240)
        await f.mark("plan")
        await until(serving(*DEVICES), 240)
        await f.mark("ready")
        facts["seconds"] = round(time.time() - start, 1)
        await asyncio.sleep(14)


async def flow(f: Film):
    """Full speed, then one word in slow motion through every device of its line."""
    await f.open()
    async with f.scene("flow") as facts:
        await f.mark("stage", "#stage")
        await f.mark("speed", "#speed")
        await asyncio.sleep(9)
        await f.click("slow", "#slow")
        track = []  # where the word is, for the camera to follow it
        for _ in range(130):
            at = await f.c.js("(() => { const s = stage.follow?.spark, b = stage.box.getBoundingClientRect(); return s && s.x ? [b.x + s.x, b.y + s.L.cy] : null; })()")
            track.append([time.time(), *(at or [None, None])])
            await asyncio.sleep(0.2)
        f.now["track"] = track
        await f.click("fast", "#slow")
        await asyncio.sleep(5)


async def ask(f: Film):
    await f.open(lab=True)
    async with f.scene("ask") as facts:
        await f.mark("lab", "#lab")
        await f.mark("stage", "#stage")
        await asyncio.sleep(0.6)
        await f.click("field", "#prompt")
        await f.c.type("#prompt", QUESTION, per_char=0.035)
        await asyncio.sleep(0.4)
        start = time.time()
        await f.click("send", "#send")
        await until(lambda s: (r := mine(start)(s)) and r["tokens"] > 0, 60)
        await f.mark("first")
        r = await until(lambda s: (r := mine(start)(s)) and r["status"] != "running" and r, 120)
        await f.mark("done", "#result")
        facts.update(tokens=r and r["tokens"], tok_s=r and r.get("tok_s"), devices=r and len(r["chain"]))
        await asyncio.sleep(4)


async def proof(f: Film):
    """The checks and the pay, once both have settled."""
    await until(lambda s: s["stats"]["uptime_s"] > 330, 400, every=2)
    await f.open()
    async with f.scene("proof") as facts:
        await f.mark("check", "#check")
        await f.mark("pay", "#pay")
        end, before = time.time() + 30, True
        while time.time() < end:  # the moments the dashboard says that a device did its work
            ok = await f.c.js("/really did its work/.test(document.querySelector('#check').innerText)")
            if ok and not before:
                await f.mark(f"match{sum(m.startswith('match') for m in f.now['marks'])}")
            before = ok
            await asyncio.sleep(0.1)
        s = api("/api/state")
        facts.update(audits=s["stats"]["audits"], curve=s["curve"]["points"], pay={d["name"]: [d["compute_share"], d["pay_share"]] for d in s["devices"]})


async def grow(f: Film):
    """Another device joins from the Lab: every line is shared out again."""
    await f.open(lab=True)
    await f.c.click("#tab-devices")
    await asyncio.sleep(0.8)
    async with f.scene("grow") as facts:
        await f.mark("lab", "#lab")
        await f.mark("stage", "#stage")
        await asyncio.sleep(0.8)
        await f.click("add", "#rig-add")
        await asyncio.sleep(0.7)
        await f.c.js("(() => { const s = document.querySelector('#rig-preset'), o = [...s.options].find(o => /laptop/i.test(o.text));"
                     " if (o) { s.value = o.value; s.dispatchEvent(new Event('change', {bubbles: true})); }"
                     " document.querySelector('#rig-name').value = ''; })()")
        await asyncio.sleep(0.4)
        await f.c.type("#rig-name", "new-server", per_char=0.06)
        await asyncio.sleep(0.5)
        start = time.time()
        await f.click("ok", "#rig-ok")
        await until(lambda s: any(d["name"] == "new-server" for d in s["devices"]), 60)
        await f.mark("joined")
        await until(serving(*DEVICES, "new-server"), 120)
        await f.mark("ready")
        facts["seconds"] = round(time.time() - start, 1)
        await asyncio.sleep(10)
    api("/api/lab/new-server/remove", {})
    await until(serving(*DEVICES), 120)


async def unplug(f: Film):
    """A device is cut off in the middle of the answer it is writing."""
    await f.open(lab=True)
    uid = next(d["uid"] for d in api("/api/state")["devices"] if d["name"] == "workstation")
    await f.c.js(f"(() => {{ const s = document.querySelector('#line'), o = [...s.options].find(o => o.value.split(',').includes('{uid}'));"
                 f" if (o) s.value = o.value; document.querySelector('#prompt').value = {json.dumps(STORY)}; }})()")
    async with f.scene("unplug") as facts:
        await f.mark("lab", "#lab")
        await f.mark("stage", "#stage")
        start = time.time()
        await f.click("send", "#send")
        await until(lambda s: (r := mine(start)(s)) and r["tokens"] > 12, 60)
        await f.c.click("#tab-devices")
        await asyncio.sleep(1.5)
        await f.click("unplug", "#rigs [data-act=unplug][data-name=workstation]")
        cut = time.time()
        await until(lambda s: any(d["name"] == "workstation" and d["role"] == "offline" for d in s["devices"]), 30, every=0.1)
        await f.mark("gone")
        rest = [d for d in DEVICES if d != "workstation"]
        await until(serving(*rest), 120)
        await f.mark("ready")
        facts["seconds"] = round(time.time() - cut, 1)
        # its answer stopped with the line: wait for the page to write new words
        written, end = "document.querySelector('#result').textContent.length", time.time() + 60
        before = await f.c.js(written)
        while time.time() < end and await f.c.js(written) < before + 12:
            await asyncio.sleep(0.15)
        await f.mark("again")
        facts["words"] = round(time.time() - cut, 1)
        await asyncio.sleep(9)
        await f.click("plug", "#rigs [data-act=plug][data-name=workstation]")
        await until(serving(*DEVICES), 120)
        await f.mark("back")
        await asyncio.sleep(5)


async def cheat(f: Film):
    """A device works honestly, then sends made-up numbers, until a check meets one."""
    await f.open()
    async with f.scene("cheat") as facts:
        await f.mark("stage", "#stage")
        await f.mark("check", "#check")
        await asyncio.sleep(1)
        start = time.time()
        await f.mark("plug")
        api("/api/lab/cheater/plug", {})
        await until(serving(*DEVICES, "cheater"), 120)
        await f.mark("joined")
        # its line starts to write nonsense: alphabets that no question asks for
        odd = "/[\\u0600-\\u06ff\\u3040-\\u30ff\\u4e00-\\u9fff\\uac00-\\ud7af]/"
        lying = f"[...document.querySelectorAll('.lane')].find(l => {odd}.test(l.querySelector('.ans').textContent))"
        end = time.time() + 300
        while time.time() < end and not await f.c.js(f"!!{lying}"):
            await asyncio.sleep(0.1)
        await f.c.js(f"{lying}?.setAttribute('data-lies', '')")
        await f.mark("lies", "[data-lies]" if await f.c.js("!!document.querySelector('[data-lies]')") else "#stage")
        caught = await until(lambda s: s["stats"]["caught"] > 0, 400)
        await f.mark("caught")
        end = time.time() + 20
        while time.time() < end and not await f.c.js("/made-up/i.test(document.querySelector('#check').innerText)"):
            await asyncio.sleep(0.1)
        await f.mark("verdict")
        facts["seconds"] = round(time.time() - start, 1)
        await until(serving(*DEVICES), 60)
        await f.mark("ready")
        await asyncio.sleep(8)
        if not caught:
            print("  the cheater was not caught in time", flush=True)
    api("/api/lab/cheater/unplug", {})


async def real(f: Film):
    """The public testnet, as it is: a Mac, a Raspberry Pi and an iPhone on one line."""
    await f.open(settle=6)
    async with f.scene("real") as facts:
        s = api("/api/state")
        name = {d["uid"]: "iphone" if "iphone" in d["name"].lower() else "pi" if "pi" in d["name"].lower() else "mac" for d in s["devices"]}
        facts["line"] = [[name[x["uid"]], x["l0"], x["l1"], x["uid"]] for x in max(s["lines"], key=len)]
        print("  line:", facts["line"], flush=True)
        await asyncio.sleep(2)
        await f.mark("all", "#stage")
        await asyncio.sleep(12)


def phone(out: Path, video: Path, marks: list[str], name: str = "phone"):
    """A screen recording of the app, cut into pictures like the other scenes."""
    folder = out / name
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.jpg"):
        old.unlink()
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", r"fps=30,scale=-2:min(1920\,ih)", "-q:v", "3", str(folder / "n%06d.jpg")], check=True)
    for n, picture in enumerate(sorted(folder.glob("n*.jpg"))):
        picture.rename(folder / f"{n / 30:.3f}.jpg")
    index = out / "scenes.json"
    scenes = json.loads(index.read_text())
    scenes[name] = {"marks": {k: {"t": float(v), "box": None} for k, v in (m.split("=") for m in marks)}, "facts": {}}
    index.write_text(json.dumps(scenes, indent=1))


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "demo-video/raw")
    ap.add_argument("--only", nargs="*", choices=[*SCENES, "real"], help="scenes to film again")
    ap.add_argument("--phone", nargs="+", metavar=("VIDEO", "MARK=SECONDS"), help="the app filmed on its device, and when: join, download, work")
    ap.add_argument("--name", default="phone", help="the footage's name: phone (the Mac app), iphone (filmed on the iPhone)")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.phone:
        return phone(a.out, Path(a.phone[0]), a.phone[1:], a.name)
    api("/api/testing", {"on": True})  # the film shows full lines: the validator's own questions run
    for name in a.only or SCENES:
        async with Chrome(1920, 1080, 1.5) as chrome:  # a fresh browser for each scene
            await globals()[name](Film(chrome, a.out))
    print(f"frames in {a.out}; next: uv run python scripts/video/build.py", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
