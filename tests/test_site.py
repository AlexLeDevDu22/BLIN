"""The website and docs/GIANTS.md say what the cost model gives, and quote measures that exist.

    uv run python tests/test_site.py      # needs Node
"""
import itertools
import json
import re
import statistics
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.giants import giants  # noqa: E402

SITE = ROOT / "site/public"
PAGE = (SITE / "story/index.html").read_text().replace("&nbsp;", " ")
GIANTS = (ROOT / "docs/GIANTS.md").read_text()
MEASURES = re.sub(" +", " ", (ROOT / "docs/MEASURES.md").read_text())  # an editor may align the columns of the tables
WORLD = json.loads((ROOT / "docs/perf/world.json").read_text())
M = json.loads(subprocess.run(["node", "--input-type=module", "-e", f"""
import {{LAND}} from "{ROOT}/site/public/land.js";
import {{HOP, MODELS, MACHINES, fits, network, read, share, size}} from "{ROOT}/site/public/giants.js";
const out = {{}};
for (const [k, m] of Object.entries(MODELS)) {{
  const need = Object.fromEntries(Object.keys(MACHINES).map((x) => [x, Math.ceil(m.layers / fits(m, x))]));
  out[k] = {{...m, size: size(m), read: read(m), need, alone: Object.keys(MACHINES).map((x) => share(m, [x])),
    just: Object.entries(need).filter(([, n]) => n < 1e3).map(([x, n]) => [share(m, Array(n).fill(x)), share(m, Array(n - 1).fill(x))]),
    net: [1e2, 1e3, 1e4, 1e5].map((n) => network(m, n))}};
}}
out.land = LAND; out.hop = HOP; out.fits = Object.fromEntries(Object.keys(MACHINES).map((x) => [x, fits(MODELS.kimi, x)]));
console.log(JSON.stringify(out));"""], capture_output=True, text=True, check=True).stdout)
HOP, FITS, LAND = M.pop("hop"), M.pop("fits"), M.pop("land")
FILES = {"kimi": "kimi-k3.1-pro", "deepseek": "deepseek-v4-pro", "glm": "glm-5.3"}
FLASH = "deepseek-v4.1-flash"  # on the documents only: a large workstation holds it alone, with a part on its disk


def test_model():
    """The website counts as the planner does, from the header of the published files."""
    for k, m in M.items():
        prof, runs = giants()[FILES[k]], [r for r in WORLD if r["model"] == FILES[k]]
        assert m["layers"] == prof["n_layer"] and abs(m["read"] / (sum(prof["reads_mib"]) * 1.048576e-3) - 1) < 0.01, (k, m["read"])
        assert m["alone"] == [None] * 4, "a giant fits in one machine"
        for enough, fewer in m["just"]:  # as many machines as said hold every layer, and one less does not
            assert sum(enough) == m["layers"] and fewer is None
        for net, r in zip(m["net"], runs, strict=True):
            assert (net["lines"], round(net["people"]), round(net["all"])) == (r["lines"], r["users at once"], r["tok_s"]), (k, net, r)
    assert HOP == next(r for r in WORLD if (r["model"], r["devices"]) == (FILES["kimi"], 10_000))["from a machine to the next, ms"]


def rounded(v, digits=3):
    return f"{float(f'{v:.{digits}g}'):,.0f}"


