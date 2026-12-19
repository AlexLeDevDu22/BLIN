"""Shard engines: run layers [l0, l1) of a model and exchange hidden states as float32 numpy arrays.

Every engine has the same interface, so one pipeline can mix devices and runtimes:
    forward(seq, pos0, x, out) -> np.ndarray
        x   : int32 token ids [n] on the first shard, float32 hidden states [n, n_embd] on the others
        out : "h" hidden states [n, n_embd] (non-last shard)
              "l" logits of the last token [n_vocab], "a" logits of every token [n, n_vocab]
              "k" top-K of the last token: K ids, then K logits, best first (last shard)
    reset(seq)  forget a sequence
LlamaCppShard can also take back its last tokens (a pos0 below what the sequence holds), run several
sequences in one pass (run) and, on the last shard, check drafted tokens and draft the next ones (out "s").
"""

import json
import os
import socket
import subprocess
from pathlib import Path
from typing import NamedTuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SHARD_BIN = ROOT / "engines/llamacpp/build/blin-shard"
TOP_K = 20  # same as blin_engine.h
MAX_DRAFT = 16  # same as blin_engine.h: tokens of a pass that can be taken back
DRAFT_VOCAB = 32768  # drafts are chosen among the first tokens of the vocabulary, the most frequent ones

MODELS = {
    "qwen3.5-0.8b": {
        "hf": "Qwen/Qwen3.5-0.8B",
        "gguf": ("ggml-org/Qwen3.5-0.8B-GGUF", "Qwen3.5-0.8B-Q4_0.gguf"),
        "mlx": "mlx-community/Qwen3.5-0.8B-4bit",
    },
}


def gguf_path(model: str, quant: str | None = None) -> str:
    from huggingface_hub import hf_hub_download

    repo, name = MODELS[model]["gguf"]
    if quant:
        name = name.replace("Q4_0", quant)
    return hf_hub_download(repo, name)


HEAD_OUTPUTS = 64  # tokens of a pass whose logits the last shard can give (blin_engine.cpp): sizes its buffer


def model_profile(model: str, quant: str, n_ctx: int = 4096, n_seq: int = 1) -> dict:
    """Memory of every part of a model, in MiB, read from its GGUF tensor table: what a shard costs.

    ctx_mib is the memory of a layer for n_seq sequences sharing n_ctx tokens: a KV cache for
    attention layers, one fixed recurrent state per sequence for linear-attention layers (Gated
    DeltaNet in Qwen3.5). head_ctx_mib is the same for the draft head (MTP), which is an attention layer.
    """
    from gguf import GGUFReader

    r = GGUFReader(gguf_path(model, quant))
    arch = r.fields["general.architecture"].contents()
    meta = lambda key, default=None: r.fields[f"{arch}.{key}"].contents() if f"{arch}.{key}" in r.fields else default
    n_layer = meta("block_count") - meta("nextn_predict_layers", 0)  # the MTP block is not a trunk layer
    mib = 1 / 2**20
    layer, mtp = [0.0] * n_layer, 0.0
    sizes = {}
    for t in r.tensors:
        if t.name.startswith("blk."):
            i = int(t.name.split(".")[1])
            if i < n_layer:
                layer[i] += int(t.n_bytes) * mib
            else:
                mtp += int(t.n_bytes) * mib
        else:
            sizes[t.name] = int(t.n_bytes) * mib
    embed = sizes["token_embd.weight"]
    n_vocab = next(int(t.shape[-1]) for t in r.tensors if t.name == "token_embd.weight")
    # tied embeddings: the last shard loads the table as its head; plus its logits buffer (blin_engine.cpp)
    head = sizes.get("output.weight", embed) + n_vocab * HEAD_OUTPUTS * 4 * mib
    kv = n_ctx * meta("attention.head_count_kv") * (meta("attention.key_length") + meta("attention.value_length")) * 2 * mib
    interval = meta("full_attention_interval")
    if interval:
        state, inner, groups = meta("ssm.state_size"), meta("ssm.inner_size"), meta("ssm.group_count")
        conv, keys = inner + 2 * groups * state, groups * state
        # its state, and the inputs of the last MAX_DRAFT + 1 tokens, which it replays to take some of them back
        pending = (MAX_DRAFT + 1) * (conv + keys + inner + 2 * meta("ssm.time_step_rank"))
        rec = (meta("ssm.time_step_rank") * state * state + (meta("ssm.conv_kernel") - 1) * conv + pending) * 4 * mib
        ctx = [kv if (i + 1) % interval == 0 else rec * n_seq for i in range(n_layer)]
    else:
        ctx = [kv] * n_layer
    return {"model": model, "quant": quant, "n_layer": n_layer, "n_embd": meta("embedding_length"), "n_seq": n_seq,
            "layer_mib": layer, "ctx_mib": ctx, "embed_mib": embed, "head_mib": head + mtp, "head_ctx_mib": mtp and kv}


