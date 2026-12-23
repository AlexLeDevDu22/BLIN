# BLIN architecture

**BLIN (Bittensor Lightweight Intelligence Network)** runs the largest open-source LLMs split by layers
across thousands of machines that could not hold them alone: GPU workstations, large desktops, AI mini
PCs, and any smaller machine that wants to help. Each one holds the layers it can afford and runs them
with the fastest runtime for its hardware; validators route requests through chains of miners and pay
them for correct, fast work. [GIANTS.md](GIANTS.md) sizes the goal; what is measured below was measured on
a small model and on the few machines we own.

Inference subnets today (Chutes SN64, Targon SN4) need datacenter GPUs. IOTA (SN9) splits a model
across miners, but for *training*. Petals, exo, prima.cpp and distributed-llama split inference
across machines, but with a single runtime, on trusted networks, without incentives. BLIN brings
layer-split inference to Bittensor and opens it to every machine.

Each claim below is marked **proven** (measured, numbers in [MEASURES.md](MEASURES.md)) or
**designed** (specified, scheduled in the [roadmap](ROADMAP.md)).

---

## 1. The shard protocol: hidden states are the interface — *proven*

A **shard** is `(model, revision, layer range [a, b), engine, quantization)`. It takes token ids
(first shard) or hidden states `[n, d]` (other shards) and returns hidden states, or the top-K
next tokens with their logits (last shard). Nothing else crosses the boundary, so each device
runs the engine with the kernels of its own chip:

| Hardware | Engine | State |
|---|---|---|
| Apple GPUs (Mac Studio to iPhone), processors (x86, ARM) | llama.cpp with our cut | serves on the subnet today, and in every audit |
| NVIDIA and AMD GPUs | the same, with its CUDA, ROCm or Vulkan kernels | same source code; **not run yet**, we own no such card |
| Tests only | PyTorch / transformers, float32 | the numerical reference |

- **One cut for every model** (`engines/llamacpp/llama-blin.cpp`). The code of each architecture stays as its
  authors wrote it: it builds the graph of the whole model. The weights and the caches that other machines hold are
  *ghosts*: they have a shape and take no memory. BLIN then finds, in the graph itself, the fewest numbers per token
  through which everything the first layers pass on to the next ones goes (a minimum cut), and keeps the part of the
  graph this machine computes. Nobody has to describe a model to BLIN: one vector crosses for most models, four for
  DeepSeek V4, the finished blocks of residuals for Kimi K3.1. Where a model cannot be cut, the engine says it and why.
- Weights of other layers are never read from disk, the token table lives only on the first shard and the output head
  only on the last one.
- **The chain is bit-identical to the whole model** (max |Δlogit| = 0), down to one layer per device: on Qwen3.5 over
  prompts and whole answers, and on small models of 149 architectures cut everywhere they can be
  ([MEASURES.md](MEASURES.md), section 12).
- **What crosses has a name.** A device sends only what it made; the hub keeps each part of a pass and gives each device
  the ones its layers read. The validator knows what each range of layers takes and gives, from the model's file alone.
- **Any open model, by its name.** `--model owner/repository/file.gguf` names a file of Hugging Face, in one or in many pieces: that
  is all anyone has to say. The layers, their sizes, the words, the format of a conversation and the token that ends an answer are
  read in the file itself (`blin/weights.py`, `blin/words.py`). The validator fixes its revision, so everyone has the same.
- **A machine downloads the layers it holds, and nothing else.** The rest of the file is a hole on its disk. When the lines change,
  it fetches its new layers while the old ones go on working, and gives back the old ones only if the disk is too small for both.
  A lost connection costs at most 8 MB. `tests/test_weights.py`: 4 layers of 24 take 108 MB of 834, and compute the same bits.
- **1 KB per token per hop.** Hidden states travel as 8-bit integers with one scale for every 32 values
  (1,088 bytes for this model): the same next token as float32 99.3 % of the time (KL 5.8e-4; float16, twice
  as big: 99.0 %, 5.1e-4). Below 8 bits the answers drift, so we stop there.

## 2. Mixtures of experts make giants fit for a line — *proven for the cut and the engine, on layers at their true size*

