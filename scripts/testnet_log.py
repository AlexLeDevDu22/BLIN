"""One line a minute of what the validator says of the network and of the weights that the chain holds: started by
scripts/testnet.sh up, which gives the validator's address and the file to add to. A line with "down": it did not answer."""

import json
import sys
import time
import urllib.request

url, out = sys.argv[1:]
while True:
    row = {"t": round(time.time())}
    try:
        with urllib.request.urlopen(f"{url}/api/state", timeout=10) as r:
            s = json.load(r)
        row |= {"block": s["block"], **s["stats"], "lines": s["lines"], "devices": [
            {k: d.get(k) for k in ("name", "uid", "role", "layers", "score", "weight", "incentive", "audits_ok", "audits_failed")} for d in s["devices"]]}
    except (OSError, ValueError) as e:
        row["down"] = str(e)
    with open(out, "a") as f:
        f.write(json.dumps(row) + "\n")
    time.sleep(60 - time.time() % 60)
