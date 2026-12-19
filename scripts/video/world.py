"""Draws the network with a million devices, simulated (scripts/scale.py): docs/perf/world.jpg, every light is a device.

    uv run python scripts/scale.py world --devices 100 1000 10000 100000 1000000 --out docs/perf/world.json
    uv run python scripts/video/world.py
"""
import asyncio
import base64
import json
import random
import struct
import sys
import tempfile
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from cdp import Chrome  # noqa: E402

from blin.engines import model_profile  # noqa: E402
from blin.planner import CTX_PER_SEQ, SLOTS, plan  # noqa: E402
from scripts.scale import EARTH_KM, MODEL, QUANT, around, as_planned, cities, members, population, share_out  # noqa: E402

W, H = 3840, 2160
SCALE, MIDDLE = W / 5.25, H * 0.552  # pixels per unit of the projection, the equator
CITY = "Seattle"  # the region seen from near
NIGHT = [(0, (8, 14, 26)), (.10, (40, 34, 38)), (.34, (176, 122, 52)), (.66, (244, 204, 108)), (1, (255, 250, 238))]  # from dark to bright


def flat(at: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pixels of points of the Earth: the Equal Earth projection, where lights keep their density."""
    lat, lon = np.arcsin(np.clip(at[:, 2], -1, 1)), np.arctan2(at[:, 1], at[:, 0])
    lon = (lon - np.radians(11) + np.pi) % (2 * np.pi) - np.pi  # cut in the Bering Strait
    a, b, c, d = 1.340264, -0.081106, 0.000893, 0.003796
    t = np.arcsin(np.sqrt(3) / 2 * np.sin(lat))
    x = 2 * np.sqrt(3) * lon * np.cos(t) / (3 * (9 * d * t**8 + 7 * c * t**6 + 3 * b * t**2 + a))
    return W / 2 + x * SCALE, MIDDLE - (d * t**9 + c * t**7 + b * t**3 + a * t) * SCALE


def blur(image: np.ndarray, sigma: float) -> np.ndarray:
    k = np.exp(-0.5 * (np.arange(-int(3 * sigma), int(3 * sigma) + 1) / sigma) ** 2)
    rows = lambda m: np.apply_along_axis(np.convolve, 1, m, k / k.sum(), "same")
    return rows(rows(image).T).T


def lights(at: np.ndarray) -> bytes:
    """The Earth at night, as a PNG."""
    x, y = (v.astype(int) for v in flat(at))
    inside, n = (x >= 0) & (x < W) & (y >= 0) & (y < H), np.zeros((H, W))
    np.add.at(n, (y[inside], x[inside]), 1.0)
    v = np.log1p(3 * (n + 2.2 * blur(n, 1.1) + 1.2 * blur(n, 5) + 1.0 * blur(n, 20))) / np.log1p(150)
    stops, colours = zip(*NIGHT)
    rgb = np.stack([np.interp(v, stops, c) for c in zip(*colours)], -1).astype(np.uint8)
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = np.concatenate([np.zeros((H, 1), np.uint8), rgb.reshape(H, -1)], 1).tobytes()
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b""))


def one_region(at: np.ndarray, city: str) -> dict:
    """The region around a city: where its devices are (km from the relay, east and north), and its lines as the planner makes them."""
    g, relay = around(at, share_out(at), city)
    east = np.cross([0, 0, 1], relay) / np.linalg.norm(np.cross([0, 0, 1], relay))
    xy = np.stack([(at[g] - relay) @ east, (at[g] - relay) @ np.cross(relay, east)], 1) * EARTH_KM
    devices = members(at, g, relay)
    chains, _ = plan([as_planned(d) for d in devices], model_profile(MODEL, QUANT, CTX_PER_SEQ * SLOTS, SLOTS))
    index = {d["name"]: i for i, d in enumerate(devices)}
    return {"kinds": [d["name"].rsplit("-", 1)[0] for d in devices], "xy": xy.round(2).tolist(),
            "lines": [[(index[d.id], a, b) for d, a, b in c] for c in chains]}


async def main():
    result = json.loads((ROOT / "docs/perf/world.json").read_text())[-1]
    at, names = population(result["devices"]), cities()[0]
    region = one_region(at, CITY)
    x, y = flat(cities()[1][[names.index(CITY)]])
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "lights.png").write_bytes(lights(at))
        data = {"result": result, "region": region, "from": [float(x[0]) / 2, float(y[0]) / 2], "lights": f"file://{tmp}/lights.png"}
        async with Chrome(W // 2, H // 2, 2) as c:
            await c.send("Page.addScriptToEvaluateOnNewDocument", source=f"const DATA = {json.dumps(data)};")
            await c.goto((Path(__file__).parent / "world.html").as_uri(), settle=3)
            (ROOT / "docs/perf/world.jpg").write_bytes(await c.shot(quality=90))


if __name__ == "__main__":
    asyncio.run(main())
