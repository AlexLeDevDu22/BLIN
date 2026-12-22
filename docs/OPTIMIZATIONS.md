# BLIN optimizations: the catalogue and the orchestrator

Every way BLIN makes large open models run well on a crowd of machines linked by the internet: what
each one does, what it gains, how to build it, and its state. It is the reference for the code, the
roadmap (`docs/ROADMAP.md`, stage 3) and the pitch. Started 18 December 2026; [SPLITTING.md](SPLITTING.md)
has the first comparison (pipeline, tensor, experts, speculation) in detail.

**State of each entry:** ✅ done and measured · 🔬 measured, not built · 🔜 next · 🧭 later · ❌ rejected,
with the reason. **Numbers:** *measured* (our scripts: [PERFORMANCE.md](PERFORMANCE.md) says what each one
brought, MEASURES.md the rest), *simulated* (`scripts/bench.py` and `scripts/scale.py`: our real router and planner
on a virtual clock), *modeled* (`scripts/split_cost.py`, inputs calibrated on our measurements) or *published* (a cited
paper, not reproduced by us).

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

The line we started from on testnet 733 (iPhone 13 layers, Raspberry Pi 1, Mac 10 + output head): ~30 ms of
compute, ~120 ms of waits per token (*measured*: 34 to 48 ms per hop through the validator). **The network was
80 % of a token.** Every entry below attacks one term of these equations.

## 2. The catalogue

### A. Where each piece of the model runs (placement and parallelism)

