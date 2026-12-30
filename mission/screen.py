"""What a computer of a mission shows while it is lent: what it gives, which AIs the computers that are here can run together, its layers in the one of
the moment, and the answer that they all write. The pilot sends the news (Pilot.news), mission/agent.py draws.

    PYTHONPATH=. python -m mission.screen          each moment of a mission, with invented numbers, to look at
"""

import textwrap

from rich.cells import cell_len, set_cell_size
from rich.text import Text

NIGHT, TEXT, MUTED, FAINT, GOLD, RED, GREEN, IVORY = "#060C16", "#E8EEF5", "#8FA3BD", "#3A4B63", "#EDBE4F", "#FF7A6B", "#7BD88F", "#FFF6DF"
BLUES, WAITS = ("#1D4E89", "#2A6BB5"), ("#16263B", "#1C3049")  # neighbours in a line have two shades; darker: not there yet
FONT = {"0": (7, 5, 5, 5, 7), "1": (2, 6, 2, 2, 7), "2": (7, 1, 7, 4, 7), "3": (7, 1, 7, 1, 7), "4": (5, 5, 7, 1, 1), "5": (7, 4, 7, 1, 7), "6": (7, 4, 7, 5, 7),
        "7": (7, 1, 1, 1, 1), "8": (7, 5, 7, 5, 7), "9": (7, 5, 7, 1, 7)}
CROSS_S = 2.0  # that a point of light takes to go through the whole AI


def big(number: str) -> list[str]:
    """A number, five rows high."""
    return [" ".join("██"[: 2 * (row == 4)] or "  " if c == "." else "".join("██" if FONT[c][row] >> b & 1 else "  " for b in (2, 1, 0)) for c in number) for row in range(5)]


def short(x: float) -> str:
    return f"{x:.1f}" if 0 < x < 10 else f"{x:.0f}"


def row(width: int, left: list, right: list = ()) -> Text:
    """One row: pieces (text, style) on the left, others on the right if there is room."""
    a, b = Text.assemble(*left), Text.assemble(*right)
    if a.cell_len + b.cell_len + 1 > width:
        b = Text()
    a.truncate(width, overflow="ellipsis")
    return a + Text(" " * (width - a.cell_len - b.cell_len)) + b


