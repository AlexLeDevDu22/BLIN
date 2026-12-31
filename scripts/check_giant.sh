#!/bin/sh
# Checks the answer of a giant on a computer that could never hold it. Nothing to build: for Linux, or a notebook in the browser (scripts/check_giant.ipynb).
#   curl -fsSL https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/scripts/check_giant.sh | sh
# It draws one of the 14 machines, downloads the layer that it needs (2.3 GB) and computes it again. "sh -s -- --machines 3" draws three of them.
# Everything goes in ./blin-check, which can be deleted afterwards.
set -eu
repo=https://github.com/AlexLeDevDu22/BLIN
[ "$(uname)" = Linux ] || { echo "On a Mac, build it: git clone $repo && cd BLIN && uv sync && scripts/build_engine.sh, then: uv run python scripts/receipt.py --file evidence/giant-2026-12-31" >&2; exit 1; }
mkdir -p blin-check && cd blin-check
# Python and the engine, which GitHub makes from this repository (.github/workflows/mission.yml), then the receipt and what reads it
[ -d python ] || curl -fsSL "$repo/releases/download/mission-kit/kit-linux-$(uname -m).tar.gz" | tar -xz
curl -fsSL "$repo/archive/refs/heads/main.tar.gz" | tar -xz
mkdir -p BLIN-main/engines/llamacpp/build && cp app/engines/llamacpp/build/blin-shard BLIN-main/engines/llamacpp/build/
BLIN_MODELS=$PWD/models python/bin/python3 BLIN-main/scripts/receipt.py --file BLIN-main/evidence/giant-2026-12-31 "$@"
