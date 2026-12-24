"""Shard engines: run layers [l0, l1) of a model and exchange hidden states as float32 numpy arrays.

Every engine has the same interface, so one pipeline can mix devices and runtimes:
    forward(seq, pos0, x, out) -> np.ndarray
        x   : int32 token ids [n] on the first shard, float32 numbers [n, w_in] on the others: the parts it takes, one after
              the other (blin/wire.py), one vector of n_embd numbers for most models
        out : "h" the numbers for the next shard [n, w_out], the parts it gives (non-last shard)
              "l" logits of the last token [n_vocab], "a" logits of every token [n, n_vocab]
              "k" top-K of the last token: K ids, then K logits, best first (last shard)
    reset(seq)  forget a sequence
LlamaCppShard can also take back its last tokens (a pos0 below what the sequence holds), run several
sequences in one pass (run) and, on the last shard, check drafted tokens and draft the next ones (out "s").
"""

import contextlib
import functools
import json
import os
import socket
import statistics
import subprocess
from pathlib import Path
from typing import NamedTuple

import numpy as np

from blin.weights import MODELS, gguf_path  # noqa: F401  (MODELS: for the scripts and the tests)
from blin.wire import Part

ROOT = Path(__file__).resolve().parent.parent
SHARD_BIN = ROOT / "engines/llamacpp/build/blin-shard"
TOP_K = 20  # same as blin_engine.h
MAX_DRAFT = 16  # same as blin_engine.h: tokens of a pass that can be taken back
DRAFT_VOCAB = 32768  # drafts are chosen among the first tokens of the vocabulary, the most frequent ones
HEAD_OUTPUTS = 64  # tokens of a pass whose logits the last shard can give (blin_engine.cpp): sizes its buffer


class Card(NamedTuple):
    name: str
    kind: str  # what computes on it: metal, cuda, rocm, vulkan
    mib: float  # memory that nobody uses now
    shared: bool  # with the processor


@functools.cache
def cards() -> list[Card]:
    """The graphics cards of this machine that its engine was built for (scripts/build_engine.sh)."""
    if os.environ.get("BLIN_ENGINE") or not SHARD_BIN.exists():
        return []
    said = subprocess.run([str(SHARD_BIN), "cards"], capture_output=True, text=True, timeout=120).stdout
    return [Card(name, {"MTL": "metal"}.get(kind, kind.lower()), free / 2**20, bool(shared)) for name, kind, free, shared in map(json.loads, said.splitlines())]


def sampled(pos: int, n: int) -> np.ndarray:
    """The tokens of [pos, pos + n) whose numbers an engine tells at its marks: same as LLAMA_BLIN_TOLD. The first ones, so that lighter
    weights show in a short text too, then one in 8: they stay in the memory of the machine until the request is audited, or over."""
    at = np.arange(pos, pos + n)
    return at[(at < 32) | (at % 8 == 0)]


def experts(layers: list) -> bool:
    """Whether a token goes through a small part of the weights only (a mixture of experts), from the costs of the layers."""
    return 2 * sum(c[2] for c in layers) < sum(c[0] for c in layers)


def head_units(layers: list, head_bytes: int, drafts: bool) -> int:
    """What the output head and the drafts cost, in layers. Measured on Qwen3.5-0.8B: its head reads the memory of 12.2 layers and
    takes the time of 12.1, the drafts take 4 more. On DeepSeek V4 Flash at its true size: 2.4, 0.7 and 2.5, a layer with experts
    being 3.5 times slower than what it reads for one token."""
    reads = head_bytes / statistics.median(c[2] for c in layers)
    return max(1, round(reads / 3.5 + 2.5 * drafts if experts(layers) else reads + 4 * drafts))


