"""BLIN router: workers dial in, the router picks the fastest chain of shards that covers every
layer of the model and runs generations through it (star topology: every hop goes through the
router, which sees every boundary activation, so it can verify any shard later).

    uv run python -m blin.router --port 8765
    curl -s localhost:8765/v1/generate -H 'content-type: application/json' -d '{"prompt": "Hello"}'
"""

import argparse
import asyncio
import itertools
import time

import numpy as np
import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from blin.engines import MODELS, TOP_K
from blin.wire import from_bytes, pack, to_bytes, unpack

ALPHA = 0.2  # weight of a new sample in a worker's hop-time average
_ids = itertools.count()


class Worker:
    def __init__(self, ws: WebSocket, info: dict):
        self.ws, self.info = ws, info
        self.l0, self.l1 = info["l0"], info["l1"]
        self.ms = info["ms_per_token"] + 1.0  # decode hop time, network included; starts from the self-benchmark
        self.pending: dict[int, asyncio.Future] = {}

    async def call(self, header: dict, payload: bytes = b"") -> tuple[dict, bytes]:
        rid = next(_ids)
        fut = asyncio.get_running_loop().create_future()
        self.pending[rid] = fut
        await self.ws.send_bytes(pack({**header, "id": rid}, payload))
        h, body = await fut
        if not h["ok"]:
            raise RuntimeError(f"{self.info['name']} [{self.l0},{self.l1}): {h['error']}")
        return h, body

    def describe(self) -> dict:
        return {**self.info, "hop_ms": round(self.ms, 2)}


class GenerateRequest(BaseModel):
    prompt: str
    max_tokens: int = 64
    temperature: float = 0.0
    seed: int | None = None
    chat: bool = True


class Router:
    def __init__(self, model: str, wire: str = "float16"):
        from transformers import AutoTokenizer

        self.model, self.wire = model, wire
        self.tok = AutoTokenizer.from_pretrained(MODELS[model]["hf"])
        self.eos = {self.tok.eos_token_id, self.tok.convert_tokens_to_ids("<|endoftext|>")}
        self.workers: list[Worker] = []
        # shortcut: one generation at a time on sequence 0; concurrent sequences come with the scheduler
        self.lock = asyncio.Lock()

    def chain(self) -> list[Worker] | None:
        """Fastest chain covering [0, n_layer): shortest path over layer boundaries, edge = worker."""
        ws = [w for w in self.workers if w.info["model"] == self.model]
        if not ws:
            return None
        n_layer = ws[0].info["n_layer"]
        best = {0: (0.0, [])}
        for a in sorted({0} | {w.l0 for w in ws}):
            if a not in best:
                continue
            for w in ws:
                if w.l0 == a and (w.l1 not in best or best[a][0] + w.ms < best[w.l1][0]):
                    best[w.l1] = (best[a][0] + w.ms, best[a][1] + [w])
        return best.get(n_layer, (0, None))[1]

    async def generate(self, req: GenerateRequest) -> dict:
        async with self.lock:
            chain = self.chain()
            if not chain:
                raise HTTPException(503, "no chain of workers covers every layer yet")
            if req.chat:
                text = self.tok.apply_chat_template([{"role": "user", "content": req.prompt}], tokenize=False,
                                                    add_generation_prompt=True, enable_thinking=False)
            else:
                text = req.prompt
            ids = self.tok(text)["input_ids"]
            rng = np.random.default_rng(req.seed)
            x, pos, out = np.array(ids, np.int32), 0, []
            hops = {id(w): [] for w in chain}
            t_start = time.perf_counter()
            t_first = None
            try:
                for _ in range(req.max_tokens):
                    n = len(x)
                    for w in chain:
                        header = {"op": "forward", "seq": 0, "pos": pos, "n": n,
                                  "out": "k" if w.info["last"] else "h", "dtype": self.wire}
                        t0 = time.perf_counter()
                        h, body = await w.call(header, to_bytes(x, "int32" if w.info["first"] else self.wire))
                        dt = (time.perf_counter() - t0) * 1000
                        if n == 1:  # decode hops feed the latency estimate used to pick chains
                            w.ms = (1 - ALPHA) * w.ms + ALPHA * dt
                            hops[id(w)].append((dt, h["ms"]))
                        if w.info["last"]:
                            x = np.frombuffer(body, np.float32)
                        else:
                            x = from_bytes(body, self.wire, (n, w.info["n_embd"]))
                    pos += n
                    t_first = t_first or time.perf_counter()
                    tok = self.sample(x, req.temperature, rng)
                    if tok in self.eos:
                        break
                    out.append(tok)
                    x = np.array([tok], np.int32)
                t_end = time.perf_counter()
            finally:
                for w in chain:
                    await w.call({"op": "reset", "seq": 0})
            per_worker = []
            for w in chain:
                hs = hops[id(w)] or [(0.0, 0.0)]
                hop, comp = float(np.mean([h for h, _ in hs])), float(np.mean([c for _, c in hs]))
                per_worker.append({"name": w.info["name"], "device": w.info["device"], "engine": w.info["engine"],
                                   "layers": [w.l0, w.l1], "hop_ms": round(hop, 2), "compute_ms": round(comp, 2),
                                   "network_ms": round(hop - comp, 2)})
            decoded = max(len(out) - 1, 0)
            return {
                "text": self.tok.decode(out),
                "prompt_tokens": len(ids),
                "tokens": len(out),
                "ttft_ms": round((t_first - t_start) * 1000, 1),
                "decode_tok_s": round(decoded / (t_end - t_first), 2) if decoded else None,
                "wire_bytes_per_token_per_hop": chain[0].info["n_embd"] * np.dtype(self.wire).itemsize,
                "chain": per_worker,
            }

    @staticmethod
    def sample(topk: np.ndarray, temperature: float, rng) -> int:
        ids, logits = topk[:TOP_K].astype(int), topk[TOP_K:2 * TOP_K].astype(np.float64)
        if temperature <= 0:
            return int(ids[0])
        p = np.exp((logits - logits.max()) / temperature)
        return int(rng.choice(ids, p=p / p.sum()))


def make_app(router: Router) -> FastAPI:
    app = FastAPI(title="BLIN router")

    @app.websocket("/ws")
    async def worker_socket(ws: WebSocket):
        await ws.accept()
        info, _ = unpack(await ws.receive_bytes())
        w = Worker(ws, info)
        router.workers.append(w)
        print(f"+ {info['name']} ({info['device']}, {info['engine']}) layers [{w.l0},{w.l1}) "
              f"{info['ms_per_token']} ms/token", flush=True)
        try:
            while True:
                h, body = unpack(await ws.receive_bytes())
                fut = w.pending.pop(h.get("id"), None)
                if fut and not fut.done():
                    fut.set_result((h, body))
        except WebSocketDisconnect:
            pass
        finally:
            router.workers.remove(w)
            for fut in w.pending.values():
                if not fut.done():
                    fut.set_exception(ConnectionError(f"{info['name']} disconnected"))
            print(f"- {info['name']} layers [{w.l0},{w.l1})", flush=True)

    @app.get("/status")
    def status():
        chain = router.chain()
        return {"model": router.model, "workers": [w.describe() for w in router.workers],
                "chain": [[w.info["name"], w.l0, w.l1] for w in chain] if chain else None}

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
