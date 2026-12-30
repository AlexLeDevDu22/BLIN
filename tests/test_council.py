"""The council (blin/council.py): the same plan everywhere, whoever computes it; a minority that stops, lies or signs twice changes nothing; a machine
obeys two thirds of the stake and nobody else. With the real signatures of Bittensor. 20 seconds: uv run python tests/test_council.py"""
import copy
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from bittensor.sp_core import Keypair

import council as play
from blin import council
from blin.council import canon, decide, digest, drawn, median, obey, orders, seats, told
from blin.paydays import TURN
from blin.planner import Device
from blin.weights import MODELS

THREE = {"a": 400, "b": 300, "c": 300}
# the digest of one plan of 60 machines, computed on a Mac (ARM) and by GitHub's computers (x86) at every push: a plan that depends on the processor could not be voted
GOLDEN = "56f8ae5fc7e5dc3d83495c1fe7bbaf7dcdddef6863a941e3fb017161bcad46db"


def said(stakes, devices, pay=None, t=0.0, models=None):
    return {v: {"t": t, "height": 0, "machines": {d.id: told(d) for d in devices}, "models": models or {}, "pay": pay and pay[v]} for v in stakes}


def fails(why: str, *a):
    try:
        obey(*a)
    except PermissionError as e:
        assert why in str(e), (why, e)
    else:
        raise AssertionError(f"obeyed: {why}")


def same_everywhere():
    prof, some = play.prof(), play.crowd(60)
    first = decide(None, 1, said(THREE, some), THREE, digest("block"), prof)
    turned = {v: {"t": 0.0, "machines": dict(reversed(s["machines"].items())), "pay": None} for v, s in reversed(said(THREE, some).items())}
    assert canon(decide(None, 1, turned, dict(reversed(THREE.items())), digest("block"), play.prof())) == canon(first), "the order in which facts come changes the plan"
    assert decide(None, 1, said(THREE, some), THREE, digest("another block"), prof)["lines"] != first["lines"], "who chooses its measures could choose its line"
    if "--print" in sys.argv:
        return print(digest(first))
    other = subprocess.run([sys.executable, __file__, "--print"], env={"PYTHONHASHSEED": "7"}, capture_output=True, text=True).stdout.strip()
    assert other == digest(first) == GOLDEN, (other, digest(first))
    print(f"ok    60 machines, {len(first['lines'])} lines: the same plan to the last bit in another process, whatever order the facts come in")


def draws():
    n = [drawn(f"seed {i}", THREE)[0] for i in range(3000)]
    assert all(abs(n.count(v) / 3000 - s / 1000) < .03 for v, s in THREE.items()), "the chances are not those of the stake"
    assert median([(1.0, 400), (1.1, 300), (1000.0, 300)]) == 1.1 and median([(0.0, 300), (1.0, 400), (1.1, 300)]) == 1.0
    for slots, stakes in ((8, THREE), (2, THREE), (8, {f"v{i}": 10 + i for i in range(64)}), (9, {"big": 10**15, "tiny": 1})):
        got = seats(slots, stakes, "x")
        places = sorted(k for first, many in got.values() for k in range(first, first + many))
        assert places == [*range(slots)] and len(got) == min(slots, len(stakes)), (slots, got)
    print("ok    draws follow the stake, a third of liars does not move a measure, and each place of a line has one validator")


def faults():
    """Validators that stop, lie, or sign two plans: up to a third of them. Then more than that: nothing is decided, and the lines go on."""
    for kinds in ({}, {"v1": "silent"}, {"v1": "liar"}, {"v1": "two-faced"}, {"v1": "liar", "v2": "silent"}):
        w = play.World({f"v{i}": 100 for i in range(7)}, play.crowd(30), kinds)
        w.run(90, until=w.settled)
        assert w.settled(), kinds
        body = w.honest[0].last["body"]
        assert not [id for id in body["machines"] if id.startswith("ghost")] and len(body["machines"]) == 30, kinds
        assert w.at_work() > .9, (kinds, w.at_work())
    # at the start, one of them does not see all the machines yet: they count the same rounds all the same
    w = play.World({f"v{i}": 100 for i in range(4)}, play.crowd(30))
    w.blind = {"v0": {f"m{i:05}" for i in range(9)}, "v1": {"m00000"}}
    w.run(60, until=lambda: all(c.last for c in w.honest))
    assert all(c.last for c in w.honest), "they never vote in the same round"
    # the validator with the most stake stops in the middle: the others go on without it
    w = play.World({"big": 300, "b": 250, "c": 250, "d": 200}, play.crowd(30))
    w.run(60, until=w.settled)
    w.up.discard("big")
    was = w.honest[0].last
    del w.there[was["body"]["lines"][0]["parts"][0][0]]
    took = w.run(120, until=w.settled)
    assert w.settled() and w.honest[0].last["head"]["height"] > was["head"]["height"]
    print(f"ok    the largest validator stops, then a machine: the three others make the line again {took:.0f} s later")
    # a network cut in two halves: neither decides, and nothing that works stops
    w.up.discard("b")
    was = w.honest[0].last
    del w.there[was["body"]["lines"][0]["parts"][0][0]]
    w.run(60)
    assert all(c.last["head"] == was["head"] for c in w.honest) and w.at_work() > .8, "a minority decided"
    # b was away meanwhile: it learns what was decided, and they go on
    w.up |= {"big", "b"}
    w.run(120, until=w.settled)
    assert w.settled(), "those who come back do not catch up"
    print("ok    one third silent, lying or signing twice changes nothing; without two thirds nothing moves; who comes back catches up")
    # caught by one validator only: it does not use the machine any more, the others see for themselves; by more than a third: it is out
    w.caught = {"b": {"m00007"}}
    w.run(330)
    body = w.honest[0].last["body"]
    line = next(line for line in body["lines"] if any(p[0] == "m00007" for p in line["parts"]))
    assert "b" not in line["seats"] and len(line["seats"]) == 3, line
    w.caught = {"b": {"m00007"}, "c": {"m00007"}}
    w.run(60, until=w.settled)
    assert "m00007" not in w.honest[0].last["body"]["machines"]
    print("ok    a cheater is out once more than a third of the stake caught it, and one validator alone cannot ban anybody")


