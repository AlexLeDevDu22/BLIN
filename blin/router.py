"""BLIN router: the routing core of the validator, also usable alone for benchmarks.

Workers dial in. The router finds chains of workers that together cover every layer of the model
(shortest paths over layer boundaries, weighted by measured hop times), runs each generation
through one chain, and moves it to another chain if a worker fails: every activation goes through
the router (star topology), so it can restart the request anywhere from the tokens already made.

    uv run python -m blin.router --port 8765
    curl -s localhost:8765/v1/generate -H 'content-type: application/json' -d '{"prompt": "Hello"}'
"""

import argparse
import asyncio
import itertools
import random
import time

import numpy as np
import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from blin.engines import MODELS, TOP_K
from blin.planner import units
from blin.wire import from_bytes, pack, to_bytes, unpack
from blin.worker import forward_frame

ALPHA = 0.2  # weight of a new sample in the moving averages of hop times
_ids = itertools.count()


def ema(old: float | None, new: float) -> float:
    return new if old is None else (1 - ALPHA) * old + ALPHA * new


class HopError(Exception):
    def __init__(self, worker, error: Exception):
        super().__init__(f"{worker.name}: {type(error).__name__} {error}".strip())
        self.worker = worker


class Worker:
    """A connected device, seen from the router."""

    def __init__(self, ws, hello: dict):
        self.ws, self.hello, self.name = ws, hello, str(hello.get("name") or "device")[:40]  # chosen by the miner
        self.pending: dict[int, asyncio.Future] = {}
        self.uid = self.hotkey = None
        self.busy = False  # in a request, or being reassigned
        self.role = "new"  # new, probing, loading, serve, standby, banned
        self.ms = self.unit_ms = None  # decode hop time; time of one more layer
        self.base_ms = 0.0  # time of a hop besides its layers: network, engine overhead (a GPU's is large)
        self.rtt_ms = 0.0
        self.failed_at = 0.0
        self.shard = None
        self.set_shard(hello.get("shard"))

    def set_shard(self, shard: dict | None, role: str | None = None):
        self.shard = shard
        if shard:
            if self.unit_ms is None:  # nothing measured yet: the worker's own benchmark, plus 1 ms of network
                self.unit_ms = (shard["ms_per_token"] + 1.0) / self.units
            self.ms = self.base_ms + self.unit_ms * self.units
        self.role = role or ("serve" if shard else self.role)

    @property
    def first(self):
        return self.shard["first"]

    @property
    def last(self):
        return self.shard["last"]

    @property
    def units(self) -> int:
        return units(self.shard["l0"], self.shard["l1"], self.shard["n_layer"])

    async def call(self, header: dict, payload: bytes = b"", timeout: float | None = None) -> tuple[dict, bytes]:
        rid = next(_ids)
        fut = asyncio.get_running_loop().create_future()
        self.pending[rid] = fut
        try:
            try:
                await self.ws.send_bytes(pack({**header, "id": rid}, payload))
            except Exception as e:  # the socket closed under us
                raise ConnectionError(f"{self.name} disconnected") from e
            h, body = await asyncio.wait_for(fut, timeout)
        finally:
            self.pending.pop(rid, None)
        if not h["ok"]:
            raise RuntimeError(h["error"])
        return h, body

    def record(self, hop_ms: float, compute_ms: float):
        """A decode hop, timed by the router: a worker can look slower than it is, never faster."""
        self.ms = ema(self.ms, hop_ms)
        self.unit_ms = ema(self.unit_ms, max(hop_ms - self.base_ms, 0.01) / self.units)
        self.rtt_ms = ema(self.rtt_ms, max(hop_ms - compute_ms, 0.0))  # compute time as reported: display only

    def describe(self) -> dict:
        s = self.shard
        r = lambda v: None if v is None else round(v, 2)
        return {**{k: self.hello.get(k) for k in ("name", "device", "os", "arch", "cpus", "ram_mib", "mem_mib", "gpu")},
                "uid": self.uid, "hotkey": self.hotkey, "role": self.role, "busy": self.busy,
                "engine": s and s["engine"], "layers": s and [s["l0"], s["l1"]],
                "hop_ms": r(self.ms), "unit_ms": r(self.unit_ms), "base_ms": r(self.base_ms), "rtt_ms": r(self.rtt_ms)}


