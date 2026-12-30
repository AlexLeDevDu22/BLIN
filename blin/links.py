"""Direct links: a machine hands the states of a pass to the next one of its line, instead of sending them through the validator.

    relayed   V > 1 > V > 2 > V > 3 > V    the validator carries every state, and each machine costs a round trip to it
    direct    V > 1 > 2 > 3 > V            it tells all of them at once what is coming, and carries nothing

The validator introduces two neighbours: it gives both the same secret, over the connections where it knows who they are. The
first one calls the second, which must have a port open (blin/miner.py, --port); the validator gives the address it sees itself, never
one that a machine claims. Everything on the link is encrypted and authenticated with that secret (XChaCha20-Poly1305).

Nobody has to be trusted for it. For each pass, a machine tells the validator the digest of what it received and of what it sent.
If two neighbours disagree, their states go through the validator again, which then sees by itself. Each machine keeps its states
until the request is over and the validator has drawn what it audits: it then asks for them, and the digests say whether these are
the ones that were used (Remote). A link that breaks changes nothing for the reader: the machine gives its states to the validator.
"""

import asyncio
import hashlib
import json
import logging
import os
import time
from collections import deque
from typing import NamedTuple

import numpy as np
import websockets
from Crypto.Cipher import ChaCha20_Poly1305
from websockets.protocol import State

from blin.engines import sampled
from blin.wire import PING_S, SILENT_S, Packed, Part, pack, row_bytes, unpack

KEPT_S = 10  # a machine keeps the states of a request this long after its end, and longer if it is drawn for an audit (Peers.keep)
# After a pause, TCP sends 14 KB, then waits for a round trip, and so on: the states of one word of a giant would take two or three
# instead of one. A few bytes this often keep a connection as fast as it was, for a while after its last states (docs/MEASURES.md)
BEAT_S, WARM_S = 0.1, 10
NEAR = 16  # machines to which one measures its round trip, to know where it is
MOST = 2**26  # bytes of a message between two machines
quiet = logging.getLogger("blin.links")  # a port opened only to measure the way to it is no error
quiet.setLevel(logging.CRITICAL)


SUMS = 32  # of each part of what a machine has between two of its layers


def summed(parts) -> tuple[Part, ...]:
    """What a machine tells of these parts for every token: the sums of SUMS groups of their numbers, or the numbers of a part too small."""
    return tuple(Part(p.name, SUMS if p.width % SUMS == 0 else p.width) for p in parts)


def digest(data: bytes) -> str:
    return hashlib.blake2b(data, digest_size=16).hexdigest()


def seal(key: bytes, data: bytes) -> bytes:
    c = ChaCha20_Poly1305.new(key=key, nonce=os.urandom(24))
    body, tag = c.encrypt_and_digest(data)
    return c.nonce + tag + body


def unseal(key: bytes, frame: bytes) -> bytes:
    """Raises ValueError if anybody else wrote it."""
    return ChaCha20_Poly1305.new(key=key, nonce=frame[:24]).decrypt_and_verify(frame[40:], frame[24:40])


async def knock(host: str, port: int) -> float | None:
    """Round trip to a machine, in ms: what its port takes to open. None if it does not."""
    best = None
    for _ in range(3):
        t0 = time.perf_counter()
        try:
            _, line = await asyncio.wait_for(asyncio.open_connection(host, port), 3)
        except (OSError, TimeoutError):
            break
        best = min(best or 1e9, (time.perf_counter() - t0) * 1000)
        line.close()
    return best


def locate(known: list[tuple[tuple[float, ...], float, float]]) -> tuple[tuple[float, ...], float]:
    """Where a machine is on the network, and what it takes to reach the network at all, from its round trips to a few others:
    [(where, what it takes, round trip)], all in ms. In three dimensions, as on a globe (the idea is that of Vivaldi, 2004)."""
    them, high, ms = (np.array(a, float) for a in zip(*known))
    best = None
    for start in them[np.argsort(ms)[:3]]:  # near one of those that it reaches first
        p, push = np.append(start + 0.1 * ms.min() * np.array([1.0, 0.7, 0.4]), 0.5 * ms.min()), 1.0
        far = lambda p: np.linalg.norm(p[:3] - them, axis=1) + p[3] + high
        miss = lambda d: (d - ms) / (d + ms)  # between -1 and 1: one machine that lies does not move the others
        d = far(p)
        e = miss(d)
        for _ in range(60):  # Levenberg-Marquardt
            way = p[:3] - them
            J = np.column_stack([way / np.maximum(np.linalg.norm(way, axis=1), 1e-6)[:, None], np.ones(len(ms))]) * (2 * ms / (d + ms) ** 2)[:, None]
            new = p - np.linalg.solve(J.T @ J + np.diag(push * (J * J).sum(0) + 1e-9), J.T @ e)
            new[3] = max(new[3], 0.0)
            if (then := miss(far(new))) @ then < e @ e:
                p, d, e, push = new, far(new), then, max(push / 3, 1e-6)
            else:
                push = min(push * 4, 1e6)
        if best is None or e @ e < best[0]:
            best = e @ e, p
    return tuple(map(float, best[1][:3])), float(best[1][3])


