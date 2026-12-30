#!/usr/bin/env bash
# Is an honest NVIDIA card taken for a cheater when the model is a mixture of experts? Two chips round differently, and may wake other
# experts for the same word. Real weights: Qwen3.5 35B, 12.2 GB, whole on a card of 16 GB, checked by the processor as a validator does.
#   curl -fsSL https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/scripts/new_card_moe.sh | bash
# The engine comes built by GitHub (.github/workflows/card.yml), for the cards of Google Colab. No key, no wallet, no chain. All it says is in ~/moe.txt
set -euo pipefail
if [ -f "$(dirname "${BASH_SOURCE[0]:-/nowhere}")/new_card_moe.sh" ]; then cd "$(dirname "${BASH_SOURCE[0]}")/.."; else
  [ -d ~/BLIN ] || git clone -q --depth 1 https://github.com/AlexLeDevDu22/BLIN ~/BLIN
  cd ~/BLIN
fi
exec > >(tee ~/moe.txt) 2>&1
MODEL=unsloth/Qwen3.5-35B-A3B-GGUF@bc014a17be43adabd7066b7a86075ff935c6a4e2/Qwen3.5-35B-A3B-UD-Q2_K_XL.gguf  # as in mission/ladder.json
SHARD=engines/llamacpp/build/blin-shard
command -v uv >/dev/null || { curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1; export PATH="$HOME/.local/bin:$PATH"; }
uv sync -q
if [ ! -x $SHARD ]; then
  mkdir -p "$(dirname $SHARD)"
  curl -fsSL -o $SHARD https://github.com/AlexLeDevDu22/BLIN/releases/download/card-engine/blin-shard && chmod +x $SHARD
fi
if ldd $SHARD | grep -q "lib\(cu\|nccl\).*not found"; then  # another CUDA than the engine's: NVIDIA's own packages have the right one
  uv pip install -q --target .localnet/cuda nvidia-cublas==13.1.1.3 nvidia-cuda-runtime==13.0.96 nvidia-nccl-cu13==2.32.7
  LD_LIBRARY_PATH="$(find "$PWD/.localnet/cuda" \( -name 'libcu*.so*' -o -name 'libnccl.so*' \) -exec dirname {} \; | sort -u | paste -sd: -):${LD_LIBRARY_PATH:-}"; export LD_LIBRARY_PATH
fi
if ldd $SHARD | grep "not found"; then echo "FAILED the engine misses these libraries"; exit 1; fi
chip=$(uv run -q python -c "from blin.engines import cards; print('GPU' if cards() else 'CPU', *cards())")
echo "computes on: $chip"
case $chip in GPU*) ;; *) [ -n "${NO_CARD:-}" ] || { echo "FAILED no card was found: menu Runtime > Change runtime type > T4 GPU, then Run all again."; exit 1; } ;; esac
echo "the model comes: 12.2 GB, a few minutes ($(date +%H:%M))"
uv run -q python -c "import sys; from blin.engines import gguf_path; print(gguf_path(sys.argv[1], 'UD-Q2_K_XL'))" "$MODEL"
echo "the questions, then the audits ($(date +%H:%M))"
uv run -q python scripts/calibrate_audit.py --model "$MODEL" --quant UD-Q2_K_XL --only "honest, ${chip%% *}" --questions "${QUESTIONS:-40}"
echo "it went to its end ($(date +%H:%M))"
