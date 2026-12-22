"""Shared settings for BLIN neurons. Defaults point at the localnet, never mainnet."""
import os
import socket
from pathlib import Path

from bittensor._generated import calls
from bittensor.wallet import Wallet

ROOT = Path(__file__).resolve().parent.parent
SPEC_VERSION = 3  # sent with the weights; the subnet's weights_version rejects validators running older scoring
TESTNET_NETUID = 733  # BLIN's subnet on the public testnet
URL_MARK = "blin:"  # what the address of a BLIN validator starts with, in its on-chain commitment
NETWORK = os.environ.get("BLIN_NETWORK", "local")
WALLET_PATH = os.environ.get("BT_WALLET_PATH", str(ROOT / ".localnet" / "wallets"))


def netuid() -> int:
    if "BLIN_NETUID" in os.environ:
        return int(os.environ["BLIN_NETUID"])
    return int((ROOT / ".localnet" / "netuid").read_text())


def wallet(name: str, hotkey: str) -> Wallet:
    return Wallet(name=name, hotkey=hotkey, path=WALLET_PATH)


async def publish_url(client, wallet_: Wallet, url: str) -> bool:
    """Writes a validator's public https address on chain, signed by its hotkey. The axon record only takes
    an IP address; behind a home router, a validator is reached through a tunnel, by name."""
    data = f"{URL_MARK}{url}".encode()
    if await published_url(client, wallet_.hotkey.ss58_address) == url:
        return True
    call = await client._substrate.compose(calls.Commitments.set_commitment(
        netuid=netuid(), info={"fields": [{f"Raw{len(data)}": data}]}))
    r = await client._substrate.submit(call, wallet_.hotkey, wait_for_inclusion=True, wait_for_finalization=False)
    return r.success


async def published_url(client, hotkey: str) -> str | None:
    """The public address a validator wrote on chain, if any."""
    c = await client.identity.commitment(netuid=netuid(), hotkey_ss58=hotkey)
    return c.data[len(URL_MARK):] if c and c.data.startswith(f"{URL_MARK}https://") else None


def local_ip() -> str:
    """This machine's address on its network (the chain rejects 127.0.0.1 as an endpoint)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("10.255.255.255", 1))  # no packet is sent; just picks the outgoing interface
        return s.getsockname()[0]