def orders_are_checked():
    """What a machine accepts, with real keys."""
    keys = {n: Keypair.create_from_uri(f"//{n}", crypto_type=1) for n in "abc"}
    stakes = {k.ss58_address: s for k, s in zip(keys.values(), (400, 300, 300))}
    pay = {k.ss58_address: None for k in keys.values()}
    body = decide(None, 1, said(stakes, some := play.crowd(30), pay), stakes, digest("block"), play.prof())
    head = council.head_of("733", 1, None, digest("block"), body)
    sign = lambda names, view=0, h=head: {keys[n].ss58_address: keys[n].sign(canon(council.ballot("733", 1, view, digest(h)))).hex() for n in names}
    check = play_check
    done = {"head": head, "view": 0, "votes": sign("ab"), "body": body}
    mine = orders("733", done)
    assert set(mine) == {d.id for d in some}
    for id, order in mine.items():
        no, what = obey("733", json.loads(json.dumps(order)), id, (0, -1), stakes, check)
        assert no == (1, 0) and any(p[0] == id for p in what.get("parts", [[what.get("idle")]]))
    id, other = body["lines"][0]["parts"][0][0], body["lines"][1]["parts"][0][0]
    good, changed = mine[id], lambda f: (f(o := copy.deepcopy(mine[id])), o)[1]
    fails("two thirds", "733", {**good, "votes": sign("a")}, id, (0, -1), stakes, check)  # the largest alone
    fails("two thirds", "733", {**good, "votes": {**sign("a"), keys["b"].ss58_address: sign("a")[keys["a"].ss58_address]}}, id, (0, -1), stakes, check)
    fails("two thirds", "733", {**good, "votes": sign("ab", view=1)}, id, (0, -1), stakes, check)
    fails("not in the decision", "733", changed(lambda o: o["leaf"]["parts"][0].__setitem__(2, 99)), id, (0, -1), stakes, check)
    fails("not in the decision", "733", changed(lambda o: o["leaf"].__setitem__("seats", {})), id, (0, -1), stakes, check)
    fails("another machine", "733", mine[other], id, (0, -1), stakes, check)
    fails("old order", "733", good, id, (2, 0), stakes, check)
    fails("old order", "734", good, id, (0, -1), stakes, check)  # of another subnet
    fails("not an order", "733", {}, id, (0, -1), stakes, check)
    assert len(canon(good)) < 4096
    print(f"ok    a machine obeys an order of {len(canon(good)) / 1024:.1f} KB that two thirds of the stake signed; alone, changed, old, or for another: refused")


def play_check(who: str, data: bytes, sig: str) -> bool:
    try:
        return Keypair(ss58_address=who, crypto_type=1).verify(data, bytes.fromhex(sig))
    except ValueError:
        return False


def the_pay():
    """What each machine is owed is the median of what the validators of its line counted; the payday of an epoch needs the secrets of two thirds."""
    names, epoch, some = ["a", "b", "c", "d"], 5 * TURN, play.crowd(8)
    stakes, x, y = dict.fromkeys(names, 250), some[0].id, some[1].id
    pay = {v: {"epoch": epoch, "work": {}, "mark": {str(epoch): f"mark {v}"}, "has": {str(epoch): names}, "paid": {}} for v in names}
    turn = lambda last, height, pay, seed: decide(last, height, said(stakes, some, pay), stakes, digest(seed), play.prof())
    body = turn(None, 1, pay, "s")
    assert body["pay"]["keys"] == {str(epoch): {v: f"mark {v}" for v in names}} and body["pay"]["due"] == {}
    then = {v: {**p, "epoch": epoch + 1, "paid": {str(epoch): [3]}} for v, p in pay.items()}
    after = turn(body, 2, then, "t")
    assert after["pay"]["wheel"] == body["pay"]["wheel"] and after["pay"]["paid"] == {str(epoch): [3]}, after["pay"]
    assert after["lines"] == body["lines"], "nothing changed, and machines move"
    end = {v: {**p, "epoch": epoch + TURN, "work": {x: 1000 + i, y: 500 - i}} for i, (v, p) in enumerate(pay.items())}
    end["d"]["work"] = {x: 0, y: 10**9, "friend": 10**9}  # it starves one, favours another, and makes up a third
    paid = turn(after, 3, end, "u")["pay"]
    assert paid["due"] == {x: 1000, y: 499} and paid["wheel"] != body["pay"]["wheel"] and paid["paid"] == {}, paid
    for v in names[:2]:  # two of them did not get the secret of d in time: it is left out, once and for all
        pay[v] = {**pay[v], "has": {str(epoch): ["a", "b", "c"]}}
    assert set(turn(None, 1, pay, "s")["pay"]["keys"][str(epoch)]) == {"a", "b", "c"}
    print("ok    one validator in four that lies about the work changes the pay of nobody")


