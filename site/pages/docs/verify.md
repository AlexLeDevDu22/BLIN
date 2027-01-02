title: Check our work
description: Compute real work of BLIN's testnet again on your own computer, read the chain, and run the tests that back each claim of this site.
---
# Check our work

You do not have to believe this site. Each claim has a program that you can run.

## Compute the testnet's work again

```sh
git clone https://github.com/AlexLeDevDu22/BLIN && cd BLIN
uv sync && scripts/build_engine.sh        # once, a few minutes
uv run python scripts/verify.py           # then a minute
```

It does three things, on your computer and without a wallet:

1. **Takes real work** of the machines of subnet 733, computes it again with your own copy of the model, and checks that made-up numbers are refused.
2. **Adds up** the validator's counters and what two other validators said.
3. **Reads the chain**: the validators of the subnet, and when each last wrote its weights.

The files are in [`evidence/testnet-733`]({{ GITHUB }}/tree/main/evidence/testnet-733).

## Check the answer of a giant

DeepSeek V4 Flash, 97 GB, answered from 14 computers of 16 GB. The answer, its receipt and the work of each machine are kept in [`evidence/giant-2026-12-31`]({{ GITHUB }}/tree/main/evidence/giant-2026-12-31).

**[In your browser](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/check_giant.ipynb)**, for free and with nothing to install: menu *Run all*, and a few minutes. Or on your computer:

```sh
uv run python scripts/receipt.py --file evidence/giant-2026-12-31
```

It draws one of the machines, downloads the only layer that it needs (2.3 GB), computes it again and compares. Another one each time: `--machines 14` does them all. GitHub [does it every day]({{ GITHUB }}/actions/workflows/check.yml).

## Cheat, if you can

```sh
uv run python scripts/cheat.py               # three cheats of ours, half a minute
uv run python scripts/cheat.py my_cheat.py   # yours
```

A cheat is a file with one function: what your machine answers instead of its work. The auditor of the validators judges it, then you see what a day of it earns. If it pays, [tell us]({{ GITHUB }}/issues/new?template=cheat.md).

## Check an answer that you just got

```sh
uv run python scripts/receipt.py "Why is the sky blue?"
```

It asks the test network a question, then checks the [receipt](/docs/api/receipts/): the signature, the weights, and one layer of each machine, computed again on your computer. GitHub does the same every day, and [keeps the receipts]({{ GITHUB }}/tree/live).

## Look at the chain

BLIN is subnet **733** of Bittensor's testnet. [Open a testnet explorer]({{ CHAIN }}): it reads the chain through Opentensor's public node, `wss://test.finney.opentensor.ai:443`. With Bittensor's own tool:

```sh
btcli subnet show 733 --network test
```

## A claim, a test

| Claim | Program |
|---|---|
| A cut model gives the same bits as the whole one | `tests/test_architectures.py`, `tests/test_reference.py` |
| Cheaters are caught, honest machines are not | `tests/test_audit.py`, `tests/test_one_layer.py` |
| 59 attacks have a defence | `tests/test_attacks.py` |
| Honest work pays best | `scripts/strategies.py`, `scripts/cheat.py` |
| No validator is in charge | `tests/test_council.py`, `tests/test_together.py` |
| Copying weights does not pay | `tests/test_copiers.py`, `scripts/copiers.py` |
| A receipt that lies is found out | `tests/test_service.py` |
| A lighter model does not show in the answers, and one check finds it | `scripts/same_name.py`, `scripts/calibrate_audit.py` |
| An answer survives a machine that leaves | `tests/test_move.py`, `tests/test_silent.py` |
| Speculation never changes an answer | `tests/test_speculation.py` |
| The figures of this site come from the calculation | `tests/test_site.py` |

Run one with `uv run python tests/test_council.py`. The tests run [at every push]({{ GITHUB }}/actions/workflows/tests.yml), on GitHub's computers.
