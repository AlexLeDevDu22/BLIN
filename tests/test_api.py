"""What clients use, over real connections: the format of OpenAI's API, the limits of each client, and answers that end when
nobody waits for them any more. One fake device, which always answers the same text: uv run python tests/test_api.py"""

import asyncio
import hashlib
import itertools
import json
import socket
import sys
import tempfile
import time
import urllib.error
import urllib.request
from argparse import Namespace
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import bittensor as bt
import numpy as np
import uvicorn
import websockets
from bittensor.sp_core import Keypair

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin import api, receipts, service
from blin.council import canon, digest
from blin.engines import TOP_K, model_profile
from blin.router import READ_PAID, GenerateRequest, Router, Worker
from blin.paydays import Paydays
from blin.second import Records, frame, unpack_work
from blin.validator import PROBATION, RIGHT, WEEK_S, Validator

MODEL, TEXT = "qwen3.5-0.8b", "One, two, three: the lighthouse 🌊 keeper counts the waves.\n\nThen he sleeps until the morning comes."
VISITOR = {"cf-connecting-ip": "203.0.113.7"}  # what the tunnel adds: the request comes from someone else


class Device(Worker):
    def __init__(self, tok):
        super().__init__(None, {"name": "a", "shard": {"model": MODEL, "engine": "fake", "l0": 0, "l1": 24, "n_layer": 24, "n_embd": 4, "in": (), "out": (),
                                                      "first": True, "last": True, "ms_per_token": 1.0}})
        self.uid, self.hotkey, self.line, self.asks = 1, "a", 0, Keypair.create_from_uri("//miner").ss58_address
        self.words, self.start, self.pause, self.finds = [*tok.encode(TEXT), min(tok.ends)], {}, 0.0, {}

    async def call(self, header, payload=b"", timeout=None):
        assert VISITOR["cf-connecting-ip"] not in json.dumps(header) and self.asks not in json.dumps(header), "a machine is not told who asks"
        if header["op"] != "forward":
            return {"ok": True}, b""
        await asyncio.sleep(self.pause)
        end = header["pos"] + header["n"]
        if not header["pos"]:
            self.start[header["seq"]], self.read = end, np.frombuffer(payload, np.int32)
        y = np.zeros(2 * TOP_K, np.float32)
        y[:TOP_K] = self.words[end - self.start[header["seq"]]], *range(200_000, 200_000 + TOP_K - 1)
        y[TOP_K] = 50.0  # it is sure of itself, whatever the temperature
        if self.finds:  # {token: how likely}
            y[TOP_K:], y[:len(self.finds)] = -30.0, [*self.finds]
            y[TOP_K:TOP_K + len(self.finds)] = np.log([*self.finds.values()])
        return {"ok": True, "ms": 1.0}, y.tobytes()


def validator() -> Validator:
    v = Validator.__new__(Validator)
    v.a, v.prof, v.scores = Namespace(model=MODEL, demo=False, lab=None, audit_rate=0.3), {"n_layer": 24, "head_units": 16}, {}
    v.router, v.limits, v.paused = Router(MODEL, slots=8), api.Limits(), False
    v.router.max_ctx, v.router.workers = 1024, [Device(v.router.tok)]
    v.ids, v.requests, v.tok_times, v.subs = itertools.count(1), deque(maxlen=30), deque(maxlen=9), set()
    v.credit, v.unseen, v.totals = 0.0, asyncio.Event(), {"requests": 0, "tokens": 0}
    v.hotkey, v.phones, v.secret = Keypair.create_from_uri("//validator").ss58_address, {}, b"secret"
    v.scores_file, v.a.main = None, None
    v.records, v.validators, v.paydays, v.receipts, v.credits = Records(), set(), Paydays(), receipts.Receipts(v), service.Credits(v)
    v.wallet, v.netuid, v.block, v.a.quant = Namespace(hotkey=Keypair.create_from_uri("//validator")), 733, 1234, "Q8_0"
    v.score(v.router.workers[0]).streak = PROBATION
    return v


