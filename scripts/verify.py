"""Checks BLIN's testnet by yourself, without believing us: uv run python scripts/verify.py

1. Work that machines of subnet 733 did on 29 December 2026 (evidence/testnet-733/audits): what went into a layer, and what the machine answered. Your
   computer computes it again on its own copy of the model, downloaded from Hugging Face. Then the same work with made-up numbers, which must be refused.
2. The validator's counters since 26 December (counters.csv) and the second validator's log: added up again.
3. The chain, read now, without a key: the validators of the subnet and when each last wrote its weights. --offline does without.

Needs the engine (scripts/build_engine.sh). About a minute after the downloads. Exit code 0: everything matches."""

import argparse
import asyncio
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
FROM = ROOT / "evidence" / "testnet-733"


def work(threads: int) -> bool:
    from blin.audit import Auditor
    from blin.engines import gguf_path
    from blin.second import unpack_work
    from test_second import damaged
    audits, mine, good = json.loads((FROM / "audits" / "list.json").read_text()), Auditor(gguf_path("qwen3.5-0.8b", "Q8_0"), threads=threads), 0
    print("1. Work of the testnet, computed again here")
    for a in audits:
        done = unpack_work((FROM / "audits" / f"{a['no']}.bin").read_bytes())
        ok, why, _ = mine.replay(*done)
        fooled, *_ = mine.replay(*damaged(done))
        right = done[:2] == (a["l0"], a["l1"]) and ok == (a["status"] == "pass") and not fooled
        good += right
        print(f"   {'MATCH   ' if right else 'MISMATCH'} audit {a['no']}, uid {a['uid']}, layers [{a['l0']},{a['l1']}): {why}. "
              f"Made-up numbers: {'ACCEPTED' if fooled else 'refused'}", flush=True)
    mine.close()
    print(f"   {good} MATCH, {len(audits) - good} MISMATCH\n")
    return good == len(audits)


def counters() -> bool:
    rows = [{k: float(v or 0) for k, v in r.items()} for r in csv.DictReader((FROM / "counters.csv").open())]
    ends = [a for a, b in zip(rows, rows[1:]) if b["uptime_s"] < a["uptime_s"]] + rows[-1:]  # the counters start again with the validator
    total = {k: int(sum(r[k] for r in ends)) for k in ("answers", "words", "audits", "caught")}
    hours, up = (rows[-1]["time_utc_s"] - rows[0]["time_utc_s"]) / 3600, sum(r["uptime_s"] for r in ends) / 3600
    writes = len({r["weights_block"] for r in rows if r["weights_block"]})
    log = [x for n in ("second", "third") for x in (FROM / f"{n}-validator.log").read_text().splitlines()]
    same, other = sum("] agreed:" in x for x in log), sum("NOT AGREED:" in x for x in log)
    print("2. Counters of the validator, added up")
    print(f"   {hours:.0f} hours, {total['answers']:,} answers, {total['words']:,} words, {total['audits']:,} audits, {total['caught']} honest machines accused, "
          f"{writes} writes of the weights; up {up:.1f} h, started {len(ends)} times")
    print(f"   two other validators: {same:,} verdicts like the first one's, {other} different\n")
    return other == 0 and all(b["block"] >= a["block"] for a, b in zip(rows, rows[1:]))


async def chain() -> bool:
    import bittensor as bt
    async with bt.Subtensor("test") as c:
        mg = await c.subnets.metagraph(netuid=733)
        wrote = [n for n in mg.validators if mg.block - n.last_update < 7200]
    print(f"3. Bittensor's testnet, subnet 733, block {mg.block}: validators that wrote weights in the last day")
    for n in wrote:
        print(f"   uid {n.uid:>3}  {n.hotkey}  {(mg.block - n.last_update) * 12 / 60:.0f} minutes ago")
    return bool(wrote)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true", help="do not read the chain")
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    fine = [work(a.threads), counters()]
    if not a.offline:
        fine.append(asyncio.run(chain()))
    sys.exit(0 if all(fine) else 1)
