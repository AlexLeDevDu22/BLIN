"""Shared settings for BLIN neurons. Defaults point at the localnet, never mainnet."""
import os
import socket
from pathlib import Path

from bittensor.wallet import Wallet

ROOT = Path(__file__).resolve().parent.parent
SPEC_VERSION = 2  # sent with the weights; the subnet's weights_version rejects validators running older scoring
NETWORK = os.environ.get("BLIN_NETWORK", "local")
WALLET_PATH = os.environ.get("BT_WALLET_PATH", str(ROOT / ".localnet" / "wallets"))


def netuid() -> int:
    if "BLIN_NETUID" in os.environ:
        return int(os.environ["BLIN_NETUID"])
    return int((ROOT / ".localnet" / "netuid").read_text())


def wallet(name: str, hotkey: str) -> Wallet:
    return Wallet(name=name, hotkey=hotkey, path=WALLET_PATH)


def local_ip() -> str:
    """This machine's address on its network (the chain rejects 127.0.0.1 as an endpoint)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("10.255.255.255", 1))  # no packet is sent; just picks the outgoing interface
        return s.getsockname()[0]