class Spec(NamedTuple):
    """An output "s" of the last shard: what it kept of the drafts it checked, and the ones it proposes next."""
    kept: int
    topk: np.ndarray  # [kept + 1, 2 * TOP_K], like an output "k" after each token kept
    drafts: np.ndarray  # token ids
    p: np.ndarray  # probability of each one, knowing the ones before it are right

    @classmethod
    def read(cls, y: np.ndarray) -> "Spec":
        kept, n, row = int(y[0]), int(y[1]), 2 * TOP_K
        tail = y[len(y) - 2 * n:].reshape(n, 2)
        return cls(kept, y[2:len(y) - 2 * n].reshape(-1, row), tail[:, 0].astype(np.int32), tail[:, 1])


class RemoteEngine:
    """Simulation only: a blin-shard process on the computer that runs the containers, which see no GPU
    (scripts/engine_host.py). Looks like the Popen of a local one."""

    def __init__(self, address: str, args: list[str]):
        host, port = address.rsplit(":", 1)
        self.sock = socket.create_connection((host, int(port)), timeout=60)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.stdin, self.stdout = self.sock.makefile("wb"), self.sock.makefile("rb")
        self.stdin.write(json.dumps(args).encode() + b"\n")

    def poll(self):
        return None

    def wait(self, timeout=None):
        for f in (self.stdin, self.stdout, self.sock):
            f.close()