def strip(parts: list, n: int, width: int, me: str, t: float, rate: float, high: int, off=False) -> list[Text]:
    """The AI from its first layer to its last, each machine with its own: parts [[name, from, to, ready]]. One point of light for each word that goes
    through, as many a second as the network writes, until they would touch."""
    owner = [None] * n
    for i, (_, a, b, _) in enumerate(parts):
        owner[a:b] = [i] * (b - a)
    def color(x):
        i = owner[min(x * n // width, n - 1)]
        if i is None:
            return WAITS[0]
        name, _, _, ready = parts[i]
        return (RED if off else GOLD) if name == me else (BLUES if ready else WAITS)[i % 2]
    colors = [color(x) for x in range(width)]
    count = min(int(rate * CROSS_S + 0.99), width // 4)
    heads = {int((k / count + t / CROSS_S) % 1 * width) for k in range(count)}
    rows = []
    for y in range(high):
        r = Text()
        x = 0
        while x < width:
            lit = y == high // 2 and x in heads
            end = x + 1
            while not lit and end < width and colors[end] == colors[x] and not (y == high // 2 and end in heads):
                end += 1
            r.append("●" if lit else " " * (end - x), f"bold {NIGHT if colors[x] == GOLD else IVORY} on {colors[x]}" if lit else f"on {colors[x]}")
            x = end
        rows.append(r)
    return rows


def menu(models: list[dict], width: int, keys=False) -> list[Text]:
    """Every AI that the project knows for such a day, and what these computers can do with it (ladder.menu)."""
    rows = []
    for i, m in enumerate(models):
        state, fits = m.get("state"), not m["why"]
        mark, style = ("✓", GREEN) if state == "done" else ("✗", RED) if state == "failed" else ("▶", GOLD) if state in ("now", "next") else ("●", GREEN) if fits else ("○", FAINT)
        says = {"done": "tested", "failed": "did not run", "now": "running now", "next": "next"}.get(state) or (f"{m['lines']} copies fit" if m["lines"] > 1 else "it fits" if fits else m["why"])
        rows.append(row(width, [(f" {i + 1} " if keys and fits else "   " if keys else "", MUTED), (f"{mark}  ", style), (set_cell_size(m["name"], 20), f"bold {TEXT}" if fits else MUTED),
                                (f"{m['params_b']:>6g} billion   ", MUTED if fits else FAINT), (says, style if fits else FAINT)],
                        [(f"{m['gb']:.0f} GB, about {m['minutes']} min", MUTED)] if fits and not state else ()))
    return rows


def face(v: dict, width: int, height: int, t: float) -> list[Text]:
    """The whole screen, as rows. v: host, facts, mem (GB lent), doing, got, layers, why, linked, news. t: seconds, of any clock."""
    n, f, doing, (done, total) = v["news"], v["facts"], v["doing"], v["got"]
    wide, lay, tok, count = width - 4, v["layers"], n.get("tok_s", 0), n.get("machines", 1)
    chief, bad = doing == "running the validator", "on purpose" in doing
    blocks: list[tuple[int, list[Text]]] = []  # (how much it matters, its rows): when the terminal is small, the least important go first
    add = lambda matters, rows: blocks.append((matters, [*rows, Text("")]))

    add(9, [row(wide, [("BLIN", f"bold {GOLD}"), ("   many computers, one AI", MUTED)], [(f"{v['host']}", f"bold {TEXT}"), (f"   {n['clock']}" if n.get("clock") else "", MUTED)])])

    # one number, the one that matters now
    if "download" in doing and total:
        number, unit, about = f"{100 * done / total:.0f}", "%", f"of its part of the AI is here: {done / 1e9:.1f} of {total / 1e9:.1f} GB"
    elif chief and not tok and not n.get("audits"):
        number, unit, about = str(max(count - 1, 0)), "machines", "that will each hold a part of the AI"
    elif chief and n.get("audits"):
        number, unit, about = str(n.get("audits", 0)), "checks passed", f"of the work of {max(count - 1, 0)} machines" + (f", {n['caught']} cheater caught" if n.get("caught") else "")
    elif (lay or chief) and tok:
        number, unit, about = short(tok), "tokens per second", f"written by {count} computers together"
    elif lay:
        number, unit, about = str(lay[1] - lay[0]), "layers", f"of the {n['n_layer']} of this AI" if n.get("n_layer") else "of this AI"
    else:
        gb = n.get("gb") or v["mem"]
        number, unit, about = f"{gb:.0f}", "GB of memory", f"lent by {count} computers together" if count > 1 else "lent by this computer"
    gives = [(f.get("cpu", ""), ""), (f"{v['mem']:.0f} GB", "of memory lent"), (f"{f.get('cores', 0)}", "cores"), (f"{f.get('gflops', 0)}", "billion operations a second")] if f else []
    side = {i: [(a, f"bold {TEXT}" if b else MUTED), (f" {b}" if b else "", MUTED)] for i, (a, b) in enumerate(gives)}
    beside = {2: (unit, f"bold {TEXT}"), 4: (about, MUTED)}
    add(8, [row(wide, [(r, f"bold {GOLD}"), "   ", beside.get(i, "")], side.get(i, ())) for i, r in enumerate(big(number))])

    words = ("The validator: it cuts the AI and checks every machine" if chief
             else "Ready" if doing == "waiting" and v["linked"] else f"{doing[0].upper()}{doing[1:]}" + (f": layers {lay[0]} to {lay[1] - 1}" if lay and not bad else ""))
    if bad and n.get("caught") and "cheat" in doing:
        words = "It cheated, and the validator caught it"
    color = RED if bad else GREEN if doing == "computing" or chief else GOLD
    add(9, [row(wide, [("● " if int(t * 2) % 2 or doing == "computing" else "○ ", color), (words, f"bold {color}")], [(n.get("title", ""), MUTED)])])

    # the AI, cut
    lines = n.get("lines") or []
    if n.get("model") and n.get("n_layer"):
        mine = [x for x in lines if any(p[0] == v["host"] for p in x)]
        name = [(n["model"], f"bold {TEXT}"), (f"   {n['params_b']:g} billion numbers in {n['n_layer']} layers", MUTED)]
        if chief:
            bars = [r for x in lines[:5] for r in (*strip(x, n["n_layer"], wide, "", t, tok / len(lines), 1), Text(""))] or strip([], n["n_layer"], wide, "", t, 0, 1)
            add(7, [row(wide, name, [(f"{len(lines)} line{'s' * (len(lines) > 1)} of machines", MUTED)] if lines else ()), Text(""), *bars])
        else:
            line = mine[0] if mine else [[v["host"], *lay, False]] if lay else []
            bar = strip(line, n["n_layer"], wide, v["host"], t, tok / max(len(lines), 1), 5 if height > 35 else 3, bad)
            where = (lay[0] + lay[1]) * wide // (2 * n["n_layer"]) if lay else 0
            label = "▲ this computer" if where < wide // 2 else "this computer ▲"
            at = where if where < wide // 2 else where - cell_len(label) + 1
            add(7, [row(wide, name, [(f"one of {len(lines)} lines", MUTED)] if len(lines) > 1 else ()), *bar, *([row(wide, [" " * at, (label, RED if bad else GOLD)])] if lay else [])])

    if n.get("question"):
        said = textwrap.wrap(n.get("answer", ""), min(wide, 110)) or [""]
        add(6, [*(row(wide, [(x, MUTED)]) for x in textwrap.wrap(n["question"], min(wide, 110))), *(row(wide, [(x, TEXT), ("▌", GOLD) if i == len(said[-5:]) - 1 else ""]) for i, x in enumerate(said[-5:]))])
    elif n.get("menu"):
        add(5, [row(wide, [("What these computers can run together", f"bold {TEXT}")]), *menu(n["menu"], wide)])

    if crowd := n.get("crowd"):  # [[name, state]]
        cell = min(max(len(c[0]) for c in crowd) + 4, 20)
        per, paint = max(wide // cell, 1), {"here": MUTED, "load": GOLD, "work": BLUES[1], "chief": GREEN, "away": RED}
        cells = [((f"{'◆' if name == v['host'] else '■'} ", GOLD if name == v["host"] else paint[s]), (set_cell_size(name, cell - 2), f"bold {TEXT}" if name == v["host"] else MUTED)) for name, s in crowd]
        add(3, [row(wide, [("The computers", f"bold {TEXT}")]), *(row(wide, [p for c in cells[i:i + per] for p in c]) for i in range(0, len(cells), per))])

    foot = [row(wide, [(v["why"] or ("Linked to the others" if v["linked"] else "Looking for the others"), MUTED)], [("Ctrl-C removes everything from this computer", FAINT)])]
    while len(blocks) > 1 and sum(len(r) for _, r in blocks) + len(foot) + 1 > height:
        blocks.remove(min(blocks, key=lambda b: b[0]))
    air = [Text("")] * min((height - len(foot) - 1 - sum(len(r) for _, r in blocks)) // len(blocks), 1)
    rows = [Text(""), *(r for _, some in blocks for r in [*some, *air])][:max(height - len(foot), 0)]
    rows += [Text("")] * (height - len(foot) - len(rows)) + foot
    made = []
    for r in rows:
        r = Text("  ") + r
        r.truncate(width)
        r.pad_right(width - r.cell_len)
        r.style = f"on {NIGHT}"  # the terminal of the computer may be white
        made.append(r)
    return made


def moments() -> dict[str, dict]:
    """The moments of a mission of 20 computers, invented, with the choice of the real program."""
    from mission import ladder
    names = [f"c{1 + i // 7}r{1 + i % 7}s{(i * 5) % 9 + 1}" for i in range(20)]
    me, facts = names[8], {"cpu": "Intel Core i5-10500 @ 3.10GHz", "cores": 6, "gflops": 410}
    base = {"host": me, "facts": facts, "mem": 10.6, "doing": "waiting", "got": (0, 0), "layers": None, "why": "", "linked": True}
    crowd = lambda k, s: [[x, "chief" if s != "here" and i == 3 else s] for i, x in enumerate(names[:k])]
    can = lambda k: ladder.menu([{"id": str(i), "mib": 10.6 * 1024} for i in range(k - 1)], 0.8, 0.1, 200)
    parts = [[x, 0, 0, True] for i, x in enumerate(names) if i != 3]
    for i, p in enumerate(parts):
        p[1:3] = [i * 60 // 19, (i + 1) * 60 // 19]
    lay = next(p[1:3] for p in parts if p[0] == me)
    ai = {"model": "Qwen3.5 397B", "params_b": 397, "n_layer": 60, "machines": 20, "lines": [parts], "clock": "41 min"}
    said = {"question": "Imagine a computer made of many computers. Describe it in three sentences.", "answer": "Picture a hall of quiet machines, each of them holding "
            "a few layers of one mind. A thought enters the first, passes from one to the next, and leaves the last as a word. None of them knows the whole sentence, and"}
    half = [[[x, i * 24 // 9, (i + 1) * 24 // 9, True] for i, x in enumerate(names[a:a + 9])] for a in (0, 9)]
    return {"alone": base | {"doing": "measuring this computer", "facts": {}, "linked": False, "news": {}},
            "seven": base | {"news": {"title": "Waiting for the computers", "machines": 9, "gb": 95, "menu": can(9), "crowd": crowd(9, "here"), "clock": "3 min"}},
            "twenty": base | {"news": {"title": "Waiting for the computers", "machines": 20, "gb": 212, "menu": can(20), "crowd": crowd(20, "here"), "clock": "9 min"}},
            "download": base | {"doing": "downloading its layers", "layers": lay, "got": (3.4e9, 5.7e9), "news": ai | {"lines": [[[*p[:3], i % 3 == 0] for i, p in enumerate(parts)]], "crowd": crowd(20, "load")}},
            "write": base | {"doing": "computing", "layers": lay, "news": ai | said | {"tok_s": 6.2, "crowd": crowd(20, "work")}},
            "small": base | {"doing": "computing", "layers": half[0][8][1:3], "news": ai | said | {"model": "Qwen3.5 0.8B", "params_b": 0.8, "n_layer": 24, "lines": half, "tok_s": 165, "crowd": crowd(20, "work")}},
            "killed": base | {"doing": "killed on purpose", "layers": lay, "news": ai | said | {"tok_s": 5, "crowd": crowd(20, "work")}},
            "validator": base | {"doing": "running the validator", "host": names[3], "news": ai | said | {"model": "Qwen3.5 0.8B", "params_b": 0.8, "n_layer": 24, "lines": half, "tok_s": 165, "audits": 38, "caught": 1,
                                                                                                     "crowd": crowd(20, "work")}}}


if __name__ == "__main__":
    import sys
    import time

    from rich.console import Console, Group
    from rich.live import Live
    with Live(screen=True, auto_refresh=False, console=(console := Console())) as live:
        for v in [v for k, v in moments().items() if len(sys.argv) < 2 or k in sys.argv]:
            end = time.time() + 6
            while time.time() < end:
                live.update(Group(*face(v, *console.size, time.time())), refresh=True)
                time.sleep(0.12)
