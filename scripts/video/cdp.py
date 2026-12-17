"""A small Chrome DevTools client: headless Chrome, screencast or exact frames to disk, input, script.

Only what the demo video needs; the frames are JPEGs named by the time they were painted.
"""
import asyncio
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import websockets

CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


class Chrome:
    def __init__(self, width=1920, height=1080, scale=1, flags=()):
        self.size = (width, height, scale)
        self.ids, self.waiting, self.frames, self.flags = 0, {}, None, list(flags)

    async def __aenter__(self):
        self.profile = tempfile.mkdtemp(prefix="blin-video-")
        w, h, scale = self.size
        self.proc = subprocess.Popen([CHROME, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={self.profile}",
                                      "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "--mute-audio",
                                      "--force-color-profile=srgb", "--disable-background-timer-throttling",
                                      "--disable-renderer-backgrounding", f"--force-device-scale-factor={scale}",
                                      # the window's own bar takes 87 px; emulating a size would film at scale 1 only
                                      f"--window-size={w},{h + 87}", "--allow-file-access-from-files", *self.flags, "about:blank"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        port_file = Path(self.profile) / "DevToolsActivePort"
        for _ in range(200):
            if port_file.exists() and port_file.read_text().strip():
                break
            await asyncio.sleep(0.05)
        port = port_file.read_text().split()[0]
        import urllib.request
        for _ in range(100):
            try:
                targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
                page = next(t for t in targets if t["type"] == "page")
                break
            except Exception:
                await asyncio.sleep(0.1)
        self.ws = await websockets.connect(page["webSocketDebuggerUrl"], max_size=64 * 1024 * 1024)
        self.reader = asyncio.create_task(self._read())
        await self.send("Page.enable")
        await self.send("Runtime.enable")
        return self

    async def __aexit__(self, *exc):
        self.reader.cancel()
        await self.ws.close()
        self.proc.terminate()
        self.proc.wait(timeout=10)
        shutil.rmtree(self.profile, ignore_errors=True)

    async def _read(self):
        async for raw in self.ws:
            msg = json.loads(raw)
            if "id" in msg:
                fut = self.waiting.pop(msg["id"], None)
                if fut and not fut.done():
                    fut.set_result(msg)
            elif msg.get("method") == "Page.screencastFrame":
                p = msg["params"]
                asyncio.create_task(self.send("Page.screencastFrameAck", sessionId=p["sessionId"]))
                if self.frames is not None:
                    t = p["metadata"].get("timestamp") or time.time()
                    (self.frames / f"{t:.6f}.jpg").write_bytes(base64.b64decode(p["data"]))

    async def send(self, method, **params):
        self.ids += 1
        fut = asyncio.get_running_loop().create_future()
        self.waiting[self.ids] = fut
        await self.ws.send(json.dumps({"id": self.ids, "method": method, "params": params}))
        msg = await asyncio.wait_for(fut, 60)
        if "error" in msg:
            raise RuntimeError(f"{method}: {msg['error']}")
        return msg.get("result", {})

    async def goto(self, url, settle=1.5):
        await self.send("Page.navigate", url=url)
        await asyncio.sleep(settle)

    async def js(self, expr):
        r = await self.send("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(f"script failed: {r['exceptionDetails'].get('exception', {}).get('description', r)}")
        return r.get("result", {}).get("value")

    async def record(self, folder: Path, quality=75):
        self.frames = folder
        folder.mkdir(parents=True, exist_ok=True)
        w, h, s = self.size
        await self.send("Page.startScreencast", format="jpeg", quality=quality, maxWidth=round(w * s), maxHeight=round(h * s),
                        everyNthFrame=1)

    async def stop(self):
        await self.send("Page.stopScreencast")
        await asyncio.sleep(0.3)
        self.frames = None

    async def shot(self, quality=95) -> bytes:
        """The page as it is now, as a JPEG."""
        r = await self.send("Page.captureScreenshot", format="jpeg", quality=quality, optimizeForSpeed=True)
        return base64.b64decode(r["data"])

    async def click(self, selector):
        box = await self.js(f"(() => {{ const r = document.querySelector({json.dumps(selector)}).getBoundingClientRect();"
                            " return [r.x + r.width / 2, r.y + r.height / 2]; })()")
        for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
            await self.send("Input.dispatchMouseEvent", type=kind, x=box[0], y=box[1], button="left", clickCount=1)

    async def type(self, selector, text, per_char=0.045):
        await self.js(f"document.querySelector({json.dumps(selector)}).focus()")
        for ch in text:
            await self.send("Input.insertText", text=ch)
            await asyncio.sleep(per_char * (2.5 if ch in ",.?" else 1))
