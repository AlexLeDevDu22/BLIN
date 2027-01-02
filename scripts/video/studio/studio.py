"""The studio of the site's films: the mark of BLIN in three dimensions, cut into the layers of a model. studio.js follows the light, scenes.js says what moves.

  .venv/bin/python scripts/video/studio/studio.py look out.jpg hero@2 how@13.5     small pictures, to choose
  .venv/bin/python scripts/video/studio/studio.py film hero how tall join          the films, a second at a time: stop it and start it again as you like
  .venv/bin/python scripts/video/studio/studio.py send hero how tall join          … made small, with their pictures, into site/public/films

turn and rise, the same way, are the pictures that the first page shows as it scrolls.

It needs Chrome, a graphics card and ffmpeg. The four films take two hours on a MacBook Air M5.
"""
import asyncio
import base64
import functools
import http.server
import struct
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

FPS, TAKES, SITE = 24, ROOT / ".localnet/takes", ROOT / "site/public/films"
FILMS = {"hero": (1920, 1080, 64, 10), "how": (1600, 900, 48, 22), "tall": (720, 1280, 56, 10), "join": (1600, 900, 44, 9), "turn": (1600, 900, 48, 4), "rise": (720, 1280, 48, 4)}  # width, height, rays for each point, seconds
# the picture of a film is there before it plays, so it is its first one. The others are passages that pages play again: theirs is the last
PICTURES = {"hero": [("hero", 0)], "how": [("how", 0), ("how-cut", 4.5), ("how-check", 13.5)], "tall": [("tall", 0)], "join": [("join", 0)]}
SCROLLED = ("turn", "rise")  # not films: the page shows their pictures one by one as it scrolls (site/public/home.js)
CUTS = {"how": (5, 9, 11, 16.5)}  # where a page may jump to
GPU = ["--enable-gpu", "--use-angle=metal", "--ignore-gpu-blocklist"]
reel = []  # the ffmpeg that receives the pictures of this second


class Stage(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        reel[0].stdin.write(self.rfile.read(int(self.headers["content-length"])))
        self.send_response(204)
        self.end_headers()


def ffmpeg(*args, **more):
    return subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", *map(str, args)], **more)


def open_stage(folder):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Stage, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}/stage.html"


async def look(out, *moments):
    with tempfile.TemporaryDirectory() as d:
        async with Chrome(400, 300, 1, flags=GPU) as c:
            await c.goto(open_stage(HERE), .5)
            for i, moment in enumerate(moments):
                name, t = moment.split("@")
                w, h, *_ = FILMS[name]
                Path(d, f"{i}.png").write_bytes(base64.b64decode(await c.js(f'shot("{name}",{t},{w * 360 // h},360,24)')))
        files = [Path(d, f"{i}.png") for i in range(len(moments))]
        ffmpeg(*[x for f in files for x in ("-i", f)], *(["-filter_complex", f"hstack=inputs={len(files)}"] if files[1:] else []), "-q:v", 3, out).wait()


async def film(name):
    """One file without loss for each second. What is there is not made again: delete it to change it."""
    w, h, rays, seconds = FILMS[name]
    TAKES.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:  # the scenes as they are now: they may change while this runs
        for f in HERE.glob("s*.*"):
            Path(d, f.name).write_bytes(f.read_bytes())
        stage = open_stage(d)
        for first in range(0, seconds, 2):  # a new browser every two seconds of film: what it forgot to give back is given back
            for _ in range(4):
                todo = [n for n in range(first, min(first + 2, seconds)) if not (TAKES / f"{name}-{n:02}.mkv").exists()]
                if not todo:
                    break
                try:
                    async with Chrome(400, 300, 1, flags=GPU) as c:
                        await c.goto(stage, .5)
                        for n in todo:
                            out, t0 = TAKES / f"{name}-{n:02}.mkv", time.time()
                            part = out.with_suffix(".part.mkv")
                            reel[:] = [ffmpeg("-f", "image2pipe", "-framerate", FPS, "-c:v", "png", "-i", "-", "-c:v", "libx264rgb", "-qp", 0, "-preset", "veryfast", part, stdin=subprocess.PIPE)]
                            try:
                                for i in range(FPS):
                                    await c.js(f'film("{name}",{n + i / FPS},{w},{h},{rays},1/50)')
                            finally:
                                reel[0].stdin.close()
                                reel[0].wait()
                            part.rename(out)
                            print(f"{name} {n + 1} of {seconds}, {time.time() - t0:.0f} s", flush=True)
                except (TimeoutError, OSError) as e:  # the browser was stuck: another one goes on
                    print("again", name, todo, type(e).__name__, flush=True)