def test_page():
    kimi, net = M["kimi"], M["kimi"]["net"][2]
    kb = [f(sum(p.width for p in c) for c in giants()[FILES["kimi"]]["cuts"] if c) * 1.0625 / 1024 for f in (min, max)]
    assert f"needs <b>{kimi['size']:,} GB</b>" in PAGE and "2.78 trillion" in PAGE and kimi["params"] == 2780e9
    assert f"{round(kimi['params'] / 31557600, -3):,.0f} years" in PAGE  # to count them, one each second
    assert f"{FITS['gpu']} layers out of {kimi['layers']}" in PAGE and f"if (id.z < {FITS['gpu']}.)" in (SITE / "world.js").read_text()  # what one graphics card holds
    for key, value in {"tokens": f"{net['all'] * 86400 / 1e9:.1f} billion", "people": rounded(net["people"]), "copies": f"{net['lines']:,}"}.items():
        assert f'id="{key}">{value}<' in PAGE, (key, value)
    for said in (f"{kimi['width']:,} numbers", f"{kimi['chosen'][0]} experts out of {kimi['chosen'][1]}", f"{kimi['read']:.0f} GB read",
                 f"{FITS['gaming']} layer out of {kimi['layers']}", f"{kb[0]:.0f} to {kb[1]:.0f} KB", f"about {HOP:.0f} ms"):  # what a word meets
        assert said in PAGE, said
    for kind, n in FITS.items():
        assert re.search(rf'data-add="{kind}"><b>[^<]+</b><span>\+{n} layers?<', PAGE), (kind, n)
    pages, shared = [re.findall(r'\bid="([^"]+)"', p.read_text()) for p in (SITE / "story/index.html", SITE / "simulation/index.html")], (SITE / "style.css").read_text()
    assert all(len(set(ids)) == len(ids) for ids in pages)
    assert not [i for i in pages[1] if i not in pages[0] and f"#{i} " in shared] and "#city" not in shared, "both pages read style.css"
    command = re.search(r'id="command"[^>]*>([^<]+)<', PAGE)[1]
    assert command in (ROOT / "README.md").read_text() and command in (ROOT / "scripts/install.sh").read_text()
    assert "caught 25 s later" in MEASURES and "<dt>to catch a cheater</dt><dd>25 s</dd>" in PAGE
    assert "259 of the 300 most downloaded" in (ROOT / "docs/MODELS.md").read_text() and "models can be cut</dt><dd>259</dd>" in PAGE
    assert "| Audits | 24,158 |" in MEASURES and "69 hours without a stop</dt><dd>24,158</dd>" in PAGE
    game = (SITE / "break.js").read_text()
    assert "Banned, and paid nothing. On our testnet: 25 seconds." in game and "The answer goes on. On our testnet: 12 seconds." in game
    for name in re.findall(r'(?:from |href=)"\.?/([a-z]+\.js)"', PAGE + (SITE / "site.js").read_text()):
        assert (SITE / name).exists() and f'href="/{name}"' in PAGE, f"{name} is not loaded with the page"


def test_game():
    """Three machines are slashed, then one lies: all are replaced, and the answer never loses nor repeats a word."""
    out = json.loads(subprocess.run(["node", "--input-type=module", "-e", f"""
const pen = new Proxy({{}}, {{get: () => () => {{}}, set: () => true}}), made = {{}}, on = {{}}, said = [];
Object.assign(globalThis, {{innerWidth: 800, innerHeight: 600, devicePixelRatio: 1, addEventListener: (k, f) => {{ on[k] = f; }},
  document: {{createElement: () => ({{}}), getElementById: (id) => made[id] ??= {{getContext: () => pen, append: (s) => said.push(s), childElementCount: 0}}}}}});
const {{TEXT, game}} = await import("{SITE}/break.js");
const g = game({{world: {{part: new Float32Array(64)}}, kinds: Array(7).fill("gpu"), boxes: () => [...Array(7).keys()].map((i) => [i * 100, 0, i * 100 + 80, 100]), open: () => true, calm: true}});
const play = (s) => {{ for (let t = 0; t < s; t += 1 / 60) g.step(1 / 60, true); }}, at = (x) => ({{button: 0, clientX: x, clientY: 50, target: {{}}}});
const lost = () => g.down.flatMap((d, i) => d ? [i] : []), out = {{}};
play(2); on.pointerdown(at(190)); on.pointermove(at(300)); on.pointermove(at(470)); on.pointerup(at(470));
out.slashed = lost(); const n = said.length; play(1.5); out.waited = said.length === n; play(4); out.back = lost(); out.went = said.length > n;
on.pointerdown(at(540)); on.pointerup(at(540)); out.liar = g.wrongFrom() + "," + lost(); play(9); out.after = lost();
out.wrong = said.filter((s) => s.className).length;
out.right = said.filter((s) => !s.className).every((s, i) => s.textContent === TEXT[i % TEXT.length] + " ");
console.log(JSON.stringify(out));"""], capture_output=True, text=True, check=True).stdout)
    assert out.pop("wrong") > 3
    assert out == {"slashed": [2, 3, 4], "waited": True, "back": [], "went": True, "liar": "-1,5", "after": [], "right": True}, out


