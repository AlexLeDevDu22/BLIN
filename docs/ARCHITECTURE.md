# BLIN architecture

**BLIN (Bittensor Lightweight Intelligence Network)** runs the largest open-source LLMs split by layers across thousands of machines that could not hold them alone. Each one holds the
layers it can and runs them with the fastest kernels for its hardware. All the validators organise them together, send questions on their lines, and pay them for work that they checked.

## 1. The shard: hidden states are the interface

A **shard** is `(model, revision, layer range [a, b), engine, quantization)`. It takes token ids (first shard) or hidden states (other shards) and returns hidden states, or the top-K
next tokens with their logits (last shard). Nothing else crosses the boundary, so each machine runs the engine with the kernels of its own chip: Apple GPUs, NVIDIA GPUs (CUDA), AMD GPUs (ROCm), x86 and ARM
processors. The build picks the right one by itself (`scripts/build_engine.sh`).

- **One cut for every model** (`engines/llamacpp/llama-blin.cpp`). The code of each architecture stays as its
  authors wrote it: it builds the graph of the whole model. The weights and the caches that other machines hold are
  *ghosts*: they have a shape and take no memory. BLIN then finds, in the graph itself, the fewest numbers per token
  through which everything the first layers pass on to the next ones goes (a minimum cut), and keeps the part of the
  graph this machine computes. Nobody has to describe a model to BLIN: one vector crosses for most models, four for
  DeepSeek V4, the finished blocks of residuals for Kimi K3.1.
- **The chain is bit-identical to the whole model** (max |Δlogit| = 0), down to one layer per machine: on Qwen3.5 over prompts and whole answers, and on small models of 150 kinds cut everywhere they can be.
- **Any open model, by its name.** `--model owner/repository/file.gguf` names a file of Hugging Face. The layers, their sizes, the words, the format of a conversation and the token that ends an answer are
  read in the file itself. The revision is fixed, so everyone has the same.
- **A machine downloads the layers it holds, and nothing else.** The rest of the file is a hole on its disk. When the lines change, it fetches its new layers while the old ones go on working.
- **1 KB per token per hop** for a small model, 4 to 37 KB for a giant. Hidden states travel as 8-bit integers with one scale for every 32 values: the same next token as float32 99.3 % of the time.

## 2. Mixtures of experts make giants fit for a line

The largest open models are mixtures of experts: a layer of Kimi K3.1 Pro weighs 17 GB, and a word reads 1.5 GB of it. **Memory decides how many machines are needed, and each of them has little to compute.**

- **Conversations are light.** These models compress what they remember: a layer of 14 GB needs a few MiB for each conversation. A line can carry many of them, and must: the machines wait for the network most of the time.
- **Serving many at once is where the speed is.** llama.cpp lost it on DeepSeek V4: our patch corrects it ([OPTIMIZATIONS.md](OPTIMIZATIONS.md)).
- **Giants are tested at their true size.** `scripts/giants.py` reads the header of the published files, and leaves holes where the weights would be: the layers have their true shape, memory and speed.

## 3. Outbound-only miners: no port to open

In standard Bittensor subnets, validators dial miners: every miner needs a public IP and an open port. **BLIN reverses the direction**: validators publish their address on chain, signed by their hotkey, miners dial out over a WebSocket and
all traffic flows on that connection. A machine behind a home router serves its layers with zero configuration.

**Clients that anybody can install.** An app for iPhone and Mac (`ios/`), and `blin` in a terminal for Linux and macOS. They need no wallet: their key is made on the machine and kept there, and a sponsor wallet registers them on the test network.

## 4. No validator runs the network: all of them do

Every machine is connected to every validator. The validators are connected to one another, and **all of them run the same algorithm** (`blin/council.py`):

```mermaid
flowchart TB
    subgraph council [The council: the same algorithm in each, two thirds of the stake decide]
        V1[Validator] <--> V2[Validator]
        V2 <--> V3[Validator]
        V1 <--> V3
    end
    U1[Users] --> V1
    U2[Users] --> V2
    U3[Users] --> V3
    council -- "orders signed by two thirds of the stake" --> L1[A line of machines]
    council --> L2[Another line]
    V1 & V2 & V3 -- "their own weights" --> C[(Bittensor)]
```

1. **See.** Each validator measures the machines by itself, and signs what it saw: speed, memory, distance, who cheated, what users ask for.
2. **Compute.** A pure function of these signed facts, `decide`, gives the plan, the same to the last bit on every computer: measures are medians by stake, rounded to four figures, and draws come from the hash of a block.
3. **Vote.** Each one signs the digest of the plan that it computed itself. Two thirds of the stake make it valid. Rounds are counted by the clock, so those who were cut off vote with the others again at once.
4. **Obey.** A machine receives its part of the plan with these signatures and a Merkle proof, 1 to 4 KB. It checks them itself, against the stakes that it reads on chain, and refuses anything else, even from the largest validator.

