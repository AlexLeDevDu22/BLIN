"""Makes the pages of the website from site/pages: the same top and foot on all of them, and every speed read from the calculation itself
(public/speed.js). A page is a few lines "name: value", a line "---", then HTML, or Markdown for the documentation.

    uv run python site/build.py            # writes site/public/**.html. It needs Node
    uv run python site/build.py --check    # says which ones are out of date (tests/test_site.py)

In a page, {{ ... }} is Python: a figure of FIG or a drawing of the functions below.
"""
import html
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path

from markdown_it import MarkdownIt

HERE = Path(__file__).resolve().parent
PUBLIC, PAGES, SITE = HERE / "public", HERE / "pages", "https://blin.garinio.com"
GITHUB, STORE = "https://github.com/AlexLeDevDu22/BLIN", "https://apps.apple.com/app/blin-miner/id6849986822"
# Opentensor's own node of the testnet, in the portal that reads any chain of this family
CHAIN = "https://polkadot.js.org/apps/?rpc=wss%3A%2F%2Ftest.finney.opentensor.ai%3A443#/explorer"
MENU = [
    ("Models", [("/models/", "Every model", "259 of the 300 most downloaded"), ("/models/giant/", "Giant", "700 billion parameters and more"),
                ("/models/medium/", "Medium", "100 to 450 billion"), ("/models/mini/", "Mini", "Below 40 billion")]),
    ("How it works", [("/how-it-works/", "Overview", "From a question to its answer"), ("/how-it-works/splitting/", "Cutting a model", "Where, and what travels"),
                      ("/how-it-works/model-types/", "Kinds of models", "Dense, experts, state space"), ("/how-it-works/verification/", "Catching cheaters", "One layer, computed again"),
                      ("/how-it-works/council/", "No one in charge", "Two thirds of the stake decide"), ("/how-it-works/speed/", "Speed", "Nine optimizations, measured"),
                      ("/how-it-works/rewards/", "Rewards", "Paid for verified work")]),
    ("Use cases", [("/use-cases/", "Overview", "Five ways to use it"), ("/use-cases/documents/", "Documents in bulk", "Extract, classify, check"), ("/use-cases/agents/", "Background agents", "Work that runs overnight"),
                   ("/use-cases/decisions/", "Decisions", "Route and moderate in one pass"), ("/use-cases/lasting-models/", "A model that stays", "Build on open weights"),
                   ("/use-cases/hardware/", "Your graphics card", "What a machine earns")]),
    ("Why BLIN", "/why/"), ("Simulation", "/simulation/"), ("Docs", "/docs/"),
]
DOCS = [
    ("Start", [("/docs/", "Introduction"), ("/docs/quickstart/", "Quickstart"), ("/docs/glossary/", "Glossary")]),
    ("Use the models", [("/docs/api/", "API overview"), ("/docs/api/chat/", "Chat completions"), ("/docs/api/decisions/", "Decisions"), ("/docs/api/models/", "Models"),
                        ("/docs/api/receipts/", "Receipts"), ("/docs/api/payment/", "Prices and payment"),
                        ("/docs/api/errors/", "Errors and limits")]),
    ("Lend a machine", [("/docs/machine/", "Install the client"), ("/docs/cli/", "blin, the manual"), ("/docs/cards/", "Graphics cards and servers"), ("/docs/app/", "iPhone and Mac app")]),
    ("Run the network", [("/docs/validator/", "Run a validator"), ("/docs/local/", "A network on one computer"), ("/docs/verify/", "Check our work")]),
    ("Reference", [("/docs/security/", "Security and privacy"), ("/docs/papers/", "Design documents")]),
]
FOOT = [
    ("Product", [("/models/", "Models"), ("/why/", "Why BLIN"), ("/simulation/", "Simulation"), ("/story/", "The story, in 3D"), ("/blin.mp4", "Film, 4 min")]),
    ("Technology", [(u, n) for u, n, _ in MENU[1][1]]),
    ("Developers", [("/docs/quickstart/", "Quickstart"), ("/docs/api/", "API"), ("/docs/cli/", "Command line"), ("/docs/verify/", "Check our work"), (GITHUB, "GitHub")]),
    ("Project", [(CHAIN, "Testnet explorer"), (STORE, "App Store"), ("/docs/papers/", "Design documents"), ("/support.html", "Support"), ("/privacy.html", "Privacy")]),
]

