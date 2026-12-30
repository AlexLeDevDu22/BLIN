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

**[For judges](JUDGES.md)** | **[Simulation: pick an AI and a crowd](https://blin.garinio.com/simulation/)** | **[Film, 4 min](https://github.com/AlexLeDevDu22/BLIN/releases/tag/checkpoint-2)** |
**[Market and go-to-market](docs/PROPOSAL.md#5-market-and-go-to-market)** | **[Join with your machine](#join-the-test-network)**

The best open models no longer fit in one machine: Kimi K3.1 Pro has 2.78 trillion parameters and weighs 1,560 GB. BLIN is a Bittensor subnet that cuts such a
model by layers. Each machine holds a part, a few of them answer together over the internet, and each earns for the layers it computes, **once validators have computed
some of its work again**. The whole mechanism runs on the testnet today, [live](https://blin.garinio.com/network), with a small model; the giants are the next step.

Built for the [2026 Bittensor Global Hackathon](https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon), **Track 1: Build a Subnet**.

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
It is not a comparison with a data centre, and with a small AI that fits in one card, a machine alone does better: [the whole calculation](docs/SIMULATION.md#the-same-machines-the-traditional-way).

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
Machines in the same city. **Calculated, not measured**: the first giant to answer on BLIN did it on processors, far from these cards ([MEASURES](docs/MEASURES.md) §19). The time of a layer follows the ones we timed at their true size, and for one person two real lines built by other teams
are faster than what we count. People read about 5 tokens per second. The formula and its limits: [docs/SIMULATION.md](docs/SIMULATION.md).

## New: Mistral 5, twelve days after its release

Mistral AI released **Mistral 5** on 17 December: 422 billion parameters for Flash, with a new architecture. On 29 December BLIN cuts it between any two of its 52 layers.
The engine has no list of models: it reads the graph of a model and finds by itself where to cut and what must travel. llama.cpp learned to compute Mistral 5, and **three lines of ours were enough to share it**.

- **Checked** on a tiny copy with its exact structure and random weights: the same answer as in one piece, to the last bit, through the router, with several people at once, and with made-up work caught.
- **Planned** at its true size: 233 GB, 17.5 KB per word from a machine to the next.
- **Not yet**: its real weights. Its license also asks for an agreement with Mistral AI before anyone sells access to it, so it is ready, not offered.

## Do not believe us: compute it again

```bash
uv sync && scripts/build_engine.sh        # once, a few minutes
uv run python scripts/verify.py           # then a minute, no wallet
```

It takes [real work of the testnet's machines](evidence/testnet-733/README.md), computes it again **on your computer** with your own copy of the model, checks that made-up numbers are
refused, adds up the counters below, and reads on chain who writes the weights. GitHub's computers do the same at every push, on x86 and Arm.

## What is proven today

| Question | Answer | Check it |
|---|---|---|
| Does it run on Bittensor? | Subnet **733**, on a rented server for **75 hours**, restarted twice by us: 35,530 answers, **1,015,968 words**, **222 writes of the weights** on chain | [live](https://blin.garinio.com/network), `scripts/verify.py` |
| Is the work really checked? | **26,051 audits**, no honest machine accused. Skipped layers, invented words, and weights of 4 or 6 bits instead of 8 are caught | [INCENTIVE](docs/INCENTIVE.md) §4, `tests/test_audit.py` |
| Can it be cheated? | 47 attacks written down, **each with an automatic test**. Honest work pays more than each of the ways to cheat we played | `tests/test_attacks.py`, `scripts/strategies.py` |
| Who checks the validator? | **The other validators.** Each draws its audits, computes them again on its own copy of the model, and writes its own weights. Live from another computer, chip and network: **551 checks, 551 times the same verdict** | [log](evidence/testnet-733/second-validator.log), `tests/test_second.py` |
| Can a validator copy the others instead of checking? | It would earn **37 %** of an honest one at best, instead of 102 % before (simulated on the chain's own rules). Each machine is paid at an hour drawn at random, told only to validators that prove they computed | [INCENTIVE](docs/INCENTIVE.md#why-copying-does-not-pay), `tests/test_copiers.py` |
| How many validators? | Tested **from 2 to 64**, Bittensor's maximum. Once the others hold most of the stake, a first validator that lies pays nothing to its friend | [below](#as-many-validators-as-bittensor-allows), `tests/test_validators.py` |
| Which models? | **259 of the 300** most downloaded open models that write text have an architecture that BLIN cuts, the largest ones included, and **Mistral 5, twelve days after its release** | [MODELS](docs/MODELS.md) |
| Is the answer the same? | To the last bit, for 150 models cut everywhere they can be | `tests/test_architectures.py` |
| What if a machine leaves? | The answer goes on elsewhere from its last word; the line is repaired without stopping the others | `tests/test_move.py`, `tests/test_silent.py` |
| Can a stranger join? | One command on Linux or a Mac, or the [app on the App Store](https://apps.apple.com/app/blin-miner/id6849986822): no wallet, no account, no port to open | [Join](#join-the-test-network) |
| Who would pay? | Work that reads a lot: documents to sort or extract. At the lowest price of the market, a workstation would earn **4 times its electricity** with DeepSeek V4 Pro (simulated) | [PROPOSAL](docs/PROPOSAL.md) §5 |

**A giant has answered:** DeepSeek V4 Flash, 291 billion parameters, with its real weights, cut across [14 computers of 16 GB](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52662654143) that share nothing but the internet. None of them could hold a fifth of it.
**What comes next:** the same on graphics cards, and on the testnet, which serves a small model (Qwen3.5-0.8B). Its machines and validators are all ours so far.

## The goal

| Open model      | Parameters    | Size     | Machines that hold it together                |
| --------------- | ------------- | -------- | --------------------------------------------- |
| Kimi K3.1 Pro   | 2.78 trillion | 1,560 GB | 4 workstations of 512 GB, or 19 GPUs of 96 GB |
| DeepSeek V4 Pro | 1.6 trillion  | 865 GB   | 2 workstations of 512 GB, or 11 GPUs of 96 GB |
| GLM 5.3         | 753 billion   | 803 GB   | 2 workstations of 512 GB, or 10 GPUs of 96 GB |

With 10,000 machines, the network would keep 1,025 copies of Kimi K3.1 Pro awake, answer 22,500 people at once and write 1.7 billion
tokens a day. This is a simulation with more modest machines, its assumptions and its limits: [docs/GIANTS.md](docs/GIANTS.md).

## How it works

DeepSeek V4 Pro has 61 layers and weighs 865 GB. This is how BLIN's planner shares it between two
workstations of 512 GB and a graphics card of 96 GB:

![A question crosses layers 1 to 29 on a workstation, 30 to 58 on another and 59 to 61 on a graphics card, with 30 KB per word between them. The validator computes one layer again, drawn after the work, and writes the weights to Bittensor](docs/perf/line.svg)

1. **Measured.** The validator times each new machine on real layers. What a machine says of its own speed can only make it look slower.
2. **Placed.** The planner gives it as many layers as it can hold and compute in the time that its neighbours take.
3. **At work.** Each word crosses the line, and helps to compute the next one. While one machine works on your word, the others work on the words of other people.
4. **Checked.** After an answer, the validator draws one of the machine's layers and computes it again. The machine cannot know which one. If the
   numbers differ, it is banned and loses what it had not been paid yet.
5. **Paid.** `layers held × words written`, once a check has passed. The machine that ends the model also gets the price of that end.
   Every 30 seconds or more, the validator turns this work into weights on chain, and Bittensor pays by them.

**Honest work pays best.** We played each way of cheating for a day on the validator's own code. Lighter weights everywhere, or one answer
made up in ten: about nothing. The best cheat we know still earns less than honest work, 57 % of it when users ask half of the questions.
The table, and each attack that we know with its defence: [docs/INCENTIVE.md](docs/INCENTIVE.md).

**Being there pays nothing.** What a machine brings is what it gets:

| | Paid |
|---|---|
| Connected, waiting, or on probation (3 audits in a row) | nothing |
| Says that it is fast, or has more memory than it has | nothing: the validator's clock decides |
| Words computed and then thrown away (wrong guesses) | nothing |
| Words computed, not checked yet | waits for the audit |
| Work whose numbers are not quite right | nothing, and a ban the second time |
| **Layers × words kept in an answer, once an audit has passed** | **yes, in proportion** |

### As many validators as Bittensor allows

```mermaid
flowchart LR
    U[Users, API] --> V1
    V1[First validator<br/>places the machines, routes the words] <--> L[Machines<br/>each holds layers]
    V1 -- list and records of its audits --> V2[Validator 2]
    V1 -- list and records --> V3[Validator 3]
    V1 -- list and records --> VN[Validator 64]
    V1 -- its weights --> C[(Bittensor: Yuma consensus)]
    V2 -- its own weights --> C
    V3 -- its own weights --> C
    VN -- its own weights --> C
```

One validator runs the traffic; **all of them judge it**. Each other validator draws the audits it wants, which the first cannot guess, computes them again itself, and writes its own weights.
It takes one processor core and a copy of the model, no graphics card. Work it finds wrong gets nothing from it, and work refused for nothing is paid.

We made the first validator lie, on the real rules (`tests/test_validators.py`): it pays a friend ten times for made-up work, and refuses to pay an honest machine.

| Stake of the liar | Its friend receives | Its victim receives, of its fair share |
|---:|---:|---:|
| 60 % | 27.5 % of the pay | nothing |
| **40 %** | **nothing** | more than half |
| **10 %** | **nothing** | three quarters or more |

The same with 2, 5, 16 and 64 validators, for 20 machines. On the testnet the first validator, ours, still holds most of the stake. And if the first validator stops, its machines look on chain and go to the next one that has published an address.
A validator runs several relays, one for each region or model ([ARCHITECTURE](docs/ARCHITECTURE.md) §10). Its limits are written too: [INCENTIVE](docs/INCENTIVE.md) §7.

## Where it stands

**The method runs, and a first giant has answered.** On Bittensor's testnet, BLIN is **subnet 733**. It serves a small model
(Qwen3.5-0.8B) on the few machines we own, which is enough to prove each part of the method:

- machines join with their key, are measured, and receive the layers they can hold and compute in time;
- several answers cross a line at once, and an answer goes on when a machine disappears;
- the machines of a line hand their work straight to each other, encrypted, and a line is made of neighbours;
- the validator replays a part of the work, pays only what it has checked, bans cheaters, and writes the weights on chain;
- each of the 43 attacks we know how to stop has an automatic test ([INCENTIVE.md](docs/INCENTIVE.md) §5);
- programs use it through an API compatible with OpenAI's;
- other validators check the first one, and write their own weights (`python -m blin.second`).

**The engine is ready for the giants.** It cuts 150 of the 157 kinds of models that llama.cpp can build, Kimi K3.1, DeepSeek V4 and
V4.1, and GLM 5.3 among them, and the pieces give the same bits as the whole. That is checked on tiny copies with their exact structure and
random weights, and its speed on layers of DeepSeek V4 Flash at their true size ([MEASURES.md](docs/MEASURES.md) §12). A model is
served by its name on Hugging Face, and each machine downloads the layers it holds, nothing else. On 30 December
DeepSeek V4 Flash, 97 GB of real weights, answered from [14 of GitHub's computers](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52662654143), without a graphics card and off the chain ([MEASURES.md](docs/MEASURES.md) §19).
The next step is graphics cards far from one another, then the testnet.

**We are not alone.** [Lampas](https://github.com/PluralisResearch/lampas) and [Shard](https://github.com/leyten/shard) have shown giants
answering from cards in several countries, faster than we do for one person. What BLIN adds is what strangers need: pay for each part of
the model, checks that do not trust anybody, and lines that serve dozens of people at once ([PROPOSAL.md](docs/PROPOSAL.md) §3).

## Every wait counts

![What each optimization brings, from the start to the last one](docs/perf/curve.jpg)

Between two machines, the internet takes longer than the computing. Nine optimizations hide it: on a simulated line with the small model, a user
gets 2.8 times more words per second, the whole network makes 2.6 times more, and the first word of a long question comes 4.7
times sooner. Speculation with the model's own MTP head, prompt lookup, int8 hidden states, chunked prefill, continuous batching, a
conversation cache and the planner each have their measured gain, and what did not work is written too:
[docs/PERFORMANCE.md](docs/PERFORMANCE.md).

## Made for a very large network

![A simulation of a hundred thousand large machines on the Earth](docs/perf/world.jpg)

Nothing in BLIN grows with the size of the network: it is cut into regions of 500 machines at most, each with its relay, and lines are
made of neighbours. We ran the validator's own code on a virtual clock, with large machines that take the time we measured on layers at their
true size. A hundred thousand of them, in 281 regions, would keep 20,190 copies of DeepSeek V4 Pro awake for
403,000 people at once: 76.7 billion tokens a day. This is a simulation, the testnet has one relay.
A validator can already run several, one for each model it serves: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) §10.

## The documents

|                                           |                                                                                                                      |
| ----------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| [PROPOSAL.md](docs/PROPOSAL.md)           | the project in short: solution, architecture, what we build on, Bittensor, roadmap                                   |
| [MODELS.md](docs/MODELS.md)               | the open models that BLIN can serve, counted on Hugging Face                                                         |
| [SIMULATION.md](docs/SIMULATION.md)       | how fast a line of your choice would answer: the formula, compared with real measures                                |
| [GIANTS.md](docs/GIANTS.md)               | the largest open models: machines needed, what a network gives, the formula                                          |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md)   | how it works, and why                                                                                                |
| [INCENTIVE.md](docs/INCENTIVE.md)         | what is paid, every attack we know, and its defence                                                                  |
| [PERFORMANCE.md](docs/PERFORMANCE.md)     | what each optimization brings, measured one by one                                                                   |
| [OPTIMIZATIONS.md](docs/OPTIMIZATIONS.md) | the whole catalogue: done, rejected, later, with the equations                                                       |
| [MEASURES.md](docs/MEASURES.md)           | engines, devices, precision, audits: every other measure                                                             |
| [IDEAS.md](docs/IDEAS.md)                 | five ideas we studied (choices in one pass, credits for miners, secrecy, training, Android), and the verdict on each |
| [SPLITTING.md](docs/SPLITTING.md)         | the ways to split a giant between machines, compared                                                                 |
| [ROADMAP.md](docs/ROADMAP.md)             | the plan and the decisions (in French)                                                                               |

## Join the test network

Lend a machine to BLIN's test subnet (733). No wallet, no password, no account: each client makes
its own key and the validator registers it on the subnet. **Test version: the points have no value.**

- **Linux or macOS, in a terminal**:

  ```bash
  curl -fsSL https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/scripts/install.sh | sh
  blin              # a live view: what your computer runs, its audits, the whole line of devices
  blin --plain      # plain log lines, for a server
  ```

  It needs git, cmake and a C++ compiler. `blin --memory 2048` lends more memory (default 1024 MiB). `blin` updates itself.

- **With a screen**: the [BLIN app for iPhone](https://apps.apple.com/fr/app/blin-miner/id6849986822), native on Mac (scheme `BLINMac`) too. Sources are in [ios/](ios/). Join, then watch your machine take its layers and answer.

## Try it: a scale model of the network, on one computer

Six simulated machines share a small model that none of them can hold alone, as large machines share a giant.

Needs [Docker](https://www.docker.com/) with about 8 GB of memory, on Linux, macOS or Windows.

```bash
scripts/demo.sh up        # local chain + validator + 6 simulated machines (first run: ~10 min)
```

Open http://localhost:8765. Devices are measured, then join their lines within a minute or two.
**Live** shows the network at work: the lines, the words crossing the devices, the checks and the pay;
"Follow one word" slows one down. **Lab** is yours: ask your own question on the line of your choice,
compare with the whole model, add, change or unplug devices, and compose your own lines.

```bash
scripts/demo.sh cheat           # a device that works honestly for 90 s, then cheats: watch it get caught
scripts/demo.sh unplug workstation   # cut a machine off mid-answer; the answer goes on. `plug workstation` brings it back
scripts/demo.sh logs validator
scripts/demo.sh down
```

Each simulated device is a container with its own CPU share, memory and network delay
([docker/compose.yml](docker/compose.yml)): a workstation, a GPU server, a server without a GPU, a mini PC, an old PC
and an old server, ten times slower than the first. Every device finds the validator on chain, as a real one would. On a fanless laptop,
`BLIN_SIM_SCALE=4 scripts/demo.sh up` makes every device 4 times slower, which keeps it cool longer.
On a Mac, `demo.sh` also lends the Mac's GPU to the simulated devices, which Docker cannot do
(`BLIN_ENGINE=off scripts/demo.sh up` to do without).

**Your own programs** can use the network too: it speaks the language of OpenAI's API, so most software that lets you
choose an address works as it is.

```bash
curl http://localhost:8765/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"model": "qwen3.5-0.8b", "messages": [{"role": "user", "content": "Why is the sky blue?"}]}'
```

```python
from openai import OpenAI

network = OpenAI(base_url="http://localhost:8765/v1", api_key="none")
question = [{"role": "user", "content": "Why is the sky blue?"}]
for part in network.chat.completions.create(model="qwen3.5-0.8b", messages=question, stream=True):
    print(part.choices[0].delta.content or "", end="", flush=True)
```

Conversations, streaming, `temperature`, `top_p`, `seed`, `stop` and `max_tokens` work as usual; a request holds 1,024
tokens, question and answer together. Tools, images and several answers at once are refused with a clear message.

**To choose instead of writing**, ask for a decision: the model reads the text once and says how likely each choice is
(`choice`, `score`, or `noul` for yes or no). Nothing is written, so it takes one trip through the line instead of one per
word. The format is the one that llama.cpp and vLLM also speak.

```bash
curl http://localhost:8765/v1/systemone -H "Content-Type: application/json" -d '{
  "state": "I was charged twice for my order.",
  "questions": {"team": {"type": "choice", "instructions": "Which team should handle this message?",
                         "criteria": {"billing": null, "shipping": null, "technical": null}}}}'
```

**A miner may use the model it serves**: for every token it computed, once checked, it may ask for half a token.
`blin --key` prints the address and a key for the program of your choice ([INCENTIVE.md](docs/INCENTIVE.md) §1).

The switches of the Lab stop the validator's automatic questions, or the whole network: every device then
frees its memory without closing its container. A network without work does the same after a minute. The
Lab works through a container that controls Docker ([blin/lab.py](blin/lab.py)), so the dashboard only
listens on this machine.

## Real machines

```bash
uv sync                                  # Python 3.12, Bittensor SDK v11
./scripts/build_engine.sh                # llama.cpp pinned + our layer-range patch -> blin-shard
N_MINERS=3 ./scripts/localnet_setup.sh   # local chain in Docker, subnet, validator, 3 miner hotkeys
uv run python -m blin.validator          # dashboard on http://localhost:8765
uv run python -m blin.miner --hotkey m1                                   # on every graphics card of the machine
uv run python -m blin.miner --hotkey m2 --cpu --mem-mib 800 --label second-machine
```

A miner gives BLIN half of the machine's memory by default, or the memory of its graphics card if it has its own (`--mem-mib` to choose). On a
server with several cards, each one is a machine of its own under the same hotkey. NVIDIA cards need the CUDA toolkit, AMD ones ROCm: the build finds
them. It has run on an NVIDIA T4 ([MEASURES](docs/MEASURES.md) §20), not on an AMD card yet: [this notebook](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/new_card.ipynb) does it again, on a card that Google lends for free. A miner opens the
connection itself, so it needs no open port. To run a miner on another machine, copy its hotkey from
`.localnet/wallets/miner/hotkeys/` and point it at the chain: `BLIN_NETWORK=ws://HOST:9944`.

**Check a validator with yours.** A second validator needs its own key, registered with a validator permit, and no other machine. It finds the first
one on chain, downloads its own copy of the model, and compares verdicts ([INCENTIVE.md](docs/INCENTIVE.md) §4):

```bash
BLIN_NETWORK=test BLIN_NETUID=733 BT_WALLET_PATH=~/.bittensor/wallets uv run python -m blin.second --wallet NAME --hotkey NAME
```

## Running the public testnet, and the app

BLIN is subnet **733** on Bittensor's public testnet. Its tokens are worthless, on purpose: this is a test.

```bash
brew install cloudflared                  # the validator's public address, from behind a home router
uv run python -m blin.devices             # once: a wallet for your devices, registered on the subnet
scripts/testnet.sh up                     # validator and its public address on chain, while this Mac stays open
scripts/testnet.sh local                  # three clients on this computer, when no other machine is there
PI=user@host scripts/testnet.sh pi        # a small Linux machine joins over SSH, from any network
```

The [BLIN app for iPhone](https://apps.apple.com/fr/app/blin-miner/id6849986822) ([source](ios/)) turns a device into a miner of the same subnet: it finds the validator on chain,
downloads only the layers it is given, computes them on its own GPU, and shows the network live. It holds
no wallet and no money: the points it earns are for the test. To build it, with Xcode and
[XcodeGen](https://github.com/yonaskolb/XcodeGen):

```bash
scripts/build_engine_ios.sh && (cd ios && xcodegen generate) && open ios/BLIN.xcodeproj
```

## Tests

They run on GitHub's computers [at every push](https://github.com/AlexLeDevDu22/BLIN/actions/workflows/tests.yml), except the heaviest ones and those that need Docker.

```bash
uv run python tests/test_reference.py   # the split model computes exactly what the whole model computes
uv run python tests/test_architectures.py   # every open model, cut everywhere (after scripts/tiny_models.sh)
uv run python tests/test_links.py       # machines that hand their work straight to each other, and those that lie about it
uv run python tests/test_audit.py       # honest shards pass the audit, every kind of cheat is caught
uv run python tests/test_one_layer.py   # an audit looks at one layer of a machine, and lighter weights do not pass
uv run python tests/test_attacks.py     # one test for each attack of INCENTIVE.md that the others do not cover
uv run python tests/test_validators.py  # 2 to 64 validators, a first one that lies, and one that stops
uv run python tests/test_copiers.py     # a validator that copies the others earns less than half of one that works
uv run python tests/test_second.py      # a second validator finds the same verdicts, and sees a first one that favours or harms somebody
uv run python tests/test_draw.py        # who is audited, on what, and when
uv run python tests/test_api.py         # the format of OpenAI's API, the limits of each client, clients that leave
uv run python tests/test_planner.py     # balanced lines, plan and pay of the demo devices, sybil checks
uv run python tests/test_pipeline.py    # several requests in one line give bit-identical results
uv run python tests/test_move.py        # an answer goes on elsewhere when its line changes or breaks
uv run python tests/test_weights.py     # a model unknown to the network, by its name: each machine downloads only its layers
uv run python tests/test_drafts.py      # guesses only where they bring more than they cost
uv run python tests/test_join.py        # phones that join, refusals, who may command a validator
uv run python tests/test_subnet.py      # end to end, on the running Docker demo: correct answers,
                                        # unplugged device, cheater losing its weight on chain
```

## Hackathon disclosure

All the code in this repository was written during the hackathon, from December 13, 2026. Third-party
code: [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT), pinned and patched by
`engines/llamacpp/blin-layer-range.patch` (Mistral 5 is its own later commit, in `engines/llamacpp/mistral-5.patch`), the Bittensor SDK, and the Qwen3.5 models (Apache-2.0).

## Notes

- Local wallets live in `.localnet/wallets`, have no password, and only hold fake localnet TAO. Never
  reuse them on testnet or mainnet.
- The local chain is a single node with 0.25 s blocks. On it, miners register by proof of work: paid
  registrations go through Bittensor's MEV shield, whose encrypted transactions expire before such fast
  blocks are finalized. On testnet, registration is paid as usual.
- Reset the host localnet: `docker rm -f blin_localnet && rm -rf .localnet`.
