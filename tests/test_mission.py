"""A mission (mission/): orders are only taken from those who know the code, the models chosen fit, and only our own folder can be deleted.
The whole of it, from the USB key to the last file deleted, is tried by mission/rehearse.sh.

    PYTHONPATH=. python tests/test_mission.py
"""

import argparse
import asyncio
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from blin.planner import plan
from mission import ladder, pilot, screen, wire


def refused(*said) -> bool:
    try:
        wire.heard(*said)
    except PermissionError:
        return True
    return False


# messages
data = json.dumps({"id": "a", "t": time.time()}).encode()
good = wire.sign("code", "ask", data)
assert wire.heard("code", data, good)["id"] == "a"
old = json.dumps({"id": "a", "t": time.time() - 2 * wire.LATE_S}).encode()
assert refused("other", data, good) and refused("code", data + b" ", good) and refused("code", old, wire.sign("code", "ask", old))
door = wire.ticket("code", "a")
assert wire.heard("code", door["X-Data"].encode(), door["X-Blin"])["id"] == "a" and refused("other", door["X-Data"].encode(), door["X-Blin"])
print("ok    only signed, recent messages are heard, and open the door of the pilot")

# models
crowd = lambda n, gb: [{"id": str(i), "mib": gb * 1024} for i in range(n)]
sizes = [m["params_b"] for m in ladder.ladder()]
assert sizes == sorted(sizes)
last = 0
for n in (3, 6, 12, 20):
    chosen = ladder.choose(crowd(n, 13), gb_s=1.0, hours=9)
    top = chosen[-1]
    assert chosen[0]["name"] == ladder.ladder()[0]["name"] and top["params_b"] >= last, (n, chosen)
    assert top["gb"] * top["lines"] < n * 13 * 1.074, (n, top)
    last = top["params_b"]
    print(f"ok    {n} machines of 13 GB: " + ", ".join(f"{s['name']} {s['quant']} x{s['lines']}" for s in chosen))
assert len(ladder.choose(crowd(20, 28), gb_s=0.01, hours=0.1)) == 2  # no time: the largest only
few = crowd(4, 13)
nxt, more = ladder.missing(few)
assert not ladder.best(nxt, few) and ladder.lines(nxt["files"][-1], few + [{"id": f"x{i}", "mib": 13 * 1024} for i in range(more)])
print(f"ok    4 machines of 13 GB: with {more} more, {nxt['name']}")
f = next(f for m in ladder.ladder() if m["name"] == "Qwen3.5 122B" for f in m["files"] if f["quant"] == "Q3_K_M")
made = [(ladder.lines(f, crowd(n, 13)), len(plan([ladder.device(m) for m in crowd(n, 13)], f["prof"], ladder.SLOTS)[0])) for n in (3, 5, 6, 12)]
assert all(quick <= real and bool(quick) == bool(real) for quick, real in made), made
print(f"ok    what we say fits, the planner of the network finds too: {made}")

# what the screens say that these computers can run is what the choice finds, however many they are
for n, gb, disk in ((3, 7, 500), (7, 10, 60), (13, 10, 500), (19, 10, 60), (19, 10, 500), (30, 28, 500)):
    can = ladder.menu(crowd(n, gb), 1.0, 1.0, disk)
    assert [m["name"] for m in can] == [m["name"] for m in ladder.ladder()]
    chosen = ladder.choose(crowd(n, gb), 1.0, 99, disk=disk, alone_gb_s=1.0)[-1]
    assert [m for m in can if not m["why"]][-1]["name"] == chosen["name"], (n, gb, disk)  # maybe in a smaller file, to hold it twice
print("ok    the AIs shown as possible are those that the pilot can choose")

# the screen of a computer: whatever happens, exactly the rows and columns of its terminal
for w, h in ((40, 10), (80, 24), (120, 40), (237, 63)):
    for name, v in screen.moments().items():
        rows = screen.face(v, w, h, 1.3)
        assert len(rows) == h and all(r.cell_len == w for r in rows), (name, w, h)
lights = lambda rate: screen.strip([["a", 0, 24, True]], 24, 100, "", 0.7, rate, 1)[0].plain.count("●")
assert lights(0) == 0 and lights(3) == 6 < lights(8) <= lights(500) == 25
print("ok    the screen fits every terminal, and its lights follow the words per second")

# the validator has the whole model on its disk
top = ladder.choose(crowd(20, 13), 1.0, 9)[-1]
assert ladder.choose(crowd(20, 13), 1.0, 9, disk=top["gb"] - 1)[-1]["gb"] < top["gb"]
assert abs(ladder.choose(crowd(20, 13), 1.0, 9, alone_gb_s=0.1)[-1]["minutes"] - top["minutes"] - top["gb"] / 6) <= 1  # the validator downloads it whole, before the others
with tempfile.TemporaryDirectory() as d:
    pilot.HOME = Path(d)
    p = pilot.Pilot(argparse.Namespace(local=True, chief_at=None, port=8790, plain=False, small=True))
    for i in range(20):  # the one with the least memory has a small disk, and only two have a large one
        p.machines[str(i)] = m = pilot.Machine(i)
        m.t, m.d = time.time(), {"id": str(i), "facts": {"host": f"pc{i}", "ip": "x"}, "free_mib": (13 + i / 10) * 1024 / pilot.SHARE, "disk_mib": (400 if i in (5, 9) else 60) * 1024,
                                 "reach": {str(j): 1.0 for j in range(20)}}
    async def all_reach(): return list(p.machines.values())
    async def reaches(m): return True
    p.knocks, p.reaches = all_reach, reaches
    asyncio.run(p.pick())
assert p.chief.name == "pc5" and p.disk > 300, (p.chief.name, p.disk)
print("ok    the validator goes on the computer whose disk holds the largest model")

# the folder that is deleted
r = subprocess.run([sys.executable, "-m", "mission.agent", "--code", "x", "--home", "/tmp"], capture_output=True, text=True)
assert r.returncode and "must start with" in r.stderr, r
print("ok    a folder that is not ours cannot be given to delete")