class Remote(NamedTuple):
    """States that the validator did not see: a machine keeps them, and has told their digest."""
    at: int  # the pass
    side: str  # "x": what it received, "y": what it sent
    digest: str
    n: int  # tokens
    dtype: str
    parts: tuple[Part, ...]  # all that crossed the cut
    of: tuple[Part, ...]  # those the machine reads, or made

    @property
    def size(self) -> int:
        return self.n * row_bytes(self.dtype, self.parts)

    def opened(self, data: bytes) -> Packed:
        if digest(data) != self.digest:
            raise ValueError("these are not the states it used")
        return Packed(data, self.dtype, self.parts).check(self.n).pick(self.of)


class Told(NamedTuple):
    """What a machine had between its layers for a pass: it keeps, for each of these places, the sums of all the tokens and the numbers
    of some, and has told one digest of all of it. The numbers are in 16 bits: from 8, a layer now and then chooses other experts."""
    at: int  # the pass
    digest: str  # of those of the places
    pos: int
    n: int
    marks: tuple[tuple[Part, ...], ...]  # what it makes of what crosses each place
    side: int = 0  # the place that this is about
    dtype: str = "float16"  # of the numbers: "wide16", unless the machine has an older client

    @property
    def sizes(self) -> tuple[int, int, int]:
        parts = self.marks[self.side]
        return 16 * len(self.marks), 4 * self.n * sum(p.width for p in summed(parts)), len(sampled(self.pos, self.n)) * row_bytes(self.dtype, parts)

    @property
    def size(self) -> int:
        return sum(self.sizes)

    def opened(self, data: bytes) -> tuple[np.ndarray, np.ndarray]:
        """The sums, a row per token, and the numbers of some of them (sampled)."""
        (a, b, _), some = self.sizes, self.marks[self.side]
        if digest(data[:a]) != self.digest or digest(data[a:]) != data[16 * self.side:16 * self.side + 16].hex():
            raise ValueError("this is not what it had")
        return np.frombuffer(data[a:a + b], np.float32).reshape(self.n, -1), Packed(data[a + b:], self.dtype, some).check(len(sampled(self.pos, self.n))).read()

    @staticmethod
    def kept(seen: tuple[np.ndarray, np.ndarray], marks, dtype: str = "float16") -> list[bytes]:
        """What a machine keeps of a pass, for each place, from what its engine tells (LlamaCppShard.seen)."""
        cut = lambda rows, widths: np.split(rows, np.cumsum(widths)[:-1], axis=1)
        return [z.astype(np.float32).tobytes() + Packed.of(rows, dtype, some).data for z, rows, some in zip(
            cut(seen[0], [sum(p.width for p in summed(some)) for some in marks]), cut(seen[1], [sum(p.width for p in some) for some in marks]), marks)]


class BadStates(ValueError):
    """What the machine before sent cannot be read."""


