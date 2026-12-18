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
| iPhone GPU | the same llama.cpp engine, inside the BLIN app (`ios/`) | the same numbers as every other device, so the same audit |
| Browsers (planned) | WebGPU (onnxruntime-web / transformers.js) | runs without installing anything |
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

The validator itself may sit behind a home router too: it opens a tunnel (`--public-url`) and writes that
https address on chain, signed by its hotkey, as a commitment (`blin:https://…`). The standard endpoint
record only takes an IP address. Miners and phones read the commitment first. Everything a phone or a
dashboard receives live goes over WebSockets, because free tunnels hold back server-sent events.

### Phones

The iPhone app is a miner like the others, with three differences:

- **Its key is ed25519**, made on the phone and kept in its Keychain: Apple ships that signature scheme, not
  Bittensor's default sr25519. The validator remembers which hotkeys are phones and requires that scheme from
  them; it never believes the scheme a request declares.
- **It does not pay to register.** The app asks the validator for a place (`/api/join`, signed); on the test
  network a sponsor wallet that holds only test TAO registers it, at most 20 phones an hour.
- **It downloads only its layers.** The validator announces the layers before it changes any line (`fetch`);
  the phone reads the table of the model file, then requests just the byte ranges of those layers. The lines
  go on working meanwhile.

iOS stops an app in the background, so a phone serves while the app is on screen and leaves cleanly when it
is not: its line is planned again, and the answers in progress go on elsewhere (section 5).

The same code builds a native Mac app (target `BLINMac`, Apple silicon): a wide window with the device on the left and the network or Ask on the right. It names itself after the chip. Every app and client opens with a notice: this is a demo on the test subnet, its questions are generated, it is not stable yet, and there is nothing to earn. Linux and
macOS computers have a terminal client, `blin` ([blin/client.py](../blin/client.py)), that joins the same way:
its own ed25519 key in `~/.config/blin`, a place asked with `/api/join`, no wallet. It downloads the model
file before it connects (the validator does not wait for a download), then serves as a miner and shows what
the app shows: its state, its layers, tokens computed, audits passed, test points, and the lines of the
network. `blin --plain` prints the same as log lines, for a Raspberry Pi over SSH.

## 4. The validator is the router (star topology) — *proven*

Every hop goes through the validator: miner → validator → next miner. This costs two network legs
per shard instead of one, and buys three things:

1. **Verification for free**: the validator sees every activation entering and leaving every
   shard, so it can recompute any shard after the request (section 7).
2. **Live measurements**: the time of each hop, on the validator's own clock.
3. **Instant re-routing**: when a miner drops mid-answer, the request goes on on another line from
   the tokens already generated (measured: phone unplugged after 13 tokens, 160 tokens delivered).

A chain mode (miner → miner with signed activation receipts) is designed for groups of miners on
the same low-latency network.

## 5. Capability-aware planning, pipelined lines — *proven*

- **Measured, not declared.** When a device joins, the validator times it on 1 then up to 8 layers:
  a cost per layer and a fixed cost per hop (network, engine). Then it times every decode hop that
  had nothing queued ahead of it: its layers cost what the device computed, never less than that
  first measurement, and the rest of the hop is a cost per hop (charged per layer, the validator's
  own overhead made a 4-layer device look 8 times slower). A device can look slower than it is,
  never faster.
- **Lines carry several requests at once.** A line is a full copy of the model spread over a few
  devices. Every shard holds 6 sequence slots (llama.cpp `n_seq_max`, 1 024 tokens each, bit-exact:
  `tests/test_pipeline.py`), so up to 6 requests ride a line together, like an assembly line. A full
  line makes a token every `c = max stage` ms, not every `L = Σ stages + hops` ms: network time
  overlaps with computing.
- **Balanced lines (water-filling).** Every device of a line gets as many layers as it computes in
  the same stage time; the planner (`blin/planner.py`) searches the smallest such time that holds
  the model, for every choice of token-table and head holders. Lines are formed by speed tiers
  (whole-model devices alone, the others grouped by speed, leftovers join the line they speed up
  most), and the plan with the most tokens per second in total wins. On the demo network it equals
  the best of all 203 groupings, and every device is busy 78–96 % of the time instead of 0–44 %.
