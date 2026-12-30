"""A server with two graphics cards and one key: each card is a machine of its own in the lines, they share the pay, the reputation and
the bans of the key, and stop together. With the real validator, miner and engine, on the cards of the computer, or on some that a Mac
simulates; only the chain is fake. Needs the model on disk: uv run python tests/test_cards.py"""

import asyncio
import json
import os
import re
import subprocess
import sys
import time
import urllib.request

import numpy as np
from test_relays import BIG, SAID, alone, port, post, stage, until

from blin import miner, validator
from blin.engines import LlamaCppShard, cards, gguf_path
from blin.validator import NTH


MAC = sys.platform == "darwin"  # it makes as many cards as we want out of its own
MOST = 8 if MAC else min(8, len(cards()))


def some(n: int) -> dict[str, str]:
    """The environment of a computer with n cards."""
    return {"GGML_METAL_DEVICES": str(n)} if MAC else {k: ",".join(map(str, range(n))) for k in ("CUDA_VISIBLE_DEVICES", "HIP_VISIBLE_DEVICES")}


def shared_out():
    """The layers of a shard, spread over the cards that one process computes on: evenly, and with the same bits as on a single one."""
    gguf, x = gguf_path(BIG, "Q8_0"), np.random.default_rng(0)
    x = x.normal(size=(9, 1024)).astype(np.float32)
    said = {}
    for n in (1, MOST):
        os.environ |= some(n)
        with open(f"{os.environ.get('TMPDIR', '/tmp')}/blin-cards.log", "w+") as log:
            e = LlamaCppShard(gguf, 8, 16, n_ctx=512, log=log)
            y = e.forward(0, 0, x, "h")
            e.close()
            log.seek(0)
            said[n] = y, [line.split()[1] for line in log if re.search(r" (MTL|CUDA|ROCm)\d+\S* +model buffer size", line)]
    for name in some(1):
        del os.environ[name]
    assert [*map(len, (said[1][1], {*said[MOST][1]}))] == [1, MOST], (said[1][1], said[MOST][1])
    assert np.array_equal(said[1][0], said[MOST][0])
    print(f"ok    8 layers on {MOST} cards: some on each, and the same bits as on one card")


async def server():
    keys, uids, written, _, make = stage("ab")
    at = port()
    alone(keys["validator"], f"http://127.0.0.1:{at}")
    v = make(BIG, "Q8_0", at, None)
    v.owner_uid = uids[keys["b"].ss58_address]  # it gets the weight that nobody earned, and burns it
    asyncio.create_task(v.run())
    base, here, me = f"http://127.0.0.1:{at}", lambda: v.router.workers, keys["a"].ss58_address
    await until("the validator answers", lambda: any("listens" in x for x in SAID) or v.block, 20)

    def start(host: str) -> subprocess.Popen:
        return subprocess.Popen([sys.executable, __file__, "miner", base, host, "--hotkey", "a", "--mem-mib", "1300", "--threads", "2"],
                                env=os.environ | some(2), stdout=subprocess.DEVNULL)
    first = start("rack-1")
    try:
        await until("both cards have a line", lambda: v.router.chains() and all(map(v.router.trusted, v.router.chains()[0])), 120)
        line, = v.router.chains()
        assert len(line) == 2 and {w.hotkey for w in line} == {me} and len({w.id for w in line}) == 2, [w.id for w in line]
        assert sorted(w.uid for w in line) == [uids[me], uids[me] + NTH] and sorted(w.name for w in line) == ["rack-1", "rack-1 card 2"]
        code, _, said = await asyncio.to_thread(post, f"{base}/v1/chat/completions", {
            "model": BIG, "messages": [{"role": "user", "content": "Name three colours."}], "max_tokens": 16})
        assert code == 200 and said["choices"][0]["message"]["content"]
        print("ok    one key, two cards: two machines of the same line, that answer together")

        await until("it is paid", lambda: written and written[-1].get(uids[me]), 60)
        assert [*written[-1]] == [uids[me]], written[-1]
        seen = json.load(await asyncio.to_thread(urllib.request.urlopen, f"{base}/api/state"))["devices"]
        assert len(seen) == 2 and abs(sum(d["pay_share"] for d in seen) - 1) < 0.01, seen
        print("ok    their work is paid once, to their key")

        validator.PARTS = 3
        second = start("rack-2")  # the same key on another computer: one more place, then none
        try:
            await until("a third machine", lambda: len(here()) == 3, 40)
            await asyncio.sleep(6)
            assert len(here()) == 3 and len({w.uid for w in here()}) == 3, [w.uid for w in here()]
        finally:
            second.kill()
        await until("the other card of that computer stops with it", lambda: len(here()) == 2, 20)
        print("ok    the same key on another computer: its cards come in, up to the limit, and stop together")

        s = v.known(me)
        s.drops, s.down = [], (0.0, frozenset())
        for w in here():
            v.drop(w)
        assert len(s.drops) == 1, "a server that restarts lets its lines down once, not once for each card"
        v.drop(here()[0])
        assert len(s.drops) == 2, "the same card twice is twice"
        v.caught(next(w for w in here() if w.name.endswith("card 2")), "was a test")
        assert {w.role for w in here()} == {"banned"}, [w.role for w in here()]
        await until("no pay any more", lambda: not written[-1].get(uids[me]), 40)
        print("ok    one card caught: the whole key is out")
    finally:
        first.terminate()
    await until("they are gone", lambda: not here(), 20)


def lend():
    """The miner's own program, with a fake chain and the name of a computer that we choose."""
    _, _, base, host, *rest = sys.argv
    keys = stage("ab")[0]

    class Nothing:
        def __init__(self, *_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass
    alone(keys["validator"], base)
    miner.bt.Subtensor, miner.platform.node, sys.argv = Nothing, lambda: host, [sys.argv[0], *rest]
    miner.main()


if __name__ == "__main__":
    if sys.argv[1:2] == ["miner"]:
        lend()
    t0 = time.time()
    shared_out()
    try:
        asyncio.run(server())
    finally:
        print(f"{time.time() - t0:.0f} s", flush=True)
    os._exit(0)