TAGS = "setparams=range=tv:color_primaries=bt709:color_trc=iec61966-2-1:colorspace=bt709"  # the colours of the screen. And 8 bits, not 10: Chrome shows 10 a little darker, and the day of a film must be the very white of the page around it
SMALL = {".av1.mp4": f"format=yuv420p,{TAGS} -c:v libsvtav1 -preset 6 -crf %d -svtav1-params tune=0:film-grain=5:film-grain-denoise=0",
         ".mp4": f"format=yuv420p,{TAGS} -c:v libx264 -preset slow -tune film -crf %d -profile:v high"}
LOSS = {"join": (46, 32)}  # all of it moves, behind a text: it can lose more than the others


async def webp(c, png: bytes, quality: float) -> bytes:
    return base64.b64decode(await c.js(f"""(async () => {{ const i = new Image(); i.src = "data:image/png;base64,{base64.b64encode(png).decode()}"; await i.decode(); const k = document.createElement("canvas"); k.width = i.width; k.height = i.height;
      k.getContext("2d").drawImage(i, 0, 0); return k.toDataURL("image/webp", {quality}).split(",")[1]; }})()"""))


async def reeled(name):
    """All the pictures in one file: how many, the length of each, then the pictures."""
    with tempfile.TemporaryDirectory() as d:
        for n in range(FILMS[name][3]):
            ffmpeg("-i", TAKES / f"{name}-{n:02}.mkv", f"{d}/{n}-%02d.png").wait()
        async with Chrome(400, 300, 1) as c:
            files = sorted(Path(d).glob("*.png"))
            all = [await webp(c, f.read_bytes(), .8 if f == files[-1] else .55) for f in files]  # the last one stays under the eyes
    (SITE / f"{name}.reel").write_bytes(struct.pack(f"<{len(all) + 1}I", len(all), *map(len, all)) + b"".join(all))
    print(name, len(all), "pictures,", sum(map(len, all)) // 1024, "KB", flush=True)


async def send(name):
    """AV1 for the browsers that read it, H.264 for the others."""
    if name in SCROLLED:
        return await reeled(name)
    seconds = FILMS[name][3]
    SITE.mkdir(exist_ok=True)
    takes = TAKES / f"{name}.txt"
    takes.write_text("".join(f"file '{name}-{n:02}.mkv'\n" for n in range(seconds)))
    keys = ["-force_key_frames", ",".join(map(str, (0, *CUTS[name])))] if name in CUTS else []
    made = [ffmpeg("-f", "concat", "-safe", 0, "-i", takes, "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int," + how.split()[0],
                   *(how % crf).split()[1:], *keys, "-g", 240, "-movflags", "+faststart", SITE / f"{name}{end}") for (end, how), crf in zip(SMALL.items(), LOSS.get(name, (37, 27)))]
    async with Chrome(400, 300, 1) as c:
        for picture, t in PICTURES[name]:
            png = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(t % 1), "-i", str(TAKES / f"{name}-{int(t):02}.mkv"), "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True, check=True).stdout
            (SITE / f"{picture}.webp").write_bytes(await webp(c, png, .86))
    assert not any(p.wait() for p in made), "ffmpeg failed"
    print(name, {f.name: f.stat().st_size // 1024 for f in sorted(SITE.glob(f"{name}[.-]*"))}, "KB", flush=True)


async def main(do, *args):
    if do == "look":
        return await look(*args)
    for name in args:
        await {"film": film, "send": send}[do](name)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    asyncio.run(main(*sys.argv[1:]))
