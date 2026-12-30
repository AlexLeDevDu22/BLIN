"""BLIN miner: lends this device's memory and compute to the subnet.

The miner finds the validators on chain and dials out to one over a WebSocket: no port to open, it
works behind a home router or on a phone network. Both sides prove their hotkey, then the miner
loads and serves whatever layers the validator assigns to it, sized to this device.

    uv run python -m blin.miner --hotkey m1
"""

import argparse
import asyncio
import json
import os
import platform
import time
import urllib.error
import urllib.request
from collections.abc import Callable

import bittensor as bt
from bittensor.sp_core import Keypair

from blin import common
from blin.engines import cards
from blin.timing import Timing
from blin.links import Peers
from blin.seats import LEAVE_S, Machine
from blin.worker import FEATURES, Desk, Holder, capabilities, computing, device_resources, dial, other_cards, serve, with_parent


ALONE_S = 120  # without any validator of the model it works for, a machine goes back to the main network
MEMBERS_S = 300  # the list of the validators is read again on chain this often


def answers(public: str, hotkey: str) -> bool:
    """Whether a validator is there, under the name it has on chain."""
    try:
        return json.load(urllib.request.urlopen(urllib.request.Request(f"{public}/api/identity", headers={"User-Agent": "BLIN"}), timeout=10))["hotkey"] == hotkey
    except (OSError, ValueError, KeyError):
        return False


async def find_validator(netuid: int, url: str | None) -> tuple[str, str]:
    """(WebSocket URL, hotkey) of the validator to serve: the one given, or the biggest on chain that answers. When it stops, its
    machines look here again, and go to the next one."""
    async with bt.Subtensor(common.NETWORK) as client:
        mg = await client.subnets.metagraph(netuid=netuid)
        validators = sorted(mg.validators, key=lambda n: -n.total_stake.rao)
        if not url:
            silent = None
            for n in validators:  # an https name first: it is reachable from anywhere
                if public := await common.published_url(client, n.hotkey):
                    found = public.replace("http", "ws", 1) + "/ws", n.hotkey
                    if await asyncio.to_thread(answers, public, n.hotkey):
                        return found
                    silent = silent or found
            if silent:  # none answers: wait for the biggest
                return silent
    permitted = {n.hotkey for n in validators}
    if url:
        base = url.replace("ws", "http", 1).rsplit("/ws", 1)[0]
        hotkey = json.load(urllib.request.urlopen(f"{base}/api/identity", timeout=10))["hotkey"]
    else:
        best = next((n for n in validators if n.axon and not n.axon.startswith("0.0.0.0")), None)
        if not best:
            raise LookupError("no validator has published an endpoint on this subnet yet")
        url, hotkey = f"ws://{best.axon}/ws", best.hotkey
    if hotkey not in permitted:  # only a validator with a permit can pay: never work for anyone else
        raise LookupError(f"{hotkey} is not a validator of subnet {netuid}")
    return url, hotkey


def ask_key(url: str, key: Keypair, validator: str) -> str:
    """What to type for a miner to use the whole model: half of the tokens it computed, and that were checked, are its own."""
    base = url.replace("ws", "http", 1).rsplit("/ws", 1)[0]
    h = bt.http_auth.sign(key, method="POST", path="/api/key", receiver_ss58=validator)
    try:
        r = json.load(urllib.request.urlopen(urllib.request.Request(f"{base}/api/key", b"", {**h, "User-Agent": "BLIN"}), timeout=30))
    except urllib.error.HTTPError as e:
        raise SystemExit(f"the validator refused: {json.loads(e.read() or b'{}').get('detail', e.reason)}") from e
    if r.get("relay"):  # it works for another model of the network
        return ask_key(r["relay"].replace("http", "ws", 1) + "/ws", key, validator)
    return (f"This machine may ask for {r['tokens']:,} tokens now. In any program that speaks OpenAI's API, for an hour:\n"
            f"  address  {base}/v1\n  key      {r['key']}")


