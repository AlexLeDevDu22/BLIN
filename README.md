# BLIN — Bittensor Lightweight Intelligence Network

**The largest open AIs in the world, run by machines that do not have to trust each other.**

[![tests](https://github.com/AlexLeDevDu22/BLIN/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/AlexLeDevDu22/BLIN/actions/workflows/tests.yml)
[![Bittensor testnet, NetUID 733](https://img.shields.io/badge/Bittensor%20testnet-NetUID%20733-1f6feb)](https://blin.garinio.com/network)
[![MIT](https://img.shields.io/badge/license-MIT-1f6feb)](LICENSE)
[![Website](https://img.shields.io/badge/website-blin.garinio.com-EDBE4F)](https://blin.garinio.com)
[![Simulation: pick an AI and a crowd](https://img.shields.io/badge/simulation-pick%20an%20AI%20and%20a%20crowd-EDBE4F)](https://blin.garinio.com/simulation/)
[![Film, 4 min](https://img.shields.io/badge/film-4%20min-EDBE4F)](https://github.com/AlexLeDevDu22/BLIN/releases/tag/checkpoint-2)
[![App Store](https://img.shields.io/badge/App%20Store-BLIN-0D96F6?logo=apple&logoColor=white)](https://apps.apple.com/app/blin-miner/id6849986822)
[![259 of the 300 most downloaded open models can be cut](https://img.shields.io/badge/open%20models-259%20of%20300-2ea44f)](docs/MODELS.md)
[![For judges](https://img.shields.io/badge/for%20judges-start%20here-2ea44f)](JUDGES.md)

**[For judges](JUDGES.md)** | **[How it works, in pictures](https://blin.garinio.com/how-it-works/)** | **[Documentation](https://blin.garinio.com/docs/)** | **[Simulation: pick an AI and a crowd](https://blin.garinio.com/simulation/)** | **[Film, 4 min](https://github.com/AlexLeDevDu22/BLIN/releases/tag/checkpoint-2)** |
**[Market and go-to-market](docs/PROPOSAL.md#5-market-and-go-to-market)** | **[Join with your machine](#join-the-test-network)**

The best open models no longer fit in one machine: Kimi K3.1 Pro has 2.78 trillion parameters and weighs 1,560 GB. BLIN is a Bittensor subnet that cuts such a
model by layers. Each machine holds a part, a few of them answer together over the internet, and each earns for the layers it computes, **once validators have computed
some of its work again**. And **no validator is in charge**: all of them compute the same plan, and two thirds of the stake make it valid.

Built for the [2026 Bittensor Global Hackathon](https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon), **Track 1: Build a Subnet**. In development, on the Bittensor testnet: **subnet 733**.

[![The largest AIs on Earth, run by thousands of machines](site/public/share.jpg)](https://blin.garinio.com)

## The same machines, the traditional way and with BLIN

[![The same machines answer 10,000 people who ask DeepSeek V4 Pro: 19,000 tokens per second each on its own, 165,000 with BLIN](docs/perf/alone.jpg)](https://blin.garinio.com/simulation/)

No card holds a giant. The traditional way, each machine runs the whole AI by itself: it keeps 85 % of DeepSeek V4 Pro in its slow memory, and its card **waits 93 % of the time**. With BLIN, eleven machines hold all of it in their fast memory,
and each works on the words of other people at the same moment, like an assembly line. **So the more people ask, the wider the gap.** On one line of 11 NVIDIA H200:

| People at once | The 11 machines, each alone | The same 11, with BLIN | |
|---:|---:|---:|---:|
| 1 | 5.0 tokens/s | 20.4 tokens/s | × 4.1 |
| 16 | 55.6 tokens/s | 306 tokens/s | × 5.5 |
| 30 | 56.9 tokens/s | 495 tokens/s | **× 8.7** |

GLM 5.3 goes from × 7.3 for one person to **× 13.8** for 24, and Kimi K3.1 Pro from × 3.8 to **× 10.3** for 50. Calculated, not measured, with the best case for the machine alone.
BLIN is made for the models that do not fit in one card: [the whole calculation](docs/SIMULATION.md#the-same-machines-the-traditional-way).

## What a line would give

**[Pick an AI and a crowd](https://blin.garinio.com/simulation/)**: the router makes the lines, and you see what the whole network writes. For 10,000 people who ask at the same moment:

| Open model | Parameters | The line that the router makes | Lines | For everyone | The same machines, each alone | For each person |
|---|---|---|---:|---:|---:|---:|
| Kimi K3.1 Pro | 2.78 trillion | 14 NVIDIA B200 | 200 | **70,900 tokens/s** | 6,880 | 7.1 |
| DeepSeek V4 Pro | 1.6 trillion | 11 NVIDIA H200 | 334 | **165,000 tokens/s** | 19,000 | 17 |
| GLM 5.3 | 753 billion | 10 NVIDIA H200 | 417 | **179,000 tokens/s** | 12,900 | 18 |
| DeepSeek V4.1 Flash | 748 billion | 6 RTX PRO 6000 | 371 | **180,000 tokens/s** | 40,300 | 18 |
| **Mistral 5 Flash**, out on 17 December | 422 billion | 5 RTX PRO 6000 | 500 | **175,000 tokens/s** | 50,400 | 18 |
| Qwen3.5 397B | 397 billion | 15 RTX 4090 | 193 | **146,000 tokens/s** | 39,600 | 15 |
| gpt-oss 120B | 117 billion | 7 RTX 5080 | 213 | **173,000 tokens/s** | 61,800 | 17 |
| Qwen3.5 35B | 35 billion | 15 RTX 5060 | 141 | **175,000 tokens/s** | 126,000 | 17 |

More people do not wait longer: the router makes more lines. A machine more on a line makes room for more people, not faster answers.
Machines in the same city. **Calculated**, from the time of layers that we ran at their true size. People read about 5 tokens per second. The formula: [docs/SIMULATION.md](docs/SIMULATION.md).

## The models

**One subnet, nine models, the giants included**: Kimi K3.1 Pro, DeepSeek V4 Pro, GLM 5.3, DeepSeek V4.1 Flash, Qwen3.5 397B, DeepSeek V4 Flash, gpt-oss 120B, Qwen3.5 35B and Qwen3.5 0.8B. A machine does not choose: it joins, and the
network gives it layers. **Each model wakes up by itself as soon as the machines present can hold it**, first those that users ask for, then the largest ([ARCHITECTURE](docs/ARCHITECTURE.md) §4).

**And almost any other.** The engine has no list of models: it reads the graph of a model and finds by itself where to cut and what must travel. That covers **259 of the 300** most downloaded open models that write text ([MODELS](docs/MODELS.md)),
and **Mistral 5, twelve days after its release**, with three lines of ours. (Its license asks for an agreement with Mistral AI before anyone sells access to it: it is ready, not offered.)

**A giant has answered:** DeepSeek V4 Flash, 291 billion parameters, with its real weights, cut across [14 computers of 16 GB](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52662654143) that share nothing but the internet. None of them could hold a fifth of it.

## How it works

DeepSeek V4 Pro has 61 layers and weighs 865 GB. This is how BLIN's planner shares it between two workstations of 512 GB and a graphics card of 96 GB:

![A question crosses layers 1 to 29 on a workstation, 30 to 58 on another and 59 to 61 on a graphics card, with 30 KB per word between them. The validator computes one layer again, drawn after the work, and writes the weights to Bittensor](docs/perf/line.svg)

1. **Measured.** The validators time each new machine on real layers. What a machine says of its own speed can only make it look slower.
2. **Placed.** Every validator computes the same plan: as many layers as the machine can hold and compute in the time that its neighbours take. Two thirds of the stake sign it.
3. **At work.** Each word crosses the line. While one machine works on your word, the others work on the words of other people.
4. **Checked.** After an answer, a validator draws one of the machine's layers and computes it again. The machine cannot know which one. If the numbers differ, it is banned and loses what it had not been paid yet.
5. **Paid.** `layers held × words written`, once a check has passed. Each validator turns this work into weights on chain, and Bittensor pays by them.

### No validator is in charge

```mermaid
flowchart TB
    subgraph council [The same algorithm in every validator, two thirds of the stake decide]
        V1[Validator] <--> V2[Validator]
        V2 <--> V3[Validator]
        V1 <--> V3
    end
    U1[Users] --> V1
    U2[Users] --> V2
    U3[Users] --> V3
    council -- signed orders --> L1[A line of machines]
    council -- signed orders --> L2[Another line]
    V1 & V2 & V3 -- their own weights --> C[(Bittensor)]
```

- **The lines, the pay and the models that wake up are voted.** Each validator signs what it measured, computes the plan itself from everybody's signed facts, and signs the result. The same facts give the same plan, to the last bit.
- **A machine obeys two thirds of the stake, nobody else.** It checks the signatures itself, against the stakes it reads on chain.
- **Any of them can stop, even the largest.** Machines are connected to all of them: the answers of the others go on, and a new plan is voted without it.
- **A liar changes nothing.** Speeds and pay are medians by stake.

Played on the real code with **64 validators and 1,000 machines, 21 of the validators lying**: every machine at work, and a line made again 3.8 seconds after one of its machines stops (messages and faults simulated, `scripts/council.py`).
With real programs, the largest of four validators is killed in the middle of the answers of the others, which go on (`tests/test_together.py`). The whole protocol: [INCENTIVE](docs/INCENTIVE.md) §5.

## What is proven

| Question | Answer | Check it |
|---|---|---|
| Does it run on Bittensor? | Subnet **733**, over 75 hours: 35,530 answers, **1,015,968 words**, **222 writes of the weights** on chain | [live](https://blin.garinio.com/network), `scripts/verify.py` |
| Is the work really checked? | **26,051 audits**, no honest machine accused. Skipped layers, invented words, and weights of 4 or 6 bits instead of 8 are caught | [INCENTIVE](docs/INCENTIVE.md) §4, `tests/test_audit.py` |
| Can it be cheated? | **56 attacks written down, each with its defence and an automatic test**. Honest work pays more than each of the ways to cheat we played | `tests/test_attacks.py`, `scripts/strategies.py` |
| Does it depend on one validator? | **No.** Below a third of the stake, nobody can change the lines, block them, or favour a machine | `tests/test_council.py`, `tests/test_together.py` |
| Do validators agree on the work? | Two others, on other computers, chips and another network, drew audits and computed them again: **3,689 checks, 3,689 times the same verdict** | [logs](evidence/testnet-733/), `tests/test_second.py` |
| Can a validator copy the others instead of checking? | It would earn **37 %** of an honest one at best (simulated on the chain's own rules) | [INCENTIVE](docs/INCENTIVE.md#why-copying-does-not-pay), `tests/test_copiers.py` |
| Does a small owner earn? | An RTX 4090 at home keeps **$1.64 to $3.36 a day** once its electricity is paid, on full lines of Qwen3.5 397B, and earns more for each dollar of hardware than an owner who has 40 % of the network (calculated, 100 to 1,000 machines, emissions not counted) | [ECONOMY](docs/ECONOMY.md) |
| Is the answer the same? | To the last bit, for 150 models cut everywhere they can be | `tests/test_architectures.py` |
| What if a machine leaves? | The answer goes on elsewhere from its last word; the line is repaired without stopping the others | `tests/test_move.py`, `tests/test_silent.py` |
| Can a stranger join? | One command on Linux or a Mac, or the [app on the App Store](https://apps.apple.com/app/blin-miner/id6849986822): no wallet, no account, no port to open | [Join](#join-the-test-network) |

**Do not believe us: compute it again.** This takes [real work of the testnet's machines](evidence/testnet-733/README.md) and computes it **on your computer**, with your own copy of the model, checks that made-up numbers are refused, and reads the chain. No wallet:

```bash
uv sync && scripts/build_engine.sh        # once, a few minutes
uv run python scripts/verify.py           # then a minute
```

## Every wait counts

![What each optimization brings, from the start to the last one](docs/perf/curve.jpg)

Between two machines, the internet takes longer than the computing. Nine optimizations hide it: on a simulated line, a user gets 2.8 times more words per second, the whole network makes 2.6 times more, and the first word of a long question comes 4.7
times sooner: [docs/PERFORMANCE.md](docs/PERFORMANCE.md).

## Made for a very large network

![A simulation of a hundred thousand large machines on the Earth](docs/perf/world.jpg)

Nothing in BLIN grows with the size of the network: it is cut into regions of 500 machines at most, and lines are made of neighbours. We ran the validator's own code on a virtual clock, with large machines that take the time we measured on layers at their
true size. A hundred thousand of them would keep 20,190 copies of DeepSeek V4 Pro awake for 403,000 people at once: 76.7 billion tokens a day (simulated, [ARCHITECTURE](docs/ARCHITECTURE.md) §10).

## The documents

| | |
|---|---|
| [PROPOSAL.md](docs/PROPOSAL.md) | the project in short: solution, architecture, Bittensor, market, roadmap |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | how it works, and why |
| [INCENTIVE.md](docs/INCENTIVE.md) | what is paid, who decides, every attack and its defence |
| [ECONOMY.md](docs/ECONOMY.md) | what the owner of a machine is left with |
| [MODELS.md](docs/MODELS.md), [GIANTS.md](docs/GIANTS.md) | the models that BLIN serves, and the machines that the largest ones need |
| [SIMULATION.md](docs/SIMULATION.md), [SPLITTING.md](docs/SPLITTING.md) | how fast a line of your choice would answer; the ways to split a giant, compared |
| [PERFORMANCE.md](docs/PERFORMANCE.md), [OPTIMIZATIONS.md](docs/OPTIMIZATIONS.md), [MEASURES.md](docs/MEASURES.md) | what each optimization brings, the whole catalogue, and the measures |
| [ROADMAP.md](docs/ROADMAP.md) | what comes next |

## Join the test network

Lend a machine to BLIN's subnet on the testnet (733). No wallet, no password, no account: each client makes its own key and the subnet registers it. **Test version: the points have no value.**

- **Linux or macOS, in a terminal** (it needs git, cmake and a C++ compiler):

  ```bash
  curl -fsSL https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/scripts/install.sh | sh
  blin              # a live view: what your computer runs, its audits, the whole line of machines
  ```

  `blin --memory 2048` lends more memory (default 1024 MiB), `blin --plain` writes plain lines, for a server.

- **With a screen**: the [BLIN app for iPhone](https://apps.apple.com/fr/app/blin-miner/id6849986822), native on Mac too. Its sources are in [ios/](ios/).

## Try it: the whole network on one computer

Six simulated machines share a model that none of them can hold alone, with a local chain. It needs [Docker](https://www.docker.com/) with about 8 GB of memory, on Linux, macOS or Windows.

```bash
scripts/demo.sh up                   # first run: ~10 min, then open http://localhost:8765
scripts/demo.sh cheat                # a machine that works honestly for 90 s, then cheats: watch it get caught
scripts/demo.sh unplug workstation   # cut a machine off mid-answer; the answer goes on. `plug workstation` brings it back
scripts/demo.sh down
```

**Live** shows the lines, the words crossing the machines, the checks and the pay. **Lab** is yours: ask a question on the line of your choice, compare with the whole model, add, change or unplug machines.

**Your own programs** can use the network: it speaks the language of OpenAI's API.

```python
from openai import OpenAI

network = OpenAI(base_url="http://localhost:8765/v1", api_key="none")
question = [{"role": "user", "content": "Why is the sky blue?"}]
for part in network.chat.completions.create(model="qwen3.5-0.8b", messages=question, stream=True):
    print(part.choices[0].delta.content or "", end="", flush=True)
```

**To choose instead of writing**, `POST /v1/systemone` asks for a decision: the model reads the text once and says how likely each choice is, in one trip through the line. **A miner may use the model it serves**: `blin --key` prints the address and a key for the program of your choice.

## Real machines

```bash
uv sync                                  # Python 3.12, Bittensor SDK v11
./scripts/build_engine.sh                # llama.cpp pinned + our layer-range patch; finds CUDA, ROCm or Metal by itself
N_MINERS=3 ./scripts/localnet_setup.sh   # local chain in Docker, subnet, validator, 3 miner hotkeys
uv run python -m blin.validator          # dashboard on http://localhost:8765
uv run python -m blin.miner --hotkey m1                                   # on every graphics card of the machine
uv run python -m blin.miner --hotkey m2 --cpu --mem-mib 800 --label second-machine
```

A miner opens the connections itself, so it needs no open port. On a server with several cards, each one is a machine of its own under the same hotkey. [This notebook](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/new_card.ipynb) runs it on an NVIDIA card that Google lends for free, and [this one](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/new_card_moe.ipynb) checks a mixture of experts of 35 billion parameters there.

**A validator** needs a key registered with a validator permit, and an address that machines can reach (`blin.validator --public-url`). With one processor core and no machine to serve, it can check only:

```bash
BLIN_NETWORK=test BLIN_NETUID=733 BT_WALLET_PATH=~/.bittensor/wallets uv run python -m blin.second --wallet NAME --hotkey NAME
```

**The iPhone and Mac app**, with Xcode and [XcodeGen](https://github.com/yonaskolb/XcodeGen): `scripts/build_engine_ios.sh && (cd ios && xcodegen generate) && open ios/BLIN.xcodeproj`

## Tests

They run on GitHub's computers [at every push](https://github.com/AlexLeDevDu22/BLIN/actions/workflows/tests.yml), x86 and Arm. Each file of [tests/](tests/) says in its first line what it shows. To start with:

```bash
uv run python tests/test_council.py     # the validators decide together: liars, silences, false orders, models that wake up
uv run python tests/test_together.py    # four validators and real machines, the largest validator killed in the middle of an answer
uv run python tests/test_attacks.py     # the attacks of INCENTIVE.md
uv run python tests/test_audit.py       # honest shards pass the audit, every kind of cheat is caught
uv run python tests/test_reference.py   # the split model computes exactly what the whole model computes
uv run python tests/test_subnet.py      # end to end, on the running Docker demo
```

## Hackathon disclosure

All the code in this repository was written during the hackathon, from December 13, 2026. Third-party
code: [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT), pinned and patched by
`engines/llamacpp/blin-layer-range.patch` (Mistral 5 is its own later commit, in `engines/llamacpp/mistral-5.patch`), the Bittensor SDK, and the Qwen3.5 models (Apache-2.0).

## Notes

- Local wallets live in `.localnet/wallets`, have no password, and only hold fake localnet TAO. Never reuse them on testnet or mainnet.
- The local chain is a single node with 0.25 s blocks, where miners register by proof of work. Reset it: `docker rm -f blin_localnet && rm -rf .localnet`.