class LocalWorker(Worker):
    """A shard in the router's own process: the validator's copy of the whole model."""

    def __init__(self, engine, shard: dict, pool):
        super().__init__(None, {"name": "validator (whole model)", "shard": shard})
        self.engine, self.pool = engine, pool

    async def call(self, header, payload=b"", timeout=None):
        loop, t0 = asyncio.get_running_loop(), time.perf_counter()
        if header["op"] == "reset":
            await loop.run_in_executor(self.pool, self.engine.reset, header["seq"])
            body = b""
        else:
            body = await loop.run_in_executor(self.pool, forward_frame, self.engine, header, payload)
        return {"ok": True, "ms": (time.perf_counter() - t0) * 1000}, body


class GenerateRequest(BaseModel):
    prompt: str
    max_tokens: int = Field(64, ge=1, le=512)
    temperature: float = Field(0.0, ge=0.0, le=2.0)
    seed: int | None = None
    chat: bool = True


def shortest_chain(workers: list[Worker]) -> list[Worker] | None:
    """Fastest chain covering [0, n_layer): shortest path over layer boundaries, edge = worker."""
    if not workers:
        return None
    n_layer = workers[0].shard["n_layer"]
    best = {0: (0.0, [])}
    for a in sorted({0} | {w.shard["l0"] for w in workers}):
        if a not in best:
            continue
        for w in workers:
            if w.shard["l0"] == a:
                cost = best[a][0] + w.ms
                if w.shard["l1"] not in best or cost < best[w.shard["l1"]][0]:
                    best[w.shard["l1"]] = (cost, best[a][1] + [w])
    return best.get(n_layer, (0, None))[1]


def disjoint_chains(workers: list[Worker]) -> list[list[Worker]]:
    """Chains that share no worker, fastest first: requests on different chains run in parallel."""
    chains, left = [], list(workers)
    while (c := shortest_chain(left)) is not None:
        chains.append(c)
        left = [w for w in left if w not in c]
    return chains


