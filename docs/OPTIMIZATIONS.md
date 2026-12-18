# BLIN optimizations: the catalogue and the orchestrator

Every way BLIN makes open models run well on a crowd of small devices linked by the internet: what
each one does, what it gains, how to build it, and its state. It is the reference for the code, the
roadmap (`docs/ROADMAP.md`, stage 3) and the pitch. Started 18 December 2026; [SPLITTING.md](SPLITTING.md)
has the first comparison (pipeline, tensor, experts, speculation) in detail.

**State of each entry:** ✅ done and measured · 🔬 measured, not built · 🔜 next · 🧭 later · ❌ rejected,
with the reason. **Numbers:** *measured* (our scripts, MEASURES.md), *modeled* (`scripts/split_cost.py`,
inputs calibrated on our measurements) or *published* (a cited paper, not reproduced by us).

## 1. The physics, in four equations

Notation: a line is an ordered list of devices i = 1..k. Device i holds bytes Wᵢ of weights, reads Aᵢ of
them per token (Aᵢ = Wᵢ for a dense model, less for a MoE), has memory bandwidth Bᵢ, compute Fᵢ
(FLOP/s), upload Uᵢ. A wait for the network costs w (one message to the next device). The model has
hidden size d, P_act active parameters.

1. **Generation, one request** (memory-bound): `T_token = Σᵢ Aᵢ/Bᵢ + k·w`. The compute term does not
   shrink with more devices (they take turns); the network term grows with them.
2. **Generation, b requests at once**: a device reads its weights once for all b, so up to its *ridge*
   `b* ≈ (Fᵢ/Bᵢ)·(bytes per parameter)/2` extra requests are free. The line's throughput is
   `b / maxᵢ(stage timeᵢ)`: the network does not limit throughput, only latency.
3. **Prefill** (compute-bound): a prompt of n tokens costs `Σᵢ 2·n·P_actᵢ/Fᵢ` of compute plus, per hop,
   `n·d·s/Uᵢ` to send its hidden states (s = bytes per value). Bytes count here, not waits.
4. **Speculation**: if τ tokens are accepted per pass, `T_token ≈ (Σᵢ Aᵢ/Bᵢ·(1+ε) + k·w + T_draft) / τ`
   (checking γ drafted tokens costs ε ≈ 10 % more than one token while γ < b*).

Today's line on testnet 733 (iPhone 13 layers, Raspberry Pi 1, Mac 10 + output head): ~30 ms of compute,
~120 ms of waits per token (*measured*: 34 to 48 ms per hop through the validator). **The network is
80 % of a token.** Every entry below attacks one term of these equations.

## 2. The catalogue

### A. Where each piece of the model runs (placement and parallelism)

