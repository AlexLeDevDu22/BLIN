# How to split a giant between machines on the internet

BLIN splits a model by layers. Other ways exist: slices of every layer (tensor parallelism), or the experts of a mixture of
experts spread between machines. This page compares them for the largest open models on large machines, with a cost model
([scripts/split_cost.py](../scripts/split_cost.py)). **It is a calculation, not a measure**: what we have measured is in
[MEASURES.md](MEASURES.md). First written on 18 December 2026 for small devices, redone for giants on 23 December.

## What a word costs

For each word, a machine reads the weights that the word uses in its layers. Its time is what it reads, divided by the speed of
its memory. Then the word waits for the network.

- **A giant reads little for its size.** It is a mixture of experts: a word uses a few of them. DeepSeek V4 Pro weighs 865 GB and
  a word reads 38. Memory decides how many machines a line needs; each has little to compute.
- **What travels is small**: 6 to 67 KB a word between two machines, depending on the model and on the place of the cut. So what
  counts is **how many times a word waits**, not how much it sends.

| One wait | Time | Where it comes from |
|---|---:|---|
| Internet, through the validator | 40 ms | measured on the testnet, 34 to 48 ms |
| Internet, straight to a neighbour | 15 ms | assumption; a laboratory [reports](https://pluralis.ai/blog/decentralized-serving-of-1t-models/) 12.6 ms on average between seven countries of Europe |
| One room, Ethernet | 0.3 ms | assumption |

## The ways to split

| Way | Waits per word | Machines compute | Each machine holds |
|---|---|---|---|
| **Layers** (BLIN) | one per machine: 2 to 19 | in turn | a few whole layers |
| **Slices** | two per layer: 86 to 186 | all at once | a slice of every layer |
| **Experts** | two per layer: 86 to 186 | all at once | some experts of every layer |

**Drafts** go on top of any of them: the last machine guesses the next words, and the line checks them in one pass. The waits are
then shared by the words it keeps, 2.1 per pass on our small model.

## The numbers

Seconds per word for **one person**, with the fewest machines that hold the model. "Drafts" needs a draft layer inside the model;
Kimi K3.1 has none.

| Model | Machines | Layers, through the validator | Layers, direct | Direct + drafts | Slices, direct | Layers, one room | Slices, one room |
|---|---|---:|---:|---:|---:|---:|---:|
| Kimi K3.1 Pro | 19 cards of 96 GB | 0.87 | **0.39** | – | 2.80 | 0.11 | 0.06 |
| Kimi K3.1 Pro | 4 workstations of 512 GB | 0.32 | **0.22** | – | 2.83 | 0.16 | 0.10 |
| DeepSeek V4 Pro | 11 cards of 96 GB | 0.47 | 0.20 | **0.12** | 1.83 | 0.03 | 0.04 |
| DeepSeek V4 Pro | 2 workstations of 512 GB | 0.13 | 0.08 | **0.07** | 1.85 | 0.05 | 0.06 |
| GLM 5.3 | 10 cards of 96 GB | 0.43 | 0.18 | **0.11** | 2.34 | 0.04 | 0.05 |
| DeepSeek V4 Flash | 2 cards of 96 GB | 0.09 | 0.04 | **0.02** | 1.29 | 0.01 | 0.03 |

The model assumes that the engine reaches 70 % of the memory speed that the maker gives, as engines do on large cards. Ours has not
run on these machines. A pass that checks two guesses computes 2.6 times what a word alone does (measured on layers of DeepSeek V4
Flash, [MEASURES.md](MEASURES.md) §12) and waits for the network once.

**What to read in it:**
1. **Over the internet, layers win by 7 to 34 times.** Slices and experts wait for the network at every layer.
2. **Fewer and larger machines answer faster.** Four workstations beat nineteen cards for one person, although each card is quicker.
3. **Direct links halve the time of a long line.** They are in the code since 23 December.
4. **Slices win only inside one room, and only when a layer is slow**: a layer cut between p machines pays when its time ×
   (1 − 1/p) is more than two waits, 0.6 ms over a cable. A layer of Kimi K3.1 takes 1.2 to 1.7 ms on these machines and gains; a
   layer of the three others takes 0.2 to 0.7 ms, and loses or breaks even.
5. **Many people at once hide the waits.** While one machine works for one person, the others work for others. What a line writes
   in all depends on its slowest machine, not on the distance.

## Questions: there, size counts

A question is read in one pass, and the states of all its words travel together. For 2,000 words, that is 12 MB between two machines with
GLM 5.3, 58 MB with DeepSeek V4 Pro and up to 131 MB with Kimi K3.1 Pro: 0.3, 1.5 and 3.5 seconds at 300 Mbit/s. Two things keep it
bearable, both in the code:
- **States in 8 bits**, one scale for 32 values: half the bytes, and the same next word as often as with 16 bits
  (measured on our small model, [PERFORMANCE.md](PERFORMANCE.md)).
- **Questions in pieces**: the second machine starts on the first piece while the first machine sends the next, so a long
  transfer is paid about once, not once per machine.

## Verdict

| Idea | Verdict |
|---|---|
| Layers, drafts, 8 bits, questions in pieces, direct links, lines of neighbours | in the code |
| A small trained model that drafts for a giant without a draft layer (Kimi K3.1) | next: such drafters are published |
| Slices between the machines of one room, layers between rooms | later: for an owner of several machines, and slow layers |
| Slices or experts over the internet | no |
| Leaving a model early, skipping layers | no: it changes the answers, and an audit could not compute them again |

## Sources

- Petals, layers over the internet: [arXiv 2209.01188](https://arxiv.org/abs/2209.01188), [arXiv 2312.08361](https://arxiv.org/abs/2312.08361)
- TPI-LLM, slices on a local network: [arXiv 2410.00531](https://arxiv.org/abs/2410.00531)
- What adding up the slices costs between machines: [arXiv 2511.09557](https://arxiv.org/abs/2511.09557)
- What spreading the experts costs: [Speculative MoE, arXiv 2503.04398](https://arxiv.org/abs/2503.04398)
- Drafts on a line of machines: [FlowSpec, arXiv 2507.02620](https://arxiv.org/abs/2507.02620)
