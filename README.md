# BLIN — Bittensor Lightweight Intelligence Network

A Bittensor subnet that runs open-source LLMs split layer-by-layer across many small devices (Raspberry Pi, old laptops, Apple Silicon), adapting to bigger machines too. Built for the 2026 Bittensor Global Hackathon (Track 1: Build a Subnet).

Status: **stage 1 done**. A model cut into shards runs across devices and engines, bit-identical to the
whole model; a Mac and a Raspberry Pi 5 on two different networks generate together at 20 tokens/s.
How it works and what is new: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Numbers:
[docs/MEASURES.md](docs/MEASURES.md). Plan: [docs/ROADMAP.md](docs/ROADMAP.md).

## Split inference

```bash
uv sync --extra mlx                         # MLX only on Apple Silicon: plain `uv sync` elsewhere
./scripts/build_engine.sh                   # llama.cpp pinned + BLIN layer-range patch -> blin-shard
uv run python tests/test_reference.py       # the split model computes exactly what the whole model computes

uv run python -m blin.router &              # a router (the future validator) on port 8765
uv run python -m blin.worker --engine mlx   --layers 0:12 &   # workers dial the router: no port to open
uv run python -m blin.worker --engine llama --layers 12:24 &
curl -s localhost:8765/v1/generate -H 'content-type: application/json' -d '{"prompt": "Why is the sky blue?"}'
```

A worker on another machine joins with `--router ws://ROUTER_HOST:8765/ws` (start the router with
`--host 0.0.0.0`, or reach it through an SSH tunnel). The router picks the fastest chain of workers
that covers every layer.

## Local subnet (stage 0)

## Requirements
- macOS or Linux, [Docker](https://www.docker.com/), [uv](https://docs.astral.sh/uv/)
- Bittensor SDK v11 (installed by `uv sync`; Python 3.12)

```bash
uv sync
./scripts/localnet_setup.sh            # local chain in Docker + subnet + 1 validator + 2 miners
uv run python -m blin.miner --hotkey m1 --port 8101 &
uv run python -m blin.miner --hotkey m2 --port 8102 &
uv run python -m blin.validator        # challenges miners, scores them, sets weights
uv run btcli query weights --netuid "$(cat .localnet/netuid)" --mechid 0 --network local
```

More miners: `N_MINERS=4 ./scripts/localnet_setup.sh`, then start `m3`, `m4` on other ports.
Reset everything: `docker rm -f blin_localnet && rm -rf .localnet`.

Local wallets live in `.localnet/wallets`, have no password, and only hold fake localnet TAO. Never reuse them on testnet or mainnet.

## Notes
- The chain rejects `127.0.0.1` as an axon IP, so miners publish the machine's LAN IP (override with `--ip`).
- On localnet, registrations go through Bittensor's MEV shield, which sometimes expires a transaction: the setup script retries.
