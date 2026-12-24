"""How long one word of a giant takes, for each way of splitting it between machines: a cost model, not a measure.

    uv run python scripts/split_cost.py      the tables of docs/SPLITTING.md and docs/OPTIMIZATIONS.md (part F)

Writing is limited by memory: for each word a machine reads the weights that the word uses in its layers, so its time is what it
reads / the speed of its memory. The network adds a wait per message. Messages are small (6 to 67 KB a word), so what counts is
how many times a word waits for the network, not how much it sends.

- layers (BLIN): each machine holds a few layers in a row; a word waits once per machine.
- slices: each machine holds a slice of every layer; a word waits twice per layer, for all the machines to add up their parts.
- experts: each machine holds some experts of every layer; a word waits twice per layer as well.
- + drafts: the last machine guesses the next words, the line checks them in one pass; the waits are shared by those it keeps.
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin.wire import row_bytes  # noqa: E402
from scripts.giants import giants  # noqa: E402

# memory it lends (GB), speed of its memory (GB/s): makers' figures, as in scripts/scale.py
MACHINES = {"96 GB graphics card": (88, 1792), "512 GB workstation": (460, 1200), "128 GB mini PC": (115, 273)}
USED = 0.70  # part of that speed that an engine reaches on such machines, an assumption (scripts/scale.py)
# what one message costs, ms: measured on the testnet; half the round trip between neighbours of a line plus 2 ms; a cable
WAITS = {"internet, through the validator": 40, "internet, direct to a neighbour": 15, "one room, Ethernet": 0.3}
KEPT, CHECK = 2.1, 2.6  # words kept per pass, measured on our small model, and how much more it computes than one word, on a giant's layer
GB = 953.7


def line(p: dict, kind: str) -> tuple[int, float, float]:
    """(machines that hold the model, ms to read what a word needs, ms per layer)."""
    lends, speed = MACHINES[kind]
    heaviest = max(p["layer_mib"]) / GB
    n = math.ceil(p["n_layer"] / (lends // heaviest))
    read = sum(p["reads_mib"]) / GB / speed / USED * 1000
    return n, read, read / p["n_layer"]


def main():
    print("Seconds per word, one person, the fewest machines that hold the model")
    print(f"{'':20}{'':22}{'machines':>9} {'':34}{'layers':>8}{'+ drafts':>9}{'slices':>8}")
    for name, p in giants().items():
        for kind in MACHINES:
            n, read, _ = line(p, kind)
            for net, wait in WAITS.items():
                layers = read + n * wait
                drafts = f"{(read * CHECK + n * wait) / KEPT / 1000:8.2f}s" if p["head_ctx_mib"] else f"{'none':>9}"
                print(f"{name:20}{kind:22}{n:9} {net:34}{layers / 1000:7.2f}s{drafts}{(read / n + 2 * p['n_layer'] * wait) / 1000:7.2f}s")
    print("\nA layer cut in slices between p machines pays when its time x (1 - 1/p) is more than two waits")
    for name, p in giants().items():
        kb = [row_bytes("int8", c) / 1024 for c in p["cuts"] if c]
        print(f"{name:20}" + ", ".join(f"{kind}: {line(p, kind)[2]:.2f} ms a layer" for kind in MACHINES)
              + f"; a word is {min(kb):.0f} to {max(kb):.0f} KB between two machines, a question of 2,000 words {2000 * max(kb) / 1024:.0f} MB")


if __name__ == "__main__":
    main()
