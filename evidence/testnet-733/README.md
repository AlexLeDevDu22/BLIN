# Evidence from the testnet, subnet 733

`uv run python scripts/verify.py` reads this folder, and computes it again on your computer.

| File | What it is |
|---|---|
| `audits/*.bin`, `audits/list.json` | ten pieces of work that two machines did on 29 December 2026: what went into a layer, what came out, and the validator's verdict. The questions were the validator's own, no user's |
| `counters.csv` | the validator's counters since 26 December, every ten minutes and at each write of the weights. They start again at zero with the validator |
| `second-validator.log`, `third-validator.log` | all that two other validators said, from their first minute |

**What each one proves.** The audits stand by themselves: your copy of the model comes from Hugging Face, and made-up numbers are refused. The counters and the logs are what our programs wrote: they can be added up,
and compared with [the live network](https://blin.garinio.com/network) and with the writes on chain, not computed again.