The largest open models are mixtures of experts: a layer of Kimi K3.1 Pro weighs 17 GB, and a word reads 1.5 GB of it. **Memory
decides how many machines are needed, and each of them has little to compute.** Three things follow for the engine:

- **Conversations are light.** These models compress what they remember (latent or linear attention): a layer of 14 GB needs a few
  MiB for each conversation. A line can carry many of them, and must: the machines wait for the network most of the time.
- **Serving many at once is where the speed is.** llama.cpp lost it on DeepSeek V4: it copied the memory of every conversation at each
  pass, and computed one by one those whose places did not follow each other. Our patch corrects both
  ([OPTIMIZATIONS.md](OPTIMIZATIONS.md), part H).
- **Giants are tested without their weights.** `scripts/giants.py` reads the header of the published files, and leaves holes
  where the weights would be: the layers have their true shape, memory and speed, on a computer that could hold two of them. What
  they compute has no meaning, so answers are checked on small models of the same architectures.

The network serves Qwen3.5-0.8B today, a model small enough for the machines we own; it is a hybrid with linear attention, and small
in memory for the same reason.

## 3. Outbound-only miners: no port to open — *proven*

In standard Bittensor subnets, validators dial miners: every miner needs a public IP and an open
port, which home connections behind carrier NAT and phones on 4G do not have. **BLIN reverses
the direction**: validators publish their endpoint on chain, miners dial out over a WebSocket and
all traffic flows on that connection. A machine behind a home router serves its layers to a
validator on another network with zero configuration. (To receive its work straight from its neighbours, which is faster, it may
open one: section 4.)

The validator itself may sit behind a home router too: it opens a tunnel (`--public-url`) and writes that
https address on chain, signed by its hotkey, as a commitment (`blin:https://…`). The standard endpoint
record only takes an IP address. Miners and phones read the commitment first. Everything a phone or a
dashboard receives live goes over WebSockets, because free tunnels hold back server-sent events.

### Clients that anybody can install

Large machines run the miner of this repository. For a test, two clients join without a wallet: an app for iPhone and Mac (`ios/`), and
`blin` in a terminal for Linux and macOS ([blin/client.py](../blin/client.py)). They are miners like the others, with three differences:

- **Their key is ed25519**, made on the device and kept there. The validator remembers which hotkeys are such clients and requires that
  scheme from them; it never believes the scheme a request declares.
- **They do not pay to register.** They ask the validator for a place (`/api/join`, signed); on the test network a sponsor wallet that
  holds only test TAO registers them, at most 20 an hour.
- **The app downloads only its layers.** The validator announces the layers before it changes any line (`fetch`); the app reads the
  table of the model file, then requests just the byte ranges of those layers. The lines go on working meanwhile. The terminal client
  still downloads the whole file first.

iOS stops an app in the background, so a phone serves while the app is on screen and leaves cleanly when it is not: its line is planned
again, and the answers in progress go on elsewhere (section 5). Every client opens with a notice: this is a demo on the test subnet, its
questions are generated, it is not stable yet, and there is nothing to earn. They show their work, speed, rewards and rank, from
`/api/state?me=HOTKEY`, about 10 kB however many devices there are; what users ask is left out.

## 4. The validator is the router — *proven*

It chooses the line of each request, sends it the words, and receives the result of each pass. By default every hop goes through it:
miner → validator → next miner. This costs two network legs per shard instead of one, and buys three things:

1. **Verification for free**: the validator sees every activation entering and leaving every
   shard, so it can recompute any shard after the request (section 7).
2. **Live measurements**: the time of each hop, on the validator's own clock.
3. **Instant re-routing**: when a miner drops mid-answer, the request goes on on another line from
   the tokens already generated (measured: a machine unplugged after 13 tokens, 160 tokens delivered). A miner
   can also go silent without leaving, when its network freezes: each side pings the other every 2 s and
   leaves it after 5 s of silence (a frozen device held an answer 38 s before; `tests/test_silent.py`).

