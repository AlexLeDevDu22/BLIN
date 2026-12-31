title: Graphics cards and servers
description: Run BLIN miners on graphics cards and servers with the miner program: several cards under one key, direct links, memory per card.
---
# Graphics cards and servers

`blin` finds your card by itself. For a server, or to use a Bittensor wallet of your own, run the miner from the sources.

## Install

```sh
git clone https://github.com/AlexLeDevDu22/BLIN && cd BLIN
uv sync
./scripts/build_engine.sh
```

The script finds CUDA, ROCm or Metal, and builds the engine for it.

## Run

```sh
BLIN_NETWORK=test BLIN_NETUID=733 uv run python -m blin.miner --wallet NAME --hotkey NAME
```

The hotkey must be registered on the subnet. The miner then finds the validators on chain and works for all of them at once.

| Option | |
|---|---|
| `--card N` | Only this card. By default, all of them |
| `--mem-mib MIB` | Memory given to BLIN, for each card |
| `--port PORT` | A port that can be reached from the internet, for direct links |
| `--label NAME` | The name shown on the network |
| `--threads N`, `--cpu` | The processor instead of the card |

## Several cards

Each card is a machine of its own under the same hotkey: measured, placed and paid for its own work. The cards of one server make neighbours on a line, and words cross them without leaving the box. One hotkey may connect up to 64.

They share one reputation. A card that cheats costs its pay to all the others.

## Direct links

Without a port, what your machine computes goes through a validator. With `--port`, the machine before it on the line sends it straight, encrypted. A trip takes about 15 ms instead of 40.

## Which card for which model

| Memory of the card | It suits |
|---|---|
| 8 to 16 GB | gpt-oss 120B, Qwen3.5 122B, Qwen3.5 35B |
| 24 to 32 GB | Qwen3.5 397B, DeepSeek V4 Flash |
| 96 GB and more | DeepSeek V4 Pro, Kimi K3.1 Pro, GLM 5.3, DeepSeek V4.1 Flash |

[The simulation](/simulation/) shows what a line of your cards would give.
