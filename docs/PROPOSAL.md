# BLIN: project proposal

2026 Bittensor Global Hackathon, Track 1 (Build a Subnet), Checkpoint #1. Written on 22 December 2026, after that
checkpoint had closed: it therefore says what already works, and what is still to do.

## 1. The problem and the solution

The best open models have outgrown the machines that people own. Kimi K3.1 Pro has 2.78 trillion parameters and weighs 1,560 GB; a
powerful graphics card holds 96. Everybody may download these models, and almost no owner can run them alone at a useful speed. So
they answer from data centers, which set the price and choose when a model goes: Together AI
[removed](https://docs.together.ai/docs/deprecations) DeepSeek V4 Pro twice this year. Meanwhile thousands of powerful machines
(GPU workstations, 512 GB desktops, AI mini PCs) run medium models, or nothing.

A part of a giant is worth nothing until the last of its owners arrives, so nobody starts. A laboratory has just shown eleven
graphics cards in seven countries [answering together](https://pluralis.ai/blog/decentralized-serving-of-1t-models/) with
DeepSeek V4 Pro: it had to rent the eleven. What is missing is not the technique. It is a reason for strangers to bring a machine
each, and a way to trust what it computes.

**BLIN (Bittensor Lightweight Intelligence Network) splits a giant open model by layers across those machines.** Each one
loads only the layers its memory allows; a few of them form a *line* that holds the whole model and answers together over the
internet: 4 workstations of 512 GB for Kimi K3.1 Pro, or 19 GPUs of 96 GB. Thousands of machines make thousands of lines. Miners are
paid for the work a validator has checked, not for the hardware they declare.

For 10,000 people who ask DeepSeek V4 Pro at once, 334 lines of 11 NVIDIA H200 would write 165,000 tokens per second in all, 8.7 times more than the same machines each working alone: a card alone keeps 85 % of the model in slow memory, a line has it all in fast memory. The more people ask, the wider the gap (4.1 times for one person on such a line, 8.7 for 30). A line of 8 NVIDIA B200 in one city would write DeepSeek V4 Pro at 25 tokens per second for each of 16 people at once. This is calculated: [try other
machines and models](https://blin.garinio.com/simulation/), [how we count](SIMULATION.md). With 10,000 more modest machines, BLIN would keep 1,025 copies of Kimi K3.1 Pro awake, answer 22,500 people at once and write 1.7 billion
tokens a day. This is a simulation: [GIANTS.md](GIANTS.md) gives its assumptions and its limits. What runs today is the method, on a small
model.

The commodity is verified inference of the largest open models. It suits work where cost and throughput matter more than the last
millisecond: correcting, extracting, classifying, agents in the background. There is no paying customer yet.

## 2. Technical architecture

| Part | What it does | State |
|---|---|---|
| Shard engine | llama.cpp with our layer-range patch: runs layers `[a, b)` only. The split model gives the same bits as the whole one on the same engine | works |
| Miners | Python client (Linux, macOS) and a native app (iPhone, Mac). They dial out: no port to open | works |
| Validator, relay | Every hop goes through it: it times the devices, keeps what goes in and out, and sends a request to another line when a device disappears | works |
| Planner | Gives each device the layers it computes in the same time as the others, from measured speeds and memory | works |
| Speculation | The model's own draft layer (Qwen3.5, DeepSeek V4 and GLM 5.3 have one) and prompt lookup propose several tokens, the line checks them in one pass | works |
| Lines | Two to twenty machines, neighbours first, cut so that each takes the same time; up to 128 conversations on a line | works; at the size of the giants, simulated |
| Direct links | The machines of a line hand their work straight to each other, encrypted; the validator still checks it | works between computers of one network; not tried between cities |
| Several models | One relay for each; machines go where people wait, and one set of weights pays them all | works between two models on one computer |
| Regions | One relay per region of 500 machines at most, near them | one relay runs on the testnet, the Earth is simulated |
| Giant models | The engine cuts any open model, 259 of the 300 most downloaded ones among them ([MODELS.md](MODELS.md)): 150 of the 157 that llama.cpp can build, checked on tiny copies with their exact structure, Kimi K3.1, DeepSeek V4 and GLM 5.3 among them, and Mistral 5 twelve days after its release. It has timed layers of DeepSeek V4 at their true size. DeepSeek V4 Flash, 291 billion parameters, answered [from 14 computers of 16 GB](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52662654143) with its real weights, without a graphics card | next: graphics cards |

### The path of a token

1. The router picks the line that should end the answer first, and sends the token to its first device.
2. That device looks the token up in its table, runs its layers and returns *hidden states*: 1,024 numbers per token, sent
   as 8-bit integers (1,088 bytes). The validator records them and hands them to the next device.
3. The last device runs the output head. It returns the 20 most likely next tokens with their scores, and drafts the
   tokens after them.
4. The validator chooses the token, and checks the drafts of the last trip with the scores: a wrong draft costs time, never
   a wrong word. The next trip carries the new token and its drafts together.

Several requests ride a line at once, each at a different device, like on an assembly line. If a device goes silent for 5
seconds, the answer goes on from its last token on another line.

### What we build on

Open-source software that runs in BLIN today:

| Project | What it does in BLIN |
|---|---|
| [llama.cpp](https://github.com/ggml-org/llama.cpp) and GGUF | The engine of every miner, on processors and on Apple GPUs, and of the validator's audits. We add a patch that loads and runs a range of layers, and our own kernels for small batches |
| [Qwen3.5-0.8B](https://huggingface.co/Qwen/Qwen3.5-0.8B) | The open model we serve, with its multi-token prediction head |
| [Bittensor SDK](https://github.com/opentensor/bittensor) and a local subtensor chain | Hotkeys, registration, commitments, weights; the local chain runs our Docker simulation |
| Hugging Face `huggingface_hub`, `transformers` | Finds the files of a model; with PyTorch, the full-precision reference of our tests |
| FastAPI, Uvicorn, `websockets` | The validator's server and the connections that miners open to it |
| Docker | The simulation of six devices, with their speed, memory and network limits |

Research and projects we learned from. We use their ideas, not their code:

| Work | What we took from it |
|---|---|
| [Petals](https://arxiv.org/abs/2209.01188) | A model split by layers over the internet, on machines that come and go. BLIN adds verification and pay, and miners that open no port |
| [Helix](https://arxiv.org/abs/2406.01566), [Parallax](https://arxiv.org/abs/2509.26182) | Placing layers on unequal machines, and choosing a line for each request |
| [prima.cpp](https://arxiv.org/abs/2504.08791), [distributed-llama](https://github.com/b4rtaz/distributed-llama), exo | What home devices can do together on a local network |
| [Sarathi-Serve](https://arxiv.org/abs/2403.02310) | Long prompts read in pieces, so that they do not block the other answers |
| [SpecExec](https://arxiv.org/abs/2406.02532) | Speculation with trees of drafts: measured on our model, and not kept |
| [IOTA, subnet 9](https://arxiv.org/abs/2507.17766) | Layers split across Bittensor miners, for training. BLIN does inference |
| [TOPLOC](https://arxiv.org/abs/2501.16007) | Fingerprints of the activations. Ours let the validator check one layer of a machine, drawn after the work |

### What it gives

Nine optimizations, measured on the same six simulated devices running the real engine:

| | Gain |
|---|---:|
| Words per second, for one user | 2.8 times |
| Words per second, every place taken | 2.6 times |
| First word of an answer to 500 words | 4.7 times sooner |
| First word of the next question of a chat | 14 times sooner |

The nine, one by one: planner, CPU kernels, MTP speculation, prompt lookup, adaptive draft length, int8 on the wire, chunked
prefill, continuous batching, conversation cache. Direct links between machines came after. Details: [ARCHITECTURE.md](ARCHITECTURE.md),
[PERFORMANCE.md](PERFORMANCE.md), and [OPTIMIZATIONS.md](OPTIMIZATIONS.md) for the whole catalogue, with what did not work.

## 3. Bittensor integration

- **Subnet.** BLIN is registered on the Bittensor testnet, NetUID **733**. Machines of different makes, on
  different networks, serve one model together there.
- **Miners** are hotkeys that hold layers. The test clients make their own key, and the validator registers it.
- **Validators** publish their address on chain, signed by their hotkey. They send requests, record every activation, and
  compute again on their own CPU one layer of each miner, drawn at random once the work is done, for one of its requests.
- **Score.** `work = (layers held, + 16 for the output head) × tokens kept in the answer`, counted only once an audit has
  passed, and never beyond the speed that the devices proved. Scores become weights on chain through commit-reveal.
- **Against cheating.** Three audits in a row, unpaid, before serving users; a failed audit wipes the score and bans the
  miner; pay is linear, so splitting one machine into several identities brings nothing. In our Docker simulation the
  cheating miner is caught and its weight falls to 0. We list 47 attacks, each with a defence and an automatic test.
- **Against weight copying.** Each machine receives exactly its share, at an hour drawn at random that only validators which prove
  they computed are told. A copier earned as much as an honest validator; it now earns 37 % of it at best (simulated on the chain's rules).
- **Why Bittensor.** The supply is thousands of machines that nobody controls. It takes an open market that pays strangers
  for work that can be verified, which is what a subnet is. And emissions pay a line from its first day: the validator keeps it
  busy with its own questions while customers come.
- **Closest on Bittensor.** Miners of [Engy, subnet 53](https://github.com/hanlinai/engy), serve a whole model from their own GPUs: a
  trillion-parameter model takes a cluster per miner. In BLIN a miner brings one machine, and strangers share the model.
  Engy already serves large models and we do not yet; its machines, side by side, also answer one person faster.
- **Closest in method, outside Bittensor.** Three open-source projects split giants between distant machines:
  [Lampas](https://github.com/PluralisResearch/lampas) (above, 17.8 tokens per second for one person),
  [Shard](https://github.com/leyten/shard) (DeepSeek V4 Flash on six cards in four countries, 30 tokens per second, signed receipts) and
  [Mesh LLM](https://github.com/Mesh-LLM/mesh-llm) (between friends). They answer one person faster than we do. We found in none of
  them what BLIN is built around: strangers paid for each part of a model, each part checked by computing it again, and lines
  that serve dozens of people at once.

- **Who checks the validator.** All the others: each draws its audits, computes them again and writes its own weights, and Yuma consensus compares them
  ([INCENTIVE.md](INCENTIVE.md) §4). Tested with 2 to 64 validators: once the others hold most of the stake, a first one that lies pays its friend nothing. Live on the testnet, a second one
  found the same verdict 551 times of 551. They are all ours today.

Known limits: one validator places the machines today, others can only check it. A subnet has 256 places, and one key holds up to 64 machines or graphics
cards; sharing what a key earns between several owners is not written yet. Price, attacks and defences, limits: [INCENTIVE.md](INCENTIVE.md).

## 4. Roadmap

| When | What |
|---|---|
| Done, 14–22 December | Layer-split engine, validator, miners, audits, planner, Docker simulation, testnet subnet 733, iPhone, Mac and Linux clients, nine measured optimizations, final incentive mechanism with an automatic test for each defence, OpenAI-compatible API |
| Done, 23–29 December | The cut on mixtures of experts and on 142 architectures, 69 hours in a row on the testnet with weights that follow the work, the app on the App Store, a second validator that checks the first one, live on the testnet |
| Until early January | **A larger model with its real weights**, that no machine of its line can hold, on separate desktop computers |
| 8–19 January | Installation tested by someone outside the project, pitch deck, final video, submission |
| After | Trillion-parameter models in service, validators run by others, one relay per region, keys shared by several owners, privacy of the prompts, external review, then mainnet |

The detailed plan, with its decisions, is in [ROADMAP.md](ROADMAP.md) (in French).

## 5. Market and go-to-market

Written on 25 December 2026, from public pages read that day. There is no paying customer yet, and the steps below are targets.

**People pay for open giants, and for work that can wait.**

- On [OpenRouter](https://openrouter.ai/moonshotai/kimi-k3.1-pro), Kimi K3.1 Pro read 4.97 trillion tokens and wrote 64.6 billion from 18 to 24 December, at average
  prices of $0.31 and $8.70 a million: about **$2 million in a week**, 73 % of it for reading (our calculation).
- Its [batch requests](https://openrouter.ai/blog/announcements/batch-api-update/), answered later for less, went from 22.5 million in their first week to 187.1 million in the week of
  30 November: **8.3 times more**.
- Together AI [removed 29 models](https://docs.together.ai/docs/deprecations) that it served on demand between 4 June and 9 December, DeepSeek V4 Pro on 27 August
  and its next version on 9 December among them. Whoever builds on an open model needs a place where it stays.

**What we sell first** is the answers of the largest open models for work that can wait: extracting, classifying, correcting, agents in the
background. The API is OpenAI's, so a program changes one address. We do not sell speed to one person, nor privacy: the machines that compute a prompt can read it.

**What a machine makes.** One day of a machine that serves DeepSeek V4 Pro, every place taken, sold at the lowest offer of 29 December ($0.89 a million words read, $1.51 written).
Simulated around Paris, from the time that we measured on layers at their true size (`scripts/earns.py`, [MEASURES.md](MEASURES.md) §18):

| Machine | Electricity | Only writes | Reads 10 words for 1 written | Reads 20 for 1 |
|---|---:|---:|---:|---:|
| 512 GB workstation | $1.72 | $1.31 | $5.26 | **$6.87** |
| 96 GB graphics card and its computer | $3.13 | $1.79 | $4.58 | **$5.29** |
| 128 GB mini PC | $0.89 | $0.29 | $1.13 | **$1.45** |

**So BLIN is made for work that reads a lot and writes little**: sorting messages, extracting fields from documents, checking, summing up. There a machine makes 1.3 to 4 times its electricity
at the lowest price of the market. Work that only writes does not pay it (33 to 76 %). Electricity is at full power and at the
[price of a home in the United States](https://www.eia.gov/electricity/monthly/epm_table_grapher.php?t=epmt_5_6_a) (18.64 cents per kWh, October 2026); the hardware is not counted, since we look for
machines that are already bought. With Kimi K3.1 Pro, which reads 3.5 times more memory for each word, a machine makes 32 to 91 % of its electricity: there it takes emissions, or a higher price.

**One job, three ways.** Extract the fields of 100,000 documents, 2,000 words read and 100 written for each, with DeepSeek V4 Pro:

| | Cost | What it takes |
|---|---:|---|
| The provider with the lowest price | $193 | an account; the model stays as long as the provider wants |
| A provider in the middle of the list | $299 | the same |
| One's own machines | their price | the model weighs 865 GB: eleven cards of 96 GB, or two workstations of 512 GB, to buy and to keep busy |
| BLIN, at the lowest price | $193 | one address to change in the program |
| of which electricity, for the miners | $48 to $119 | the rest is theirs: 38 to 75 % |

One line of eleven 96 GB cards does it in a little over three days, ten lines in eight hours. **What it costs to coordinate:** no weights nor states go through the validator when machines can reach each
other, and one processor core of it serves about 575 machines ([INCENTIVE.md](INCENTIVE.md) §7), so it is less than 1 % of the electricity.

**Against one machine that holds the whole model.** If a model fits in one machine, use that machine: it is faster, and BLIN does not try to win there. BLIN begins where no machine is large enough.

**Where the money comes from at first**

1. **Emissions pay a line from its first day**, while customers come. They cannot be the only income for ever.
2. **Miners use what they make**: two tokens computed and checked give one to spend on the model ([INCENTIVE.md](INCENTIVE.md) §1). A machine that is on anyway costs its owner less.

**Three steps**

| Step | Who, and where we find them | It works if |
|---|---|---|
| 20 machines | One line of eleven 96 GB cards for DeepSeek V4 Pro and nine spares: owners who already rent such cards out, miners of GPU subnets, people who run models at home | 95 % of requests end well for seven days, with eight owners in the line |
| 200 machines | Workstations and cards in their idle hours, ten lines, several giants; miners are the first users | Lines are busy half of the time, and no owner takes more than 20 % of the pay |
| 3 customers | Subnets and data teams with work that can wait until tomorrow, paid in dollars or on chain | Two of the three come back the second month |
