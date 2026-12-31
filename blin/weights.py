"""The part of a model that a machine needs, and no more. The largest open model weighs 1,560 GB, and a machine of a line holds a
few of its layers: it reads the table of the file, then downloads the ranges where these layers are. On its disk the file has its
true size, with holes where the others would be: a hole takes no room, and the engine never reads one (tests/test_weights.py).

A model is a name of MODELS, or any GGUF file of Hugging Face, in one piece or in several (...-00001-of-00012.gguf):

    owner/repository/file.gguf    or    owner/repository@revision/file.gguf
"""

import contextlib
import ctypes
import fcntl
import functools
import http.client
import json
import os
import re
import shutil
import struct
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

HOME = Path(os.environ.get("BLIN_MODELS", Path.home() / ".cache/blin/models"))
MODELS = {
    "qwen3.5-0.8b": {
        "hf": "Qwen/Qwen3.5-0.8B", "price": (0.01, 0.04), "revision": "1c0b5292de5ccd62235595d1557c0d70d46c3d9d",
        "gguf": ("ggml-org/Qwen3.5-0.8B-GGUF", "Qwen3.5-0.8B-Q4_0.gguf"),
    },
    # The next ones wake up by themselves, by the vote of the validators, once the machines that are there can hold them (blin/council.py,
    # share_out). mib: the memory of a line, and the least that a machine must have. scripts/catalogue.py reads both in the published files.
    # price: dollars for a million tokens read, and written (blin/service.py); the lowest offer of the market, docs/ECONOMY.md
    "qwen3.5-35b": {
        "hf": "Qwen/Qwen3.5-35B-A3B", "mib": (22823, 1464), "revision": "bc014a17be43adabd7066b7a86075ff935c6a4e2",
        "gguf": ("unsloth/Qwen3.5-35B-A3B-GGUF", "Qwen3.5-35B-A3B-UD-Q4_K_XL.gguf"),
    },
    "gpt-oss-120b": {
        "hf": "openai/gpt-oss-120b", "mib": (61901, 2813), "revision": "f59990363fbbb67f01bce03e5e7bf0929e3e320b",
        "gguf": ("ggml-org/gpt-oss-120b-GGUF", "gpt-oss-120b-MXFP4.gguf"),
    },
    "deepseek-v4-flash": {
        "hf": "deepseek-ai/DeepSeek-V4-Flash", "mib": (153197, 13555), "revision": "e3aa0d6a5fa4f820d9e132ac1fd1d01e1b2b49e0",
        "gguf": ("unsloth/DeepSeek-V4-Flash-GGUF", "UD-Q4_K_XL/DeepSeek-V4-Flash-UD-Q4_K_XL-00001-of-00005.gguf"),
    },
    "qwen3.5-397b": {
        "hf": "Qwen/Qwen3.5-397B-A17B", "price": (0.36, 2.40), "mib": (237792, 5665), "revision": "da33c16fa4440f831149fcf53b98a22bc07785e5",
        "gguf": ("unsloth/Qwen3.5-397B-A17B-GGUF", "UD-Q4_K_XL/Qwen3.5-397B-A17B-UD-Q4_K_XL-00001-of-00006.gguf"),
    },
    "deepseek-v4.1-flash": {
        "hf": "deepseek-ai/DeepSeek-V4.1-Flash-1214", "mib": (288659, 46086), "revision": "d84dcdef7b153330554f89c54070152486b12b8f",
        "gguf": ("unsloth/DeepSeek-V4.1-Flash-1214-GGUF", "UD-Q4_K_XL/DeepSeek-V4.1-Flash-1214-UD-Q4_K_XL-00001-of-00009.gguf"),
    },
    "glm-5.3": {
        "hf": "zai-org/GLM-5.3", "mib": (448726, 33208), "revision": "346b3591c7f28d1a23716f97a065ecf12ec14771",
        "gguf": ("unsloth/GLM-5.3-GGUF", "UD-Q4_K_XL/GLM-5.3-UD-Q4_K_XL-00001-of-00011.gguf"),
    },
    "kimi-k3.1-pro": {
        "hf": "moonshotai/Kimi-K3.1-Pro", "mib": (695574, 12287), "revision": "0f362b9a0f7072f21571972189142a9ad219811b",
        "gguf": ("KarLexAI/Kimi-K3.1-Pro-GGUF", "KLX-IQ2_XXS/Kimi-K3.1-Pro-KLX-IQ2_XXS-00001-of-00017.gguf"),
    },
    "deepseek-v4-pro": {
        "hf": "deepseek-ai/DeepSeek-V4-Pro-0813", "mib": (820468, 45524), "revision": "6d053616d152293da72569f56b861466f10ace7d",
        "gguf": ("unsloth/DeepSeek-V4-Pro-0813-GGUF", "UD-Q4_K_XL/DeepSeek-V4-Pro-0813-UD-Q4_K_XL-00001-of-00020.gguf"),
    },
}
ANY = re.compile(r"([\w-][\w.-]*/[\w-][\w.-]*?)(?:@([0-9a-f]{40}))?/((?:[\w-][\w.-]*/)*[\w-][\w.-]*\.gguf)")  # no part starts with a dot
QUANT = re.compile(r"[-.]((?:UD-)?(?:I?Q\d\w*|B?F16|F32|MXFP4\w*))$", re.I)  # how its numbers are written, at the end of its name
PIECES = re.compile(r"-00001-of-(\d{5})\.gguf$")
BLOCK = 8 << 20  # what one request downloads
SPARE = 2 << 30  # bytes of the disk that stay free
AT_ONCE = 8  # requests
# One row per word of the vocabulary: for the first machine of a line, and for the last one those that may be its output head. The
# other weights that belong to no layer are small, and every machine has them (llama_blin_is_table)
TABLES = {"token_embd.weight", "output.weight", "per_layer_token_embd.weight", "value_embd.weight", "position_embd.weight", "token_types.weight"}