The relay is cheap: it hands hidden states from one miner to the next as they came, without decoding them.
One process relays 18,000 to 21,000 hops per second on one core of a MacBook Air, the work of about 575
devices at full load; choosing a line among 512 takes 1.8 ms. Section 10 says what that means for a network
of any size.

**Clients speak the language of OpenAI's API**, which most programs already know: they only need the validator's
address ([blin/api.py](../blin/api.py)). `GET /v1/models` and `POST /v1/chat/completions`, streamed or not, with
conversations, `temperature`, `top_p`, `seed`, `stop` and `max_tokens`. What this network cannot follow (tools, images,
several answers at once) is refused with a reason, never ignored in silence. An answer stops as soon as the one who asked
leaves. Each client, known by its address, has 8 answers at once at most, and 12,000 tokens then 50 per second
(`tests/test_api.py`).

`POST /v1/systemone` answers questions whose answer is a choice, in the format that llama.cpp and vLLM share. Each question is
one pass through the line: the last machine returns the scores of the 20 likeliest next words, and the validator reads the
probability of each choice there. Its layers are audited like those of any request. On 12 easy questions, the small test
model cut in three gave the same 12 choices as the whole model, 11 of them right.

**What people ask is not for everyone.** The public page and the live feed say that someone asks, not what. The machines of
the line are not told who asks, but they can read what: the first one receives the words, and the numbers that the others
compute can be turned back into words. So BLIN is not for confidential text.

### Direct links between the machines of a line — *built, checked between processes and in simulation*

Over the internet the way between two machines is the scarce resource, so a machine that opens a port (`--port`) receives the states
straight from the one before it ([blin/links.py](../blin/links.py)). The trip becomes validator → 1 → 2 → 3 → validator.

- **The validator introduces them**: it gives both the same secret, and the first calls the second. States travel encrypted and
  authenticated (XChaCha20-Poly1305). A machine that opens no port goes on through the validator, on the same line.
- **Audits still work.** Each machine says the digest of what it received and of what it sent, so the two ends of a link must agree. When
  the validator draws a request, it asks for the states themselves, and they must match the digest. If the two disagree, neither is
  believed: the link is closed and the validator carries their states again.
- **A beat keeps a link fast.** After a pause, TCP forgets how fast a connection may go, and starts again with a few kilobytes: 30 KB took
  two round trips instead of one. A small message every 0.1 s keeps the memory of it ([MEASURES.md](MEASURES.md), section 13).
- **Where machines are.** Each one measures its round trip to a few others and to the validator, which places it in a space where distances are
  round trips. The planner makes lines of neighbours, and orders them so that the whole way is short.

Limits: a machine with a port shows its address to its neighbours, and to up to 16 machines that measure their round trip to it.
States on their way in a link that freezes cost one time-out. The phone app does not take part. We have not run direct links between
machines in different cities yet.

## 5. Capability-aware planning, pipelined lines — *proven*

- **Measured, not declared.** When a device joins, the validator times it on 1 then up to 8 layers:
  a cost per layer and a fixed cost per hop (network, engine). Then it times every decode hop that
  had nothing queued ahead of it: its layers cost what the device computed, never less than that
  first measurement, and the rest of the hop is a cost per hop (charged per layer, the validator's
  own overhead made a 4-layer device look 8 times slower). A device can look slower than it is,
  never faster. When passes wait in line at a device, the time between two of its answers is what a pass really takes it,
  whatever it says: one that gets slower under load shows there. A line that loses a fifth of the speed its plan
  promised, for 10 s, is cut again, and the speed of a device that leaves is remembered for an hour.
- **Lines carry several requests at once.** A line is a full copy of the model spread over a few
  devices. Every shard holds 8 to 64 sequence slots (llama.cpp `n_seq_max`, 1,024 tokens each, bit-exact:
  `tests/test_pipeline.py`), as many as its line has memory for, so that many requests ride the line
  together, like an assembly line. A full line makes a pass every `c = max stage` ms, not every
  `L = Σ stages + hops` ms: network time overlaps with computing.
- **Passes that wait for the same device are computed together** (batching): the weights are read from
  memory once for all of them. A device groups the passes that cost less together than apart, from its
  measured times, and takes turns between them and the pieces of a long prompt.
