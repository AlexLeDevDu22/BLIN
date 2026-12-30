# The giants: the largest open models on a line of large machines

BLIN is made for models that no single machine can hold. This page says how large they are, how many machines each one needs,
and what a network of thousands of machines gives. **The sizes are read in the published files. The networks are simulated**: the
planner is the one that runs in BLIN, the machines are not real. What we have measured so far is in [MEASURES.md](MEASURES.md) and
[PERFORMANCE.md](PERFORMANCE.md).

## The models

What our engine reads in the header of the files that their makers publish on Hugging Face (`scripts/giants.py`, 23 December 2026):

| Model | Parameters | Used by one word | Weighs | Read for one word | Layers |
|---|---|---|---|---|---|
| [Kimi K3.1 Pro](https://huggingface.co/moonshotai/Kimi-K3.1-Pro) | 2.78 trillion | 104 billion | 1,560 GB | 135 GB | 93 |
| [DeepSeek V4 Pro](https://huggingface.co/deepseek-ai/DeepSeek-V4-Pro) | 1.6 trillion | 49 billion | 865 GB | 38 GB | 61 |
| [GLM 5.3](https://huggingface.co/zai-org/GLM-5.3) | 753 billion | 40 billion | 803 GB | 42 GB | 78 |
| [DeepSeek V4.1 Flash](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214) | 748 billion | 16 billion | 507 GB | 12 GB | 40 |

GLM 5.3 is counted in 8 bits, and so is what is not an expert in DeepSeek V4.1 Flash. They are **mixtures of experts**: a word wakes a few percent of the weights. This is what makes them fit
for BLIN. Memory decides how many machines are needed, and each of these machines has little to compute for a word.

**DeepSeek V4.1 Flash** is the newest: [one of its copies](https://huggingface.co/unsloth/DeepSeek-V4.1-Flash-1214-GGUF), published on 14 December, was downloaded two
million times in ten days. 209 GB of it are a table of groups of words, of which a word reads 48 rows. This table stays on the disk of
the first machine of a line. The other 298 GB go in the memory of the machines.

## How many machines hold them

A machine lends nine tenths of its memory. A layer is not cut in two.

| One kind of machine | Memory speed | Kimi K3.1 Pro | DeepSeek V4 Pro | GLM 5.3 | DeepSeek V4.1 Flash |
|---|---|---|---|---|---|
| 512 GB workstation (Mac Studio M5 Ultra) | 1,200 GB/s | 4 | 2 | 2 | 1 |
| 128 GB AI mini PC (DGX Spark) | 273 GB/s | 16 | 8 | 10 | 3 |
| 96 GB GPU workstation (RTX PRO 6000) | 1,792 GB/s | 19 | 11 | 10 | 5 |
| 32 GB gaming PC (RTX 5090) | 1,792 GB/s | 93 | 29 and a larger one | too small | too small |

Some layers cannot be separated: the first three of DeepSeek V4 Pro (42 GB), those of GLM 5.3 four by four (41 GB), and those of DeepSeek V4.1 Flash,
which is cut in nine places only (the largest group weighs 44 GB).

A real line mixes them. The planner gives each machine the layers that it can hold and compute in time.
**[Build your own line](https://blin.garinio.com/simulation/)** and see how fast it would answer ([SIMULATION.md](SIMULATION.md)).

## What a network gives

Machines spread over the Earth where people live: three in ten are 512 GB workstations, four have a 96 GB card, three are AI mini
PCs (an assumption). They all serve the same model. BLIN's planner makes the lines of each region, with direct links between neighbours.

| Machines | Model | Copies awake | People answered at once | Tokens a day | Each person, network full: tokens/s | A person alone: tokens/s |
|---|---|---|---|---|---|---|
| 1,000 | Kimi K3.1 Pro | 105 | 2,590 | 165 million | 1.4 | 3.4 |
| 1,000 | DeepSeek V4 Pro | 203 | 5,820 | 774 million | 2.8 | 13.0 |
| 1,000 | GLM 5.3 | 213 | 5,700 | 722 million | 2.4 | 12.4 |
| 1,000 | DeepSeek V4.1 Flash | 473 | 10,400 | 2.64 billion | 4.5 | 21.0 |
| 10,000 | Kimi K3.1 Pro | 1,025 | 22,500 | 1.67 billion | 1.7 | 3.9 |
| 10,000 | DeepSeek V4 Pro | 2,037 | 46,300 | 7.74 billion | 3.2 | 17.0 |
| 10,000 | GLM 5.3 | 2,118 | 40,800 | 7.1 billion | 3.3 | 15.0 |
| 10,000 | DeepSeek V4.1 Flash | 4,679 | 69,700 | 25.7 billion | 6.6 | 36.3 |
| 100,000 | Kimi K3.1 Pro | 10,414 | 228,000 | 17.9 billion | 1.7 | 4.1 |
| 100,000 | DeepSeek V4 Pro | 20,190 | 403,000 | 76.7 billion | 3.7 | 17.7 |
| 100,000 | GLM 5.3 | 21,184 | 320,000 | 69.5 billion | 4.7 | 16.6 |
| 100,000 | DeepSeek V4.1 Flash | 46,175 | 526,000 | 253 billion | 9.4 | 38.4 |

- **A larger network is faster for everyone**, because neighbours are closer: from one machine to the next, a word of Kimi K3.1 Pro travels
  28 ms among 1,000 machines and 12 ms among 100,000.
- **The network is made to serve many people, not one very fast.** While a machine works on the word of one person, the others work for others.
  People read about 5 tokens per second.
- **What a word reads decides the speed**: DeepSeek V4 Pro reads 3.5 times less than Kimi K3.1 Pro, and DeepSeek V4.1 Flash 3.2 times less again, on lines of
  two machines.

To make this table: `uv run python scripts/scale.py world --model kimi-k3.1-pro glm-5.3 deepseek-v4.1-flash deepseek-v4-pro --devices 100 1000 10000 100000`.

## How it is counted

1. **The model.** What each layer weighs, what it reads for a word, and what crosses each cut come from the header of the published file.
2. **The time of a layer.** We timed layers of DeepSeek V4 Flash at their true size on the chip of an M5 ([MEASURES.md](MEASURES.md) §12).
   A layer of another model takes as much more or less time as it reads more or less: checked on a layer of DeepSeek V4.1 Flash (7.6 GB), 2.6 to 3.0 ms
   for a word where we count 2.7. Another machine takes as much more or less time as its memory is slower or faster. We count 70 % of the speed that its maker gives.
3. **The network.** 0.032 ms of round trip per km up to 1,000 km, then the speed of light in a fibre that makes detours, and 1 to 6 ms for each
   machine to reach the internet. Uploads of 50 to 1,000 Mbit/s.
4. **The lines.** BLIN's planner makes them, region by region. The validator's own code then runs one region of 40 machines on a virtual
   clock, answers included; what it makes of the planner's promise gives the last three columns.

**Drafts.** DeepSeek V4 Pro and GLM 5.3 have a layer that guesses the next words; Kimi K3.1 Pro has none. A line that waits for the network
gains from them: the guesses travel together. A full line does not: in a mixture of experts, three words wake three times the experts and cost
2.4 times one, for 2.1 words kept. So a line guesses when it has time to spare, and stops when it is full.

## What could make it wrong

- **One giant has run on BLIN, on processors.** DeepSeek V4 Flash, with its real weights, answered from 14 computers of 16 GB ([MEASURES.md](MEASURES.md) §19). No giant has run on
  graphics cards. The engine cuts the others without changing a bit, checked on tiny models with their exact structure and random weights, and on the real weights of a mixture of experts of 35 billion parameters.
- **The speed of large cards is an assumption**, as is the share of each kind of machine.
- **How often the guesses are right** is measured on our small model, not on these.
- **Direct links** have run between computers of one network, not yet between cities.
- **The table of DeepSeek V4.1 Flash** is counted as if its disk took no time, and only machines with 209 GB free on it are given the beginning of the model. A whole
  model computes only the last words of a question in its second half; ours computes them all once it is cut.
- **Everyone does not ask at the same time.** "People answered at once" is a full network.

## Others have measured

Giants do answer from machines far apart. These projects have shown it, and their figures are real ones:

- [Lampas](https://pluralis.ai/blog/decentralized-serving-of-1t-models/) (Pluralis): DeepSeek V4 Pro on 11 cards of 96 GB in seven countries of Europe,
  17.8 tokens per second for one person (median), 12.6 ms from a machine to the next.
- [Shard](https://github.com/leyten/shard): DeepSeek V4 Flash on six RTX 5090, 30 tokens per second for one person.
- In one room, joined by cables, four Mac Studios wrote [28.3 tokens per second](https://jeffgeerling.com/blog/2025/15-tb-vram-on-mac-studio-rdma-over-thunderbolt-5)
  with Kimi K2 Thinking (1 trillion parameters). They compute each layer together, which the internet is too slow for.

Machines: [Mac Studio](https://www.apple.com/mac-studio/specs/), [DGX Spark review](https://www.tomshardware.com/pc-components/gpus/nvidia-dgx-spark-review/2),
[comparison with the RTX PRO 6000](https://www.digitalapplied.com/blog/dgx-spark-vs-m5-max-vs-rtx-6000-blackwell-local-ai-2026).