def source(model: str, quant: str | None = None) -> tuple[str, str | None, str]:
    """(repository, revision, file) of a model."""
    if model in MODELS:
        repo, name = MODELS[model]["gguf"]
        return repo, MODELS[model].get("revision"), name.replace("Q4_0", quant) if quant else name
    if not (m := ANY.fullmatch(model)):
        raise ValueError(f"no such model: {model!r}. One of {', '.join(MODELS)}, or owner/repository/file.gguf on Hugging Face")
    return m[1], m[2], m[3]


def title(model: str) -> str:
    """Its name, for people."""
    if model in MODELS:
        return MODELS[model]["hf"].split("/")[-1]
    return QUANT.sub("", stem(model))


def stem(model: str) -> str:
    return PIECES.sub("", source(model)[2].split("/")[-1]).removesuffix(".gguf")


class Short(Exception):
    """The table goes on after what was read of the file."""


class Renewed(Exception):
    """The file was published again since: nothing of the old one is good."""


class Table(NamedTuple):
    """What a GGUF file says of itself."""
    facts: dict  # its numbers and its texts, and the words of the vocabulary
    tensors: list[tuple[str, int, int]]  # name, from which byte, to which one
    data: int  # where the weights start


SIZES = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
WORDS = "tokenizer.ggml.tokens"


