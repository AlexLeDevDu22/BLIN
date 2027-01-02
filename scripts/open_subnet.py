"""Puts the subnet in order on the chain, in one go: its name, who gets its emission, gamma for its customers, the address of its service.

    uv run python scripts/open_subnet.py           # says what would change, and what it costs. Nothing is signed
    uv run python scripts/open_subnet.py --send    # asks for the password of the owner's wallet, once

The split follows the rule of docs/ECONOMY.md: 5 % for the team, 5 % for the validators once root is paid out of their part, the rest for the machines.
An owner may change it once in 360 blocks (72 minutes)."""
import argparse
import asyncio
import json
import sys
import urllib.request
from pathlib import Path

import bittensor as bt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin import common

SITE = "https://blin.garinio.com"
SPLIT = {"owner": "5%", "validator": "20%", "miner": "75%"}  # root gets 14.9 % of subnet 733, 15 days old. On an older one, more goes to the machines


def steps(netuid: int, url: str, hotkey: str) -> list:
    return [
        bt.SetSubnetIdentity(netuid=netuid, subnet_name="BLIN", github_repo="https://github.com/AlexLeDevDu22/BLIN", subnet_url=SITE, logo_url=f"{SITE}/icon.svg",
                             description="The largest open AI models, cut by layers and run by many small owners, with a receipt for every answer."),
        bt.SetSubnetEmissionWeights(netuid=netuid, slots=["burn", "recycle", *SPLIT], values=["0%", "0%", *SPLIT.values()]),
        bt.SetHyperparameter(netuid=netuid, name="gamma_enabled", value=1),
        bt.SetService(netuid=netuid, url=url, hotkey_ss58=hotkey)]  # the coldkey signs alone: it does not know its hotkey


def described(url: str) -> bool:
    """There is a service at this address: the chain would take any."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"user-agent": "BLIN"}), timeout=20) as r:
            return bool(json.load(r))
    except (OSError, ValueError):
        return False


def already(step, identity: dict, settings: dict, services: dict) -> bool:
    """The chain holds this step as it is."""
    if isinstance(step, bt.SetSubnetIdentity):
        return all(identity.get(k) == getattr(step, k) for k in ("subnet_name", "github_repo", "subnet_url", "logo_url", "description"))
    if isinstance(step, bt.SetHyperparameter):
        return settings[step.name] == step.value
    return isinstance(step, bt.SetService) and step.url in str(services.get(step.hotkey_ss58))


async def main(a) -> bool:
    wallet, fine = bt.Wallet(name=a.wallet, hotkey=a.hotkey), True
    async with bt.Subtensor(a.network) as c:
        todo, now = [], (await c.subnets.subnet_identity(a.netuid) or {}, await c.subnets.subnet_hyperparameters(a.netuid), await c.subnets.services(a.netuid))
        for step in steps(a.netuid, a.service, wallet.hotkey.ss58_address):
            if isinstance(step, bt.SetService) and not described(a.service):
                print(f"\nLeft out: {a.service} does not describe a service yet. Update the validator, then run this again")
                continue
            plan = await c.plan(step, wallet)
            print("\n" + "\n".join(str(x) for x in (plan.effects or [step])) + f"\n  fee {plan.fee}")
            if any("(unchanged)" in str(x) for x in plan.effects or []) or already(step, *now):  # a run may have stopped half-way, and the chain limits how often some of these change
                print("  already so: left out")
                continue
            todo.append(step)
        if not a.send:
            print("\nNothing was signed. Add --send to do it")
            return True
        signer = wallet.unlock_coldkey()
        for step in todo:
            r = await c.execute(step, signer, shielded=False)
            print(f"{'done  ' if r.success else 'FAILED'}  {type(step).__name__}  {'' if r.success else r.message}", flush=True)
            fine &= r.success
    return fine


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--send", action="store_true")
ap.add_argument("--network", default="test")
ap.add_argument("--netuid", type=int, default=common.NETUID if common.NETWORK == "test" else 733)
ap.add_argument("--wallet", default="blin-owner")
ap.add_argument("--hotkey", default="default")
ap.add_argument("--service", default=f"{SITE}/v1/service.json")
if __name__ == "__main__":
    sys.exit(0 if asyncio.run(main(ap.parse_args())) else 1)