| ID | Technique | Term it attacks | Gain | State |
|---|---|---|---|---|
| A1 | **Pipeline by layers**: each device holds consecutive layers, hidden states flow device to device | memory: any model fits on a crowd | the model runs at all | ✅ bit-exact at any cut (*measured*) |
| A2 | **Layer split by dynamic programming** under memory limits, from **measured** in-service times | max stage time | equals the exact optimum on all 203 groupings of 6 devices (*measured*) | ✅ |
| A3 | **Output head as its own unit, on the fastest device** (a 248k vocabulary costs ~10 layers) | Σ Aᵢ/Bᵢ | chain 31 % faster (*measured*) | ✅ |
| A4 | **Replicated lines** (data parallel): many lines of the same model, requests spread over them | throughput | linear in lines | ✅ |
| A5 | **Latency-aware ordering**: chain the devices of a line along the shortest network path | k·w | depends on geography; removes the worst hops | 🔜 |
| A6 | **Network coordinates (Vivaldi)**: each device gets coordinates whose distances predict RTT, from a few pings, piggybacked on heartbeats | input of A5, A7, A9 | median error 11 % on 1,740 hosts (*published*) | 🔜 |
| A7 | **Direct routing**: hidden states go device → device; the validator keeps the session and samples audits | k·w ≈ halved | Qwen3.5-397B on 16 Macs: 0.74 → 0.42 s/token (*modeled*); hole punching succeeds ~70 % (*published*, libp2p DCUtR), relay otherwise | 🧭 needs an audit redesign (G2) |
| A8 | **Local groups**: devices on one LAN form one stage, **tensor parallel inside**, pipeline between groups | Σ Aᵢ/Bᵢ ÷ p inside the group | 70B on 8 Pis, Ethernet: 5.0 → 0.67 s/token (*modeled*; distributed-llama measured ~1.2 s) | 🧭 for 27B+ models |
| A9 | **Per-request line choice** (Helix, Parallax): each request takes the line that finishes it first, given queues | queueing | Helix: up to 3.3× throughput (*published*) | 🔜 |
| A10 | **Global placement as max-flow** (Helix, HexGen-2): devices and links as a graph, placement maximizing the flow of tokens | throughput of the whole subnet | Helix 3.3×, HexGen-2 up to 2× (*published*) | 🧭 at hundreds of devices |
| — | Tensor or expert parallelism **across the internet** | — | 2 waits per layer: 5 to 12× slower than A1 (*modeled*) | ❌ |
| — | Disk offloading on phones (prima.cpp's piped ring) | — | phones' storage and battery; a crowd has memory to spare | ❌ for phones, ✅ idea kept for PCs |

**Rule for A8** (when tensor parallelism pays): split a layer over p devices when
`t_layer·(1 − 1/p) > 2·w_local`. A 70B layer on a Pi (~60 ms) pays even on Wi-Fi (3 ms); on a Mac (~5 ms)
it needs Ethernet; a layer of Qwen3.5-0.8B (1 to 3 ms) never pays.

### B. Generating several tokens per wait (decoding)

| ID | Technique | Gain | State |
|---|---|---|---|
| B1 | **Speculative decoding with a family draft**: Qwen3.5-0.8B (today's model) drafts for Qwen3.5-27B/35B/122B/397B (same tokenizer); the line checks γ tokens in one pass | ×2.7 per token on every line (*modeled*, τ = 3 from published drafts) | 🔜 |
| B2 | **MTP heads**: Qwen3.5 ships multi-token-prediction layers; the last device drafts with them, no extra model | no draft to place; vLLM runs Qwen3.5 MTP with 1 to 5 tokens (*published*) | 🔜 check llama.cpp support |
| B3 | **Draft trees** (SpecInfer, SpecExec): check a tree of candidates, not one sequence; with high latency the tree is big, since checking up to b* tokens is nearly free | SpecExec: 10 to 18× on offloaded 70B, up to 20 tokens per pass (*published*) | 🧭 after B1 |
| B4 | **Continuous pipelined speculation** (FlowSpec, PipeInfer): while pass j is in the line, the draft already prepares j+1; invalidated work is cancelled | fills pipeline bubbles; FlowSpec 1.37 to 1.73× over plain pipelined speculation (*published*) | 🧭 |
| B5 | **Model-free drafting**: prompt lookup and suffix automaton (copy spans from the prompt and past answers) | large on summaries, code edits, extraction; combines with B1 (up to 4.9× when methods are combined, *published*) | 🔜 cheap |
| B6 | **Adaptive draft length per line**: choose γ maximizing `τ(γ)/T_pass(γ)`; long lines (big k·w) want longer drafts | keeps B1 to B5 optimal as lines change | 🔜 with B1 |

Speculation never changes the answer of the big model (the check keeps only what it would have
produced), so **audits by replay stay valid**.

### C. The two phases: prompt (prefill) and generation (decode)

Prefill reads the weights once for the whole prompt: **compute** decides. Generation reads every
weight for each token: **memory bandwidth** decides. Our devices are not equal at both (effective rates *measured* on
Qwen3.5-0.8B, MEASURES.md §1: prompt tok/s × 1.5 GFLOP, generation tok/s × 0.45 GB; the iPhone estimated):

| Device | Prefill | Generation | FLOP per byte (ridge) | Free batch b* |
|---|---:|---:|---:|---:|
| Raspberry Pi 5, CPU | 0.26 TFLOPS | 7 GB/s | 37 | ~10 |
| iPhone 15, GPU (estimate) | 1.5 TFLOPS | 25 GB/s | 60 | ~17 |
| MacBook Air M5, llama.cpp | 5.1 TFLOPS | 68 GB/s | 75 | ~21 |
| MacBook Air M5, MLX (5.9 measured on short prompts; ×3 with neural accelerators on long ones, *published*) | ~18 TFLOPS | 94 GB/s | 191 | ~54 |

A 2,000-token prompt on Qwen3.5-35B-A3B is 12 TFLOP: **46 s on a line of Pis, 0.7 s on one M5 with MLX.**

| ID | Technique | Gain | State |
|---|---|---|---|
| C1 | **Chunked prefill** (Sarathi): the prompt flows in chunks; stage 2 starts on chunk 1 while stage 1 does chunk 2; decodes of other requests are not stalled | prompt transfer paid ~once instead of per hop; Sarathi up to 5.6× serving capacity (*published*) | 🔜 |
| C2 | **Phase-aware placement**: the planner's stage cost is `nₚ·FLOPᵢ/Fᵢ + n_g·Aᵢ/Bᵢ`, weighted by the line's expected prompt and output lengths | lines for long prompts get compute-rich devices | 🔜 |
| C3 | **Disaggregated prefill with sliced state shipping**: a compute-rich device (M5 + MLX) computes the prompt for the whole model, then sends each decode device **only the state of its own layers**, all in parallel | 46 s → ~0.7 s + transfer for 35B-A3B on Pis (*modeled*) | 🧭 |
| C4 | **Prefix cache** (RadixAttention): lines keep the state of past prompts in a radix tree; a request sharing a prefix (system prompt, chat history) skips that part; routing prefers the line that holds it | prefill of repeated prefixes → ~0 | 🔜 |
| C5 | **Best engine for each phase on each chip**: MLX on Apple chips (neural accelerators for prefill), llama.cpp on ARM CPUs | MLX +38 % generation on the Mac, llama.cpp 25× MLX on the Pi (*measured*) | ✅ engines per device, 🔜 MLX in the apps |

**Rule for C3** (ship the state, or prefill in the line): disaggregate when
`Σᵢ FLOP/Fᵢ (line) − FLOP/F_strong > S/U_strong`, S the state of the prompt (KV of the attention layers
+ recurrent states). For a hybrid model S is small: Qwen3.5-35B-A3B has KV in 10 of 40 layers
(~20 KB per token) plus fixed recurrent states, about 100 MB for 2,000 tokens: 2.7 s on 300 Mb/s upload
(worth it), 40 s on 20 Mb/s (not worth it). The orchestrator decides per request.

### D. Fewer bytes (compression)

| ID | Technique | Gain | State |
|---|---|---|---|
| D1 | **Hidden states in int8, one scale per 64 values** | half the bytes per hop; KL 5.1e-4 → 5.2 to 5.7e-4 against float32, same next token 99.0 to 99.3 % (*measured*, cuts at 4, 12, 20) | 🔬 → 🔜 |
| D2 | **Weights quantized per device and per layer**: 8 bits where precision matters (first and last layers, the output head), 4 bits elsewhere; importance-matrix quants (IQ, imatrix) for GGUF, QTIP/EXL3 for NVIDIA GPUs | Q8_0 near-lossless, Q4_0 KL 0.11 on the 0.8B (*measured*); mixed precision gets most of Q8's quality at near-Q4 size (*published*) | 🔜 |
| D3 | **KV cache in 2 bits** (KIVI: keys per channel, values per token, recent tokens kept full) for long contexts | 2.6× less memory, up to 4× batch (*published*) | 🧭 |
| D4 | **Activations below 8 bits** with error feedback (TAH-Quant: 3 to 4 bits, Hadamard tiles) | another 2× on prompts | 🧭 needs a quality test like D1 |
| — | Top-k sparsification of hidden states | errors accumulate with depth (*published*) | ❌ |

### E. Keeping every device busy (batching)

| ID | Technique | Gain | State |
|---|---|---|---|
| E1 | **Continuous batching up to b*** per device: requests join and leave the batch at every step | up to b* times the throughput for free (table C) | ✅ several requests per line; 🔜 cap at b* per device |
| E2 | **Several sequences in flight** in each line, so that every stage works while others wait | hides k·w for throughput | ✅ |

### F. Choosing the model for the network

Modeled with `scripts/split_cost.py`: the fewest devices of a crowd that hold the model, layers in
proportion to memory (a phone lends 3 GB, a Pi 6 GB, a Mac 10 GB), 40 ms per wait. Seconds per token:

| Model (4-bit) | Crowd | Devices | Compute | Network | Total | + speculation |
|---|---|---:|---:|---:|---:|---:|
| Qwen3.5-27B, dense | phones and Pis | 4 | 1.46 | 0.16 | 1.62 | 0.61 |
| **Qwen3.5-35B-A3B, MoE** | phones and Pis | 5 | 0.15 | 0.20 | **0.35** | **0.14** |
| Qwen3.5-122B-A10B, MoE | phones and Pis | 16 | 0.54 | 0.64 | 1.18 | 0.44 |
| Qwen3.5-397B-A17B, MoE | Macs | 23 | 0.10 | 0.92 | 1.01 | 0.38 |

| ID | Finding / technique | State |
|---|---|---|
| F1 | **On weak devices, take a MoE with few active parameters.** 35B-A3B reads 1.7 GB per token against 15 GB for the 27B dense: **4.6× faster on phones and Pis** for one more device. Memory decides the line's length, not speed. (The dense 27B may answer better: the menu must weigh quality too.) | 🔜 demo planned in stage 3 of the roadmap |
| F2 | **Prefer hybrid linear attention** (Qwen3.5: Gated DeltaNet in 3 layers of 4). KV cache only in 1 layer of 4, fixed-size recurrent state: long contexts cheap, a session's state small enough to move (G1) or ship (C3) | ✅ the family BLIN runs |
| F3 | **Small hidden size** means small hops: 35B-A3B sends 4 KB per token per hop, 27B ~10 KB | in the menu's score |
| F4 | **Model menu per region**: each group of devices serves the models it runs fastest (knapsack in the orchestrator, §3) | 🔜 |
| F5 | **Nested models** (Gemma 3n MatFormer: E2B inside E4B): a phone can serve the small path of a big model | 🧭 watch |
| F6 | **Diffusion language models** (many tokens per pass would divide waits) | ❌ for now: open ones decode under 5 tokens per pass and fall back to left-to-right (*published*); watch |

### G. Reliability and trust

| ID | Technique | State |
|---|---|---|
| G1 | **Resume after a failure**: the request restarts on another line from the tokens already produced | ✅ |
| G2 | **Cheaper audits with activation commitments** (TOPLOC: hash of the top-k of hidden states, 1000× smaller than the states, checked up to 100× faster than recomputing, robust to GPU non-determinism) | 🧭 needed for A7 |
| G3 | **State replication** for long sessions (KevlarFlow: 20× faster recovery, *published*); cheap with hybrid models (F2) | 🧭 |
| G4 | **Hedged stages**: a slow device's stage is also sent to a spare when it lags beyond its measured time | 🧭 |
| G5 | **Audits by replay, paid only after the check** | ✅ |

## 3. The orchestrator: who does what

The validator's planner today does A1 to A4 and G1, G5 for one model. The target orchestrator decides,
for a network of any size: which model each group of devices serves, which devices form each line and
in which order, which layers each holds, which phase each does, and which line takes each request.

**Inputs, kept up to date.** For each device: memory lent, bandwidth Bᵢ and compute Fᵢ (measured on
real work, not announced), upload/download, network coordinates (A6), reliability (uptime, audits). For
each model: layers, d, bytes per layer, active bytes, state per token. Demand: requests per model, prompt
and output lengths, latency target.

**Step 1: groups.** Devices with the same public address or under 5 ms apart (coordinates) form a
local group. Inside a group, if rule A8 holds for a model, the group acts as one device with
`F = ΣF, B = ΣB, M = ΣM` and a local wait.

**Step 2: menu.** For each region of the coordinate space, choose the models to serve: maximize
`Σₘ value(m)·served(m)` subject to `Σₘ lines(m)·size(m) ≤ memory of the region`, where served(m) comes
from the line model below and the demand. A greedy fill by value per byte, then local search, is enough
at this size.

**Step 3: lines.** For a model and a pool of devices:
1. *Pick devices*: the fewest whose memory holds the model, preferring high `Bᵢ` (generation) or `Fᵢ`
   (prefill lines, C2), with a penalty for unreliable devices.
2. *Order them*: a short path through their coordinates (nearest neighbour, then 2-opt), starting near
   the validator or the request's origin; the output head goes to the device with the highest Bᵢ (A3).
3. *Split the layers*: dynamic programming over (layer ℓ, device i):
   `C[i][ℓ] = min over j<ℓ of max(C[i−1][j], cost_i(j..ℓ))` for throughput lines, or the sum instead of
   the max for latency lines, with `cost_i(j..ℓ) = nₚ·FLOP(j..ℓ)/Fᵢ + n_g·A(j..ℓ)/Bᵢ + w(i−1,i)` and
   `bytes(j..ℓ) ≤ Mᵢ`. O(k·L²), milliseconds for L ≤ 100.
4. *Speculation*: choose the draft (B1/B2/B5) and γ (B6) from the line's k·w.

**Step 4: requests.** Each request goes to the line minimizing
`queue + prefill(n_p) + n_g·T_token / τ`, with a bonus for a line that holds its prefix (C4), and a choice
between prefill in the line and disaggregated prefill (rule C3).

**Step 5: online.** Re-plan on joins, departures, failed audits or drift of measured times; move only
what changed (a device's layers, not the whole network); sessions resume (G1) or move with their state
(G3). Every number the orchestrator uses is re-measured in service, as today.

## 4. Order of work

By gain on the internet and cost to build (roadmap stage 3, results in [PERFORMANCE.md](PERFORMANCE.md)):
1. **B1 + B2 + B5 + B6**: speculation on the lines (×2.7, more with prompt lookup).
2. **D1 + C1**: int8 hidden states and chunked prompts (long prompts on home uploads).
3. **F1**: Qwen3.5-35B-A3B as the first big model (4.6× faster than the 27B dense on weak devices).
4. **A5 + A6 + A9 + C2 + C4 + E1**: the orchestrator's steps 3 and 4 (coordinates, ordering, per-request
   lines, phase-aware cost, prefix cache, batch caps).
5. **C3, A8, F4**: disaggregated prefill, local groups, model menu.
6. **A7 + G2**: direct routing with cheap audits.
7. **A10, B3, B4, D3, D4, G3, G4** as the network grows.

## 5. Context

Most Bittensor inference subnets have each miner run a whole model on professional GPUs (Chutes,
SN64). IOTA (SN9) splits a model by layers across miners, for training. Engy (SN53) claims a 2.8T model
served on 80 consumer RTX 5090s (`docs/ROADMAP.md` §2.1): the closest competitor, aimed at $2,000 gaming
GPUs. BLIN aims one step below (phones, Pis, laptops, Macs), which is why the network term and model
choice dominate this catalogue. Outside Bittensor, Petals (pipeline over the internet), exo and
distributed-llama (local clusters), prima.cpp (home clusters, ILP scheduler, ICLR 2026) and Parallax
(decentralized GPUs) are the closest; none pays devices for verified work.

## Sources

Systems and placement: [Petals](https://arxiv.org/abs/2209.01188), [Petals 2](https://arxiv.org/abs/2312.08361),
[Helix](https://arxiv.org/abs/2406.01566), [HexGen-2](https://arxiv.org/abs/2502.07903),
[Parallax](https://arxiv.org/abs/2509.26182), [prima.cpp](https://arxiv.org/abs/2504.08791),
[TPI-LLM](https://arxiv.org/abs/2410.00531), [exo with RDMA, Jeff Geerling](https://jeffgeerling.com/blog/2025/15-tb-vram-on-mac-studio-rdma-over-thunderbolt-5),
[distributed-llama](https://github.com/b4rtaz/distributed-llama), [llama.cpp RPC](https://github.com/ggml-org/llama.cpp/tree/master/tools/rpc),
[Vivaldi](https://pdos.csail.mit.edu/papers/vivaldi:sigcomm/paper.pdf), [NAT traversal measurement](https://arxiv.org/abs/2510.27500).
Speculation: [SpecExec](https://arxiv.org/abs/2406.02532), [EAGLE-3](https://arxiv.org/abs/2503.01840),
[FlowSpec](https://arxiv.org/abs/2507.02620), [PipeSD](https://arxiv.org/abs/2605.13319),
[combining methods](https://arxiv.org/abs/2601.11580), [LayerSkip](https://arxiv.org/abs/2404.16710),
[Qwen3.5 MTP in vLLM](https://docs.vllm.ai/projects/recipes/en/latest/Qwen/Qwen3.5.html).
Phases: [DistServe](https://arxiv.org/abs/2401.09670), [Sarathi-Serve](https://arxiv.org/abs/2403.02310),
[SGLang RadixAttention](https://arxiv.org/abs/2312.07104), [MLX on M5](https://machinelearning.apple.com/research/exploring-llms-mlx-m5).
Compression: [KIVI](https://arxiv.org/abs/2402.02750), [TAH-Quant](https://arxiv.org/abs/2506.01352),
[QuIP#](https://arxiv.org/abs/2402.04396), [EXL3](https://github.com/turboderp-org/exllamav3).
Models: [Qwen3.5-397B-A17B](https://huggingface.co/Qwen/Qwen3.5-397B-A17B), [Qwen3.5 MoE in transformers](https://huggingface.co/docs/transformers/model_doc/qwen3_5_moe),
[Gemma 3n](https://developers.googleblog.com/en/introducing-gemma-3n-developer-guide/),
[diffusion LMs and left-to-right decoding](https://arxiv.org/abs/2602.23225). MoE offloading: [ProMoE](https://arxiv.org/abs/2410.22134),
[MoE-Infinity](https://arxiv.org/abs/2401.14361). Trust: [TOPLOC](https://arxiv.org/abs/2501.16007),
[KevlarFlow](https://arxiv.org/abs/2601.22438). Bittensor: [IOTA (SN9)](https://arxiv.org/abs/2507.17766).