def test_steps():
    """One push, small or large, takes the page to its next stop: its momentum does not go further, and the page never rests between two stops."""
    out = json.loads(subprocess.run(["node", "--input-type=module", "-e", f"""
const {{pushes, Way}} = await import("{SITE}/steps.js");
let seed = 1; const any = () => (seed = seed * 16807 % 2147483647) / 2147483647;
// a finger on a trackpad: it speeds up, then its momentum dies slowly. speed in pixels per ms, from t0 to t1
const flick = (t0, speed, t1 = 1e9) => {{ const l = []; for (let t = t0, v = 1; t < t1 && v > 0.012;) {{ const d = 8 + any() * 17; t += d; v = speed * (t - t0 < 60 ? (t - t0) / 60 : Math.exp((t0 + 60 - t) / 400)); l.push([Math.round(v * d * (0.8 + any() * 0.4)), t]); }} return l; }};
const read = (events) => {{ const push = pushes(); return events.map(([d, t, stuck]) => push(d, t, stuck)).filter(Boolean).join(); }}, up = (l) => l.map(([d, t]) => [-d, t]);
const even = (n, delta, every) => [...Array(n).keys()].map((i) => [delta, i * every]), stalled = flick(0, 3); const cut = stalled.findIndex(([, t]) => t > 300), end = stalled.findIndex(([, t]) => t > 520);
stalled.splice(cut, end - cut, [stalled.slice(cut, end).reduce((s, [d]) => s + d, 0), stalled[end - 1][1], true]);
const many = (make) => [...new Set([...Array(200).keys()].map((i) => read(make(i))))].join(" or ");
const out = {{
  gentle: many(() => flick(0, 0.3)), strong: many(() => flick(0, 6)), two: many(() => [...flick(0, 3, 600), ...flick(600, 3)]), quick: many(() => [...flick(0, 3, 500), ...flick(500, 4)]), back: many(() => [...flick(0, 3, 500), ...up(flick(500, 2))]),
  notch: read([[100, 0]]), mac: read([[4, 0]]), roll: read(even(6, 100, 60)), notches: read(even(3, 100, 400)), slow: read(even(50, 2, 16)), held: read(even(150, 20, 16)), stalled: read(stalled),
}};
const run = (way, s) => {{ for (let t = 0; t < s; t += 1 / 60) way.step(1 / 60); return way.moving ? "moving" : way.to; }}, way = new Way(1, () => 4.6);
way.go(2); out.first = run(way, 2.2); way.go(3); run(way, 0.3); const k = way.k; way.go(2); out.turned = [Math.abs(way.k - (1 - k)) < 1e-9, run(way, 2.2)]; way.go(3); run(way, 0.4); way.go(4); run(way, 0.4); way.go(5); out.far = run(way, 2.2);
console.log(JSON.stringify(out));"""], capture_output=True, text=True, check=True).stdout)
    assert out == {"gentle": "1", "strong": "1", "two": "1,1", "quick": "1,1", "back": "1,-1", "notch": "1", "mac": "1", "roll": "1", "notches": "1,1,1", "slow": "1", "held": "1,1,1", "stalled": "1",
                   "first": 2, "turned": [True, 2], "far": 5}, out


def test_place():
    """The time zones and the key of the chain."""
    zones = json.loads((SITE / "zones.json").read_text())
    assert len(zones) > 400 and all(-90 <= z[0] <= 90 and -180 <= z[1] <= 180 for z in zones.values())
    assert zones["Europe/Paris"] == [48.9, 2.3] and zones["Asia/Calcutta"][2] == "Kolkata"
    netuid = re.search(r"TESTNET_NETUID = (\d+)", (ROOT / "blin/common.py").read_text())[1]
    assert re.search(r'KEY = "0x[0-9a-f]{64}(\w+)"', (SITE / "chain.js").read_text())[1] == int(netuid).to_bytes(2, "little").hex()


