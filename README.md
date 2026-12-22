# BLIN — Bittensor Lightweight Intelligence Network

A Bittensor subnet that runs open-source LLMs split layer by layer across the devices people already
own: old laptops, Raspberry Pis, phones, and bigger machines too. Each device holds the layers its
memory allows. The validator measures every device, cuts the model into **lines** of devices, routes
requests through them, replays a sample of each miner's work to catch cheaters, and pays verified work
on chain. Built for the 2026 Bittensor Global Hackathon (Track 1: Build a Subnet).

**[blin.garinio.com](https://blin.garinio.com)**: the project in one page, the film, and a simulator of six networks.

**Where it stands.** The subnet runs end to end: hotkey-authenticated miners, measured planning, balanced
lines whose devices work on several requests at once, audits by replay, pay released only after a check,
weights on chain, an API compatible with OpenAI's, a live dashboard, and a Docker simulation of six devices. Each of the
27 attacks we know how to stop has an automatic test ([INCENTIVE.md](docs/INCENTIVE.md) §5). No device of the six can hold the
model alone; the planner gives every one of them its share of work, and pays the four small ones 41 % for 41 %
of the computing power. On Bittensor's testnet it is **subnet 733**, where a MacBook Air, a Raspberry Pi 5 and
an iPhone 15 have served the same model together; anyone can join with the test clients below.

## Fast, on slow devices

![What each optimization brings, from the start to the last one](docs/perf/curve.jpg)

Same six simulated devices, before and after: one user went from 9.5 to 27 tokens per second, the whole network from 56
to 147, the first word of a long question from 4.1 s to 0.9 s. Speculation with the model's own MTP head, prompt lookup,
int8 hidden states, chunked prefill, continuous batching, a conversation cache and the planner each have their measured
gain, and what did not work is written too: [docs/PERFORMANCE.md](docs/PERFORMANCE.md).

## Made for a very large network

![A simulation of a million devices on the Earth](docs/perf/world.jpg)

Nothing in BLIN grows with the size of the network: it is cut into regions of 500 devices at most, each with its relay.
The validator's own code runs one region of 488 simulated devices (2,946 users at once, 14,900 tokens per second, every
device checked about once a minute); the Earth is 2,097 of them. The regions are a simulation, the testnet has one relay:
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) §10.

## The documents

| | |
|---|---|
| [PROPOSAL.md](docs/PROPOSAL.md) | the project in short: solution, architecture, what we build on, Bittensor, roadmap |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | how it works, and why |
| [INCENTIVE.md](docs/INCENTIVE.md) | what is paid, every attack we know, and its defence |
| [PERFORMANCE.md](docs/PERFORMANCE.md) | what each optimization brings, measured one by one |
| [OPTIMIZATIONS.md](docs/OPTIMIZATIONS.md) | the whole catalogue: done, rejected, later, with the equations |
| [MEASURES.md](docs/MEASURES.md) | engines, devices, precision, audits: every other measure |
| [SPLITTING.md](docs/SPLITTING.md) | pipeline, tensor, experts and speculation compared |
| [ROADMAP.md](docs/ROADMAP.md) | the plan and the decisions (in French) |

## Join the test network

Lend a computer or a phone to BLIN's test subnet (733). No wallet, no password, no account: each client makes
its own key and the validator registers it on the subnet. **Test version: the points have no value.**

- **Linux (a PC, a Raspberry Pi) or macOS, in a terminal**:

  ```bash
  curl -fsSL https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/scripts/install.sh | sh
  blin              # a live view: what your computer runs, its audits, the whole line of devices
  blin --plain      # plain log lines, for a server or a Raspberry Pi over SSH
  ```

  It needs git, cmake and a C++ compiler. `blin --memory 2048` lends more memory (default 1024 MiB).
- **iPhone and Mac, the BLIN app**: the same client with a screen, in [ios/](ios/) (a native Mac app, scheme `BLINMac`). Join, then watch your device take its layers and answer.

## Try it: the whole subnet on one machine

