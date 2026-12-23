#!/usr/bin/env bash
# One or two tiny models with random weights for every architecture llama.cpp can compute: 156 files, 4 GB, in .localnet/tiny.
# tests/test_architectures.py cuts them all. They come from llama.cpp's own test of its architectures, built here from its
# source without anything of ours in the engine: tiny-models.patch only asks it for more layers.
set -euo pipefail
cd "$(dirname "$0")/.."

SRC=.localnet/tiny-src OUT=${1:-.localnet/tiny}
[ -d vendor/llama.cpp/.git ] || bash scripts/build_engine.sh
[ -d "$SRC" ] || git -C vendor/llama.cpp worktree add -q --detach "$PWD/$SRC" HEAD
git -C "$SRC" checkout -q .
git -C "$SRC" apply "$PWD/engines/llamacpp/tiny-models.patch"

cmake -S "$SRC" -B "$SRC/build" -DCMAKE_BUILD_TYPE=Release -DLLAMA_BUILD_TESTS=ON -DLLAMA_BUILD_TOOLS=OFF \
      -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF >/dev/null
cmake --build "$SRC/build" --target test-llama-archs -j "$(getconf _NPROCESSORS_ONLN)" >/dev/null
mkdir -p "$OUT"
"$SRC/build/bin/test-llama-archs" -s 1 -o "$OUT"
