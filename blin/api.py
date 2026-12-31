"""What the clients of the network use: the format of OpenAI's API, which most programs already speak, and a limit for each
client, whatever way it asks.

    curl https://VALIDATOR/v1/chat/completions -H 'content-type: application/json' \
        -d '{"model": "qwen3.5-0.8b", "messages": [{"role": "user", "content": "Hello!"}]}'
"""
import ipaddress
import json
import math
import time
from collections.abc import Callable
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.requests import HTTPConnection

from blin.council import canon, digest

LARGEST = 1 << 20  # bytes of a request: far more than the longest question
AT_ONCE = 8  # answers a client may be waiting for
TOKENS, TOKENS_S = 12_000, 50  # tokens it may use in one go, its questions included, and how many it gets back in a second
LETTERS = "ABCDEFGHIJ"
MOST = len(LETTERS)  # options of a decision: the last device of a line tells its 20 likeliest words, twice as many
# parameters of OpenAI's that would change the answer, and that this network cannot follow
CANNOT = ("tools", "functions", "response_format", "logprobs", "logit_bias", "frequency_penalty", "presence_penalty", "audio",
          "web_search_options")


class Small:
    """Refuses what is too large to be a question, before it is read: to parse it would stop the whole network for a moment."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        got = 0

        async def counted():
            nonlocal got
            part = await receive()
            got += len(part.get("body", b""))
            if got > LARGEST:
                raise HTTPException(413, "this request is too large")
            return part
        await self.app(scope, counted if scope["type"] == "http" else receive, send)


class Limits:
    """What each client has left. A client is an address: a key would cost nothing to make up."""

    def __init__(self):
        self.clients: dict[str, tuple[int, float, float]] = {}  # answers at work, tokens left, at that time

    def left(self, who: str) -> tuple[int, float]:
        busy, tokens, t = self.clients.get(who, (0, TOKENS, 0.0))
        return busy, min(tokens + (time.time() - t) * TOKENS_S, TOKENS)

    def enter(self, who: str):
        """Refuses the one who asks too much."""
        while self.clients and self.left(old := next(iter(self.clients))) == (0, TOKENS):  # nothing left to remember of it
            del self.clients[old]
        busy, tokens = self.left(who)
        if busy >= AT_ONCE:
            raise HTTPException(429, f"{AT_ONCE} answers at once for each client: wait for one to end", {"Retry-After": "2"})
        if tokens <= 0:
            s = math.ceil(-tokens / TOKENS_S) + 1
            raise HTTPException(429, f"you used your share of the network: wait {s} s", {"Retry-After": str(s)})
        self.clients.pop(who, None)  # the last ones to ask are at the end
        self.clients[who] = busy + 1, tokens, time.time()

    def leave(self, who: str, used: int):
        busy, tokens = self.left(who)
        self.clients[who] = busy - 1, tokens - used, time.time()


def address(r: HTTPConnection) -> str:
    """Where a connection comes from. A proxy on this computer (the tunnel) says it for others, nobody else can."""
    host = r.client.host if r.client else ""
    if host in ("127.0.0.1", "::1"):
        host = r.headers.get("cf-connecting-ip") or r.headers.get("x-forwarded-for", host).split(",")[-1].strip()
    return host


def client(r: HTTPConnection) -> str:
    """Who a request comes from."""
    host = address(r)
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host[:64]
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return str(ip) if ip.version == 4 else str(ipaddress.ip_network((ip, 64), strict=False))  # a home has all of these


class Part(BaseModel):
    type: Literal["text"]
    text: str


class ChatMessage(BaseModel):
    role: Literal["system", "developer", "user", "assistant"]
    content: str | list[Part]


class ChatRequest(BaseModel):
    """A request to /v1/chat/completions. The parameters that we do not know change nothing to the answer: they are ignored."""
    model_config = ConfigDict(extra="allow")
    model: str
    messages: list[ChatMessage] = Field(min_length=1)
    max_completion_tokens: int | None = None
    max_tokens: int | None = None
    temperature: float | None = None
    top_p: float | None = None
    stop: str | list[str] | None = None
    seed: int | None = None
    n: int | None = None
    stream: bool | None = None
    stream_options: dict | None = None
    check: bool = Field(False, description="Compute one layer of every machine again for this answer. The verdicts are in its receipt")  # ours, blin/receipts.py

    def question(self) -> dict:
        """The same request for blin/router.py."""
        asked = [k for k in CANNOT if (v := (self.model_extra or {}).get(k)) and v != {"type": "text"}] + ["n"] * ((self.n or 1) != 1)
        if asked:
            raise HTTPException(400, f"this network cannot follow {', '.join(asked)}")
        talk = []
        for m in self.messages:
            role = "system" if m.role == "developer" else m.role
            text = m.content if isinstance(m.content, str) else "".join(p.text for p in m.content)
            if talk and talk[-1]["role"] == role:
                talk[-1]["content"] += "\n\n" + text
            else:
                talk.append({"role": role, "content": text})
        either = lambda *values: next((v for v in values if v is not None), None)
        return {"messages": talk, "max_tokens": either(self.max_completion_tokens, self.max_tokens), "seed": self.seed,
                "temperature": either(self.temperature, 1.0), "top_p": either(self.top_p, 1.0),
                "stop": [self.stop] if isinstance(self.stop, str) else self.stop or []}


class Question(BaseModel):
    type: Literal["choice", "score", "noul"]
    instructions: Any
    criteria: dict[str, Any] | list[Any] | None = None

    def options(self) -> dict[str, Any]:
        """The possible answers, and what each one means."""
        of = self.criteria
        if self.type == "noul" and (of is None or isinstance(of, dict) and set(of) <= {"true", "false"}):
            return {"true": "Yes", "false": "No"} | {k: f"{'Yes' if k == 'true' else 'No'}: {written(v)}" for k, v in (of or {}).items() if v}
        if self.type == "score" and isinstance(of, list) and 2 <= len(of) <= MOST:
            return {str(i): v for i, v in enumerate(of)}
        if self.type == "choice" and isinstance(of, dict) and 2 <= len(of) <= MOST:
            return {k: f"{k}: {written(v)}" if v else k for k, v in of.items()}
        raise HTTPException(400, f"criteria: 2 to {MOST} named options for a choice, a list of 2 to {MOST} levels for a score, "
                                 "nothing or what true and false mean for a noul")

    def answer(self, p: list[float]) -> dict:
        """What TypeSafe's API says of an answer, from how likely the model finds each option."""
        names, n = list(self.options()), len(p)
        mass = sum(p)
        p = [v / mass for v in p] if mass else [1 / n] * n
        by, best, more = {k: round(v, 6) for k, v in zip(names, p)}, max(range(n), key=p.__getitem__), {"label_mass": round(mass, 6)}
        if self.type == "noul":
            return {"type": "noul", "noul": by["true"], **more}
        if self.type == "choice":
            return {"type": "choice", "choice": names[best], "probabilities": by, "confidence": round((p[best] - 1 / n) / (1 - 1 / n), 6), **more}
        far = sum(v * abs(i - best) for i, v in enumerate(p)) / (sum(abs(i - (n - 1) / 2) for i in range(n)) / n)
        return {"type": "score", "score": round(sum(i * v for i, v in enumerate(p)), 6), "legend": self.options(), "probabilities": by,
                "confidence": round(max(1 - far, 0.0), 6), **more}


