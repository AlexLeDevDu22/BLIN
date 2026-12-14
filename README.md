# BLIN — Bittensor Lightweight Intelligence Network

A Bittensor subnet that runs open-source LLMs split layer-by-layer across many small devices (Raspberry Pi, old laptops, Apple Silicon), adapting to bigger machines too. Built for the 2026 Bittensor Global Hackathon (Track 1: Build a Subnet).

Status: **stage 0**, a minimal subnet (signed validator → miner challenges, scoring, weights on chain) on a local chain. See [docs/ROADMAP.md](docs/ROADMAP.md).

## Requirements
- macOS or Linux, [Docker](https://www.docker.com/), [uv](https://docs.astral.sh/uv/)
- Bittensor SDK v11 (installed by `uv sync`; Python 3.12)

## Run a local BLIN network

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
