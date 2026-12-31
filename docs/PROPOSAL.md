# BLIN: project proposal

2026 Bittensor Global Hackathon, Track 1 (Build a Subnet).

## 1. The problem and the solution

The best open models have outgrown the machines that people own. Kimi K3.1 Pro has 2.78 trillion parameters and weighs 1,560 GB; a
powerful graphics card holds 96. So these models answer from data centers, which set the price and choose when a model goes: Together AI
[removed](https://docs.together.ai/docs/deprecations) DeepSeek V4 Pro twice this year. Meanwhile thousands of powerful machines run medium models, or nothing.

A part of a giant is worth nothing until the last of its owners arrives, so nobody starts. What is missing is a reason for strangers to bring a machine
each, and a way to trust what it computes.

**BLIN (Bittensor Lightweight Intelligence Network) splits a giant open model by layers across those machines.** Each one
loads only the layers its memory allows; a few of them form a *line* that holds the whole model and answers together over the
internet. Thousands of machines make thousands of lines. Miners are paid for the work that has been checked, not for the hardware they declare, and
**no validator is in charge**: all of them compute the same plan and vote it.

For 10,000 people who ask DeepSeek V4 Pro at once, 334 lines of 11 NVIDIA H200 would write 165,000 tokens per second in all, 8.7 times more than the same machines each working alone: a card alone keeps 85 % of the model in slow memory, a line has it all in fast memory. The more people ask, the wider the gap (4.1 times for one person on such a line, 8.7 for 30). A line of 8 NVIDIA B200 in one city would write DeepSeek V4 Pro at 25 tokens per second for each of 16 people at once. This is calculated: [try other
machines and models](https://blin.garinio.com/simulation/), [how we count](SIMULATION.md).

The commodity is verified inference of the largest open models, for work where cost and throughput matter more than the last
millisecond: correcting, extracting, classifying, agents in the background.

## 2. Technical architecture

| Part | What it does |
|---|---|
| Shard engine | llama.cpp with our layer-range patch: runs layers `[a, b)` only. The split model gives the same bits as the whole one on the same engine |
| Miners | A program for Linux and macOS, and a native app (iPhone, Mac). They dial out: no port to open |
| Validators | Each one measures the machines, sends its users' questions on the lines, and audits the work. A request goes on elsewhere when a machine disappears |
| Council | All the validators compute the same plan from signed facts; two thirds of the stake make it valid, and machines obey nothing else ([INCENTIVE.md](INCENTIVE.md) §5) |
| Planner | Gives each machine the layers it computes in the same time as the others, from measured speeds and memory |
| Speculation | The model's own draft layer and prompt lookup propose several tokens, the line checks them in one pass |
| Direct links | The machines of a line hand their work straight to each other, encrypted; it is still checked |
| Catalogue | Nine models, up to DeepSeek V4 Pro and Kimi K3.1 Pro. Each one wakes up by the vote as soon as the machines present can hold it ([MODELS.md](MODELS.md)) |
| Any other model | The engine cuts 259 of the 300 most downloaded open ones, by reading their graph. DeepSeek V4 Flash, 291 billion parameters, answered [from 14 computers of 16 GB](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52662654143) with its real weights |

**The path of a token.** The router picks the line that should end the answer first. The first machine looks the token up, runs its layers and hands *hidden states* to the next one, as
8-bit integers. The last one returns the 20 most likely next tokens with their scores, and drafts the tokens after them. The validator chooses the token and checks the drafts of the last trip: a wrong draft
costs time, never a wrong word. Many requests ride a line at once, each at a different machine, like on an assembly line.

**What nine optimizations give**, measured on the same six simulated machines running the real engine ([PERFORMANCE.md](PERFORMANCE.md)): 2.8 times more words per second for one user, 2.6 times more for the whole network, and the first word of a long
question 4.7 times sooner.

**What we build on.** [llama.cpp](https://github.com/ggml-org/llama.cpp), with our patch and our kernels; the [Bittensor SDK](https://github.com/opentensor/bittensor); `huggingface_hub`, FastAPI, `websockets`, Docker. We took ideas, not code, from
[Petals](https://arxiv.org/abs/2209.01188) (a model split over the internet), [Helix](https://arxiv.org/abs/2406.01566) and [Parallax](https://arxiv.org/abs/2509.26182) (layers on unequal machines), [Sarathi-Serve](https://arxiv.org/abs/2403.02310) (long prompts in pieces),
[IOTA, subnet 9](https://arxiv.org/abs/2507.17766) (layers split across miners, for training) and [TOPLOC](https://arxiv.org/abs/2501.16007) (fingerprints of activations).

## 3. Bittensor integration

- **Subnet.** BLIN is NetUID **733** on the Bittensor testnet.
- **Miners** are hotkeys that hold layers. The clients make their own key, and the subnet registers it.
- **Validators** all do the same job. Each one publishes its address on chain, is connected to every machine, serves users, audits, and votes.
- **Score.** `work = layers held × tokens kept in the answer`, counted only once an audit has passed. Weights go on chain through commit-reveal.
- **Against cheating.** Three audits in a row, unpaid, before serving users; a failed audit wipes the score and bans the miner; pay is linear, so splitting one machine into several identities brings nothing.
  59 attacks are written down, each with a defence and an automatic test.
- **Against weight copying.** Each machine receives exactly its share, at an hour drawn at random from the secrets of all the validators. The best copier earns 37 % of an honest validator (simulated on the chain's rules).
- **Against a dishonest validator.** Below a third of the stake it can do nothing to the lines, and a lie about the work of a friend pays the friend nothing.
- **Why Bittensor.** The supply is thousands of machines that nobody controls. It takes an open market that pays strangers for work that can be verified, which is what a subnet is. And emissions pay a line from its first day, while customers come.
- **Next to others.** On [Engy, subnet 53](https://github.com/hanlinai/engy), a miner serves a whole model from its own cards. In BLIN a miner brings one machine, and strangers share the model. Outside Bittensor,
  [Lampas](https://github.com/PluralisResearch/lampas), [Shard](https://github.com/leyten/shard) and [Mesh LLM](https://github.com/Mesh-LLM/mesh-llm) split giants between distant machines. What BLIN is built around: strangers
  paid for each part of a model, each part checked by computing it again, and lines that serve dozens of people at once.

## 4. Roadmap

| When | What |
|---|---|
| December | Layer-split engine, validators, miners, audits, planner, testnet, clients for iPhone, Mac and Linux, nine optimizations, an API like OpenAI's, the council of the validators, the catalogue of giants |
| January | A larger model on twenty separate desktop computers, final video, submission |
| Incubation | Lines of 96 GB cards for DeepSeek V4 Pro and Qwen3.5 397B, validators and miners from outside, first customers |
| After | Hundreds of lines, one region per continent, an external review, then mainnet |

More: [ROADMAP.md](ROADMAP.md).

## 5. Market and go-to-market

**People pay for open giants, and for work that can wait.** Public pages, read at the end of December 2026:

- On [OpenRouter](https://openrouter.ai/moonshotai/kimi-k3.1-pro), Kimi K3.1 Pro read 4.97 trillion tokens and wrote 64.6 billion in one week, at average
  prices of $0.31 and $8.70 a million: about **$2 million in a week**, 73 % of it for reading (our calculation).
- Its [batch requests](https://openrouter.ai/blog/announcements/batch-api-update/), answered later for less, went from 22.5 to 187.1 million a week: **8.3 times more**.
- Together AI [removed 29 models](https://docs.together.ai/docs/deprecations) that it served on demand between June and December. Whoever builds on an open model needs a place where it stays.

**What we sell first** is the answers of the largest open models for work that reads a lot and can wait: extracting, classifying, checking, agents in the background. The API is OpenAI's, so a program changes one address.

**One job, three ways.** Extract the fields of 100,000 documents, 2,000 words read and 100 written for each, with DeepSeek V4 Pro:

| | Cost | What it takes |
|---|---:|---|
| The provider with the lowest price | $193 | an account; the model stays as long as the provider wants |
| One's own machines | their price | the model weighs 865 GB: eleven cards of 96 GB to buy and to keep busy |
| **BLIN** | **$193** | one address to change in the program; the model stays as long as people use it |

One line of eleven 96 GB cards does it in a little over three days, ten lines in eight hours.

**What a machine earns.** With Qwen3.5 397B sold at the lowest price of the market, customers as the only income and nothing from the emissions, a used RTX 4090 at home is left with $1.64 to $3.36 a day once its electricity is paid,
from Germany to the United States. It earns 6 to 62 % more for each dollar of hardware than the cards of an owner who has 20 or 40 % of the network. Calculated for 100, 500 and 1,000 machines: [ECONOMY.md](ECONOMY.md).

**Where the money comes from at first.** Emissions pay a line from its first day, while customers come. And miners use what they make: two tokens computed and checked give one to spend on the model.

**Three steps**

| Step | Who, and where we find them | It works if |
|---|---|---|
| 20 machines | One line of eleven 96 GB cards for DeepSeek V4 Pro and nine spares: owners who already rent such cards out, miners of GPU subnets, people who run models at home | 95 % of requests end well for seven days, with eight owners in the line |
| 200 machines | Workstations and cards in their idle hours, ten lines, several giants; miners are the first users | Lines are busy half of the time, and no owner takes more than 20 % of the pay |
| 3 customers | Subnets and data teams with work that can wait until tomorrow, paid in dollars or on chain | Two of the three come back the second month |
