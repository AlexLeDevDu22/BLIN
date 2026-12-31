# BLIN: project proposal

2026 Bittensor Global Hackathon, Track 1 (Build a Subnet).

## 1. The problem and the solution

**Whoever pays for a model cannot tell which one answered.** 11 of 31 endpoints of commercial providers did not give the answers of the weights that Meta published ([ICLR 2025](https://arxiv.org/abs/2410.20247v2)). It does not show: we served a copy in 6 bits under the name of the original, and
its answers to 600 questions changed about as rarely as those of an honest machine with another chip ([DEMAND.md](DEMAND.md)).

**And the best open models have outgrown the machines that people own.** Kimi K3.1 Pro has 2.78 trillion parameters and weighs 1,560 GB; a powerful graphics card holds 96. So these models answer from data centers, which set the price and choose when a model goes: Together AI
[removed](https://docs.together.ai/docs/deprecations) DeepSeek V4 Pro twice this year. Meanwhile thousands of powerful cards run medium models, or nothing. A part of a giant is worth nothing until the last of its owners arrives, so nobody starts.

One mechanism answers both: strangers bring a card each, their work is checked by computing a part of it again, and the proof goes to the customer.

**BLIN (Bittensor Lightweight Intelligence Network) splits a giant open model by layers across those machines.** Each one
loads only the layers its memory allows; a few of them form a *line* that holds the whole model and answers together over the
internet. Thousands of machines make thousands of lines. Miners are paid for the work that has been checked, not for the hardware they declare, and
**no validator is in charge**: all of them compute the same plan and vote it. **Each answer has a signed receipt**: the exact file of the weights, the machines, and what the check of a layer found. Anybody can compute it again, even for a model that their computer cannot hold.

For 10,000 people who ask DeepSeek V4 Pro at once, 334 lines of 11 NVIDIA H200 would write 165,000 tokens per second in all, 8.7 times more than the same machines each working alone: a card alone keeps 85 % of the model in slow memory, a line has it all in fast memory. The more people ask, the wider the gap (4.1 times for one person on such a line, 8.7 for 30). A line of 8 NVIDIA B200 in one city would write DeepSeek V4 Pro at 25 tokens per second for each of 16 people at once. This is calculated: [try other
machines and models](https://blin.garinio.com/simulation/), [how we count](SIMULATION.md).

The commodity is verified inference of the largest open models, for those who must know what answered, and for work where cost and throughput matter more than the last
millisecond: judging, extracting, classifying, agents in the background.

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
| Any other model | The engine cuts 259 of the 300 most downloaded open ones, by reading their graph. DeepSeek V4 Flash, 291 billion parameters, answered [from 14 computers of 16 GB](https://github.com/AlexLeDevDu22/BLIN/actions/runs/53019373486) with its real weights |
| Receipts | Each answer has one, signed by the validator. `scripts/receipt.py` computes a layer again on any computer, even [in a browser](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/check_giant.ipynb), and downloads only this layer ([ARCHITECTURE.md](ARCHITECTURE.md) §9) |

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
- **Customers pay on chain.** Each validator is a [service](https://www.bittensor.com/docs/guides/services) of Bittensor: `btcli`, an agent or another subnet reads what it offers and calls it. They pay in [gamma](https://www.bittensor.com/docs/guides/gamma): one dollar of alpha, burned, spent with the key that signs their requests.
  Written and tested on a local chain; it opens on subnet 733 when its owner turns gamma on.
- **The split of the emission.** 5 % for the team, 5 % for the validators once the chain has paid root, and all the rest for the machines: 80 % after a year. We chose it by calculation: with the 41 % of a new subnet, the owner of a small card would work at a loss at the average European price of electricity ([ECONOMY.md](ECONOMY.md)).
- **Why Bittensor.** The supply is thousands of machines that nobody controls. It takes an open market that pays strangers for work that can be verified, which is what a subnet is. And the emission pays a line from its first day, while customers come.
- **Next to others.** [Chutes](https://github.com/chutesai/chutes-miner) (64) asks for whole servers with sealed processors, and [Engy](https://github.com/hanlinai/engy/blob/main/docs/SN53_ONE_PAGER.md) (53) gives 80 % of its emission to servers of eight B200 or B300. In BLIN a miner brings one card, and strangers share the model. Outside Bittensor,
  [Lampas](https://github.com/PluralisResearch/lampas), [Shard](https://github.com/leyten/shard) and [Mesh LLM](https://github.com/Mesh-LLM/mesh-llm) split giants between distant machines, and show that it is fast on real cards. What BLIN is built around: strangers
  paid for each part of a model, each part checked by computing it again, and lines that serve dozens of people at once.

## 4. Roadmap

| When | What |
|---|---|
| December | Layer-split engine, validators, miners, audits, planner, testnet, clients for iPhone, Mac and Linux, nine optimizations, an API like OpenAI's, the council of the validators, the catalogue of giants, receipts, payments in gamma |
| January | A larger model on twenty separate desktop computers, final video, submission |
| Incubation | First line of cards for gpt-oss 120B, and the first subnet that judges with it; then cards of 96 GB for DeepSeek V4.1 Flash and V4 Pro. Validators and miners from outside |
| After | Hundreds of lines, one region per continent, an external review, then mainnet |

More: [ROADMAP.md](ROADMAP.md).

## 5. Market and go-to-market

### First, the subnets that judge with somebody else's model

We read the public code of 120 subnets of the main chain. **Six score or judge their miners with an open model that they call by an API**: TrajectoryRL (11), ORO (15), Harnyx (67), Herald (69), Cortex (100) and Claims (111). [Each line of code is quoted](DEMAND.md).

- **Their pain.** If the model changes, their scores change, and their miners are paid wrongly. The most careful pin a provider, and the precision of its weights. It says which model they ask, not which one answers.
- **What they get.** The same API at another address, and a receipt to keep next to each score. A miner who contests a score computes the judge's layer again.
- **What we need to start.** ORO and Claims both use gpt-oss 120B, which is in our catalogue: seven cards of 16 GB hold it. DeepSeek V4.1 Flash, for Cortex and Harnyx, takes six cards of 96 GB.
- **How we reach them.** Their code is public: we send each team a change of one address, with a month of answers for nothing. None of them is a customer today.

### Then, work that reads a lot and can wait

Public pages, read at the end of December 2026:

- On [OpenRouter](https://openrouter.ai/moonshotai/kimi-k3.1-pro), Kimi K3.1 Pro read 4.97 trillion tokens and wrote 64.6 billion in one week, at average
  prices of $0.31 and $8.70 a million: about **$2 million in a week**, 73 % of it for reading (our calculation).
- Its [batch requests](https://openrouter.ai/blog/announcements/batch-api-update/), answered later for less, went from 22.5 to 187.1 million a week: **8.3 times more**.
- Together AI [removed 29 models](https://docs.together.ai/docs/deprecations) that it served on demand between June and December. Whoever builds on an open model needs a place where it stays.

**One job, three ways.** Extract the fields of 100,000 documents, 2,000 words read and 100 written for each, with DeepSeek V4 Pro:

| | Cost | What you know of the model that answered |
|---|---:|---|
| The provider with the lowest price | $193 | its name |
| One's own machines | $176,000: eleven cards of 96 GB | everything |
| **BLIN** | **$193**, or $203 with one answer in twenty checked | the file of its weights, its machines, and a layer computed again |

One line of eleven 96 GB cards does it in a little over three days, ten lines in eight hours (calculated).

### Where the money goes

- **We sell at the lowest price of the market**, by the token. A check doubles the price of the answers that a customer chooses to check, and an answer that fails is free.
- **Customers burn alpha, the chain mints some.** Once both weigh the same, the split of the emission is the split of the customers' money: 80 % for the machines. On full lines of Qwen3.5 397B, a used RTX 4090 at home is left with $1.17 to $2.81 a day once its electricity is paid, from Germany to the United States:
  as much for each dollar of hardware as an owner who has 40 % of the network.
- **At first, the emission pays the lines.** At the price of the median subnet, it would pay the electricity of 1,320 machines.
- **Then the customers do.** At the same price, 389 machines with full lines bring as many dollars as the chain mints. All this is calculated: [ECONOMY.md](ECONOMY.md).
- **Validators need no graphics card**, only a disk for the models they check: they compute one layer at a time, on a processor.

### Three steps

| Step | Who, and where we find them | It works if |
|---|---|---|
| **One line, one subnet** | Seven cards of 16 GB for gpt-oss 120B, and five spares: miners of GPU subnets, people who run models at home. ORO or Claims on the other side | a subnet keeps our receipts next to its scores for thirty days, and 95 % of requests end well |
| **200 machines** | Workstations and cards in their idle hours, ten lines, several giants. Two tokens computed and checked give a miner one to spend: they are the first users | lines are busy half of the time, and no owner takes more than 20 % of the pay |
| **Three customers who pay** | The other subnets of the list, then data teams with work that can wait until tomorrow | two of the three come back the second month |