def test_land():
    """The coasts drawn by hand: our cities stand on them, but for small islands."""
    def inside(p, x, y):
        points = list(zip(p[::2], p[1::2]))
        return sum((b > y) != (d > y) and x < (c - a) * (y - b) / (d - b) + a for (a, b), (c, d) in zip(points, points[1:] + points[:1])) % 2

    cities = json.loads((ROOT / "site/public/cities.json").read_text())
    near = [any(inside(p, lon + dx, lat + dy) for p in LAND for dx in (-1, 0, 1) for dy in (-1, 0, 1)) for lat, lon, _ in cities]
    assert sum(near) / len(near) > 0.98, f"{len(near) - sum(near)} cities in the sea"


def in_line(prof: dict, lends: float) -> int:
    """How many machines that lend so many GB hold a model that is only cut in some places. 0: a piece is too large for them."""
    gb, at, many = [0, *itertools.accumulate(x * 1.048576e-3 for x in prof["layer_mib"])], 0, 0
    while at < prof["n_layer"]:
        ends = [i for i in range(at + 1, prof["n_layer"] + 1) if (i == prof["n_layer"] or prof["cuts"][i]) and gb[i] - gb[at] <= lends]
        if not ends:
            return 0
        at, many = ends[-1], many + 1
    return many


SPEED = json.loads(subprocess.run(["node", "--input-type=module", "-e", f"""
import {{AIS, KEPT, KINDS, PLACES, apart, line, network, reads, router, takes, time}} from "{SITE}/speed.js";
const many = (o) => Object.entries(o).flatMap(([k, n]) => Array(n).fill(KINDS[k])), city = PLACES.city;
const lines = {{kimi: {{b200: 12}}, deepseek: {{b200: 8}}, glm: {{h200: 7}}, flash: {{h200: 3}}, qwen: {{gaming: 10}}, oss: {{gaming: 3}}}}, out = {{AIS, KEPT, lines: {{}}, start: lines}};
for (const [k, l] of Object.entries(lines)) out.lines[k] = {{reads: reads(AIS[k], 1), by: [1, 4, 16, 64, 256].map((n) => line(AIS[k], many(l), city, n)),
  lends: many(l).map((m) => m.lends), near: line(AIS[k], many(l), PLACES.room, 1).each, far: line(AIS[k], many(l), PLACES.world, 1).each,
  few: line(AIS[k], many(l).slice(0, Math.ceil((AIS[k].experts + AIS[k].rest) / many(l)[0].lends) - 1), city, 1)}};
const v4 = {{active: 13e9, chosen: [6, 256], layers: 43, state: 0.1126, pieces: [3, ...Array(40).fill(1)], wide: 16384, drafts: true, experts: 148, rest: 6.6}};
// a layer of 3.569 GB, of which a word reads 0.227, on an M5: 166 GB/s seen for one word, 4.2 TFLOPS
const x = (3.569 - 0.227) / (1 - 6 / 256), one = {{active: 13e9 / 43, chosen: [6, 256], experts: x, rest: 0.227 - x * 6 / 256}};
out.m5 = Object.fromEntries({json.dumps([int(n) for n in json.loads((ROOT / "blin/calibration/moe.json").read_text())["layer_ms"]])}.map((n) => [n, takes(one, {{gbs: 166 / 0.7, tf: 4.2}}, n)]));
out.t4 = Object.fromEntries([8, 9, 13, 17, 32, 64, 128, 512].map((n) => [n, takes(one, {{gbs: 320, tf: 8.1}}, n)]));  // 320 GB/s, 8.1 TFLOPS: NVIDIA's figures
out.lampas = line(AIS.deepseek, many({{gpu: 11}}), {{ms: 12.6, gbit: 1}}, 1).each; out.shard = line(v4, many({{gaming: 6}}), {{ms: 10, gbit: 1}}, 1).each;
out.router = Object.entries(AIS).flatMap(([k, ai]) => [1, 100, 10000, 100000].map((people) => {{ const r = router(ai, people), crew = Array(r.n).fill(KINDS[r.kind]), net = network(ai, crew, people); return {{k, people, r, name: KINDS[r.kind].name, reads: reads(ai, 1), net, alone: apart(ai, crew, net.lines, people), time: time(ai, crew, net, people)}}; }}));
out.gap = ["deepseek", "glm", "kimi"].flatMap((k) => {{ const r = router(AIS[k], 10000), crew = Array(r.n).fill(KINDS[r.kind]); return [1, 16, r.people].map((people) => ({{k, people, with: network(AIS[k], crew, people).total, alone: apart(AIS[k], crew, 1, people)}})); }});
console.log(JSON.stringify(out));"""], capture_output=True, text=True, check=True).stdout)


