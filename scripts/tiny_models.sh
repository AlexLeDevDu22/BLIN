#!/usr/bin/env bash
# Models to test the engine with, made here: nothing is downloaded. They come from llama.cpp's own test of its architectures,
# built from its source without anything of ours in the engine: tiny-models.patch asks it for more layers, and for the giants.
#
#   scripts/tiny_models.sh            one or two tiny models with random weights for every architecture llama.cpp can compute:
#                                     156 files, 4 GB, in .localnet/tiny. tests/test_architectures.py cuts them all
#   scripts/tiny_models.sh --giants   the largest open models at their true size, without their weights: files of up to 1.6 TB
#                                     that take a few MB of the disk, in .localnet/giants. scripts/giants.py reads them
set -euo pipefail
cd "$(dirname "$0")/.."

SRC=.localnet/tiny-src
[ -d vendor/llama.cpp/.git ] || bash scripts/build_engine.sh
[ -d "$SRC" ] || git -C vendor/llama.cpp worktree add -q --detach "$PWD/$SRC" HEAD
git -C "$SRC" reset -q --hard
git -C "$SRC" apply --index "$PWD/engines/llamacpp/mistral-5.patch"
git -C "$SRC" apply "$PWD/engines/llamacpp/tiny-models.patch"

cmake -S "$SRC" -B "$SRC/build" -DCMAKE_BUILD_TYPE=Release -DLLAMA_BUILD_TESTS=ON -DLLAMA_BUILD_TOOLS=OFF \
      -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF >/dev/null
cmake --build "$SRC/build" --target test-llama-archs -j "$(getconf _NPROCESSORS_ONLN)" >/dev/null
if [ "${1:-}" = --giants ]; then
    mkdir -p .localnet/giants
    "$SRC/build/bin/test-llama-archs" --giants .localnet/giants 2>/dev/null
else
    mkdir -p .localnet/tiny
    "$SRC/build/bin/test-llama-archs" -s 1 -o .localnet/tiny
fi
