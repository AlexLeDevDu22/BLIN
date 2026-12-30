"""The council: no validator runs the network. All of them do, with the same algorithm, and two thirds of the stake decide.

    1. see      each validator measures the machines by itself, and signs what it saw
    2. compute  the same function, on the same signed facts, gives everyone the same plan: which machine holds which layers, on
                which line, and which places of that line each validator uses (decide)
    3. vote     each one signs the digest of the plan that it has computed itself. Two thirds of the stake make it the plan
    4. obey     a machine moves only for an order that carries these signatures, and checks them itself against the stake on chain (obey)

Nobody has a role of their own. One validator, drawn for each decision, says which facts to start from: it cannot change them, since
they are signed by their authors, nor leave out more than a third. If it is silent or lies, the next one is drawn a few seconds later.

What a minority can do, below one third of the stake: nothing to the plan. Each measure is the median, by stake, of what the validators
saw; a machine is on the network if most of them see it, and out if more than a third caught it cheating; the chances of the draws come from
the hash of a block. If a third is away, the lines go on as they were last decided: no validator is needed to keep the network working.

Two decisions of the same height can only exist if a round ended late: the one of the later round wins everywhere (as the longest chain does).

This file has no network and no clock: messages come in (hear), messages go out. blin/validator.py carries them, and
scripts/council.py plays thousands of machines and up to 64 validators with it.
"""

import hashlib
import json
import math
from collections.abc import Callable

from blin.planner import CTX_PER_SEQ, SEARCH_MAX, SLOTS, Device, held, keep, line_slots, plan, value

PERIOD_S = 300  # the plan is looked at again this often, and at once when a machine comes or goes
ROUND_S, EACH_S = 10, 0.02  # time given to the validator that was drawn before the next one, and more for each machine: a large plan takes longer to compute
GAP_S = 3  # between two decisions, at least
WAKE_S = 1800  # a model that woke up and has no line for so long goes back to sleep
SLEEP_S = 3600  # and stays asleep for so long
REST_S = 600  # a machine that has had no work for so long in the network of a model goes back to the main one
UNFAIR_S = 20  # a validator that could have a place on a line and has none, or the reverse, waits so long: a connection may only blink
STALE_S = 900  # what a validator said is forgotten after that
MOVE_GAIN, WORK_GAIN = 1.25, 1.02  # what a new plan must bring to move machines that work, and if it gives work to one that had none
CLOSE = 0.02  # by how much the share of a validator in the stake may differ between two readings of the chain
FIELDS = "mem_mib", "unit_ms", "rtt_ms", "lone", "head", "read", "kb_ms", "mib_ms", "disk_mib"  # of a Device, as a statement gives them


# ---- the same bytes for everybody ---------------------------------------------------------------------------------------------------

def canon(x) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(x) -> str:
    return hashlib.sha256(canon(x)).hexdigest()


def short(x: float) -> float:
    """Four figures are more than a measure is worth, and hide what the last bits of a computation owe to a processor."""
    return float(f"{min(x, 1e12):.4g}")


def enough(some: int, whole: int) -> bool:
    """Two thirds. Two such majorities share a third of the stake at least: both can be right only if a third of it lies."""
    return 3 * some >= 2 * whole > 0


def drawn(seed: str, stakes: dict[str, int]) -> list[str]:
    """The validators in an order drawn from the seed, each with the chances of its stake. Whole numbers only: the same on every computer."""
    left, out = sorted((who, s) for who, s in stakes.items() if s > 0), []
    while left:
        r, i = int(digest([seed, len(out)]), 16) % sum(s for _, s in left), 0
        while r >= left[i][1]:
            r, i = r - left[i][1], i + 1
        out.append(left.pop(i)[0])
    return out


def median(some: list[tuple[float, int]]) -> float:
    """By stake: those who lie, with less than half of it, cannot take it out of what the others say."""
    some, whole, at = sorted(some), sum(s for _, s in some), 0
    for x, s in some:
        at += s
        if 2 * at >= whole:
            return x
    raise ValueError("nobody said anything")


def branch(a: str, b: str) -> str:
    return digest(["branch", a, b])