Needs [Docker](https://www.docker.com/) with about 8 GB of memory, on Linux, macOS or Windows.

```bash
scripts/demo.sh up        # local chain + validator + 6 simulated devices (first run: ~10 min)
```

Open http://localhost:8765. Devices are measured, then join their lines within a minute or two.
**Live** shows the network at work: the lines, the words crossing the devices, the checks and the pay;
"Follow one word" slows one down. **Lab** is yours: ask your own question on the line of your choice,
compare with the whole model, add, change or unplug devices, and compose your own lines.

```bash
scripts/demo.sh cheat           # a device that works honestly for 90 s, then cheats: watch it get caught
scripts/demo.sh unplug phone    # cut a device off mid-answer; the answer goes on. `plug phone` brings it back
scripts/demo.sh logs validator
scripts/demo.sh down
```

Each simulated device is a container with its own CPU share, memory and network delay
([docker/compose.yml](docker/compose.yml)): a gaming PC, a laptop, a Raspberry Pi, a phone, a tablet
and a Pi Zero. Every device finds the validator on chain, as a real one would. On a fanless laptop,
`BLIN_SIM_SCALE=4 scripts/demo.sh up` makes every device 4 times slower, which keeps it cool longer;
`BLIN_SLOTS=1` runs version 0 (one request per line) to compare.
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

The switches of the Lab stop the validator's automatic questions, or the whole network: every device then
frees its memory without closing its container. A network without work does the same after a minute. The
Lab works through a container that controls Docker ([blin/lab.py](blin/lab.py)), so the dashboard only
listens on this machine.

## Real devices

```bash
uv sync                                  # Python 3.12, Bittensor SDK v11
./scripts/build_engine.sh                # llama.cpp pinned + our layer-range patch -> blin-shard
N_MINERS=3 ./scripts/localnet_setup.sh   # local chain in Docker, subnet, validator, 3 miner hotkeys
uv run python -m blin.validator          # dashboard on http://localhost:8765
uv run python -m blin.miner --hotkey m1                                   # Apple GPU if there is one
uv run python -m blin.miner --hotkey m2 --cpu --mem-mib 800 --label old-laptop
```

A miner gives BLIN half of the machine's memory by default (`--mem-mib` to choose). It opens the
connection itself, so it needs no open port. To run a miner on another machine, copy its hotkey from
`.localnet/wallets/miner/hotkeys/` and point it at the chain: `BLIN_NETWORK=ws://HOST:9944`.

## Running the public testnet, and the app

BLIN is subnet **733** on Bittensor's public testnet. Its tokens are worthless, on purpose: this is a test.

```bash
brew install cloudflared                  # the validator's public address, from behind a home router
uv run python -m blin.devices             # once: a wallet for your devices, registered on the subnet
scripts/testnet.sh up                     # validator and its public address on chain, while this Mac stays open
scripts/testnet.sh local                  # three clients on this Mac, when no other device is there
PI=user@host scripts/testnet.sh pi        # a Raspberry Pi joins with the test client, from any network
```

The app ([ios/](ios/), for iPhone and, as scheme `BLINMac`, for Mac) turns a device into a miner of the same subnet: it finds the validator on chain,
downloads only the layers it is given, computes them on its own GPU, and shows the network live. It holds
no wallet and no money: the points it earns are for the test. To build it, with Xcode and
[XcodeGen](https://github.com/yonaskolb/XcodeGen):

```bash
scripts/build_engine_ios.sh && (cd ios && xcodegen generate) && open ios/BLIN.xcodeproj
```

## Tests

```bash
uv run python tests/test_reference.py   # the split model computes exactly what the whole model computes
uv run python tests/test_audit.py       # honest shards pass the audit, every kind of cheat is caught
uv run python tests/test_attacks.py     # one test for each attack of INCENTIVE.md that the others do not cover
uv run python tests/test_draw.py        # who is audited, on what, and when
uv run python tests/test_api.py         # the format of OpenAI's API, the limits of each client, clients that leave
uv run python tests/test_planner.py     # balanced lines, plan and pay of the demo devices, sybil checks
uv run python tests/test_pipeline.py    # several requests in one line give bit-identical results
uv run python tests/test_move.py        # an answer goes on elsewhere when its line changes or breaks
uv run python tests/test_join.py        # phones that join, refusals, who may command a validator
uv run python tests/test_subnet.py      # end to end, on the running Docker demo: correct answers,
                                        # unplugged device, cheater losing its weight on chain
```

## The video

```bash
uv run python scripts/video/record.py   # films the dashboard of the running demo, scene by scene
uv run python scripts/video/region.py   # draws the simulated Earth and one of its regions, once
uv run python scripts/video/build.py    # edits it, with titles, transitions and a synthesised soundtrack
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
