# BLIN — Bittensor Lightweight Intelligence Network

**The largest open AIs in the world, run by thousands of machines.**

The best open models no longer fit in one machine: Kimi K3.1 Pro has 2.78 trillion parameters and weighs 1,560 GB. BLIN is
a Bittensor subnet that cuts such a model by layers. Machines that run medium models alone today (GPU workstations, 512 GB
desktops, AI mini PCs) each hold a part of it, and a few of them answer together over the internet. Any machine can join, large
or small: it earns for the layers it computes, once the work has been checked.

This project is part of the [2026 Bittensor Global Hackathon](https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon), **Track 1**.

[![The largest AIs on Earth, run by thousands of machines](site/public/share.jpg)](https://blin.garinio.com)

**[blin.garinio.com](https://blin.garinio.com)**: the idea in one minute, in 3D. Wake a giant yourself.

## What is proven today

| Question | Answer | Check it |
|---|---|---|
| Does it run on Bittensor? | Subnet **733** on the public testnet. **69 hours** in a row on a rented server without one minute down: 32,999 answers, **204 writes of the weights** on chain | [live](https://blin.garinio.com/network), [MEASURES](docs/MEASURES.md) §16 |
| Is the work really checked? | **24,158 audits** in these 69 hours, no honest machine accused. Skipped layers, invented words, and weights of 4 or 6 bits instead of 8 are caught | [INCENTIVE](docs/INCENTIVE.md) §4 |
| Can it be cheated? | 44 attacks written down, **43 with an automatic test**, one accepted limit. Honest work pays more than each of the ways to cheat we played | `tests/test_attacks.py`, `scripts/strategies.py` |
| Who checks the validator? | **A second validator** draws the audits of the first one, computes them again on its own copy of the model, and writes its own weights. Live on the testnet since 29 December, on another computer, chip and network: **278 checks, 278 times the same verdict**, 6 writes on chain. It also refused 24 made-up works of 24 | [live](https://blin.garinio.com/network), [MEASURES](docs/MEASURES.md) §17, `tests/test_second.py` |
| Which models? | **254 of the 300** most downloaded open models that write text have an architecture that BLIN cuts, the largest ones included | [MODELS](docs/MODELS.md) |
| Is the answer the same? | To the last bit, for 149 models cut everywhere they can be | `tests/test_architectures.py` |
| What if a machine leaves? | The answer goes on elsewhere from its last word; the line is repaired without stopping the others | `tests/test_move.py`, `tests/test_silent.py` |
| Can a stranger join? | One command on Linux or a Mac, or the [app on the App Store](https://apps.apple.com/app/blin-miner/id6849986822): no wallet, no account, no port to open | [Join](#join-the-test-network) |
| Who would pay? | Work that reads a lot: documents to sort or extract. At the lowest price of the market, a workstation would earn **4 times its electricity** with DeepSeek V4 Pro (simulated) | [PROPOSAL](docs/PROPOSAL.md) §5 |

**Not proven yet:** a giant with its real weights. The testnet serves a small model (Qwen3.5-0.8B), and its machines and validators are all ours.

## The goal

| Open model      | Parameters    | Size     | Machines that hold it together                |
| --------------- | ------------- | -------- | --------------------------------------------- |
| Kimi K3.1 Pro   | 2.78 trillion | 1,560 GB | 4 workstations of 512 GB, or 19 GPUs of 96 GB |
| DeepSeek V4 Pro | 1.6 trillion  | 865 GB   | 2 workstations of 512 GB, or 11 GPUs of 96 GB |
| GLM 5.3         | 753 billion   | 803 GB   | 2 workstations of 512 GB, or 10 GPUs of 96 GB |

With 10,000 machines, the network would keep 1,025 copies of Kimi K3.1 Pro awake, answer 22,500 people at once and write 1.7 billion
tokens a day. This is a simulation, with its assumptions and its limits: [docs/GIANTS.md](docs/GIANTS.md).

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

## Where it stands

**The method runs; the giants come next.** On Bittensor's testnet, BLIN is **subnet 733**. It serves a small model
(Qwen3.5-0.8B) on the few machines we own, which is enough to prove each part of the method:

- machines join with their key, are measured, and receive the layers they can hold and compute in time;
- several answers cross a line at once, and an answer goes on when a machine disappears;
- the machines of a line hand their work straight to each other, encrypted, and a line is made of neighbours;
- the validator replays a part of the work, pays only what it has checked, bans cheaters, and writes the weights on chain;
- each of the 43 attacks we know how to stop has an automatic test ([INCENTIVE.md](docs/INCENTIVE.md) §5);
- programs use it through an API compatible with OpenAI's;
- another validator can check the first one, and write its own weights (`python -m blin.second`).

**The engine is ready for the giants.** It cuts 149 of the 156 kinds of models that llama.cpp can build, Kimi K3.1, DeepSeek V4 and
V4.1, and GLM 5.3 among them, and the pieces give the same bits as the whole. That is checked on tiny copies with their exact structure and
random weights, and its speed on layers of DeepSeek V4 Flash at their true size ([MEASURES.md](docs/MEASURES.md) §12). A model is
served by its name on Hugging Face, and each machine downloads the layers it holds, nothing else. The next step is
to run one with its real weights, on graphics cards far from one another.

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
On a Mac, `demo.sh` also lends the Mac's GPU to the simulated devices, which Docker cannot do: about 50
tokens per second on a MacBook Air instead of 21 (`BLIN_ENGINE=off scripts/demo.sh up` to do without).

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
them, but we have not run it on such a card yet. A miner opens the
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

```bash
uv run python tests/test_reference.py   # the split model computes exactly what the whole model computes
uv run python tests/test_architectures.py   # every open model, cut everywhere (after scripts/tiny_models.sh)
uv run python tests/test_links.py       # machines that hand their work straight to each other, and those that lie about it
uv run python tests/test_audit.py       # honest shards pass the audit, every kind of cheat is caught
uv run python tests/test_one_layer.py   # an audit looks at one layer of a machine, and lighter weights do not pass
uv run python tests/test_attacks.py     # one test for each attack of INCENTIVE.md that the others do not cover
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
`engines/llamacpp/blin-layer-range.patch`, the Bittensor SDK, and the Qwen3.5 models (Apache-2.0).

## Notes

- Local wallets live in `.localnet/wallets`, have no password, and only hold fake localnet TAO. Never
  reuse them on testnet or mainnet.
- The local chain is a single node with 0.25 s blocks. On it, miners register by proof of work: paid
  registrations go through Bittensor's MEV shield, whose encrypted transactions expire before such fast
  blocks are finalized. On testnet, registration is paid as usual.
- Reset the host localnet: `docker rm -f blin_localnet && rm -rf .localnet`.
