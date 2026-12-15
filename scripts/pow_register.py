"""Registers a hotkey on a localnet subnet by proof of work: no TAO, and no MEV shield, whose
encrypted registrations expire on a fast-block localnet before they are finalized.

Usage: pow_register.py NETUID WALLET HOTKEY   (chain: $BT_NETWORK, wallets: $BT_WALLET_PATH)
"""
import asyncio
import os
import sys

import bittensor as bt
from bittensor.wallet import Wallet


async def main(netuid: int, name: str, hotkey: str):
    w = Wallet(name=name, hotkey=hotkey, path=os.environ["BT_WALLET_PATH"])
    async with bt.Subtensor(os.environ.get("BT_NETWORK", "local")) as c:
        intent = await c.mine_pow_registration(netuid, w.hotkey.ss58_address, w.coldkeypub.ss58_address,
                                               max_seconds=120)
        r = await c.execute(intent, w)
    if not r.success:
        sys.exit(f"{name}/{hotkey}: {r.error}")


asyncio.run(main(int(sys.argv[1]), sys.argv[2], sys.argv[3]))