def tree(leaves: list[str]) -> list[list[str]]:
    """Digests of digests, up to a single one: who has it can check any leaf with a few of the others."""
    rows = [leaves or [digest(None)]]
    while len(rows[-1]) > 1:
        r = rows[-1]
        rows.append([branch(r[i], r[i + 1]) if i + 1 < len(r) else r[i] for i in range(0, len(r), 2)])
    return rows


def way_up(rows: list[list[str]], i: int) -> list:
    """What it takes to check the leaf number i: [whether it comes first, digest]."""
    out = []
    for r in rows[:-1]:
        if (j := i ^ 1) < len(r):
            out.append([j < i, r[j]])
        i //= 2
    return out


def climb(leaf: str, way: list) -> str:
    for first, other in way:
        leaf = branch(other, leaf) if first else branch(leaf, other)
    return leaf


# ---- the decision: a function, with nothing random and nobody to trust ----------------------------------------------------------------

def told(d: Device) -> dict:
    """What a validator measured of a machine, for its statement."""
    return {"is": [short(getattr(d, k)) for k in FIELDS], "port": d.port, "at": [short(x) for x in d.at]}


def roster(said: dict[str, dict], stakes: dict[str, int], seed: str) -> list[Device]:
    """The machines of the network, as most of the stake sees them. said: what each validator saw, None for a machine that it caught."""
    every, whole, heard = {}, sum(stakes.values()), sum(stakes[by] for by in said)
    for by in sorted(said):
        for id, m in said[by]["machines"].items():
            every.setdefault(id, []).append((stakes[by], m))
    # where each machine is on the network only makes sense from one place: that of a validator drawn each time
    map_of = said[drawn(seed + "map", {by: stakes[by] for by in said})[0]]["machines"] if said else {}
    out = []
    for id in sorted(every):
        there = [(s, m) for s, m in every[id] if m]
        if 2 * sum(s for s, _ in there) <= heard or 3 * sum(s for s, m in every[id] if not m) > whole:
            continue
        is_ = dict(zip(FIELDS, (median([(m["is"][i], s) for s, m in there]) for i in range(len(FIELDS)))))
        port = 2 * sum(s for s, m in there if m["port"]) > sum(s for s, _ in there)
        out.append(Device(id, **is_, port=port, at=tuple((map_of.get(id) or {}).get("at") or ())))
    return out


def lines(now: list, devices: list[Device], prof: dict, slots: int, height: int, seed: str) -> tuple[list, list[Device]]:
    """The lines, and the machines without work: those at work do not move unless it pays a lot. now: [[machine, l0, l1], ...] of each line."""
    by, chance = {d.id: d for d in devices}, int(seed[:12], 16)
    now = [c for c in ([(by.get(id), a, b) for id, a, b in line] for line in now) if any(d for d, _, _ in c)]
    best = plan(devices, prof, slots, now, height, chance)
    if now and len(devices) <= SEARCH_MAX:  # a large network weighs each move as it plans (blin/planner.py, windows)
        same, rest = keep(devices, prof, slots, now)
        more, rest = plan(rest, prof, slots, seed=chance) if rest else ([], [])
        calm, has = (same + more, rest), held(now)
        gain = WORK_GAIN if len(best[1]) < len(rest) else MOVE_GAIN
        if value(best, prof, slots, has) < gain * value(calm, prof, slots, has):
            best = calm
    return best


