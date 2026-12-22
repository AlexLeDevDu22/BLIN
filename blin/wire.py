"""Frames between router and workers: 4-byte header length, JSON header, raw payload.

Hidden states travel as int8, each group of 32 values with its scale: 1,088 bytes per token for a 1024-wide model. Over
three cuts of Qwen3.5-0.8B the answers are as close to the full-precision model as with float16, twice as large (same
top token 99.3 % of the time against 99.0 %, KL 5.8e-4 against 5.1e-4); 6 bits are not (97.4 %, 1.8e-3). Devices that do
not know int8 get float16.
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


def row_bytes(dtype: str, n_embd: int) -> int:
    """Bytes of the hidden state of one token."""
    return n_embd + n_embd // GROUP * 2 if dtype == "int8" else n_embd * np.dtype(dtype).itemsize


def to_bytes(x: np.ndarray, dtype: str) -> bytes:
    if dtype != "int8":
        return np.ascontiguousarray(x, dtype=dtype).tobytes()
    g = np.ascontiguousarray(x, np.float32).reshape(-1, GROUP)
    scale = (np.abs(g).max(1, keepdims=True) / 127).astype(np.float16)
    with np.errstate(invalid="ignore"):  # a value that is not finite leaves its mark on the scale: the router refuses it
        q = np.rint(g / np.maximum(scale, 1e-7)).clip(-127, 127).astype(np.int8)
    return scale.tobytes() + q.tobytes()


def from_bytes(b: bytes, dtype: str, shape) -> np.ndarray:
    if dtype != "int8":
        return np.frombuffer(b, dtype=dtype).reshape(shape).astype(np.float32)
    n = int(np.prod(shape))
    if len(b) != n + n // GROUP * 2:
        raise ValueError(f"{len(b)} bytes for hidden states of shape {shape}")
    scale = np.frombuffer(b, np.float16, n // GROUP).astype(np.float32)
    with np.errstate(invalid="ignore"):
        return (np.frombuffer(b, np.int8, offset=n // GROUP * 2).reshape(-1, GROUP) * scale[:, None]).reshape(shape)


class Packed(NamedTuple):
    """Hidden states as they travel: the validator hands them from a device to the next, and keeps them for the audits,
    without decoding them. It spends a third less time on each hop."""
    data: bytes
    dtype: str
    n_embd: int

    def check(self, n: int) -> "Packed":
        """Refuses what no honest device sends. A value that is not finite shows in the scale of its group."""
        if len(self.data) != n * row_bytes(self.dtype, self.n_embd):
            raise ValueError(f"{len(self.data)} bytes for the hidden states of {n} tokens")
        values = np.frombuffer(self.data, *((np.float16, n * self.n_embd // GROUP) if self.dtype == "int8" else (self.dtype,)))
        if not np.isfinite(values).all():
            raise ValueError("non-finite output")
        return self

    def read(self) -> np.ndarray:
        return from_bytes(self.data, self.dtype, (len(self.data) // row_bytes(self.dtype, self.n_embd), self.n_embd))

    def to(self, dtype: str) -> bytes:
        return self.data if dtype == self.dtype else to_bytes(self.read(), dtype)
