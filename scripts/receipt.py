"""Asks BLIN a question, then checks the answer without believing anybody:

    uv run python scripts/receipt.py "Why is the sky blue?"

1. The receipt is about this question and this answer (it holds their digests), and nobody changed it since a validator signed it.
2. Whoever signed is a validator of the subnet: the chain says so, read now, without a key. --offline does without.
3. The weights that it names are those of our own copy of the model, downloaded from Hugging Face (the same SHA-256).
4. For every machine that worked on the answer, the validator drew one layer once the work was done: this computer computes it again on its own copy, and
   must find what the machine answered. --light does without this one and the one before, which need the engine (scripts/build_engine.sh) and the model.

--json FILE writes what was found. Exit code 0: everything matches."""
import argparse
import asyncio
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bittensor.sp_core import Keypair

from blin.council import canon, digest


def fetch(url: str, body: dict | None = None) -> bytes:
    data = None if body is None else json.dumps(body).encode()
    try:
        return urllib.request.urlopen(urllib.request.Request(url, data, {"content-type": "application/json", "user-agent": "BLIN"}), timeout=300).read()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{url}: {e.code} {e.read().decode()[:300]}") from e


async def signers(network: str, netuid: int) -> tuple[dict[str, int], int]:
    import bittensor as bt
    async with bt.Subtensor(network) as c:
        mg = await c.subnets.metagraph(netuid=netuid)
        return {n.hotkey: n.uid for n in mg.validators}, mg.block


def main() -> bool:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("question", nargs="?", default="Why is the sky blue? Answer in one sentence.")
    ap.add_argument("--url", default="https://blin.garinio.com")
    ap.add_argument("--netuid", type=int, default=733)
    ap.add_argument("--model", default="qwen3.5-0.8b")
    ap.add_argument("--tokens", type=int, default=40, help="the longest answer")
    ap.add_argument("--offline", action="store_true", help="do not read the chain")
    ap.add_argument("--light", action="store_true", help="compute nothing here")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    found, asked, t0 = [], [{"role": "user", "content": a.question}], time.time()

    def says(ok: bool, text: str):
        found.append({"ok": ok, "what": text})
        print(f"  {'ok   ' if ok else 'WRONG'}  {text}", flush=True)

    got = json.loads(fetch(f"{a.url}/v1/chat/completions", {"model": a.model, "messages": asked, "max_tokens": a.tokens, "temperature": 0, "check": True}))
    answer, took = got["choices"][0]["message"]["content"], time.time() - t0
    print(f"\n{a.question}\n{answer}\n({got['usage']['completion_tokens']} tokens in {took:.1f} s)\n\nReceipt {a.url}/v1/receipts/{got['id']}")
    while (r := json.loads(fetch(f"{a.url}/v1/receipts/{got['id']}")))["status"] == "checking":
        if time.time() - t0 > 600:
            raise SystemExit("the validator has not checked it after ten minutes")
        time.sleep(1)

    body = {k: v for k, v in r.items() if k != "signature"}
    says((r["id"], r["question_sha256"], r["answer_sha256"]) == (got["id"], digest(asked), hashlib.sha256(answer.encode()).hexdigest()),
         "it is about this question and this answer")
    says(Keypair(ss58_address=r["validator"]).verify(canon(body), bytes.fromhex(r["signature"])), f"it is signed by {r['validator']}")
    if not a.offline:
        who, block = asyncio.run(signers(r["network"], a.netuid))
        says(r["netuid"] == a.netuid and r["validator"] in who, f"which is a validator of subnet {a.netuid}, uid {who.get(r['validator'])}, says the chain at block {block:,}")
    held = sorted(m["layers"] for m in r["machines"])
    says(held[0][0] == 0 and all(x[1] >= y[0] for x, y in zip(held, held[1:])), f"{len(held)} machines computed layers 0 to {max(x[1] for x in held) - 1}, none is missing")
    if not a.light:
        from blin.audit import Auditor
        from blin.engines import gguf_path
        from blin.receipts import fingerprints
        from blin.second import unpack_work
        repo, name = r["weights"].removeprefix("https://huggingface.co/").split("/blob/")
        revision, _, name = name.partition("/")
        path = gguf_path(f"{repo}{f'@{revision}' * (len(revision) == 40)}/{name}")
        says(fingerprints(path) == r["weights_sha256"], f"our copy of {name} is the same file, SHA-256 {r['weights_sha256'][0][:16]}...")
        mine = Auditor(path, threads=a.threads)
    for i, m in enumerate(r["machines"]):
        who, c = f"machine {m['uid']}, layers {m['layers'][0]} to {m['layers'][1] - 1}", m["check"]
        if c["verdict"] != "pass" or a.light:
            says(c["verdict"] == "pass", f"{who}: the validator says {c['verdict']}" + f", {c.get('why')}" * (c["verdict"] != "pass"))
            continue
        frame, some = fetch(f"{a.url}/v1/receipts/{got['id']}/{i}"), c["layers"]
        ok, why, _ = mine.replay(*unpack_work(frame)) if hashlib.sha256(frame).hexdigest() == c["work_sha256"] else (False, "it is not what the receipt says", {})
        says(ok and list(unpack_work(frame)[:2]) == some, f"{who}: layer {some[0]}, computed again here. {why[0].upper()}{why[1:]}")
    if not a.light:
        mine.close()
    fine = all(f["ok"] for f in found)
    print(f"\n{'Everything matches' if fine else 'Something is WRONG'}, after {time.time() - t0:.0f} s in all")
    if a.json:
        a.json.write_text(json.dumps({"t": int(t0), "ok": fine, "question": a.question, "answer": answer, "answer_s": round(took, 1), "receipt": r, "found": found}, indent=1))
    return fine


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