- **Balanced lines.** Every device of a line gets as many layers as it computes in the same time, cut only where the model can
  be cut, layer by layer: those of a large model go from 2 to 17 GB. Who shares a line with whom is chosen for the capacity of
  the network and for the speed its users see, the reading of their question included: fast devices together make an express
  line. The planner (`blin/planner.py`) tries thousands of groupings; on the demo network it finds the best of all 203.
- **Traffic.** Validation requests keep every line at its depth `min(slots − 1, ⌈L / c⌉)`; a user request
  takes the line that should end its answer first. Users go first: validation passes only fill the time they leave
  on each device, and validation gives its places to them. When users hold all the places, the next ones wait in order:
  a place given back goes straight to the first of them. Why this makes each device earn its own speed is in
  [INCENTIVE.md](INCENTIVE.md) §2–3.
- **A conversation goes on where it was.** A finished answer stays in the memory of its line, for 10 minutes
  or until the place is needed, and the next question of the same conversation goes to that line: its devices
  only read what is new. If one of them has forgotten, the line reads everything again (`tests/test_cache.py`).
- The **output head** (the projection onto the 248k-word vocabulary, and the drafts of section 6) is a unit
  of work of its own: it costs as much as about sixteen layers of the 0.8B model.
- The validator replans at once when a line breaks (a device leaves, fails or is banned): that line is made again, and the
  others stay as they are, unless making them all again is worth 25 % more. A device
  that joins is placed if the plan gains at least 10 %, and a replan for the gain alone (25 %)
  happens at most every 5 minutes: each move costs a reload.
- **A device that leaves is replaced, not planned around.** One without work takes exactly the layers it held, and the others of
  the line load nothing. Beyond 16 devices, the network is planned a few lines at a time, among devices of about the same
  speed, and one group of lines, each in its turn, is drawn again if that brings 10 %. A change takes 0.12 s to plan for a
  hundred devices; when 30 of them leave and 30 others join, 5 of those that stay load other layers, and after four such storms
  the plan is still worth 96 % of a new one (`tests/test_planner.py`).
- **Answers move, they are not lost.** When the lines change or a device disappears, the requests in
  progress stop at the next token and go on, from the words already made, on another line. Each line is
  credited for the tokens it made, and each part is audited on its own. An answer can lose any number of devices as
  long as each line adds a word to it (`tests/test_move.py`).

## 6. Latency is the enemy: speculative decoding across the pipeline — *proven*

Each hop adds network latency to every token. DeepSeek V4, GLM 5.3 and Qwen3.5 ship a native **multi-token prediction
(MTP)** layer: the last shard drafts *k* tokens, and the whole chain checks them in one pass. That pass waits for the network
once: the wait per token is divided by the number of accepted tokens. Its computing is not: on a layer of a giant, three words take
2.6 times what one takes, because each goes through its own experts ([MEASURES.md](MEASURES.md) §12). So drafts are for the lines
that wait, and the length of each draft follows what the line measures. Kimi K3.1 has no such layer; the small models published to draft for it do not run in our
engine yet ([OPTIMIZATIONS.md](OPTIMIZATIONS.md), H7).

- **One pass carries the last token and the drafts behind it.** The last device says how many were right and
  proposes the next ones; the validator redoes that choice from the scores, so a wrong or dishonest draft
  only costs speed, never changes the answer.
- **Refused drafts are taken back.** Some layers cannot be rewound (the recurrent ones of Qwen3.5, a memory that sees through a
  window), so our engine keeps what the last pass wrote over, or its inputs, and replays the part that was right (`blin_engine.cpp`).
- **Prompt lookup** extends the drafts with a copy of what followed the same words earlier in the text: an
  edited or quoted passage comes out many tokens at a time.
- **The length adapts to each line**: the router compares, before every pass, the tokens it can expect from
  one more draft and the time it costs on that line. Requests computed together draft together, so the last device
  starts one more round only if it is worth its time for all of them.

What each of them brings on the small model is measured in [PERFORMANCE.md](PERFORMANCE.md).

## 7. Verification — *proven*

