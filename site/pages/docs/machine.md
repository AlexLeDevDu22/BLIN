title: Install the client
description: Lend a Linux machine or a Mac to BLIN's test network with one command. No wallet, no account, no port to open.
---
# Install the client

One command, on Linux or a Mac. No wallet, no account, no port to open.

```sh
curl -fsSL https://raw.githubusercontent.com/AlexLeDevDu22/BLIN/main/scripts/install.sh | sh
```

Then:

```sh
blin
```

You see your machine join, the layers it receives, the words that cross it and the checks it passes.

## What it needs

| | |
|---|---|
| **System** | Linux or macOS, on x86 or Arm |
| **Tools** | `git`, `cmake` and a C++ compiler. The installer says how to get what is missing |
| **Memory** | 1 GiB lent by default. [Lend more](/docs/cli/) with `--memory` |
| **Graphics card** | Optional. NVIDIA (CUDA), AMD (ROCm) and Apple (Metal) are found by the installer |

It builds the engine on your machine, for your processor and your card. Count a few minutes the first time.

## What happens next

1. The client makes a key and keeps it on your machine. The subnet registers it.
2. The validators time your machine on real layers.
3. It downloads the layers that it is given, and nothing else.
4. It passes three checks in a row, then joins a line and serves people.

You do not choose the model: the network gives your machine the layers where it helps most.

## Stop, update, remove

- **Stop** with `Ctrl+C`. The answers in progress go on elsewhere.
- **Update**: nothing to do. `blin` updates itself when it starts, and every few hours.
- **Remove** it with its layers: delete `~/.local/share/blin`, `~/.local/bin/blin`, `~/.cache/blin`, which holds the layers, and `~/.config/blin`, which holds your key.

**Test version: the points have no value.**
