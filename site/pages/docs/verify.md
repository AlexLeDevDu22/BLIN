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

## Check an answer that you just got

```sh
uv run python scripts/receipt.py "Why is the sky blue?"
```

It asks the test network, then checks the [receipt](/docs/api/receipts/): the signature, the weights, and one layer of each machine, computed again on your computer.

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
| Honest work pays best | `scripts/strategies.py` |
| No validator is in charge | `tests/test_council.py`, `tests/test_together.py` |
| Copying weights does not pay | `tests/test_copiers.py`, `scripts/copiers.py` |
| A receipt that lies is found out | `tests/test_service.py` |
| An answer survives a machine that leaves | `tests/test_move.py`, `tests/test_silent.py` |
| Speculation never changes an answer | `tests/test_speculation.py` |
| The figures of this site come from the calculation | `tests/test_site.py` |

Run one with `uv run python tests/test_council.py`. The tests run [at every push]({{ GITHUB }}/actions/workflows/tests.yml), on GitHub's computers.
