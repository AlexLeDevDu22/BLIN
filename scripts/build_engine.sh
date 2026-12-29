#!/usr/bin/env bash
# Build blin-shard: llama.cpp at a pinned commit + the BLIN layer-range patch + our helper.
# macOS builds with Metal, Linux with CUDA or ROCm if it has such a card, else with native CPU kernels. Output: engines/llamacpp/build/blin-shard
#   scripts/build_engine.sh source   only downloads llama.cpp
set -euo pipefail
cd "$(dirname "$0")/.."

LLAMA_COMMIT=2b4e7f64687f56f8e25d5f89fd2be50ba7f32c5a
SRC=vendor/llama.cpp
PATCH=engines/llamacpp/blin-layer-range.patch
# Mistral 5, from llama.cpp itself: its commit 80ca635e1 of 17 December 2026, without what converts files and reads images.
# It stays in the index, so that the difference with the files is our patch. Goes away with the next LLAMA_COMMIT
NEWER=engines/llamacpp/mistral-5.patch

if [ ! -d "$SRC/.git" ]; then
  git init -q "$SRC"
  git -C "$SRC" remote add origin https://github.com/ggml-org/llama.cpp
fi
if [ "$(git -C "$SRC" rev-parse HEAD 2>/dev/null)" != "$LLAMA_COMMIT" ]; then
  for try in 1 2 3; do git -C "$SRC" fetch -q --depth 1 origin "$LLAMA_COMMIT" && break; [ $try -lt 3 ] || exit 1; sleep 5; done
  git -C "$SRC" checkout -q --force "$LLAMA_COMMIT"
fi
if [ "${1:-}" = source ]; then exit; fi
if git -C "$SRC" diff | cmp -s - "$PATCH" && git -C "$SRC" diff --cached | cmp -s - "$NEWER"; then
  echo "patch already applied"
else  # none, or the one of an older version of BLIN
  git -C "$SRC" reset -q --hard "$LLAMA_COMMIT"
  git -C "$SRC" apply --index "$PWD/$NEWER"
  git -C "$SRC" apply "$PWD/$PATCH"
fi

GEN=""; if command -v ninja >/dev/null; then GEN="-G Ninja"; fi
# the graphics cards: NVIDIA's need its CUDA toolkit, AMD's need ROCm. BLIN_CPU=1 leaves them alone
GPU="-DGGML_CUDA=OFF -DGGML_HIP=OFF"
PATH="$PATH:/usr/local/cuda/bin:/opt/rocm/bin"
if [ -z "${BLIN_CPU:-}" ] && [ "$(uname)" = Linux ]; then
  if nvidia-smi -L >/dev/null 2>&1; then
    command -v nvcc >/dev/null || { echo "This machine has an NVIDIA card: BLIN needs the CUDA toolkit to use it (https://developer.nvidia.com/cuda-downloads)." \
      "Install it and run this again, or set BLIN_CPU=1 to compute on the processor." >&2; exit 1; }
    GPU="-DGGML_CUDA=ON"
  elif command -v hipconfig >/dev/null; then
    GPU="-DGGML_HIP=ON"
    HIPCXX="$(hipconfig -l)/clang"; HIP_PATH="$(hipconfig -R)"; export HIPCXX HIP_PATH
  fi
fi
# BLIN_PORTABLE=1: an engine that also runs on other processors than this one
if [ -n "${BLIN_PORTABLE:-}" ]; then GPU="$GPU -DGGML_NATIVE=OFF"; fi
# shellcheck disable=SC2086  # GEN, GPU and CMAKE_ARGS (more options, mission/kit.sh) are lists of words
cmake -S engines/llamacpp -B engines/llamacpp/build $GEN $GPU ${CMAKE_ARGS:-} -DCMAKE_BUILD_TYPE=Release
cmake --build engines/llamacpp/build --target blin-shard -j "$(getconf _NPROCESSORS_ONLN)"
ls -la engines/llamacpp/build/blin-shard