- **Same engine on the same kind of device: bit-exact.** Splitting does not change a single bit,
  so a validator with the same kind of device can recompute a miner's layers on recorded inputs and
  require an exact match.
- **Across devices: a measured tolerance.** The same 4-bit layers give slightly different numbers
  on different chips, because each uses its own optimized kernels: 1.2 % relative difference after
  8 layers between the M5 GPU, the M5 CPU and the Raspberry Pi 5, with 99.0–99.7 % of next tokens
  identical. The tolerance comes from these measurements, not from a guess.
- **Audit by replay.** The validator takes the miner whose last audit is the oldest, draws one request among
  all it has worked on since, and recomputes its layers on the recorded inputs, on its own CPU: in one go for
  the whole text, with one copy of the model that switches from a range of layers to another. Pay waits for
  that audit. New devices must pass 3 in a row before they serve users. A failed audit wipes the miner's score
  and bans it for 10 minutes, twice as long each time.
- **Weights a little too light are found by the shape of their errors.** 6-bit weights are no further off than an honest
  GPU, but they push every token the same way, while a chip rounds each token its own way. The auditor measures what the
  errors of a text have in common.
- **Paid by the work, never more than the speed proved.** The audits of the speed test and the validator's own clock say how many
  passes a line can make: an answer known by heart earns nothing more.
- **The memory of the network survives its validator.** Scores, failures and bans are saved (`.localnet/scores-<netuid>.json`).
  When nobody earns anything, the weight on chain goes to the owner of the subnet, which burns it.

Every threshold, every attack we know, its defense and its automatic test: [INCENTIVE.md](INCENTIVE.md) §4 to §6.

## 8. Who can do what

| Role | Needs | Machines | State |
|---|---|---|---|
| Hold layers of a giant | memory for one layer and more: 4 to 17 GB each | 512 GB workstations, 96 GB graphics cards, 128 GB AI mini PCs, gaming PCs for the lighter ones | the network's reason to be |
| Hold the end of the model | its layers, the output head, and the drafts | the machine nearest to the validator, with a fast memory | built |
| Hold layers of a small model | a few hundred MB | anything, down to a phone | what the test network does |
| Audit | the weights of the layers it checks, on disk, and a processor | the validator | built |

## 9. Quality: a line pays for the precision — *proven on 0.8B*

Against the full-precision model, 8-bit weights agree on **99.0 %** of next tokens (KL 0.0005); 4-bit weights only 84.9 % (llama.cpp
Q4_0). One machine has to squeeze a model until it fits. A line adds machines instead: we count giants in the
precision their authors publish them in.

## 10. A network of any size: regions — *one region proven, the Earth simulated*

![A million devices on the Earth, in 2,097 regions](perf/world.jpg)

Nothing in BLIN should grow with the size of the network. So a large network is cut into **regions**: each has one
relay, near its devices, and runs the planner, the lines, the audits and the queue of its users for itself.

**How big.** One relay process carries about 575 devices on one core (section 4) and audits 500 devices every two minutes
on two: a region has 500 devices at most. It is cut again while its devices are more than 500 km from their
relay on average and 50 remain on each side, because the round trip to the relay is what a line waits for. A thousand
devices spread over the Earth:

| Devices per relay | Round trip to the relay | Tokens per second, next to one relay | A pass for a user, network full | A pass for a user alone |
|---:|---:|---:|---:|---:|
| 1,000 (one relay for all) | 101 ms | 100 % | 482 ms | 90 ms |
| 250 | 55 ms | 131 % | 373 ms | 63 ms |
| **62** | **39 ms** | **141 %** | **340 ms** | **59 ms** |
| 16 | 33 ms | 142 % | 335 ms | 79 ms |

Smaller regions gain nothing more: they have too few devices of the same speed to make good lines, and a user alone loses.

**What is real code and what is simulated.** `scripts/scale.py region` runs the validator's own code (measuring the
devices, planning, moving layers, relaying, queue, audits) on a virtual clock, with up to 488 devices whose passes last the
times measured on a Raspberry Pi 5 and an M5. `scripts/scale.py world` places the devices where people live and has
each region planned by the real planner; what a region then produces is taken from the first command. The kinds of
devices and where they are is our assumption.