def model_profile(model: str, quant: str, n_ctx: int = 4096, n_seq: int = 1) -> dict:
    """What every part of a model costs, in MiB, and where it can be cut: asked to an engine that loads nothing, so that it
    works for any model and only needs the first megabytes of the file.

    ctx_mib is the memory of a layer for n_seq sequences sharing n_ctx tokens: attention caches, recurrent states...
    head_ctx_mib is the same for the draft head, a layer like the last one. cuts[l]: what crosses the cut before layer l, None
    where the model cannot be cut. table_mib: what the first machine reads on its disk, not in its memory."""
    e = LlamaCppShard(gguf_path(model, quant, (0, 0)), 0, 0, n_ctx=n_ctx, gpu_layers=0, n_seq=n_seq, draft_vocab=0)
    try:
        costs, n, mib = e.costs(), e.n_layer, 1 / 2**20
        layers, head = costs[1:n + 1], costs[n + 1]
        # numbers only: which cache cells a layer looks at (GLM 5.3) makes sense on the device that chose them
        cuts = [[Part(name, width) for name, width, _ in c[3]] if c[3] and not any(ids for _, _, ids in c[3]) else None for c in layers]
        memory = [c[1] * mib for c in layers]
        table = costs[0][0]  # the head is as large, whether it is this table used again or not. The rest: a draft layer, if any
        drafts = head[0] - (table if head[0] >= table else 0) > layers[-1][0] / 2
        # the miner (~75), the engine and what it computes with, for many requests: it grows with the numbers that a token is made of
        # between two layers. Qwen3.5-0.8B takes 200, a layer of GLM 5.3 650, of DeepSeek V4 Flash 2,490, of V4 Pro 4,770
        work = 30 + 169 * min(sum(p.width for p in c) for c in cuts if c) / 1024
        return {"model": model, "quant": quant, "n_layer": n, "n_embd": e.n_embd, "n_seq": n_seq, "cuts": cuts,
                "layer_mib": [c[0] * mib for c in layers], "ctx_mib": memory, "reads_mib": [c[2] * mib for c in layers],
                "moe": experts(layers), "head_units": head_units(layers, table, drafts), "overhead_mib": work,
                # the drafts of a giant take as much to compute with as its layers do
                "embed_mib": costs[0][0] * mib, "table_mib": costs[0][2] * mib, "head_mib": head[0] * mib + e.n_vocab * HEAD_OUTPUTS * 4 * mib + max(work - 200, 0) * drafts,
                "head_ctx_mib": head[1] * mib}
    finally:
        e.close()


@functools.cache
def outline(model: str, quant: str | None) -> "LlamaCppShard":
    """An engine that holds nothing, to ask what any device of this model takes and gives."""
    return LlamaCppShard(gguf_path(model, quant, (0, 0)), 0, 0, gpu_layers=0)


@functools.cache
def crossing(model: str, quant: str, l0: int, l1: int) -> tuple[tuple[Part, ...], tuple[Part, ...]]:
    """What the layers [l0, l1) take from the ones before them, and give to the ones after them."""
    e = outline(model, quant)
    e.select(l0, l1)
    return e.takes, e.gives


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
        self.sock.settimeout(None)  # for the connection only: Python never reads again from a file that was late once
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.stdin, self.stdout = self.sock.makefile("wb"), self.sock.makefile("rb")
        self.stdin.write(json.dumps(args).encode() + b"\n")

    def poll(self):
        """None as long as the connection lasts."""
        try:
            return None if self.sock.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT) else 0
        except BlockingIOError:  # it is there, and has nothing to say
            return None
        except OSError:
            return 0

    def wait(self, timeout=None):
        self.sock.close()  # really closed with the last of the two files
        for f in (self.stdout, self.stdin):
            f.close()

    def kill(self):
        with contextlib.suppress(OSError):  # what could not be written still cannot
            self.wait()