def test_simulation():
    """The page /simulation counts with the published files, holds the models it says, and docs/SIMULATION.md quotes it."""
    ladder = {m["name"]: m["files"][0]["prof"] for m in json.loads((ROOT / "mission/ladder.json").read_text())}
    ladder = {k: ladder[ai["name"]] for k, ai in SPEED["AIS"].items() if k in ("qwen", "small", "q122", "q35", "q9")}
    alone = {r["k"]: r["reads"] for r in SPEED["router"]}
    for k, prof in {**{k: giants()[f] for k, f in FILES.items()}, "flash": giants()[FLASH], "mistral": giants()["mistral-5-flash"], **ladder}.items():
        ai, gb = SPEED["AIS"][k], 1.048576e-3
        edges = [0, *(i for i in range(1, prof["n_layer"]) if prof["cuts"][i]), prof["n_layer"]]
        assert ai["pieces"] == [b - a for a, b in itertools.pairwise(edges)], k
        for said, real in ((ai["experts"] + ai["rest"], (sum(prof["layer_mib"]) + prof["embed_mib"] + prof["head_mib"]) * gb), (alone[k], sum(prof["reads_mib"]) * gb),
                           (ai["state"], sum(prof["ctx_mib"]) / prof["n_seq"] * gb), (ai["wide"], statistics.median(sum(p[1] for p in c) for c in prof["cuts"] if c))):
            assert abs(said / real - 1) < 0.015, (k, said, real)
    doc, readme, guide = ((ROOT / p).read_text() for p in ("docs/SIMULATION.md", "README.md", "JUDGES.md"))
    for k, r in SPEED["lines"].items():
        ai, by = SPEED["AIS"][k], r["by"]
        for one in by:
            assert sum(one["layers"]) == ai["layers"] and sum(ai["pieces"]) == ai["layers"]
            for n, lends in zip(one["layers"], r["lends"], strict=True):  # the layers and everyone's conversation fit
                assert n * (ai["experts"] + ai["rest"] + ai["state"] * one["served"]) / ai["layers"] <= lends * 1.0001, k
            assert one["pass"] >= sum(one["stages"]) and one["together"] <= one["served"]
        assert r["few"] is None, f"{k} fits in fewer GB than it weighs"
        assert all(a["each"] >= b["each"] * 0.999 and a["all"] <= b["all"] * 1.001 for a, b in itertools.pairwise(by)), k  # a crowd slows each person, not the line
        assert r["near"] > by[0]["each"] > r["far"], k
        day = by[2]["all"] * 1000 * 86400 * SPEED["KEPT"] / 1e9
        speed = [f"{v:.0f}" if v >= 10 else f"{v:.1f}" for v in (by[0]["each"], by[2]["each"], by[2]["all"])]
        (kind, n), = SPEED["start"][k].items()
        name = {"b200": "NVIDIA B200", "h200": "NVIDIA H200", "gaming": "RTX 5090"}[kind]
        assert re.search(rf"^\| {re.escape(ai['name'])}[^|]*\| {n} {name} \| {' [|] '.join(speed)} \| {day:.1f} billion \|$", doc, re.M), (k, speed, f"{day:.1f}")
        if k == "deepseek":
            assert f"DeepSeek V4 Pro on {n} {name} in one city, {speed[1]} tokens per second for each of 16 people at once; a thousand such lines, {day:.1f} billion" in guide
            assert f"A line of {n} {name} in one city would write DeepSeek V4 Pro at {speed[1]} tokens per second for each of 16" in (ROOT / "docs/PROPOSAL.md").read_text()
    shown = 0
    for r in SPEED["router"]:  # everyone is answered, by short lines, faster than people read
        net, people = r["net"], r["people"]
        assert net["lines"] * r["r"]["people"] >= people > (net["lines"] - 1) * r["r"]["people"] and net["machines"] == net["lines"] * r["r"]["n"] and r["r"]["n"] <= 16, r
        assert net["each"] > 5 and abs(net["total"] - net["each"] * people) < 1 and net["served"] == people / net["lines"], r
        if people == 10000:
            ai, all_, each = SPEED["AIS"][r["k"]]["name"], f"{float(f'{net["total"]:.3g}'):,.0f}", f"{net['each']:.0f}" if net["each"] >= 10 else f"{net['each']:.1f}"
            line = f"{r['r']['n']} {r['name']}"
            assert f"| {ai} | {line} | {r['r']['people']} | {net['lines']:,} | {net['machines']:,} | {all_} | {each} |" in doc, (ai, line, all_, each)
            own, own_each = f"{float(f'{r["alone"]:.3g}'):,.0f}", r["alone"] / people  # the same machines without BLIN
            assert f"| {ai} | {net['machines']:,} {r['name']} | {all_} | {own} | × {net['total'] / r['alone']:.1f} | {each} | {own_each:.1f} |" in doc or own_each >= 10 and f"| {own} | × {net['total'] / r['alone']:.1f} | {each} | {own_each:.0f} |" in doc, (ai, own)
            assert (net["total"] > r["alone"]) == (r["k"] != "q9"), "the documents say that BLIN only loses with the smallest"
            if row := re.search(rf"^\| {re.escape(ai)} \|[^|]*\| (.+) \|$", readme, re.M):  # the README shows some of them
                assert row[1] == f"{line} | {net['lines']:,} | **{all_} tokens/s** | {own} | {each}", (ai, row[1])
                shown += 1
            if r["k"] == "deepseek":
                assert f"for 10,000 people at once on {ai}, {net['lines']} lines of {line} write {all_} tokens per second in all" in guide
                assert f"For 10,000 people who ask {ai} at once, {net['lines']} lines of {line} would write {all_} tokens" in (ROOT / "docs/PROPOSAL.md").read_text()
    assert shown == 4
    for said in ("$1.17 to $2.81", "389 machines"):  # what a machine earns, and when customers burn as much as the chain mints
        assert all(said in (ROOT / p).read_text() for p in ("README.md", "JUDGES.md", "docs/PROPOSAL.md", "docs/ECONOMY.md")), said
    home = PAGE
    for g in SPEED["gap"]:  # the same machines on one line, without BLIN and with it, and more and more people
        ours, own, more = *(f"{v:.0f}" if v >= 100 else f"{v:.1f}" for v in (g["with"], g["alone"])), f"{g['with'] / g['alone']:.1f}"
        assert f"| {g['people']} | {own} | {ours} | × {more} |" in doc, g
        assert g["k"] != "deepseek" or g["people"] not in (1, 30) or f"{more} {'times more for one person' if g['people'] == 1 else 'for 30'}" in guide, g
    r = next(r for r in SPEED["router"] if r["k"] == "deepseek" and r["people"] == 10000)
    assert f"<h2>Same machines. {r['net']['total'] / r['alone']:.1f} times more.</h2>" in home and f"{r['net']['machines']:,} NVIDIA H200" in home
    assert all(f"<b>{float(f'{v:.3g}'):,.0f}</b>" in home for v in (r["alone"], r["net"]["total"])) and f"{r['alone'] / 10000:.1f} for each person" in home and f"{r['net']['each']:.0f} for each person" in home
    alone, ours = r["time"]["alone"], r["time"]["ours"]  # where the traditional way loses its time
    assert f"computes {alone['works'] * 100:.0f} % of the time and waits for the ordinary memory the other {alone['waits'] * 100:.0f} %" in doc and f"computes {ours['works'] * 100:.0f} % of the time" in doc
    assert f"**waits {alone['waits'] * 100:.0f} % of the time**" in readme
    assert all(abs(sum(side.values()) - 1) < 1e-9 and min(side.values()) >= 0 for x in SPEED["router"] for side in x["time"].values())
    front = (SITE / "index.html").read_text()  # the first page takes its figures from speed.js itself (site/build.py)
    assert f"<h2>Same machines. {r['net']['total'] / r['alone']:.1f} times more.</h2>" in front and all(f"<b>{float(f'{v:.3g}'):,.0f} tokens/s</b>" in front for v in (r["alone"], r["net"]["total"]))
    timed = json.loads((ROOT / "blin/calibration/moe.json").read_text())["layer_ms"]
    assert all(abs(SPEED["m5"][n] / ms - 1) < 0.25 for n, ms in timed.items() if n != "1") and f"| {timed['1']:.1f} ms | {SPEED['m5']['1']:.1f} ms |" in doc
    t4 = json.loads((ROOT / "evidence/nvidia-t4-2026-12-30/layer-times.json").read_text())["layer_ms"]
    assert all(abs(ms / t4[n] - 1) < 0.15 for n, ms in SPEED["t4"].items() if n != "512") and f"| {t4['512']:.0f} ms | {SPEED['t4']['512']:.0f} ms |" in doc
    assert f"| 17.8 tokens/s | {SPEED['lampas']:.0f} |" in doc and f"| 30 tokens/s | {SPEED['shard']:.0f} |" in doc
    page = (SITE / "simulation/index.html").read_text()
    assert "Calculated, not measured: no AI runs on this page." in page and 'href="/speed.js"' in page and 'href="/giants.js"' in page