class Decisions(BaseModel):
    """A request to /v1/systemone, the format of TypeSafe's API, which llama.cpp and vLLM speak too: questions about a text, whose
    answers are choices. The model reads and writes nothing: it goes through the line once."""
    model_config = ConfigDict(extra="allow")
    model: str | None = None
    state: str | dict | list
    questions: dict[str, Question] = Field(min_length=1, max_length=AT_ONCE)
    check: bool = False

    def asked(self, q: Question) -> dict:
        lines = [f"{letter}. {written(v)}" for letter, v in zip(LETTERS, q.options().values())]
        text = "\n".join([written(self.state), "", written(q.instructions), "", *lines, "", "Answer with one letter."])
        return {"messages": [{"role": "user", "content": text}], "options": list(LETTERS[:len(lines)])}


def written(v) -> str:
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)


def error(status: int, message: str) -> dict:
    kind = "server_error" if status >= 500 else "rate_limit_error" if status == 429 else "invalid_request_error"
    return {"error": {"message": message, "type": kind, "param": None,
                      "code": {404: "model_not_found", 429: "rate_limit_exceeded"}.get(status)}}


async def nobody(r: Request) -> str | None:
    return None


def add(app: FastAPI, model: str, answer: Callable, others: Callable = dict, asleep: Callable = dict, wanted: Callable = lambda name: None, pays: Callable = nobody):
    """The routes. answer(question, request, digest of what was asked, check, who pays) starts an answer: it returns a queue of what happens to it,
    its receipt first, or raises. others(): the models that run elsewhere, and where. asleep(): those that wake up when enough machines are there, and
    the memory they take, in MiB; wanted(name): somebody asks for one of them. pays(request): the hotkey that pays for it, if one does."""
    app.add_middleware(Small)

    @app.get("/v1/models")
    def models():
        awake, rest = others(), asleep()
        return {"object": "list", "data": [{"id": m, "object": "model", "created": 0, "owned_by": "blin", "status": "awake" if m in (model, *awake) else "asleep",
                                            **({"wakes_at_gib": round(rest[m] / 1024)} if m in rest else {})} for m in (model, *awake, *rest)]}

    @app.exception_handler(ValidationError)
    async def malformed(_, e: ValidationError):
        why = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}".removeprefix(": ") for x in e.errors()[:3])
        return JSONResponse(error(400, why), 400)

    def refused(e: HTTPException):
        return JSONResponse(error(e.status_code, e.detail), e.status_code, e.headers)

    def runs(asked: str, r: Request):
        if asked != model:
            if url := others().get(asked):
                raise HTTPException(307, f"this model runs at {url}", {"Location": url + r.url.path})
            if asked in (rest := asleep()):
                wanted(asked)
                raise HTTPException(503, f"{asked} sleeps: it wakes up by itself as soon as {rest[asked] / 1024:,.0f} GiB of machines are free for it", {"Retry-After": "600"})
            raise HTTPException(404, f"the model {asked!r} does not exist here: this network runs {', '.join((model, *others()))}")

    @app.post("/v1/systemone")
    async def decide(r: Request):
        ask, raw = Decisions.model_validate_json(await r.body()), json.loads(await r.body())
        try:
            runs(ask.model or model, r)
            if any((ask.model_extra or {}).get(k) for k in ("files", "images", "audio")):
                raise HTTPException(400, "this network reads text only")
            asked = [(ask.asked(q), digest({"state": raw["state"], "question": raw["questions"][k]})) for k, q in ask.questions.items()]
            payer = await pays(r)
            waits = [answer(q, r, what, ask.check, payer) for q, what in asked]  # all at once: none depends on the others
        except HTTPException as e:
            return refused(e)
        found, receipts = [], [q.get_nowait()[1] for q in waits]
        for q in waits:
            while (what := await q.get() or ("error", {"status": 499, "message": "nobody waits for the answer any more"}))[0] not in ("done", "error"):
                pass
            if what[0] == "error":
                return JSONResponse(error(what[1]["status"], what[1]["message"]), what[1]["status"])
            found.append(what[1])
        answers = {k: q.answer(d["options"]) for (k, q), d in zip(ask.questions.items(), found)}
        for receipt, a, d in zip(receipts, answers.values(), found):
            receipt.close(canon(a), d["prompt_tokens"], 0)
        return {"model": model, "answers": answers, "receipts": {k: receipt.id for k, receipt in zip(answers, receipts)},
                "usage": {"input_tokens": sum(d["prompt_tokens"] for d in found), "output_tokens": 0}}

    @app.post("/v1/chat/completions")
    async def chat(r: Request):
        ask = ChatRequest.model_validate_json(await r.body())
        try:
            runs(ask.model, r)
            q = answer(ask.question(), r, digest(json.loads(await r.body())["messages"]), ask.check, await pays(r))
        except HTTPException as e:
            return refused(e)
        receipt = q.get_nowait()[1]
        async def told():
            return await q.get() or ("error", {"status": 499, "message": "nobody waits for the answer any more"})
        kind, d = await told()
        while kind not in ("done", "error") and not (ask.stream and kind == "token"):  # until then a refusal has its own status
            kind, d = await told()
        if kind == "error":
            return JSONResponse(error(d["status"], d["message"]), d["status"])
        head = {"id": receipt.id, "created": receipt.t, "model": model}
        close = lambda res: receipt.close(res["text"].encode(), res["prompt_tokens"], res["tokens"])
        end = lambda res: "length" if res["cut"] else "stop"
        usage = lambda res: {"prompt_tokens": res["prompt_tokens"], "completion_tokens": res["tokens"],
                             "total_tokens": res["prompt_tokens"] + res["tokens"],
                             "prompt_tokens_details": {"cached_tokens": res["cached_tokens"]}}
        if not ask.stream:
            close(d)
            return {**head, "object": "chat.completion", "usage": usage(d), "choices": [
                {"index": 0, "message": {"role": "assistant", "content": d["text"], "refusal": None}, "logprobs": None, "finish_reason": end(d)}]}
        counted = bool((ask.stream_options or {}).get("include_usage"))
        line = lambda x: f"data: {json.dumps(x, ensure_ascii=False)}\n\n"

        def chunk(delta: dict | None, finish: str | None = None, **more) -> str:
            choices = [] if delta is None else [{"index": 0, "delta": delta, "logprobs": None, "finish_reason": finish}]
            return line({**head, "object": "chat.completion.chunk", "choices": choices} | ({"usage": None} if counted else {}) | more)

        async def chunks(kind, d):
            yield chunk({"role": "assistant", "content": ""})
            sent = 0
            while kind != "done":
                if kind == "error":
                    yield line(error(d["status"], d["message"]))
                    return
                if kind == "token" and d["text"]:
                    sent += len(d["text"])
                    yield chunk({"content": d["text"]})
                kind, d = await told()
            close(d)
            if d["text"][sent:]:  # the end of an answer waits, if it may be the beginning of something else
                yield chunk({"content": d["text"][sent:]})
            yield chunk({}, end(d))
            if counted:
                yield chunk(None, usage=usage(d))
            yield "data: [DONE]\n\n"
        return StreamingResponse(chunks(kind, d), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
