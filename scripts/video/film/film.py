"""The two films of BLIN, drawn in the browser by world.js, each in one shot: pitch.js and demo.js say what moves.

  .venv/bin/python scripts/video/film/film.py look out.jpg pitch 0 2.5 4      some moments, side by side
  .venv/bin/python scripts/video/film/film.py cues pitch out.json             its length, and what is heard when, for sound.py
  .venv/bin/python scripts/video/film/film.py draw pitch [from] [to]          every picture, in parts of two seconds: what is there is not drawn again
  .venv/bin/python scripts/video/film/film.py finish pitch sound.wav pitch.mp4   the parts and the sound in one file under 10 MB

It needs Chrome, a graphics card and ffmpeg.
"""
import asyncio
import base64
import functools
import http.server
import math
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
from cdp import Chrome  # noqa: E402

W, H, FPS, PART, TAKES = 1920, 1080, 30, 2, ROOT / ".localnet/takes"
GPU = ["--enable-gpu", "--use-angle=metal", "--ignore-gpu-blocklist"]
reel = []  # the ffmpeg that receives the pictures of this part


class Stage(http.server.SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("cache-control", "no-store")
        super().end_headers()

    def do_POST(self):
        reel[0].stdin.write(self.rfile.read(int(self.headers["content-length"])))
        self.send_response(204)
        self.send_header("content-length", "0")
        self.end_headers()


def stage():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Stage, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}/{HERE.relative_to(ROOT)}/stage.html"


async def opened(c):
    await c.goto(stage(), .3)
    for _ in range(100):
        if await c.js("window.ready === true"):
            return
        await asyncio.sleep(.1)


async def look(out, name, *moments, w=960, takes=16, across=3):
    h = w * 9 // 16
    with tempfile.TemporaryDirectory() as d:
        async with Chrome(400, 300, 1, flags=GPU) as c:
            await opened(c)
            t0 = time.time()
            for i, t in enumerate(moments):
                Path(d, f"{i:03}.jpg").write_bytes(base64.b64decode(await c.js(f'still("{name}",{float(t)},{w},{h},{takes},{.5 / FPS})')))
            print(f"{len(moments)} pictures, {(time.time() - t0) / len(moments):.2f} s each")
        across = min(across, len(moments))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"{d}/%03d.jpg", "-vf", f"tile={across}x{math.ceil(len(moments) / across)}:padding=4", "-frames:v", "1", "-q:v", "3", "-update", "1", out], check=True)


async def cues(name, out):
    async with Chrome(400, 300, 1, flags=GPU) as c:
        await opened(c)
        Path(out).write_text(await c.js(f'heard("{name}",320,180)'))


async def draw(name, first=0., last=None, takes=24):
    TAKES.mkdir(parents=True, exist_ok=True)
    async with Chrome(400, 300, 1, flags=GPU) as c:
        await opened(c)
        seconds = await c.js(f'open_("{name}",{W},{H})')
        end = min(seconds, float(last) if last else seconds)
        for n in range(int(float(first)) // PART, math.ceil(end / PART)):
            out, t0 = TAKES / f"{name}-{n:03}.mkv", time.time()
            if out.exists():
                continue
            part, pictures = out.with_suffix(".part.mkv"), round(min(PART, seconds - n * PART) * FPS)
            reel[:] = [subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-vf", "vflip,format=yuv444p",
                                         "-c:v", "libx264", "-crf", "6", "-preset", "veryfast", str(part)], stdin=subprocess.PIPE)]
            for i in range(0, pictures, 10):
                await c.js(f'frames_("{name}",{n * PART * FPS + i},{min(10, pictures - i)},{FPS},{W},{H},{takes})')
            reel[0].stdin.close()
            reel[0].wait()
            part.rename(out)
            print(f"{name} {n * PART} s, {(time.time() - t0) / pictures:.2f} s a picture", flush=True)


def finish(name, sound, out, limit=9_900_000):
    """One file under 10 MB: the two passes of x264 share out what the sound leaves."""
    parts = sorted(TAKES.glob(f"{name}-[0-9][0-9][0-9].mkv"))
    assert [int(p.stem[-3:]) for p in parts] == list(range(len(parts))), "a part is missing"
    listing = TAKES / f"{name}.txt"
    listing.write_text("".join(f"file '{p}'\n" for p in parts))
    seconds = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", sound], capture_output=True, text=True, check=True).stdout)
    rate = int(limit * 8 / seconds - 128_000 - 6_000)
    see = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing)]
    how = ["-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-preset", "veryslow", "-b:v", str(rate), "-maxrate", str(rate * 4), "-bufsize", str(rate * 6), "-g", "150", "-passlogfile", str(TAKES / name),
           "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    subprocess.run([*see, *how, "-pass", "1", "-an", "-f", "null", "-"], check=True)
    subprocess.run([*see, "-i", sound, *how, "-pass", "2", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", out], check=True)
    size = Path(out).stat().st_size
    assert size <= 10_000_000, f"{size} bytes"
    print(f"{out}: {size / 1e6:.2f} MB, {seconds:.1f} s, {rate // 1000} kbit/s for the picture")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    do, *rest = sys.argv[1:]
    if do == "finish":
        finish(*rest)
    else:
        asyncio.run({"look": look, "cues": cues, "draw": draw}[do](*rest))