# The question of our examples. The small model that is awake on the testnet answers it well
ASKED = "Which city is in this text? Answer with its name only. Text: The meeting with Ana moved to Lisbon, on Friday."
ASK = {
    "curl": f"""curl {SITE}/v1/chat/completions \\
  -H 'content-type: application/json' \\
  -d '{{
    "model": "qwen3.5-0.8b",
    "temperature": 0,
    "messages": [{{"role": "user", "content": "{ASKED}"}}]
  }}'""",
    "python": f"""from openai import OpenAI

blin = OpenAI(base_url="{SITE}/v1", api_key="none")

answer = blin.chat.completions.create(
    model="qwen3.5-0.8b",
    temperature=0,
    messages=[{{"role": "user", "content": "{ASKED}"}}],
)
print(answer.choices[0].message.content)""",
    "js": f"""import OpenAI from "openai";

const blin = new OpenAI({{baseURL: "{SITE}/v1", apiKey: "none"}});

const answer = await blin.chat.completions.create({{
  model: "qwen3.5-0.8b",
  temperature: 0,
  messages: [{{role: "user", content: "{ASKED}"}}],
}});
console.log(answer.choices[0].message.content);""",
}

DECIDE = f"""curl {SITE}/v1/systemone \\
  -H 'content-type: application/json' \\
  -d '{{
    "state": "The parcel arrived broken and nobody answers my emails.",
    "questions": {{
      "team": {{
        "type": "choice",
        "instructions": "Which team should read this message?",
        "criteria": {{
          "shipping": "parcels and deliveries",
          "billing": "payments and invoices",
          "sales": "new orders"
        }}
      }}
    }}
  }}'"""
DECIDED = """{
  "model": "qwen3.5-0.8b",
  "answers": {
    "team": {
      "type": "choice",
      "choice": "shipping",
      "probabilities": {"shipping": 0.728746, "billing": 0.251806, "sales": 0.019449},
      "confidence": 0.593118,
      "label_mass": 0.948036
    }
  },
  "usage": {"input_tokens": 59, "output_tokens": 0}
}"""  # what the network said on 31 December 2026

FIG = json.loads(subprocess.run(["node", "--input-type=module", "-e", f"""
import {{AIS, KINDS, apart, network, reads, router, time}} from "{PUBLIC}/speed.js";
const out = {{}}, PEOPLE = 10000;
for (const [k, ai] of Object.entries(AIS)) {{
  const r = router(ai, PEOPLE), crew = Array(r.n).fill(KINDS[r.kind]), net = network(ai, crew, PEOPLE), own = apart(ai, crew, net.lines, PEOPLE);
  const some = [1, 2, 4, 8, 12, 16, 20, 24, 30, 40, 50].filter((n) => n <= r.people);
  out[k] = {{...ai, gb: ai.experts + ai.rest, read: reads(ai, 1), kind: KINDS[r.kind], n: r.n, seats: r.people, lines: net.lines, machines: net.machines, all: net.total, each: net.each, own, more: net.total / own,
    time: time(ai, crew, net, PEOPLE), curve: some.map((n) => [n, network(ai, crew, n).total, apart(ai, crew, 1, n)])}};
}}
console.log(JSON.stringify(out));"""], capture_output=True, text=True, check=True).stdout)


# ---- figures
def short(v: float) -> str:
    """Three figures, as the documents write them."""
    return f"{float(f'{v:.3g}'):,.0f}" if v >= 100 else f"{v:.0f}" if v >= 10 else f"{v:.1f}"


def params(v: float) -> str:
    return f"{float(f'{v / 1e12:.3g}'):g} trillion" if v >= 1e12 else f"{v / 1e9:.0f} billion"


def table(*names: str) -> str:
    """What 10,000 people get, model by model."""
    rows = "".join(f"<tr><th scope=row>{(f := FIG[k])['name']}</th><td>{params(f['params'])}</td><td>{f['gb']:,.0f} GB</td><td>{f['n']} {f['kind']['name']}</td><td>{f['lines']:,}</td>"
                   f"<td class=us>{short(f['all'])}</td><td>{short(f['own'])}</td><td>× {f['more']:.1f}</td></tr>" for k in names)
    return ("<div class=wide><table class=figures><thead><tr><th scope=col>Model</th><th scope=col>Parameters</th><th scope=col>Weighs</th><th scope=col>One line</th><th scope=col>Lines</th>"
            f"<th scope=col>BLIN, tokens/s</th><th scope=col>Traditional</th><th scope=col>Gain</th></tr></thead><tbody>{rows}</tbody></table></div>")