**Each validator has its own places on every line**, one at least, then by stake. It serves its own users there, chooses their lines, and audits what it asked for. The machines compute together what comes from all of them.

**What happens when one stops.** Its connections close, and nothing else: the answers of the others go on, on the same lines. If the largest one stops, the next decision is proposed by another. If more than a third of the stake is away, the
lines go on as they were last decided, and who has been away for 10 minutes no longer counts. When it comes back, it catches up.

**The models too are decided by the vote.** The catalogue ([MODELS.md](MODELS.md)) goes up to DeepSeek V4 Pro and Kimi K3.1 Pro. A model wakes up as soon as the machines that the network can spare hold 1.3 times what it needs: first those that users ask for, then
the largest. The machines receive a signed order to go there, download their layers, and the model answers at the same address (`/v1/models` says which ones are awake, and what the others wait for). Without a line for half an hour, it goes back to sleep and its machines come home.
In the test, 200 machines that arrive 5 at a time wake up the eight larger models one after the other.

Attacks, figures at 64 validators and 1,000 machines, and how the pay is voted: [INCENTIVE.md](INCENTIVE.md) §5.

## 5. Direct links between the machines of a line

Over the internet the way between two machines is the scarce resource. A machine that opens a port (`--port`) receives the states straight from the one before it ([blin/links.py](../blin/links.py)): the trip becomes validator → 1 → 2 → 3 → validator, and no validator relays anything between them.

- **Introduced by a validator**, which gives both the same secret. States travel encrypted and authenticated (XChaCha20-Poly1305). A machine that opens no port goes on through the validator, on the same line.
- **Audits still work.** Each machine says the digest of what it received and of what it sent. When a request is drawn, it shows the states themselves, and they must match.
- **A beat keeps a link fast.** After a pause, TCP starts again with a few kilobytes. A small message every 0.1 s avoids it: 30 KB take one round trip instead of two.
- **Where machines are.** Each one measures its round trip to a few others, which places it in a space where distances are round trips. The planner makes lines of neighbours.

## 6. Planning: pipelined, balanced lines

- **Measured, not declared.** When a machine joins, it is timed on 1 then up to 8 layers, then in service. It can look slower than it is, never faster.
- **Lines carry up to 128 requests at once**, like an assembly line. A full line makes a pass every `c = max stage` ms, not every `L = Σ stages + hops` ms: network time overlaps with computing.
- **Passes that wait for the same machine are computed together**: the weights are read from memory once for all of them.
- **Balanced lines.** Every machine of a line gets as many layers as it computes in the same time. Fast machines together make an express line. The planner (`blin/planner.py`) tries thousands of groupings.
- **Users go first.** Validation passes only fill the time they leave on each machine.
- **A conversation goes on where it was**: its line only reads what is new (`tests/test_cache.py`).
- **A machine that leaves is replaced, not planned around.** One without work takes exactly the layers it held, and the others of the line load nothing. One that comes back within 5 minutes takes its place again.
- **Answers move, they are not lost.** When the lines change or a machine disappears, the requests in progress go on, from the words already made, on another line (`tests/test_move.py`). A machine that goes silent is left after 5 s.

## 7. Latency is the enemy: speculative decoding across the pipeline

DeepSeek V4, GLM 5.3 and Qwen3.5 ship a native **multi-token prediction (MTP)** layer: the last shard drafts *k* tokens, and the whole chain checks them in one pass, which waits for the network once.

- **One pass carries the last token and the drafts behind it.** The validator redoes the choice from the scores, so a wrong or dishonest draft only costs speed, never changes the answer.
- **Prompt lookup** extends the drafts with a copy of what followed the same words earlier in the text.
- **The length adapts to each line**: the router compares, before every pass, the tokens it can expect from one more draft and the time it costs on that line.

What each of them brings: [PERFORMANCE.md](PERFORMANCE.md).

## 8. Verification

- **Audit by replay, one layer at a time.** A validator takes the miner whose last audit is the oldest, draws one request among all it has worked on since, then one of its layers, and computes this layer again on its own processor. An audit of a
  machine that holds 425 GB of DeepSeek V4 Pro reads 14 GB. Pay waits for that audit.
- **Across chips, a measured tolerance.** The same layers give slightly different numbers on different chips: the limits come from 28,500 calls, not from a guess.
- **Weights a little too light are found by the shape of their errors**: they push every token the same way, while a chip rounds each token its own way.
- **Paid by the work, never more than the speed proved.**

Every threshold, every attack, its defence and its automatic test: [INCENTIVE.md](INCENTIVE.md) §4 to §7.

## 9. An API like OpenAI's

