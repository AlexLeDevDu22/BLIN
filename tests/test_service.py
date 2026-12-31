"""What a stranger sees, with nothing fake but the chain: a validator, two machines that run a real model, Bittensor's own library to find the service, call it
and pay in gamma, and scripts/receipt.py to check an answer. Then two validators that lie, and what the script says of them.

Needs the small model on disk. Half a minute: uv run python tests/test_service.py"""

import asyncio
import csv
import json
import os
import shutil
import sys
import tempfile
import time
from argparse import Namespace
from pathlib import Path

from test_relays import BIG, ROOT, alone, port, stage, until

import bittensor as bt
from bittensor.sp_core import Keypair

from blin import miner, worker


async def main():
    keys, uids, written, servers, validator = stage("ab")
    at = port()
    base, v = f"http://127.0.0.1:{at}", validator(BIG, "Q8_0", at, None)
    v.credits.file, v.credits.used = None, {}
    asyncio.create_task(v.run())

    async def find(netuid, url):
        return f"ws://127.0.0.1:{at}/ws", keys["validator"].ss58_address
    miner.find_validator = find
    alone(keys["validator"], base)
    cheats = []

    class Cheat(worker.Cheat):  # honest until we say so
        def __init__(self, *a):
            super().__init__(*a)
            cheats.append(self)
    worker.Cheat = Cheat
    for name in "ab":
        asyncio.create_task(miner.run(Namespace(wallet="", hotkey=name, key=False, validator="this one", threads=2, like=None, slow=1.0, cheat=1e9, label=name, mem_mib=1000.0,
                                                cpu=False, card=None, port=0)))
    await until("a proven line", lambda: v.router.chains() and all(map(v.router.trusted, v.router.chains()[0])), 90)

    # Bittensor's library reads the document, offers every operation, and calls them
    service = await bt.services.load_url(f"{base}/v1/service.json", v.netuid, v.hotkey)
    assert {k: o.auth for k, o in service.operations.items()} == {"createChatCompletion": "optional", "decide": "optional", "getReceipt": "open", "listModels": "open"} \
        and not service.skipped, (service.operations, service.skipped)
    assert (await service.call("listModels")).json()["data"][0]["id"] == BIG and len(service.tools()) == 4
    customer = Keypair.create_from_uri("//customer")
    ask = {"model": BIG, "messages": [{"role": "user", "content": "Name three colours."}], "max_tokens": 16, "check": True}
    v.credits.spent = {customer.ss58_address: 10**9}  # what the chain would say: one dollar
    answer = (await service.call("createChatCompletion", ask, signer=customer)).json()
    while (told := (await service.call("getReceipt", {"id": answer["id"]})).json())["status"] == "checking":
        await asyncio.sleep(0.1)
    left, used = await service.balance(customer.ss58_address), answer["usage"]
    cost = 2 * (used["prompt_tokens"] * 0.01 + used["completion_tokens"] * 0.04) / 1e6
    assert [m["check"]["verdict"] for m in told["machines"]] == ["pass"] * 2 and told["paid"]["hotkey"] == customer.ss58_address, told
    assert abs(float(left["used_usd"]) - cost) < 1e-9 and left["used_usd"] == told["paid"]["gamma"] and left["credited_usd"] == "1", (left, cost)
    chosen = (await service.call("decide", {"state": "The parcel is broken!", "questions": {"angry": {"type": "noul", "instructions": "Is the customer unhappy?"}}})).json()
    assert 0 <= chosen["answers"]["angry"]["noul"] <= 1 and (await service.call("getReceipt", {"id": chosen["receipts"]["angry"]})).json()["paid"] is None
    print(f"ok    Bittensor's library finds the service, asks, reads the receipt, and pays {told['paid']['gamma']} gamma")

    async def checked(*more) -> tuple[int, str]:
        p = await asyncio.create_subprocess_exec(sys.executable, str(ROOT / "scripts/receipt.py"), "--url", base, "--offline", *more,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        out, _ = await asyncio.wait_for(p.communicate(), 90)
        return p.returncode, out.decode()
    log = Path(tempfile.mkdtemp())
    code, out = await checked("--times", "2", "--log", str(log))
    assert code == 0 and out.count("computed again here") == 4 and "WRONG" not in out, out
    print("ok    a stranger's computer checks an answer: the signature, the weights, and a layer of each machine")

    # an answer that was kept, checked later without the network; the same with one byte of a machine's work changed; the same with another answer
    code, out = await checked("--light", "--save", str(log / "kept"), "Name a river.")
    assert code == 0, out
    for name in ("byte", "answer"):
        shutil.copytree(log / "kept", log / name)
    data, kept = (log / "byte/1.bin").read_bytes(), json.loads((log / "answer/receipt.json").read_text())
    (log / "byte/1.bin").write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
    (log / "answer/receipt.json").write_text(json.dumps(kept | {"answer": kept["answer"] + " Or is it?"}))
    told = await asyncio.gather(*(checked("--file", str(log / name), "--machines", "2") for name in ("kept", "byte", "answer")))
    for (code, out), says in zip(told, ("Everything matches", "it is not the work that the receipt names", "WRONG  it is about this question and this answer")):
        assert code == (says != "Everything matches") and says in out, out
    print("ok    an answer that was kept is checked without the network, and no byte of it can change")

    # a validator that changes an answer after it was signed
    honest = v.receipts.told
    v.receipts.told = lambda r: {**honest(r), "answer_sha256": "0" * 64}
    code, out = await checked("--light", "--log", str(log))
    assert code == 1 and out.count("  WRONG") == 2, out
    v.paused = True
    code, out = await checked("--log", str(log))
    assert code == 1 and "No answer" in out, out
    v.paused = False
    assert [r["verdict"] for r in csv.DictReader((log / "live.csv").open())] == ["right", "right", "wrong", "no answer"]
    assert json.loads((log / "badge.json").read_text())["message"] == "2 of 3 right" and len((log / "receipts.jsonl").read_text().splitlines()) == 3
    v.receipts.told = honest
    # one that says that all is well, for a machine that computes nothing
    v.auditor.replay = lambda *work: (True, "all is well", {})
    for c in cheats:
        c.at = 0.0
    code, out = await checked()
    assert code == 1 and out.count("  WRONG") == 2 and out.count("computed again here") == 2, out
    print("ok    the script finds a validator that changes a signed answer, and one that hides machines which compute nothing")


if __name__ == "__main__":
    t0 = time.time()
    try:
        asyncio.run(main())
    finally:
        print(f"{time.time() - t0:.0f} s", flush=True)
    os._exit(0)