def seats(slots: int, stakes: dict[str, int], seed: str) -> dict[str, list[int]]:
    """Which places of a line each validator uses, {validator: [first, how many]}: one for each, then by stake. With more validators
    than places, those of a line are drawn, and other ones on the next line."""
    here = drawn(seed, stakes)[:slots]
    left, whole = slots - len(here), sum(stakes[v] for v in here)
    many = {v: 1 + left * stakes[v] // whole for v in here}
    for v in here[:slots - sum(many.values())]:
        many[v] += 1
    out, at = {}, 0
    for v in here:
        out[v] = [at, many[v]]
        at += many[v]
    return out


def shared(line: dict, who) -> bool:
    """Whether a line is shared between all those that can use it, or as many as it has places."""
    return set(line["seats"]) <= set(who) and len(line["seats"]) == min(len(who), line["slots"])


def share_out(last: dict, devices: list[Device], said: dict[str, dict], stakes: dict[str, int], t: float, menu: list) -> tuple[dict, dict, dict]:
    """Which models are awake, {name: when it last worked}, which ones have just gone back to sleep, {name: when}, and which machines go to
    another model, {id: [name, since when]}. menu: [name, MiB of a line, MiB that a machine must have] of each, the first one being ours: it
    never sleeps. Another one wakes up as soon as the machines that ours can do without are enough to hold it: first what users ask for, then
    the largest. A miner counts for a third of that at most: one that boasts about its memory wakes up nothing."""
    from blin.relays import BUSIER, ROOM, place
    by, (first, need, _) = {d.id: d for d in devices}, menu[0]
    of = lambda name, what: median([((s["models"].get(name) or {}).get(what, 0), stakes[who]) for who, s in said.items()])
    nets = {n: {"need_mib": whole, "least_mib": least, **{k: of(n, k) for k in ("mib", "lines", "busy")}} for n, whole, least in menu}
    awake = {n: t if nets[n]["lines"] else at for n, at in last.get("awake", {}).items() if n in nets and (nets[n]["lines"] or t - at < WAKE_S)}
    slept = {n: at for n, at in last.get("slept", {}).items() if t - at < SLEEP_S} | {n: t for n in last.get("awake", {}) if n in nets and n not in awake}
    go = {id: [n, at] for id, (n, at) in last.get("go", {}).items() if id in by and n in awake and t - at < REST_S}
    for id, (n, _) in go.items():
        nets[n]["mib"] += by[id].mem_mib
    left, idle = sum(d.mem_mib for d in devices if d.id not in go), set(last.get("idle", ()))
    stay = sorted((d for d in devices if d.id not in go), key=lambda d: (d.id not in idle, -d.mem_mib, d.id))  # those without work leave first, then the largest
    lacks = [n for n in awake if not nets[n]["lines"]]
    for n in [*lacks, *sorted((n for n in nets if n not in awake and n not in slept and n != first), key=lambda n: (-of(n, "asked"), -nets[n]["need_mib"], n))]:
        some, takes, whole, of_one = [], 0.0, ROOM * nets[n]["need_mib"], {}
        for d in stay:
            if nets[n]["mib"] + sum(of_one.values()) < whole and d.mem_mib >= nets[n]["least_mib"] and left - takes - d.mem_mib >= ROOM * need:
                hk = d.id.split("/")[0]
                some, takes, of_one[hk] = [*some, d], takes + d.mem_mib, min(of_one.get(hk, 0.0) + d.mem_mib, whole / 3)
        if some and nets[n]["mib"] + sum(of_one.values()) >= whole * (1 - 1e-9):
            awake.setdefault(n, t)
            go |= {d.id: [n, t] for d in some}
            nets[n]["mib"], left, stay = nets[n]["mib"] + takes, left - takes, [d for d in stay if d not in some]
    nets[first]["mib"], names = left, [first, *sorted(awake)]
    if len(last["lines"]) > 1 and any(nets[n]["busy"] >= nets[first]["busy"] + BUSIER for n in awake):
        idle |= {id for id, _, _ in last["lines"][-1]["parts"]}  # people wait elsewhere: one line at a time
    for d in stay:
        if d.id in idle and (i := place(d.mem_mib, [nets[n] for n in names], 0)):
            go[d.id] = [names[i], t]
            nets[names[i]]["mib"] += d.mem_mib
            nets[first]["mib"] -= d.mem_mib
    return awake, slept, go


def sound(m: dict) -> bool:
    """Whether a statement has the shape of one. Who signs nonsense says nothing: it must not stop those that compute with it."""
    number = lambda x, top=1e12: type(x) in (int, float) and 0 <= x < top
    text = lambda x: type(x) is str and len(x) < 200
    each = lambda d, value: type(d) is dict and all(text(k) and value(v) for k, v in d.items())
    seen = lambda x: x is None or (type(x["is"]) is list and len(x["is"]) == len(FIELDS) and all(number(v, math.inf) or v == math.inf for v in x["is"])
                                   and type(x["port"]) is bool and type(x["at"]) is list and all(number(abs(v)) for v in x["at"]))
    pay = lambda p: (type(p["epoch"]) is int and each(p["work"], lambda x: number(x, 1e18)) and each(p["mark"], text) and each(p["has"], lambda x: all(map(text, x)))
                     and each(p["paid"], lambda x: type(x) is list and all(type(i) is int for i in x)))
    try:
        return (number(m["t"]) and type(m["height"]) is int and each(m["machines"], seen) and each(m["models"], lambda x: each(x, number))
                and (m["pay"] is None or pay(m["pay"])))
    except (KeyError, TypeError, ValueError):
        return False


def decide(last: dict | None, height: int, said: dict[str, dict], stakes: dict[str, int], seed: str, prof: dict, slots: int = SLOTS,
           menu: list | None = ()) -> dict:
    """The next state of the network, from the last one and what the validators saw. menu: the models of the main network (share_out). None: this
    is the network of one of them, from which the machines that find no work go back."""
    last, t = last or {"lines": [], "machines": []}, median([(s["t"], stakes[by]) for by, s in said.items()])
    whole = roster(said, stakes, seed)
    if menu is not None:
        awake, slept, go = share_out(last, whole, said, stakes, t, menu) if len(menu) > 1 else ({}, {}, {})
        rest = {}
    else:
        there, rest = {d.id for d in whole}, last.get("rest", {})
        awake, slept, go = {}, {}, {id: ["", t] for id, at in rest.items() if id in there and t - at > REST_S}
    devices = [d for d in whole if d.id not in go]
    old = {json.dumps(line["parts"]): line for line in last["lines"]}
    chains, idle = lines([line["parts"] for line in last["lines"]], devices, prof, slots, height, seed)
    out = []
    for i, c in enumerate(sorted(chains, key=lambda c: c[0][0].id)):  # always in the same order: a plan that moves nothing has the same lines
        parts, s = [[d.id, a, b] for d, a, b in c], line_slots(c, prof, slots)
        # a validator that a machine of the line does not know has no place on it
        who = {by: stakes[by] for by in said if all(said[by]["machines"].get(d.id) for d, _, _ in c)}
        was = old.get(json.dumps(parts))
        if was and s / 2 < was["slots"] < 2 * s and shared(was, who):
            out.append(was)  # nothing moves: the answers in progress go on
        else:
            out.append({"parts": parts, "slots": s, "seats": seats(s, who, f"{seed}{i}")})
    pay = calendar(last.get("pay"), said, stakes, seed)
    if pay:  # who had a place on the lines of each miner in this turn: only they can tell what it did
        watch = {hk: {*some} for hk, some in pay["watch"].items()}
        for line in out:
            for id, _, _ in line["parts"]:
                watch.setdefault(id.split("/")[0], set()).update(line["seats"])
        pay = {**pay, "watch": {hk: sorted(watch[hk]) for hk in sorted(watch)}}
    like = {"model": prof["model"], "quant": prof["quant"], "ctx": CTX_PER_SEQ, "keeps": "wide16", "cuts": [i for i, cut in enumerate(prof["cuts"]) if cut]}
    return {"as": like, "lines": out, "idle": [d.id for d in idle], "machines": [d.id for d in whole], "here": sorted(said), "pay": pay,
            "awake": awake, "slept": slept, "go": go, "rest": {} if menu is not None else {d.id: rest.get(d.id, t) for d in idle}}


# ---- the paydays, without anybody who knows them before the others (blin/paydays.py) ----------------------------------------------------

def calendar(last: dict | None, said: dict[str, dict], stakes: dict[str, int], seed: str) -> dict | None:
    """What the validators agree on about the pay: what each machine is owed for the last turn, the median of what was counted by
    each of the validators that had a place on its line; how the machines lie on the wheel; and which secrets, put together, tell the payday of an epoch. The secrets
    themselves are not here: a validator only gets them from the others by working (blin/assembly.py, trade)."""
    from blin.paydays import TURN
    some = {by: s["pay"] for by, s in said.items() if s.get("pay")}
    if not some or not enough(sum(stakes[by] for by in some), sum(stakes.values())):
        return last
    epoch, whole = int(median([(p["epoch"], stakes[by]) for by, p in some.items()])), sum(stakes.values())
    if not last or last["turn"] != epoch // TURN:
        counted = {by: p["work"] for by, p in some.items() if p["epoch"] // TURN == epoch // TURN}
        if not enough(sum(stakes[by] for by in counted), whole):
            return last  # a few seconds later they will all have seen the new epoch
        watch = last["watch"] if last else {}  # who worked on another model was watched by the relays of all (blin/relays.py)
        owed = {hk: round(median([(counted[by].get(hk, 0), stakes[by]) for by in watch.get(hk, counted) if by in counted] or [(0, 1)]))
                for hk in sorted({*watch, *(hk for w in counted.values() for hk in w)})}
        last = {"turn": epoch // TURN, "since": epoch % TURN, "due": {hk: x for hk, x in owed.items() if x > 0}, "wheel": seed,
                "keys": {e: k for e, k in (last or {}).get("keys", {}).items() if int(e) >= epoch}, "paid": {}, "watch": {}}
    keys = {e: k for e, k in last["keys"].items() if int(e) >= epoch - 1}
    for e in (str(epoch), str(epoch + 1)):
        if e in keys:
            continue
        marks = {by: p["mark"][e] for by, p in some.items() if e in p.get("mark", {})}
        ready = {by: m for by, m in marks.items() if enough(sum(stakes[o] for o, p in some.items() if by in p.get("has", {}).get(e, ())), whole)}
        if enough(sum(stakes[by] for by in ready), whole):
            keys[e] = dict(sorted(ready.items()))
    paid = dict(last["paid"])
    for e in {e for p in some.values() for e in p.get("paid", {})} - set(paid):
        votes = {}
        for by, p in some.items():
            if e in p.get("paid", {}):
                votes[json.dumps(p["paid"][e])] = votes.get(json.dumps(p["paid"][e]), 0) + stakes[by]
        best = max(sorted(votes), key=votes.get)
        if int(e) < epoch and int(e) // TURN == epoch // TURN and 3 * votes[best] > whole:
            paid[e] = json.loads(best)
    return {**last, "keys": keys, "paid": dict(sorted(paid.items()))}


# ---- signatures: who said it, and two thirds of the stake -------------------------------------------------------------------------------

def ballot(net: str, height: int, view: int, head: str) -> dict:
    return {"net": net, "kind": "vote", "height": height, "view": view, "head": head}


def leaves(net: str, body: dict) -> list[dict]:
    """What the machines are told: their line, and of which model, or that they have no work, or to go where another model is."""
    return [{"net": net, "as": body["as"], **line} for line in body["lines"]] + [{"net": net, "idle": id} for id in body["idle"]] + [
        {"net": net, "idle": id, "go": name} for id, (name, _) in sorted(body["go"].items())]


def head_of(net: str, height: int, prev: str | None, seed: str, body: dict) -> dict:
    return {"net": net, "height": height, "prev": prev, "seed": seed, "body": digest(body), "root": tree([digest(x) for x in leaves(net, body)])[-1][0]}


def signed_by(net: str, height: int, view: int, head: str, votes: dict[str, str], stakes: dict[str, int], check: Callable[[str, bytes, str], bool]) -> bool:
    """Whether two thirds of the stake signed this. stakes: as whoever asks reads them on chain."""
    said = canon(ballot(net, height, view, head))
    return enough(sum(stakes[by] for by, sig in votes.items() if stakes.get(by) and check(by, said, sig)), sum(stakes.values()))


def orders(net: str, done: dict) -> dict[str, dict]:
    """For each machine, its order with its proof: about 10 KB however large the network."""
    said = leaves(net, done["body"])
    rows = tree([digest(x) for x in said])
    top = {k: done[k] for k in ("head", "view", "votes")}
    return {id: {**top, "leaf": x, "way": way_up(rows, i)} for i, x in enumerate(said) for id in ([p[0] for p in x["parts"]] if "parts" in x else [x["idle"]])}


def obey(net: str, order: dict, id: str, last: tuple[int, int], stakes: dict[str, int], check) -> tuple[tuple[int, int], dict]:
    """What a machine does with an order: it checks that it is newer than the last one, that two thirds of the stake signed it, and that it is about
    itself. Returns (its number, the order). Raises PermissionError: no validator, however large, moves a machine alone."""
    try:
        head, view, what = order["head"], order["view"], order["leaf"]
        no = head["height"], view
        if head["net"] != net or what["net"] != net or no < last:
            raise PermissionError("an old order")
        if climb(digest(what), order["way"]) != head["root"]:
            raise PermissionError("this line is not in the decision")
        if id not in ([p[0] for p in what["parts"]] if "parts" in what else [what["idle"]]):
            raise PermissionError("an order for another machine")
        if not signed_by(net, *no, digest(head), order["votes"], stakes, check):
            raise PermissionError("two thirds of the stake did not sign this order")
        return no, what
    except (KeyError, TypeError, ValueError) as e:
        raise PermissionError(f"not an order: {e}") from e


class Council:
    """One validator's part. sign(bytes) -> signature; check(hotkey, bytes, signature) -> bool; plan(last body, height, said, stakes, seed) ->
    the next body (decide). Every method that takes `now` returns the messages to send: [(to a validator, None: to all, message)]."""

    def __init__(self, net: str, me: str, sign: Callable, check: Callable, plan: Callable):
        self.net, self.me, self.sign, self.check, self.plan = net, me, sign, check, plan
        self.stakes: dict[str, int] = {}  # of the validators that may vote, read on chain
        self.near: dict[str, int] = {}  # of the others that we can hear now: who comes back follows what they decided without it
        self.seed: Callable[[int], str | None] = lambda block: None  # the hash of a block, None if it is not known or too old
        self.block = 0  # the last one whose hash may be used
        self.last: dict | None = None  # the decision in force: {"head", "body", "view", "votes"}
        self.at = -1e9  # when it was made
        self.said: dict[str, dict] = {}  # what each validator said last
        self.kept: dict[str, dict] = {}  # by digest
        self.votes: dict[tuple[int, int], dict[str, tuple[str, str]]] = {}
        self.plans: dict[str, tuple[dict, dict]] = {}  # digest of the head -> (head, body), of what we have computed
        self.made: dict[str, str] = {}  # facts -> digest of the head: the same proposal in a later round is not computed again
        self.voted, self.proposed = (0, -1), (0, -1)
        self.parked: dict | None = None  # a proposal that waits for a statement
        self.twice: set[str] = set()  # who signed two decisions in one round: nobody counts them any more
        self.sent = -1e9, None
        self.unfair: float | None = None  # since when a line is not shared as it could be

    # ---- messages ---------------------------------------------------------------------------------------------------------------------

    def signed(self, body: dict) -> dict:
        body = {"net": self.net, "by": self.me, **body}
        return {**body, "sig": self.sign(canon(body))}

    def known(self, m: dict) -> bool:
        if m.get("net") != self.net or m.get("by") not in self.stakes or m["by"] in self.twice:
            return False
        return self.check(m["by"], canon({k: v for k, v in m.items() if k != "sig"}), m.get("sig", ""))

    @property
    def height(self) -> int:
        return self.last["head"]["height"] if self.last else 0

    @property
    def no(self) -> tuple[int, int]:
        return (self.height, self.last["view"]) if self.last else (0, -1)

    # ---- 1. what we see ---------------------------------------------------------------------------------------------------------------

    def see(self, machines: dict[str, dict | None], pay: dict | None, now: float, models: dict | None = None) -> list:
        """What this validator sees now. It says it again when something changed, or every minute. models: of each one, how much memory works on it,
        its lines, the share of their places that users take, and how many asked for it lately."""
        models = models or {}
        gist = digest([sorted((id, bool(m)) for id, m in machines.items()), sorted((n, x.get("lines")) for n, x in models.items()), pay and {k: v for k, v in pay.items() if k != "work"}, self.height])
        if gist == self.sent[1] and now - self.sent[0] < 60:
            return []
        self.sent = now, gist
        m = self.signed({"kind": "seen", "t": round(now, 3), "height": self.height, "machines": machines, "models": models, "pay": pay})
        return [(None, m), *self.hear(m, now)]

    def fresh(self, now: float) -> dict[str, dict]:
        return {by: m for by, m in self.said.items() if by in self.stakes and by not in self.twice and now - m["t"] < STALE_S}

    def wanted(self, now: float) -> bool:
        said = self.fresh(now)
        if now - self.at < GAP_S or not enough(sum(self.stakes[by] for by in said), sum(self.stakes.values())):
            return False
        if not self.last:
            return any(m["machines"] for m in said.values())
        if now - self.at > PERIOD_S:
            return True
        there, whole, heard = {}, sum(self.stakes.values()), sum(self.stakes[by] for by in said)
        for by, m in said.items():
            for id, seen in m["machines"].items():
                a = there.setdefault(id, [0, 0])
                a[not seen] += self.stakes[by]
        if {id for id, (yes, no) in there.items() if 2 * yes > heard and 3 * no <= whole} != set(self.last["body"]["machines"]):
            return True
        fair = all(shared(line, [by for by in said if all(said[by]["machines"].get(p[0]) for p in line["parts"])]) for line in self.last["body"]["lines"])
        self.unfair = None if fair else now if self.unfair is None else self.unfair
        if self.unfair is not None and now - self.unfair > UNFAIR_S:
            return True
        pay = calendar(self.last["body"]["pay"], said, self.stakes, "")
        return (pay and {**pay, "wheel": ""}) != ((was := self.last["body"]["pay"]) and {**was, "wheel": ""})

    # ---- 2. one of us, drawn, says what to start from ------------------------------------------------------------------------------------

    @property
    def round_s(self) -> float:
        """The same for all of us, or we would not count the same rounds: it only depends on the last decision."""
        return ROUND_S + EACH_S * len(self.last["body"]["machines"]) if self.last else 1.5 * ROUND_S

    def leader(self, height: int, view: int) -> str:
        here = self.last["body"]["here"] if self.last else []  # who had something to say last time: one that is away is not waited for twice
        turn = drawn(f"{digest(self.last['head']) if self.last else ''}{height}", {by: s for by, s in self.stakes.items() if by in here} or self.stakes)
        return turn[view % len(turn)]

    def view(self, now: float) -> int:
        """The round, by the clock: so that whoever was away, or cut off, is in the same one as the others as soon as it is back."""
        return int(now / self.round_s)

    def tick(self, now: float) -> list:
        if not self.stakes or not self.wanted(now):
            return []
        turn = self.height + 1, self.view(now)
        if turn <= self.proposed or self.leader(*turn) != self.me or (seed := self.seed(self.block)) is None:
            return []
        self.proposed, said = turn, self.fresh(now)
        m = self.signed({"kind": "propose", "height": turn[0], "view": turn[1], "prev": self.last and digest(self.last["head"]), "block": self.block, "seed": seed,
                         "stakes": self.stakes, "said": {by: digest(s) for by, s in sorted(said.items())}})
        return [(None, m), *self.hear(m, now)]

    # ---- 3. everyone computes it, and votes ----------------------------------------------------------------------------------------------

    def fair(self, m: dict, now: float) -> bool:
        """Whether we may vote for what comes out of this proposal."""
        turn, mine, theirs = (m["height"], m["view"]), sum(self.stakes.values()), sum(m["stakes"].values())
        return (m["height"] == self.height + 1 and m["prev"] == (self.last and digest(self.last["head"])) and turn > self.voted and m["by"] == self.leader(*turn)
                and now - self.at >= GAP_S / 2 and abs(m["view"] - self.view(now)) <= 1
                and self.seed(m["block"]) == m["seed"] and set(m["stakes"]) == set(self.stakes)
                and all(abs(m["stakes"][by] / theirs - s / mine) <= CLOSE for by, s in self.stakes.items())
                and set(m["said"]) <= set(self.stakes) and enough(sum(self.stakes[by] for by in m["said"]), mine))

    def hear(self, m: dict, now: float) -> list:
        """A message from another validator. One that makes no sense changes nothing."""
        try:
            return self.adopt(m, now) if m["kind"] == "decided" else self.vote(m, now) if m["kind"] == "vote" else self.listen(m, now)
        except (KeyError, TypeError, ValueError, AttributeError, IndexError):
            return []

    def listen(self, m: dict, now: float) -> list:
        if not self.known(m):
            return []
        kind, by, out = m["kind"], m["by"], []
        if kind == "seen":
            if not sound(m) or by in self.said and m["t"] <= self.said[by]["t"] or abs(m["t"] - now) > STALE_S:
                return []
            self.said[by] = self.kept[digest(m)] = m
            if len(self.kept) > 4 * len(self.stakes) + 8:
                recent = sorted(self.kept.values(), key=lambda s: -s["t"])[:2 * len(self.stakes) + 8]
                self.kept = {digest(s): s for s in recent}
            if m["height"] < self.height:
                out.append((by, {"kind": "decided", **self.last}))
            elif m["height"] > self.height:
                out.append((by, self.signed({"kind": "ask", "want": []})))
            if self.parked:
                again, self.parked = self.parked, None
                out += self.hear(again, now)
        elif kind == "ask":
            out += [(by, self.kept[d]) for d in m["want"][:256] if d in self.kept]
            if not m["want"] and self.last:
                out.append((by, {"kind": "decided", **self.last}))
        elif kind == "propose":
            if m["height"] > self.height + 1:
                return [(by, self.signed({"kind": "ask", "want": []}))]
            if not self.fair(m, now):
                return []
            if missing := [d for d in m["said"].values() if d not in self.kept]:
                self.parked = m
                return [(by, self.signed({"kind": "ask", "want": missing}))]
            head = self.compute(m)
            if head is None:
                return []
            self.voted = m["height"], m["view"]
            v = {**(b := ballot(self.net, *self.voted, head)), "by": self.me, "sig": self.sign(canon(b))}
            out += [(None, v), *self.hear(v, now)]
        return out

    def compute(self, m: dict) -> str | None:
        """The digest of the plan that these facts give."""
        said = {who: self.kept[d] for who, d in m["said"].items()}
        if any(s["by"] != who or not self.known(s) for who, s in said.items()):
            return None
        facts = digest([m[k] for k in ("height", "prev", "seed", "stakes", "said")])
        if facts not in self.made:
            try:
                body = self.plan(self.last and self.last["body"], m["height"], said, m["stakes"], m["seed"])
            except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:  # ours, or facts that two thirds should not have signed
                raise RuntimeError(f"no plan comes out of these facts: {type(e).__name__} {e}") from e
            head = head_of(self.net, m["height"], m["prev"], m["seed"], body)
            self.made[facts] = digest(head)
            self.plans[digest(head)] = head, body
        return self.made[facts]

    def vote(self, m: dict, now: float) -> list:
        """A vote is signed alone, without its author's envelope: it goes as it is into the proof that the machines check."""
        turn, by = (m["height"], m["view"]), m["by"]
        if m["net"] != self.net or by not in self.stakes or by in self.twice or not self.height < m["height"] <= self.height + 2:
            return []
        if not self.check(by, canon(ballot(self.net, *turn, m["head"])), m["sig"]):
            return []
        box = self.votes.setdefault(turn, {})
        if len(self.votes) > 64:  # somebody votes in rounds that are not
            del self.votes[max(self.votes, key=lambda one: abs(one[1] - self.view(now)))]
        if box.setdefault(by, (m["head"], m["sig"]))[0] != m["head"]:
            self.twice.add(by)
            del box[by]
            return []
        votes = {who: sig for who, (head, sig) in box.items() if head == m["head"]}
        if not enough(sum(self.stakes[who] for who in votes), sum(self.stakes.values())):
            return []
        if m["head"] not in self.plans:  # they decided without us: we ask for it
            return [(by, self.signed({"kind": "ask", "want": []}))] if by != self.me else []
        head, body = self.plans[m["head"]]
        return self.adopt({"kind": "decided", "head": head, "body": body, "view": m["view"], "votes": votes}, now)

    # ---- 4. it is decided ----------------------------------------------------------------------------------------------------------------

    def adopt(self, m: dict, now: float) -> list:
        head, body = m["head"], m["body"]
        no = head["height"], m["view"]
        if no <= self.no or head_of(self.net, head["height"], head["prev"], head["seed"], body) != head:
            return []
        if not any(signed_by(self.net, *no, digest(head), m["votes"], some, self.check) for some in (self.stakes, self.near)):
            return []  # a decision that a minority makes us believe misleads us alone: the machines count for themselves
        self.last, self.at, self.parked = {k: m[k] for k in ("head", "body", "view", "votes")}, now, None
        self.unfair = None
        self.votes = {turn: box for turn, box in self.votes.items() if turn > no}
        self.plans, self.made = {}, {}
        return []

