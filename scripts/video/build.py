"""Draws the film that presents BLIN: scenes, real footage and measured figures, with its music.

    uv run python scripts/video/build.py                        # demo-video/blin-pitch.mp4 (a few minutes)
    uv run python scripts/video/build.py --at 3 15 27.5         # only these moments, as images: to check the edit
    uv run python scripts/video/build.py --from 150 --to 160    # only a part
    uv run python scripts/video/build.py --sound                # the music only, on the same pictures

film.html is the whole film as a function of time: several headless Chromes each draw a part of it, frame
by frame, so it is exact however slow the computer is. Needs Chrome and ffmpeg.
"""
import argparse
import asyncio
import json
import subprocess
import time
from pathlib import Path

from cdp import Chrome
from music import compose

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def footage(raw: Path) -> dict:
    """Every scene filmed: its frames, the time of each, and what happened when and where."""
    out = {}
    for name, s in json.loads((raw / "scenes.json").read_text()).items():
        files = sorted((raw / name).glob("*.jpg"), key=lambda p: float(p.stem))
        out[name] = {**s, "dir": (raw / name).resolve().as_uri(), "files": [p.name for p in files], "times": [float(p.stem) for p in files]}
    return out


def steps() -> list:
    """Each optimization: its name, tokens per second for one user, and with every place taken."""
    names = ["Start", "Planner", "CPU kernels", "MTP speculation", "Prompt lookup", "Adaptive drafts", "int8 on the wire", "Chunked prefill", "Continuous batching", "Conversation cache"]
    all_ = [json.loads(p.read_text())["summary"] for p in sorted((ROOT / "docs/perf").glob("0?-*.json"))]
    return [[n, s["tok_s_one"], s["tok_s_full"]] for n, s in zip(names, all_, strict=True)]


def race() -> list:
    """The same file to edit, on the first network and on the last one: what each answered, and how fast."""
    runs = [json.loads((ROOT / f"docs/perf/{f}.json").read_text())["single"]["edit"][0] for f in ("00-start", "09-conversation-cache")]
    return [{k: r[k] for k in ("text", "tokens", "decode_tok_s", "ttft_ms")} for r in runs]


class Projector:
    def __init__(self, shots: dict):
        self.shots, self.c = shots, Chrome(1920, 1080, 1)

    async def __aenter__(self):
        await self.c.__aenter__()
        await self.c.send("Page.addScriptToEvaluateOnNewDocument", source=f"const FOOTAGE = {json.dumps(self.shots)}, MODELS = {(ROOT / 'blin/static/models.json').read_text()}, REGION = {(ROOT / 'demo-video/raw/world/region.json').read_text()}, STEPS = {json.dumps(steps())}, RACE = {json.dumps(race())};")
        await self.c.goto((HERE / "film.html").as_uri(), settle=1)
        self.film = await self.c.js("document.fonts.ready.then(() => load())")
        return self

    async def __aexit__(self, *exc):
        await self.c.__aexit__(*exc)

    async def frame(self, t: float) -> bytes:
        await self.c.js(f"seek({t:.5f})")
        return await self.c.shot()


async def render(shots: dict, t0: float, t1: float, fps: int, workers: int, out: Path):
    """The pictures between t0 and t1: one Chrome and one ffmpeg per part, then the parts end to end."""
    total, done, start = round((t1 - t0) * fps), 0, time.time()
    parts = [out.with_suffix(f".part{i}.mp4") for i in range(workers)]

    async def work(i: int):
        nonlocal done
        ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(fps), "-i", "-", "-c:v", "libx264",
                               "-preset", "medium", "-crf", "17", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                               "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", str(parts[i])], stdin=subprocess.PIPE)
        async with Projector(shots) as p:
            for n in range(total * i // workers, total * (i + 1) // workers):
                jpg = await p.frame(t0 + n / fps)
                await asyncio.to_thread(ff.stdin.write, jpg)
                done += 1
                if done % (fps * 10) == 0:
                    print(f"  {done}/{total} frames, {done / (time.time() - start):.0f} per second", flush=True)
        ff.stdin.close()
        if await asyncio.to_thread(ff.wait):
            raise SystemExit("ffmpeg failed")

    await asyncio.gather(*(work(i) for i in range(workers)))
    names = out.with_suffix(".txt")
    names.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(names), "-c", "copy", str(out)], check=True)
    for p in (*parts, names):
        p.unlink()


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", type=Path, default=ROOT / "demo-video/raw")
    ap.add_argument("--out", type=Path, default=ROOT / "demo-video/blin-pitch.mp4")
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--from", type=float, default=0, dest="start")
    ap.add_argument("--to", type=float)
    ap.add_argument("--at", type=float, nargs="*", help="write these moments as images next to the film")
    ap.add_argument("--sound", action="store_true", help="keep the pictures already drawn, make the music again")
    a = ap.parse_args()
    shots = footage(a.raw)
    async with Projector(shots) as p:
        film = p.film
        for t in a.at or []:
            (a.out.parent / f"at-{t:07.2f}.jpg").write_bytes(await p.frame(t))
    if a.at:
        return
    end = min(a.to or film["duration"], film["duration"])
    pictures, sound = a.out.with_name("pictures.mp4"), a.out.with_name("music.wav")
    compose(film["scenes"], film["cues"], film["duration"], sound)  # first: it is quick, and tells at once what it lacks
    if not a.sound:
        await render(shots, a.start, end, a.fps, a.workers, pictures)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(pictures), "-ss", str(a.start), "-to", str(end), "-i", str(sound), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-2:LRA=11,aresample=48000,lowpass=f=17000,alimiter=limit=0.63:level=false", "-ar", "48000", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(a.out)], check=True)
    print(a.out, flush=True)


if __name__ == "__main__":
    asyncio.run(main())
