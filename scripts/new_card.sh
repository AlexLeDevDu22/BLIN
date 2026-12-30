#!/usr/bin/env bash
# Does BLIN compute right on a graphics card that we never tried, and how fast? For a fresh Linux machine, as root: a rented one
# with an NVIDIA card and the CUDA toolkit (nvcc), or an AMD card and ROCm.
#   curl -fsSL https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/scripts/new_card.sh | bash
# An hour and a half on two processor cores, most of it to build, and 3 GB of downloads. No key, no wallet, no chain. All it says is in ~/card.txt, and the times of the card in
# ~/BLIN/blin/calibration/new_card.json: bring both back before the machine is given back.
set -uo pipefail
if [ -f "$(dirname "${BASH_SOURCE[0]:-/nowhere}")/new_card.sh" ]; then cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1; else
  command -v git >/dev/null || { apt-get update -qq && apt-get install -y -qq git; } >/dev/null || exit 1
  [ -d ~/BLIN ] || git clone -q --depth 1 https://github.com/AlexLeDevDu22/BLIN ~/BLIN || exit 1
  cd ~/BLIN || exit 1
fi
OUT=~/card.txt; : > "$OUT"; bad=0
say() { echo "$@" | tee -a "$OUT"; }
try() {  # try "what it checks" command...: goes on after a failure, whose last lines it shows
  local what=$1 t=$SECONDS log; shift; log=$(mktemp)
  if "$@" > "$log" 2>&1; then say "ok     $what ($((SECONDS - t)) s)"; else say "FAILED $what ($((SECONDS - t)) s)"; bad=$((bad + 1)); grep FAIL "$log" | tee -a "$OUT"; fi
  { echo "--- $what"; tail -n 60 "$log"; echo; } >> "$OUT.long"
  [ "${keep:-0}" = 0 ] || tail -n "$keep" "$log" | tee -a "$OUT"
}
: > "$OUT.long"
py() { uv run -q --with transformers python "$@"; }  # its tokenizers only, without the 2 GB of PyTorch

if [ "$(id -u)" = 0 ] && command -v apt-get >/dev/null; then
  try "the tools to build with" sh -c "apt-get update && apt-get install -y build-essential cmake ninja-build git curl ca-certificates"
fi
command -v uv >/dev/null || { curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1; export PATH="$HOME/.local/bin:$PATH"; }
try "the engine is built" scripts/build_engine.sh
try "the Python packages" uv sync -q
[ "$bad" = 0 ] || { say "Nothing to test without them:"; tail -n 25 "$OUT.long" | tee -a "$OUT"; exit 1; }

keep=9 try "the graphics cards that the engine sees" uv run -q python -c "from blin.engines import cards; print(*cards() or ['none: the processor is tested'], sep='\n')"
cards=$(uv run -q python -c "from blin.engines import cards; print(len(cards()))")
keep=0 try "the small model is there" uv run -q python -c "from blin.engines import gguf_path; [gguf_path('qwen3.5-0.8b', q) for q in ('Q8_0', 'Q4_0')]"
keep=8 try "honest work on the card passes the checks made on the processor, and cheats are caught" py tests/test_audit.py
keep=4 try "drafts change no answer" py tests/test_speculation.py
keep=16 try "how far honest work is from the limits" py scripts/calibrate_audit.py --only "honest, $([ "$cards" -gt 0 ] && echo GPU || echo CPU)" --questions "${QUESTIONS:-100}"
if [ "$cards" -gt 1 ]; then keep=6 try "each card is a machine of its own" py tests/test_cards.py; fi
if [ "$cards" -gt 0 ]; then
  try "layers of the giants at their true size, without their weights" scripts/tiny_models.sh --giants
  keep=1 LLAMA_MOE_RANDOM_ROUTING=1 try "how long a layer of DeepSeek V4 Flash takes" uv run -q python scripts/calibrate.py --label new_card \
    --gguf .localnet/giants/deepseek-v4-flash.gguf --layers 3 4 5 42 --rounds 2
  [ ! -f blin/calibration/new_card.json ] || say "$(uv run -q python -c "
import json; d = json.load(open('blin/calibration/new_card.json')); print('ms for a layer, by tokens computed together:', d['layer_ms'], 'and for a pass:', d['base_ms'])")"
fi
say "$([ "$bad" = 0 ] && echo "All is well." || echo "$bad failed: the details are in $OUT.long")"
exit "$bad"
