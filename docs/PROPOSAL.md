# BLIN: project proposal

2026 Bittensor Global Hackathon, Track 1 (Build a Subnet), Checkpoint #1. Written on 22 December 2026, after that
checkpoint had closed: it therefore says what already works, and what is still to do.

## 1. The problem and the solution

The best open models have outgrown the machines that people own. Kimi K3.1 Pro has 2.78 trillion parameters and weighs 1,561 GB; a
powerful graphics card holds 96. Everybody may download these models, and almost nobody can run them: they answer from a few data
centers. Meanwhile thousands of powerful machines (GPU workstations, 512 GB desktops, AI mini PCs) run medium models, or nothing.

**BLIN (Bittensor Lightweight Intelligence Network) splits a giant open model by layers across those machines.** Each one
loads only the layers its memory allows; a few of them form a *line* that holds the whole model and answers together over the
internet: 4 workstations of 512 GB for Kimi K3.1 Pro, or 19 GPUs of 96 GB. Thousands of machines make thousands of lines. Miners are
paid for the work a validator has checked, not for the hardware they declare.

With 10,000 machines, BLIN would keep 1,147 copies of Kimi K3.1 Pro awake, answer 15,400 people at once and write 5.7 billion tokens
a day. This is a calculation: [GIANTS.md](GIANTS.md) gives the formula and its limits. What runs today is the method, on a small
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
| Speculation | The model's own MTP head and prompt lookup draft several tokens, the line checks them in one pass | works |
| Regions | One relay per region of 500 devices at most | one region runs, many are simulated |
| Giant models | The same cut on models that no machine of the line can hold. Our engine's base already knows Kimi K3.1, DeepSeek V4 and GLM 5; only Qwen3.5-0.8B has run so far | next |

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
| Hugging Face `transformers`, `tokenizers`, `huggingface_hub` | Text to tokens, download of the weights, and with PyTorch the full-precision reference of our tests |
| FastAPI, Uvicorn, `websockets` | The validator's server and the connections that miners open to it |
| Docker | The simulation of six devices, with their speed, memory and network limits |

[MLX](https://github.com/ml-explore/mlx), Apple's engine, runs our layer ranges in tests. It does not serve on the subnet yet.

Research and projects we learned from. We use their ideas, not their code:

| Work | What we took from it |
|---|---|
| [Petals](https://arxiv.org/abs/2209.01188) | A model split by layers over the internet, on machines that come and go. BLIN adds verification and pay, and miners that open no port |
| [Helix](https://arxiv.org/abs/2406.01566), [Parallax](https://arxiv.org/abs/2509.26182) | Placing layers on unequal machines, and choosing a line for each request |
| [prima.cpp](https://arxiv.org/abs/2504.08791), [distributed-llama](https://github.com/b4rtaz/distributed-llama), exo | What home devices can do together on a local network |
| [Sarathi-Serve](https://arxiv.org/abs/2403.02310) | Long prompts read in pieces, so that they do not block the other answers |
| [SpecExec](https://arxiv.org/abs/2406.02532) | Speculation with trees of drafts: measured on our model, and not kept |
| [IOTA, subnet 9](https://arxiv.org/abs/2507.17766) | Layers split across Bittensor miners, for training. BLIN does inference |
| [TOPLOC](https://arxiv.org/abs/2501.16007) | Cheaper audits from fingerprints of the activations: planned, not built |

### What it gives

Six simulated devices running the real engine, before and after nine optimizations:

| | Start | Now |
|---|---:|---:|
| One user, tokens per second | 9.5 | 27.0 |
| Every place taken, tokens per second in all | 56 | 147 |
| First word of an answer to 500 words | 4.07 s | 0.87 s |
| First word of the next question of a chat | 2.58 s | 0.18 s |

The nine, one by one: planner, CPU kernels, MTP speculation, prompt lookup, adaptive draft length, int8 on the wire, chunked
prefill, continuous batching, conversation cache. Details: [ARCHITECTURE.md](ARCHITECTURE.md),
[PERFORMANCE.md](PERFORMANCE.md), and [OPTIMIZATIONS.md](OPTIMIZATIONS.md) for the whole catalogue, with what did not work.

## 3. Bittensor integration

- **Subnet.** BLIN is registered on the Bittensor testnet, NetUID **733**. Machines of different makes, on
  different networks, serve one model together there.
- **Miners** are hotkeys that hold layers. The test clients make their own key, and the validator registers it.
- **Validators** publish their address on chain, signed by their hotkey. They send requests, record every activation, and
  recompute on their own CPU a request drawn at random among each miner's work.
- **Score.** `work = (layers held, + 16 for the output head) × tokens kept in the answer`, counted only once an audit has
  passed, and never beyond the speed that the devices proved. Scores become weights on chain through commit-reveal.
- **Against cheating.** Three audits in a row, unpaid, before serving users; a failed audit wipes the score and bans the
  miner; pay is linear, so splitting one machine into several identities brings nothing. In our Docker simulation the
  cheating miner is caught and its weight falls to 0. We list 35 attacks: 34 have a defence with an automatic test, and one
  (copying the weights of another validator) is an accepted limit.
- **Why Bittensor.** The supply is thousands of machines that nobody controls. It takes an open market that pays strangers
  for work that can be verified, which is what a subnet is.

- **Closest competitor.** Miners of [Engy, subnet 53](https://github.com/hanlinai/engy), serve a whole model from their own GPUs: a
  trillion-parameter model takes a cluster per miner. In BLIN a miner brings one machine, and strangers share the model.
  Engy already serves large models and we do not yet; its machines, side by side, also answer one person faster.

Known limits: one validator plans the network today, and a subnet has 256 places, so a larger network needs pools of
devices behind one key. Price, attacks and defences, limits: [INCENTIVE.md](INCENTIVE.md).

## 4. Roadmap

| When | What |
|---|---|
| Done, 14–22 December | Layer-split engine, validator, miners, audits, planner, Docker simulation, testnet subnet 733, iPhone, Mac and Linux clients, nine measured optimizations, final incentive mechanism with an automatic test for each defence, OpenAI-compatible API |
| Until early January | **The giants**: the cut on mixtures of experts, then a model that no machine of the line can hold, on rented GPUs far from one another. 24 hours on the testnet with moving weights |
| 8–19 January | Installation tested by someone outside the project, pitch deck, final video, submission |
| After | Trillion-parameter models in service, direct links between machines, several validators, one relay per region, pools beyond 256 places, privacy of the prompts, external review, then mainnet |

The detailed plan, with its decisions, is in [ROADMAP.md](ROADMAP.md) (in French).
