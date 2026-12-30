# For judges

BLIN is a Bittensor subnet (testnet, NetUID **733**) that cuts an open AI model by layers across machines that do not trust each other, checks the work by computing
a part of it again, and pays only what has been checked. **2026 Bittensor Global Hackathon, Track 1.**

## In five minutes

| Minute | Open or run | What you see |
|---|---|---|
| 1 | [blin.garinio.com](https://blin.garinio.com), then [/simulation](https://blin.garinio.com/simulation/) | the idea, then **the same machines, the traditional way and with BLIN**: 8.7 times more words of DeepSeek V4 Pro for 10,000 people (calculated). Pick another AI or crowd, and see below where the traditional way loses its time |
| 2 | [blin.garinio.com/network](https://blin.garinio.com/network) | the subnet now: words crossing the machines, audits, weights, the other validators' verdicts |
| 3 | [the tests](https://github.com/AlexLeDevDu22/BLIN/actions/workflows/tests.yml) | a real model cut in pieces, cheats and a lying validator, on GitHub's computers, x86 and Arm, at every push |
| 4 and 5 | `uv sync && scripts/build_engine.sh && uv run python scripts/verify.py` | real work of the testnet **computed again on your computer**, the counters added up, and the chain read without a key |

Building the engine takes a few more minutes the first time, and the small model weighs 0.8 GB.

## The deliverables

| Asked | Here |
|---|---|
| Working subnet on testnet | NetUID **733**, on a rented server since 26 December |
| Open repository | this one, MIT, all written during the hackathon (since 13 December) |
| Demo video | [the film, 4 minutes](https://github.com/AlexLeDevDu22/BLIN/releases/tag/checkpoint-2) |
| Pitch and go-to-market | [docs/PROPOSAL.md](docs/PROPOSAL.md) §5: who pays, what a machine earns, the first three steps |

## By criterion

### Incentive mechanism (30 %)

- **Paid for work, not for being there.** `layers held × words kept`, once an audit has passed. Waiting, declaring a fast machine or being on probation pays nothing.
- **Checked by computing again.** The layer and the request are drawn after the work: nobody knows what will be looked at. 26,051 audits in 75 hours, no honest machine accused.
- **Cheating pays less.** One day of each strategy on the validator's own code: lighter weights 0 %, one answer in ten made up 0 to 3 %, the best cheat we know 57 % of honest pay
  when users ask half of the questions, 92 % when they ask a tenth.
- **Copying weights does not pay.** The known weakness of subnets whose ranking is stable: a copier earned 102 % of an honest validator. Each machine is now paid at an hour drawn at random, told only to validators that prove
  they computed. Same pay for the machines, **37 % at best for the copier** (simulated on the chain's own rules): `tests/test_copiers.py`, [INCENTIVE](docs/INCENTIVE.md#why-copying-does-not-pay).
- **47 attacks written down**, each with an automatic test. What the defences do not stop is written too (INCENTIVE §7).
- Read [docs/INCENTIVE.md](docs/INCENTIVE.md), its first page is enough. Run `tests/test_attacks.py`, `tests/test_audit.py`, `scripts/strategies.py`, `scripts/copiers.py`.

### Technical execution (25 %)

- **The cut changes nothing.** 150 small models of 143 architectures, cut everywhere they can be, give the same bits as the whole: `tests/test_architectures.py`.
- **A real giant, cut in 14.** DeepSeek V4 Flash, 291 billion parameters, answered from 14 computers that could not hold a fifth of it each: [the run](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52662654143), [MEASURES](docs/MEASURES.md) §19.
- **New models come fast.** Mistral 5 was released on 17 December, with a new architecture. Twelve days later BLIN cuts it after every layer, to the last bit (tiny copy, random weights; not yet its real ones).
- **Nine optimizations, each with its measure**, and what did not work: [docs/PERFORMANCE.md](docs/PERFORMANCE.md). 2.8 times more words per second for a user on a simulated line.
- **Machines come and go.** An answer goes on elsewhere from its last word: `tests/test_move.py`, `tests/test_silent.py`.
- **A kit for twenty borrowed computers** ([mission/](mission/README.md)): one USB key, one command each, and everything is erased at the end. It is rehearsed whole
  [on GitHub](https://github.com/AlexLeDevDu22/BLIN/actions/workflows/mission.yml), Fedora and Ubuntu, x86 and Arm, with seven computers simulated on one, and once more behind a firewall that lets nobody call them: a model of 9 billion parameters cut in six, a
  machine killed in the middle of an answer that goes on elsewhere, a cheater caught within 25 seconds, and nothing left on the disks.
- **A product**: an API that speaks OpenAI's format, one command to join on Linux and Mac, [an app on the App Store](https://apps.apple.com/app/blin-miner/id6849986822).

### Market relevance (15 %) and go-to-market (10 %)

- **One market first: work that reads a lot and writes little**, such as extracting fields from documents, sorting messages, checking. At the lowest price of the market, a workstation would
  earn 4 times its electricity there with DeepSeek V4 Pro, and lose money on plain writing. Simulated, with its assumptions: [docs/PROPOSAL.md](docs/PROPOSAL.md) §5.
- **259 of the 300** most downloaded open models that write text can be cut by BLIN's engine: [docs/MODELS.md](docs/MODELS.md).

### Bittensor fit (10 %)

- **Many validators.** Any validator of the subnet checks the first one by itself, on one processor core, and writes its own weights. Tested from 2 to 64, which is Bittensor's maximum:
  as soon as the others hold most of the stake, a first validator that lies gives nothing to its friend, and its victim is paid (simulated on the real code). `tests/test_validators.py`
- **Live**: a second validator, on another computer, chip and network, gave the same verdict 551 times of 551 ([its log](evidence/testnet-733/second-validator.log)).
- **Why it takes Bittensor**: strangers bring a part of a model each, and it is worth nothing without the others. Emissions pay a line from its first day.

### Scalability and sustainability (10 %)

- **What the network would give**, calculated: for 10,000 people at once on DeepSeek V4 Pro, 334 lines of 11 NVIDIA H200 write 165,000 tokens per second in all, 8.7 times more than the same machines each working alone. The gap grows with the crowd: on one such line, 4.1 times more for one person, 8.7 for 30. More people, more lines.
- **What a line would give**, calculated: DeepSeek V4 Pro on 8 NVIDIA B200 in one city, 25 tokens per second for each of 16 people at once; a thousand such lines, 24.2 billion tokens a day.
  [Try others](https://blin.garinio.com/simulation/), and read [how we count](docs/SIMULATION.md).
- **Nothing grows with the network**: regions of 500 machines at most, each with its relay. One process relays the work of about 575 machines (measured).
- **A hundred thousand machines** played on the validator's own code and a virtual clock: 76.7 billion words a day (simulated): [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) §10.

## What we do not claim

- **A giant has answered, but not on the testnet, and not on graphics cards.** On 30 December DeepSeek V4 Flash (291 billion parameters, real weights compressed to 97 GB) answered from 14 of GitHub's computers of 16 GB, linked by the internet alone: 3 right answers of 3, up to 21 people at once, the 14 machines all checked and none refused ([the run](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52662654143)). It shows that the cut, the relay and the audits hold on a real giant. It is not a speed test: 4 processor threads per machine are slow, and the times are in [MEASURES.md](docs/MEASURES.md) §19. The testnet serves Qwen3.5-0.8B, and the speeds of giants on graphics cards are calculated.
- **One NVIDIA card has been tried**, a T4 that Google lends: 1,500 honest audits of 1,500 pass, and the cheats are caught, or in doubt the first time for 6-bit weights ([MEASURES](docs/MEASURES.md) §20). Not a giant on such cards, nor one on the testnet, nor an AMD card.
- Real layers of Qwen3.5 122B and 397B and GLM 5.3 (753 billion) load and compute with their real weights (`mission/ladder.py`): layers, not a whole answer. Qwen3.5 35B gives [the same scores to the last bit](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52633004156) whole and cut in four.
- The testnet's machines and validators are all ours, and the first validator holds most of the stake. There is no paying customer yet.
- Whatever is simulated says so where it is written. More limits: [docs/INCENTIVE.md](docs/INCENTIVE.md) §7.
