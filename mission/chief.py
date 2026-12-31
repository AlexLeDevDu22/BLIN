"""The validator of a mission: it runs on one of the computers, next to the others, for one model, then stops.

It is the validator of the network (blin/validator.py), with two differences. There is no chain: the keys are those of the machines that the pilot knows, and
the weights are computed and told, not written. And a machine downloads nothing but what it will hold: its speed is measured once, on the small model, and
the time of a layer of the next ones is deduced from it. Then it asks questions and measures (Exam). What it says to the pilot is on lines that begin with @."""

import asyncio
import base64
import contextlib
import hashlib
import json
import os
import statistics
import sys
import threading
import time
import urllib.request
from argparse import Namespace

os.environ.setdefault("BLIN_NETUID", "733")
from bittensor.wallet import Keypair

from blin import common, planner, validator
from blin.links import knock
from blin.router import GenerateRequest
from blin.second import pack_work
from blin.validator import ED25519, Validator

LARGEST = 64  # machines whose lines are searched as a whole
MOE = 3.5  # how much longer a layer with experts takes than what it reads for a word says (blin/engines.py, head_units)
QUESTIONS = (("What is the capital of Australia? Answer with one word.", "canberra"), ("What is 17 times 6? Answer with the number only.", "102"),
             ("Which planet is the closest to the Sun? Answer with one word.", "mercury"))
SHOWN = "In three short sentences, explain to a child how many computers can run one large AI together, each holding a few of its layers."
TOPICS = ("rivers", "bridges", "the Moon", "bread", "sailing", "volcanoes", "chess", "clouds", "bees", "trains", "glass", "deserts", "music", "coffee", "tides", "snow")
LONG = " ".join(f"Note {i}: on the subject of {t}, the visitors of the museum asked how it began, who wrote about it first, and what it changed for the towns nearby."
                for i, t in enumerate(TOPICS, 1)) + " In one sentence, what do these notes have in common?"
EVIDENCE = 3  # audits whose data the pilot keeps, for anybody to compute them again
RECEIPT = "Why is the sky blue? Answer in one sentence."


def say(kind: str, **d):
    print("@" + json.dumps({"kind": kind, **d}), flush=True)


def layer_cost(prof: dict) -> float:
    return statistics.median(prof["reads_mib"]) * (MOE if prof["moe"] else 1.0)


class Chain:
    class hyperparameters:
        async def weights_rate_limit(netuid):
            return 0