def bars(rows: list, says: str, unit="", top=None, text=None) -> str:
    """Horizontal bars, each with its figure. rows: (label, value, class). says: what they measure, and in what unit."""
    top = top or max(v for _, v, *_ in rows)
    return f"<p class=axis>{says}</p><dl class=bars>" + "".join(f'<div class="{c[0] if c else ""}"><dt>{n}</dt><dd><i style="width:{max(v / top * 100, .4):.1f}%"></i><b>{(text or short)(v)}{unit}</b></dd></div>' for n, v, *c in rows) + "</dl>"


def hundred(*parts: tuple) -> str:
    """A second of a machine, in a hundred cells. parts: (cells, class)."""
    return "<div class=hundred aria-hidden=true>" + "".join(f'<i class="{c}"></i>' * n for n, c in parts) + "</div>"


def curve(k: str) -> str:
    """The same machines, on their own and in a line, with more and more people."""
    pts, w, h = FIG[k]["curve"], 640, 344
    xm, ym = pts[-1][0], math.ceil(pts[-1][1] / 100) * 100
    x, y = lambda v: 52 + (v - 1) / (xm - 1) * (w - 186), lambda v: h - 62 - v / ym * (h - 110)
    grid = "".join(f'<path class=grid d="M52 {y(v):.0f}H{w - 134}"/><text x=44 y={y(v) + 4:.0f} text-anchor=end>{v}</text>' for v in range(0, ym + 1, 100))
    out = ""
    for i, c, name in ((2, "own", "Traditional"), (1, "us", "BLIN")):
        out += f'<path class="{c}" d="M' + "L".join(f"{x(p[0]):.1f} {y(p[i]):.1f}" for p in pts) + '"/>'
        out += "".join(f'<circle class="{c}" cx={x(p[0]):.1f} cy={y(p[i]):.1f} r=4><title>{p[0]} people: {short(p[i])} tokens/s, {name}</title></circle>' for p in pts)
        out += f'<text class="{c} end" x={w - 124} y={y(pts[-1][i]) + 1:.0f}>{name}</text><text x={w - 124} y={y(pts[-1][i]) + 21:.0f}>{short(pts[-1][i])}</text>'
    ticks = "".join(f'<text x={x(v):.0f} y={h - 38} text-anchor=middle>{v}</text>' for v in (1, 10, 20, xm))
    ticks += f"<text x=0 y=18>Tokens per second, for everyone together</text><text x={(w - 82) / 2:.0f} y={h - 8} text-anchor=middle>People asking at once</text>"
    return f'<svg class=curve viewBox="0 0 {w} {h}" role=img aria-label="Tokens per second of one line, from 1 to {xm} people">{grid}{ticks}{out}</svg>'


def slabs(groups: list, tall=92, deep=54, thin=5, step=9, gap=34, on=(), out=None, word=False, w=None, label=None) -> str:
    """A model cut in groups of layers, seen from the side. on: layers lit. out: the layer lifted out of its place."""
    d, at, i, art, edges = deep * .55, 8.0, 0, "", []
    base = tall + d + 24
    for g, n in enumerate(groups):
        start = at
        for j in range(n):
            up = 20 if i == out else 0
            x, y, c = at, base - up, " on" if i in on or i == out else ""
            last = j == n - 1
            art += (f'<g class="s{g % 4}{c}"><path class=side d="M{x + thin} {y}v{-tall}l{deep} {-d:.1f}v{tall}z"/><path class=top d="M{x} {y - tall}h{thin}l{deep} {-d:.1f}h{-thin}z"/>'
                    f'<path class=face d="M{x} {y}v{-tall}h{thin}v{tall}z"/></g>') + ("" if not last else "")
            at += step; i += 1
        edges.append((start, at - step + thin))
        at += gap if g < len(groups) - 1 else 0
    if word:
        art += "".join(f'<path class=word d="M{b + deep * .5 + 4:.0f} {base - tall * .5 - d * .5:.0f}h{max(gap - deep * .5 + 2, 8):.0f}"/>' for (_, b) in edges[:-1])
    if label:
        art += "".join(f'<text x={a:.0f} y={base + 20}>{t}</text>' for (a, _), t in zip(edges, label))
    wide, high = at + deep + 8, base + (28 if label else 8)
    return f'<svg class=slabs viewBox="0 0 {wide:.0f} {high:.0f}" aria-hidden=true{f" style=max-width:{w}px" if w else ""}>{art}</svg>'


