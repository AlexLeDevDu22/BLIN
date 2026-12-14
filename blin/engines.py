"""Shard engines: run layers [l0, l1) of a model and exchange hidden states as float32 numpy arrays.

Every engine has the same interface, so one pipeline can mix devices and runtimes:
    forward(seq, pos0, x, out) -> np.ndarray
        x   : int32 token ids [n] on the first shard, float32 hidden states [n, n_embd] on the others
        out : "h" hidden states [n, n_embd] (non-last shard)
              "l" logits of the last token [n_vocab], "a" logits of every token [n, n_vocab]
              "k" top-K of the last token: K ids, K logits, logsumexp (last shard)
    reset(seq)  forget a sequence
"""

import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SHARD_BIN = ROOT / "engines/llamacpp/build/blin-shard"
TOP_K = 20  # same as blin_shard.cpp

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


class LlamaCppShard:
    """A blin-shard process (patched llama.cpp): Metal on Apple GPUs, native CPU kernels elsewhere."""

    def __init__(self, gguf: str, l0: int, l1: int, n_ctx=4096, gpu_layers=99, threads=0, log=None):
        args = [str(SHARD_BIN), gguf, str(l0), str(l1), str(n_ctx), str(gpu_layers), str(threads)]
        self.p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=log or subprocess.DEVNULL)
        info = self._call("I\n").astype(int)
        self.n_embd, self.n_vocab, self.n_layer, self.l0, self.l1 = map(int, info[:5])
        self.first, self.last = bool(info[5]), bool(info[6])

    def _call(self, header: str, payload: bytes = b"") -> np.ndarray:
        self.p.stdin.write(header.encode() + payload)
        self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError(f"blin-shard exited (code {self.p.poll()})")
        if line.startswith(b"ERR"):
            raise RuntimeError(line[4:].decode().strip())
        n = int(line.split()[1])
        return np.frombuffer(self.p.stdout.read(4 * n), dtype=np.float32)

    def forward(self, seq: int, pos0: int, x: np.ndarray, out: str) -> np.ndarray:
        n = len(x)
        if self.first:
            payload, kind = np.ascontiguousarray(x, dtype=np.int32).tobytes(), "t"
        else:
            payload, kind = np.ascontiguousarray(x, dtype=np.float32).tobytes(), "h"
        y = self._call(f"F {seq} {pos0} {n} {kind} {out}\n", payload)
        if out == "h":
            return y.reshape(n, self.n_embd)
        return y.reshape(n, self.n_vocab) if out == "a" else y

    def reset(self, seq: int):
        self._call(f"R {seq}\n")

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
        return np.concatenate([np.array(ids, dtype=np.float32), np.array(last[ids]),
                               np.array(mx.logsumexp(last), dtype=np.float32)[None]])

    def reset(self, seq: int):
        self.caches.pop(seq, None)

    def close(self):
        pass
