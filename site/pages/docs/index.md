title: Documentation
description: Everything to use BLIN, lend it a machine or run a part of the network: API, command line, validators, and how to check our work.
---
# Documentation

BLIN runs open AI models that are too large for one machine, by cutting them between several. It is a subnet of Bittensor: today on the testnet, under the number 733.

There are three ways in.

| You want to | Start with | You need |
|---|---|---|
| **Use a model** from a program | [Quickstart](/docs/quickstart/), then the [API](/docs/api/) | Nothing: the test address is open |
| **Lend a machine** | [Install the client](/docs/machine/) | Linux, a Mac or an iPhone |
| **Run a part of the network** | [Run a validator](/docs/validator/) | A key registered on the subnet |

## How a request travels

1. Your program sends a question to a **validator**, in the format of OpenAI's API.
2. The validator chooses a **line**: a few machines that hold the whole model together.
3. Each word crosses the line and comes back. You receive it as it is written.
4. Later, a validator draws one layer of one of these machines and **computes it again**. The machine is paid if the numbers match.

{{ slabs([5, 6, 4], step=9, gap=40, tall=80, deep=48, on=(2, 8, 13), word=True, w=520, label=["miner 1", "miner 2", "miner 3"]) }}

[How it works](/how-it-works/) tells this in pictures, page by page.

## Test version

The testnet is for trials. Its points have no value, its machines come and go, and its texts are not secret: read [security and privacy](/docs/security/) before you send anything.