class Router:
    def __init__(self, model: str, wire: str = "float16"):
        from transformers import AutoTokenizer

        self.model, self.wire = model, wire
        self.tok = AutoTokenizer.from_pretrained(MODELS[model]["hf"])
        self.eos = {self.tok.eos_token_id, self.tok.convert_tokens_to_ids("<|endoftext|>")}
        self.workers: list[Worker] = []
        self.changed = asyncio.Condition()
        self.waiting = 0  # user requests waiting for a chain: synthetic traffic yields to them
        self.on_hop = None  # callback(worker) after each decode hop: the validator pays for it
        self.on_failure = None  # callback(worker, error) when a worker fails a request
        self.trusted = lambda w: True  # whether a worker may serve user requests

    def ready(self) -> list[Worker]:
        return [w for w in self.workers if w.role == "serve" and w.shard and w.shard["model"] == self.model]

    def chains(self) -> list[list[Worker]]:
        return disjoint_chains(self.ready())

    async def notify(self):
        async with self.changed:
            self.changed.notify_all()

    async def pump(self, w: Worker):
        """Delivers a worker's replies until it disconnects, then forgets it."""
        self.workers.append(w)
        await self.notify()
        try:
            while True:
                h, body = unpack(await w.ws.receive_bytes())
                fut = w.pending.get(h.get("id"))
                if fut and not fut.done():
                    fut.set_result((h, body))
        except WebSocketDisconnect:
            pass
        finally:
            self.workers.remove(w)
            w.role = "gone"
            for fut in w.pending.values():
                if not fut.done():
                    fut.set_exception(ConnectionError(f"{w.name} disconnected"))
            await self.notify()

    async def acquire(self, organic: bool = True, timeout: float = 60.0, want: list[int] | None = None) -> list[Worker]:
        """Takes a free chain: the one asked for (by miner uids) if it still exists, else the fastest
        for a user request, a random one for synthetic traffic."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        self.waiting += organic
        try:
            async with self.changed:
                while True:
                    if want:
                        line = next((c for c in self.chains() if [w.uid for w in c] == want), None)
                        free = [line] if line and not any(w.busy for w in line) else []
                        want = want if line else None  # that line is gone (new plan): any line will do
                    if not want:
                        free = disjoint_chains([w for w in self.ready() if not w.busy])
                        if organic and any(all(map(self.trusted, c)) for c in self.chains()):
                            free = [c for c in free if all(map(self.trusted, c))]  # users ride proven lines
                    if free:
                        chain = free[0] if organic else random.choice(free)
                        for w in chain:
                            w.busy = True
                        return chain
                    left = deadline - loop.time()
                    if left <= 0:
                        raise HTTPException(503, "no complete chain of miners is available")
                    try:
                        await asyncio.wait_for(self.changed.wait(), left)
                    except TimeoutError:
                        pass
        finally:
            self.waiting -= organic

    async def release(self, chain: list[Worker]):
        for w in chain:
            w.busy = False
        await self.notify()

    def encode(self, req: GenerateRequest) -> list[int]:
        text = req.prompt
        if req.chat:
            text = self.tok.apply_chat_template([{"role": "user", "content": req.prompt}], tokenize=False,
                                                add_generation_prompt=True, enable_thinking=False)
        return self.tok(text)["input_ids"]

    async def generate(self, req: GenerateRequest, emit=None, audit: dict | None = None, organic: bool = True,
                       chain: list[Worker] | None = None, want: list[int] | None = None) -> dict:
        """Runs one generation. emit(kind, **data) streams progress; `audit`, if given, receives every
        call of the chain that completed the request: {worker: [(pos, input, out, output)]}."""
        emit = emit or (lambda kind, **data: None)
        ids = self.encode(req)
        rng = np.random.default_rng(req.seed)
        out: list[int] = []
        timing = {"t0": time.perf_counter(), "t_first": None, "decode_s": 0.0, "decoded": 0}
        failovers = 0
        while True:
            c = chain or await self.acquire(organic, want=want)
            log = {} if audit is not None else None
            emit("chain", chain=[w.describe() for w in c])
            try:
                hops = await self._run(c, ids, out, req, rng, emit, log, timing)
                if audit is not None:
                    audit.update(log)
                break
            except HopError as e:
                failovers += 1
                if self.on_failure:
                    self.on_failure(e.worker, e)
                emit("failover", worker=e.worker.name, uid=e.worker.uid, error=str(e), tokens=len(out))
                want = None  # the line asked for is broken: continue on any line
                if chain or failovers > 3:
                    raise HTTPException(502, f"generation failed: {e}") from e
            finally:
                await self._reset(c)
                if not chain:
                    await self.release(c)
        per_worker = []
        for w in c:
            hs = hops[w] or [(0.0, 0.0)]
            hop, comp = float(np.mean([h for h, _ in hs])), float(np.mean([x for _, x in hs]))
            per_worker.append({"name": w.name, "uid": w.uid, "device": w.hello.get("device"), "engine": w.shard["engine"],
                               "layers": [w.shard["l0"], w.shard["l1"]], "hop_ms": round(hop, 2),
                               "compute_ms": round(comp, 2), "network_ms": round(hop - comp, 2)})
        t_first = timing["t_first"] or time.perf_counter()
        return {
            "text": self.tok.decode(out),
            "token_ids": out,
            "prompt_tokens": len(ids),
            "tokens": len(out),
            "ttft_ms": round((t_first - timing["t0"]) * 1000, 1),
            "decode_tok_s": round(timing["decoded"] / timing["decode_s"], 2) if timing["decoded"] else None,
            "wire_bytes_per_token_per_hop": c[0].shard["n_embd"] * np.dtype(self.wire).itemsize,
            "failovers": failovers,
            "chain": per_worker,
        }

    async def _run(self, chain, ids, out, req, rng, emit, log, timing) -> dict:
        """Prefills the prompt and the tokens made so far, then decodes until done."""
        n_embd = chain[0].shard["n_embd"]
        x, pos = np.array(ids + out, np.int32), 0
        hops = {w: [] for w in chain}
        shown = self.tok.decode(out)
        while len(out) < req.max_tokens:
            n, t_step, step = len(x), time.perf_counter(), []
            for w in chain:
                header = {"op": "forward", "seq": 0, "pos": pos, "n": n, "out": "k" if w.last else "h", "dtype": self.wire}
                t0 = time.perf_counter()
                try:
                    h, body = await w.call(header, to_bytes(x, "int32" if w.first else self.wire),
                                           timeout=120 if n > 1 else 20)
                    y = np.frombuffer(body, np.float32) if w.last else from_bytes(body, self.wire, (n, n_embd))
                    if w.last and len(y) < 2 * TOP_K:
                        raise ValueError(f"{len(y)} values instead of the top {TOP_K}")
                except Exception as e:  # whatever goes wrong on a hop (gone, slow, garbled) is that worker's failure
                    raise HopError(w, e) from e
                dt = (time.perf_counter() - t0) * 1000
                if log is not None:
                    log.setdefault(w, []).append((pos, x, header["out"], y))
                if n == 1:
                    w.record(dt, h["ms"])
                    hops[w].append((dt, h["ms"]))
                    if self.on_hop:
                        self.on_hop(w)
                step.append(round(dt, 1))
                x = y
            pos += n
            tok = self.sample(x, req.temperature, rng)
            if timing["t_first"] is None:
                timing["t_first"] = time.perf_counter()
            elif n == 1:
                timing["decode_s"] += time.perf_counter() - t_step
                timing["decoded"] += 1
            if tok in self.eos:
                break
            out.append(tok)
            text = self.tok.decode(out)
            if not text.endswith("�"):  # wait for the rest of a multi-byte character
                emit("token", text=text[len(shown):], hops=step)
                shown = text
            x = np.array([tok], np.int32)
        return hops

    @staticmethod
    async def _reset(chain: list[Worker]):
        for w in chain:
            try:
                await w.call({"op": "reset", "seq": 0}, timeout=10)
            except Exception:  # a worker that failed is dropped anyway
                pass

    @staticmethod
    def sample(topk: np.ndarray, temperature: float, rng) -> int:
        ids, logits = topk[:TOP_K].astype(int), topk[TOP_K:2 * TOP_K].astype(np.float64)
        if temperature <= 0:
            return int(ids[0])
        p = np.exp((logits - logits.max()) / temperature)
        return int(rng.choice(ids, p=p / p.sum()))


def make_app(router: Router) -> FastAPI:
    """Standalone router (no blockchain): any worker may connect. Used by the stage-1 benchmarks."""
    app = FastAPI(title="BLIN router")

    @app.websocket("/ws")
    async def worker_socket(ws: WebSocket):
        await ws.accept()
        hello, _ = unpack(await ws.receive_bytes())
        w = Worker(ws, hello)
        s = w.shard
        print(f"+ {w.name} ({hello['device']}, {s and s['engine']}) layers {s and [s['l0'], s['l1']]}", flush=True)
        await router.pump(w)
        print(f"- {w.name}", flush=True)

    @app.get("/status")
    def status():
        return {"model": router.model, "workers": [w.describe() for w in router.workers],
                "chains": [[w.name for w in c] for c in router.chains()]}

    @app.post("/v1/generate")
    async def generate(req: GenerateRequest):
        return await router.generate(req)

    return app


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--model", default="qwen3.5-0.8b", choices=list(MODELS))
    ap.add_argument("--wire", default="float16", choices=["float16", "float32"])
    args = ap.parse_args()
    uvicorn.run(make_app(Router(args.model, args.wire)), host=args.host, port=args.port, log_level="warning",
                ws_max_size=64 * 1024 * 1024)


if __name__ == "__main__":
    main()
