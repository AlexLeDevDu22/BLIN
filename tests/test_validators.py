"""A subnet with many validators: each draws its own audits of the first one and writes its own weights (blin/second.py), then Yuma consensus puts them
together. The first one favours a friend and bans a victim for nothing: what do these two receive, for each share of the stake that it holds?
Then the first validator stops: its machines find the next one. Nothing real but the rules, in 10 seconds: uv run python tests/test_validators.py"""

import asyncio
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace as Is

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin import common, miner
from blin.second import Ledger

EPOCH_S, FRIEND, VICTIM = 1200, 0, 1  # a validator writes its weights every 20 minutes; two miners the first validator lies about
KAPPA = 0.5  # the stake that must agree, Bittensor's default


def yuma(stake: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """What each miner receives: no weight counts above what validators with half of the stake give at least."""
    stake, weights = stake / stake.sum(), weights / np.maximum(weights.sum(1, keepdims=True), 1e-12)
    agreed = np.array([max((w for w in col if stake[col >= w].sum() > KAPPA), default=0.0) for col in weights.T])
    rank = stake @ np.minimum(weights, agreed)
    return rank / max(rank.sum(), 1e-12)


def played(others: int, miners: int, every: float, epochs: int = 4, seed: int = 0) -> np.ndarray:
    """The weights of a first validator that lies, then of the others, which look at one of its audits every `every` seconds."""
    rng = np.random.default_rng(seed)
    speed = rng.uniform(1, 4, miners)  # what each machine really makes in a second
    ledgers, first, no = [Ledger() for _ in range(others)], np.zeros(miners), 0
    rounds = 4  # audits of each machine by the first validator between two writes
    for _ in range(epochs):
        waiting, told = [[] for _ in ledgers], np.zeros(miners)
        for _ in range(rounds):
            news = []
            for uid in map(int, rng.permutation(miners)):
                no += 1
                owed = speed[uid] * EPOCH_S / rounds
                paid = {FRIEND: 10 * owed, VICTIM: 0.0}.get(uid, owed)  # the friend's work is made up, and paid ten times
                news.append({"no": no, "hotkey": str(uid), "uid": uid, "status": "fail" if uid == VICTIM else "pass", "paid": paid, "owed": owed})
                told[uid] += paid
            for ledger, wait in zip(ledgers, waiting):
                for d in news:
                    ledger.listed(d)
                wait += news
                for _ in range(int(EPOCH_S / every / rounds)):
                    if wait:
                        d = ledger.pick(wait)
                        wait.remove(d)
                        ledger.replayed(d, d["uid"] != FRIEND, False)
        first = 0.3 * told / EPOCH_S + 0.7 * first
        last = [ledger.epoch(EPOCH_S) for ledger in ledgers]
    return np.array([first] + [[w.get(uid, 0.0) for uid in range(miners)] for w in last]), speed / speed.sum()


def consensus():
    print(f"{'validators':>10} {'miners':>7} {'stake of the liar':>18} {'its friend gets':>16} {'its victim gets':>16} {'(fair share)':>13}")
    for others, miners, every in ((1, 20, 30), (4, 20, 30), (15, 20, 30), (63, 20, 30), (15, 250, 2)):
        weights, fair = played(others, miners, every)
        for liar in (0.9, 0.6, 0.4, 0.1):
            got = yuma(np.array([liar] + [(1 - liar) / others] * others), weights)
            print(f"{others + 1:>10} {miners:>7} {liar:>18.0%} {got[FRIEND]:>16.1%} {got[VICTIM]:>16.1%} {fair[VICTIM]:>13.1%}")
            if liar < 0.5:  # the others hold most of the stake: the lie pays nothing, and the victim is paid
                assert got[FRIEND] == 0 and got[VICTIM] > 0.5 * fair[VICTIM], (others, miners, liar, got[:2], fair[:2])
        assert not weights[1:, FRIEND].any() and weights[1:, VICTIM].all()  # each one sees it by itself, whatever its stake
    print("  PASS  from 2 to 64 validators: a first one that lies is outvoted as soon as the others hold most of the stake")


class Identity(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200), self.end_headers()
        self.wfile.write(json.dumps({"hotkey": self.server.hotkey}).encode())

    def log_message(self, *_):
        pass


async def next_one():
    servers, urls = [], {}
    for hotkey in ("big", "middle", "impostor"):
        s = HTTPServer(("127.0.0.1", 0), Identity)
        s.hotkey = hotkey if hotkey != "impostor" else "somebody else"
        threading.Thread(target=s.serve_forever, daemon=True).start()
        servers.append(s)
        urls[hotkey] = f"http://127.0.0.1:{s.server_port}"
    order = ["impostor", "big", "middle"]
    neurons = [Is(hotkey=h, total_stake=Is(rao=100 - i), axon=None) for i, h in enumerate(order)]

    class Chain:
        def __init__(self, *_):
            async def metagraph(netuid):
                return Is(validators=neurons)
            self.subnets = Is(metagraph=metagraph)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

    async def published(_, hotkey):
        return urls[hotkey]
    miner.bt, common.published_url = Is(Subtensor=Chain), published
    assert (await miner.find_validator(733, None))[1] == "big"  # the one with more stake does not prove its name
    servers[0].shutdown(), servers[0].server_close()
    assert await miner.find_validator(733, None) == (urls["middle"].replace("http", "ws") + "/ws", "middle")
    print("  PASS  when a validator stops, its machines find the next one on chain; one under a false name is left aside")


if __name__ == "__main__":
    consensus()
    asyncio.run(next_one())