class LlamaCppShard:
    """A blin-shard process (patched llama.cpp): Metal on Apple GPUs, native CPU kernels elsewhere."""

    def __init__(self, gguf: str, l0: int, l1: int, n_ctx=4096, gpu_layers=99, threads=0, log=None, n_seq=1,
                 draft_vocab=-1):
        """draft_vocab, for the last shard: -1 no draft head, 0 drafts among the whole vocabulary, n its first n tokens."""
        args = [gguf, str(l0), str(l1), str(n_ctx), str(gpu_layers), str(threads), str(n_seq), str(draft_vocab)]
        if remote := os.environ.get("BLIN_ENGINE"):
            self.p = RemoteEngine(remote, args)
        else:
            self.p = subprocess.Popen([str(SHARD_BIN), *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=log or subprocess.DEVNULL)
        info = self._call("I\n").astype(int)
        self.n_embd, self.n_vocab, self.n_layer, self.l0, self.l1 = map(int, info[:5])
        self.first, self.last, self.max_draft, self.drafts = bool(info[5]), bool(info[6]), int(info[7]), bool(info[8])

    def _ask(self, request: bytes) -> list[int]:
        """Sends a request; returns the sizes announced in the answer, which is still to be read."""
        self.p.stdin.write(request)
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError(f"blin-shard exited (code {self.p.poll()})")
        if line.startswith(b"ERR"):
            raise RuntimeError(line[4:].decode().strip())
        return [int(v) for v in line.split()[1:]]

    def _call(self, request: str) -> np.ndarray:
        n, = self._ask(request.encode())
        return np.frombuffer(self.p.stdout.read(4 * n), dtype=np.float32)

    def run(self, jobs: list[dict]) -> list:
        """One pass of several sequences. A job: seq, pos, x, out, and for out "s" (blin_engine.h) the token ids
        of x if x is hidden states, check, draft, min_p, step, temperature, seed. Returns its output for each, or its error."""
        lines, inputs = [f"B {len(jobs)}\n"], []
        for j in jobs:
            x, ids, kind = j["x"], j.get("ids"), "t"
            if not self.first:
                inputs.append(np.ascontiguousarray(x, dtype=np.float32).tobytes())
                x, kind = ids, "h" if ids is None else "b"
            if x is not None:
                inputs.append(np.ascontiguousarray(x, dtype=np.int32).tobytes())
            lines.append(f"{j['seq']} {j['pos']} {len(j['x'])} {kind} {j['out']} {j.get('check', 0)} {j.get('draft', 0)} "
                         f"{j.get('min_p', 0.0)} {j.get('step', 0.0)} {j.get('temperature', 0.0)} {j.get('seed', 0)}\n")
        sizes, results = self._ask("".join(lines).encode() + b"".join(inputs)), []
        for j, n in zip(jobs, sizes, strict=True):
            if n < 0:
                results.append(RuntimeError(self.p.stdout.read(-n).decode()))
                continue
            y = np.frombuffer(self.p.stdout.read(4 * n), dtype=np.float32)
            results.append(y.reshape(-1, self.n_embd) if j["out"] == "h" else y.reshape(-1, self.n_vocab) if j["out"] == "a" else y)
        return results

    def forward(self, seq: int, pos0: int, x: np.ndarray, out: str, **spec) -> np.ndarray:
        y, = self.run([{"seq": seq, "pos": pos0, "x": x, "out": out, **spec}])
        if isinstance(y, Exception):
            raise y
        return y

    def reset(self, seq: int):
        self._call(f"T {seq} -1\n")

    def select(self, l0: int, l1: int):
        """Computes only the layers [l0, l1) from now on, among the ones it loaded. Every sequence starts again."""
        if not self._call(f"L {l0} {l1}\n")[0]:
            raise ValueError(f"layers [{l0}, {l1}) are not loaded")
        self.l0, self.l1, self.first, self.last = l0, l1, l0 == 0, l1 == self.n_layer

    def close(self):
        if self.p.poll() is None:
            self.p.stdin.write(b"Q\n")
            self.p.stdin.flush()
            self.p.wait(timeout=10)


class MlxShard:
    """Layers [l0, l1) of an mlx-lm Qwen3.5 model on Apple GPUs. Weights of other layers are never loaded."""

    def __init__(self, repo: str, l0: int, l1: int):
        import mlx.core as mx
        from mlx_lm import load

        self.mx = mx
        model, _ = load(repo, lazy=True)
        lm = model.language_model
        inner = lm.model
        self.n_layer = len(inner.layers)
        self.l0, self.l1 = l0, self.n_layer if l1 < 0 else min(l1, self.n_layer)
        self.first, self.last = self.l0 <= 0, self.l1 >= self.n_layer
        self.layers = inner.layers[self.l0:self.l1]
        self.embed = inner.embed_tokens if self.first or (self.last and lm.args.tie_word_embeddings) else None
        self.norm = inner.norm if self.last else None
        self.head = None
        if self.last:
            self.head = inner.embed_tokens.as_linear if lm.args.tie_word_embeddings else lm.lm_head
        self.n_embd, self.n_vocab = lm.args.hidden_size, lm.args.vocab_size
        # materialize only what this shard runs (lazy load: nothing else is read)
        keep = [l.parameters() for l in self.layers]
        keep += [m.parameters() for m in (self.embed, self.norm) if m is not None]
        if self.last and not lm.args.tie_word_embeddings:
            keep.append(lm.lm_head.parameters())
        mx.eval(keep)
        self.dtype = self.layers[0].input_layernorm.weight.dtype
        self.fa = next((i for i, l in enumerate(self.layers) if not l.is_linear), None)
        self.ssm = next((i for i, l in enumerate(self.layers) if l.is_linear), None)
        self.caches = {}

    def forward(self, seq: int, pos0: int, x: np.ndarray, out: str) -> np.ndarray:
        from mlx_lm.models.base import create_attention_mask, create_ssm_mask
        from mlx_lm.models.cache import ArraysCache, KVCache

        mx = self.mx
        if seq not in self.caches:
            self.caches[seq] = [ArraysCache(size=2) if l.is_linear else KVCache() for l in self.layers]
        cache = self.caches[seq]
        if self.fa is not None and cache[self.fa].offset != pos0:
            raise ValueError(f"position {pos0} but the cache holds {cache[self.fa].offset} tokens")
        if self.first:
            h = self.embed(mx.array(np.asarray(x, dtype=np.int32))[None])
        else:
            h = mx.array(np.asarray(x, dtype=np.float32))[None].astype(self.dtype)
        fa_mask = create_attention_mask(h, cache[self.fa]) if self.fa is not None else None
        ssm_mask = create_ssm_mask(h, cache[self.ssm]) if self.ssm is not None else None
        for layer, c in zip(self.layers, cache):
            h = layer(h, mask=ssm_mask if layer.is_linear else fa_mask, cache=c)
        if out == "h":
            return np.array(h[0].astype(mx.float32))
        logits = self.head(self.norm(h))[0].astype(mx.float32)
        if out == "a":
            return np.array(logits)
        last = logits[-1]
        if out == "l":
            return np.array(last)
        ids = mx.argsort(-last)[:TOP_K]
        return np.concatenate([np.array(ids, dtype=np.float32), np.array(last[ids])])

    def run(self, jobs: list[dict]) -> list:
        return [self.forward(j["seq"], j["pos"], j["x"], j["out"]) for j in jobs]

    def reset(self, seq: int):
        self.caches.pop(seq, None)

    def close(self):
        pass
