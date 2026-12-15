# BLIN measurements

Stage 1, measured on 14 December 2026. Every number comes from a script in this repository and can
be reproduced (commands at the end).

**Setup**
- Model: **Qwen3.5-0.8B**: 24 layers (18 Gated DeltaNet, 6 full attention), hidden size 1,024,
  vocabulary 248,320.
- Devices: **MacBook Air M5** (16 GB, Metal GPU) and **Raspberry Pi 5** (16 GB, 4 Cortex-A76 cores).
- Engines: llama.cpp `2b4e7f6` + BLIN layer-range patch (GGUF Q4_0 / Q8_0 from ggml-org), MLX 0.32.5 /
  mlx-lm 0.32.2 (mlx-community 4-bit), transformers 5.27.1 in float32 as the reference.
- Network: the Mac and the Pi are on two different internet connections. The Pi's worker dials
  out to the Mac's router through an SSH reverse tunnel, which stands in for the public address
  a validator will have.

## 1. Which engine on which device

One device alone, whole model, 64 generated tokens.

| Device | Engine | Prompt (tok/s) | Generation (tok/s) |
|---|---|---:|---:|
| Mac M5 | **MLX 4-bit** | 3,940 | **209** |
| Mac M5 | llama.cpp Q4_0, Metal | 3,397 | 151 |
| Mac M5 | llama.cpp Q8_0, Metal | 3,412 | 115 |
| Mac M5 | llama.cpp Q4_0, CPU | 540 | 104 |
| Mac M5 | MLX bfloat16 | 332 | 67 |
| Mac M5 | PyTorch MPS float16 | 315 | 65 |
| Mac M5 | PyTorch CPU float32 | 38 | 0.2 |
| Pi 5 | **llama.cpp Q4_0** | 170 | **15.0** |
| Pi 5 | llama.cpp Q8_0 | 129 | 10.1 |
| Pi 5 | MLX 4-bit (CPU) | 0.9 | 0.6 |

**No engine is best everywhere**: MLX wins on Apple GPUs (+38 % over llama.cpp), llama.cpp wins on
ARM CPUs (25× MLX). PyTorch is not an option on CPU: its Qwen3.5 implementation falls back to slow
reference kernels for linear attention. Hence BLIN's per-device engines.

## 2. Splitting is exact

Chain of shards vs whole model, three prompts, prompt + 24 greedy tokens each, cuts `[0,8,16,24]`,
`[0,3,4,13,24]` (shards with no attention layer) and `[0,1,2,3,4,5,24]` (one layer per shard).

| Engine and device | max \|Δlogit\| | Same tokens |
|---|---:|---|
| llama.cpp, Mac Metal | **0** | yes |
| llama.cpp, Mac CPU | **0** | yes |
| llama.cpp, Raspberry Pi 5 | **0** | yes |
| MLX, Mac | **0** | yes |

Bit-identical: cutting the model does not change a single bit, at any layer boundary.

## 3. Memory of a shard

llama.cpp, Q4_0, 4,096 tokens of context.

| Shard | Weights | KV cache | Recurrent state |
|---|---:|---:|---:|
| Whole model | 269 MiB layers + 258 MiB token table + 258 MiB output head | 48 MiB | 19.3 MiB |
| First third `[0,8)` | 90 MiB + 258 MiB token table | 16 MiB | 6.4 MiB |
| Middle third `[8,16)` | 90 MiB | 16 MiB | 6.4 MiB |
| Last third `[16,24)` | 90 MiB + 258 MiB output head | 16 MiB | 6.4 MiB |

On the Pi, the middle third uses 89 MiB of weights, 16 MiB of KV cache, 6.4 MiB of recurrent state and
33 MiB of compute buffers. The Python worker adds 51 MB. Weights of other layers are never read
from disk.

## 4. Precision

**Quality of each configuration** against the float32 reference, on a 304-token text (English,
French, code), next-token prediction at every position.

| Configuration | Same next token | KL divergence |
|---|---:|---:|
| llama.cpp Q8_0, Metal | **99.0 %** | 0.0005 |
| llama.cpp Q8_0, CPU | 97.7 % | 0.0015 |
| llama.cpp Q4_0, Metal | 84.9 % | 0.111 |
| MLX 4-bit | 75.3 % | 0.159 |
| MLX `[0,12)` → llama.cpp `[12,24)` | 85.2 % | 0.115 |
| llama.cpp `[0,12)` → MLX `[12,24)` | 74.0 % | 0.152 |
| MLX `[0,8)` → llama.cpp `[8,16)` → MLX `[16,24)` | 73.7 % | 0.150 |

- **Mixing engines costs nothing**: every mix sits between the two pure engines.
- **8-bit weights are near-lossless, 4-bit weights are not** (on this small model).

**Wire format.** Hidden states travel as float16: 2,048 bytes per token per hop.
- Largest hidden value at any of the 23 possible cuts: **5.9** (float16 limit: 65,504).
- Faithfulness with Q8_0 weights: float16 wire KL 5.07e-4 vs float32 wire 5.08e-4 on Metal,
  1.46e-3 vs 1.50e-3 on CPU. float16 costs no quality.