class Mission(Validator):
    votes = False

    def __init__(self, stage: dict, key: Keypair):
        common.wallet = lambda *_: Namespace(hotkey=key, coldkey=None, coldkeypub=None)
        validator.PROBATION = 1  # audits that a machine passes before it is paid: a layer of a giant takes minutes to download for each
        validator.REOPTIMIZE_S = float("inf")  # lines do not move while they are measured
        validator.SEARCH_MAX = planner.SEARCH_MAX = LARGEST
        super().__init__(Namespace(
            model=stage["model"], quant=stage["quant"], port=stage["port"], main=None, wallet="", hotkey="", slots=stage.get("slots", 8), wire="float16", without="",
            demo=False, tests="off", sponsor=None, audit_threads=max(stage["threads"] - 2, 1), audit_rate=2.0, ban=3600, epoch=10, public_url=None,
            external_ip=None, external_port=None, host="0.0.0.0", lab=None))
        self.scores_file, self.scores, self.block = None, {}, 0
        self.known_speeds, self.hold, self.shares, self.phone_ok = stage.get("speeds", {}), True, {}, stage.get("phones") is not None
        self.uids = {self.hotkey: 0}
        self.keys(stage["keys"])
        self.phones = {k: "phone" for k in stage.get("phones") or []}
        self.keys([*self.phones])
        self.router.trusted = lambda w: True  # the answers are measured before the audits end; the report says how many passed
        self.paused = True  # until everybody is here

    def keys(self, some: list[str]):
        for k in some:
            self.uids.setdefault(k, len(self.uids))

    # ---- what stands for the chain ------------------------------------------------------------

    async def refresh(self):
        self.my_uid, self.block = 0, self.block + 1
        self.validators = {self.hotkey}

    async def chain(self, fn):
        return await fn(Chain)

    async def serve_endpoint(self):
        pass

    async def epoch(self):
        now = time.time()
        dt, self.last_epoch = now - self.last_epoch, now
        for hk, s in self.scores.items():
            self.shares[hk] = self.shares.get(hk, 0.0) + s.work
            s.score = 0.0 if s.banned else validator.ALPHA * (s.work / dt) + (1 - validator.ALPHA) * s.score
            s.work = 0.0

    async def join(self, headers, body: bytes) -> dict:
        """A phone that typed our address in its settings."""
        try:
            hk = validator.bt.http_auth.verify(headers, body, method="POST", path="/api/join", self_hotkey_ss58=self.hotkey, expected_crypto_type=ED25519).hotkey_ss58
        except validator.bt.http_auth.AuthError as e:
            raise validator.HTTPException(401, f"authentication failed: {e}") from e
        if not self.phone_ok:
            raise validator.HTTPException(403, "this mission takes no phone")
        self.phones[hk] = "phone"
        self.keys([hk])
        say("phone", key=hk)
        return {"status": "ready", "uid": self.uids[hk]}

    # ---- the plan -----------------------------------------------------------------------------

    def event(self, text: str, kind: str = "info", **data):
        super().event(text, kind, **data)
        say("event", text=text, what=kind)

    def sagging(self) -> bool:
        return False

    def trial(self, mem_mib: float) -> list[tuple[int, int]]:
        some = super().trial(mem_mib)
        return some if sum(self.prof["layer_mib"]) < 4096 else some[:1] * 2  # one layer of a giant is enough to download

    async def probe(self, w):
        if not (known := self.known_speeds.get(w.hotkey)):
            return await super().probe(w)
        w.unit_ms = known["pace"] * layer_cost(self.prof)
        w.floor_ms, w.slow = w.unit_ms / 3, 1.0
        w.base_ms, w.engine_ms, w.rtt_ms, w.up_ms = (known[k] for k in ("base_ms", "engine_ms", "rtt_ms", "up_ms"))
        if w.addr and await knock(*w.addr) is None:
            w.addr = None
        await self.locate(w)
        if w.role == "probing":
            w.ms, w.role = w.unit_ms, "standby"
        self.replan.set()

    def speeds(self) -> dict:
        """What the next models may count on: the time a machine takes for each MiB that a word reads."""
        return {w.hotkey: {"pace": w.unit_ms * w.slow / layer_cost(self.prof), **{k: getattr(w, k) for k in ("base_ms", "engine_ms", "rtt_ms", "up_ms")}}
                for w in self.router.workers if w.unit_ms}

    def draw(self):
        return None if self.hold else super().draw()

    def look(self) -> dict:
        now, s = time.time(), self.stats()
        there = {w.hotkey: {"name": w.name, "role": w.role, "ms": round(w.unit_ms * w.slow, 1) if w.unit_ms else None, "audits": self.score(w).audits_ok,
                            "busy": self.busy(w, now, 10), "part": [w.shard["l0"], w.shard["l1"]] if w.shard else None} for w in self.router.workers}
        by = {w.id: w.name for w in self.router.workers}
        ready = {w for c in self.router.chains() for w in c}
        lines = [[[by.get(i, "?"), a, b, any(w.id == i for w in ready)] for i, a, b in line] for line in self.lines]
        return {"machines": there, "lines": lines, "n_layer": self.prof["n_layer"], **s}

    def stats(self) -> dict:
        now = time.time()
        return {"tok_s": round(sum(now - t < 5 for t in self.tok_times) / 5, 1), "audits": self.totals["audits"], "caught": self.totals["caught"], "tokens": self.totals["tokens"]}


