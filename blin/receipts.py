"""A receipt for each answer: which model and which weights, which machines computed them, and what the validator computed again. It is signed
with the validator's key, so whoever pays for a model by its name has something to show for it.

    POST /v1/chat/completions           {"model": ..., "messages": [...], "check": true}
    GET  /v1/receipts/chatcmpl-...      the receipt. With "check", the verdicts come one after the other
    GET  /v1/receipts/chatcmpl-.../0    what the first machine received and answered, for the layer that was checked: compute it yourself

There is nothing of the text in a receipt, only its digests. Its address is as hard to guess as a password: only who asked has it.

With "check", one layer of every machine that worked on this answer is drawn once its work is done, and computed again on this very text. A
machine that is caught there is caught, as in any audit. But to pass there brings it nothing: who asks chooses the text and the moment, and may
be its friend. Only the work that the validator draws by itself is paid (Validator.owe and audit).

scripts/receipt.py asks, checks the signature, and computes the layers again on another computer."""
import asyncio
import hashlib
import re
import time
import uuid
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from decimal import Decimal

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response

from blin import common
from blin.council import canon
from blin.engines import gguf_path
from blin.second import pack_work
from blin.weights import source

KEPT = 10_000  # receipts, the last ones. shortcut: in memory; on a disk once a day brings more of them
SHOWN = 32 << 20  # bytes of the work of machines that goes with them. The receipts themselves stay
WAITING = 16  # answers whose check waits: the audits that pay the machines share the same processor


@dataclass
class Receipt:
    question: str  # its digest, as who asks can compute it
    check: bool
    id: str = field(default_factory=lambda: f"chatcmpl-{uuid.uuid4().hex}")
    t: int = field(default_factory=lambda: int(time.time()))
    answer: str | None = None
    tokens: dict | None = None
    machines: list[dict] = field(default_factory=list)
    work: list[bytes | None] = field(default_factory=list)  # of each machine: what it received and answered
    payer: str | None = None  # its hotkey, if somebody pays (blin/service.py)
    price: int = 0  # in billionths of a gamma
    paid: int = 0  # the price, or nothing once a machine has failed its check

    def close(self, answer: bytes, read: int, written: int):
        self.answer, self.tokens = hashlib.sha256(answer).hexdigest(), {"read": read, "written": written}

    @property
    def status(self) -> str:
        waits = any((m["check"] or {}).get("verdict") == "waiting" for m in self.machines)
        return "answering" if self.answer is None else "checking" if waits else "checked" if self.check else "answered"


def gamma(units: int) -> str:
    return format(Decimal(units) / 10**9, "f")


def fingerprints(path: str) -> list[str]:
    """SHA-256 of the file of the weights, or of each of its pieces: the page of the file on Hugging Face shows the same."""
    pieces, out = re.search(r"-00001-of-(\d{5})\.gguf$", path), []
    for i in range(int(pieces[1]) if pieces else 1):
        with open(path.replace("-00001-of-", f"-{i + 1:05}-of-"), "rb") as f:
            out.append(hashlib.file_digest(f, "sha256").hexdigest())
    return out


