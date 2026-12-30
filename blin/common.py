"""Shared settings for BLIN neurons. Defaults point at the localnet, never mainnet."""
import os
import socket
from pathlib import Path

from bittensor._generated import calls
from bittensor._generated.storage import SubtensorModule
from bittensor.wallet import Wallet

ROOT = Path(__file__).resolve().parent.parent
SPEC_VERSION = 5  # sent with the weights; the subnet's weights_version rejects validators running older scoring
TESTNET_NETUID = 733  # BLIN's subnet on the public testnet
ACTIVE = 7200  # blocks: a day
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


async def members(client, netuid_: int) -> dict[str, tuple[str, int]]:
    """The validators that decide together (blin/council.py): those with a permit, an address on chain, and weights written in the last day.
    {hotkey: (address, stake)}. Validators and machines read the same list by themselves."""
    mg, out = await client.subnets.metagraph(netuid=netuid_), {}
    for n in mg.validators:
        if n.total_stake.rao > 0 and mg.block - n.last_update < ACTIVE:
            url = await published_url(client, n.hotkey) or (f"http://{n.axon}" if n.axon and not n.axon.startswith("0.0.0.0") else None)
            if url:
                out[n.hotkey] = url.rstrip("/"), n.total_stake.rao
    return out


async def block_hash(client, block: int) -> str:
    return await client._substrate.block_hash(block)


async def epoch_no(client, netuid_: int) -> int | None:
    """The number of the epoch the subnet is in. None if its weights are public at once: there is no payday to hide (blin/paydays.py)."""
    if not await client.subnets.commit_reveal_enabled(netuid_):
        return None
    return int(await client._substrate.query(*SubtensorModule.SubnetEpochIndex, [netuid_]) or 0)


def local_ip() -> str:
    """This machine's address on its network (the chain rejects 127.0.0.1 as an endpoint)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("10.255.255.255", 1))  # no packet is sent; just picks the outgoing interface
        return s.getsockname()[0]


def hidden(entry: dict) -> dict:
    """A request, or a word of its answer, as everyone may see it: what people ask is only for them."""
    if entry.get("kind") not in ("user", "miner"):
        return entry
    return {**entry, **({"prompt": "A private question"} if "prompt" in entry else {}), **({"text": ""} if "text" in entry else {})}


def around(state: dict, hotkey: str) -> dict:
    """What concerns one device in the state of the network: itself, its line, the questions they work on, and totals for the
    rest. As short with thousands of devices as with three. Applied by the validator, or by the client if the validator is older."""
    if "total" in state:
        return state
    online = [d for d in state["devices"] if d["role"] != "offline"]
    me = next((d for d in online if d["hotkey"] == hotkey), None)
    uid = me["uid"] if me else None
    line = next((line for line in state["lines"] if any(p["uid"] == uid for p in line)), []) if me else []
    near = {uid, *(p["uid"] for p in line)}
    mine = sorted((r for r in state["requests"] if me and uid in (r.get("chain") or [])), key=lambda r: r["status"] != "running")
    return {**{k: state[k] for k in ("block", "model", "model_name", "quant", "n_layer", "stats") if k in state},
            "devices": [d for d in online if d["uid"] in near] if me else [], "lines": [line] if line else [], 
            # a question of a user is not for the eyes of who computes it
            "requests": [{**{k: r[k] for k in ("id", "kind", "status", "tokens", "chain")}, "prompt": r["prompt"][:200] if r["kind"] == "validation" else "",
                          "text": r["text"][-200:] if r["kind"] == "validation" else ""} for r in mine[:8]],
            "total": {"devices": len(online), "lines": len(state["lines"]),
                      "rank": 1 + sum((d.get("pay_share") or 0) > (me.get("pay_share") or 0) for d in online) if me else None}}
