# The giants: the largest open models on a line of big machines

BLIN is made for models that no single machine can hold. This page says how large they are, how many machines each one
needs, and what a network of thousands of machines would give. **These are calculations.** What we have measured so far, on
small models and small devices, is in [MEASURES.md](MEASURES.md) and [PERFORMANCE.md](PERFORMANCE.md).

The formula is in one file, [`site/public/giants.js`](../site/public/giants.js): the website uses it, and
`tests/test_site.py` checks that this page and the website say what it gives.

## The models

Sizes of the files published by their authors on Hugging Face, read on 22 December 2026.

| Model | Parameters | Used by one token | Files | Layers |
|---|---|---|---|---|
| [Kimi K3.1 Pro](https://huggingface.co/moonshotai/Kimi-K3.1-Pro) | 2.78 trillion | 104 billion | 1,561 GB | 93 |
| [DeepSeek V4 Pro](https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro) | 1.6 trillion | 49 billion | 865 GB | 61 |
| [GLM 5.3](https://huggingface.co/zai-org/GLM-5.3) | 753 billion | 51 billion | 756 GB | 78 |

They are **mixtures of experts**: a token uses a few percent of the weights. This is what makes them fit for BLIN. Memory
decides how many machines are needed, and a machine that holds a part of the model has little to compute for each token.

## How many machines hold them

A machine keeps a tenth of its memory for itself and for the conversations.

| One kind of machine | Memory speed | Kimi K3.1 Pro | DeepSeek V4 Pro | GLM 5.3 |
|---|---|---|---|---|
| 512 GB workstation (Mac Studio M5 Ultra) | 1,200 GB/s | 4 | 2 | 2 |
| 128 GB AI mini PC (DGX Spark) | 273 GB/s | 16 | 8 | 8 |
| 96 GB GPU workstation (RTX PRO 6000) | 1,792 GB/s | 19 | 11 | 9 |
| 32 GB gaming PC (RTX 5090) | 1,792 GB/s | 93 | 31 | 39 |

A real line mixes them. The planner gives each machine the layers that it can hold and compute in time.

## What a network gives

Three machines in ten are 512 GB workstations, four are GPU workstations and three are AI mini PCs (an assumption). They all
serve the same model.

| Machines | Model | Copies awake | People answered at once | Tokens a day |
|---|---|---|---|---|
| 1,000 | Kimi K3.1 Pro | 114 | 1,630 | 565 million |
| 10,000 | Kimi K3.1 Pro | 1,147 | 15,400 | 5.7 billion |
| 10,000 | DeepSeek V4 Pro | 2,238 | 16,200 | 12 billion |
| 100,000 | Kimi K3.1 Pro | 11,480 | 144,000 | 57 billion |
| 100,000 | DeepSeek V4 Pro | 22,386 | 151,000 | 123 billion |

One person then reads about 4 tokens per second from Kimi K3.1 Pro and 9 from DeepSeek V4 Pro; people read at about 5. On a
line of 512 GB workstations only, it is 6 and 13.

## The formula

For each pass, a machine:

1. **reads the weights** of its layers that the tokens of the pass need, at 55 % of its memory speed. A token chooses 16
   experts of 896 in each layer of Kimi K3.1 Pro; the tokens of a pass choose different ones, so a pass of five tokens reads
   240 GB in all, where one token would read 141;
2. **computes**, at 55 % of its speed in single precision;
3. **sends the result to the next machine**: half a round trip in the network, plus 2 ms. The round trip comes from our simulation
   of the Earth ([ARCHITECTURE.md](ARCHITECTURE.md), section 10): 39 ms with 1,000 machines, 32 ms with 10,000.

A pass carries five tokens: the current one and four drafts, guessed by a small model. The giant checks them together. We
count **2.9 tokens kept per pass**, the lowest result among the eight tests published for
[a draft trained for Kimi K3.1 Pro](https://huggingface.co/Inferact/Kimi-K3.1-Pro-DSpark).

While a machine works on one pass, the others work on the passes of other people: the slowest machine of the line sets how many
people it serves.

## What could make it wrong

- **Not run at full size yet.** The engine cuts these models without changing a bit, checked on tiny models with their exact
  structure and random weights ([MEASURES.md](MEASURES.md), section 12). The real weights so far: 0.8 billion parameters.
- **Direct links between machines** are assumed. Today every step goes through the validator, which doubles the wait.
- **The first word is not counted**: a long question has to cross the line too.
- **Everyone does not ask at the same time.** The figures are those of a full network.

A known point of comparison: Kimi K2 Thinking (1 trillion parameters) was
[measured at 28.3 tokens per second](https://jeffgeerling.com/blog/2025/15-tb-vram-on-mac-studio-rdma-over-thunderbolt-5) on four
Mac Studios in one room, joined by cables. They compute each layer together, which needs waits a thousand times shorter than the
internet's. On the internet the machines take turns, and serve many people instead of one very fast.

Machines: [Mac Studio](https://www.apple.com/mac-studio/specs/), [DGX Spark review](https://www.tomshardware.com/pc-components/gpus/nvidia-dgx-spark-review/2),
[comparison with the RTX PRO 6000](https://www.digitalapplied.com/blog/dgx-spark-vs-m5-max-vs-rtx-6000-blackwell-local-ai-2026).