class Peers:
    """The links of a machine, one from the machine before it and one to the next, and the states it keeps for the validator. beside: those
    it has for another validator (blin/seats.py). One port serves them all."""

    def __init__(self, port: int = 0, beside: "Peers | None" = None):
        self.port, self.server, self.all = port, None, beside.all if beside else []
        self.all.append(self)
        self.caller: tuple[int, bytes] | None = None  # (link, secret) of the machine that may call
        self.way = None  # (link, connection, what waits to leave) to the next machine
        self.pump = None
        self.parked: dict[int, list] = {}  # pass -> [what the validator asks, the states, since when]: whichever comes first waits
        self.drawn: dict[int, tuple] = {}  # those of the request drawn for the next audit
        self.states: dict[int, tuple] = {}  # pass -> (what it received; what it sent, if the validator has not seen it; what it had inside)
        self.texts: dict[int, list[int]] = {}  # sequence -> its passes
        self.over: deque[tuple[float, int]] = deque()  # passes to forget, and when
        self.deliver = lambda frame: None  # where a pass goes once it is complete

    async def listen(self):
        if self.port and not self.server:
            self.server = await websockets.serve(self.called, None, self.port, max_size=MOST, max_queue=4, compression=None, logger=quiet,
                                                 ping_interval=PING_S, ping_timeout=SILENT_S)

    def close(self):
        self.caller = None
        self.leave()
        self.all.remove(self)
        if self.server:
            self.server.close()
            self.server = None

    def leave(self):
        """Nothing more goes straight to the next machine."""
        self.way = None
        if self.pump:
            self.pump.cancel()

    # ---- the two ends of a link -----------------------------------------------------------------

    async def called(self, ws):
        """The machine before calls. We prove that we have the secret, then only read what was sealed with it."""
        try:
            first = json.loads(await asyncio.wait_for(ws.recv(), 10))
            me = next((p for p in self.all if p.caller and p.caller[0] == first["link"]), None)
            if not me:
                return
            caller = me.caller
            await ws.send(seal(caller[1], bytes.fromhex(first["nonce"])))
            async for frame in ws:
                if me.caller != caller:  # the line has changed
                    return
                h, states = unpack(unseal(caller[1], frame))
                me.arrive(h["pass"], 1, states)
        except (ValueError, KeyError, TypeError, TimeoutError, websockets.WebSocketException):
            pass  # a stranger, or a connection that ended

    async def reach(self, others: list) -> dict:
        return {"ms": await asyncio.gather(*(knock(*to) for to in others[:NEAR]))}

    async def dial(self, h: dict) -> dict:
        """Calls the next machine, and tells the round trip to it."""
        self.leave()
        key, nonce = bytes.fromhex(h["key"]), os.urandom(16)
        host = f"[{h['host']}]" if ":" in h["host"] else h["host"]
        ws = await websockets.connect(f"ws://{host}:{int(h['port'])}", open_timeout=5, max_size=2**16, compression=None,
                                      ping_interval=PING_S, ping_timeout=SILENT_S)
        try:
            await ws.send(json.dumps({"link": h["link"], "nonce": nonce.hex()}))
            if unseal(key, await asyncio.wait_for(ws.recv(), 5)) != nonce:
                raise PermissionError("this is not the machine the validator named")
            rtt = min([await (await ws.ping()) for _ in range(4)])
        except BaseException:
            await ws.close()
            raise
        queue = asyncio.Queue()

        async def pump():
            used = -WARM_S
            try:
                while True:
                    try:
                        p, states = await asyncio.wait_for(queue.get(), BEAT_S if time.monotonic() - used < WARM_S else None)
                    except TimeoutError:
                        await ws.pong()
                        continue
                    await ws.send(seal(key, pack({"pass": p}, states)))
                    used = time.monotonic()
            except websockets.WebSocketException:
                pass
            finally:
                await ws.close()
        self.way, self.pump = (h["link"], ws, queue), asyncio.create_task(pump())
        return {"rtt_ms": rtt * 1000}

    def send(self, link: int, p: int, states: bytes) -> bool:
        if not self.way or self.way[0] != link or self.way[1].state is not State.OPEN:
            return False
        self.way[2].put_nowait((p, states))
        return True

    # ---- passes ---------------------------------------------------------------------------------

    def arrive(self, p: int, side: int, what):
        """side 0: what the validator asks, 1: the states."""
        both = self.parked.setdefault(p, [None, None, time.monotonic()])
        both[side] = what
        if both[0] is not None and both[1] is not None:
            del self.parked[p]
            h, rest = both[0]
            self.deliver((h, both[1] + rest))

    def forget(self, seq: int | None, keep: bool = False):
        """A request is over (None: all of them, other layers are coming). keep: its text may go on."""
        now = time.monotonic()
        self.parked = {p: b for p, b in self.parked.items() if seq is not None and (b[0][0]["seq"] != seq if b[0] else now - b[2] < KEPT_S)}
        for s in [] if keep else [seq] if seq is not None else list(self.texts):
            self.end(s)

    def end(self, seq: int):
        """Nothing follows the text of a sequence any more."""
        now = time.monotonic()
        self.over.extend((now + KEPT_S, p) for p in self.texts.pop(seq, ()))
        while self.over and self.over[0][0] < now:
            self.states.pop(self.over.popleft()[1], None)

    def hand(self, h: dict, payload: bytes, y: bytes | Exception, inside=(), first=False) -> tuple[dict, bytes]:
        """A pass is computed: what the validator is told of it, once the states are on their way to the next machine. inside: what
        this machine keeps of what it had between its own layers, place by place. first: it holds the first layers, and gets tokens only."""
        told, x, failed = {}, None, isinstance(y, Exception)
        if h.get("from") or inside:  # what it may have to compute again, or to show
            x = payload[:-4 * h["n"]] if h["out"] == "s" and not first else payload
        if h.get("from"):
            told["x"] = digest(x)
        if failed:
            return told | {"bad": isinstance(y, BadStates)}, b""
        if h.get("to"):
            told |= {"y": digest(y), "sent": self.send(h["to"], h["pass"], y)}
        if h["pos"] == 0:
            self.end(h["seq"])  # another text begins there
        gone = told.get("sent", False)
        if inside:
            each = b"".join(bytes.fromhex(digest(one)) for one in inside)
            told["inside"] = digest(each)
        if gone or x is not None:
            self.states[h["pass"]] = x, y if gone else None, [each + one for one in inside]
            self.texts.setdefault(h["seq"], []).append(h["pass"])
        return told, b"" if gone else y

    def keep(self, passes: list[int]):
        """The request that the next audit may look at: its states stay here until another one is drawn, or other layers come."""
        self.drawn = {p: self.drawn.get(p) or self.states[p] for p in passes}

    def show(self, what: list) -> bytes:
        """What the validator asks for: [[pass, side]] (Remote, Told)."""
        some = [(self.drawn.get(p) or self.states[p], side) for p, side in what]
        return b"".join(kept[2][side] if isinstance(side, int) else kept["xy".index(side)] for kept, side in some)
