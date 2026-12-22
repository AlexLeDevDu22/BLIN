"""The website and docs/GIANTS.md say what the cost model gives, and quote measures that exist.

    uv run python tests/test_site.py      # needs Node
"""
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site/public"
PAGE = (SITE / "index.html").read_text().replace("&nbsp;", " ")
GIANTS = (ROOT / "docs/GIANTS.md").read_text()
MEASURES = (ROOT / "docs/MEASURES.md").read_text()
M = json.loads(subprocess.run(["node", "--input-type=module", "-e", f"""
import {{LAND}} from "{ROOT}/site/public/land.js";
import {{MODELS, MACHINES, PASS, fits, line, network, read, share, size, wait}} from "{ROOT}/site/public/giants.js";
const out = {{}};
for (const [k, m] of Object.entries(MODELS)) {{
  const need = Object.fromEntries(Object.keys(MACHINES).map((x) => [x, Math.ceil(m.layers / fits(m, x))]));
  out[k] = {{...m, size: size(m), need, one: read(m, 1), five: read(m, PASS), alone: Object.keys(MACHINES).map((x) => share(m, [x])),
    just: Object.entries(need).map(([x, n]) => [share(m, Array(n).fill(x)), share(m, Array(n - 1).fill(x))]),
    line: line(m, Array(need.studio).fill("studio"), wait(1e4)), net: [1e2, 1e3, 1e4, 1e5].map((n) => network(m, n))}};
}}
out.land = LAND; out.hop = wait(1e4); out.fits = Object.fromEntries(Object.keys(MACHINES).map((x) => [x, fits(MODELS.kimi, x)]));
console.log(JSON.stringify(out));"""], capture_output=True, text=True, check=True).stdout)
HOP, FITS, LAND = M.pop("hop"), M.pop("fits"), M.pop("land")


def test_model():
    for m in M.values():
        assert m["alone"] == [None] * 4, "a giant fits in one machine"
        for enough, fewer in m["just"]:  # as many machines as said hold every layer, and one less does not
            assert sum(enough) == m["layers"] and fewer is None
        for few, many in zip(m["net"], m["net"][1:]):  # a larger network never gives less, to anybody
            assert all(many[k] > few[k] for k in ("lines", "people", "all", "each"))
    assert M["kimi"]["one"] < M["kimi"]["five"] < 5 * M["kimi"]["one"]


def rounded(v, digits=3):
    return f"{float(f'{v:.{digits}g}'):,.0f}"


def test_page():
    kimi, net = M["kimi"], M["kimi"]["net"][2]
    assert f"needs <b>{kimi['size']:,} GB</b>" in PAGE and "2.78 trillion" in PAGE and kimi["params"] == 2780e9
    assert f"{round(kimi['params'] / 31557600, -3):,.0f} years" in PAGE  # to count them, one each second
    assert f"{FITS['gpu']} layers out of {kimi['layers']}" in PAGE and f"if (id.z < {FITS['gpu']}.)" in (SITE / "world.js").read_text()  # what one graphics card holds
    for key, value in {"tokens": f"{net['all'] * 86400 / 1e9:.1f} billion", "people": rounded(net["people"]), "copies": f"{net['lines']:,}"}.items():
        assert f'id="{key}">{value}<' in PAGE, (key, value)
    for said in (f"{kimi['width']:,} numbers", f"{kimi['chosen'][0]} experts out of {kimi['chosen'][1]}", f"{kimi['one']:.0f} GB read",
                 f"{FITS['gaming']} layer out of {kimi['layers']}", f"{kimi['width'] * 1.0625 / 1000:.1f} KB", f"about {HOP:.0f} ms", "4 guesses"):  # what a word meets
        assert said in PAGE, said
    for kind, n in FITS.items():
        assert re.search(rf'data-add="{kind}"><b>[^<]+</b><span>\+{n} layers?<', PAGE), (kind, n)
    command = re.search(r'id="command"[^>]*>([^<]+)<', PAGE)[1]
    assert command in (ROOT / "README.md").read_text() and command in (ROOT / "scripts/install.sh").read_text()
    assert "caught 25 s later" in MEASURES and "<dt>to catch a cheater</dt><dd>25 s</dd>" in PAGE
    assert "gets layers again | 12 s" in MEASURES and "<dt>to replace a lost machine</dt><dd>12 s</dd>" in PAGE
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
out.score = ["lost", "liars"].map((k) => made[k].textContent); out.wrong = said.filter((s) => s.className).length;
out.right = said.filter((s) => !s.className).every((s, i) => s.textContent === TEXT[i % TEXT.length] + " ");
console.log(JSON.stringify(out));"""], capture_output=True, text=True, check=True).stdout)
    assert out.pop("wrong") > 3
    assert out == {"slashed": [2, 3, 4], "waited": True, "back": [], "went": True, "liar": "-1,5", "after": [], "score": ["3", "1"], "right": True}, out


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


def test_giants_doc():
    for k, m in M.items():
        assert f"[{m['name']}](" in GIANTS and f"{m['size']:,} GB | {m['layers']} |" in GIANTS, k
    for i, kind in enumerate(("studio", "mini", "gpu", "gaming")):
        row = [r for r in GIANTS.splitlines() if r.startswith("| ") and "GB/s |" in r][i]
        assert row.endswith("| " + " | ".join(str(m["need"][kind]) for m in M.values()) + " |"), row
    rows = re.findall(r"^\| ([\d,]+) \| (.+?) \| ([\d,]+) \| ([\d,]+) \| ([\d.]+) (million|billion) \|$", GIANTS, re.M)
    assert len(rows) == 5
    for n, name, lines, people, tokens, unit in rows:
        net = next(m for m in M.values() if m["name"] == name)["net"][len(n.replace(",", "")) - 3]
        day = net["all"] * 86400 / {"million": 1e6, "billion": 1e9}[unit]
        assert (lines, people) == (f"{net['lines']:,}", rounded(net["people"])) and abs(day / float(tokens) - 1) < 0.02, (n, name, net)
    speeds = [round(m["net"][2]["each"]) for m in (M["kimi"], M["deepseek"])] + [round(m["line"]["each"]) for m in (M["kimi"], M["deepseek"])]
    assert speeds == [4, 9, 6, 13] and (round(M["kimi"]["five"]), round(M["kimi"]["one"])) == (240, 141), speeds


if __name__ == "__main__":
    for test in (test_model, test_page, test_game, test_place, test_land, test_giants_doc):
        test()
        print("ok", test.__name__)
