"""The Earth and one region of the simulated network, as film.js draws them: demo-video/raw/world. Run once, before build.py."""
import json
from pathlib import Path

import world as w

ROOT = Path(__file__).resolve().parents[2]
MODEL, DEVICES = "kimi-k3.1-pro", 100_000

if __name__ == "__main__":
    out = ROOT / "demo-video/raw/world"
    out.mkdir(parents=True, exist_ok=True)
    at, names = w.population(DEVICES), w.cities()[0]
    (out / "lights.png").write_bytes(w.lights(at))
    x, y = w.flat(w.cities()[1][[names.index(w.CITY)]])
    result = next(r for r in json.loads((ROOT / "docs/perf/world.json").read_text()) if (r["model"], r["devices"]) == (MODEL, DEVICES))
    region = {**w.one_region(at, w.CITY, MODEL), "world": result, "from": [float(x[0]) / 2, float(y[0]) / 2], "lights": (out / "lights.png").as_uri()}
    (out / "region.json").write_text(json.dumps(region))
