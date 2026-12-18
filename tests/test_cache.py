"""A conversation goes on from what its line holds, and never gets another answer for it. The real router and the loop of
the devices; the model is fake, and says something else as soon as it has not read exactly the right text.

    uv run python tests/test_cache.py      exit code 0 = pass
"""
import asyncio
import hashlib
import re
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
from blin.engines import MAX_DRAFT  # noqa: E402
from blin.router import GenerateRequest, Router, Worker  # noqa: E402
from blin.timing import Timing  # noqa: E402
from blin.worker import Batcher, Holder, session, shard_info  # noqa: E402
from scripts.bench import Engine  # noqa: E402
from test_speculation import Pipe  # noqa: E402


TOK = Router("qwen3.5-0.8b").tok
WORDS = [i for i in range(1000, 9000) if re.fullmatch(" [a-z]{4,}", TOK.decode([i]))]  # written one after the other, they
# are read as the same tokens: a conversation that comes back as text is the one that was written


class Model:
    """The next token depends on every token before it; the draft head is right two times out of three."""

    @staticmethod
    def next(ids):
        return WORDS[int.from_bytes(hashlib.blake2b(np.array(ids, np.int32).tobytes(), digest_size=4).digest(), "big") % len(WORDS)]

    def after(self, ids):
        text = list(ids)
        for _ in range(MAX_DRAFT):
            text.append(self.next(text))
        drafts = [t if t % 3 else 7 for t in text[len(ids) + 1:]]
        return text[len(ids)], np.array(drafts), np.full(len(drafts), 0.7)


QUESTIONS = ["How do I start running?", "How often?", "And what do I eat?", "My knees hurt."]


async def network(without=(), slots=3):
    router, tasks, engines = Router("qwen3.5-0.8b", slots=slots, without=without), [], []
    for l0, l1 in ((0, 10), (10, 24)):
        engine, holder = Engine(Model(), l0, l1, 24, Timing("gpu")), Holder()
        holder.engine, holder.info = engine, shard_info(engine, "fake", "qwen3.5-0.8b", "Q8_0", 1.0, slots)
        holder.batcher = Batcher(Timing("gpu"), engine, slots)
        w = Worker(Pipe(), {"name": f"layers {l0}-{l1}", "gpu": True, "shard": holder.info})

        async def compute(fn, *args):
            return fn(*args)
        tasks += [asyncio.create_task(router.pump(w)), asyncio.create_task(session(w.ws, holder, compute))]
        engines.append(engine)
    await asyncio.sleep(0)
    return router, engines, tasks


async def talk(router, name="", between=lambda turn: None, system=None, audit=None):
    said, answers = [{"role": "system", "content": system}] if system else [], []
    for i, q in enumerate(QUESTIONS):
        said.append({"role": "user", "content": name + q})
        answers.append(await router.generate(GenerateRequest(messages=said, max_tokens=24), audit=audit if i == 3 else []))
        said.append({"role": "assistant", "content": answers[-1]["text"]})
        between(i)
    return answers


def replay(calls, l0, l1):
    """What an audit does: the calls of one device, on another copy of its layers."""
    engine = Engine(Model(), l0, l1, 24, Timing("gpu"))
    for pos, x, out, y, check in calls:
        job = {"seq": 0, "pos": pos, "x": x, "out": out, "check": check}
        again = engine.one(job)
        assert y is None or check < 0 or out == "h" and np.allclose(again, y, atol=0.1) or out == "s" and again[0] == y[0], "the audit would fail"
    return len(calls)


async def main():
    words = lambda answers: [a["token_ids"] for a in answers]
    plain, _, tasks = await network(without=["cache"])
    want = await talk(plain)
    assert not any(a["cached_tokens"] for a in want)

    router, engines, more = await network()
    log = []
    got = await talk(router, audit=log)
    assert words(got) == words(want), "the cache changed an answer"
    assert got[0]["cached_tokens"] == 0 and all(a["cached_tokens"] > 0.8 * b["prompt_tokens"] for a, b in zip(got[1:], got))
    assert [calls[0][3] for *_, calls, _ in log] == [None, None] and all(replay(c, l0, l1) > 3 for _, l0, l1, c, _ in log)

    # five conversations at once on three slots: some lose their place, none its words
    many = await asyncio.gather(*(talk(router, f"{i}: ", system="Be brief.") for i in range(5)))
    alone = [await talk(plain, f"{i}: ", system="Be brief.") for i in range(5)]
    assert all(words(a) == words(b) for a, b in zip(many, alone))
    assert not any(w.seqs for w in router.workers) and all(len(w.holds) == 3 for w in router.workers)

    # a device that rested has forgotten the text: the line reads it again, and nobody is blamed
    for engine in engines:
        got = await talk(router, between=lambda turn: engine.texts.clear() if turn == 1 else None)
        assert words(got) == words(want) and [bool(a["cached_tokens"]) for a in got] == [False, True, False, True]
        assert not any(a["failovers"] for a in got)

    # new layers: what the devices held is gone with the old ones
    got = await talk(router, between=lambda turn: [w.set_shard(dict(w.shard)) for w in router.workers])
    assert words(got) == words(want) and not any(a["cached_tokens"] for a in got)

    for bad in ([], [{"role": "assistant", "content": "hi"}], [{"role": "user", "content": "a"}] * 2):
        try:
            GenerateRequest(messages=bad)
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")
    for t in tasks + more:
        t.cancel()
    print("ok")


asyncio.run(main())
