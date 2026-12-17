"""Register the testnet subnet the moment the global rate-limit window opens.

You type the coldkey password once (never stored on disk); the script then detaches,
waits for the window, and submits during block open-1: the transaction pool validates it
as the next block, so it lands in the very first block of the window.

    python scripts/snipe_subnet.py --topic <ntfy-topic>         # real run
    python scripts/snipe_subnet.py --topic <ntfy-topic> --dry   # no password, no signing
"""
import argparse
import asyncio
import os
import sys
import time
import urllib.request

import bittensor as bt

p = argparse.ArgumentParser()
p.add_argument("--wallet", default="blin-owner")
p.add_argument("--hotkey", default="default")
p.add_argument("--network", default="test")
p.add_argument("--max-cost", type=float, default=1.5, help="refuse if registration costs more TAO")
p.add_argument("--topic", default="", help="ntfy.sh topic for phone notifications")
p.add_argument("--log", default=os.path.expanduser("~/blin/snipe.log"))
p.add_argument("--dry", action="store_true", help="plan only: no password, no submission")
args = p.parse_args()
assert args.network != "finney", "testnet only"
S = bt.storage.SubtensorModule


def log(msg):
    print(time.strftime("[%H:%M:%S] ") + msg, flush=True)


def notify(title, body, prio="default"):
    if args.topic:
        try:
            req = urllib.request.Request(f"https://ntfy.sh/{args.topic}", data=body.encode(),
                                         headers={"Title": title, "Priority": prio, "Tags": "satellite"})
            urllib.request.urlopen(req, timeout=10)
        except Exception as e:
            log(f"notify failed: {e}")


async def window(c):
    """(current block, first block where a new registration is allowed)."""
    b = int(await c.query(bt.storage.System.Number))
    last = int(await c.query(S.LastRateLimitedBlock, ["NetworkLastRegistered"]))
    return b, last + int(await c.query(S.NetworkRateLimit))


async def owned(c, coldkey_ss58):
    """NetUID of a subnet this coldkey already owns, or None."""
    owners = await asyncio.gather(*[c.query(S.SubnetOwner, [n]) for n in range(1, 1025)])
    return next((n for n, o in enumerate(owners, 1) if str(o) == coldkey_ss58), None)


async def main(signer, hotkey_ss58, coldkey_ss58):
    intent = bt.RegisterSubnet(hotkey_ss58=hotkey_ss58)
    async with bt.Subtensor(args.network) as c:
        if args.dry:
            b, open_at = await window(c)
            log(f"block {b}, window opens at {open_at} (~{(open_at - b) * 12 // 60} min)")
            log(f"cost: {(await c.subnets.subnet_registration_cost()).tao} TAO")  # same call as the real run
            log(f"plan: {await c.plan(intent, signer)}")
            return
        # Also after a lost connection: the submission may have gone through, never pay for a second subnet.
        netuid = await owned(c, coldkey_ss58)
        if netuid is not None:
            log(f"REGISTERED: this coldkey owns subnet {netuid}")
            notify("BLIN subnet registered!", f"NetUID {netuid}. Details in {args.log}", "urgent")
            return
        announced = None
        while True:
            b, open_at = await window(c)
            if open_at != announced:
                log(f"block {b}: window opens at block {open_at} (~{max(0, open_at - b) * 12 // 60} min)")
                announced = open_at
            if b < open_at - 1:
                # Sleep until ~2 blocks before, then poll every 2 s.
                await asyncio.sleep(max(2, min(300, (open_at - 2 - b) * 12)))
                continue
            cost = (await c.subnets.subnet_registration_cost()).tao
            if cost > args.max_cost:  # the SDK cannot cap this spend, so we check it ourselves
                log(f"cost {cost} TAO above --max-cost {args.max_cost}: not submitting")
                notify("BLIN sniper stopped", f"Registration cost {cost} TAO is above {args.max_cost}.", "high")
                return
            log(f"block {b}: submitting (cost {cost} TAO)")
            try:
                r = await c.execute(intent, signer,
                                    wait_for_finalization=False, shielded=False)
            except bt.ChainError as e:  # rate limit: someone was faster, or too early by one block
                log(f"rejected: {e}")
                await asyncio.sleep(2)
                continue
            if r.success:
                netuid = r.data.get("netuid")
                log(f"REGISTERED: {r}")
                notify("BLIN subnet registered!", f"NetUID {netuid}. Details in {args.log}", "urgent")
                return
            log(f"failed: {r.message}")
            await asyncio.sleep(2)


wallet = bt.Wallet(name=args.wallet, hotkey=args.hotkey)
hotkey_ss58 = wallet.hotkeypub.ss58_address if hasattr(wallet, "hotkeypub") else wallet.hotkey.ss58_address
signer = wallet  # dry run: public view only
if not args.dry:
    # Prompts for the password; the unlocked key lives only in this process's memory.
    signer = wallet.unlock_coldkey()
    assert signer.ss58_address == wallet.coldkeypub.ss58_address
    if os.fork():  # detach: the parent returns the terminal, the child keeps waiting
        print(f"Armed. Log: {args.log}. You can close this terminal.")
        sys.exit(0)
    os.setsid()
    f = open(args.log, "a", buffering=1)
    os.dup2(f.fileno(), 1), os.dup2(f.fileno(), 2)
    sys.stdin = open(os.devnull)
if not args.dry:
    notify("BLIN sniper armed", "Waiting for the window. You can close the terminal.", "low")
errors = 0
while True:
    try:
        asyncio.run(main(signer, hotkey_ss58, wallet.coldkeypub.ss58_address))
        break
    except Exception as e:
        errors += 1
        log(f"error {errors}: {e!r}")
        if args.dry or errors >= 100:
            notify("BLIN sniper crashed", repr(e)[:300], "high")
            raise
        if errors == 1:  # one alert is enough, the log has the rest
            notify("BLIN sniper: error, retrying", repr(e)[:300], "high")
        time.sleep(5)