async def broken_line():
    """A line loses a machine and the answer goes on elsewhere: what the others made is owed before they get other layers, when they
    can still show it, and once."""
    v, seen = validator(), []
    w = v.router.workers[0]

    async def generate(req, on, audit, organic, want=None):
        audit.append((w, 0, 24, [(0, None, "h", None, 0)], 5))
        on("failover", worker="b", uid=2, error="gone", tokens=5)
        seen.append(v.score(w).unseen)
        return {"tokens": 5, "decode_tok_s": 1.0, "ttft_ms": 1.0, "text": ""}
    v.router.generate = generate
    await v.run_request(GenerateRequest(prompt="Hello"), organic=False)
    assert seen == [5 * 40] and v.score(w).unseen == 5 * 40, (seen, v.score(w).unseen)


async def main():
    await broken_line()
    v = validator()
    device, score = v.router.workers[0], v.score(v.router.workers[0])
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(v.app(), port=port, log_level="error"))
    serving = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)

    async def ask(path="/v1/chat/completions", headers=(), **body) -> tuple[int, str, dict]:
        def go():
            r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(body).encode() if body else None,
                                       {"content-type": "application/json", "authorization": "Bearer any", **dict(headers)})
            try:
                with urllib.request.urlopen(r, timeout=30) as f:
                    return f.status, f.read().decode(), dict(f.headers)
            except urllib.error.HTTPError as e:
                return e.code, e.read().decode(), dict(e.headers)
        return await asyncio.to_thread(go)

    async def chat(text="Hello", **more) -> dict:
        status, out, _ = await ask(model=MODEL, messages=[{"role": "user", "content": text}], **more)
        assert status == 200, out
        return json.loads(out)

    async def stream(**more) -> tuple[str, list[dict]]:
        status, out, headers = await ask(model=MODEL, messages=[{"role": "user", "content": "Hello"}], stream=True, **more)
        assert status == 200 and headers["content-type"].startswith("text/event-stream"), out
        *lines, last = [x.removeprefix("data: ") for x in out.split("\n\n") if x]
        chunks = [json.loads(x) for x in lines]
        assert last == "[DONE]" and len({c["id"] for c in chunks}) == 1 and all(c["object"] == "chat.completion.chunk" for c in chunks)
        assert chunks[0]["choices"][0]["delta"]["role"] == "assistant"
        return "".join(c["choices"][0]["delta"].get("content", "") for c in chunks if c["choices"]), chunks

    # ---- the format ----
    assert json.loads((await ask("/v1/models"))[1])["data"][0]["id"] == MODEL
    r = await chat()
    assert r["choices"][0]["message"] == {"role": "assistant", "content": TEXT, "refusal": None} and r["choices"][0]["finish_reason"] == "stop"
    n = len(device.words) - 1
    assert r["object"] == "chat.completion" and r["usage"]["completion_tokens"] == n and r["usage"]["total_tokens"] == n + r["usage"]["prompt_tokens"]
    assert (await chat(max_tokens=3))["choices"][0]["finish_reason"] == (await chat(max_completion_tokens=3))["choices"][0]["finish_reason"] == "length"
    text, chunks = await stream(temperature=0, top_p=0.9, seed=1)
    assert text == TEXT and len(chunks) > 10 and chunks[-1]["choices"][0]["finish_reason"] == "stop" and "usage" not in chunks[-1]
    text, chunks = await stream(stream_options={"include_usage": True})
    assert text == TEXT and chunks[-1]["choices"] == [] and chunks[-1]["usage"]["completion_tokens"] == n and chunks[1]["usage"] is None

    # the answer ends before a stop string, and nothing of it is shown
    for stop, want in (("\n\n", TEXT.split("\n\n")[0]), (["nowhere", "counts the"], TEXT.split("counts the")[0]), ("comes.!", TEXT), ("One", "")):
        assert (await chat(stop=stop))["choices"][0]["message"]["content"] == (await stream(stop=stop))[0] == want, stop

    # a conversation, in parts and with several messages in a row
    status, out, _ = await ask(model=MODEL, messages=[{"role": "developer", "content": "Be brief."}, {"role": "user", "content": "A"},
                               {"role": "user", "content": [{"type": "text", "text": "B"}]}, {"role": "assistant", "content": "C"}, {"role": "user", "content": "D"}])
    read = v.router.tok.decode(device.read)
    assert status == 200 and "system\nBe brief." in read and "user\nA\n\nB<" in read and "C<|im_end|>" in read and "user\nD<" in read, read

    # what it refuses, with a reason in the right place
    hello = [{"role": "user", "content": "Hello"}]
    for want, body in ((404, {"model": "gpt-9", "messages": hello}), (400, {"model": MODEL}), (400, {"model": MODEL, "messages": []}),
                       (400, {"model": MODEL, "messages": hello, "n": 2}), (400, {"model": MODEL, "messages": hello, "tools": [{"type": "function"}]}),
                       (400, {"model": MODEL, "messages": hello, "temperature": 9}), (400, {"model": MODEL, "messages": hello, "stop": ["a"] * 5}),
                       (400, {"model": MODEL, "messages": [*hello, {"role": "assistant", "content": "Hi"}]}),
                       (400, {"model": MODEL, "messages": hello, "max_tokens": 5000}), (400, {"model": MODEL, "messages": hello, "max_tokens": 5000, "stream": True}),
                       (400, {"model": MODEL, "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "x"}}]}]})):
        status, out, _ = await ask(**body)
        assert status == want and json.loads(out)["error"]["message"], (status, out)
    t0 = time.perf_counter()
    assert (await ask(model=MODEL, messages=[{"role": "user", "content": "word " * 200_000}]))[0] == 400
    assert time.perf_counter() - t0 < 0.5, "a text too long is not even read"
    last, huge = v.requests[0], "word " * 5_000_000
    for path, body in (("/v1/chat/completions", {"model": MODEL, "messages": [{"role": "user", "content": huge}]}), ("/api/generate", {"prompt": huge})):
        try:
            assert (await ask(path, **body))[0] == 413
        except (urllib.error.URLError, ConnectionError):
            pass  # it closed the door before the end
    async with websockets.connect(f"ws://127.0.0.1:{port}/api/generate") as ws:
        await ws.send(json.dumps({"prompt": huge[:api.LARGEST + 1]}))
        assert "too large" in await ws.recv()
    assert v.requests[0] is last, "none of them reached the network"

    # ---- decisions: one pass, nothing written, paid for the reading ----
    token = lambda t: v.router.tok.encode(t, start=False)[0]
    device.finds, owed = {token("B"): .6, token(" C"): .2, token(" B"): .1, token("The"): .1}, score.earned
    questions = {"route": {"type": "choice", "instructions": "Which team?", "criteria": {"billing": None, "shipping": "parcels", "technical": None}},
                 "angry": {"type": "noul", "instructions": "Is the customer angry?"},
                 "urgency": {"type": "score", "instructions": "How urgent?", "criteria": ["can wait", "today", "now"]}}
    status, out, _ = await ask("/v1/systemone", state={"message": "I was charged twice."}, questions=questions)
    got = json.loads(out)
    route, angry, urgency = got["answers"]["route"], got["answers"]["angry"], got["answers"]["urgency"]
    close = lambda a, b: abs(a - b) < 1e-3
    assert status == 200 and route["choice"] == "shipping" and close(route["probabilities"]["shipping"], 7 / 9) and close(route["confidence"], 2 / 3), out
    assert close(route["label_mass"], .9) and close(angry["noul"], 0) and close(urgency["score"], 11 / 9) and urgency["legend"]["2"] == "now", out
    read = v.router.tok.decode(device.read)
    assert '{"message": "I was charged twice."}' in read and "How urgent?\n\nA. can wait\nB. today\nC. now\n\nAnswer with one letter.<" in read, read
    await asyncio.sleep(0.05)
    assert got["usage"]["output_tokens"] == 0 and close(score.earned - owed, got["usage"]["input_tokens"] / READ_PAID * (24 + 16)), (score.earned, owed)
    for wrong in ({}, {"q": {"type": "choice", "instructions": "?", "criteria": {"only": None}}}, {"q": {"type": "score", "instructions": "?"}},
                  {"q": {"type": "box", "instructions": "?"}}, {str(i): questions["angry"] for i in range(api.AT_ONCE + 1)}):
        assert (await ask("/v1/systemone", state="x", questions=wrong))[0] == 400, wrong
    assert (await ask("/v1/systemone", state="x", questions=questions, images=["data:"]))[0] == 400
    assert (await ask("/v1/systemone", model="gpt-9", state="x", questions=questions))[0] == 404
    device.finds = {}

    # ---- receipts ----
    get = lambda path: asyncio.to_thread(lambda: urllib.request.urlopen(f"http://127.0.0.1:{port}{path}").read())
    question = [{"role": "user", "content": "Où est le phare ?"}]
    r = json.loads((await ask(model=MODEL, messages=question))[1])
    told = json.loads(await get(f"/v1/receipts/{r['id']}"))
    assert (told["question_sha256"], told["answer_sha256"]) == (digest(question), hashlib.sha256(TEXT.encode()).hexdigest()) and told["status"] == "answered", told
    assert told["tokens"] == {"read": r["usage"]["prompt_tokens"], "written": n} and [(m["uid"], m["layers"], m["check"]) for m in told["machines"]] == [(1, [0, 24], None)], told
    assert told["weights"].endswith("Qwen3.5-0.8B-Q8_0.gguf") and TEXT[:9] not in json.dumps(told) and "phare" not in json.dumps(told)
    signature, signer = bytes.fromhex(told.pop("signature")), Keypair(ss58_address=told["validator"])
    assert signer.verify(canon(told), signature) and not signer.verify(canon(told | {"model": "another"}), signature)
    assert (await ask("/v1/receipts/chatcmpl-0"))[0] == (await ask(f"/v1/receipts/{r['id']}/0"))[0] == 404
    # an answer checked for who asks: whoever they are, it brings nothing to the machine, but to be caught
    weights = Path(tempfile.mkdtemp()) / "weights.gguf"
    weights.write_bytes(b"weights")
    receipts.gguf_path, checking, verdict = lambda *a: str(weights), asyncio.create_task(v.receipts.loop()), (True, "within 1 %", {})
    v.ref_lock, v.audit_pool, v.replan, v.events, v.scores_file = asyncio.Lock(), ThreadPoolExecutor(1), asyncio.Event(), deque(), None
    v.auditor, v.totals["caught"], v.a.ban = Namespace(replay=lambda *work: verdict), 0, 600

    async def checked(**more):
        status, out, _ = await ask(model=MODEL, messages=question, check=True, **more)
        while (told := json.loads(await get(f"/v1/receipts/{json.loads(out)['id']}")))["status"] == "checking":
            await asyncio.sleep(0.01)
        return told
    await asyncio.sleep(0.05)
    before, kept, looked = (score.released, score.work, score.made, score.streak, score.audits_ok, score.doubt), v.records.no, score.sample
    told = await checked()
    got = told["machines"][0]["check"]
    assert told["status"] == "checked" and got["verdict"] == "pass" and told["weights_sha256"] == [hashlib.sha256(b"weights").hexdigest()], told
    work = await get(f"/v1/receipts/{told['id']}/0")
    assert hashlib.sha256(work).hexdigest() == got["work_sha256"] and unpack_work(work)[2][0][1].tolist() == device.read.tolist()
    verdict = False, "a little off", {"light": True}
    assert (await checked())["machines"][0]["check"]["verdict"] == "doubt" and not score.banned, "a text can be unlucky: nothing happens to the machine"
    assert before == (score.released, score.work, score.made, score.streak, score.audits_ok, score.doubt) and v.records.no == kept and score.sample, looked
    status, out, _ = await ask("/v1/systemone", state="x", questions={"angry": questions["angry"]}, check=True)
    ids, answers = json.loads(out)["receipts"], json.loads(out)["answers"]
    told = json.loads(await get(f"/v1/receipts/{ids['angry']}"))
    assert told["question_sha256"] == digest({"state": "x", "question": questions["angry"]}) and told["answer_sha256"] == hashlib.sha256(canon(answers["angry"])).hexdigest()
    while v.receipts.due:
        await asyncio.sleep(0.01)
    # too many at once; one that nobody waits for; and what a check costs
    await v.ref_lock.acquire()
    many = [(await ask(model=MODEL, messages=question, check=True))[0] for _ in range(receipts.WAITING + 3)]
    assert many.count(503) in (2, 3) and many.count(200) == len(many) - many.count(503) and (await ask(model=MODEL, messages=question))[0] == 200, many
    v.ref_lock.release()
    while v.receipts.due:
        await asyncio.sleep(0.01)
    v.limits.clients.clear()
    for check in False, True:
        await ask(headers=VISITOR, model=MODEL, messages=question, check=check)
    (_, left), once = v.limits.left(VISITOR["cf-connecting-ip"]), r["usage"]["total_tokens"] + 1
    assert api.TOKENS - 3 * once <= left < api.TOKENS - 3 * once + api.TOKENS_S * 5, (left, once)
    v.limits.clients.clear()
    verdict = False, "nothing was computed", {}
    assert (await checked())["machines"][0]["check"]["verdict"] == "fail" and score.banned and device.role == "banned" and v.totals["caught"] == 1
    device.role, score.banned_until, score.audits_failed, score.streak = "serve", 0.0, 0, PROBATION

    # ---- paid for in gamma: the official library signs, the chain says what was spent (here, we do) ----
    customer, body = Keypair.create_from_uri("//customer"), {"model": MODEL, "messages": question}

    async def paid(who=customer, to=v.hotkey, again=None, **more) -> tuple[int, dict, dict]:
        raw = json.dumps(body | more).encode()
        h = again or bt.http_auth.sign(who, body=raw, method="POST", path="/v1/chat/completions", receiver_ss58=to)

        def post():
            try:
                with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", raw, {**VISITOR, "content-type": "application/json", **h})) as a:
                    return a.status, json.load(a), h
            except urllib.error.HTTPError as e:
                return e.code, json.load(e), h
        return await asyncio.to_thread(post)
    balance = lambda: asyncio.to_thread(lambda: json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/balance?hotkey={customer.ss58_address}")))
    code, out, _ = await paid()
    assert code == 200 and json.loads(await get(f"/v1/receipts/{out['id']}"))["paid"] is None, "nothing spent here: the free share, as for everybody"
    v.limits.clients[VISITOR["cf-connecting-ip"]] = 0, -1e6, time.time()
    assert (await paid())[0] == 429
    v.credits.spent[customer.ss58_address] = 2000  # billionths of a dollar
    code, out, headers = await paid()
    use, told = out["usage"], json.loads(await get(f"/v1/receipts/{out['id']}"))
    price = round((use["prompt_tokens"] * 0.01 + use["completion_tokens"] * 0.04) * 1000)
    assert code == 200 and price > 300 and told["paid"] == {"hotkey": customer.ss58_address, "gamma": receipts.gamma(price)}, (told, price)
    assert v.limits.left(customer.ss58_address) == (0, api.TOKENS) and v.credits.used == {customer.ss58_address: price}
    assert (await paid(again=headers))[0] == (await paid(to=customer.ss58_address))[0] == 401 and v.credits.left(customer.ss58_address) == 2000 - price, "said twice, or to another"
    assert (await balance()) == {"hotkey": customer.ss58_address, "credited_usd": "0.000002", "used_usd": receipts.gamma(price), "remaining_usd": receipts.gamma(2000 - price)}
    # a check costs as much again; one that a machine fails gives everything back
    v.credits.spent[customer.ss58_address] = 10_000
    for verdict, due in ((True, "", {}), 2 * price), ((False, "nothing was computed", {}), 0):
        before = v.credits.left(customer.ss58_address)
        code, out, _ = await paid(check=True)
        while (told := json.loads(await get(f"/v1/receipts/{out['id']}")))["status"] == "checking":
            await asyncio.sleep(0.01)
        assert told["paid"]["gamma"] == receipts.gamma(due) and before - v.credits.left(customer.ss58_address) == due, (told, due)
        device.role, score.banned_until, score.audits_failed, score.streak = "serve", 0.0, 0, PROBATION
    v.credits.used[customer.ss58_address] = 10_000
    assert (await paid())[0] == 429, "all of it is used"
    v.credits.used[customer.ss58_address] = 0
    works, before = v.router.generate, v.credits.left(customer.ss58_address)

    async def fails(req, on, **_):
        on("token", text="a", detail=[], n=1, made=1)
        raise RuntimeError("the line is lost")
    v.router.generate = fails
    assert (await paid())[0] == 500 and v.credits.left(customer.ss58_address) == before and v.limits.left(customer.ss58_address) == (0, api.TOKENS), "the network failed"
    v.router.generate = works
    checking.cancel()
    v.limits.clients.clear()

    # ---- the limits ----
    device.pause = 0.05
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(api.AT_ONCE + 3))  # a computer with 4 cores would only ask 8 at once
    many = await asyncio.gather(*(ask(headers=VISITOR, model=MODEL, messages=hello) for _ in range(api.AT_ONCE + 3)))
    refused = [(json.loads(out)["error"], headers) for status, out, headers in many if status == 429]
    assert len(refused) == 3 and all(e["code"] == "rate_limit_exceeded" and int(h["retry-after"]) > 0 for e, h in refused), many
    device.pause = 0.0
    busy, left = v.limits.left(VISITOR["cf-connecting-ip"])
    used = api.AT_ONCE * (r["usage"]["total_tokens"] + 1)  # the end of the answer is a token too, which nobody sees
    assert not busy and api.TOKENS - used <= left < api.TOKENS - used + 2 * api.AT_ONCE + api.TOKENS_S * 5, (left, used)
    v.limits.clients[VISITOR["cf-connecting-ip"]] = 0, -100.0, time.time()
    for path in ("/v1/chat/completions", "/api/generate"):
        status, out, headers = await ask(path, VISITOR, model=MODEL, messages=hello)
        assert status == 429 and headers["retry-after"] == "3", out
    async with websockets.connect(f"ws://127.0.0.1:{port}/api/generate", additional_headers=VISITOR) as ws:
        await ws.send(json.dumps({"prompt": "Hello"}))
        assert (await ws.recv()).startswith("error\n")
    assert (await ask(headers={"cf-connecting-ip": "203.0.113.8"}, model=MODEL, messages=hello))[0] == 200, "someone else"
    assert (await chat())["choices"], "the operator, on this computer"
    # a visitor picks neither the devices that answer, nor a run of the whole model here
    v.limits.clients.clear()
    lines, run = [], v.run_request

    async def reference(req):
        return {}
    v.reference, v.run_request = reference, lambda *a, want, **k: lines.append(want) or run(*a, want=want, **k)
    pick = {"prompt": "Hello", "line": [1], "compare": True}
    ours, theirs = [(await ask("/api/generate", who, **pick))[1] for who in ((), VISITOR)]
    assert lines == [[1], None] and "event: reference" in ours and "event: done" in theirs and "event: reference" not in theirs, lines
    # who is who: only a proxy on this computer can say it for others, and a home has many addresses
    who = lambda host, **h: api.client(Namespace(client=Namespace(host=host), headers={k.replace("_", "-"): x for k, x in h.items()}))
    assert who("127.0.0.1", cf_connecting_ip="198.51.100.1") == "198.51.100.1" and who("198.51.100.2", cf_connecting_ip="198.51.100.1") == "198.51.100.2"
    assert who("127.0.0.1", x_forwarded_for="10.9.9.9, 198.51.100.3") == "198.51.100.3" and who("::ffff:198.51.100.4") == "198.51.100.4"
    assert who("2001:db8:1:2::5") == who("2001:db8:1:2:ffff::9") != who("2001:db8:1:3::5")
    # nothing is kept of those who asked long ago
    full = api.Limits()
    full.clients = {f"old {i}": (0, 0.0, time.time() - 3600) for i in range(1000)}
    full.enter("new")
    assert list(full.clients) == ["new"]

    # ---- a miner who asks ----
    miner, other = Keypair.create_from_uri("//miner"), Keypair.create_from_uri("//other")
    asker = Device(v.router.tok)
    asker.uid, asker.hotkey, asker.name, asker.line, asker.role, asker.shard = 2, miner.ss58_address, "b", None, "standby", None
    v.router.workers.append(asker)
    mine = v.score(asker)

    def by(key):
        return {"authorization": f"Bearer {key}", **VISITOR}
    # what an audit clears gives half as many tokens; the same work in two pieces gives the same
    whole = 24 + 16
    for units_paid in (whole * 1000,), (whole * 250, whole * 750):
        mine.right = 0.0
        for u in units_paid:
            mine.add_right(u / whole * RIGHT)
        assert abs(mine.left() - 500) < 0.1
    mine.right_at -= WEEK_S
    assert abs(mine.left() - 500 / np.e) < 0.1, "it fades"
    mine.right, mine.right_at = 500.0, time.time()
    key = v.key(bt.http_auth.sign(miner, method="POST", path="/api/key", receiver_ss58=v.hotkey), b"")
    assert key["tokens"] in (499, 500)
    earned, paid, v.limits.clients = score.earned, mine.earned, {}
    status, out, _ = await ask(headers=by(key["key"]), model=MODEL, messages=hello)
    assert status == 200 and json.loads(out)["choices"][0]["message"]["content"] == TEXT, out
    await asyncio.sleep(0.05)
    used = json.loads(out)["usage"]
    assert abs(500 - mine.left() - used["completion_tokens"] - 1 - used["prompt_tokens"] / READ_PAID) < 1.5, (mine.left(), used)
    assert v.requests[0]["kind"] == "miner" and mine.earned == paid and abs(score.earned - earned - n * whole) <= whole, "who answers is paid as for a test"
    # nobody else sees what was asked, but the operator
    v.__dict__.update(dict.fromkeys(("netuid", "curve", "block", "my_uid", "manual", "last_audit", "weights_block")), auditing=False, started=0.0,
                      lines=[], events=[], uids={}, onchain={}, incentive={}, prof=model_profile(MODEL, "Q8_0"))
    v.a.__dict__.update(slots=8, quant="Q8_0", wire="int8")
    state = json.loads((await ask("/api/state", VISITOR))[1])["requests"]
    assert {r["prompt"] for r in state if r["kind"] != "validation"} == {"A private question"} and not any(r["text"] for r in state if r["kind"] != "validation")
    assert json.loads((await ask("/api/state"))[1])["requests"][0]["text"] == TEXT
    async with websockets.connect(f"ws://127.0.0.1:{port}/api/live", additional_headers=VISITOR) as live:
        await live.recv()
        await chat("My secret")
        heard = [await live.recv() for _ in range(25)]
        assert any(x.startswith("pulse") for x in heard) and not any("secret" in x or "lighthouse" in x for x in heard), heard
    # a user who arrives takes its place, when there is no other
    device.pause, v.router.testing = 0.05, True
    v.router.line_slots = lambda line: 1
    waits = asyncio.create_task(ask(headers=by(key["key"]), model=MODEL, messages=hello))
    while not (v.requests[0]["kind"] == "miner" and v.requests[0]["status"] == "running" and v.requests[0]["tokens"] >= 3):
        await asyncio.sleep(0.01)
    device.pause = 0.0
    assert (await chat())["choices"][0]["message"]["content"] == TEXT
    status, out, _ = await waits
    assert status == 200 and json.loads(out)["choices"][0]["finish_reason"] == "length" and len(json.loads(out)["choices"][0]["message"]["content"]) < len(TEXT), out
    del v.router.line_slots
    # what is refused: a key made up, too old, of a machine that left, that has nothing left, or caught cheating
    late = f"blin-{miner.ss58_address}-{int(time.time()) - 1}"
    for want, bad in (401, f"{key['key'][:-1]}{'0' if key['key'][-1] != '0' else '1'}"), (401, f"{late}-{v.seal(late)}"), (401, "blin-"), (401, "blin-x-y-z"), (401, "blin-é-1-é"), \
            (403, v.key(bt.http_auth.sign(other, method="POST", path="/api/key", receiver_ss58=v.hotkey), b"")["key"]):
        assert (await ask(headers=by(bad), model=MODEL, messages=hello))[0] == want, bad
    # the record of an audit is only for the other validators, and they say what they found
    v.records.add({"hotkey": "m", "l0": 0, "l1": 1, "status": "pass", "paid": 3.0}, (0, 1, [(0, np.arange(4, dtype=np.int32), "h", None, -1, "how it came")]))
    signed = lambda who, method="GET", body=b"": bt.http_auth.sign(who, body=body, method=method, path="/api/audits/1", receiver_ss58=v.hotkey)
    v.validators = {other.ss58_address}
    assert json.loads((await ask("/api/audits?since=0"))[1])["audits"][0]["paid"] == 3.0 and not json.loads((await ask("/api/audits?since=1"))[1])["audits"]
    assert [(await ask("/api/audits/1", h))[0] for h in ({}, signed(miner), signed(other))] == [401, 403, 200]
    _, _, ((pos, x, *_),) = unpack_work(await asyncio.to_thread(lambda: urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/audits/1", headers=signed(other))).read()))
    assert pos == 0 and x.tolist() == [0, 1, 2, 3]
    assert (await ask("/api/audits/1", signed(other, "POST", b'{"same": true}'), same=True))[0] == 200 and v.records.told()[0]["agreed"] == 1
    # it computes before it sees, and only then knows the payday of this hour
    there = lambda path, who=other, method="GET", body=b"": bt.http_auth.sign(who, body=body, method=method, path=path, receiver_ss58=v.hotkey)
    post = lambda path, body: asyncio.to_thread(lambda: urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{path}", body, headers=there(path, body=body, method="POST"))).read())
    get = lambda path: asyncio.to_thread(lambda: urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=there(path))).read())
    v.epoch_no, right = 8 * 5, np.ones((4, 32), np.float32)
    v.paydays.draw(v.epoch_no, {"m": 1.0, "n": 1.0})
    for i in range(3):
        v.records.add({"hotkey": "m", "l0": 0, "l1": 1, "status": "pass", "paid": 3.0}, (0, 1, [(0, np.arange(4, dtype=np.int32), "h", right, -1)]), (right, right * 0))
        path = f"/api/audits/{v.records.no}/question"
        assert json.loads(await get("/api/paydays")) == {"epoch": 40, "lacks": 3 - i, "factors": {}}
        assert (await ask(path))[0] == (await ask("/api/paydays"))[0] == 401 and (await ask(path, there(path, miner)))[0] == (await ask("/api/paydays", there("/api/paydays", miner)))[0] == 403
        assert unpack_work(await get(path))[2][0][1].tolist() == [0, 1, 2, 3] and len(unpack_work(await get(path))[2][0]) == 2
        assert unpack_work(await post(path, frame([right])))[0] is True and unpack_work(await post(path, frame([right])))[0] is False
    days = json.loads(await get("/api/paydays"))
    assert days["lacks"] == 0 and days["factors"] == v.paydays.now(40) and days["factors"].keys() == {"m", "n"}
    assert "factors" not in (await ask("/api/state"))[1]
    v.validators = set()
    for headers in {}, bt.http_auth.sign(miner, method="POST", path="/api/key", receiver_ss58=other.ss58_address), bt.http_auth.sign(miner, method="POST", path="/ws", receiver_ss58=v.hotkey):
        assert (await ask("/api/key", headers, x=1))[0] == 401
    mine.right = 0.5
    assert (await ask(headers=by(key["key"]), model=MODEL, messages=hello))[0] == 429
    v.router.testing, mine.right = False, 500.0
    assert (await ask(headers=by(key["key"]), model=MODEL, messages=hello))[0] == 503, "its places are for users"
    v.router.testing = True
    v.router.workers.remove(asker)
    v.limits.clients.clear()

    # ---- clients that leave ----
    async def left(what):
        """The answer stops at once, its place is free, and the device is owed what it made."""
        device.pause, before, t0 = 0.05, score.pending, time.perf_counter()
        writer = await what()
        while not (v.requests and v.requests[0]["status"] == "running" and v.requests[0]["tokens"] >= 3):
            await asyncio.sleep(0.01)
        writer.close()
        t0 = time.perf_counter()
        while device.seqs:
            await asyncio.sleep(0.01)
            assert time.perf_counter() - t0 < 1, "the answer goes on for nobody"
        await asyncio.sleep(0.05)
        entry, device.pause = v.requests[0], 0.0
        assert entry["status"] == "stopped" and 3 <= entry["tokens"] < n and score.pending > before, entry

    async def http(path, **body):
        _, writer = await asyncio.open_connection("127.0.0.1", port)
        data = json.dumps(body).encode()
        writer.write(f"POST {path} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: {len(data)}\r\n\r\n".encode() + data)
        return writer

    async def ws():
        ws = await websockets.connect(f"ws://127.0.0.1:{port}/api/generate")
        await ws.send(json.dumps({"prompt": "Hello"}))
        return ws.transport
    await left(lambda: http("/v1/chat/completions", model=MODEL, messages=hello, stream=True))
    await left(lambda: http("/v1/chat/completions", model=MODEL, messages=hello))
    await left(lambda: http("/api/generate", prompt="Hello"))
    await left(ws)
    waiting = len(v.receipts.all)
    await left(lambda: http("/v1/chat/completions", model=MODEL, messages=hello, stream=True, check=True))
    assert len(v.receipts.all) == waiting and not v.receipts.due and not device.due, "no receipt for an answer that nobody has"

    server.should_exit = True
    await serving
    print("ok")


if __name__ == "__main__":
    asyncio.run(main())
