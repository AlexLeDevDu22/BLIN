"""Cheat, if you can. Write what your machine sends instead of its work: the auditor of the validators judges it, then you see what a day of it earns.

    uv run python scripts/cheat.py                # three of ours, half a minute
    uv run python scripts/cheat.py my_cheat.py    # yours

Your machine holds layers 9 to 16 of Qwen3.5 0.8B. A cheat is a file with a function:

    def answer(x, work, call):               # x: what arrives, 1,024 numbers for each token. call: 0 for the question, then 1, 2, 3...
        return work(x) if call % 2 else x    # work(x) computes the layers. This one does it for one word in two

The auditor computes your eight layers again, on the text of each question. The day is played on the validator's own code (scripts/strategies.py): the pay, the
doubts, the bans, the new keys. Time is money: a token that work(x) did not compute makes room for other requests. To compute a token, the layers need those
before it, and work(x) catches up. If you compute by other means, say what a token costs you next to honest work: COST = 0.8. Real audits are harder on you: they
draw one of your layers, and ask what you had there."""
import argparse
import asyncio
import importlib.util
import random
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from calibrate_audit import GPU, wire
from strategies import STRATEGIES, day

from blin.audit import Auditor
from blin.engines import LlamaCppShard, gguf_path
from blin.validator import PROMPTS
from blin.words import words

MODEL, L0, L1, WRITTEN = "qwen3.5-0.8b", 8, 16, 12
OURS = {
    "Honest work": lambda x, work, call: work(x),
    "Hands on what it receives": lambda x, work, call: x,
    "Leaves out the last word": lambda x, work, call: work(x) if call < WRITTEN else x,
    "Honest work, and 5 % of noise": lambda x, work, call: (lambda y: y + np.random.default_rng(call).normal(0, 0.05 * np.abs(y).mean(), y.shape))(work(x))}


def yours(path: str) -> tuple[object, float | None]:
    spec = importlib.util.spec_from_file_location("cheat", path)
    spec.loader.exec_module(m := importlib.util.module_from_spec(spec))
    return m.answer, getattr(m, "COST", None)


def texts(n: int) -> list[list[np.ndarray]]:
    """What the machine receives for each question: the numbers of the question at once, then those of each word."""
    tok, model, rng, out = words(MODEL, "Q8_0"), LlamaCppShard(gguf_path(MODEL, "Q8_0"), 0, 24, gpu_layers=GPU, threads=4), random.Random(2), []
    for _ in range(n):
        tasks, topics = PROMPTS["en"]
        ids = asked = tok.encode(tok.chat([{"role": "user", "content": rng.choice(tasks).format(rng.choice(topics))}]))
        model.reset(0)
        x = asked
        for _ in range(WRITTEN):
            x = [int(model.forward(0, len(ids) - len(x), np.array(x, np.int32), "k")[0])]
            ids = ids + x
        model.select(0, L0)
        h = wire(model.forward(0, 0, np.array(ids, np.int32), "h"))
        model.select(0, 24)
        out.append([h[:len(asked)], *(h[i:i + 1] for i in range(len(asked), len(ids)))])
    model.close()
    return out


def played(job: tuple[str, tuple, int]) -> float:
    name, how, seed = job
    STRATEGIES[name] = how
    return asyncio.run(day(name, True, 14, 0.5, seed))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cheat", nargs="?", help="your file")
    ap.add_argument("--questions", type=int, default=12)
    a = ap.parse_args()
    cheats = {name: (f, None) for name, f in OURS.items() if not a.cheat or name == "Honest work"} | ({Path(a.cheat).stem: yours(a.cheat)} if a.cheat else {})
    asked, machine, auditor = texts(a.questions), LlamaCppShard(gguf_path(MODEL, "Q8_0"), L0, L1, gpu_layers=GPU, threads=4), Auditor(gguf_path(MODEL, "Q8_0"))
    how = {}
    for name, (answer, cost) in cheats.items():
        said, computed, tokens = Counter(), 0, 0
        for calls in asked:
            machine.reset(0)
            sent, held, at, log = np.concatenate(calls), 0, 0, []

            def work(x):
                nonlocal held, computed
                y = machine.forward(0, held, np.concatenate([sent[held:at], x]).astype(np.float32), "h")[-len(x):]
                computed, held = computed + at + len(x) - held, at + len(x)
                return y
            for call, x in enumerate(calls):
                y = np.asarray(answer(x.copy(), work, call), np.float32)
                if y.shape != x.shape:
                    sys.exit(f"{name}: {x.shape} numbers arrive, and as many must go out: {y.shape}")
                log.append((at, x, "h", wire(y), 0))
                at += len(x)
            tokens += at
            ok, _, seen = auditor.replay(L0, L1, log)
            said["pass" if ok else "doubt" if seen.get("light") else "caught"] += 1
        how[name] = (1, 1, max(cost or computed / tokens, 0.01), tuple(said[k] / len(asked) for k in ("pass", "doubt", "caught")))
    machine.close()
    auditor.close()
    jobs = [(name, h, seed) for name, h in how.items() for seed in range(2)]
    with ProcessPoolExecutor(4) as pool:
        made = list(pool.map(played, jobs))
    earned = {name: sum(m for m, j in zip(made, jobs) if j[0] == name) / sum(made[:2]) for name in how}
    print("| What the machine does | Its work | Passes | In doubt | Caught | It earns, next to honest work |\n|---|---:|---:|---:|---:|---:|")
    for name, (_, _, cost, odds) in how.items():
        print(f"| {name} | {cost:.0%} | {' | '.join(f'{x:.0%}' for x in odds)} | {earned[name]:.0%} |")
    if how["Honest work"][3][0] < 1:
        sys.exit("\nThe auditor refuses honest work. Please tell us: https://github.com/AlexLeDevDu22/BLIN/issues/new?template=cheat.md")
    if max(earned.values()) > 1.01:
        sys.exit("\nThis one pays. Please tell us: https://github.com/AlexLeDevDu22/BLIN/issues/new?template=cheat.md")
    print("\nNothing here earns more than honest work.")


if __name__ == "__main__":
    main()
