# BLIN architecture

**BLIN (Bittensor Lightweight Intelligence Network)** runs open-source LLMs split by layers across
whatever devices people already own: laptops, single-board computers, old desktops, and later
phones and browsers. Each device holds the layers it can afford and runs them with the fastest
runtime for its hardware; validators route requests through chains of miners and pay them for
correct, fast work.

Inference subnets today (Chutes SN64, Targon SN4) need datacenter GPUs. IOTA (SN9) splits a model
across miners, but for *training*. Petals, exo, prima.cpp and distributed-llama split inference
across machines, but with a single runtime, on trusted networks, without incentives. BLIN brings
layer-split inference to Bittensor and opens it to every device.

Each claim below is marked **proven** (measured, numbers in [MEASURES.md](MEASURES.md)) or
**designed** (specified, scheduled in the [roadmap](ROADMAP.md)).

---

## 1. The shard protocol: hidden states are the interface — *proven*

A **shard** is `(model, revision, layer range [a, b), engine, quantization)`. It takes token ids
(first shard) or hidden states `[n, d]` (other shards) and returns hidden states, or the top-K
next tokens with their logits (last shard). Nothing else crosses the boundary, so **each device
can run a different engine**:

| Hardware | Engine | Why (measured on Qwen3.5-0.8B) |
|---|---|---|
| Apple Silicon GPU | MLX | fastest on Apple GPUs: 209 tok/s on an M5 |
| CPUs, ARM boards, Android, CUDA/Vulkan GPUs | llama.cpp with our layer-range patch | 15 tok/s on a Raspberry Pi 5, 25× MLX on the same CPU |
| Browsers, phones (planned) | WebGPU (onnxruntime-web / transformers.js) | runs without installing anything |
| Tests only | PyTorch / transformers, float32 | numerical reference |

- **Our llama.cpp patch** (`engines/llamacpp/blin-layer-range.patch`, ~100 lines) loads, caches and
  computes only the layers `[a, b)`. Tensors of other layers are never read from disk, the token
  table lives only on the first shard and the output head only on the last one. Hidden states go in
  and out through llama.cpp's own embedding I/O.
- **Any cut works, down to one layer per device**, on both engines, and the chain is
  **bit-identical** to the whole model (max |Δlogit| = 0 over prompts and greedy generations).
- **Engines mix.** An MLX → llama.cpp → MLX chain is as faithful to the full-precision model as
  either engine alone (KL and top-1 agreement inside the envelope of the two pure engines).
- **2 KB per token per hop.** Hidden states travel as float16 (1024 × 2 bytes for this model):
  as faithful to the full-precision model as float32, and the largest value observed at any cut
  is 6, far below the float16 limit.

## 2. Hybrid linear-attention models make small devices viable — *proven for memory, designed for migration*

BLIN targets the **Qwen3.5** family (Apache-2.0, 0.8B → 397B, one tokenizer). Three layers out of
four are Gated DeltaNet (linear attention) with a **fixed-size recurrent state**; only one in four
keeps a KV cache. For a shard, the conversation memory is therefore small and bounded:

- a third of Qwen3.5-0.8B at 4,096 tokens of context: 16 MiB of KV cache + 6.4 MiB of recurrent
  state, next to 90 MiB of weights (4-bit);
- **designed:** this state is small enough to snapshot and **move a live conversation** to
  another device when a miner drops out, instead of restarting the request.

## 3. Outbound-only miners: no port to open — *proven*

In standard Bittensor subnets, validators dial miners: every miner needs a public IP and an open
port, which home connections behind carrier NAT and phones on 4G do not have. **BLIN reverses
the direction**: validators publish their endpoint on chain, miners dial out over a WebSocket and
all traffic flows on that connection. A Raspberry Pi behind a home router serves its layers to a
validator on another network with zero configuration.

## 4. The validator is the router (star topology) — *proven (routing), designed (verification)*

Every hop goes through the validator: miner → validator → next miner. This costs two network legs
per shard instead of one, and buys three things:

