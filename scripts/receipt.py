"""Asks BLIN a question, then checks the answer without believing anybody:

    uv run python scripts/receipt.py "Why is the sky blue?"

1. The receipt is about this question and this answer (it holds their digests), and nobody changed it since a validator signed it.
2. Whoever signed is a validator of the subnet: the chain says so, read now, without a key. --offline does without.
3. The weights that it names are those of our own copy of the model, downloaded from Hugging Face (the same SHA-256).
4. For every machine that worked on the answer, the validator drew one layer once the work was done: this computer computes it again on its own copy, and
   must find what the machine answered. --light does without this one and the one before, which need the engine (scripts/build_engine.sh) and the model.

Without a question, it draws one. --times 5 asks five. --log DIR adds what was found to a journal: GitHub's computers do so every hour, in the
branch "live" (.github/workflows/live.yml). Exit code 0: every answer came, and everything matches."""
import argparse
import asyncio
import csv
import hashlib
import json
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bittensor.sp_core import Keypair

from blin.council import canon, digest

ABOUT = ("rivers", "bridges", "the Moon", "bread", "sailing", "volcanoes", "chess", "clouds", "bees", "trains", "glass", "deserts", "music", "coffee", "tides", "snow", "maps", "clocks",
         "whales", "paper", "lighthouses", "salt", "kites", "forests")
ASK = ("Explain {} to a child in one sentence.", "Name three facts about {}.", "Why do people like {}? Answer in one sentence.", "Write one sentence about {} and the sea.",
       "What would the world be without {}? Answer in one sentence.")
COLUMNS = ["time_utc_s", "receipt", "verdict", "machines", "layers_computed_again", "tokens", "answer_s", "why"]


class NoAnswer(Exception):
    pass


def fetch(url: str, body: dict | None = None) -> bytes:
    data = None if body is None else json.dumps(body).encode()
    try:
        return urllib.request.urlopen(urllib.request.Request(url, data, {"content-type": "application/json", "user-agent": "BLIN"}), timeout=300).read()
    except urllib.error.HTTPError as e:
        raise NoAnswer(f"{url}: {e.code} {e.read().decode(errors='replace')[:300]}") from e
    except OSError as e:
        raise NoAnswer(f"{url}: {e}") from e


async def signers(network: str, netuid: int) -> tuple[dict[str, int], int]:
    import bittensor as bt
    async with bt.Subtensor(network) as c:
        mg = await c.subnets.metagraph(netuid=netuid)
        return {n.hotkey: n.uid for n in mg.validators}, mg.block


