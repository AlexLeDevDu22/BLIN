# For judges

BLIN is a Bittensor subnet (testnet, NetUID **733**) that cuts a large open model by layers across machines that do not trust each other, checks their work by computing a part of it again, pays only what has been checked, and gives each customer a signed receipt. **2026 Bittensor Global Hackathon, Track 1.**

## In five minutes

| Minute | Open or run | What you see |
|---|---|---|
| 1 | [blin.garinio.com](https://blin.garinio.com), then [How it works](https://blin.garinio.com/how-it-works/) | the idea and the mechanism, in pictures |
| 2 | [the live network](https://blin.garinio.com/network) | the subnet now: words crossing the machines, audits, weights |
| 3 | [this page in your browser](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/check_giant.ipynb), menu *Run all*. Or `scripts/receipt.py --file evidence/giant-2026-12-31`, once the engine is built | the answer of a model of 291 billion parameters, that no computer here could hold, **checked in front of you**: the page downloads one layer of it, 2.3 GB, and computes it again. Then it changes a word, and it shows |
| 4 | `uv run python scripts/cheat.py` | cheats in front of the real auditor, and what a day of each earns. [Yours in ten lines](scripts/cheat.py) |
| 5 | `uv run python scripts/verify.py` | real work of the testnet computed again on your computer, and the chain read without a key |

## The deliverables

| Asked | Here |
|---|---|
| Working subnet on testnet | NetUID **733** |
| Open repository | this one, MIT, all written during the hackathon (since 13 December) |
| Demo video | [the film, 4 minutes](https://github.com/AlexLeDevDu22/BLIN/releases/tag/checkpoint-2) |
| Pitch and go-to-market | [docs/PROPOSAL.md](docs/PROPOSAL.md) §5: who buys, why, and the first three steps |
| What is live, tested, simulated or calculated | [one table](README.md#where-it-stands) |

## By criterion

### Incentive mechanism (30 %)

- **Paid for work, not for being there.** `layers held × words kept`, once an audit has passed. Waiting, declaring a fast machine or being on probation pays nothing.
- **Checked by computing again.** The layer and the request are drawn after the work: nobody knows what will be looked at. 26,051 audits in 75 hours, no honest machine accused.
- **Cheating pays less.** One day of each strategy on the validator's own code: lighter weights 0 %, one answer in ten made up 0 to 3 %, the best cheat we know 57 % of honest pay when users ask half of the questions.
- **Copying weights does not pay.** Each machine is paid at an hour drawn at random from the secrets of all the validators. Same pay for the machines, **37 % at best for the copier** instead of 102 % (simulated on the chain's own rules).
- **Pay is linear**, so splitting a machine into several keys brings nothing, and neither does being large.
- **59 attacks written down**, each with its defence and an automatic test, and [an open challenge](.github/ISSUE_TEMPLATE/cheat.md) for the sixtieth.
- Read [docs/INCENTIVE.md](docs/INCENTIVE.md), its first page is enough. Run `tests/test_attacks.py`, `tests/test_audit.py`, `scripts/strategies.py`, `scripts/copiers.py`.

### Technical execution (25 %)

- **A real giant, cut in 14, with its receipt.** DeepSeek V4 Flash, 291 billion parameters, answered from 14 computers that could not hold a fifth of it each. [The run](https://github.com/AlexLeDevDu22/BLIN/actions/runs/53019373486) can be started again by anybody, and [its answer](evidence/giant-2026-12-31/) checked anywhere.
- **Live, each answer comes with its receipt.** GitHub asks subnet 733 questions every day, computes a layer of each machine again, and [keeps what it finds](https://github.com/AlexLeDevDu22/BLIN/tree/live).
- **No validator is in charge.** All of them compute the same plan from the same signed facts, two thirds of the stake make it valid, and machines obey nothing else. Tested with real programs: the largest of four validators is killed,
  the answers of the others go on (`tests/test_together.py`). With 64 validators and 1,000 machines, 21 validators lying: every machine at work (`scripts/council.py`, messages simulated).
- **The cut changes nothing.** 150 small models of 143 architectures, cut everywhere they can be, give the same bits as the whole: `tests/test_architectures.py`.
- **Nine models, the giants included**, up to Kimi K3.1 Pro. Each one wakes up by the vote of the validators as soon as the machines present can hold it. Mistral 5, released on 17 December with a new architecture, was cut twelve days later.
- **Nine optimizations, each with its measure**: [docs/PERFORMANCE.md](docs/PERFORMANCE.md). 2.8 times more words per second for a user on a simulated line.
- **Machines come and go.** An answer goes on elsewhere from its last word: `tests/test_move.py`, `tests/test_silent.py`.
- **A product**: an API that speaks OpenAI's format, one command to join on Linux and Mac, [an app on the App Store](https://apps.apple.com/app/blin-miner/id6849986822), and [a kit for twenty borrowed computers](mission/README.md).

### Market relevance (15 %) and go-to-market (10 %)

- **A pain that is measured.** 11 of 31 endpoints of commercial providers did not give the answers of the published weights ([ICLR 2025](https://arxiv.org/abs/2410.20247v2)). We did it to ourselves: a copy in 6 bits changes 1.2 % of 600 answers, an honest machine with another chip 1.0 %. One check of one layer lets 0.8 % of such copies pass.
- **Customers with a name.** Six subnets score or judge their miners with an open model that somebody else runs. We read the code of 120 of them: [docs/DEMAND.md](docs/DEMAND.md).
- **They can pay without leaving the chain**: in gamma, signed with the key they already have, even with a share of their emission. BLIN describes itself in the format of Bittensor's services: `btcli` reads it without any code of ours.
- **Then work that reads a lot and can wait**, such as extracting fields from documents, sorting messages, checking: [docs/PROPOSAL.md](docs/PROPOSAL.md) §5.

### Bittensor fit (10 %)

- **Many validators, all equal.** Tested from 2 to 64, which is Bittensor's maximum. The votes follow the stake, as Yuma consensus does.
- **They agree on the work**: two other validators, on other computers, chips and another network, gave the same verdict 3,689 times of 3,689 ([the logs](evidence/testnet-733/)).
- **It uses what the chain now has**: commit-reveal and Yuma 3 against copiers, services and gamma for the customers, the split of the emission for the owners of small cards.
- **Why it takes Bittensor**: strangers bring a part of a model each, and it is worth nothing without the others. The emission pays a line from its first day.

### Scalability and sustainability (10 %)

- **Beyond emissions.** Customers burn alpha, the chain mints some. At the price of the median subnet, 389 machines with full lines are enough for the first to equal the second (calculated): [docs/ECONOMY.md](docs/ECONOMY.md).
- **The split of the emission is chosen by calculation.** With the 41 % that a subnet starts with, a used RTX 4090 at home would lose money in Germany. With the 80 % for the machines that we plan after a year, it keeps $1.17 to $2.81 a day,
  and earns as much for each dollar of hardware as an owner who has 40 % of the network (calculated, 1,000 machines, customers as the only income).
- **What the network would give**, calculated: for 10,000 people at once on DeepSeek V4 Pro, 334 lines of 11 NVIDIA H200 write 165,000 tokens per second in all, 8.7 times more than the same machines each working alone. The gap grows with the crowd: on one such line, 4.1 times more for one person, 8.7 for 30.
- **What a line would give**, calculated: DeepSeek V4 Pro on 8 NVIDIA B200 in one city, 25 tokens per second for each of 16 people at once; a thousand such lines, 24.2 billion tokens a day. Two lines of other teams, on real cards, went [faster than what we count](docs/SIMULATION.md#compared-with-real-measures).
- **Nothing grows with the network**: regions of 500 machines at most, and lines made of neighbours. A hundred thousand machines played on the validator's own code and a virtual clock write 76.7 billion words a day (simulated): [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) §10.