class LlamaCppShard:
    """A blin-shard process (patched llama.cpp): on the graphics card BLIN_CARD (0 if there is one), or on the processor."""

    def __init__(self, gguf: str, l0: int, l1: int, n_ctx=4096, gpu_layers=99, threads=0, log=None, n_seq=1,
                 draft_vocab=-1):
        """draft_vocab, for the last shard: -1 no draft head, 0 drafts among the whole vocabulary, n its first n tokens."""
        args = [gguf, str(l0), str(l1), str(n_ctx), str(gpu_layers), str(threads), str(n_seq), str(draft_vocab)]
        if remote := os.environ.get("BLIN_ENGINE"):
            self.p = RemoteEngine(remote, args)
        else:
            # on the CPU alone, it leaves the Mac's graphics card asleep: macOS now and then kills one of several that wake it at once
            # NVIDIA cards round what they multiply to 8 bits for every kind of weights, as the validator's processor does when it checks them
            env = {"GGML_CUDA_MMQ_PREC": "q8"} | os.environ | ({} if gpu_layers else {"GGML_METAL_DEVICES": "0"})
            self.p = subprocess.Popen([str(SHARD_BIN), *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=log or subprocess.DEVNULL, env=env)
        self.learn()

    def learn(self):
        """What the layers it computes are, take and give."""
        info = self._call("I\n").astype(int)
        self.n_embd, self.n_vocab, self.n_layer, self.l0, self.l1 = map(int, info[:5])
        self.first, self.last, self.max_draft, self.drafts = bool(info[5]), bool(info[6]), int(info[7]), bool(info[8])
        parts = self._text("P\n")
        self.takes, self.gives = (tuple(Part(name, width) for name, width, _ in parts[k]) for k in ("in", "out"))
        self.w_in, self.w_out = (sum(p.width for p in some) for some in (self.takes, self.gives))
        self.marks, self.sums, self.seen = [], 0, []

    def mark(self, layers: list[int], sums=0):
        """Tells from now on, with each pass, what crosses the cuts before these layers, all inside the ones it computes: its work can
        then be checked one layer at a time. The texts it holds stay. self.marks: what it makes of it, [(layer, parts)]. self.seen:
        what crossed them in the last pass, for each job, a row per token, one mark after the other. sums: the sums of so many groups
        of the numbers of each part, then the numbers themselves, but only for some tokens (sampled)."""
        n, = self._ask(f"M {sums} {len(layers)} {' '.join(map(str, layers))}\n".encode())
        made = json.loads(self.p.stdout.read(n))
        self.marks, self.sums = [(l, tuple(Part(name, width) for name, width, _ in parts)) for l, parts in zip(layers, made, strict=True)], sums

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

    def _text(self, request: str):
        n, = self._ask(request.encode())
        return json.loads(self.p.stdout.read(n))

    def words(self) -> tuple[int, list[bytes], set[int]]:
        """The vocabulary: the token that starts every text (-1: none), the text of each token, the ones that end an answer."""
        n, = self._ask(b"V\n")
        data = self.p.stdout.read(n)
        start, *about = np.frombuffer(data, np.int32, self.n_vocab + 1).tolist()
        ends = np.cumsum([4 * (self.n_vocab + 1), *(a >> 1 for a in about)]).tolist()
        return start, [data[i:j] for i, j in zip(ends, ends[1:])], {t for t, a in enumerate(about) if a & 1}

    def tokens(self, text: str) -> list[int]:
        data = text.encode(errors="replace")
        n, = self._ask(b"E %d\n" % len(data) + data)
        return np.frombuffer(self.p.stdout.read(4 * n), np.int32).tolist()

    @functools.cached_property
    def moe(self) -> bool:
        return experts(self.costs()[1:-1])

    def costs(self) -> list:
        """What the whole model costs, whatever the layers it computes: the token table, each layer, then the output head with
        the draft head. Bytes of weights, bytes of caches, bytes of weights read for a token (of the tables: that stay on the disk),
        what crosses the cut before."""
        return self._text("C\n")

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
        for j, n in zip(jobs, sizes):  # after them, the sizes of what crossed its marks
            if n < 0:
                results.append(RuntimeError(self.p.stdout.read(-n).decode()))
                continue
            y = np.frombuffer(self.p.stdout.read(4 * n), dtype=np.float32)
            results.append(y.reshape(-1, self.w_out) if j["out"] == "h" else y.reshape(-1, self.n_vocab) if j["out"] == "a" else y)
        self.seen = []
        for j, n in zip(jobs, sizes[len(jobs):]):
            seen, wide = np.frombuffer(self.p.stdout.read(4 * n), np.float32), sum(p.width for _, some in self.marks for p in some)
            some = len(sampled(j["pos"], len(j["x"]))) if n and self.sums else 0
            z, rows = np.split(seen, [n - some * wide])
            self.seen.append((z.reshape(len(j["x"]) if n else 0, -1), rows.reshape(some, wide)) if n else None)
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
            raise ValueError(f"layers [{l0}, {l1}) are not loaded, or the model cannot be cut there")
        self.learn()

    def close(self):
        try:
            if self.p.poll() is None:
                self.p.stdin.write(b"Q\n")
                self.p.stdin.flush()
                self.p.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):  # it just died, or it hangs: the device must be able to start another one
            self.p.kill()
