"""Hello-world BLIN miner (stage 0): answers signed challenges from validators.

Run: uv run python -m blin.miner --hotkey m1 --port 8101
"""
import argparse
import asyncio
import time

import bittensor as bt
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request

from blin import common

p = argparse.ArgumentParser()
p.add_argument("--wallet", default="miner")
p.add_argument("--hotkey", required=True)
p.add_argument("--port", type=int, required=True)
p.add_argument("--ip", default=None, help="IP published on chain (default: this machine's LAN IP; the chain rejects 127.0.0.1)")
args = p.parse_args()
if args.ip is None:
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("10.255.255.255", 1))  # no packet is sent; just picks the outgoing interface
        args.ip = s.getsockname()[0]

wallet = common.wallet(args.wallet, args.hotkey)
MY_HOTKEY = wallet.hotkey.ss58_address
NETUID = common.netuid()
app = FastAPI()
_validators: dict = {"at": 0.0, "hotkeys": set()}


async def validator_hotkeys() -> set:
    if time.time() - _validators["at"] > 60:  # refresh the metagraph at most once a minute
        async with bt.Subtensor(common.NETWORK) as client:
            mg = await client.subnets.metagraph(netuid=NETUID)
        hotkeys = {n.hotkey for n in mg.validators}
        # Only permit-holding validators may call us; standard Bittensor hotkeys are sr25519 (type 1).
        bt.http_auth.configure_verifier(MY_HOTKEY, trusted_sender_schemes={h: 1 for h in hotkeys})
        _validators.update(at=time.time(), hotkeys=hotkeys)
    return _validators["hotkeys"]


async def authenticated(request: Request) -> bt.http_auth.Caller:
    body = await request.body()
    target = request.scope["raw_path"].decode()
    if request.scope["query_string"]:
        target += "?" + request.scope["query_string"].decode()
    await validator_hotkeys()  # refreshes the trusted-sender list used by verify()
    try:
        caller = bt.http_auth.verify(request.headers, body, method=request.method,
                                     path=target, self_hotkey_ss58=MY_HOTKEY)
    except bt.http_auth.AuthError as e:
        raise HTTPException(status_code=401, detail=str(e))
    if caller.hotkey_ss58 not in await validator_hotkeys():
        raise HTTPException(status_code=403, detail="caller is not a validator on this subnet")
    return caller


@app.post("/challenge")
async def challenge(request: Request, caller: bt.http_auth.Caller = Depends(authenticated)):
    payload = await request.json()
    return {"answer": common.expected_answer(payload["challenge"], MY_HOTKEY)}


async def main():
    async with bt.Subtensor(common.NETWORK) as client:
        r = await client.execute(bt.ServeAxon(netuid=NETUID, ip=args.ip, port=args.port), wallet)
        if not r.success:  # rate-limited re-publish is fine if the endpoint is unchanged
            print(f"serve-axon: {r.error.code} — {r.error.remediation}")
    print(f"miner {args.hotkey} ({MY_HOTKEY}) on {args.ip}:{args.port}, netuid {NETUID}")
    await uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=args.port, log_level="warning")).serve()


if __name__ == "__main__":
    asyncio.run(main())