def table(head: bytes, size: int) -> Table:
    at = 0

    def take(code: str):
        nonlocal at
        try:
            v, = struct.unpack_from("<" + code, head, at)
        except struct.error:
            raise Short from None
        at += struct.calcsize("<" + code)
        return v

    def text() -> bytes:
        nonlocal at
        n = take("Q")
        if at + n > len(head):
            raise Short
        at += n
        return head[at - n:at]

    def value(kind: int, keep: bool):
        nonlocal at
        if kind in SIZES:
            return take(SIZES[kind])
        if kind == 8:
            return text().decode(errors="replace")
        if kind != 9:
            raise ValueError(f"unknown type of field: {kind}")
        kind, n = take("I"), take("Q")
        if kind in SIZES:
            at += n * struct.calcsize("<" + SIZES[kind])
            return None
        if kind == 8 and not keep:
            for _ in range(n):
                text()
            return None
        return [value(kind, keep) for _ in range(n)]

    if head[:4] != b"GGUF":
        raise ValueError("not a GGUF file")
    at = 4
    if take("I") < 2:
        raise ValueError("a GGUF file of version 1")
    n, facts, found = take("Q"), {}, []
    for _ in range(take("Q")):
        key = text().decode()
        facts[key] = value(take("I"), key == WORDS)
    for _ in range(n):
        name = text().decode()
        shape = take("I")
        at += 8 * shape + 4  # and its type
        found.append((name, take("Q")))
    align = facts.get("general.alignment", 32)
    data = -(-at // align) * align
    found.sort(key=lambda t: t[1])
    ends = [start for _, start in found[1:]] + [size - data]
    return Table(facts, [(name, data + a, data + b) for (name, a), b in zip(found, ends)], data)


def layers(facts: dict) -> int:
    """How many layers a model has. The ones after them only draft the next words, and live with the last one."""
    arch = facts["general.architecture"]
    return facts[f"{arch}.block_count"] - (facts.get(f"{arch}.nextn_predict_layers") or 0)


def needed(tensors: list, n_layer: int, l0: int, l1: int) -> list[tuple[int, int]]:
    """The ranges of a file that the layers [l0, l1) need."""
    def wanted(name: str) -> bool:
        if m := re.match(r"blk\.(\d+)\.", name):
            return l0 <= int(m[1]) and (int(m[1]) < l1 or l1 >= n_layer)
        return name not in TABLES or l0 < l1 and (l0 == 0 and name != "output.weight" or l1 >= n_layer and name in ("token_embd.weight", "output.weight"))
    return [(a, b) for name, a, b in tensors if wanted(name)]


def dig(fd: int, start: int, size: int):
    """Makes a hole in a file: gives its bytes back to the disk."""
    if sys.platform == "darwin":
        fcntl.fcntl(fd, 99, struct.pack("=IIqq", 0, 0, start, size))  # F_PUNCHHOLE
    elif ctypes.CDLL(None, use_errno=True).fallocate(fd, 3, ctypes.c_int64(start), ctypes.c_int64(size)):  # KEEP_SIZE | PUNCH_HOLE
        raise OSError(ctypes.get_errno(), "this disk does not make holes in files")


def ask(repo: str, name: str, revision: str | None = None):
    """What Hugging Face says of a file: its size, its version, and the address where it really is. The one of the site would do, but
    the site answers 3,000 requests in five minutes, and the third of a giant is 6,000 blocks."""
    from huggingface_hub import get_hf_file_metadata, hf_hub_url
    try:
        return get_hf_file_metadata(hf_hub_url(repo, name, revision=revision), headers={"Accept": "*/*"}, retry_on_errors=True)
    except Exception as e:  # its errors of network are not OSError
        raise OSError(f"Hugging Face does not give {name}: {e}") from e


class File:
    """One file of a model. Next to it, `.blocks` has one byte per block that is here, and `.json` says which version it is."""

    def __init__(self, repo: str, revision: str | None, name: str):
        self.repo, self.revision, self.name, self.address, self.lock = repo, revision, name, None, threading.Lock()
        self.local = HOME / repo.replace("/", "--") / (revision or "main") / name
        self.blocks, self.about = (self.local.with_name(self.local.name + end) for end in (".blocks", ".json"))
        if not (self.about.exists() and self.local.exists() and self.blocks.exists()):
            self.start()
        self.size = json.loads(self.about.read_text())["size"]

    def ask(self):
        meta = ask(self.repo, self.name, self.revision)
        self.address = meta.location  # it stops working after a while
        return meta

    def start(self):
        meta = self.ask()
        self.local.parent.mkdir(parents=True, exist_ok=True)
        for path, size in (self.local, meta.size), (self.blocks, -(-meta.size // BLOCK)):
            with open(path, "wb") as f:
                f.truncate(size)
        self.about.write_text(json.dumps({"size": meta.size, "etag": meta.etag}))

    def table(self) -> Table:
        """It comes first in the file, as long as the vocabulary makes it."""
        many = 1
        while True:
            self.get(range(many))
            with open(self.local, "rb") as f:
                head = f.read(many * BLOCK)
            try:
                return table(head, self.size)
            except Short:
                if len(head) == self.size:
                    raise ValueError(f"{self.name} is not a whole GGUF file") from None
                many *= 2

    def missing(self, wanted) -> list[int]:
        here = self.blocks.read_bytes()
        return [i for i in wanted if i < len(here) and not here[i]]

    def get(self, wanted, told: Callable[[int], None] = lambda size: None):
        """Downloads the blocks that are not here yet."""
        if not (todo := self.missing(wanted)):
            return
        if self.ask().etag != json.loads(self.about.read_text())["etag"]:
            self.start()
            raise Renewed
        with open(self.local, "r+b") as f, open(self.blocks, "r+b") as marks, ThreadPoolExecutor(AT_ONCE) as pool:
            def one(i: int):
                data = self.read(i * BLOCK, min((i + 1) * BLOCK, self.size))
                os.pwrite(f.fileno(), data, i * BLOCK)
                os.pwrite(marks.fileno(), b"\1", i)  # after the data: a download that stops goes on from there
                told(len(data))
            try:
                list(pool.map(one, todo))
            except BaseException:
                pool.shutdown(cancel_futures=True)
                raise

    def read(self, start: int, end: int) -> bytes:
        for attempt in range(6):
            time.sleep(attempt and 2 ** (attempt - 1))
            try:
                with self.lock:
                    address = self.address or self.ask().location
                headers = {"Range": f"bytes={start}-{end - 1}", "User-Agent": "blin"}
                from huggingface_hub import constants
                from huggingface_hub.utils import build_hf_headers
                if urllib.parse.urlsplit(address).netloc == urllib.parse.urlsplit(constants.ENDPOINT).netloc:
                    headers = build_hf_headers() | headers  # the key of the owner, if there is one, only goes to Hugging Face
                with urllib.request.urlopen(urllib.request.Request(address, headers=headers), timeout=60) as r:
                    if r.status == 206 and len(data := r.read()) == end - start:
                        return data
                    why = f"it answered {r.status}"
            except (OSError, http.client.HTTPException) as e:  # the second: a connection lost in the middle of an answer
                why, self.address = e, None
        raise OSError(f"the download of {self.name} stopped: {why}")

    def free(self, keep: set[int]):
        """Gives back to the disk the blocks that are not among these."""
        here = self.blocks.read_bytes()
        with open(self.local, "r+b") as f, open(self.blocks, "r+b") as marks:
            for i in (i for i, there in enumerate(here) if there and i not in keep):
                os.pwrite(marks.fileno(), b"\0", i)
                dig(f.fileno(), i * BLOCK, min(BLOCK, self.size - i * BLOCK) // 4096 * 4096)


@functools.cache
def files(model: str, quant: str | None) -> tuple[list[File], list[Table]]:
    repo, revision, name = source(model, quant)
    many = int(PIECES.search(name)[1]) if PIECES.search(name) else 1
    all_ = [File(repo, revision, name.replace("-00001-of-", f"-{i + 1:05}-of-")) for i in range(many)]
    return all_, [f.table() for f in all_]


def cached(model: str, quant: str | None = None) -> str | None:
    """The whole model, if Hugging Face's own tools downloaded it."""
    from huggingface_hub import try_to_load_from_cache
    repo, revision, name = source(model, quant)
    many = int(PIECES.search(name)[1]) if PIECES.search(name) else 1
    paths = [try_to_load_from_cache(repo, name.replace("-00001-of-", f"-{i + 1:05}-of-"), revision=revision) for i in range(many)]
    return paths[0] if all(isinstance(p, str) for p in paths) else None


def about(path: str) -> dict:
    """What a file on this computer says of itself."""
    size, many = os.path.getsize(path), 1
    while True:
        try:
            with open(path, "rb") as f:
                return table(f.read(many * BLOCK), size).facts
        except Short:
            if many * BLOCK >= size:
                raise ValueError(f"{path} is not a whole GGUF file") from None
            many *= 2


def facts(model: str, quant: str | None = None) -> dict:
    """What its file says of a model."""
    if path := cached(model, quant):
        return about(path)
    gguf_path(model, quant, (0, 0))
    return files(model, quant)[1][0].facts


FETCHING, latest = threading.Lock(), 0  # one download at a time, and which one was asked for last


@contextlib.contextmanager
def alone():
    """The miners of a computer share its files: one of them writes at a time."""
    HOME.mkdir(parents=True, exist_ok=True)
    with open(HOME / ".lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


@functools.cache
def in_use():
    """Tells the other miners of this computer, for as long as this one runs, that it reads these files."""
    f = open(HOME / ".in-use", "w")
    fcntl.flock(f, fcntl.LOCK_SH)
    return f


def room() -> int:
    """Bytes of models that this computer can keep: what is free on its disk, and what they take already."""
    from huggingface_hub.constants import HF_HUB_CACHE
    HOME.mkdir(parents=True, exist_ok=True)
    here = {f.resolve() for f in (*HOME.rglob("*.gguf"), *Path(HF_HUB_CACHE).glob("models--*/snapshots/**/*.gguf")) if f.exists()}
    return max(shutil.disk_usage(HOME).free - SPARE, 0) + sum(f.stat().st_blocks * 512 for f in here)


def make_room(some: list[File], keep: list[set[int]]):
    try:
        fcntl.flock(in_use(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return  # another miner reads them: they stay
    try:
        for f, blocks in zip(some, keep):
            f.free(blocks)
    finally:
        fcntl.flock(in_use(), fcntl.LOCK_SH)


def gguf_path(model: str, quant: str | None = None, span: tuple[int, int] | None = None, keep: tuple[int, int] = (0, 0),
              told: Callable[[int, int], None] = lambda done, total: None) -> str:
    """The file of a model on this computer, with the layers of `span` in it (None: all of them), downloaded if they are not here.
    (0, 0): only what the model says of itself. keep: layers in use, which stay if the disk is too small for the old and the new.
    told(done, total): bytes of the download. Asked for others meanwhile, it stops: what came stays."""
    global latest
    if path := cached(model, quant):
        return path
    latest = mine = latest + 1
    try:
        with FETCHING, alone():
            in_use()
            return bring(model, quant, span, keep, told, lambda: mine == latest)
    except Renewed:
        files.cache_clear()
        return gguf_path(model, quant, span, keep, told)


def bring(model, quant, span, keep, told, wanted) -> str:
    some, tables = files(model, quant)
    n = layers(tables[0].facts)
    inside = lambda t, l0, l1: {0, *range(-(-t.data // BLOCK))} | {i for a, b in needed(t.tensors, n, l0, l1) for i in range(a // BLOCK, -(-b // BLOCK))}
    want = [inside(t, *(span or (0, n))) for t in tables]
    todo = [sorted(f.missing(sorted(w))) for f, w in zip(some, want)]
    done, total = 0, sum(min(BLOCK, f.size - i * BLOCK) for f, l in zip(some, todo) for i in l)
    if total + SPARE > shutil.disk_usage(HOME).free:
        make_room(some, [w | inside(t, *keep) for t, w in zip(tables, want)])
        if total + SPARE > (free := shutil.disk_usage(HOME).free):
            raise OSError(f"these layers need {total / 1e9:.0f} GB of disk, and {max(free - SPARE, 0) / 1e9:.0f} GB are free")

    def more(size: int):
        nonlocal done
        if not wanted():
            raise InterruptedError("other layers are wanted now")
        done += size
        told(done, total)
    for f, l in zip(some, todo):
        f.get(l, more)
    return str(some[0].local)


def pinned(model: str, quant: str) -> tuple[str, str]:
    """The model at its revision of today, so that every machine of the network has the same; and how its numbers are written."""
    if model in MODELS:
        return model, QUANT.search(stem(model))[1] if "mib" in MODELS[model] else quant
    repo, revision, name = source(model)
    if not revision:
        revision = ask(repo, name).commit_hash
    return f"{repo}@{revision}/{name}", QUANT.search(stem(model))[1] if QUANT.search(stem(model)) else "GGUF"