def the_models():
    """The models wake up as the machines arrive, up to the largest open one; and nobody wakes one up with words."""
    menu = [["qwen3.5-0.8b", 1000, 200], *([n, *m["mib"]] for n, m in MODELS.items() if "mib" in m)]
    machines = [Device(f"k{i % 200:03}/{i}", 24000 if i % 3 else 80000, 1.0) for i in range(200)]
    here, there, last, t, woke = [], {}, {"lines": []}, 0.0, []
    for n in range(5, 201, 5):
        t += 60
        here += machines[n - 5:n]
        for _ in range(3):  # those that are sent away arrive at the other model, which has its line
            now = {n: {"mib": sum(d.mem_mib for d in some), "lines": 1, "busy": 0.0} for n, some in there.items()}
            awake, slept, go = council.share_out(last, here, said(THREE, here, t=t, models=now), THREE, t, menu)
            last = {"lines": [], "awake": awake, "slept": slept, "go": {}}
            for d in [d for d in here if d.id in go]:
                there.setdefault(go[d.id][0], []).append(d)
                here.remove(d)
        woke += [n for n in there if n not in woke]
    assert {*woke} == {n for n, *_ in menu[1:]} and woke.index("kimi-k3.1-pro") > 3, woke
    assert all(sum(d.mem_mib for d in some) >= next(need for m, need, _ in menu if m == n) for n, some in there.items())
    assert all(d.mem_mib >= next(least for m, _, least in menu if m == n) for n, some in there.items() for d in some)
    print(f"ok    {len(machines)} machines arrive, 5 at a time: {len(woke)} models wake up one after the other: {', '.join(woke)}")

    ours = [Device(f"h{i}/0", 8000, 1.0) for i in range(3)]
    wakes = lambda some, last={"lines": []}, **k: council.share_out(last, some, said(THREE, some, **k), THREE, k.get("t", 0.0), menu)[0]
    assert not wakes([*ours, Device("liar/0", 9e6, 1.0), Device("liar/1", 9e6, 1.0)]), "one miner woke up a giant"
    some = [Device(f"b{i}/0", 80000, 1.0) for i in range(6)]
    assert "deepseek-v4.1-flash" in wakes(some) and "gpt-oss-120b" in wakes(some, models={"gpt-oss-120b": {"asked": 5}})
    said_ = said(THREE, some)
    said_["a"]["models"] = {"gpt-oss-120b": {"asked": 10**6}}  # one validator alone says that people want it
    assert "deepseek-v4.1-flash" in council.share_out({"lines": []}, some, said_, THREE, 0.0, menu)[0]
    # nobody can hold it any more: it goes back to sleep, and rests
    last = {"lines": [], "awake": {"glm-5.3": 0.0}}
    awake, slept, _ = council.share_out(last, ours, said(THREE, ours, t=2000.0), THREE, 2000.0, menu)
    assert not awake and slept == {"glm-5.3": 2000.0}
    home = decide({"lines": [], "machines": [], "rest": {ours[0].id: 0.0}}, 1, said(THREE, ours[:1], t=700.0), THREE, digest("block"), play.prof(), menu=None)
    assert home["go"] == {ours[0].id: ["", 700.0]} and council.leaves("733/x", home)[-1]["go"] == ""
    print("ok    what users ask for wakes up first; the word of one validator, or the memory that one miner claims, wakes up nothing")

    m = {"t": 1.0, "height": 0, "machines": {"a/1": told(ours[0]), "b/1": None}, "models": {"x": {"mib": 1, "lines": 1, "busy": 0.5}}, "pay": None}
    assert council.sound(m)
    for bad in ({"t": float("nan")}, {"machines": {"a/1": {"is": [1]}}}, {"machines": []}, {"models": {"x": 3}}, {"pay": {"epoch": "1"}},
                {"machines": {"a/1": {**told(ours[0]), "at": ["x"]}}}, {"machines": {"a" * 300: None}}):
        assert not council.sound({**m, **bad}), bad
    print("ok    a statement that makes no sense is not read: it stops nobody")


if __name__ == "__main__":
    same_everywhere()
    if "--print" not in sys.argv:
        draws()
        orders_are_checked()
        the_pay()
        the_models()
        faults()