def handshake(key: Keypair, validator: str) -> tuple[Callable, Callable]:
    """Both sides prove their hotkey: the device signs its request, and the validator what was in that signature. Returns the
    headers of a request, and the check of the validator's answer."""
    sent = {}

    def headers() -> dict:
        h = bt.http_auth.sign(key, method="GET", path="/ws", receiver_ss58=validator)
        sent["nonce"] = h[bt.http_auth.HEADER_NONCE]
        return h

    def check(frame: dict):
        caller = bt.http_auth.verify(frame["auth"], sent["nonce"].encode(), method="WELCOME", path="/ws",
                                     self_hotkey_ss58=key.ss58_address, expected_crypto_type=1)
        if caller.hotkey_ss58 != validator:
            raise PermissionError("the validator did not prove its hotkey")
    return headers, check


async def everywhere(key: Keypair, hello: dict, holder: Holder, port: int):
    """Works for all the validators of the subnet at once (blin/seats.py). It reads on chain, by itself, who they are and what they weigh. And it
    goes to the network of another model when two thirds of the stake send it there: the same validators, at the same addresses, under /m/."""
    netuid, members, looked = common.netuid(), {}, 0.0
    first, hello = Peers(port), {**hello, **FEATURES, "moves": False, "port": port or None}
    orders: dict[str, tuple[int, int]] = {}  # of the network of each model: the last one, or an old one could be told again
    await first.listen()

    async def work(model: str, compute) -> str:
        """In the network of this model, until it is sent to another one: returns which."""
        nonlocal members, looked
        path, calls, seen = f"/m/{model}" * bool(model), {}, time.monotonic()
        desk = Desk(holder, compute)
        machine = Machine(f"{netuid}{'/' * bool(model)}{model}", f"{key.ss58_address}/{hello['part']}", holder, compute, desk.drop)
        machine.no = orders.get(model, machine.no)

        async def call(validator: str):
            peers, (headers, check) = Peers(beside=first), handshake(key, validator)

            def welcome(frame):
                check(frame)
                print(f"validator {validator} verified: uid {frame['uid']} on subnet {frame['netuid']}, model {frame['model']} {frame['quant']}", flush=True)
            try:
                while validator in members:
                    try:
                        await dial(members[validator][0].replace("http", "ws", 1) + path + "/ws", hello, holder, headers, welcome, 3, compute, peers,
                                   desk=desk, machine=machine, who=validator)
                    except Exception as e:  # unreachable, or not who it says: the others go on
                        print(f"validator {validator}: {type(e).__name__} {e}", flush=True)
                        await asyncio.sleep(5)
            finally:
                peers.close()
        try:
            while machine.to is None:
                if time.monotonic() - looked > (MEMBERS_S if members else 10):
                    looked = time.monotonic()
                    try:
                        async with bt.Subtensor(common.NETWORK) as client:
                            members = await common.members(client, netuid)
                    except Exception as e:  # the chain may be away: those that we know are still there
                        print(f"the chain does not answer: {type(e).__name__} {e}", flush=True)
                    if not members:
                        print("waiting for a validator", flush=True)
                machine.members = {hk: stake for hk, (_, stake) in members.items()}
                for hk in members:
                    if hk not in calls or calls[hk].done():
                        calls[hk] = asyncio.create_task(call(hk))
                if machine.there:
                    seen = time.monotonic()
                elif model and time.monotonic() - seen > ALONE_S:  # this model went back to sleep
                    return ""
                await asyncio.sleep(0.5)
            await machine.until(lambda: not machine.grants, LEAVE_S)  # the other validators finish what they do here
            await asyncio.sleep(0.5)
            return machine.to
        finally:
            orders[model] = machine.no
            for task in calls.values():
                task.cancel()
            await asyncio.gather(*calls.values(), return_exceptions=True)
            desk.task.cancel()
            await compute(holder.load, None, None, None, None)

    async with computing(holder) as compute:
        model = ""
        while True:
            model = await work(model, compute)
            print(f"the council sends this machine to {model or 'the main network'}", flush=True)


