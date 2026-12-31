# Every command

What each part needs, and how to start it. To join the test network with one command: [README](../README.md#join-the-test-network).

## The whole network on one computer

Six simulated machines share a model that none of them can hold alone, with a local chain. It needs [Docker](https://www.docker.com/) with about 8 GB of memory, on Linux, macOS or Windows.

```bash
scripts/demo.sh up                   # first run: ~10 min, then open http://localhost:8765
scripts/demo.sh cheat                # a machine that works honestly for 90 s, then cheats: watch it get caught
scripts/demo.sh unplug workstation   # cut a machine off mid-answer; the answer goes on. `plug workstation` brings it back
scripts/demo.sh down
```

**Live** shows the lines, the words crossing the machines, the checks and the pay. **Lab** is yours: ask a question on the line of your choice, compare with the whole model, add, change or unplug machines.

## Real machines, on a chain of your own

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

## The client

`blin` alone shows a live view of what the computer runs. `blin --memory 2048` lends more memory (default 1024 MiB), `blin --plain` writes plain lines, for a server.
A miner may use the model that it serves: `blin --key` prints the address and a key for the program of your choice, and two tokens computed and checked give one to spend.

## The API

It speaks the language of OpenAI's API, at `https://blin.garinio.com/v1` on the testnet, or `http://localhost:8765/v1` for a network of your own. **To choose instead of writing**, `POST /v1/systemone` asks for a decision: the model reads the text once and says how likely each choice is, in one trip through the line.
Receipts, prices, limits: [the documentation](https://blin.garinio.com/docs/).

## Tests

They run on GitHub's computers [at every push](https://github.com/AlexLeDevDu22/BLIN/actions/workflows/tests.yml), x86 and Arm. Each file of [tests/](../tests/) says in its first line what it shows. To start with:

```bash
uv run python tests/test_council.py     # the validators decide together: liars, silences, false orders, models that wake up
uv run python tests/test_together.py    # four validators and real machines, the largest validator killed in the middle of an answer
uv run python tests/test_attacks.py     # the attacks of INCENTIVE.md
uv run python tests/test_service.py     # receipts, and payments in gamma
uv run python tests/test_audit.py       # honest shards pass the audit, every kind of cheat is caught
uv run python tests/test_reference.py   # the split model computes exactly what the whole model computes
uv run python tests/test_subnet.py      # end to end, on the running Docker demo
```

## Notes

- Local wallets live in `.localnet/wallets`, have no password, and only hold fake localnet TAO. Never reuse them on testnet or mainnet.
- The local chain is a single node with 0.25 s blocks, where miners register by proof of work. Reset it: `docker rm -f blin_localnet && rm -rf .localnet`.
