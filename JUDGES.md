# For judges

BLIN is a Bittensor subnet (testnet, NetUID **733**) that cuts an open AI model by layers across machines that do not trust each other, checks the work by computing
a part of it again, and pays only what has been checked. **2026 Bittensor Global Hackathon, Track 1.**

## In five minutes

| Minute | Open or run | What you see |
|---|---|---|
| 1 | [blin.garinio.com](https://blin.garinio.com), then [/simulation](https://blin.garinio.com/simulation/) | the idea, then **the same machines, the traditional way and with BLIN**: 8.7 times more words of DeepSeek V4 Pro for 10,000 people (calculated) |
| 2 | [How it works](https://blin.garinio.com/how-it-works/), then [the live network](https://blin.garinio.com/network) | the mechanism in pictures, then the subnet now: words crossing the machines, audits, weights |
| 3 | [the tests](https://github.com/AlexLeDevDu22/BLIN/actions/workflows/tests.yml) | a real model cut in pieces, cheats, lying validators, on GitHub's computers, x86 and Arm, at every push |
| 4 and 5 | `uv sync && scripts/build_engine.sh && uv run python scripts/verify.py` | real work of the testnet **computed again on your computer**, and the chain read without a key |

## The deliverables

| Asked | Here |
|---|---|
| Working subnet on testnet | NetUID **733** |
| Open repository | this one, MIT, all written during the hackathon (since 13 December) |
| Demo video | [the film, 4 minutes](https://github.com/AlexLeDevDu22/BLIN/releases/tag/checkpoint-2) |
| Pitch and go-to-market | [docs/PROPOSAL.md](docs/PROPOSAL.md) §5: who pays, what a machine earns, the first three steps |

## By criterion

### Incentive mechanism (30 %)

- **Paid for work, not for being there.** `layers held × words kept`, once an audit has passed. Waiting, declaring a fast machine or being on probation pays nothing.
- **Checked by computing again.** The layer and the request are drawn after the work: nobody knows what will be looked at. 26,051 audits in 75 hours, no honest machine accused.
- **Cheating pays less.** One day of each strategy on the validator's own code: lighter weights 0 %, one answer in ten made up 0 to 3 %, the best cheat we know 57 % of honest pay when users ask half of the questions.
- **Copying weights does not pay.** Each machine is paid at an hour drawn at random from the secrets of all the validators. Same pay for the machines, **37 % at best for the copier** instead of 102 % (simulated on the chain's own rules).
- **Small owners are not crushed.** Pay is linear. Among 100, 500 and 1,000 machines, an RTX 4090 at home earns more for each dollar of hardware than the cards of an owner who has 40 % of the network,
  with customers as the only income (calculated): [docs/ECONOMY.md](docs/ECONOMY.md).
- **59 attacks written down**, each with its defence and an automatic test.
- Read [docs/INCENTIVE.md](docs/INCENTIVE.md), its first page is enough. Run `tests/test_attacks.py`, `tests/test_audit.py`, `scripts/strategies.py`, `scripts/copiers.py`.

### Technical execution (25 %)

- **No validator is in charge.** All of them compute the same plan from the same signed facts, two thirds of the stake make it valid, and machines obey nothing else. Tested with real programs: the largest of four validators is killed,
  the answers of the others go on (`tests/test_together.py`). With 64 validators and 1,000 machines, 21 validators lying: every machine at work (`scripts/council.py`, messages simulated).
- **The cut changes nothing.** 150 small models of 143 architectures, cut everywhere they can be, give the same bits as the whole: `tests/test_architectures.py`.
- **A real giant, cut in 14.** DeepSeek V4 Flash, 291 billion parameters, answered from 14 computers that could not hold a fifth of it each: [the run](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52662654143).
- **Nine models, the giants included**, up to Kimi K3.1 Pro. Each one wakes up by the vote of the validators as soon as the machines present can hold it. Mistral 5, released on 17 December with a new architecture, was cut twelve days later.
- **Nine optimizations, each with its measure**: [docs/PERFORMANCE.md](docs/PERFORMANCE.md). 2.8 times more words per second for a user on a simulated line.
- **Machines come and go.** An answer goes on elsewhere from its last word: `tests/test_move.py`, `tests/test_silent.py`.
- **A product**: an API that speaks OpenAI's format, one command to join on Linux and Mac, [an app on the App Store](https://apps.apple.com/app/blin-miner/id6849986822), and [a kit for twenty borrowed computers](mission/README.md).

### Market relevance (15 %) and go-to-market (10 %)

- **One market first: work that reads a lot and can wait**, such as extracting fields from documents, sorting messages, checking: [docs/PROPOSAL.md](docs/PROPOSAL.md) §5.
- **259 of the 300** most downloaded open models that write text can be cut by BLIN's engine: [docs/MODELS.md](docs/MODELS.md).

### Bittensor fit (10 %)

- **Many validators, all equal.** Tested from 2 to 64, which is Bittensor's maximum. The votes follow the stake, as Yuma consensus does.
- **They agree on the work**: two other validators, on other computers, chips and another network, gave the same verdict 3,689 times of 3,689 ([the logs](evidence/testnet-733/)).
- **Why it takes Bittensor**: strangers bring a part of a model each, and it is worth nothing without the others. Emissions pay a line from its first day.

### Scalability and sustainability (10 %)

- **What the network would give**, calculated: for 10,000 people at once on DeepSeek V4 Pro, 334 lines of 11 NVIDIA H200 write 165,000 tokens per second in all, 8.7 times more than the same machines each working alone. The gap grows with the crowd: on one such line, 4.1 times more for one person, 8.7 for 30. More people, more lines.
- **What a line would give**, calculated: DeepSeek V4 Pro on 8 NVIDIA B200 in one city, 25 tokens per second for each of 16 people at once; a thousand such lines, 24.2 billion tokens a day.
  [Try others](https://blin.garinio.com/simulation/), and read [how we count](docs/SIMULATION.md).
- **Nothing grows with the network**: regions of 500 machines at most, and lines made of neighbours.
- **A hundred thousand machines** played on the validator's own code and a virtual clock: 76.7 billion words a day (simulated): [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) §10.