def test_pages():
    """All pages come from site/pages, their links lead somewhere, and what they say by hand is what the documents and the programs say."""
    subprocess.run([sys.executable, ROOT / "site/build.py", "--check"], check=True)
    for css in SITE.glob("*.css"):
        assert css.read_text().count("{") == css.read_text().count("}"), css  # a browser says nothing: the rest of the file becomes part of a @media
    pages = {"/" + p.relative_to(SITE).as_posix().removesuffix("index.html"): p.read_text() for p in SITE.rglob("*.html")}
    ids = {url: re.findall(r'\bid="?([\w-]+)', text) for url, text in pages.items()}
    for url, text in pages.items():
        assert len(ids[url]) == len(set(ids[url])) and text.count("<h1") == 1 and "{{" not in text and not re.search("without BLIN", text, re.I), url  # it is "traditional", and "BLIN"
        for link in re.findall(r'(?:href|src)="([^"]+)"', text):
            path, _, part = link.partition("#")
            if ours := re.match(r"https://github.com/AlexLeDevDu22/BLIN/(?:blob|tree)/main/(.+)", path):
                assert (ROOT / ours[1]).exists(), (url, link)
            elif not path.startswith("http") and path not in ("/network", "/blin.mp4"):  # the validator's own page, and a film that is not in git
                assert (path or url) in pages or (SITE / path[1:]).is_file(), (url, link)
                assert not part or (path or url) == "/simulation/" or part in ids[path or url], (url, link)
    docs = "".join(p.read_text() for p in [*(ROOT / "docs").glob("*.md"), ROOT / "README.md", ROOT / "blin/api.py"])
    for p in {*(ROOT / "site/pages").rglob("*.*")} - {ROOT / "site/pages/story.html"}:  # test_page counts the story
        said = set(re.findall(r"\b\d{1,3}(?:,\d{3})+\b", p.read_text())) - {"14,000", "9,000", "5,000", "3,000"}  # an example
        assert not (lost := [n for n in said if n not in docs and n.replace(",", "_") not in docs and str(int(n.replace(",", ""))) not in docs]), (p.name, lost)
    api = (ROOT / "blin/api.py").read_text()
    for name, value in {"AT_ONCE": "at the same time | 8 |", "TOKENS, TOKENS_S": "given back | 50 per second"}.items():
        assert value in (ROOT / "site/pages/docs/api/errors.md").read_text() and re.search(rf"^{name} = .*\b{value.split(' | ')[1].split()[0]}\b", api, re.M), name
    for page, program in (("cli", "client"), ("validator", "validator"), ("cards", "miner")):  # the manual knows the options of the program
        known = set(re.findall(r'add_argument\("(--[a-z-]+)"', (ROOT / f"blin/{program}.py").read_text())) | {"--help"}
        shown = set(re.findall(r"^\| `(?:-h`, `)?(--[a-z-]+)", (ROOT / f"site/pages/docs/{page}.md").read_text(), re.M))
        assert shown <= known and (page != "cli" or shown == known), (page, shown ^ known)