`GET /v1/models` and `POST /v1/chat/completions`, streamed or not, with conversations, `temperature`, `top_p`, `seed`, `stop` and `max_tokens`, at the address of any validator ([blin/api.py](../blin/api.py)). `POST /v1/systemone` answers questions whose answer is a choice, in one pass through the line.
Each client has 8 answers at once at most, and 12,000 tokens then 50 per second. The public page says that someone asks, not what; the machines of a line can read what they compute, so BLIN is made for text that is not confidential.

**A receipt for each answer.** The `id` of an answer opens its receipt, `GET /v1/receipts/{id}`, signed with the validator's key ([blin/receipts.py](../blin/receipts.py)): the file of the weights and its SHA-256, each machine with its layers and
the audits that it passed, the digests of the question and of the answer. With `"check": true`, the validator draws one layer of every machine once the answer is written, computes it again, and keeps what went in and out of it. So a client does not have to believe the validator either:
`uv run python scripts/receipt.py "Why is the sky blue?"` asks, checks the signature, and computes these layers on the client's own copy of the model. `tests/test_service.py` has it face two validators that lie, and it finds both.
Of a model that the client could never hold, it downloads only the layers that it computes: a laptop checks the answer of a model of 97 GB with 2.3 GB of it (`--file evidence/giant-2026-12-31`).

