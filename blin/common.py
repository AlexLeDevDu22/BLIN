"""Shared settings for BLIN neurons. Defaults point at the localnet, never mainnet."""
import os
from pathlib import Path

from bittensor.wallet import Wallet

ROOT = Path(__file__).resolve().parent.parent
NETWORK = os.environ.get("BLIN_NETWORK", "local")
WALLET_PATH = os.environ.get("BT_WALLET_PATH", str(ROOT / ".localnet" / "wallets"))


def netuid() -> int:
    if "BLIN_NETUID" in os.environ:
        return int(os.environ["BLIN_NETUID"])
    return int((ROOT / ".localnet" / "netuid").read_text())


def wallet(name: str, hotkey: str) -> Wallet:
    return Wallet(name=name, hotkey=hotkey, path=WALLET_PATH)


def expected_answer(challenge: str, miner_hotkey: str) -> str:
    # Hello-world task: binding the answer to the miner's hotkey stops copying another miner's reply.
    import hashlib
    return hashlib.sha256(f"{challenge}:{miner_hotkey}".encode()).hexdigest()
