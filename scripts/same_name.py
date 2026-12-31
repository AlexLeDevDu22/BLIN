"""The same name, lighter weights: can a customer tell from the answers?

    uv run python scripts/same_name.py [--questions 600] [--weights Q4_K_M=FILE Q2_K=FILE]

A model is sold as Qwen3.5 0.8B in 8 bits. Someone serves it in 6, 4, 3 or 2 bits instead: the same name, the same price, less memory. Here the model
fills in forms, a common job of small models: a date, an amount, a name or a number to find in a short text, among others that look like it. We know every
right answer. All versions get the same questions, and always write their likeliest word. The weights sold also run on a processor, instead of the graphics
card: that is honest, and a few answers change too. scripts/calibrate_audit.py --weights ... says what an audit thinks of the same files.

Without --weights, llama-quantize (of llama.cpp, on the PATH) makes the lighter versions from our file in 8 bits, in a folder that is deleted at the end."""
import argparse
import json
import math
import random
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from blin.engines import LlamaCppShard, gguf_path
from blin.words import words

MODEL, SOLD, LIGHTER = "qwen3.5-0.8b", "Q8_0", ("Q6_K", "Q4_K_M", "Q3_K_M", "Q2_K")
AT_ONCE, LONGEST = 8, 16  # texts at once, tokens of an answer
PEOPLE = "Ana Bruno Carla Dmitri Elif Farah Goran Hana Ivo Jonas Kenji Lina Marta Nadia Omar Petra Quentin Rosa Samir Tomas".split()
CITIES = "Lisbon Oslo Turin Vienna Dublin Prague Krakow Seville Geneva Tallinn Bergen Lyon Porto Ghent Malmo Zagreb".split()
FIRMS = "Alder Works,Baltic Freight,Corvo Print,Delta Seeds,Ember Tools,Fjord Lab,Granite Post,Harbor Glass,Iris Textiles,Juniper Foods".split(",")
MONTHS = "January February March April May June July August September October November December".split()
DAYS = "Monday Tuesday Wednesday Thursday Friday".split()


def question(rng: random.Random) -> tuple[str, str]:
    date = lambda: f"{rng.randint(1, 28)} {rng.choice(MONTHS)} 2026"
    number = lambda n: str(rng.randint(10 ** (n - 1), 10**n - 1))
    (a, b, c), (x, y), (d1, d2) = rng.sample(PEOPLE, 3), rng.sample(CITIES, 2), rng.sample(DAYS, 2)
    net = rng.randint(100, 9000)
    tax = net // 5
    issued, due, order, client, firm, card, hour = date(), date(), number(6), number(5), rng.choice(FIRMS), number(4), f"{rng.randint(8, 18)}:{rng.choice(('00', '15', '30', '45'))}"
    text, asked = rng.choice((
        (f"Invoice {order} from {firm}, {x}. Client {client}. Issued on {issued}, due on {due}. Net {net} EUR, tax {tax} EUR, total {net + tax} EUR.",
         {"What is the total, in EUR": net + tax, "What is the number of the invoice": order, "When is it due": due, "Which company sent it": firm, "What is the client number": client}),
        (f"Hello {a}, the meeting with {b} is not in {x} on {d1} any more: it moved to {y}, on {d2} at {hour}. See you there, {c}",
         {"In which city is the meeting now": y, "On which day is the meeting now": d2, "At what time is the meeting, without the day": hour, "Who wrote this message": c}),
        (f"My order {order}, sent on {issued} from {x}, arrived in {y} on {due} with the lid broken. I paid {net} USD with the card ending in {card}. Please pay me back. {a}, client {client}",
         {"What is the number of the order": order, "How much did the client pay, in USD": net, "What are the last digits of the card": card, "In which city did the order arrive": y,
          "On which date did it arrive": due})))
    ask, right = rng.choice(list(asked.items()))
    return f"{text}\n\n{ask}? Answer with that only.", str(right)


def plain(text: str) -> str:
    bare = unicodedata.normalize("NFD", re.sub(r"(?<=\d),(?=\d{3})", "", text.lower()))  # Kraków is Krakow, 1,200 is 1200
    return re.sub(r"[^a-z0-9: ]", "", bare).removesuffix(" eur").removesuffix(" usd").strip()


def answers(path: str, gpu_layers: int, asked: list[list[int]], ends: set[int], decode) -> list[str]:
    engine, out = LlamaCppShard(path, 0, 24, n_ctx=AT_ONCE * 256, n_seq=AT_ONCE, gpu_layers=gpu_layers, threads=4), []
    for i in range(0, len(asked), AT_ONCE):
        jobs = [{"seq": s, "pos": 0, "x": np.array(ids, np.int32), "out": "k"} for s, ids in enumerate(asked[i:i + AT_ONCE])]
        said = [[] for _ in jobs]
        while jobs:
            left = []
            for j, y in zip(jobs, engine.run(jobs), strict=True):
                if int(y[0]) not in ends and len(said[j["seq"]]) < LONGEST:
                    said[j["seq"]].append(int(y[0]))
                    left.append({**j, "pos": j["pos"] + len(j["x"]), "x": np.array([int(y[0])], np.int32)})
            jobs = left
        for s, ids in enumerate(said):
            engine.reset(s)
            out.append(decode(ids))
    engine.p.kill()
    return out


def about(k: int, n: int) -> str:
    """A share, and where it would be 95 times in 100 with other questions (Wilson)."""
    p, z = k / n, 1.96
    mid, wide = (p + z * z / 2 / n) / (1 + z * z / n), z * math.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / (1 + z * z / n)
    return f"{100 * p:.1f} % ({100 * (mid - wide):.0f} to {100 * (mid + wide):.0f})"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--questions", type=int, default=600)
    ap.add_argument("--weights", nargs="*", default=[], metavar="NAME=FILE")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    rng, w = random.Random(0), words(MODEL, SOLD)
    forms = [question(rng) for _ in range(a.questions)]
    asked = [w.encode(w.chat([{"role": "user", "content": q}])) for q, _ in forms]
    source, said = gguf_path(MODEL, SOLD), {}
    with tempfile.TemporaryDirectory() as made:
        lighter = dict(x.split("=", 1) for x in a.weights)
        for name in () if a.weights else LIGHTER:
            lighter[name] = f"{made}/{name}.gguf"
            subprocess.run(["llama-quantize", "--allow-requantize", source, lighter[name], name], check=True, capture_output=True)
        print("| What answers | Weights, MB | Right answers | Answers that changed |\n|---|---:|---:|---:|")
        for name, path in {SOLD: source, f"{SOLD}, on a processor": source, **lighter}.items():
            t0 = time.time()
            said[name] = answers(path, 0 if "processor" in name else 99, asked, w.ends, w.decode)
            right = sum(plain(x) == plain(r) for x, (_, r) in zip(said[name], forms))
            other = sum(x != y for x, y in zip(said[name], said[SOLD]))
            print(f"| {name} | {Path(path).stat().st_size / 1e6:.0f} | {about(right, a.questions)} | {about(other, a.questions)} |", flush=True)
            print(f"{time.time() - t0:.0f} s", file=sys.stderr)
    if a.json:
        a.json.write_text(json.dumps([{"question": q, "right": r, **{n: s[i] for n, s in said.items()}} for i, (q, r) in enumerate(forms)], indent=1))


if __name__ == "__main__":
    main()
