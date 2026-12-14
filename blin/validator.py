"""Hello-world BLIN validator (stage 0): challenges every miner, scores, sets weights.

Run: uv run python -m blin.validator
"""
import argparse
import asyncio
import secrets

import bittensor as bt
import httpx

from blin import common

p = argparse.ArgumentParser()
p.add_argument("--wallet", default="validator")
p.add_argument("--hotkey", default="default")
p.add_argument("--interval", type=float, default=12.0, help="seconds between rounds")
p.add_argument("--rounds", type=int, default=0, help="0 = run forever")
args = p.parse_args()

wallet = common.wallet(args.wallet, args.hotkey)
NETUID = common.netuid()
ALPHA = 0.3  # EMA smoothing: one lucky/unlucky round must not swing weights


class HotkeyAuth(httpx.Auth):
    requires_request_body = True

    def __init__(self, receiver_ss58: str):
        self.receiver = receiver_ss58

    def auth_flow(self, request):
        request.headers.update(bt.http_auth.sign(
            wallet, method=request.method, path=request.url.raw_path.decode(),
            body=request.content, receiver_ss58=self.receiver))
        yield request


async def query(neuron) -> float:
    challenge = secrets.token_hex(16)
    try:
        async with httpx.AsyncClient(base_url=f"http://{neuron.axon}", timeout=5) as http:
            r = await http.post("/challenge", json={"challenge": challenge},
                                auth=HotkeyAuth(neuron.hotkey))
            r.raise_for_status()
            ok = r.json().get("answer") == common.expected_answer(challenge, neuron.hotkey)
            return 1.0 if ok else 0.0
    except (httpx.HTTPError, ValueError):
        return 0.0


async def main():
    scores: dict[int, float] = {}
    me = wallet.hotkey.ss58_address
    n = 0
    async with bt.Subtensor(common.NETWORK) as client:
        while not args.rounds or n < args.rounds:
            n += 1
            mg = await client.subnets.metagraph(netuid=NETUID)
            miners = [x for x in mg if x.axon and x.hotkey != me and not x.axon.startswith("0.0.0.0")]
            results = await asyncio.gather(*(query(x) for x in miners))
            for x, s in zip(miners, results):
                scores[x.uid] = ALPHA * s + (1 - ALPHA) * scores.get(x.uid, 0.0)
            live = {uid: s for uid, s in scores.items() if s > 0}
            print(f"round {n}: " + ", ".join(f"uid{x.uid}={s:.0f}" for x, s in zip(miners, results))
                  + f" | ema {({u: round(s, 2) for u, s in scores.items()})}")
            if live:
                try:
                    r = await client.execute(bt.SetWeights(netuid=NETUID, uids=list(live),
                                                           weights=list(live.values())), wallet)
                    print("  set_weights:", "ok" if r.success else f"{r.error.code} — {r.error.remediation}")
                except bt.ChainError as e:  # e.g. weights rate limit: keep scoring, retry next round
                    print("  set_weights skipped:", e)
            await asyncio.sleep(args.interval)


if __name__ == "__main__":
    asyncio.run(main())