class Checker:
    """This computer: its own copy of the model, opened once for all the answers."""

    def __init__(self, a):
        self.a, self.path, self.mine = a, None, None

    def weights(self, r: dict) -> tuple[bool, str]:
        from blin.audit import Auditor
        from blin.engines import gguf_path
        from blin.receipts import fingerprints
        if not self.mine:
            repo, name = r["weights"].removeprefix("https://huggingface.co/").split("/blob/")
            revision, _, name = name.partition("/")
            self.path = gguf_path(f"{repo}{f'@{revision}' * (len(revision) == 40)}/{name}")
            self.sums, self.mine = fingerprints(self.path), Auditor(self.path, threads=self.a.threads)
        return self.sums == r["weights_sha256"], f"our copy of {self.path.split('/')[-1]} is the same file, SHA-256 {self.sums[0][:16]}..."

    def again(self, frame: bytes, check: dict) -> tuple[bool, str]:
        from blin.second import unpack_work
        work = unpack_work(frame)
        if hashlib.sha256(frame).hexdigest() != check["work_sha256"] or list(work[:2]) != check["layers"]:
            return False, "it is not the work that the receipt names"
        ok, why, _ = self.mine.replay(*work)
        return ok, why[0].upper() + why[1:]

    def ask(self, question: str) -> dict:
        a, found, asked, t0 = self.a, [], [{"role": "user", "content": question}], time.time()

        def says(ok: bool, text: str):
            found.append((ok, text))
            print(f"  {'ok   ' if ok else 'WRONG'}  {text}", flush=True)

        got = json.loads(fetch(f"{a.url}/v1/chat/completions", {"model": a.model, "messages": asked, "max_tokens": a.tokens, "temperature": 0, "check": True}))
        answer, took = got["choices"][0]["message"]["content"], time.time() - t0
        print(f"\n{question}\n{answer}\n({got['usage']['completion_tokens']} tokens in {took:.1f} s)\n\nReceipt {a.url}/v1/receipts/{got['id']}")
        while (r := json.loads(fetch(f"{a.url}/v1/receipts/{got['id']}")))["status"] == "checking":
            if time.time() - t0 > 600:
                raise NoAnswer("the validator has not checked it after ten minutes")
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
            says(*self.weights(r))
        layers = 0
        for i, m in enumerate(r["machines"]):
            who, c = f"machine {m['uid']}, layers {m['layers'][0]} to {m['layers'][1] - 1}", m["check"]
            if c["verdict"] != "pass" or a.light:
                says(c["verdict"] == "pass", f"{who}: the validator says {c['verdict']}" + f", {c.get('why')}" * (c["verdict"] != "pass"))
                continue
            ok, why = self.again(fetch(f"{a.url}/v1/receipts/{got['id']}/{i}"), c)
            layers += ok
            says(ok, f"{who}: layer {c['layers'][0]}, computed again here. {why}")
        wrong = [text for ok, text in found if not ok]
        print(f"\n{'Something is WRONG' if wrong else 'Everything matches'}, after {time.time() - t0:.0f} s in all")
        return dict(zip(COLUMNS, (int(t0), r["id"], "wrong" if wrong else "right", len(held), layers, r["tokens"]["written"], round(took, 1), "; ".join(wrong)))) | {"signed": r}


def journal(folder: Path, rows: list[dict]):
    """The journal of all the answers, their receipts, and what the badge of the README says."""
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / "live.csv"
    new = not log.exists()
    with log.open("a", newline="") as f:
        out = csv.DictWriter(f, COLUMNS, extrasaction="ignore", lineterminator="\n")
        if new:
            out.writeheader()
        out.writerows(rows)
    with (folder / "receipts.jsonl").open("a") as f:
        f.writelines(json.dumps(r["signed"], separators=(",", ":")) + "\n" for r in rows if "signed" in r)
    came = [r["verdict"] for r in csv.DictReader(log.open()) if r["verdict"] != "no answer"]
    right = came.count("right")
    (folder / "badge.json").write_text(json.dumps({"schemaVersion": 1, "label": "live answers computed again by GitHub", "message": f"{right:,} of {len(came):,} right",
                                                   "color": "brightgreen" if right == len(came) else "red"}))


def main() -> bool:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("question", nargs="?")
    ap.add_argument("--times", type=int, default=1)
    ap.add_argument("--url", default="https://blin.garinio.com")
    ap.add_argument("--netuid", type=int, default=733)
    ap.add_argument("--model", default="qwen3.5-0.8b")
    ap.add_argument("--tokens", type=int, default=40, help="the longest answer")
    ap.add_argument("--offline", action="store_true", help="do not read the chain")
    ap.add_argument("--light", action="store_true", help="compute nothing here")
    ap.add_argument("--log", type=Path, metavar="DIR")
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    me, rows = Checker(a), []
    for _ in range(a.times):
        t0 = int(time.time())
        try:
            rows.append(me.ask(a.question or random.choice(ASK).format(random.choice(ABOUT))))
        except NoAnswer as e:
            print(f"\nNo answer: {e}", flush=True)
            rows.append({"time_utc_s": t0, "verdict": "no answer", "why": str(e)})
    if me.mine:
        me.mine.close()
    if a.log:
        journal(a.log, rows)
    return all(r["verdict"] == "right" for r in rows)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