One region, run by the validator's own code (the users are on all the places, or on 80 % of them; they wait for their
answer, then ask again; 1 to 2 minutes are counted):

| Devices | Places taken | Lines | Users at once | Tokens per second | Per user | First word | Devices at work | Last audit of a device (median) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 20 | 100 % | 8 | 102 | 461 | 8.5 | 0.82 s | 100 % | 11 s ago |
| 100 | 80 % | 37 | 443 | 2,458 | 6.3 | 0.74 s | 100 % | 15 s |
| 100 | 100 % | 36 | 555 | 2,573 | 5.9 | 0.82 s | 100 % | 14 s |
| 100, one leaves and one joins every 20 s | 80 % | 38 | 433 | 2,227 | 6.5 | 0.74 s | 100 % | 15 s |
| 100, every 5 s (mean of three runs) | 80 % | 35 | 437 | 1,965 | 6.5 | 0.88 s | 93 % | 16 s |
| 300 | 80 % | 115 | 1,401 | 8,822 | 7.2 | 0.65 s | 100 % | 38 s |
| **488, the region of Seattle** | 100 % | 193 | 2,946 | **14,887** | 6.9 | 0.70 s | 100 % | 58 s |
| the same, with a single user | – | 191 | 1 | 62 | **74.0** | 0.13 s | 100 % | 59 s |

- **No answer was lost** in any of these runs: 23,957 answers. With a device that leaves every 5 seconds, 576 answers of
  5,518 went on elsewhere from the words already written.
- **A larger network is not slower for its users**: each gets 6 to 8 tokens per second when every place is taken, whether
  there are 20 devices or 488. An empty one is ten times faster, because a user alone gets its best line.
- **A network takes time to form**: 100 devices are all measured, planned and proven by three audits after two and a half
  minutes, 300 after nearly eight. Devices that join later do not stop the others.

The whole Earth, planned region by region (32 regions drawn at random stand for the others in the three largest networks).
The tokens per second come from the number of passes the planner promises, times what the regions above made of that promise:

| Devices | Relays | Round trip to the relay | Users at once | Tokens per second | Per user, every place taken | A user alone |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 2 | 77 ms | 569 | 2,402 | 5.1 | 21.1 |
| 1,000 | 16 | 39 ms | 5,914 | 29,439 | 6.3 | 35.7 |
| 10,000 | 73 | 32 ms | 58,729 | 297,305 | 6.3 | 43.1 |
| 100,000 | 301 | 27 ms | 591,634 | 2,947,826 | 6.3 | 52.9 |
| **1,000,000** | **2,097** | 26 ms | **5,912,970** | **29,368,816** | 6.2 | 56.7 |

From a thousand devices to a million, a user gets the same speed when the network is full, and more when it is not: the
relays come closer.

**What is missing to run it for real.** A subnet has 256 places (UIDs), so a large network needs pools: one hotkey for
several devices. And regions need either one validator with a relay per region, which adds up the scores, or validators
that check each other's records ([INCENTIVE.md](INCENTIVE.md) §7). Today a device joins the validator with the most
stake, not the nearest: with separate validators, consensus would clip the pay of a device that only one
small validator has measured.

---

## Code map

