# BLIN — Bittensor Lightweight Intelligence Network

A Bittensor subnet that runs open-source LLMs split layer by layer across the devices people already
own: old laptops, Raspberry Pis, phones, and bigger machines too. Each device holds the layers its
memory allows. The validator measures every device, cuts the model into **lines** of devices, routes
requests through them, replays a sample of each miner's work to catch cheaters, and pays verified work
on chain. Built for the 2026 Bittensor Global Hackathon (Track 1: Build a Subnet).

Status: **stage 2**. The subnet runs end to end on a local chain: hotkey-authenticated miners,
measured planning, audits by replay, weights on chain, a live dashboard and a Docker simulation of six
devices. Next: testnet. How it works: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Incentive
mechanism and attacks: [docs/INCENTIVE.md](docs/INCENTIVE.md). Numbers: [docs/MEASURES.md](docs/MEASURES.md).
Plan: [docs/ROADMAP.md](docs/ROADMAP.md).

## Try it: the whole subnet on one machine

Needs [Docker](https://www.docker.com/) with about 8 GB of memory, on Linux, macOS or Windows.

```bash
scripts/demo.sh up        # local chain + validator + 6 simulated devices (first run: ~10 min)
```

Open http://localhost:8765. Devices are measured, then join their lines within a minute or two. Ask
the network a question, ride the line of your choice, and compare with the whole model.

```bash
scripts/demo.sh cheat           # a device that works honestly for 90 s, then cheats: watch it get caught
scripts/demo.sh unplug phone    # cut a device off mid-answer; the answer goes on. `plug phone` brings it back
scripts/demo.sh logs validator
scripts/demo.sh down
```

Each simulated device is a container with its own CPU share, memory and network delay
([docker/compose.yml](docker/compose.yml)): a gaming PC, a laptop, a Raspberry Pi, a phone, a tablet
and a Pi Zero. Every device finds the validator on chain, as a real one would.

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

## Tests

```bash
uv run python tests/test_reference.py   # the split model computes exactly what the whole model computes
uv run python tests/test_audit.py       # honest shards pass the audit, every kind of cheat is caught
uv run python tests/test_planner.py     # lines cover the model, shards fit their devices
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
