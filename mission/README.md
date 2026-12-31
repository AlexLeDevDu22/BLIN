# A mission: many computers, lent for an hour

For one afternoon, twenty computers that are not ours become a network of BLIN, run the largest model that they can hold together, are measured, and are left
exactly as they were. This folder is what it takes: one USB key, one command on each computer, one on the laptop that pilots.

```
 the laptop (pilot.py)            says what to do, shows everything, writes the report. It runs no part of the model.
      │
      ├── one computer (chief.py)       the validator of blin/validator.py: cuts the model, asks, checks, pays
      └── all the others (agent.py)     the miner of blin/miner.py: each downloads and computes only its layers
```

| File | What it does |
|---|---|
| `key.sh` | Prepares the USB key: the kits for x86-64 and Arm Linux, the start script, the code of the mission |
| `screen.py` | What each computer shows: what it gives, the AIs that those present can run, its layers, the words that go through (`python -m mission.screen` to see it) |
| `start.sh` | On each computer: unpacks the kit on its own disk, starts it, and lets the key go. No administrator, nothing in the home folder |
| `agent.py` | Obeys the pilot; deletes its folder when told to, on Ctrl-C, when the session ends, or when the pilot is gone for 45 minutes |
| `chief.py` | The validator, with a test protocol: one person, a long text, a crowd, a machine killed in the middle of an answer, an audit of every machine, an answer that keeps its receipt, a cheater |
| `ladder.py` | The models from 0.8 to 2,780 billion parameters, and which of them these computers can hold: the planner of the network answers |
| `pilot.py` | The screen, the order of the tests, `results.json` and `report.md` |
| `kit.sh`, `rehearse.sh` | How the kit is made, and a whole mission in containers: both run on GitHub at every change ([mission.yml](../.github/workflows/mission.yml)) |

What is real, and what is not: the engine, the planner, the direct links, the audits and the computation of the pay are those of the network. The chain is
not used: these computers have keys of the day, and their weights are computed and shown, not written on chain. A machine starts to be paid after one audit
instead of three, because each takes the validator the download of a layer of a giant.

The step by step is in French: [LISEZMOI.md](LISEZMOI.md).
