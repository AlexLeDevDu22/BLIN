"""The largest open models at their true size, without downloading them. Our engine reads the header of a model, as it would
the first megabytes of the real file, and says what each layer weighs, what it reads for one token, the memory a request takes,
where the model can be cut and what crosses each cut.

    scripts/tiny_models.sh --giants    # the headers, from the config.json files that the makers of these models publish
    uv run python scripts/giants.py    # prints the table and writes scripts/giants.json, which plans and simulations use
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from blin import engines  # noqa: E402
from blin.planner import CTX_PER_SEQ, SLOTS  # noqa: E402
from blin.weights import pinned  # noqa: E402
from blin.wire import Part, row_bytes  # noqa: E402

FILE = ROOT / "scripts/giants.json"


def giants() -> dict[str, dict]:
    """The planner's profile of each giant."""
    known = json.loads(FILE.read_text())
    for p in known.values():
        p["cuts"] = [c and [Part(*x) for x in c] for c in p["cuts"]]
    return known


if __name__ == "__main__":
    published = engines.gguf_path  # for the one that the catalogue has and we did not rebuild
    engines.gguf_path = lambda model, *a: published(model, *a) if model.startswith("qwen") else str(ROOT / f".localnet/giants/{model}.gguf")
    out, middle = {}, lambda v: sorted(v)[len(v) // 2]
    print(f"{'':18} {'GB':>5} {'layers':>6} {'GB each':>8} {'read per token':>15} {'cuts':>5} {'KB per token at a cut':>22}")
    for name in ("kimi-k3.1-pro", "deepseek-v4-pro", "glm-5.3", "deepseek-v4.1-flash", "deepseek-v4-flash", "mistral-5-flash", "qwen3.5-397b"):
        quant = pinned(name, "")[1] if name.startswith("qwen") else ""
        p = engines.model_profile(name, quant, CTX_PER_SEQ * SLOTS, SLOTS)
        kb = [row_bytes("int8", c) / 1024 for c in p["cuts"] if c]
        print(f"{name:20} {sum(p['layer_mib']) / 953.7:5.0f} {p['n_layer']:6} {middle(p['layer_mib']) / 953.7:8.1f}"
              f" {middle(p['reads_mib']) / 953.7:12.2f} GB {len(kb):5} {min(kb):14.1f} to {max(kb):.1f}")
        out[name] = {k: [round(x, 2) for x in v] if k.endswith("_mib") and isinstance(v, list) else round(v, 2) if isinstance(v, float) else v
                     for k, v in p.items()}
    FILE.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in out.items()) + "\n}\n")
