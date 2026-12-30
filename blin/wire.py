"""Frames between router and workers: 4-byte header length, JSON header, raw payload.

What goes from the layers of a device to those of the next is a set of parts, so many numbers per token each: one vector, the
hidden state, for most models; four for DeepSeek V4; the hidden state and the residuals of past blocks for Kimi K3. The engine
finds them in the graph of the model (engines/llamacpp/llama-blin.cpp). Through the validator, a device only sends what it made:
the validator keeps every part of a pass by name, and gives each device those that its layers read. On a direct link
(blin/links.py) a device also sends on the older parts that those after it still read.

They travel as int8, each group of 32 values with its scale: 1,088 bytes per token for a 1024-wide model. Over
three cuts of Qwen3.5-0.8B the answers are as close to the full-precision model as with float16, twice as large (same
top token 99.3 % of the time against 99.0 %, KL 5.8e-4 against 5.1e-4); 6 bits are not (97.4 %, 1.8e-3). Devices that do
not know int8 get float16. The few numbers of a part that does not make groups of 32 travel as they are.
"""

import json
import struct
from typing import NamedTuple

import numpy as np

# Each side of a connection pings the other every PING_S, and leaves it if it stays silent SILENT_S: a network that freezes
# sends nothing, not even a goodbye. Measured on a real line: without this, an answer waited 38 s for a Raspberry Pi whose
# link froze (tests/test_silent.py). A device answers pings while it computes: it reads its frames as they come.
PING_S, SILENT_S = 2.0, 5.0


def pack(header: dict, payload: bytes = b"") -> bytes:
    h = json.dumps(header, separators=(",", ":")).encode()
    return struct.pack("<I", len(h)) + h + payload


def unpack(frame: bytes) -> tuple[dict, bytes]:
    n = struct.unpack_from("<I", frame)[0]
    return json.loads(frame[4:4 + n]), frame[4 + n:]


GROUP = 32  # int8: values that share a scale
# "wide16": float16 of numbers this many times smaller. Float16 ends at 65,504, and the first token of a text reaches 68,457 between the last
# layers of DeepSeek V4 Flash: the machine that holds them answered well and never passed an audit. This goes as far as int8 does, and only loses where a number is too small to matter
WIDE = 128


def plain(dtype: str) -> str:
    """The type of the numbers as they are written, unless they are int8."""
    return "float16" if dtype == "wide16" else dtype


class Part(NamedTuple):
    """Something that crosses a cut, under the name every device gives it."""
    name: str
    width: int  # numbers per token

    def travels(self, dtype: str) -> str:
        return "float32" if self.width % GROUP else dtype

    def bytes(self, dtype: str) -> int:
        """Of one token."""
        dtype = self.travels(dtype)
        return self.width + self.width // GROUP * 2 if dtype == "int8" else self.width * np.dtype(plain(dtype)).itemsize


def vector(layer: int, n_layer: int, n_embd: int) -> tuple[Part, ...]:
    """What crosses the cut before a layer in most models: the hidden state."""
    return (Part(f"l_out-{layer - 1}", n_embd),) if 0 < layer < n_layer else ()


def row_bytes(dtype: str, parts) -> int:
    """Bytes of all that goes with one token."""
    return sum(p.bytes(dtype) for p in parts)


def to_bytes(x: np.ndarray, dtype: str) -> bytes:
    if dtype != "int8":
        with np.errstate(over="ignore"):  # the validator refuses what is not finite
            return np.ascontiguousarray(x / WIDE if dtype == "wide16" else x, dtype=plain(dtype)).tobytes()
    g = np.ascontiguousarray(x, np.float32).reshape(-1, GROUP)
    scale = (np.abs(g).max(1, keepdims=True) / 127).astype(np.float16)
    with np.errstate(invalid="ignore"):  # a value that is not finite leaves its mark on the scale: the router refuses it
        q = np.rint(g / np.maximum(scale, 1e-7)).clip(-127, 127).astype(np.int8)
    return scale.tobytes() + q.tobytes()


def from_bytes(b: bytes, dtype: str, shape) -> np.ndarray:
    if dtype != "int8":
        return np.frombuffer(b, dtype=plain(dtype)).reshape(shape).astype(np.float32) * (WIDE if dtype == "wide16" else 1)
    n = int(np.prod(shape))
    if len(b) != n + n // GROUP * 2:
        raise ValueError(f"{len(b)} bytes for hidden states of shape {shape}")
    scale = np.frombuffer(b, np.float16, n // GROUP).astype(np.float32)
    with np.errstate(invalid="ignore"):
        return (np.frombuffer(b, np.int8, offset=n // GROUP * 2).reshape(-1, GROUP) * scale[:, None]).reshape(shape)


class Packed(NamedTuple):
    """What crosses a cut as it travels, one part after the other, each for all the tokens of a pass: the validator hands
    them from a device to the next, and keeps them for the audits, without decoding them. It spends a third less time on
    each hop."""
    data: bytes
    dtype: str
    parts: tuple[Part, ...]

    @classmethod
    def of(cls, rows: np.ndarray, dtype: str, parts) -> "Packed":
        """rows: the numbers of one token per line, those of the parts one after the other."""
        cuts = np.cumsum([p.width for p in parts])[:-1]
        return cls(b"".join(to_bytes(x, p.travels(dtype)) for p, x in zip(parts, np.split(rows, cuts, axis=1))), dtype, tuple(parts))

    @classmethod
    def join(cls, some: list["Packed"], dtype: str) -> "Packed":
        """Several of them, of the same tokens."""
        one = some[0] if len(some) == 1 else None
        if one and one.dtype == dtype:
            return one
        return cls(b"".join(s.to(dtype) for s in some), dtype, sum((s.parts for s in some), ()))

    @property
    def tokens(self) -> int:
        return len(self.data) // row_bytes(self.dtype, self.parts)

    def split(self) -> list["Packed"]:
        """Its parts, each by itself."""
        if len(self.parts) == 1:
            return [self]
        at, n, res = 0, self.tokens, []
        for p in self.parts:
            end = at + n * p.bytes(self.dtype)
            res.append(Packed(self.data[at:end], self.dtype, (p,)))
            at = end
        return res

    def pick(self, parts: tuple[Part, ...]) -> "Packed":
        """Some of its parts, in this order."""
        if parts == self.parts:
            return self
        by = {s.parts[0]: s for s in self.split()}
        return Packed.join([by[p] for p in parts], self.dtype)

    def check(self, n: int) -> "Packed":
        """Refuses what no honest device sends. A value that is not finite shows in the scale of its group."""
        if len(self.data) != n * row_bytes(self.dtype, self.parts):
            raise ValueError(f"{len(self.data)} bytes for the hidden states of {n} tokens")
        for s in self.split():
            p, = s.parts
            dtype = p.travels(self.dtype)
            values = np.frombuffer(s.data, *((np.float16, n * p.width // GROUP) if dtype == "int8" else (plain(dtype),)))
            if not np.isfinite(values).all():
                raise ValueError("non-finite output")
        return self

    def read(self) -> np.ndarray:
        """One line per token, the parts one after the other."""
        n = self.tokens
        rows = [from_bytes(s.data, p.travels(self.dtype), (n, p.width)) for s in self.split() for p in s.parts]
        return rows[0] if len(rows) == 1 else np.hstack(rows)

    def to(self, dtype: str) -> bytes:
        return self.data if dtype == self.dtype else Packed.of(self.read(), dtype, self.parts).data
