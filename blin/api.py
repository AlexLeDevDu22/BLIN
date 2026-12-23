"""What the clients of the network use: the format of OpenAI's API, which most programs already speak, and a limit for each
client, whatever way it asks.

    curl https://VALIDATOR/v1/chat/completions -H 'content-type: application/json' \
        -d '{"model": "qwen3.5-0.8b", "messages": [{"role": "user", "content": "Hello!"}]}'
"""
import ipaddress
import json
import math
import time
import uuid
from collections.abc import Callable
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.requests import HTTPConnection

LARGEST = 1 << 20  # bytes of a request: far more than the longest question
AT_ONCE = 8  # answers a client may be waiting for
TOKENS, TOKENS_S = 12_000, 50  # tokens it may use in one go, its questions included, and how many it gets back in a second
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


def error(status: int, message: str) -> dict:
    kind = "server_error" if status >= 500 else "rate_limit_error" if status == 429 else "invalid_request_error"
    return {"error": {"message": message, "type": kind, "param": None,
                      "code": {404: "model_not_found", 429: "rate_limit_exceeded"}.get(status)}}


def add(app: FastAPI, model: str, answer: Callable):
    """The routes. answer(question, request) starts an answer: it returns a queue of what happens to it, or raises."""
    app.add_middleware(Small)

    @app.get("/v1/models")
    def models():
        return {"object": "list", "data": [{"id": model, "object": "model", "created": 0, "owned_by": "blin"}]}

    @app.post("/v1/chat/completions")
    async def chat(r: Request):
        try:
            ask = ChatRequest.model_validate_json(await r.body())
            if ask.model != model:
                raise HTTPException(404, f"the model {ask.model!r} does not exist here: this network runs {model!r}")
            q = answer(ask.question(), r)
        except ValidationError as e:
            why = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}".removeprefix(": ") for x in e.errors()[:3])
            return JSONResponse(error(400, why), 400)
        except HTTPException as e:
            return JSONResponse(error(e.status_code, e.detail), e.status_code, e.headers)
        async def told():
            return await q.get() or ("error", {"status": 499, "message": "nobody waits for the answer any more"})
        kind, d = await told()
        while kind not in ("done", "error") and not (ask.stream and kind == "token"):  # until then a refusal has its own status
            kind, d = await told()
        if kind == "error":
            return JSONResponse(error(d["status"], d["message"]), d["status"])
        head = {"id": f"chatcmpl-{uuid.uuid4().hex}", "created": int(time.time()), "model": model}
        end = lambda res: "length" if res["cut"] else "stop"
        usage = lambda res: {"prompt_tokens": res["prompt_tokens"], "completion_tokens": res["tokens"],
                             "total_tokens": res["prompt_tokens"] + res["tokens"],
                             "prompt_tokens_details": {"cached_tokens": res["cached_tokens"]}}
        if not ask.stream:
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
            if d["text"][sent:]:  # the end of an answer waits, if it may be the beginning of something else
                yield chunk({"content": d["text"][sent:]})
            yield chunk({}, end(d))
            if counted:
                yield chunk(None, usage=usage(d))
            yield "data: [DONE]\n\n"
        return StreamingResponse(chunks(kind, d), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
