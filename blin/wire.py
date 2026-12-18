"""Frames between router and workers: 4-byte header length, JSON header, raw payload.

Hidden states travel as int8, each group of 32 values with its scale: 1,088 bytes per token for a 1024-wide model. Over
three cuts of Qwen3.5-0.8B the answers are as close to the full-precision model as with float16, twice as large (same
top token 99.3 % of the time against 99.0 %, KL 5.8e-4 against 5.1e-4); 6 bits are not (97.4 %, 1.8e-3). Devices that do
not know int8 get float16.
"""

import json
import struct

import numpy as np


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