**A service of Bittensor, paid in gamma.** `/v1/service.json` describes this API in the format of [Bittensor's own guide](https://www.bittensor.com/docs/guides/services), so `btcli`, an agent or another subnet uses it without any code of ours ([blin/service.py](../blin/service.py)).
A customer burns alpha of the subnet, $1 for one gamma, spends some at the validator, and signs its requests: no account, no card, no key. The price of an answer is on its receipt, and an answer that fails its check is free.

## 10. A network of any size

![A hundred thousand large machines on the Earth, in 281 regions](perf/world.jpg)

Nothing in BLIN grows with the size of the network: a large one is cut into **regions** of 500 machines at most, near one another, and lines are made of neighbours. `scripts/scale.py region` runs the validator's own code on a virtual clock, with passes that take the time
that we measured on layers at their true size; `scripts/scale.py world` places the machines where people live and has each region planned by the real planner. **Simulated**, with three machines in ten that are 512 GB workstations, four with a 96 GB card, three AI mini PCs:

| Machines | Model | Relays | Round trip to the relay | From a machine to the next | Lines | Users at once | Tokens per second | A user alone |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 10,000 | Kimi K3.1 Pro | 51 | 19 ms | 16 ms | 1,025 | 22,509 | 19,364 | 3.9 |
| 100,000 | Kimi K3.1 Pro | 281 | 7 ms | 12 ms | 10,414 | 227,792 | 206,707 | 4.1 |
| 10,000 | DeepSeek V4 Pro | 51 | 19 ms | 18 ms | 2,037 | 46,327 | 89,605 | 17.0 |
| 100,000 | DeepSeek V4 Pro | 281 | 7 ms | 12 ms | 20,190 | 403,174 | 887,796 | 17.7 |
| 10,000 | GLM 5.3 | 51 | 19 ms | 16 ms | 2,118 | 40,787 | 82,139 | 15.0 |
| 100,000 | GLM 5.3 | 281 | 7 ms | 11 ms | 21,184 | 320,323 | 804,035 | 16.6 |
| 10,000 | DeepSeek V4.1 Flash | 51 | 19 ms | 21 ms | 4,679 | 69,746 | 297,577 | 36.3 |
| 100,000 | DeepSeek V4.1 Flash | 281 | 7 ms | 12 ms | 46,175 | 525,870 | 2,931,213 | 38.4 |

**A larger network is faster**: neighbours are closer, so a line waits less.

**Several machines behind one key.** A hotkey may connect up to 64 machines (`PARTS`): the cards of a server, or several computers. Each is measured, placed and paid for its own work, and they share the reputation of the key. The cards of a server compute
as the links of a line, 5 to 8 times more than as a single machine for the giants (calculated, `scripts/servers.py`).

## Code map

| Path | What |
|---|---|
| `engines/llamacpp/` | llama.cpp patch (layer ranges), `blin-shard` helper, CMake project |
| `scripts/build_engine.sh` | clones llama.cpp at a pinned commit, applies the patch, builds `blin-shard` (Metal on macOS, CUDA or ROCm on a Linux machine with such a card, else native CPU) |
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
| `blin/receipts.py`, `scripts/receipt.py` | the signed receipt of each answer, the checks that clients ask for, and the program that checks one anywhere |
| `blin/service.py` | the validator as a service of Bittensor, paid in gamma |
| `blin/planner.py` | measured speed model, plans the lines |
| **`blin/council.py`** | what the validators decide together: the same plan from the same facts, the votes, the orders and how a machine checks them. No network and no clock in it |
| `blin/assembly.py`, `blin/seats.py` | the council at work in a validator: links with the others, statements, audits computed again, orders; and a machine that works for all of them |
| `blin/paydays.py` | when each machine is paid, from the secrets of all the validators |
| `blin/validator.py` | a validator: authentication, probation, scores, weights on chain, one network for each model that is awake, dashboard API |
| `blin/second.py` | a validator that only checks the others, on one processor core |
| `blin/relays.py` | several regions or models, each on its relay, and what a machine earns from one model to another |
| `scripts/council.py`, `scripts/catalogue.py`, `scripts/economy.py` | up to 64 validators and 1,000 machines; the giants of the catalogue read in their published files; what the owner of a machine is left with |
| `blin/timing.py`, `blin/calibration/`, `scripts/calibrate.py` | how long a pass takes a device, from times measured on a processor, on a GPU, and on layers of a giant at their true size |
| `blin/audit.py`, `scripts/calibrate_audit.py` | audit of one layer on the validator's CPU, and what its thresholds let pass |
| `scripts/strategies.py`, `scripts/cheat.py` | what each way of cheating earns, next to honest work; yours, in front of the real auditor |
| `scripts/same_name.py`, `scripts/demand.py` | whether a customer can tell a lighter copy of a model; the subnets whose public code asks an AI ([DEMAND.md](DEMAND.md)) |
| `blin/static/` | the live dashboard, and `models.json`, the library of models shared with the app |
| `blin/devices.py` | registers your devices, and the phones that join, on the testnet subnet |
| `blin/lab.py`, `scripts/engine_host.py` | the simulation's controls, and the Mac's GPU lent to its devices |
| `engines/llamacpp/blin_engine.*` | the engine as a C library, for the app and for `blin-shard` |
| `ios/` | the app for iPhone and Mac (SwiftUI); `scripts/build_engine_ios.sh` builds its engine |
| `docker/`, `scripts/demo.sh` | the Docker simulation: local chain, validator, 6 simulated devices |
| `scripts/bench.py` | the same measures on a virtual clock: the real router, devices that take the measured times |
| `scripts/scale.py`, `scripts/cities.txt` | a region of machines that serve a giant on the virtual clock, and the whole Earth |
| `scripts/giants.py`, `scripts/giants.json` | the giants at their true size, from the header of their files: what each layer weighs, reads and passes on |
| `site/` | the website: `build.py` makes `public/` from `pages/`, with the figures of these documents and of the cost models (`giants.js`, [GIANTS.md](GIANTS.md); `speed.js`, [SIMULATION.md](SIMULATION.md)) |
| `tests/test_reference.py` | the reference test (exact split, wire precision, faithfulness of the weights) |
| `tests/test_audit.py`, `tests/test_coarse.py`, `tests/test_draw.py` | audits catch cheats; who is audited, and when |
| `tests/test_one_layer.py` | audits of a single layer, with the validator's own code and two real machines: those that keep the right weights to show their work are caught as well |
| `tests/test_attacks.py` | the attacks of [INCENTIVE.md](INCENTIVE.md) §6 that the others do not cover, and that each of them has a test |
| `tests/test_council.py`, `tests/test_together.py` | the council: liars, silences, false orders; then four validators and real machines, the largest one killed in the middle of an answer |
| `tests/test_api.py` | the format of OpenAI's API, receipts, payments, the limits of each client, those who leave before the end |
| `tests/test_service.py` | a stranger: Bittensor's library finds the service, asks and pays, and `scripts/receipt.py` finds out two validators that lie |
| `tests/test_planner.py`, `tests/test_assign.py`, `tests/test_move.py` | lines fit their devices; devices change layers; answers move, and users wait in order |
| `tests/test_speculation.py`, `tests/test_drafts.py`, `tests/test_cache.py` | speculation and the cache never change an answer |
| `tests/test_join.py` | phones that join, refusals, and who may command a validator |
| `tests/test_subnet.py` | end to end on the Docker demo: answers, unplugged device, cheater |
| `tests/test_links.py` | direct links: the same answers, audits that still catch cheats, a link that breaks |
| `tests/test_weights.py`, `tests/test_words.py` | partial downloads against a stand-in for Hugging Face; the same tokens as its makers' tokenizer |
| `tests/test_validators.py` | 2 to 64 validators: a first one that lies is outvoted; when it stops, its machines find the next one |
| `scripts/verify.py`, `evidence/` | work of the testnet's machines, that anyone can compute again |
| `tests/test_second.py` | validators compute the audits of each other again: same verdicts on honest work, and one that favours or harms somebody is seen |
| `tests/test_architectures.py` | every architecture of llama.cpp cut everywhere, lines with audits, and many conversations at once |
| `tests/test_silent.py` | a device that goes silent mid-answer is left within seconds, and comes back by itself |
| `tests/test_site.py` | the website and GIANTS.md say what the cost model gives, and quote measures that exist |
