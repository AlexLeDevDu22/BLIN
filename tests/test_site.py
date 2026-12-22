"""The website says what was measured, and its estimates agree with the measures.

    uv run python tests/test_site.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / "site/public/index.html").read_text()
NETS = json.loads((ROOT / "site/public/networks.json").read_text())


def test_measured_steps():
    steps = [json.loads(p.read_text())["summary"] for p in sorted((ROOT / "docs/perf").glob("0?-*.json"))]
    shown = [(float(a), float(b)) for a, b in re.findall(r'<td style="--v:([\d.]+)">\1</td><td style="--v:([\d.]+)">\2</td>', PAGE)]
    assert shown == [(round(s["tok_s_one"], 1), round(s["tok_s_full"])) for s in steps]
    last = steps[-1]
    for text in (f"{last['ttft_long_ms'] / 1000:.2f} s", f"{last['ttft_chat_ms'] / 1000:.2f} s", f"{steps[0]['ttft_long_ms'] / 1000:.2f} s", f"{steps[0]['ttft_chat_ms'] / 1000:.2f} s"):
        assert text in PAGE, text
    # the simulator, on the network that was measured
    now, before, planner = NETS["bench"]["now"], NETS["bench"]["before"], steps[1]
    assert abs(now[0]["each"] / last["tok_s_one"] - 1) < 0.05 and 0 < now[-1]["all"] / last["tok_s_full"] - 1 < 0.12
    assert abs(before[0]["each"] / planner["tok_s_one"] - 1) < 0.05 and abs(before[-1]["all"] / planner["tok_s_full"] - 1) < 0.05


def test_networks():
    assert set(NETS) == set(re.findall(r'data-net="(\w+)"', PAGE))
    for name, net in NETS.items():
        assert sum(net["kinds"].values()) == net["devices"], name
        for line in net["lines"]:  # every line holds the 24 layers, once
            assert [a for _, a, _ in line] + [24] == [0] + [b for _, _, b in line], name
        for now, before in zip(net["now"], net["before"], strict=True):
            assert now["each"] > before["each"] and now["all"] > before["all"], name


def test_world():
    world = json.loads((ROOT / "docs/perf/world.json").read_text())[-1]
    assert f"<b>{world['relays']:,}</b>" in PAGE
    assert f"<b>{world['users at once'] / 1e6:.1f} million</b>" in PAGE and f"<b>{world['tok_s'] / 1e6:.0f} million</b>" in PAGE


if __name__ == "__main__":
    for test in (test_measured_steps, test_networks, test_world):
        test()
        print("ok", test.__name__)
