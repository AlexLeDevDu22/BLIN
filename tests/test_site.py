"""The website and docs/GIANTS.md say what the cost model gives, and quote measures that exist.

    uv run python tests/test_site.py      # needs Node
"""
import itertools
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.giants import giants  # noqa: E402

SITE = ROOT / "site/public"
PAGE = (SITE / "index.html").read_text().replace("&nbsp;", " ")
GIANTS = (ROOT / "docs/GIANTS.md").read_text()
MEASURES = (ROOT / "docs/MEASURES.md").read_text()
WORLD = json.loads((ROOT / "docs/perf/world.json").read_text())
M = json.loads(subprocess.run(["node", "--input-type=module", "-e", f"""
import {{LAND}} from "{ROOT}/site/public/land.js";
import {{HOP, MODELS, MACHINES, fits, network, read, share, size}} from "{ROOT}/site/public/giants.js";
const out = {{}};
for (const [k, m] of Object.entries(MODELS)) {{
  const need = Object.fromEntries(Object.keys(MACHINES).map((x) => [x, Math.ceil(m.layers / fits(m, x))]));
  out[k] = {{...m, size: size(m), read: read(m), need, alone: Object.keys(MACHINES).map((x) => share(m, [x])),
    just: Object.entries(need).map(([x, n]) => [share(m, Array(n).fill(x)), share(m, Array(n - 1).fill(x))]),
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
    command = re.search(r'id="command"[^>]*>([^<]+)<', PAGE)[1]
    assert command in (ROOT / "README.md").read_text() and command in (ROOT / "scripts/install.sh").read_text()
    assert "caught 25 s later" in MEASURES and "<dt>to catch a cheater</dt><dd>25 s</dd>" in PAGE
    assert "254 of the 300 most downloaded" in (ROOT / "docs/MODELS.md").read_text() and "models can be cut</dt><dd>254</dd>" in PAGE
    assert "| Audits | 24,158 |" in MEASURES and "69 hours without a stop</dt><dd>24,158</dd>" in PAGE
    game = (SITE / "break.js").read_text()
    assert "Banned, and paid nothing. On our testnet: 25 seconds." in game and "The answer goes on. On our testnet: 12 seconds." in game
    for name in re.findall(r'(?:from |href=)"(?:\./)?([a-z]+\.js)"', PAGE + (SITE / "site.js").read_text()):
        assert (SITE / name).exists() and f'href="{name}"' in PAGE, f"{name} is not loaded with the page"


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


def test_giants_doc():
    lends = {"studio": 460, "mini": 115, "gpu": 88, "gaming": 29}  # site/public/giants.js
    p = giants()[FLASH]
    assert f"The other {sum(p['layer_mib'], p['embed_mib'] + p['head_mib']) * 1.048576e-3:.0f} GB go in the memory" in GIANTS and f"507 GB | {sum(p['reads_mib']) * 1.048576e-3:.0f} GB | {p['n_layer']} |" in GIANTS
    for k, m in M.items():
        assert f"[{m['name']}](" in GIANTS and re.search(rf"\| {m['size']:,} GB \| {m['read']:.0f} GB \| {m['layers']} \|", GIANTS), k
    for i, kind in enumerate(("studio", "mini", "gpu", "gaming")):
        row = [r for r in GIANTS.splitlines() if r.startswith("| ") and "GB/s |" in r][i]
        assert row.endswith("| " + " | ".join(str(m["need"][kind]) for m in M.values()) + f" | {in_line(giants()[FLASH], lends[kind]) or 'too small'} |"), row
    rows = re.findall(r"^\| ([\d,]+) \| (.+?) \| ([\d,]+) \| ([\d,]+) \| ([\d.]+) (million|billion) \| ([\d.]+) \| ([\d.]+) \|$", GIANTS, re.M)
    assert len(rows) == 12
    for n, name, lines, people, tokens, unit, full, alone in rows:
        r = next(r for r in WORLD if r["model"] == ({m["name"]: FILES[k] for k, m in M.items()} | {"DeepSeek V4.1 Flash": FLASH})[name] and f"{r['devices']:,}" == n)
        assert (lines, people) == (f"{r['lines']:,}", rounded(r["users at once"])), (n, name, r)
        assert abs(r["tok_s"] * 86400 / {"million": 1e6, "billion": 1e9}[unit] / float(tokens) - 1) < 0.02, (n, name, r)
        assert (float(full), float(alone)) == (r["tok_s per user, all places taken"], r["tok_s of a user alone"]), (n, name, r)


if __name__ == "__main__":
    for test in (test_model, test_page, test_game, test_steps, test_place, test_land, test_giants_doc):
        test()
        print("ok", test.__name__)