class Exam:
    """What is measured on each model, and in which order."""

    def __init__(self, v: Mission, stage: dict):
        self.v, self.stage = v, stage
        self.found: dict = {"model": stage["model"], "quant": stage["quant"]}

    def step(self, name: str, text: str):
        say("step", name=name, text=text)

    async def until(self, check, seconds: float) -> bool:
        t0 = time.time()
        while not check():
            if time.time() - t0 > seconds:
                return False
            await asyncio.sleep(0.2)
        return True

    async def ask(self, prompt: str, tokens: int, show=False, emit=None, seed=None) -> dict:
        def on(kind, **d):
            if show and kind == "token":
                say("word", text=d["text"])
            if emit:
                emit(kind, **d)
        if show:
            say("question", text=prompt)
        r = await self.v.run_request(GenerateRequest(prompt=prompt, max_tokens=tokens, seed=seed), organic=True, emit=on)
        return {"text": r["text"], "tokens": r["tokens"], "first_ms": round(r["ttft_ms"]), "tok_s": round(r["decode_tok_s"] or 0.0, 2)}

    async def ready(self):
        v, n = self.v, self.stage["machines"]
        self.step("join", f"The {n} machines connect to the validator.")
        t0 = last = time.time()
        seen = 0
        while len(v.router.workers) < n and time.time() - t0 < 120 and (time.time() - last < 30 or not seen):
            if len(v.router.workers) != seen:
                seen, last = len(v.router.workers), time.time()
            await asyncio.sleep(0.2)
        if len(v.router.workers) < n:
            say("absent", here=[w.hotkey for w in v.router.workers])
        if not v.router.workers:
            raise RuntimeError("no machine reached the validator")
        self.step("load", "The validator cuts the model in parts and gives one to each machine, which downloads only that part.")
        v.paused = False
        v.replan.set()
        t0 = time.time()
        await self.settle(self.stage.get("load_s", 3600))
        lines = v.router.chains()
        if not lines:
            raise RuntimeError("the machines could not load the model in time")
        self.found |= {"load_s": round(time.time() - t0), "lines": [len(c) for c in lines], "parts": [[[w.hotkey, w.shard["l0"], w.shard["l1"]] for w in c] for c in lines],
                       "direct": sum(bool(w.addr) for c in lines for w in c[1:]), "n_layer": v.prof["n_layer"], "machines": len(v.router.workers)}

    async def settle(self, limit: float):
        """Every machine has its part and serves it, for 3 seconds: a new plan may follow the first one."""
        v, t0, steady = self.v, time.time(), 0
        while steady < 3 and time.time() - t0 < limit:
            steady = steady + 1 if v.router.chains() and not v.awaited() and not any(w.role in ("new", "probing", "loading") for w in v.router.workers) else 0
            await asyncio.sleep(1)

    async def alone(self):
        self.step("alone", "One person asks: does it answer well, and how fast?")
        await self.ask("Say hello.", 8)  # the links between the machines are made during the first answer
        right = [(q, (await self.ask(q, 24))["text"].strip()) for q, _ in QUESTIONS]
        self.found["answers"] = [{"question": q, "answer": a, "right": want in a.lower()} for (q, a), (_, want) in zip(right, QUESTIONS)]
        self.found["alone"] = await self.ask(SHOWN, 96, show=True)

    async def reading(self):
        self.step("read", "It reads a long text before it answers.")
        n = len(self.v.router.tok.encode(LONG))
        r = await self.ask(LONG, 16)
        self.found["reading"] = {"tokens": n, "seconds": round(r["first_ms"] / 1000, 2), "tok_s": round(n / (r["first_ms"] / 1000), 1)}

    async def crowd(self):
        """More and more people at once, as long as the network makes more words."""
        v, made = self.v, []
        most = sum(v.router.line_slots(c) for c in v.router.chains())
        tokens = int(min(max(self.found["alone"]["tok_s"] * 8, 12), 64))
        for n in [k for k in (1, 2, 4, 8, 16, 32, 64, 128, 256) if k < most] + [most]:
            self.step("crowd", f"{n} people ask at the same moment." if n > 1 else "One person asks, to compare.")
            t0 = time.perf_counter()
            got = await asyncio.gather(*(self.ask(f"Write a short text about {TOPICS[i % len(TOPICS)]}, number {i}.", tokens) for i in range(n)), return_exceptions=True)
            good, s = [r for r in got if isinstance(r, dict)], time.perf_counter() - t0
            made.append({"people": n, "tok_s": round(sum(r["tokens"] for r in good) / s, 1), "each": round(statistics.median([r["tok_s"] for r in good] or [0]), 2),
                         "failed": n - len(good)})
            say("crowd", **made[-1])
            if len(made) > 2 and made[-1]["tok_s"] < 1.1 * made[-2]["tok_s"]:
                break
        self.found["crowd"] = made

    async def cut(self):
        """The program of a machine is killed while an answer is being written."""
        v = self.v
        if len(v.router.chains()) < 2:
            self.found["cut"] = {"skipped": "a single line holds this model: nobody could take over"}
            return
        ask = "Write a long story about a lighthouse keeper and his cat."
        tokens = int(min(400, max(64, 6 * (await self.ask(ask, 32))["tok_s"])))  # about 6 s of writing: the order to kill takes a second or two
        whole = await self.ask(ask, tokens, seed=1)
        again = await self.ask(ask, tokens, seed=1)  # the witness: nobody is killed, and maybe the other line answers
        self.step("cut", "BLIN is killed on one of the machines that write this answer, in the middle of it.")
        at, seen, gone, wrote = [], {}, [], []

        def on(kind, **d):
            if kind == "token":
                at.append(time.perf_counter())
                wrote.append(d["text"])
                if len(at) == 6 and not gone:
                    gone.append(seen["chain"][-1])
                    say("want", what="cut", key=gone[0])
            elif kind == "chain":
                seen["chain"] = [w["hotkey"] for w in d["chain"]]
            elif kind == "failover":
                seen["moved"], seen["before"] = True, len("".join(wrote))
        for _ in range(3):
            r = await self.ask(ask, tokens, show=True, emit=on, seed=1)
            if seen.get("moved"):
                break
            at.clear()
            wrote.clear()
        def same(a, b):
            return next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        # The line that takes over is cut elsewhere, and numbers are rounded to int8 between machines: of two words nearly tied, it may choose the other
        # one, now or much later. What must hold is the seam: with a word lost or written twice, the next one would not be the right one
        cut_at = seen.get("before") or 0
        next_word = lambda text: text[cut_at:].split()[:1]
        self.found["cut"] = {"moved": bool(seen.get("moved")), "finished": r["tokens"] > 0,
                             "longest_wait_s": round(max((b - a for a, b in zip(at, at[1:])), default=0), 2),
                             "characters": len(whole["text"]), "characters_before": seen.get("before"), "right_next_word": next_word(r["text"]) == next_word(whole["text"]),
                             "same_characters": same(r["text"], whole["text"]), "same_characters_with_nobody_killed": same(again["text"], whole["text"])}
        say("cut", **self.found["cut"])
        self.found["cut"]["texts"] = [whole["text"], again["text"], r["text"]]
        await self.until(lambda: len(v.router.workers) >= self.found["machines"], 60)  # the machine comes back
        await self.settle(120)

    async def audits(self):
        await self.settle(120)
        v, t0 = self.v, time.time()
        serve = {w.hotkey for c in v.router.chains() for w in c}
        if not serve:
            raise RuntimeError("no line was serving: no machine could be checked")
        self.step("audit", "The validator draws a layer of each machine and computes it again, to check that nobody cheats.")
        v.hold, v.router.testing = False, True
        # seconds for each machine: the network writes the answer that is drawn, and the validator downloads the layer that it computes again
        speed = max([c["tok_s"] for c in self.found.get("crowd", [])] + [self.found.get("alone", {}).get("tok_s", 0), 0.1])
        each = validator.VALIDATION_TOKENS / speed + statistics.median(v.prof["layer_mib"]) / 80
        wait = min(120 + len(serve) * each, 1100)
        await self.until(lambda: all(v.known(hk).audits_ok or v.known(hk).audits_failed for hk in serve), wait)
        v.router.testing = False
        self.found["audits"] = {"machines": len(serve), "passed": sum(v.known(hk).audits_ok > 0 for hk in serve), "failed": sum(v.known(hk).audits_failed > 0 for hk in serve),
                                "audits": v.totals["audits"], "seconds": round(time.time() - t0)}
        kept = 0
        for about, work, size in list(v.records.kept):
            if kept < EVIDENCE and size < 2e6 and about["status"] == "pass":
                kept += 1
                say("evidence", about=about, data=base64.b64encode(await asyncio.to_thread(pack_work, work)).decode())

    async def receipt(self):
        """An answer asked as anybody does, with its receipt and the work of every machine for it: scripts/receipt.py --file computes a layer again, on any computer."""
        self.step("receipt", "One more answer, with its receipt: a layer of every machine is computed again on this very text.")

        def get(path: str, body: dict | None = None) -> bytes:
            ask = urllib.request.Request(f"http://127.0.0.1:{self.stage['port']}/v1{path}", body and json.dumps(body).encode(), {"content-type": "application/json"})
            return urllib.request.urlopen(ask, timeout=600).read()
        asked = [{"role": "user", "content": RECEIPT}]
        got = json.loads(await asyncio.to_thread(get, "/chat/completions", {"model": self.stage["model"], "messages": asked, "max_tokens": 60, "temperature": 0, "check": True}))
        while (r := json.loads(await asyncio.to_thread(get, f"/receipts/{got['id']}")))["status"] == "checking":
            await asyncio.sleep(1)
        kept = {"messages": asked, "answer": got["choices"][0]["message"]["content"], "receipt": r}
        self.found["receipt"] = {"answer": kept["answer"], "tokens": r["tokens"], "machines": len(r["machines"]), "passed": sum(m["check"]["verdict"] == "pass" for m in r["machines"])}
        some = {"receipt.json": json.dumps(kept, indent=1, ensure_ascii=False).encode() + b"\n"}
        for i, m in enumerate(r["machines"]):
            if "work_sha256" in m["check"]:
                some[f"{i}.bin"] = await asyncio.to_thread(get, f"/receipts/{got['id']}/{i}")
        for name, data in some.items():
            say("receipt", file=name, data=base64.b64encode(data).decode())

    async def cheat(self):
        """A machine that answers without computing."""
        v = self.v
        if not self.stage.get("cheat"):
            return
        await self.settle(120)
        if not v.router.chains():
            self.found["cheat"] = {"skipped": "no line was serving"}
            return
        who = v.router.chains()[0][0]
        self.step("cheat", f"{who.name} now cheats: it answers without computing. The validator does not know.")
        was, hk = v.totals["caught"], who.hotkey
        v.scores.pop(hk, None)
        say("want", what="cheat", key=hk)
        v.router.testing, t0 = True, time.time()
        await self.until(lambda: v.known(hk).banned, 150)
        v.router.testing = False
        self.found["cheat"] = {"caught": v.known(hk).banned, "seconds": round(time.time() - t0, 1), "others_accused": v.totals["caught"] - was - v.known(hk).banned}
        say("cheat", **self.found["cheat"])

    async def run(self):
        try:
            await self.ready()
            for test in (self.alone, self.reading, self.crowd, self.cut, self.audits, self.receipt, self.cheat):
                if test.__name__ in self.stage.get("skip", ()):
                    continue
                try:
                    await asyncio.wait_for(test(), 1200)
                except Exception as e:  # the others are still worth measuring
                    self.found.setdefault("errors", []).append(f"{test.__name__}: {type(e).__name__} {getattr(e, 'detail', e)}")
                    say("event", text=self.found["errors"][-1], what="warn")
            await self.v.epoch()
            total = sum(self.v.shares.values()) or 1.0
            self.found |= {"speeds": self.v.speeds(), "shares": {k: round(x / total, 4) for k, x in self.v.shares.items()}, "tokens": self.v.totals["tokens"], "ok": True}
        except Exception as e:
            self.found |= {"ok": False, "error": f"{type(e).__name__}: {e}"}
        say("result", **self.found)


async def main():
    stage = json.loads(sys.stdin.readline())
    loop = asyncio.get_running_loop()
    key = Keypair.create_from_seed(hashlib.sha256(b"validator " + stage["secret"].encode()).digest(), crypto_type=1)
    v = await asyncio.to_thread(Mission, stage, key)

    def listen():
        for line in sys.stdin:
            d = json.loads(line)
            if "keys" in d:
                loop.call_soon_threadsafe(v.keys, d["keys"])
    threading.Thread(target=listen, daemon=True).start()

    async def tell():
        while True:
            await asyncio.sleep(1)
            with contextlib.suppress(Exception):
                say("state", **v.look())

    async def exam():
        while not v.my_uid == 0 or not v.router:
            await asyncio.sleep(0.1)
        await Exam(v, stage).run()
    asyncio.create_task(tell())
    asyncio.create_task(exam())
    say("up", hotkey=v.hotkey)
    await v.run()


if __name__ == "__main__":
    asyncio.run(main())