- On CPU, llama.cpp re-quantizes activations to 8 bits, so any perturbation (float16 rounding,
  or another chip) can flip a near-tie: a float16 and a float32 greedy generation forked once on
  the Mac CPU, never on Metal or on the Pi, with no loss of faithfulness.

**Gap between chips.** Same shard `[8,16)` (Q4_0), same input, then the same tail on the Mac:

| Compared | Hidden state, relative difference | Same next token | KL |
|---|---:|---:|---:|
| Mac CPU vs Mac GPU | 1.21 % | 99.7 % | 1.6e-4 |
| Pi 5 vs Mac GPU | 1.21 % | 99.0 % | 1.5e-4 |
| Pi 5 vs Mac CPU | 1.24 % | 99.3 % | 1.2e-4 |

Bit-exact results hold on the same kind of device only; even two ARM CPUs differ, because they use
different optimized kernels. Cross-device verification needs a tolerance, and this is its
measured noise floor.

## 5. Pipelines through the router

Router + workers as separate processes talking over WebSockets (the miner/validator architecture),
prompt of 23 tokens, 64 generated tokens, medians of 3 runs. Per shard: compute + network time per
generated token.

**On the Mac alone**

| Pipeline | Generation (tok/s) | First token (ms) | Per shard, ms |
|---|---:|---:|---|
| llama.cpp `[0,24)` Metal | 129.5 | 25.8 | 7.41 + 0.30 |
| MLX `[0,24)` | 127.0 | 10.9 | 7.54 + 0.32 |
| llama.cpp `[0,12)` + `[12,24)` | 115.6 | 30.7 | 2.64 + 0.35 · 5.29 + 0.36 |
| llama.cpp × 3 | 107.0 | 33.7 | 1.83 + 0.29 · 1.79 + 0.37 · 4.73 + 0.31 |
| MLX `[0,12)` + llama.cpp `[12,24)` | 109.2 | 24.0 | 2.81 + 0.42 · 5.46 + 0.44 |
| llama.cpp `[0,24)` CPU | 65.7 | 43.9 | 14.92 + 0.29 |

A local hop costs about **0.3 ms**. The last shard is always the slowest: the output head (248k-word
vocabulary) costs about as much as ten layers.

**Mac + Raspberry Pi 5 over the internet**

| Pipeline | Generation (tok/s) | First token (ms) | Pi shard: compute + network |
|---|---:|---:|---|
| Mac MLX `[0,8)` → **Pi `[8,16)`** → Mac MLX `[16,24)` | **20.4** | 183 | 14.95 + 16.86 ms |
| Mac llama.cpp `[0,8)` → **Pi `[8,16)`** → Mac llama.cpp `[16,24)` | 20.1 | 192 | 14.89 + 17.08 ms |
| Mac MLX `[0,16)` → **Pi `[16,24)` + head** | 15.5 | 139 | 38.97 + 15.49 ms |

- The chain works between two real machines on two different networks, with the Pi behind a home
  router and no port opened for BLIN.
- **The network round trip (~17 ms) now costs as much as the Pi's compute.** Checking several
  tokens per round trip (speculative decoding) is the lever for the next stages.
- **Placing the output head matters**: on the Pi it costs 24 ms, more than 8 layers (15 ms). Giving
  it to the fastest device makes the whole chain 31 % faster.
- The Mac's GPU computes about twice slower when it waits for the Pi between tokens (power
  management lowers its clock): the scheduler must use measured times, not benchmarks.

## 6. Audits by replay

The validator recomputes a miner's layers on its own CPU, on the inputs it recorded, and compares.
Calibrated on 448 honest calls of 14 requests (Metal GPU miner, CPU reference), against cheats:

| Shard | Honest, worst case | Mildest cheat measured | Threshold |
|---|---:|---:|---:|
| Hidden states, relative error per call | 3.7 % | 13 % | 8 % |
| Last shard, median logit error per request | 0.18 | 1.53 (4-bit weights instead of 8) | 0.6 |
| Last shard, largest logit error per call | 0.97 | | 2.0 |

`tests/test_audit.py` passes the three honest shards and catches the four cheats (skipped layers,
noise, invented answer, 4-bit weights).

**Memory.** The last shard computes the scores of all 248k words for a whole micro-batch of tokens:
485 MiB at llama.cpp's default of 512 tokens, which got three of the validator's audit shards killed
for lack of memory in Docker. At 64 tokens it is 61 MiB, and only the prompt is processed a little
slower, on that shard only.

## Reproduce

```bash
./scripts/build_engine.sh                      # builds engines/llamacpp/build/blin-shard
uv run python tests/test_reference.py          # sections 2 and 4 (add --gpu-layers 0 for CPU)
uv run python tests/test_audit.py              # section 6
uv run python scripts/chip_gap.py dump in.npz  # section 4, chip gap (see the script's help)
uv run python scripts/pipeline_bench.py "llama:0:24" "mlx:0:12 llama:12:24"   # section 5
uv run python scripts/bench_engines.py mlx     # section 1 (llama.cpp: llama-bench)
```