def test_films():
    """A film of the pages exists in both formats and stays light, and what a page plays of it is inside of it."""
    seconds = {name: float(s) for name, s in re.findall(r'"(\w+)": \(\d+, \d+, \d+, (\d+)\)', (ROOT / "scripts/video/studio/studio.py").read_text())}
    used = set()
    for page in SITE.rglob("*.html"):
        for part in re.split(r'(?=<div class="reel|<section)', page.read_text()):
            films = re.findall(r"/films/(\w+)\.mp4", part)
            used |= set(films)
            assert not films or all(float(t) <= seconds[films[-1]] for t in re.findall(r'data-to="?([\d.]+)', part)), page
            assert all((SITE / f"films/{picture}.webp").is_file() for picture in re.findall(r"/films/([\w-]+)\.webp", part)), page
    for name in ("turn", "rise"):  # what the first page shows as it scrolls: all its pictures are there, and light enough
        reel = (SITE / f"films/{name}.reel").read_bytes()
        n, *long = struct.unpack_from(f"<{seconds.pop(name) * 24 + 1:.0f}I", reel)
        assert n == len(long) and len(reel) == 4 + 4 * n + sum(long) < 5e6, (name, n, len(reel))
    wide = re.search(r"WIDE = ([\d.]+)", (SITE / "home.js").read_text())[1]
    assert re.findall(r"seen\(\w+, ([\d.]+),", (ROOT / "scripts/video/studio/scenes.js").read_text()) == [wide] * 2  # the drawn mark falls on the filmed one
    assert used == set(seconds), used ^ set(seconds)
    for name in used:
        av1, h264 = ((SITE / f"films/{name}{end}").stat().st_size for end in (".av1.mp4", ".mp4"))
        assert av1 < 3.5e6 and h264 < 4.5e6, (name, av1, h264)  # a page must not weigh


