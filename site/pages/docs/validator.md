title: Run a validator
description: Run a BLIN validator that serves users and votes, or one that only checks the others with a single processor core.
---
# Run a validator

There are two ways, by what you have.

| | Full validator | Checking validator |
|---|---|---|
| **It does** | Measures the machines, serves users, checks, votes, writes the pay | Computes the checks of the others again, writes the pay |
| **It needs** | A server with a public https address | One processor core and a copy of the model |
| **Program** | `blin.validator` | `blin.second` |

Both need a hotkey registered on the subnet, with a validator permit.

## Install

```sh
git clone https://github.com/AlexLeDevDu22/BLIN && cd BLIN
uv sync
./scripts/build_engine.sh
```

## Check only

```sh
BLIN_NETWORK=test BLIN_NETUID=733 uv run python -m blin.second --wallet NAME --hotkey NAME
```

It draws checks of the other validators, computes them **before** it is shown what the machine answered, and writes its own weights. A validator that lies is seen.

## Full validator

```sh
BLIN_NETWORK=test BLIN_NETUID=733 uv run python -m blin.validator \
  --wallet NAME --hotkey NAME --public-url https://your.address
```

It writes this address on chain. Machines and the other validators find it there, and it takes its seat in [the council](/how-it-works/council/): the plan is computed by all, and valid with two thirds of the stake.

| Option | |
|---|---|
| `--public-url URL` | The https address of this validator, written on chain |
| `--model MODEL` | The model to serve |
| `--audit-threads N` | Threads for the checks |
| `--audit-rate R` | Checks per completed request, at most |
| `--slots N` | Requests that a line carries at once, at least |
| `--ban SECONDS` | How long a cheater is excluded. It doubles at each failure |
| `--epoch SECONDS` | The least time between two writes of the weights |
| `--main URL` | Run another model for the validator at this address, with the same hotkey |

`uv run python -m blin.validator --help` lists them all. The live view is at `http://localhost:8765`.

## Another model

Any open model that the engine can cut, from Hugging Face, in the GGUF format:

```sh
uv run python -m blin.validator --model owner/repository/file.gguf
```

Each machine downloads only its own layers. [Look for your model](/models/)

## Sell answers

Every full validator is a service of Bittensor: it describes what it offers in `/v1/service.json`, and counts what each customer [spent in gamma](/docs/api/payment/). The owner of the subnet publishes the address of this document on chain, and any wallet finds it. The prices are in [`blin/weights.py`]({{ GITHUB }}/blob/main/blin/weights.py).

## What you earn

A validator is paid by Bittensor for weights that agree with the others. Copying them does not work: [each machine is paid at an hour that only those who check can know](/how-it-works/rewards/).