class Receipts:
    def __init__(self, v):
        self.v, self.weights = v, None
        self.all: OrderedDict[str, Receipt] = OrderedDict()
        self.due: deque[tuple[Receipt, int, list]] = deque()  # what is left to check: (receipt, which machine of it, its work)
        self.some = asyncio.Event()

    def open(self, question: str, check: bool) -> Receipt:
        if check and len({r.id for r, *_ in self.due}) >= WAITING:
            raise HTTPException(503, "too many answers wait for their check: ask again in a minute, or without one", {"Retry-After": "60"})
        r = Receipt(question, check)
        self.all[r.id] = r
        while len(self.all) > KEPT:
            self.all.popitem(last=False)
        return r

    def made(self, r: Receipt, w, l0: int, l1: int, calls: list | tuple):
        """A machine did its part of this answer. To be told which passes it has to keep, right after (Validator.pin)."""
        s = self.v.score(w)
        r.machines.append({"uid": w.uid, "hotkey": w.hotkey, "layers": [l0, l1], "audits_passed": s.audits_ok, "audits_failed": s.audits_failed,
                           "check": {"verdict": "waiting"} if r.check else None})
        r.work.append(None)
        if r.check:
            w.due.append(work := [w, l0, l1, calls])
            self.due.append((r, len(r.machines) - 1, work))
            self.some.set()

    def drop(self, r: Receipt):
        """There is no answer in the end, or nobody waits for it."""
        self.all.pop(r.id, None)
        for item in [d for d in self.due if d[0] is r]:
            self.due.remove(item)
            item[2][0].due.remove(item[2])

    def told(self, r: Receipt) -> dict:
        repo, revision, file = source(self.v.a.model, self.v.a.quant)
        body = {"object": "receipt", "id": r.id, "created": r.t, "status": r.status, "network": common.NETWORK, "netuid": self.v.netuid, "block": self.v.block,
                "model": self.v.a.model, "weights": f"https://huggingface.co/{repo}/blob/{revision or 'main'}/{file}", "weights_sha256": self.weights,
                "question_sha256": r.question, "answer_sha256": r.answer, "tokens": r.tokens, "machines": r.machines,
                "paid": {"hotkey": r.payer, "gamma": gamma(r.paid)} if r.payer else None, "validator": self.v.hotkey}
        return {**body, "signature": self.v.wallet.hotkey.sign(canon(body)).hex()}

    async def loop(self):
        """The checks that were asked for, one at a time: the audits that pay the machines go on in between."""
        self.weights = await asyncio.to_thread(lambda: fingerprints(gguf_path(self.v.a.model, self.v.a.quant)))
        while True:
            while not self.due:
                self.some.clear()
                await self.some.wait()
            r, i, work = self.due.popleft()
            try:
                r.machines[i]["check"], r.work[i] = await self.check(*work)
            finally:
                work[0].due.remove(work)
            if r.payer:
                self.v.credits.settle(r)
            self.shed()

    async def check(self, w, l0: int, l1: int, calls: list | tuple) -> tuple[dict, bytes | None]:
        v = self.v
        try:
            work = calls if isinstance(calls, tuple) else await v.shown(w, v.score(w), l0, l1, calls) if w.kept(calls) else (l0, l1, calls)
        except Exception:  # dealt with there: it is not paid, and has to prove itself again
            return {"verdict": "not shown", "why": "the machine did not show its work"}, None
        l0, l1 = work[:2]
        try:
            ok, why, seen = await v.computing(v.auditor.replay, *work)
        except Exception as e:  # our own copy failed, not the machine
            return {"verdict": "error", "layers": [l0, l1], "why": f"the validator could not compute them: {e}"}, None
        verdict = "pass" if ok else "doubt" if seen.get("light") else "fail"
        if verdict == "fail" and not v.score(w).banned:
            v.caught(w, f"layers [{l0},{l1}), checked for a client: {why}")
        frame = await asyncio.to_thread(pack_work, work)
        return {"verdict": verdict, "layers": [l0, l1], "why": why, "work_sha256": hashlib.sha256(frame).hexdigest()}, frame

    def shed(self):
        """Forgets the work of the oldest receipts, when the last ones hold too much."""
        size = 0
        for r in reversed(self.all.values()):
            mine = sum(len(x) for x in r.work if x)
            if size and size + mine > SHOWN:
                r.work = [None] * len(r.work)
            size += mine

    def routes(self, app: FastAPI):
        def find(id: str) -> Receipt:
            if not (r := self.all.get(id)):
                raise HTTPException(404, f"no such receipt: the last {KEPT} are kept")
            return r

        @app.get("/v1/receipts/{id}")
        async def receipt(id: str):
            return self.told(find(id))

        @app.get("/v1/receipts/{id}/{n}")
        async def work(id: str, n: int):
            r = find(id)
            if not (0 <= n < len(r.work) and r.work[n]):
                raise HTTPException(404, "no work to show for this machine: it was not checked, or too long ago")
            return Response(r.work[n], media_type="application/octet-stream")