def test_giants_doc():
    lends = {"studio": 460, "mini": 115, "gpu": 88, "gaming": 29}  # site/public/giants.js
    p = giants()[FLASH]
    assert f"The other {sum(p['layer_mib'], p['embed_mib'] + p['head_mib']) * 1.048576e-3:.0f} GB go in the memory" in GIANTS and f"507 GB | {sum(p['reads_mib']) * 1.048576e-3:.0f} GB | {p['n_layer']} |" in GIANTS
    for k, m in M.items():
        assert f"[{m['name']}](" in GIANTS and re.search(rf"\| {m['size']:,} GB \| {m['read']:.0f} GB \| {m['layers']} \|", GIANTS), k
    for i, kind in enumerate(("studio", "mini", "gpu", "gaming")):
        row = [r for r in GIANTS.splitlines() if r.startswith("| ") and "GB/s |" in r][i]
        need = {k: M[k]["need"][kind] if in_line(giants()[f], lends[kind]) else "too small" for k, f in FILES.items()}
        if kind == "gaming":
            need["deepseek"] = f"{(M['deepseek']['layers'] - 3 + 1) // 2} and a larger one"  # its first three layers go together
        assert row.endswith("| " + " | ".join(str(n) for n in need.values()) + f" | {in_line(giants()[FLASH], lends[kind]) or 'too small'} |"), (need, row)
    rows = re.findall(r"^\| ([\d,]+) \| (.+?) \| ([\d,]+) \| ([\d,]+) \| ([\d.]+) (million|billion) \| ([\d.]+) \| ([\d.]+) \|$", GIANTS, re.M)
    assert len(rows) == 12
    for n, name, lines, people, tokens, unit, full, alone in rows:
        r = next(r for r in WORLD if r["model"] == ({m["name"]: FILES[k] for k, m in M.items()} | {"DeepSeek V4.1 Flash": FLASH})[name] and f"{r['devices']:,}" == n)
        assert (lines, people) == (f"{r['lines']:,}", rounded(r["users at once"])), (n, name, r)
        assert abs(r["tok_s"] * 86400 / {"million": 1e6, "billion": 1e9}[unit] / float(tokens) - 1) < 0.02, (n, name, r)
        assert (float(full), float(alone)) == (r["tok_s per user, all places taken"], r["tok_s of a user alone"]), (n, name, r)


if __name__ == "__main__":
    for test in (test_model, test_page, test_pages, test_simulation, test_game, test_steps, test_place, test_land, test_films, test_giants_doc):
        test()
        print("ok", test.__name__)