1. **Verification for free**: the validator sees every activation entering and leaving every
   shard, so it can recompute any shard on a sample of tokens (section 7).
2. **Live measurements**: the time of each hop, split into compute and network.
3. **Instant re-routing**: a slow or dead miner is skipped at the next token.

A chain mode (miner → miner with signed activation receipts) is designed for groups of miners on
the same low-latency network.

## 5. Capability-aware routing and partitioning — *proven (routing), designed (assignment)*

- **Now:** the router picks the **fastest chain** among the connected miners: a shortest path over
  layer boundaries, where each miner is an edge `a → b` weighted by its measured hop time (moving
  average, seeded by the miner's self-benchmark).
- **Designed (stage 3):** the validator assigns layer ranges to miners. It minimizes the time per
  token `Σ (rtt_i + n_i · t_i)` under each device's memory, by dynamic programming over layers, and
  re-balances when devices join or leave. The **output head** (the projection onto the 248k-word
  vocabulary) is a unit of work of its own: it costs as much as about ten layers of the 0.8B model.

## 6. Latency is the enemy: speculative decoding across the pipeline — *designed*

Each hop adds network latency to every token. Qwen3.5 ships a native **multi-token prediction
(MTP)** head: the last shard drafts *k* tokens, and the whole chain checks them in one pass. Small
devices are limited by memory bandwidth, not compute, so checking *k* tokens costs about the same
as computing one: the network cost per token is divided by the number of accepted tokens.

## 7. Verification — *designed (stage "Pause" and 3)*

- **Same engine on the same kind of device: bit-exact.** Splitting does not change a single bit,
  so a validator with the same kind of device can recompute a miner's layers on recorded inputs and
  require an exact match.
- **Across devices: a measured tolerance.** The same 4-bit layers give slightly different numbers
  on different chips, because each uses its own optimized kernels: 1.2 % relative difference after
  8 layers between the M5 GPU, the M5 CPU and the Raspberry Pi 5, with 99.0–99.7 % of next tokens
  identical. The tolerance comes from these measurements, not from a guess.
- Spot-checks are random and unannounced; a miner caught returning wrong activations loses its
  score. The incentive mechanism is specified in `INCENTIVE.md` (to come) and red-teamed before
  the testnet launch.

## 8. A role for every device — *designed*

| Role | Needs | Example devices |
|---|---|---|
| Shard holder | memory for ≥ 1 layer | laptops, desktops, Pi, phones |
| Head slice | a slice of the vocabulary projection (input: one 2 KB vector, output: top-K) | phones, browsers |
| Drafter | a small model or the MTP head | any device with a little compute |
| Auditor | recompute one layer on recorded inputs | anything |

## 9. Quality: sharding pays for 8-bit weights — *proven on 0.8B*

Against the full-precision model, 8-bit weights agree on **99.0 %** of next tokens (KL 0.0005);
4-bit weights only 84.9 % (llama.cpp Q4_0) and 75.3 % (MLX 4-bit). A single small device has to
squeeze a model into 4 bits; a network of small devices, each holding a fraction, can afford 8 bits.

---

## Code map

| Path | What |
|---|---|
| `engines/llamacpp/` | llama.cpp patch (layer ranges), `blin-shard` helper, CMake project |
| `scripts/build_engine.sh` | clones llama.cpp at a pinned commit, applies the patch, builds `blin-shard` (Metal on macOS, native CPU elsewhere) |
| `blin/engines.py` | the shard interface and its two engines (llama.cpp, MLX) |
| `blin/wire.py` | binary frames between router and workers |
| `blin/worker.py` | a miner-to-be: holds a shard, dials the router |
| `blin/router.py` | a validator-to-be: fastest chain, generation, per-hop measurements |
| `tests/test_reference.py` | the reference test (exact split, wire precision, mixed engines) |
| `scripts/pipeline_bench.py`, `scripts/chip_gap.py` | the measurements of [MEASURES.md](MEASURES.md) |