def line(k: str, *others: str) -> str:
    """The moving drawing: a model, the machines that hold it, and the words of several people that cross it (line.js)."""
    tabs = "".join(f'<button data-ai="{o}" aria-pressed="{"true" if o == k else "false"}">{FIG[o]["name"]}</button>' for o in (k, *others)) if others else ""
    return (f'<figure class=line data-line="{k}">{f"<div class=tabs role=group aria-label=Model>{tabs}</div>" if tabs else ""}<canvas role=img aria-label="A model cut into machines, crossed by the words of several people"></canvas>'
            '<figcaption><span class=who></span><span class=what></span></figcaption></figure>')


def code(**ways: str) -> str:
    """The same call in several languages."""
    names = {"curl": "curl", "python": "Python", "js": "JavaScript", "text": "Shell", "json": "Answer"}
    return ("<div class=code><div class=tabs role=group aria-label=Language>" + "".join(f'<button aria-pressed="{"true" if not i else "false"}">{names[k]}</button>' for i, k in enumerate(ways)) + "</div>"
            + "".join(f'<pre{" hidden" if i else ""}><code>{html.escape(v.strip(chr(10)))}</code></pre>' for i, v in enumerate(ways.values())) + "</div>")


def kept(folder: str, name: str, whole_gb: int, layer_gb: float) -> str:
    """An answer that was kept with its receipt (scripts/receipt.py --save), and how to check it. A cell is a layer; in yellow, those that were computed again."""
    d = json.loads((HERE.parent / "evidence" / folder / "receipt.json").read_text())
    r, crew = d["receipt"], sorted(d["receipt"]["machines"], key=lambda m: m["layers"][0])
    assert all(m["check"]["verdict"] == "pass" for m in crew), "this one is not to be shown"
    file, last = r["weights"].split("/")[-1], crew[-1]["layers"][1]
    strip = "".join(f"<span style=flex:{m['layers'][1] - m['layers'][0]}>" + "".join(f'<i{" class=on" if m["check"]["layers"][0] <= i < m["check"]["layers"][1] else ""}></i>' for i in range(*m["layers"])) + "</span>" for m in crew)
    return (f'<div class="pair start"><div><p class=asked>{html.escape(d["messages"][-1]["content"])}</p><p class=answered>{html.escape(d["answer"].strip())}</p>'
            f'<p class=note>{name}. {r["tokens"]["written"]} tokens, on {time.strftime("%-d %B %Y", time.gmtime(r["created"]))}.</p>'
            f'<h3 class=again>Check it yourself</h3><p class=note>One layer is downloaded, {layer_gb:.1f} GB of the {whole_gb}, computed again on this very text, and compared.</p>'
            f'<p class=actions><a class=button href="https://colab.research.google.com/github/{GITHUB.split("/", 3)[3]}/blob/main/scripts/check_giant.ipynb">In your browser, for free</a></p><p class=note>Or on your computer:</p>'
            + code(text=f"git clone {GITHUB} && cd BLIN\nuv sync && scripts/build_engine.sh\nuv run python scripts/receipt.py --file evidence/{folder}")
            + f'</div><div class="panel receipt"><h3>Its receipt</h3><div class=strip role=img aria-label="{last} layers on {len(crew)} machines, one of each computed again">{strip}</div>'
            f'<p class=note><b class=cell></b>A layer <b class="cell on"></b>Computed again by the validator</p>'
            f'<dl><div><dt>Machines</dt><dd>{len(crew)}, for {last} layers. A layer of each was drawn after the answer, and computed again: {len(crew)} right of {len(crew)}</dd></div>'
            f'<div><dt>Weights</dt><dd><a href="{r["weights"]}">{file}</a><span class=sum>SHA-256 {r["weights_sha256"][0][:16]}</span></dd></div>'
            f'<div><dt>Signed</dt><dd>by the validator, over the digests of the question and of the answer</dd></div></dl>'
            f'<p class=note><a href="{GITHUB}/blob/main/evidence/{folder}/receipt.json">The whole receipt</a>, and <a href="/docs/api/receipts/">how to read it</a></p></div></div>')


