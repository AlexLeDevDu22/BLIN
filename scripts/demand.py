"""Which subnets of Bittensor ask an AI in the code that they publish (docs/DEMAND.md). Their addresses come from the main chain, their code from GitHub.

    uv run python scripts/demand.py [FILE.json]     # four minutes; needs GitHub's program, gh, signed in

It prints the lines that name the API of an AI, outside of tests and examples, each with its address at the version that was read. It does not say what
they are for: we then read them one by one."""
import asyncio
import json
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

CALLS = re.compile(r"openrouter\.ai|api\.openai\.com|llm\.chutes\.ai|chutes\.ai/v1|api\.anthropic\.com|generativelanguage\.googleapis|api\.together\.(?:xyz|ai)|api\.deepseek\.com|api\.groq\.com"
                   r"|api\.fireworks\.ai|api\.x\.ai|\b(?:Async)?(?:OpenAI|Anthropic)\(|litellm|api\.engy\.ai|saygm\.com", re.I)
CODE = re.compile(r"\.(py|ts|js|rs|go)$")
SKIP = re.compile(r"(^|/)(tests?|node_modules|vendor|third_party|dist|examples?)/")
FIRST = re.compile(r"valid|judge|scor|reward|eval|llm|openrouter|chutes|infer|config", re.I)
MOST, AT_ONCE = 360, 60  # files read in a repository, those above first, and in one request


async def addresses() -> dict[int, dict]:
    import bittensor as bt
    from bittensor._generated.storage import SubtensorModule
    async with bt.Subtensor("finney") as c:
        return {int(k): v for k, v in await c._substrate.query_map(*SubtensorModule.SubnetIdentitiesV3)}


def gh(*args: str, body: dict | None = None):
    r = subprocess.run(["gh", "api", *args], capture_output=True, text=True, input=body and json.dumps(body), timeout=90)
    return json.loads(r.stdout) if r.returncode == 0 and r.stdout else None


def look(subnet: tuple[int, dict]) -> dict:
    netuid, about = subnet
    out = {"netuid": netuid, "name": about.get("subnet_name"), "lines": []}
    if not (m := re.search(r"github\.com/([\w.-]+)/([\w.-]+)", about.get("github_repo") or "")):
        return out | {"state": "no address of a repository"}
    if not (repo := gh(f"repos/{m[1]}/{m[2].removesuffix('.git')}")):
        return out | {"state": "not public"}
    name, sha = repo["full_name"], gh(f"repos/{repo['full_name']}/commits/{repo['default_branch']}")["sha"]
    files = [f["path"] for f in gh(f"repos/{name}/git/trees/{sha}?recursive=1")["tree"]
             if f["type"] == "blob" and CODE.search(f["path"]) and f.get("size", 0) < 150_000 and not SKIP.search(f["path"])]
    files = sorted(files, key=lambda p: (not FIRST.search(p), len(p)))[:MOST]
    for k in range(0, len(files), AT_ONCE):
        part = files[k:k + AT_ONCE]
        ask = " ".join(f"f{i}:object(expression:{json.dumps(f'{sha}:{p}')}){{... on Blob{{text}}}}" for i, p in enumerate(part))
        said = gh("graphql", "--input", "-", body={"query": f"query($o:String!,$r:String!){{repository(owner:$o,name:$r){{{ask}}}}}", "variables": dict(zip("or", name.split("/")))})
        for i, path in enumerate(part):
            text = (said["data"]["repository"].get(f"f{i}") or {}).get("text") or ""
            out["lines"] += [(f"https://github.com/{name}/blob/{sha}/{path}#L{n}", line.strip()[:160]) for n, line in enumerate(text.splitlines(), 1) if CALLS.search(line)]
    return out | {"state": "read"}


if __name__ == "__main__":
    def one(subnet):
        try:
            return look(subnet)
        except Exception as e:
            return {"netuid": subnet[0], "name": subnet[1].get("subnet_name"), "lines": [], "state": f"not read: {type(e).__name__}"}
    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(one, sorted(asyncio.run(addresses()).items())))
    for s in found:
        for address, line in s["lines"][:12]:
            print(f"{s['netuid']} {s['name']}  {address}\n      {line}")
    print(f"\n{len(found)} subnets give an address on the chain: {dict(Counter(s['state'] for s in found))}. {sum(bool(s['lines']) for s in found)} ask an AI, or sell one")
    if sys.argv[1:]:
        json.dump(found, open(sys.argv[1], "w"), indent=1)
