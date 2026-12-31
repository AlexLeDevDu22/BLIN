"""This validator as a service of Bittensor (https://www.bittensor.com/docs/guides/services): any program finds it on the chain, reads what it offers, and
pays in gamma. There is no account to open and no card: a wallet signs the requests.

    GET /v1/service.json               the document whose address the owner of the subnet writes on the chain
    GET /v1/openapi.json               its operations and their prices
    GET /v1/balance?hotkey=...         what a hotkey still has here

A customer buys alpha of the subnet and burns it: each dollar of it makes one gamma. Its hotkey spends some at this validator, which the chain writes
down, and signs its requests (btauth/1). What its answers cost is counted here and taken from what it spent. The validator receives nothing on the
chain: the alpha is gone, for the good of all those who hold some, whom the subnet pays in alpha: the miners first.

Without gamma, everybody has a free share (blin/api.py, Limits). An answer that fails its check costs nothing (blin/receipts.py)."""
import contextlib
import json

import bittensor as bt
from bittensor._generated import storage
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic.json_schema import models_json_schema

from blin import api
from blin.receipts import Receipt, gamma
from blin.weights import MODELS, title

SR25519 = 1  # how the hotkeys of customers sign
ANYWHERE = {"Access-Control-Allow-Origin": "*"}  # web pages that list services read these three


class Credits:
    """What the customers of this validator spent here, and used."""

    def __init__(self, v):
        self.v, self.spent = v, {}  # by each hotkey, in all: the chain says it
        # shortcut: written whole at each answer that is paid for; a database from thousands of customers
        self.file = v.scores_file and v.scores_file.with_name(v.scores_file.name.replace("scores", "gamma"))
        self.used: dict[str, int] = json.loads(self.file.read_text()) if self.file and self.file.exists() else {}

    async def read(self, client):
        """At a finalised block, all of them at once: however many ask, the chain is read as often."""
        with contextlib.suppress(Exception):  # a chain without gamma, or that does not answer: what we knew still holds
            then = await client.at(await client.finalized_block())
            self.spent = dict(await then.query_map(storage.SubtensorModule.GammaSpent, [self.v.netuid, self.v.hotkey]))

    def left(self, who: str) -> int:
        return self.spent.get(who, 0) - self.used.get(who, 0)

    def settle(self, r: Receipt):
        """Takes the price of an answer, or gives it back if a machine failed its check."""
        if r.payer and r.paid != (due := 0 if any((m["check"] or {}).get("verdict") == "fail" for m in r.machines) else r.price):
            self.used[r.payer], r.paid = self.used.get(r.payer, 0) + due - r.paid, due
            if self.file:
                new = self.file.with_suffix(".new")
                new.write_text(json.dumps(self.used))
                new.replace(self.file)

    async def payer(self, r: Request) -> str | None:
        """The hotkey that pays for a request, if it is signed and has something left here."""
        if bt.http_auth.HEADER_SIGNATURE not in r.headers:
            return None
        try:
            who = bt.http_auth.verify(r.headers, await r.body(), method=r.method, path=r.url.path + f"?{r.url.query}" * bool(r.url.query),
                                      self_hotkey_ss58=self.v.hotkey, expected_crypto_type=SR25519).hotkey_ss58
        except bt.http_auth.AuthError as e:
            raise HTTPException(401, f"authentication failed: {e}") from e
        return who if self.left(who) > 0 else None


def price(v) -> tuple[float, float] | None:
    """Dollars for a million tokens read, and written. None: this model is not for sale here."""
    # shortcut: a relay on another computer takes no gamma, or the same one would be spent twice; when it tells the main validator what it sells
    return MODELS.get(v.a.model, {}).get("price") if v.parent or not v.a.main else None


def cost(v, read: int, written: int, check: bool) -> int:
    """Of an answer, in billionths of a gamma. With a check, at worst all of it is computed again."""
    each = price(v)
    return round((read * each[0] + written * each[1]) * 1000) * (1 + check)


def document(v) -> dict:
    return {"version": 1, "name": "BLIN",
            "description": "Large open models, each run by many small machines, over an OpenAI-compatible API. Every answer has a signed receipt: which weights, which "
                           "machines, and on demand one layer of each of them computed again.",
            "publishers": [{"netuid": v.netuid, "hotkey": v.hotkey}],
            "services": [{"type": "openapi", "endpoint": "/v1/openapi.json"}],
            "payments": [{"type": "gamma", "signature": "btauth/1", "balance": "/v1/balance"}],
            "docs": "https://blin.garinio.com/docs/"}


def spec(v) -> dict:
    signed, free = [{"btauth": []}, {}], []
    each = price(v)
    costs = f" {title(v.a.model)}: ${each[0]} for a million tokens read, ${each[1]} written, twice as much with `check`." if each else ""
    schemas = models_json_schema([(m, "validation") for m in (api.ChatRequest, api.Decisions)], ref_template="#/components/schemas/{model}")[1]["$defs"]

    def operation(id: str, summary: str, description: str, security: list, body: str | None = None, **more) -> dict:
        take = {"requestBody": {"required": True, "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{body}"}}}}} if body else {}
        return {"operationId": id, "summary": summary, "description": description, "security": security, **take, **more, "responses": {"200": {"description": summary}}}
    return {
        "openapi": "3.1.0", "info": {"title": "BLIN", "version": "1"}, "servers": [{"url": "/"}],
        "components": {"schemas": schemas, "securitySchemes": {"btauth": {"type": "apiKey", "in": "header", "name": bt.http_auth.HEADER_SIGNATURE}}},
        "paths": {
            "/v1/chat/completions": {"post": operation(
                "createChatCompletion", "Ask a model", "The format of OpenAI's API. The id of the answer is the id of its receipt. Free up to a share for each address, without a signature." + costs,
                signed, "ChatRequest")},
            "/v1/systemone": {"post": operation(
                "decide", "Have a model choose, score, or say yes or no", "Up to 8 questions about a text; each answer comes with the probability of every option." + costs, signed, "Decisions")},
            "/v1/receipts/{id}": {"get": operation(
                "getReceipt", "The signed receipt of an answer", "The weights and their SHA-256, the machines and their layers, the digests of the question and of the answer, and the "
                "result of the check if it was asked for.", free, parameters=[{"name": "id", "in": "path", "required": True, "schema": {"type": "string"}, "description": "id of the answer"}])},
            "/v1/models": {"get": operation("listModels", "The models, awake or asleep", "One that sleeps wakes up when enough machines are free for it.", free)}}}


def add(app: FastAPI, v):
    @app.get("/v1/service.json")
    def service():
        return JSONResponse(document(v), headers=ANYWHERE)

    @app.get("/v1/openapi.json")
    def operations():
        return JSONResponse(spec(v), headers=ANYWHERE)

    @app.get("/v1/balance")
    def balance(hotkey: str):
        spent, used = v.credits.spent.get(hotkey, 0), v.credits.used.get(hotkey, 0)
        return JSONResponse({"hotkey": hotkey, "credited_usd": gamma(spent), "used_usd": gamma(used), "remaining_usd": gamma(max(spent - used, 0))}, headers=ANYWHERE)