async def run(a):
    wallet = common.wallet(a.wallet, a.hotkey)
    me = wallet.hotkey.ss58_address
    netuid = common.netuid()
    if a.key:
        url, validator = await find_validator(netuid, a.validator)
        return print(ask_key(url, wallet.hotkey, validator))
    cpus = device_resources()[0]
    card = None if a.cpu or not cards() else a.card or 0
    os.environ["BLIN_CARD"] = str(card or 0)
    # BLIN_SIM_SCALE: a whole simulation runs that many times slower, so that one laptop can run every device
    timing = Timing(a.like, a.slow * float(os.environ.get("BLIN_SIM_SCALE") or 1)) if a.like else None
    holder = Holder(a.threads or max(1, round(cpus)), 99 if card is not None or os.environ.get("BLIN_ENGINE") and not a.cpu else 0, cheat=a.cheat,
                    timing=timing, idle=float(os.environ.get("BLIN_IDLE_UNLOAD") or 0))
    hello = capabilities(f"{a.label or platform.node()} card {a.card + 1}" if a.card else a.label, a.mem_mib, card)
    if a.like:
        hello["gpu"] = "simulated" if a.like == "gpu" else None
    print(f"miner {a.hotkey} ({me}): {hello}", flush=True)
    port = a.port and a.port + (a.card or 0)
    if not a.validator:
        return await everywhere(wallet.hotkey, hello, holder, port)
    while True:
        try:
            url, validator = await find_validator(netuid, a.validator)
        except Exception as e:
            print(f"waiting for a validator: {e}", flush=True)
            await asyncio.sleep(10)
            continue
        headers, check = handshake(wallet.hotkey, validator)

        def welcome(frame):
            check(frame)
            print(f"validator {validator} verified: uid {frame['uid']} on subnet {frame['netuid']}, "
                  f"model {frame['model']} {frame['quant']}", flush=True)

        try:
            await serve(url, hello, holder, headers, welcome, stop_after_errors=3, port=port)
        except Exception as e:  # unreachable or untrusted validator: look it up on chain again
            print(f"validator {url}: {type(e).__name__} {e}", flush=True)
            await asyncio.sleep(5)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wallet", default="miner")
    ap.add_argument("--hotkey", required=True)
    ap.add_argument("--validator", help="ws://HOST:PORT/ws: work for this validator only, and do what it says (default: for all those of the "
                                        "subnet at once, by the decisions that two thirds of the stake signed)")
    ap.add_argument("--label", help="name shown on the dashboard (default: host name)")
    ap.add_argument("--mem-mib", type=float, help="memory given to BLIN (default: the container's limit, "
                                                   "or half of this machine's memory)")
    ap.add_argument("--port", type=int, default=0, help="a port of this machine that can be reached from the internet: the other "
                                                       "machines of its line then send it their results directly, which makes it faster")
    ap.add_argument("--key", action="store_true", help="print a key to ask the network's model your own questions, on what this miner "
                                                       "computed; the miner itself runs elsewhere")
    ap.add_argument("--threads", type=int, default=0, help="CPU threads (default: the cores available)")
    ap.add_argument("--cpu", action="store_true", help="do not use the GPU")
    ap.add_argument("--card", type=int, metavar="N", help="only use this graphics card, the first one being 0 (default: all of them, each as "
                                                          "a machine of its own, under the same hotkey; the memory given is for each card)")
    ap.add_argument("--like", help="SIMULATION ONLY: take the time of another device for every pass: cpu or gpu, as "
                                   "measured on a real one (blin/calibration)")
    ap.add_argument("--slow", type=float, default=1.0, metavar="FACTOR",
                    help="with --like: its speed, FACTOR times 0.7 ms per layer (a Raspberry Pi 5 is 4)")
    ap.add_argument("--cheat", type=float, nargs="?", const=0.0, metavar="AFTER",
                    help="TEST ONLY: answer without computing (after AFTER seconds of honest work), "
                         "to see the audits catch it")
    a = ap.parse_args()
    with_parent()
    if a.card is None and not a.cpu and not a.key:
        other_cards()
    asyncio.run(run(a))


if __name__ == "__main__":
    main()
