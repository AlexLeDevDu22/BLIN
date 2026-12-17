"""Puts your devices on BLIN's testnet subnet: run it once, type the owner wallet's password once.

    uv run python -m blin.devices

It makes a separate wallet, `blin-devices`, for the devices (on Bittensor, the rewards of miners that belong
to a subnet's owner are burned), sends it 2 test TAO and registers two devices: `mac` and `pi`. That wallet
has no password, because the validator uses it to register the phones that join from the app. It must never
hold anything but worthless test TAO: this script refuses to run on the main network.
"""
import argparse
import asyncio
import os
import sys

if __name__ == "__main__":  # before blin.common reads them; the validator also imports this module
    os.environ.setdefault("BLIN_NETWORK", "test")
    os.environ.setdefault("BLIN_NETUID", "733")
    os.environ.setdefault("BT_WALLET_PATH", os.path.expanduser("~/.bittensor/wallets"))

import bittensor as bt
from bittensor._generated import calls

from blin import common

MAX_BURN = 0.01  # TAO: never pay more to register one device (the subnet's minimum is 0.0005)


async def main(a):
    devices = common.wallet(a.devices, "mac")
    if not devices.coldkey_file.exists_on_device():
        devices.create_new_coldkey(use_password=False, suppress=True)
        print(f"wallet {a.devices} created")
    address = devices.get_coldkey().ss58_address
    hotkeys = {}
    for name in a.hotkeys:
        w = common.wallet(a.devices, name)
        if not w.hotkey_file.exists_on_device():
            w.create_new_hotkey(suppress=True)
        hotkeys[name] = w.hotkey.ss58_address
    async with bt.Subtensor(common.NETWORK) as c:
        have = (await c.balances.get(address)).tao
        if have < a.tao / 2:
            owner = common.wallet(a.owner, "default")
            print(f"Sending {a.tao} test TAO from {a.owner} to {a.devices} ({address}).", flush=True)
            r = await c.execute(bt.Transfer(dest_ss58=address, amount_tao=a.tao), owner.unlock_coldkey(), shielded=False)
            if not r.success:
                sys.exit(f"transfer refused: {r.message}")
        for name, hotkey in hotkeys.items():
            print(await register(c, devices.get_coldkey(), hotkey, name), flush=True)
    print("Done. Your devices are on subnet", common.netuid())


async def register(c, coldkey, hotkey: str, name: str) -> str:
    """Registers a device's hotkey, at the subnet's current price (0.0005 test TAO)."""
    for _ in range(5):  # one registration per block, for everyone: try again at the next ones
        uid = await c.neurons.uid(hotkey_ss58=hotkey, netuid=common.netuid())
        if uid is not None:
            return f"{name}: registered, uid {uid}"
        # In the clear: the SDK insists on its encrypted mempool, which protects real money from front-running
        # but which a local chain does not have.
        call = await c._substrate.compose(calls.SubtensorModule.register_limit(
            netuid=common.netuid(), hotkey=hotkey, limit_price=round(MAX_BURN * 1e9)))
        await c._substrate.submit(call, coldkey, wait_for_inclusion=True)
    return f"{name}: NOT registered"


if __name__ == "__main__":
    if common.NETWORK not in ("test", "local") and not common.NETWORK.startswith("ws://"):  # ws: a local chain
        sys.exit("Only for the test network.")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--owner", default="blin-owner")
    ap.add_argument("--devices", default="blin-devices")
    ap.add_argument("--hotkeys", nargs="+", default=["mac", "pi"])
    ap.add_argument("--tao", type=float, default=2.0)
    asyncio.run(main(ap.parse_args()))