- **Traffic.** Validation requests keep every line at its depth `min(5, ⌈L / c⌉)`; a user request
  takes the line that will make its tokens soonest, on a slot validation never uses. Why this makes
  each device earn its own speed is in [INCENTIVE.md](INCENTIVE.md) §2–3.
- The **output head** (the projection onto the 248k-word vocabulary) is a unit of work of its own:
  it costs as much as about ten layers of the 0.8B model.
- The validator replans at once when a line breaks (a device leaves, fails or is banned). A device
  that joins is placed if the plan gains at least 10 %, and a replan for the gain alone (25 %)
  happens at most every 5 minutes: each move costs a reload. Designed for Jan 12: local repairs instead of
  global replans.
- **Answers move, they are not lost.** When the lines change or a device disappears, the requests in
  progress stop at the next token and go on, from the words already made, on another line. Each line is
  credited for the tokens it made, and each part is audited on its own (`tests/test_move.py`).

## 6. Latency is the enemy: speculative decoding across the pipeline — *designed*

Each hop adds network latency to every token. Qwen3.5 ships a native **multi-token prediction
(MTP)** head: the last shard drafts *k* tokens, and the whole chain checks them in one pass. Small
devices are limited by memory bandwidth, not compute, so checking *k* tokens costs about the same
as computing one: the network cost per token is divided by the number of accepted tokens.

## 7. Verification — *proven*

- **Same engine on the same kind of device: bit-exact.** Splitting does not change a single bit,
  so a validator with the same kind of device can recompute a miner's layers on recorded inputs and
  require an exact match.
- **Across devices: a measured tolerance.** The same 4-bit layers give slightly different numbers
  on different chips, because each uses its own optimized kernels: 1.2 % relative difference after
  8 layers between the M5 GPU, the M5 CPU and the Raspberry Pi 5, with 99.0–99.7 % of next tokens
  identical. The tolerance comes from these measurements, not from a guess.
- **Audit by replay.** After a request, the validator draws a miner of the line and recomputes
  its layers on the recorded inputs, on its own CPU. New devices are audited on every request until
  they pass 3 in a row, and only then serve users. A failed audit wipes the miner's score and bans
  it for 10 minutes. Thresholds, attacks and defenses: [INCENTIVE.md](INCENTIVE.md).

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
| `blin/wire.py` | binary frames between validator and miners |
| `blin/worker.py` | the miner's side: holds a shard, dials the validator, answers `forward` |
| `blin/miner.py` | the miner: finds the validator on chain, signs its connection with its hotkey |
| `blin/client.py`, `scripts/install.sh` | the test client for Linux and macOS (`blin`), and its one-line installer |
| `blin/router.py` | lines of miners, generation, failover, per-hop measurements |
| `blin/planner.py` | measured speed model, plans the lines |
| `blin/audit.py` | audit by replay on the validator's CPU |
| `blin/validator.py` | the validator: authentication, probation, scores, weights on chain, dashboard API |
| `blin/static/` | the live dashboard, and `models.json`, the library of models shared with the app |
| `blin/devices.py` | registers your devices, and the phones that join, on the testnet subnet |
| `blin/lab.py`, `scripts/engine_host.py` | the simulation's controls, and the Mac's GPU lent to its devices |
| `engines/llamacpp/blin_engine.*` | the engine as a C library, for the app and for `blin-shard` |
| `ios/` | the app for iPhone and Mac (SwiftUI); `scripts/build_engine_ios.sh` builds its engine |
| `scripts/testnet.sh` | starts the real network on the testnet subnet |
| `docker/`, `scripts/demo.sh` | the Docker simulation: local chain, validator, 6 simulated devices |
| `scripts/localnet_setup.sh`, `scripts/pow_register.py` | local chain, subnet and neurons |
| `scripts/snipe_subnet.py` | creates the testnet subnet at the first block of a creation window |
| `tests/test_reference.py` | the reference test (exact split, wire precision, mixed engines) |
| `tests/test_audit.py`, `tests/test_planner.py` | audits catch cheats; lines fit their devices |
| `tests/test_join.py` | phones that join, refusals, and who may command a validator |
| `tests/test_subnet.py` | end to end on the Docker demo: answers, unplugged device, cheater |
| `scripts/pipeline_bench.py`, `scripts/chip_gap.py` | the measurements of [MEASURES.md](MEASURES.md) |