def doc_table(name: str, start: str, *columns: int) -> str:
    """A table of docs/, as it is there: a figure is written in one place. columns: only these ones."""
    lines = [l.strip() for l in (HERE.parent / "docs" / name).read_text().split("\n")]
    i = next(i for i, l in enumerate(lines) if l.startswith(start))
    rows = [l for l in lines[i:next(j for j in range(i, len(lines) + 1) if j == len(lines) or not lines[j].startswith("|"))]]
    if columns:
        rows = ["|" + "|".join(r.split("|")[1:-1][c] for c in columns) + "|" for r in rows]
    out = MarkdownIt("commonmark").enable("table").render("\n".join(rows))
    return re.sub(r'href="(?!http)([^"]+)"', rf'href="{GITHUB}/blob/main/docs/\1"', out).replace("\n", "")


def steps(column: int) -> list:
    """The nine optimizations, as docs/PERFORMANCE.md measured them."""
    rows = re.findall(r"^\| ?\d? ?\| (Start|[A-Za-z0-9][\w -]+?) \|(.*)\|$", (HERE.parent / "docs/PERFORMANCE.md").read_text().split("## What each one does")[0], re.M)
    return [(n, float(r.replace("*", "").split("|")[column])) for n, r in rows if n != "Optimization"]


def families() -> str:
    """The other architectures, one by one."""
    text = (HERE.parent / "docs/MODELS.md").read_text()
    return "".join(f"<span>{n}</span>" for n in re.search(r"cut the same way: (.*?)\.\n", text)[1].split(", "))


def memory(k: str) -> str:
    """To scale, 10 GB a cell: what one machine keeps in its fast memory, and what a line does."""
    f, cells = FIG[k], lambda n, c: f'<i class="{c}"></i>' * n
    whole, fast, part = round(f["gb"] / 10), int(f["kind"]["lends"] / 10), math.ceil(f["gb"] / f["n"] / 10)
    return (f'<div class="ways two scale"><div><div class=cells>{cells(fast, "fast")}{cells(whole - fast, "slow")}</div><h3>Traditional: one machine, all of it</h3>'
            f'<p>{f["kind"]["lends"]:.0f} GB in the fast memory of the card. The other {f["gb"] - f["kind"]["lends"]:,.0f} GB wait in slow memory.</p></div>'
            f'<div><div class=crew>{"".join(f"<div class=cells>{cells(min(part, whole - i * part), 'fast')}</div>" for i in range(f["n"]) if whole > i * part)}</div>'
            f'<h3>BLIN: {f["n"]} machines, a part each</h3><p>{f["gb"] / f["n"]:.0f} GB on each card. Every layer is in fast memory.</p></div></div>')


def relay(people: int, machines=6, steps=18) -> str:
    """Who each machine of a line works for, moment after moment. The first person is in yellow."""
    out = ""
    for m in range(machines):
        for t in range(steps):
            who = (t - m) % machines
            busy = t >= m and who < people
            out += f'<rect class="{"me" if busy and not who else f"p{who % 3}" if busy else "off"}" x={t * 26 + 34} y={m * 26 + 26} width=23 height=23 rx=2 />'
        out += f"<text x=0 y={m * 26 + 42}>{m + 1}</text>"
    return f'<svg class=relay viewBox="0 0 {steps * 26 + 34} {machines * 26 + 50}" role=img aria-label="{people} people on a line of {machines} machines">{out}<text x=0 y=14>Machine</text><text x={steps * 26 + 31} y={machines * 26 + 44} text-anchor=end>Time, one step per column</text></svg>'


