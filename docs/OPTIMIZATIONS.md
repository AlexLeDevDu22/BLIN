# BLIN optimizations: the catalogue and the orchestrator

Every way BLIN makes the largest open models run well on a crowd of machines linked by the internet: what
each one does, what it gains, how to build it, and its state. It is the reference for the code, the
roadmap (`docs/ROADMAP.md`, stage 3) and the pitch. Started 18 December 2026; [SPLITTING.md](SPLITTING.md)
has the first comparison (pipeline, tensor, experts, speculation) in detail.

**State of each entry:** ✅ done and measured · 🔬 measured, not built · 🔜 next · 🧭 later · ❌ rejected,
with the reason. **Numbers:** *measured* (our scripts: [PERFORMANCE.md](PERFORMANCE.md) says what each one
brought, MEASURES.md the rest), *simulated* (`scripts/bench.py` and `scripts/scale.py`: our real router and planner
on a virtual clock), *modeled* (`scripts/split_cost.py`: a calculation from sizes and speeds) or *published* (a cited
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

DeepSeek V4 Pro on eleven cards of 96 GB: 30 ms to read the weights of a token, 440 ms of waits through the validator, 165 with direct
links (*modeled*). Our first line on the testnet, with a small model, had the same shape: 30 ms and 120 (*measured*). **The
network is most of a token.** Every entry below attacks one term of these equations.

## 2. The catalogue

### A. Where each piece of the model runs (placement and parallelism)

| ID | Technique | Term it attacks | Gain | State |
|---|---|---|---|---|
| A1 | **Pipeline by layers**: each device holds consecutive layers, hidden states flow device to device | memory: any model fits on a crowd | the model runs at all | ✅ bit-exact at any cut (*measured*) |
| A2 | **Layer split by water-filling** under memory limits, from **measured** in-service times, for every choice of the devices that hold the token table and the head | max stage time | equals the exact optimum on all 203 groupings of 6 devices (*measured*) | ✅ |
| A3 | **Output head as its own unit** (a 248k vocabulary and the drafts cost ~16 layers) | Σ Aᵢ/Bᵢ | chain 31 % faster (*measured*) | ✅ |
| A4 | **Replicated lines** (data parallel): many lines of the same model, requests spread over them | throughput | linear in lines | ✅ |
| A11 | **As many requests as a line is good for**, from 2 to 128: until a pass takes twice what it takes alone, and at least 90 % of what eight would make | wait of each user, throughput | DeepSeek V4 Pro on two workstations: four requests instead of eight, a pass of 0.33 s instead of 0.61, for 8 % less in all (*simulated*) | ✅ |
| A5 | **Lines of neighbours, in the shortest order**: each device is placed on a map of the network by its round trips to a few others; the planner counts the links between the devices it puts together | k·w | with A7, for 100 large machines spread over the world: +19 to +52 % passes per second depending on the model (*simulated*) | ✅ |
| A6 | **Regions**: a relay near its devices, for 50 at least and 500 at most. A device chooses it by pinging the relays | k·w | 1,000 devices on the Earth, 16 relays instead of one: +41 % tokens, and a user's pass takes 340 ms instead of 482 (*simulated*) | 🔬 simulated. One validator can run several relays (F4), but a machine does not choose the nearest yet |
| A7 | **Direct routing**: hidden states go device → device; the validator keeps the session and samples audits | k·w ≈ halved | DeepSeek V4 Pro on 11 cards: 0.47 → 0.20 s per token (*modeled*). A machine whose neighbour cannot be reached goes on through the validator | ✅ between computers of one network; 🔜 between cities |
| A8 | **Local groups**: devices on one LAN form one stage, **tensor parallel inside**, pipeline between groups | Σ Aᵢ/Bᵢ ÷ p inside the group | Kimi K3.1 on 19 cards in one room: 0.11 → 0.06 s per token (*modeled*); nothing for DeepSeek V4 on fast cards | 🧭 for owners of several machines |
| A9 | **Per-request line choice** (Helix, Parallax): each request takes the line that should end its answer first: reading its prompt, then its passes with the requests already there | queueing | 1.8 ms to choose among 512 lines; first come, first served when all are full (*measured*) | ✅ |
| A10 | **Placement of a large network.** Helix solves a max-flow; in a star each line is its own flow, so lines are what is searched: by windows of 32 devices of about the same speed, then local repairs | throughput of the whole subnet | 99 % of a search over all the devices at once; 0.4 s per change whatever the size; after 60 changes out of 100 devices, 96 % of a new plan (*measured*) | ✅ |
| A12 | **Each graphics card a machine of its own**: a server connects once for each of its cards, all under one key. As a single machine, its cards would wait for one another; as links of the line, they all compute at once | throughput | two servers of 8 cards on DeepSeek V4 Pro: 7.4 times more passes per second, and 34 % fewer for a user alone; GLM 5.3 5.2 times, Kimi K3.1 7.8 (*calculated*, `scripts/servers.py`) | ✅ tested on simulated cards (`tests/test_cards.py`); no NVIDIA card yet |
| — | Tensor or expert parallelism **across the internet** | — | 2 waits per layer: 7 to 34× slower than A1 (*modeled*) | ❌ |
| — | **Moving layers between devices of a line while it works** (each would hold more than it serves) | max stage time | 1 to 2 % at most (*simulated*) | ❌ |

**Rule for A8** (when tensor parallelism pays): split a layer over p devices when
`t_layer·(1 − 1/p) > 2·w_local`: over a cable (0.3 ms), a layer of Kimi K3.1 pays (1.2 to 1.7 ms), a layer of
DeepSeek V4 Pro on a fast card does not (0.5 ms).

### B. Generating several tokens per wait (decoding)

| ID | Technique | Gain | State |
|---|---|---|---|
| B1 | **Speculative decoding with a second, small model** that drafts for the big one; the line checks its tokens in one pass | needed only by the giants that have no draft layer of their own: H7 | 🔜 H7 |
| B2 | **MTP head**: Qwen3.5 ships a multi-token-prediction block; the last device drafts with it, no extra model. llama.cpp could not take back a refused draft in the recurrent layers: our engine keeps the inputs of the last pass and replays the part that was right | drafts 1 to 3 right 61 % of the time each, 2.2 tokens per pass, and a pass takes 30 % longer; a user's speed ×1.75. DeepSeek V4 and GLM 5.3 have such a block too: H5 | ✅ |
| B3 | **Draft trees** (SpecInfer, SpecExec): check a tree of candidates, not one sequence | +7 % tokens per pass for 30 to 70 % more compute, because a recurrent layer must compute each branch apart (*measured* on our drafts) | ❌ for this family |
| B4 | **Continuous pipelined speculation** (FlowSpec, PipeInfer): while pass j is in the line, the draft already prepares j+1; invalidated work is cancelled | +15 % at most with drafts right 61 % of the time, for a user alone on a line, paid in compute that a full network has not (*modeled*). It grows with better drafts: [Shard](https://github.com/leyten/shard) reports much more with a trained drafter | 🧭 to judge again after H7 |
| B5 | **Model-free drafting** (prompt lookup): copies what followed the same words earlier in the text; the copy extends the drafts of B2, never replaces them (when they differ, MTP is right 65 % of the time, the copy 10 %) | ×2 on a text to edit, +40 % on an extraction, nothing on a story | ✅ |
| B6 | **Adaptive draft length**: before each pass, the number of drafts that makes the most tokens per second on this line, from its measured times and the confidence of each draft. Requests computed together draft together: they go on only while one more round is worth its time for the whole group | 27.6 tok/s for a user alone and 163 for a full network; the best of 35 fixed settings for a full network gives 26.0 and 163, the best for a user alone 26.8 and 140: no fixed length is good at both (*simulated*) | ✅ |
| B7 | **No drafts on a full line of a mixture of experts**: three words cost 1.4 times one in a dense model, but 2.4 times in a mixture of experts, where each wakes its own, and bring 2.1. The planner counts one word per pass there, and the router compares what drafts bring with the time they take from the others | DeepSeek V4 Pro on 40 large machines, 2,000 km: 265 → 337 tok/s for a full network; a user alone keeps the drafts, 14.4 tok/s instead of 11.3 (*simulated*) | ✅ |
| — | **Accepting drafts that are only plausible** (typical acceptance, judge decoding) | changes the answers, so audits could not tell a cheat from luck | ❌ |

Speculation never changes the answer of the big model (the check keeps only what it would have
produced), so **audits by replay stay valid**.

### C. The two phases: prompt (prefill) and generation (decode)

Prefill reads the weights once for the whole prompt: **compute** decides. Generation reads the weights of
each token: **memory bandwidth** decides. Devices are not equal at both. *Measured* on Qwen3.5-0.8B ([MEASURES.md](MEASURES.md) §1),
an ARM processor computes 37 FLOP in the time it reads a byte and a laptop's GPU 75: about 10 and 21 requests at once
cost them little more than one.

| ID | Technique | Gain | State |
|---|---|---|---|
| C1 | **Chunked prefill** (Sarathi): the prompt flows in chunks; stage 2 starts on chunk 1 while stage 1 does chunk 2; decodes of other requests are not stalled | first word of a long prompt 24 % sooner on the same line, 45 % on a line of four devices | ✅ |
| C2 | **Phase-aware placement**: a layer costs a device what the passes of this network cost it (a few drafts checked, several requests together), not one token; what its users wait for includes the reading of their question; a request takes its line for its own prompt length | the plan ranks the 65 ways to group the demo devices as the network does (correlation 0.99, *simulated*). A Raspberry Pi writes half as fast as a laptop but reads six times more slowly: before the reading counted, one measured 6 % too fast took the laptop's place in the fast line, and the first word of a long question came after 4.6 s instead of 1.3 (*proven*). On 24 networks drawn at random, the first word of a long question comes 6 % sooner for the same tokens per second (*simulated*) | ✅ |
| C3 | **Disaggregated prefill with sliced state shipping**: a compute-rich device computes the prompt for the whole model, then sends each decode device **only the state of its own layers**, all in parallel | none for a giant that no device holds; for medium models with a few strong devices | 🧭 |
| C4 | **Conversation cache**: a line keeps the state of a finished answer in its free slot; the next question of the conversation goes there and only its new words are read. If a device has forgotten, the line reads all of it again | first word of a follow-up question: 569 → 180 ms (*simulated*) | ✅; a prefix shared by several users (RadixAttention): 🧭 |
| C5 | **Best engine for each phase on each chip**: MLX on Apple chips, llama.cpp elsewhere | MLX +38 % generation on a Mac, llama.cpp 25× MLX on an ARM processor (*measured*) | ❌ taken out on 23 December: each model has to be written for MLX by hand, and an audit compares numbers of one engine. One engine that runs any model is worth more |

**Rule for C3** (ship the state, or prefill in the line): disaggregate when
`Σᵢ FLOP/Fᵢ (line) − FLOP/F_strong > S/U_strong`, S the state of the prompt.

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

The largest open models are all mixtures of experts: a token reads a few of their weights. *Modeled* with
`scripts/split_cost.py`, sizes read from the published files:

| Model | Weighs | A token reads | Cards of 96 GB | Workstations of 512 GB | Between two machines, per token |
|---|---:|---:|---:|---:|---:|
| Kimi K3.1 Pro | 1,560 GB | 135 GB | 19 | 4 | 15 to 67 KB |
| DeepSeek V4 Pro | 865 GB | 38 GB | 11 | 2 | 30 KB |
| GLM 5.3 | 803 GB | 42 GB | 10 | 2 | 6 KB |
| DeepSeek V4.1 Flash | 507 GB, 209 of them on a disk | 12 GB | 5 | 1 | 21 to 34 KB |
| DeepSeek V4 Flash | 160 GB | 10 GB | 2 | 1 | 17 KB |

| ID | Finding / technique | State |
|---|---|---|
| F0 | **Memory decides how many machines a line needs, what a token reads decides its speed**: DeepSeek V4 Pro reads less than GLM 5.3, which is smaller | ✅ |
| F1 | **Serve what a line of strangers can hold and nobody holds alone**: first DeepSeek V4 Pro (11 cards, a draft layer), then Kimi K3.1 Pro | 🔜 real weights, on rented cards |
| F2 | **Attention with a small memory** (DeepSeek V4, Kimi K3.1, Qwen3.5): a conversation takes little room, so a line carries dozens of them | ✅ the engine runs them |
| F3 | **What crosses a cut depends on the place**: the planner knows the size of each cut, and the cuts that a model does not allow | ✅ |
| F4 | **Model menu**: a network serves several models, each on the devices it suits. Machines go where people wait, one set of weights pays them all, and a relay that stops gives its machines back (`blin/relays.py`, `tests/test_relays.py`) | ✅ |
| F6 | **Diffusion language models** (many tokens per pass would divide waits) | ❌ for now: open ones decode under 5 tokens per pass and fall back to left-to-right (*published*); watch |

### G. Reliability and trust

| ID | Technique | State |
|---|---|---|
| G1 | **Resume after a failure**: the request restarts on another line from the tokens already produced | ✅ |
| G9 | **Silent devices noticed in seconds**: a network that freezes closes nothing, so each side pings the other every 2 s and leaves it after 5 s without an answer. Found on the real Mac + Raspberry Pi line, whose link froze for 45 s: the validator held the answer 38 s. On `tests/test_silent.py`, a device frozen mid-answer is left after 5.2 s instead of 38.4, the answer ends in 7.5 s instead of 40.8, and the device serves again 5 s after it wakes up (*measured*) | ✅ |
| G2 | **Audits of a single layer, thanks to commitments** (the idea of TOPLOC, pushed further): with each pass, a machine tells a digest of what it had between its layers, sums for every token and the numbers of one in 8. The layer to check is drawn afterwards: an audit of a machine with 30 layers of DeepSeek V4 Pro reads 14 GB instead of 425 (*counted*); smaller errors show in one layer than in many (*measured*, [MEASURES.md](MEASURES.md) §6) | ✅ |
| G3 | **State replication** for long sessions (KevlarFlow: 20× faster recovery, *published*); cheap with hybrid models (F2) | 🧭 |
| G4 | **Hedged stages**: a slow device's stage is also sent to a spare when it lags beyond its measured time | 🧭 |
| G5 | **Audits by replay, paid only after the check**, for a network of any size: the device checked the longest ago first, one request drawn among all its work since ([INCENTIVE.md](INCENTIVE.md) §4) | ✅ |
| G6 | **Users served in order**: a place given back goes straight to the one who has waited the longest, and validation gives its own places to users. On a full network of 20 devices the longest wait fell from 60 s to 3.3 s (*simulated*) | ✅ |
| G8 | **Users first on every device**: validation keeps the devices busy, but its passes only go in when they should be over before the next pass of a user comes. A user alone on the 6 devices of the demo went from 14.8 to 24.8 tok/s (29.2 with no validation at all), a user alone in a region of 100 devices from 31 to 52; the line still makes 83 to 97 % of what validation alone has it make (*simulated*) | ✅ |
| G7 | **A relay that hands hidden states on without decoding them**: 21,000 hops per second on one core instead of 13,000 (*measured*) | ✅ |

### H. The engine, for models of a trillion weights

llama.cpp computes these models on one machine, for one person. Ours computes a few of their layers for many people at once:
what follows is what had to change for that. Measured on layers of DeepSeek V4 Flash at their true size, 3.6 GB each, on the GPU
of an M5 ([MEASURES.md](MEASURES.md) §12).

| ID | Technique | Gain | State |
|---|---|---|---|
| H1 | **Cut any model, anywhere**: the engine reads the graph of a model and finds what crosses each cut. No architecture is known by name | 150 of the 157 models that llama.cpp can build answer the same, to the last bit, wherever they are cut. Mistral 5, a new architecture, took three lines, twelve days after its release | ✅ |
| H2 | **Whoever is ready, together**: a line holds dozens of conversations, and at a given moment a few of them have a word to compute, never the same ones. llama.cpp computed each separate group of places on its own | 8 conversations out of 16 on two layers: 230 → 19 ms | ✅ |
| H3 | **The long memory of DeepSeek V4 in a ring**: it copied all of the memory of all the places for each word | one word on two layers: 21.7 → 5 ms. A line open to 64 conversations costs no more than one open to 8 (it took 45 ms per layer instead of 2.3) | ✅ |
| H4 | **The right multiplication for hundreds of experts**: with 256 experts or more, a few dozen words almost never share one, and the matrix kernel of Apple's GPUs, made for words that do, loses to the simple one | 10 to 30 % on passes of 32 words | ✅ |
| H5 | **The draft layer of the giants**: DeepSeek V4 and GLM 5.3 come with a layer that guesses the next words. The last machine of a line runs it; the others only compute more words per pass | same words with and without it, same guesses whether the model is cut or not. The makers of drafters publish 3.8 to 5.1 words per pass for GLM 5.3; we count 2.1, what we measure on our small model | ✅ on tiny copies of these models; 🔜 real weights |
| H6 | **Words taken back in models that see through a window** (Gemma, gpt-oss, Ergo): the memory of the window forgot words that a refused guess brings back into sight | was a fault, not a cost: the scores of the next word were off by up to 15 %, now by 0.1 % | ✅ |
| H7 | **Drafters for the models that have no draft layer** (Kimi K3.1, Ergo): DSpark, published by their makers or others, read the last layers only, so they fit on the last machine | 3.9 words per pass for Kimi (*published*). But a pass of five words computes four times what one word does: for one person, 0.39 → 0.18 s per word on 19 cards, 0.22 → 0.18 on 4 workstations, and nothing on a full line (*modeled*) | 🔜 |
| H8 | **A memory that twenty layers share** (DeepSeek V4.1 Flash): the second half of the model reads one memory, so one machine had to hold it all, 148 GB. Now each group of four layers may keep its own copy, and the row of each new word travels with its states. Its table of 209 GB is read on the disk of the first machine | cut in 9 places instead of 5, for 0.6 KB more per word: cards of 96 GB are enough, five of them. The same bits | ✅ checked on a tiny copy of its structure |

## 3. The orchestrator: who does what

Two loops in the validator decide everything, from times measured on real work, never from what a device
announces. The slow one makes the lines (`blin/planner.py`), the fast one runs the requests (`blin/router.py`).

**What is measured.** For each device: the time of a layer, the fixed cost of a hop, its upload, the memory it
lends. Its kind (GPU or CPU) gives the shape of the rest: what four tokens cost next to one, three requests
together next to one, the output head, a draft (`blin/timing.py`, calibrated on a processor and a GPU, and apart for mixtures of
experts, on layers of DeepSeek V4 Flash at their true size). Its place on the network comes from round trips to a few others (A5).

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
two loops for itself, so nothing in the network grows with its size (`scripts/scale.py`, `docs/perf/world.json`,
[ARCHITECTURE.md](ARCHITECTURE.md) §10).

**What it does not do yet**, in the order we would add it: a small model that drafts for the giants without
a draft layer (H7), several passes of one answer in the line at the same time (B4), the machines of one room as one stage (A8).

## 4. Order of work

Done in December 2026, measured after each step ([PERFORMANCE.md](PERFORMANCE.md)): B2, B5, B6 · D1, C1 · E1, C2, the
planner · C4 · A9, A10, audits and users at scale · A5, A7 · H1 to H6, any model by its name · G2 · F4 · A12. Next, by gain for the giants and cost to build:
1. **F1**: a giant with its real weights, on rented cards far from one another.
2. **H7**: drafters for Kimi K3.1.
3. **A6**: a machine and a user choose the nearest relay.
4. **B4, A8, D3, G3, G4** as the network grows.

## 5. Context

Most Bittensor inference subnets have each miner run a whole model on professional GPUs (Chutes,
SN64). IOTA (SN9) splits a model by layers across miners, for training. [Engy (SN53)](https://github.com/hanlinai/engy) is the
closest competitor: its miners serve a whole model from their own GPUs, and its team
[says](https://www.tao.media/is-engy-the-breakout-subnet-bittensor-has-been-waiting-for/) that it ran Kimi K3 at 20 tokens per
second on ten servers of eight RTX 5090s joined by 25 Gb/s Ethernet. In BLIN nobody needs the whole cluster: strangers bring one
machine each and share the model over the internet, which is why the network term dominates this catalogue.

Outside Bittensor, three open-source projects split giants between distant machines: [Lampas](https://github.com/PluralisResearch/lampas)
(DeepSeek V4 Pro on eleven cards in seven countries, 17.8 tokens per second for one person), [Shard](https://github.com/leyten/shard)
(DeepSeek V4 Flash on six cards in four countries, 30 tokens per second, signed receipts) and
[Mesh LLM](https://github.com/Mesh-LLM/mesh-llm). Shard went from 1.9 tokens per second to 30 with direct links, a drafter on the last
machine and several passes in flight: the first two are here, the third is B4. Petals came first; exo, distributed-llama, prima.cpp and
Parallax are for machines of one place or one owner. We found none that pays strangers for each part of a model and checks it by
computing it again.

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
