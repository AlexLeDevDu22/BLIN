<a href="https://blin.garinio.com"><picture><source media="(prefers-color-scheme: dark)" srcset="site/public/brand/blin-night.svg"><img src="site/public/brand/blin.svg" alt="BLIN" width="340"></picture></a>

# BLIN — Bittensor Lightweight Intelligence Network

**The largest open models, run by many small owners, with a receipt for every answer.**

[![tests](https://github.com/AlexLeDevDu22/BLIN/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/AlexLeDevDu22/BLIN/actions/workflows/tests.yml)
[![GitHub asks the live network questions every day, and computes the work again](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/live/badge.json)](https://github.com/AlexLeDevDu22/BLIN/tree/live)
[![Bittensor testnet, NetUID 733](https://img.shields.io/badge/Bittensor%20testnet-NetUID%20733-1f6feb)](https://blin.garinio.com/network)
[![For judges](https://img.shields.io/badge/for%20judges-start%20here-2ea44f)](JUDGES.md)

**[For judges](JUDGES.md)** | **[Website](https://blin.garinio.com)** | **[Live network](https://blin.garinio.com/network)** | **[Film, 4 min](https://github.com/AlexLeDevDu22/BLIN/releases/tag/checkpoint-2)** | **[Documentation](https://blin.garinio.com/docs/)**

**You pay for a model by its name, and nothing tells you which one answered.** 11 of 31 endpoints of commercial providers did not give the answers of the weights that Meta published ([ICLR 2025](https://arxiv.org/abs/2410.20247v2)). We served a lighter copy of a model under its name:
over 600 questions, the answers did not give it away. [One check did](docs/DEMAND.md).

**And the best open models no longer fit in what people own.** Kimi K3.1 Pro weighs 1,560 GB, a large graphics card holds 96.

BLIN is a Bittensor subnet that cuts a model by layers. Each machine holds a few of them, strangers form a *line* that holds them all, and they answer together over the internet. Once an answer is written, **a validator may draw any layer of any machine, and compute it again**.
Each machine is paid for the layers it computed, once checked. The customer gets a signed receipt, that anybody can check.

Built for the [2026 Bittensor Global Hackathon](https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon), **Track 1: Build a Subnet**. On the testnet: **subnet 733**.

## Check a giant, from your browser

DeepSeek V4 Flash has 291 billion parameters and weighs 97 GB. It answered from [14 computers of 16 GB](https://github.com/AlexLeDevDu22/BLIN/actions/runs/53019373486) that GitHub lends to everybody, and that share nothing but the internet. None of them could hold a fifth of it. Your computer cannot either, **but it can check the answer**.

[![The question, the answer of DeepSeek V4 Flash, and its receipt: 14 machines for 43 layers, one layer of each drawn after the answer and computed again, 14 right of 14](docs/perf/receipt.jpg)](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/check_giant.ipynb)

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/check_giant.ipynb) for free, with nothing to install: *Run all*, and a few minutes. Or on your computer:

```bash
# Linux, nothing to build
curl -fsSL https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/scripts/check_giant.sh | sh

# Mac or Linux, in a copy of the repository
uv sync && scripts/build_engine.sh
uv run python scripts/receipt.py --file evidence/giant-2026-12-31
```

It reads the receipt and its signature, draws one of the 14 machines, downloads the only layer it needs (2.3 GB of the 97), computes it again on this very text, and compares. Change one number of the work, or one word of the answer, and it says so.
A bare computer without a graphics card does all of this [in a minute](docs/MEASURES.md#10-a-giant-answers), a Mac with 7 GB of memory did it too, and GitHub draws a machine again every day:
[![every day](https://github.com/AlexLeDevDu22/BLIN/actions/workflows/check.yml/badge.svg?branch=main)](https://github.com/AlexLeDevDu22/BLIN/actions/workflows/check.yml)

## What you can check now

| | | Check it |
|---|---|---|
| **The subnet**, testnet 733 | in 75 hours: 35,530 answers, 26,051 audits, no honest machine accused, 222 writes of the weights on chain | [live](https://blin.garinio.com/network), `scripts/verify.py` |
| **A receipt for each answer** of the live network | GitHub asks it questions every day, and computes the work again | [what it found](https://github.com/AlexLeDevDu22/BLIN/tree/live), `scripts/receipt.py "Why is the sky blue?"` |
| **An open API**, no account, no key | it speaks OpenAI's format | `curl https://blin.garinio.com/v1/models` |
| **A giant, on demand** | 45 minutes on GitHub's free computers, from your own copy of the repository | `gh workflow run giant.yml -f model="DeepSeek V4 Flash"` |
| **Validators that agree** | two others, on other computers, chips and another network: 3,689 checks, 3,689 times the same verdict | [logs](evidence/testnet-733/), `tests/test_second.py` |
| **An NVIDIA card** | 1,500 honest audits of 1,500 pass, every cheat is caught | [the notebook](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/new_card.ipynb), free on Colab |
| **36 test jobs**, x86 and Arm | cut models, cheats, lying validators, payments | [at every push](https://github.com/AlexLeDevDu22/BLIN/actions/workflows/tests.yml) |
| **A client** | one command on Linux and Mac, or the [app on the App Store](https://apps.apple.com/app/blin-miner/id6849986822) | [join](#join-the-test-network) |

## How it works

DeepSeek V4 Pro has 61 layers and weighs 865 GB. This is how BLIN's planner shares it between two workstations of 512 GB and a graphics card of 96 GB:

![A question crosses layers 1 to 29 on a workstation, 30 to 58 on another and 59 to 61 on a graphics card, with 30 KB per word between them. The validator computes one layer again, drawn after the work, and writes the weights to Bittensor](docs/perf/line.svg)

1. **Measured.** The validators time each new machine on real layers. What a machine says of its own speed can only make it look slower.
2. **Placed.** Every validator computes the same plan, and two thirds of the stake sign it. **No validator is in charge**: a machine obeys the vote, and nobody else.
3. **At work.** While one machine works on your word, the others work on the words of other people, like on an assembly line.
4. **Checked.** The layer and the text are drawn after the work: a machine cannot know what will be looked at. If the numbers differ, it is banned and loses what it had not been paid yet.
5. **Paid.** `layers held × words written`, once a check has passed. Each validator turns this work into weights, and Bittensor pays by them.

## Can you cheat?

| What a machine does instead of its work | One check catches or doubts it | A day of it earns, next to honest work |
|---|---:|---:|
| Makes up its answers, or hands on what it receives | 100 % | 0 % |
| Computes with 4 bits instead of 8 | 99.9 % | 0 % |
| Computes with 6 bits, to save a quarter of the memory | 97 % | 0 % |
| Makes up one answer in ten | when it is drawn | 3 % |
| The best cheat we know: 6 bits for users only, with a client that cannot show one layer | always in doubt | 57 % |

A doubt is not paid, and two in a row are a failure. This is with a check every 14 seconds, as in a region of a hundred machines; [the others](docs/MEASURES.md#3-audits). [59 attacks](docs/INCENTIVE.md) are written down, each with its defence and an automatic test: lying validators, false identities, replayed payments,
copied weights (a validator that copies the others earns 37 % of an honest one, simulated).

**Write your own cheat in ten lines**, and the real auditor judges it. If it pays, [tell us](https://github.com/AlexLeDevDu22/BLIN/issues/new?template=cheat.md):

```bash
uv run python scripts/cheat.py my_cheat.py
```

## Who buys, and who earns

**The first customers we go to see are subnets.** Six of them score or judge their miners with an open model that somebody else runs. The most careful pin its name, its provider, even the precision of its weights, and still cannot tell what answered. We read the public code of 120 subnets: [the list, line by line](docs/DEMAND.md).
Then comes all the work that reads a lot and can wait: extracting, classifying, checking.

- **They pay on chain**, in [gamma](https://www.bittensor.com/docs/guides/gamma), with the key they already have: no account, no card. An answer that fails its check is free. Tested on a local chain, it opens on subnet 733 when gamma is turned on there.
- **A small owner is not crushed.** A used RTX 4090 at home keeps **$1.17 to $2.81 a day** once its electricity is paid, on full lines of Qwen3.5 397B, with customers as the only income: as much for each dollar of hardware as an owner who has 40 % of the network.
  It takes 80 % of the emission for the machines, which we plan after a year: with the 41 % that a subnet starts with, the same card would lose money in Germany ([ECONOMY](docs/ECONOMY.md), calculated).
- **Beyond emissions.** At the price of the median subnet, the customers of 389 machines with full lines burn as much alpha as the chain mints (calculated).

## What lines of large cards would write

[![The same machines answer 10,000 people who ask DeepSeek V4 Pro: 19,000 tokens per second each on its own, 165,000 with BLIN](docs/perf/alone.jpg)](https://blin.garinio.com/simulation/)

Alone, a card keeps most of a giant in slow memory, and **waits 93 % of the time**. In a line, it computes. For 10,000 people who ask at once:

| Open model | Parameters | The line that the router makes | Lines | For everyone | The same machines, each alone | For each person |
|---|---|---|---:|---:|---:|---:|
| Kimi K3.1 Pro | 2.78 trillion | 14 NVIDIA B200 | 200 | **70,900 tokens/s** | 6,880 | 7.1 |
| DeepSeek V4 Pro | 1.6 trillion | 11 NVIDIA H200 | 334 | **165,000 tokens/s** | 19,000 | 17 |
| DeepSeek V4.1 Flash | 748 billion | 6 RTX PRO 6000 | 371 | **180,000 tokens/s** | 40,300 | 18 |
| Qwen3.5 397B | 397 billion | 15 RTX 4090 | 193 | **146,000 tokens/s** | 39,600 | 15 |

**Calculated**, from layers that we timed at their true size, for machines in one city. Two other teams have run such lines on real cards, for one person, and both went **faster than our calculation**: DeepSeek V4 Pro on [11 cards of 96 GB](https://pluralis.ai/blog/decentralized-serving-of-1t-models/), 17.8 tokens/s where we count 9,
and DeepSeek V4 Flash on [six RTX 5090](https://github.com/leyten/shard), 30 where we count 22. [Try other models and crowds](https://blin.garinio.com/simulation/), [how we count](docs/SIMULATION.md).

**Nine models** are in the catalogue, up to Kimi K3.1 Pro. Each one wakes up by the vote as soon as the machines present can hold it. The engine cuts **259 of the 300** most downloaded open models, and Mistral 5 twelve days after its release ([MODELS](docs/MODELS.md)).

## Where it stands

| | |
|---|---|
| **Live on the testnet** | the whole mechanism, on Qwen3.5 0.8B: lines, audits, votes, weights, API, and [a receipt for every answer](https://blin.garinio.com/docs/api/receipts/). One validator writes the weights today; two others have checked its work |
| **Run with real weights** | a giant of 291 billion parameters, on 14 computers without a graphics card, with its receipt |
| **Tested with real programs** | four validators, the largest killed in the middle of the answers of the others; payments in gamma on a local chain |
| **Simulated** | 64 validators, 21 of them lying, and 1,000 machines; 100,000 machines on the Earth; a day of each cheat |
| **Calculated** | the speed of the giants on large cards, and what a machine earns |
| **Next** | twenty separate desktop computers in January; then a first line of graphics cards, seven of 16 GB for gpt-oss 120B, and a first subnet that pays; validators and miners from outside, and the giants ([roadmap](docs/ROADMAP.md)) |

## Next to other networks

| | What you bring | What proves an answer |
|---|---|---|
| [Chutes](https://github.com/chutesai/chutes-miner) (64) | a whole server, with a sealed processor (Intel TDX) | the processor attests the program that it runs |
| [Engy](https://github.com/hanlinai/engy/blob/main/docs/SN53_ONE_PAGER.md) (53) | 80 % of the emission is for servers of eight B200 or B300 | the server is checked when it joins; a proof for each answer is on its roadmap |
| [Lampas](https://github.com/PluralisResearch/lampas), [Shard](https://github.com/leyten/shard) | one card, in a line that holds a giant | not subnets of Bittensor: their aim is speed, and they get it |
| **BLIN** (733) | **one card, or any computer** | **a layer computed again, on the receipt of the answer** |

## Join the test network

Lend a machine to subnet 733. No wallet, no password, no port to open: the client makes its own key and the subnet registers it. **Test version: the points have no value.** On Linux or macOS (it needs git, cmake and a C++ compiler):

```bash
curl -fsSL https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/scripts/install.sh | sh
blin              # a live view: what your computer runs, its audits, the whole line of machines
```

Or the [BLIN app](https://apps.apple.com/fr/app/blin-miner/id6849986822) for iPhone, native on Mac too ([sources](ios/)). To run a validator, a miner with several cards, or each program by itself: [RUN](docs/RUN.md).

**The whole network on one computer**, with [Docker](https://www.docker.com/) and about 8 GB of memory: six simulated machines share a model that none of them can hold, with a local chain.

```bash
scripts/demo.sh up                   # first run: ~10 min, then open http://localhost:8765
scripts/demo.sh cheat                # a machine that works honestly for 90 s, then cheats: watch it get caught
scripts/demo.sh unplug workstation   # cut a machine off mid-answer; the answer goes on. `plug workstation` brings it back
```

**In your own programs**, one address changes:

```python
from openai import OpenAI

network = OpenAI(base_url="https://blin.garinio.com/v1", api_key="none")
question = [{"role": "user", "content": "Why is the sky blue?"}]
for part in network.chat.completions.create(model="qwen3.5-0.8b", messages=question, max_tokens=60, stream=True):
    print(part.choices[0].delta.content or "", end="", flush=True)
```

## The documents

| | |
|---|---|
| [PROPOSAL](docs/PROPOSAL.md) | the project in short: solution, architecture, Bittensor, market, roadmap |
| [INCENTIVE](docs/INCENTIVE.md) | what is paid, who decides, every attack and its defence |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | how it works, and why |
| [DEMAND](docs/DEMAND.md), [ECONOMY](docs/ECONOMY.md) | who needs checked answers; who gets the money, with the emissions and beyond |
| [MEASURES](docs/MEASURES.md), [PERFORMANCE](docs/PERFORMANCE.md) | all that we measured, and how to do it again; nine optimizations, 2.8 times more words per second for a user |
| [SIMULATION](docs/SIMULATION.md), [GIANTS](docs/GIANTS.md), [MODELS](docs/MODELS.md), [SPLITTING](docs/SPLITTING.md) | how fast a line would answer, what the largest models need, the ways to cut them |
| [RUN](docs/RUN.md), [ROADMAP](docs/ROADMAP.md), [OPTIMIZATIONS](docs/OPTIMIZATIONS.md) | every command; what comes next; the catalogue of ideas |

All the code was written during the hackathon, from 13 December 2026. Third-party code: [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT), pinned and patched by `engines/llamacpp/blin-layer-range.patch` (Mistral 5 is its own later commit, in `engines/llamacpp/mistral-5.patch`),
the Bittensor SDK, and the Qwen3.5 models (Apache-2.0). BLIN is under the [MIT license](LICENSE).
