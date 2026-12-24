#!/usr/bin/env bash
# Build blin-shard: llama.cpp at a pinned commit + the BLIN layer-range patch + our helper.
# macOS builds with Metal, Linux/ARM with native CPU kernels. Output: engines/llamacpp/build/blin-shard
#   scripts/build_engine.sh source   only downloads llama.cpp
set -euo pipefail
cd "$(dirname "$0")/.."

LLAMA_COMMIT=2b4e7f64687f56f8e25d5f89fd2be50ba7f32c5a
SRC=vendor/llama.cpp
PATCH=engines/llamacpp/blin-layer-range.patch

if [ ! -d "$SRC/.git" ]; then
  git init -q "$SRC"
  git -C "$SRC" remote add origin https://github.com/ggml-org/llama.cpp
fi
if [ "$(git -C "$SRC" rev-parse HEAD 2>/dev/null)" != "$LLAMA_COMMIT" ]; then
  for try in 1 2 3; do git -C "$SRC" fetch -q --depth 1 origin "$LLAMA_COMMIT" && break; [ $try -lt 3 ] || exit 1; sleep 5; done
  git -C "$SRC" checkout -q --force "$LLAMA_COMMIT"
fi
if [ "${1:-}" = source ]; then exit; fi
if git -C "$SRC" diff | cmp -s - "$PATCH"; then
  echo "patch already applied"
else  # none, or the one of an older version of BLIN
  git -C "$SRC" checkout -q --force "$LLAMA_COMMIT"
  git -C "$SRC" apply "$PWD/$PATCH"
fi

GEN=""; if command -v ninja >/dev/null; then GEN="-G Ninja"; fi
# shellcheck disable=SC2086  # GEN is empty or two words
cmake -S engines/llamacpp -B engines/llamacpp/build $GEN -DCMAKE_BUILD_TYPE=Release
cmake --build engines/llamacpp/build --target blin-shard -j "$(getconf _NPROCESSORS_ONLN)"
ls -la engines/llamacpp/build/blin-shard