| ID | Technique | Term it attacks | Gain | State |
|---|---|---|---|---|
| A1 | **Pipeline by layers**: each device holds consecutive layers, hidden states flow device to device | memory: any model fits on a crowd | the model runs at all | ✅ bit-exact at any cut (*measured*) |
| A2 | **Layer split by water-filling** under memory limits, from **measured** in-service times, for every choice of the devices that hold the token table and the head | max stage time | equals the exact optimum on all 203 groupings of 6 devices (*measured*) | ✅ |
| A3 | **Output head as its own unit** (a 248k vocabulary and the drafts cost ~16 layers) | Σ Aᵢ/Bᵢ | chain 31 % faster (*measured*) | ✅ |
| A4 | **Replicated lines** (data parallel): many lines of the same model, requests spread over them | throughput | linear in lines | ✅ |
| A5 | **Latency-aware ordering**: chain the devices of a line along the shortest network path | k·w | nothing in a star: every hop goes through the relay, in any order | ❌ until A7 |
| A6 | **Regions**: a relay near its devices, for 50 at least and 500 at most. Network coordinates (Vivaldi) are not needed to choose it: a device pings the relays | k·w | 1,000 devices on the Earth, 16 relays instead of one: +41 % tokens, and a user's pass takes 340 ms instead of 482 (*simulated*) | 🔬 one relay runs today; the regions are simulated |
| A7 | **Direct routing**: hidden states go device → device; the validator keeps the session and samples audits | k·w ≈ halved | Qwen3.5-397B on 16 Macs: 0.74 → 0.42 s/token (*modeled*); hole punching succeeds ~70 % (*published*, libp2p DCUtR), relay otherwise | 🧭 needs an audit redesign (G2) |
| A8 | **Local groups**: devices on one LAN form one stage, **tensor parallel inside**, pipeline between groups | Σ Aᵢ/Bᵢ ÷ p inside the group | 70B on 8 Pis, Ethernet: 5.0 → 0.67 s/token (*modeled*; distributed-llama measured ~1.2 s) | 🧭 for 27B+ models |
| A9 | **Per-request line choice** (Helix, Parallax): each request takes the line that should end its answer first: reading its prompt, then its passes with the requests already there | queueing | 1.8 ms to choose among 512 lines; first come, first served when all are full (*measured*) | ✅ |
| A10 | **Placement of a large network.** Helix solves a max-flow; in a star each line is its own flow, so lines are what is searched: by windows of 32 devices of about the same speed, then local repairs | throughput of the whole subnet | 99 % of a search over all the devices at once; 0.4 s per change whatever the size; after 60 changes out of 100 devices, 96 % of a new plan (*measured*) | ✅ |
| — | Tensor or expert parallelism **across the internet** | — | 2 waits per layer: 5 to 12× slower than A1 (*modeled*) | ❌ |
| — | **Moving layers between devices of a line while it works** (each would hold more than it serves) | max stage time | 1 to 2 % at most (*simulated*) | ❌ |
| — | Disk offloading on phones (prima.cpp's piped ring) | — | phones' storage and battery; a crowd has memory to spare | ❌ for phones, ✅ idea kept for PCs |

**Rule for A8** (when tensor parallelism pays): split a layer over p devices when
`t_layer·(1 − 1/p) > 2·w_local`. A 70B layer on a Pi (~60 ms) pays even on Wi-Fi (3 ms); on a Mac (~5 ms)
it needs Ethernet; a layer of Qwen3.5-0.8B (1 to 3 ms) never pays.

### B. Generating several tokens per wait (decoding)

| ID | Technique | Gain | State |
|---|---|---|---|
| B1 | **Speculative decoding with a family draft**: Qwen3.5-0.8B (today's model) drafts for Qwen3.5-27B/35B/122B/397B (same tokenizer); the line checks γ tokens in one pass | ×2.7 per token on every line (*modeled*, τ = 3 from published drafts); nothing for the 0.8B itself, the smallest of its family | 🧭 with a bigger model; B2 needs no second model |
| B2 | **MTP head**: Qwen3.5 ships a multi-token-prediction block; the last device drafts with it, no extra model. llama.cpp could not take back a refused draft in the recurrent layers: our engine keeps the inputs of the last pass and replays the part that was right | drafts 1 to 3 right 61 % of the time each, 2.2 tokens per pass, and a pass takes 30 % longer; a user's speed ×1.75 (the cost model, `scripts/split_cost.py`, said ×1.9 with 3 tokens per pass) | ✅ |
| B3 | **Draft trees** (SpecInfer, SpecExec): check a tree of candidates, not one sequence | +7 % tokens per pass for 30 to 70 % more compute, because a recurrent layer must compute each branch apart (*measured* on our drafts) | ❌ for this family |
| B4 | **Continuous pipelined speculation** (FlowSpec, PipeInfer): while pass j is in the line, the draft already prepares j+1; invalidated work is cancelled | +15 % at most for a user alone on a line, paid in compute that a full network has not (*modeled*) | ❌ for now |
| B5 | **Model-free drafting** (prompt lookup): copies what followed the same words earlier in the text; the copy extends the drafts of B2, never replaces them (when they differ, MTP is right 65 % of the time, the copy 10 %) | ×2 on a text to edit, +40 % on an extraction, nothing on a story | ✅ |
| B6 | **Adaptive draft length**: before each pass, the number of drafts that makes the most tokens per second on this line, from its measured times and the confidence of each draft. Requests computed together draft together: they go on only while one more round is worth its time for the whole group | 27.6 tok/s for a user alone and 163 for a full network; the best of 35 fixed settings for a full network gives 26.0 and 163, the best for a user alone 26.8 and 140: no fixed length is good at both (*simulated*) | ✅ |
| — | **Accepting drafts that are only plausible** (typical acceptance, judge decoding) | changes the answers, so audits could not tell a cheat from luck | ❌ |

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
| C1 | **Chunked prefill** (Sarathi): the prompt flows in chunks; stage 2 starts on chunk 1 while stage 1 does chunk 2; decodes of other requests are not stalled | first word of a long prompt 24 % sooner on the same line, 45 % on a line of four devices | ✅ |
| C2 | **Phase-aware placement**: a layer costs a device what the passes of this network cost it (a few drafts checked, several requests together), not one token; what its users wait for includes the reading of their question; a request takes its line for its own prompt length | the plan ranks the 65 ways to group the demo devices as the network does (correlation 0.99, *simulated*). A Raspberry Pi writes half as fast as a laptop but reads six times more slowly: before the reading counted, one measured 6 % too fast took the laptop's place in the fast line, and the first word of a long question came after 4.6 s instead of 1.3 (*proven*). On 24 networks drawn at random, the first word of a long question comes 6 % sooner for the same tokens per second (*simulated*) | ✅ |
| C3 | **Disaggregated prefill with sliced state shipping**: a compute-rich device (M5 + MLX) computes the prompt for the whole model, then sends each decode device **only the state of its own layers**, all in parallel | 46 s → ~0.7 s + transfer for 35B-A3B on Pis (*modeled*) | 🧭 |
| C4 | **Conversation cache**: a line keeps the state of a finished answer in its free slot; the next question of the conversation goes there and only its new words are read. If a device has forgotten, the line reads all of it again | first word of a follow-up question: 569 → 180 ms (*simulated*) | ✅; a prefix shared by several users (RadixAttention): 🧭 |
| C5 | **Best engine for each phase on each chip**: MLX on Apple chips (neural accelerators for prefill), llama.cpp on ARM CPUs | MLX +38 % generation on the Mac, llama.cpp 25× MLX on the Pi (*measured*) | ✅ engines per device, 🔜 MLX in the apps |

**Rule for C3** (ship the state, or prefill in the line): disaggregate when
`Σᵢ FLOP/Fᵢ (line) − FLOP/F_strong > S/U_strong`, S the state of the prompt (KV of the attention layers
+ recurrent states). For a hybrid model S is small: Qwen3.5-35B-A3B has KV in 10 of 40 layers
(~20 KB per token) plus fixed recurrent states, about 100 MB for 2,000 tokens: 2.7 s on 300 Mb/s upload
(worth it), 40 s on 20 Mb/s (not worth it). The orchestrator decides per request.

### D. Fewer bytes (compression)

| ID | Technique | Gain | State |
|---|---|---|---|
| D1 | **Hidden states in int8, one scale per 32 values** | 1,088 bytes instead of 2,048 per token and hop; same next token as float32 99.3 % of the time (float16: 99.0 %), KL 5.8e-4 (5.1e-4) (*measured*, three cuts at once) | ✅ |
| D2 | **Weights quantized per device and per layer**: 8 bits where precision matters (first and last layers, the output head), 4 bits elsewhere; importance-matrix quants (IQ, imatrix) for GGUF, QTIP/EXL3 for NVIDIA GPUs | on the 0.8B, a single layer out of 24 in 4 bits moves the answers 5 times as much as the whole network in 8 bits; 12 layers: same next token 90 % instead of 99 % (*measured*, `scripts/mixed_bits.py`) | ❌ for a model this small; 🧭 for larger ones, which bear 4 bits better (*published*) |
| D3 | **KV cache in 2 bits** (KIVI: keys per channel, values per token, recent tokens kept full) for long contexts | 2.6× less memory, up to 4× batch (*published*) | 🧭 |
| D4 | **Activations below 8 bits** | 6 bits: same next token 97.4 %; 5 bits: 94.1 %; 4 bits: 88.5 % (*measured*): the answers drift, and an audit could no longer tell a cheat | ❌ (error feedback, TAH-Quant: 🧭) |
| — | Top-k sparsification of hidden states | errors accumulate with depth (*published*) | ❌ |

### E. Keeping every device busy (batching)

| ID | Technique | Gain | State |
|---|---|---|---|
| E1 | **Continuous batching**: passes that wait for the same device are computed together; each device groups those that cost less together than apart, from its measured times | a full network makes 1.6 times more tokens; computing everything that waits together, whatever its length, would lose 17 % of them (*simulated*) | ✅ |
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
| F0 | **Rank the models by what they give the network, not by their size**: `scripts/split_cost.py` | ✅ |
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
| G9 | **Silent devices noticed in seconds**: a network that freezes closes nothing, so each side pings the other every 2 s and leaves it after 5 s without an answer. Found on the real Mac + Raspberry Pi line, whose link froze for 45 s: the validator held the answer 38 s. On `tests/test_silent.py`, a device frozen mid-answer is left after 5.2 s instead of 38.4, the answer ends in 7.5 s instead of 40.8, and the device serves again 5 s after it wakes up (*measured*) | ✅ |
| G2 | **Cheaper audits with activation commitments** (TOPLOC: hash of the top-k of hidden states, 1000× smaller than the states, checked up to 100× faster than recomputing, robust to GPU non-determinism) | 🧭 needed for A7 |
| G3 | **State replication** for long sessions (KevlarFlow: 20× faster recovery, *published*); cheap with hybrid models (F2) | 🧭 |
| G4 | **Hedged stages**: a slow device's stage is also sent to a spare when it lags beyond its measured time | 🧭 |
| G5 | **Audits by replay, paid only after the check**, for a network of any size: the device checked the longest ago first, one request drawn among all its work since ([INCENTIVE.md](INCENTIVE.md) §4) | ✅ |
| G6 | **Users served in order**: a place given back goes straight to the one who has waited the longest, and validation gives its own places to users. On a full network of 20 devices the longest wait fell from 60 s to 3.3 s (*simulated*) | ✅ |
| G8 | **Users first on every device**: validation keeps the devices busy, but its passes only go in when they should be over before the next pass of a user comes. A user alone on the 6 devices of the demo went from 14.8 to 24.8 tok/s (29.2 with no validation at all), a user alone in a region of 100 devices from 31 to 52; the line still makes 83 to 97 % of what validation alone has it make (*simulated*) | ✅ |
| G7 | **A relay that hands hidden states on without decoding them**: 21,000 hops per second on one core instead of 13,000 (*measured*) | ✅ |

## 3. The orchestrator: who does what

Two loops in the validator decide everything, from times measured on real work, never from what a device
announces. The slow one makes the lines (`blin/planner.py`), the fast one runs the requests (`blin/router.py`).

**What is measured.** For each device: the time of a layer, the fixed cost of a hop, its upload, the memory it
lends. Its kind (GPU or CPU) gives the shape of the rest: what four tokens cost next to one, three requests
together next to one, the output head, a draft (`blin/timing.py`, calibrated on a Raspberry Pi 5 and an M5).

**Slow loop: the lines.** When a device joins, leaves, or has become much slower:
1. *Cost of a device*: a typical pass of this network (a few drafts checked, several requests together), C2.
2. *Split*: for a group of devices, every choice of the two that hold the token table and the output head, and of the
   number of requests the line carries; the layers fill the shortest stage that holds them all (A2, A3).
3. *Value of a plan*: `capacity × √(speed users see) × share of the devices with work`; each pass of an answer carries
   its share of the reading of the question. A line of S requests makes
   `S / (W + Z + (S − 1)·c·W/(W + Z))` passes per second, W its work, Z its network, c its slowest stage.
4. *Search*: from speed tiers and shuffled starts, one device moved or swapped at a time; beyond 16 devices, 32 at a
   time among those of about the same speed, and only what broke is made again (A10).

**Fast loop: the requests.** For each one:
1. *Its line*: the one that still holds its conversation (C4), or the one that should end it first (A9).
2. *Its prompt*: cut into the number of pieces that brings the first word soonest on that line (C1).
3. *Each pass*: the MTP drafts of the last pass, extended by a copy (B2, B5), as many as make the most tokens per second
   on that line at this moment (B6).
4. *Each device*: groups the passes that wait for it when that costs less (E1), and takes turns with the pieces of
   prompts. The passes of validation go in between those of users (G8).
5. *If the line breaks or changes*: the answer goes on elsewhere from the words already made (G1).

**Beyond one relay: regions** (A6, simulated). A relay process serves 500 devices at most, near it. Each region runs these
two loops for itself, so nothing in the network grows with its size: a million devices are 2,097 regions, and a user
gets the same speed as with a hundred (`scripts/scale.py`, `docs/perf/world.json`).

**What it does not do yet**, in the order we would add it: the menu of models per region (F4: the models to serve,
by value per byte, under the memory of the region), devices of one home as one stage (A8), prompts computed by a
strong device for a weak line (C3, its rule above), direct hops between devices (A7).

## 4. Order of work

Done in December 2026, measured after each step ([PERFORMANCE.md](PERFORMANCE.md)): B2, B5, B6 · D1, C1 · E1, C2, the
planner · C4 · A9, A10, audits and users at scale. Next, by gain on the internet and cost to build:
1. **F1**: Qwen3.5-35B-A3B as the first big model (4.6× faster than the 27B dense on weak devices).
2. **A6**: several relays for one validator, each with its region.
3. **A7 + G2**: direct routing with cheap audits.
4. **C3, A8, F4**: disaggregated prefill, local groups, model menu.
5. **B1** for a model that has no MTP head; **D3, G3, G4** as the network grows.

## 5. Context

Most Bittensor inference subnets have each miner run a whole model on professional GPUs (Chutes,
SN64). IOTA (SN9) splits a model by layers across miners, for training. [Engy (SN53)](https://github.com/hanlinai/engy) is the
closest competitor: its miners serve a whole model from their own GPUs, and its team
[says](https://www.tao.media/is-engy-the-breakout-subnet-bittensor-has-been-waiting-for/) that it ran Kimi K3 at 20 tokens per
second on ten servers of eight RTX 5090s joined by 25 Gb/s Ethernet. In BLIN nobody needs the whole cluster: strangers bring one
machine each and share the model over the internet, which is why the network term dominates this catalogue. Outside Bittensor, Petals (pipeline over the internet), exo and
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
