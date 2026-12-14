"""Frames between router and workers: 4-byte header length, JSON header, raw payload.

Hidden states travel as float16 by default (2 KB per token for a 1024-wide model): the
reference test shows it changes no greedy token and the values stay far below the float16 range.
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


def to_bytes(x: np.ndarray, dtype: str) -> bytes:
    return np.ascontiguousarray(x, dtype=dtype).tobytes()


def from_bytes(b: bytes, dtype: str, shape) -> np.ndarray:
    return np.frombuffer(b, dtype=dtype).reshape(shape).astype(np.float32)