| Path | What |
|---|---|
| `engines/llamacpp/` | llama.cpp patch (layer ranges), `blin-shard` helper, CMake project |
| `scripts/build_engine.sh` | clones llama.cpp at a pinned commit, applies the patch, builds `blin-shard` (Metal on macOS, native CPU elsewhere) |
| `blin/engines.py` | a shard, and what a model costs and needs, layer by layer |
| `blin/weights.py` | any open model by its name: downloads the layers a machine holds, and nothing else |
| `blin/words.py` | text to tokens and back, and the format of a conversation, from the model's own file |
| `blin/wire.py` | binary frames between validator and miners |
| `blin/worker.py` | the miner's side: holds a shard, dials the validator, answers `forward` |
| `blin/links.py` | direct links between the machines of a line, and the round trips that place them on the network |
| `blin/miner.py` | the miner: finds the validator on chain, signs its connection with its hotkey |
| `blin/client.py`, `scripts/install.sh` | the test client for Linux and macOS (`blin`), and its one-line installer |
| `blin/router.py` | lines of miners, generation, failover, per-hop measurements |
| `blin/api.py` | the format of OpenAI's API, and the limits of each client |
| `blin/planner.py` | measured speed model, plans the lines |
| `blin/timing.py`, `blin/calibration/`, `scripts/calibrate.py` | how long a pass takes a device, from times measured on a processor, on a GPU, and on layers of a giant at their true size |
| `blin/audit.py`, `scripts/calibrate_audit.py` | audit by replay on the validator's CPU, and what its thresholds let pass |
| `blin/validator.py` | the validator: authentication, probation, scores, weights on chain, dashboard API |
| `blin/static/` | the live dashboard, and `models.json`, the library of models shared with the app |
| `blin/devices.py` | registers your devices, and the phones that join, on the testnet subnet |
| `blin/lab.py`, `scripts/engine_host.py` | the simulation's controls, and the Mac's GPU lent to its devices |
| `engines/llamacpp/blin_engine.*` | the engine as a C library, for the app and for `blin-shard` |
| `ios/` | the app for iPhone and Mac (SwiftUI); `scripts/build_engine_ios.sh` builds its engine |
| `scripts/testnet.sh`, `scripts/testnet_log.py` | starts the real network on the testnet subnet; `day` makes devices leave, cheat and come back, and a line a minute keeps the weights |
| `docker/`, `scripts/demo.sh` | the Docker simulation: local chain, validator, 6 simulated devices |
| `scripts/bench_network.py` | measures a running network: speed for one user, for a full network, first word |
| `scripts/bench.py` | the same measures on a virtual clock: the real router, devices that take the measured times |
| `scripts/scale.py`, `scripts/cities.txt` | a region of machines that serve a giant on the virtual clock, and the whole Earth |
| `scripts/giants.py`, `scripts/giants.json` | the giants at their true size, from the header of their files: what each layer weighs, reads and passes on |
| `site/` | the website: `giants.js` is the cost model of the giant models ([GIANTS.md](GIANTS.md)), `world.js` the 3D world, `site.js` the page |
| `scripts/localnet_setup.sh`, `scripts/pow_register.py` | local chain, subnet and neurons |
| `scripts/snipe_subnet.py` | creates the testnet subnet at the first block of a creation window |
| `tests/test_reference.py` | the reference test (exact split, wire precision, faithfulness of the weights) |
| `tests/test_audit.py`, `tests/test_draw.py` | audits catch cheats; who is audited, and when |
| `tests/test_attacks.py` | the attacks of [INCENTIVE.md](INCENTIVE.md) §5 that the others do not cover, and that each of them has a test |
| `tests/test_api.py` | the format of OpenAI's API, the limits of each client, those who leave before the end |
| `tests/test_planner.py`, `tests/test_assign.py`, `tests/test_move.py` | lines fit their devices; devices change layers; answers move, and users wait in order |
| `tests/test_speculation.py`, `tests/test_drafts.py`, `tests/test_cache.py` | speculation and the cache never change an answer |
| `tests/test_join.py` | phones that join, refusals, and who may command a validator |
| `tests/test_subnet.py` | end to end on the Docker demo: answers, unplugged device, cheater |
| `tests/test_links.py` | direct links: the same answers, audits that still catch cheats, a link that breaks |
| `tests/test_weights.py`, `tests/test_words.py` | partial downloads against a stand-in for Hugging Face; the same tokens as its makers' tokenizer |
| `tests/test_architectures.py` | every architecture of llama.cpp cut everywhere, lines with audits, and many conversations at once |
| `tests/test_silent.py` | a device that goes silent mid-answer is left within seconds, and comes back by itself |
| `tests/test_site.py` | the website and GIANTS.md say what the cost model gives, and quote measures that exist |
| `scripts/pipeline_bench.py`, `scripts/chip_gap.py` | the measurements of [MEASURES.md](MEASURES.md) |