def split(way: str) -> str:
    """Three ways to share the layers of a model between three machines, and where a word waits for the network (yellow)."""
    out = ""
    for y in range(6):
        for x in range(12):
            m = {"layers": y // 2, "slices": x // 4, "experts": (x * 7 + y * 5) % 3}[way]
            out += f'<rect class=m{m} x={x * 20} y={y * 28} width=18 height=18 />'
        if way != "layers" or y in (1, 3):
            out += f'<path class=word d="M0 {y * 28 + 23}H238"/>' + ("" if way == "layers" else f'<path class=word d="M0 {y * 28 - 5}H238"/>' if y else "")
    return f'<svg class=split viewBox="0 -8 240 178" aria-hidden=true>{out}</svg>'


def layer(cells: int, lit: int, across: int) -> str:
    """One layer of a model: all its experts, and those that a word wakes."""
    size, on = 240 / across, {(i * 7919 + 13) % cells for i in range(lit)} if lit < cells else set(range(cells))
    out = "".join(f'<rect class="{"on" if i in on else ""}" x={i % across * size:.1f} y={i // across * size:.1f} width={size * .8:.1f} height={size * .8:.1f} />' for i in range(cells))
    return f'<svg class=layer viewBox="0 0 240 {math.ceil(cells / across) * size:.0f}" aria-hidden=true>{out}</svg>'


def wheel(works: list, now=2) -> str:
    """The wheel of the paydays: an arc for each machine, as long as its work, and the eighth that is paid now."""
    at, out, point = 0, "", lambda a, r: f"{120 + r * math.sin(a * math.tau):.1f} {120 - r * math.cos(a * math.tau):.1f}"
    for i, w in enumerate(works):
        end = at + w / sum(works)
        out += f'<path class=m{i % 3} d="M{point(at + .003, 112)}A112 112 0 {int(end - at > .5)} 1 {point(end - .003, 112)}L{point(end - .003, 74)}A74 74 0 {int(end - at > .5)} 0 {point(at + .003, 74)}z"/>'
        at = end
    a, b = now / 8, (now + 1) / 8
    out += f'<path class=now d="M{point(a, 66)}A66 66 0 0 1 {point(b, 66)}L120 120z"/>' + "".join(f'<path class=tick d="M{point(i / 8, 66)}L{point(i / 8, 118)}"/>' for i in range(8))
    return f'<svg class=wheel viewBox="0 0 240 240" role=img aria-label="A wheel with an arc for each machine. An eighth of it is paid at each epoch">{out}</svg>'


# ---- pages
def link(url: str, here: str, inside: str) -> str:
    return f'<a href="{url}"{" class=here aria-current=page" if url == here else ""}>{inside}</a>'


def top(here: str) -> str:
    out = ""
    for name, to in MENU:
        if isinstance(to, str):
            out += f'<a href="{to}"{" class=here" if here.startswith(to) else ""}>{name}</a>'
        else:
            inside = any(here == u for u, *_ in to)
            out += f'<div class=drop><button aria-expanded=false{" class=here" if inside else ""}>{name}</button><div class=menu>' + "".join(link(u, here, f"<b>{n}</b>{d}") for u, n, d in to) + "</div></div>"
    return (f'<header class=site-head><a class=brand href="/"><img src="/icon.svg" alt="" width=28 height=28>BLIN</a><button class=open aria-expanded=false>Menu</button><nav aria-label=Site>{out}</nav>'
            f'<div class=extra><a id=alive href="{CHAIN}" title="Bittensor testnet, read live from Opentensor\'s public node" hidden>Testnet <span></span></a><a href="{GITHUB}">GitHub</a><a class=button href="/docs/quickstart/">Get started</a></div></header>\n')


def foot() -> str:
    return ('<footer class=site-foot><div><b>BLIN</b><p>Bittensor Lightweight Intelligence Network. Open models too large for one machine, served by many.</p><p>Open source, MIT license. Test version on Bittensor\'s testnet, subnet 733: its points have no value.</p></div>'
            + "".join(f"<div><b>{n}</b>" + "".join(f'<a href="{u}">{t}</a>' for u, t in l) + "</div>" for n, l in FOOT) + "</footer>\n")


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", re.sub("<.*?>", "", text).lower()).strip("-")


def docs(here: str, body: str) -> str:
    side = "".join(f"<b>{n}</b>" + "".join(link(u, here, t) for u, t in l) for n, l in DOCS)
    body = re.sub(r"<h([23])>(.*?)</h\1>", lambda m: f'<h{m[1]} id="{slug(m[2])}">{m[2]}</h{m[1]}>', body)
    inside = "".join(f'<a href="#{i}">{t}</a>' for i, t in re.findall(r'<h2 id="(.*?)">(.*?)</h2>', body))
    flat = [x for _, l in DOCS for x in l]
    i = [u for u, _ in flat].index(here)
    near = "".join(f'<a href="{flat[j][0]}"><span>{w}</span>{flat[j][1]}</a>' for j, w in ((i - 1, "Before"), (i + 1, "Next")) if 0 <= j < len(flat))
    return (f'<div class=docs><details class=side open><summary>All pages of the documentation</summary><nav aria-label=Documentation>{side}</nav></details><main class=text>{body}<nav class=near aria-label="Other pages">{near}</nav></main>'
            f'<nav class=inside aria-label="On this page">{f"<b>On this page</b>{inside}" if inside else ""}</nav></div>\n')


def page(source: Path) -> tuple[Path, str]:
    meta, body = source.read_text().split("---\n", 1)
    meta = dict(l.split(": ", 1) for l in meta.strip().split("\n"))
    name = source.relative_to(PAGES).with_suffix("").as_posix()
    url = meta.get("url") or ("/" if name == "index" else "/" + name.removesuffix("index").strip("/") + "/")
    made = []  # our own pages, never a visitor's words. Markdown sees a word in the place of each, so it changes nothing in it
    body = re.sub(r"\{\{(.*?)\}\}", lambda m: made.append(str(eval(m[1].strip(), globals()))) or f"made{len(made) - 1}here", body, flags=re.S)
    if source.suffix == ".md":
        body = MarkdownIt("commonmark").enable("table").render(body)
    body = re.sub(r"<p>made(\d+)here</p>|made(\d+)here", lambda m: made[int(m[1] or m[2])], body)
    body = re.sub(r"<table>.*?</table>", lambda m: f"<div class=wide>{m[0]}</div>", body, flags=re.S)
    if url.startswith("/docs/"):
        body = docs(url, body)
    css, js = meta.get("css", "/pages.css").split(), meta.get("js", "/pages.js").split()
    title = meta["title"] if "BLIN" in meta["title"] else f"{meta['title']} | BLIN"
    head = [f"<title>{title}</title>", f'<meta name="description" content="{meta["description"]}">', '<meta name="theme-color" content="#070A11">',
            f'<meta property="og:title" content="{title}">', f'<meta property="og:description" content="{meta["description"]}">', f'<meta property="og:image" content="{SITE}/share.jpg">',
            f'<meta property="og:url" content="{SITE}{url}">', '<meta property="og:type" content="website">', '<meta name="twitter:card" content="summary_large_image">', f'<link rel="canonical" href="{SITE}{url}">',
            '<link rel="icon" href="/icon.svg" type="image/svg+xml">', *(f'<link rel="preload" href="{u}" as="fetch" crossorigin>' for u in meta.get("fetch", "").split()),
            '<link rel="preload" href="/fonts/inter-600.woff2" as="font" type="font/woff2" crossorigin>', *(f'<link rel="stylesheet" href="{u}">' for u in ("/base.css", *css)),
            *(f'<link rel="modulepreload" href="{u}">' for u in meta.get("with", "").split()), *(f'<script src="{u}" type="module"></script>' for u in ("/nav.js", *js))]
    out = ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n' + "\n".join(head)
           + f'\n</head>\n<body{f""" class="{meta["class"]}" """.rstrip() if "class" in meta else ""}>\n' + top(url) + body.strip("\n") + "\n" + ("" if meta.get("foot") == "no" else foot()) + "</body>\n</html>\n")
    return PUBLIC / (url.strip("/") if url.endswith(".html") else url.strip("/") + "/index.html").lstrip("/"), out


def everything() -> dict[Path, str]:
    made = dict(page(p) for p in sorted(PAGES.rglob("*")) if p.suffix in (".html", ".md"))
    urls = sorted("/" + p.relative_to(PUBLIC).as_posix().removesuffix("index.html") for p in made)
    made[PUBLIC / "sitemap.xml"] = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(f"<url><loc>{SITE}{u}</loc></url>\n" for u in urls) + "</urlset>\n")
    made[PUBLIC / "robots.txt"] = f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n"
    return made


if __name__ == "__main__":
    made = everything()
    old = [p for p, text in made.items() if not p.exists() or p.read_text() != text]
    if "--check" in sys.argv:
        sys.exit("out of date, run site/build.py: " + ", ".join(str(p.relative_to(PUBLIC)) for p in old) if old else 0)
    for p in old:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(made[p])
    print(f"{len(made)} files, {len(old)} written")
