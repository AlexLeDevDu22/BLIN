title: A network on one computer
description: Run BLIN's whole network on your computer with Docker: a local chain, a validator, six simulated machines. Unplug one, or add a cheater.
---
# A network on one computer

A local chain, a validator and six simulated machines that share a model none of them can hold. You can unplug one in the middle of an answer, or watch a cheater get caught.

It needs [Docker](https://www.docker.com/) with about 8 GB of memory, on Linux, macOS or Windows.

```sh
git clone https://github.com/AlexLeDevDu22/BLIN && cd BLIN
scripts/demo.sh up
```

Count ten minutes the first time, then open `http://localhost:8765`.

## Play with it

| Command | |
|---|---|
| `scripts/demo.sh cheat` | Adds a machine that works honestly for 90 seconds, then cheats |
| `scripts/demo.sh unplug workstation` | Cuts a machine off. The answer goes on without it |
| `scripts/demo.sh plug workstation` | Brings it back |
| `scripts/demo.sh logs` | Follows what each program says |
| `scripts/demo.sh down` | Stops and removes everything but the model |

The six machines are `workstation`, `gpu-server`, `cpu-server`, `mini-pc`, `old-pc` and `old-server`.

## Two views

- **Live** shows the lines, the words that cross the machines, the checks and the pay.
- **Lab** is yours: ask a question on the line of your choice, compare with the whole model, add or change machines.

## Use it from a program

The same API as the test network, on your computer:

```sh
export OPENAI_BASE_URL=http://localhost:8765/v1
export OPENAI_API_KEY=none
```
