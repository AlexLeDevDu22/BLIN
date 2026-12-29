# The simulation: how many people the network would answer, and how fast

On [blin.garinio.com/simulation](https://blin.garinio.com/simulation/) you pick an open AI and how many people ask at once. The router makes the
lines of machines, and the page says how many tokens per second the network writes for everyone, and for each person. You can also change the line, to see. **It is a calculation: no AI runs there, and no giant has answered on BLIN yet.** This
page says how it is counted, what it was compared with, and what could make it wrong. The code is one short file: [speed.js](../site/public/speed.js).

## What the router makes for 10,000 people at once

| Model | The line that the router makes | People on a line | Lines | Machines | Tokens per second, for everyone | For each person |
|---|---|---:|---:|---:|---:|---:|
| Kimi K3.1 Pro | 14 NVIDIA B200 | 50 | 200 | 2,800 | 70,900 | 7.1 |
| DeepSeek V4 Pro | 11 NVIDIA H200 | 30 | 334 | 3,674 | 165,000 | 17 |
| GLM 5.3 | 10 NVIDIA H200 | 24 | 417 | 4,170 | 179,000 | 18 |
| DeepSeek V4.1 Flash | 6 RTX PRO 6000 | 27 | 371 | 2,226 | 180,000 | 18 |
| Qwen3.5 397B | 15 RTX 4090 | 52 | 193 | 2,895 | 146,000 | 15 |
| DeepSeek V4 Flash | 11 RTX 4090 | 38 | 264 | 2,904 | 189,000 | 19 |
| Qwen3.5 122B | 12 RTX 5080 | 41 | 244 | 2,928 | 184,000 | 18 |
| gpt-oss 120B | 7 RTX 5080 | 47 | 213 | 1,491 | 173,000 | 17 |
| Qwen3.5 35B | 15 RTX 5060 | 71 | 141 | 2,115 | 175,000 | 17 |
| Qwen3.5 9B | 11 RTX 5060 | 41 | 244 | 2,684 | 180,000 | 18 |

A machine more on a line does not make its answers faster: a token crosses them all. It makes room for more people. That is why the network grows by lines, and not by longer ones.

**How the router of this page chooses.** It takes the smallest kind of machine whose best line, of 16 machines at most, gives 20 tokens per second to someone alone; when none does, the
fastest kind. A line takes people as long as each keeps 80 % of the speed of someone alone, and their words fit in memory. Among the lines that are fast enough, it takes the one that needs the
fewest machines for this crowd. The machines of a line are in the same city. This is a simple rule for the page: the real planner ([ARCHITECTURE.md](ARCHITECTURE.md)) works with the machines that are
there, of any kind and at any distance. The page supposes that enough machines have joined.

## One line, chosen by hand

Machines in the same city, tokens per second for each person:

| Model | A line | One person | 16 people at once | 16 people, in all | 1,000 such lines, 16 people each: tokens a day |
|---|---|---:|---:|---:|---:|
| Kimi K3.1 Pro (2.78 trillion parameters) | 12 NVIDIA B200 | 9.7 | 9.1 | 146 | 8.8 billion |
| DeepSeek V4 Pro (1.6 trillion) | 8 NVIDIA B200 | 27 | 25 | 400 | 24.2 billion |
| GLM 5.3 (753 billion) | 7 NVIDIA H200 | 26 | 19 | 307 | 18.6 billion |
| DeepSeek V4.1 Flash (748 billion) | 3 NVIDIA H200 | 40 | 31 | 494 | 29.9 billion |
| Qwen3.5 397B | 10 RTX 5090 | 28 | 26 | 421 | 25.5 billion |
| gpt-oss 120B | 3 RTX 5090 | 43 | 38 | 603 | 36.5 billion |

People read about 5 tokens per second.

## How it is counted

A machine takes, for the words that it computes together:

    time = GB read / (0.7 × memory speed)  +  2 × parameters used × words / (TFLOPS × what an engine gets of them)  +  0.8 ms

- **GB read.** Every word reads what is not an expert, once for all of them. Each word wakes its own experts: `b` words wake `1 − (1 − k/E)^b` of them, when each
  takes `k` out of `E`.
- **What an engine gets of the TFLOPS**: 30 % for a few words, up to 80 % for hundreds of them. Fitted on the layers that we timed.
- **The cut.** Each machine lends nine tenths of its memory and takes neighbouring layers, so that the slowest is as fast as possible. A model is only cut where the
  engine can cut it: every four layers for GLM 5.3, in nine places for DeepSeek V4.1 Flash.
- **A word's trip.** It leaves the validator, crosses every machine and comes back. From a machine to the next: 3.5 ms to reach the network, then the cable
  (0.016 ms per km up to 1,000 km, 0.007 beyond). Same city: 30 km. Country: 400. Continent: 1,500. World: 8,000. In one room: 0.2 ms.
- **Many people.** The machines of a line work at the same time, each on the words of other people, like an assembly line. When more people ask, more words are
  computed together. They wait for a place when the memory left is full: we count 1,024 words of conversation for each.
- **Guesses.** DeepSeek V4 Pro, GLM 5.3 and Qwen3.5 have a layer that guesses the next words: three are sent, 2.1 are kept. The page keeps the better of the two ways.
- **A day** counts 70 % of that speed: people read before they ask again, and the network checks the work.

Sizes, experts and cuts come from the header of the published files ([GIANTS.md](GIANTS.md), and `mission/ladder.json` for the smaller ones); for gpt-oss 120B, from its published configuration. Memory speeds and TFLOPS are those of the makers.

## Compared with real measures

| Measured | Measured value | This calculation |
|---|---:|---:|
| A layer of DeepSeek V4 Flash at its true size on an M5, 2 to 512 words together (15 measures, [MEASURES.md](MEASURES.md) §12) | 2.9 to 111 ms | within 25 % |
| The same, for one word | 1.4 ms | 1.8 ms |
| [Lampas](https://pluralis.ai/blog/decentralized-serving-of-1t-models/): DeepSeek V4 Pro, 11 cards of 96 GB, seven countries, one person | 17.8 tokens/s | 9 |
| [Shard](https://github.com/leyten/shard): DeepSeek V4 Flash, six RTX 5090, one person | 30 tokens/s | 22 |

The M5 is counted with the memory speed that it showed (166 GB/s), Lampas with its 12.6 ms between machines, and Shard with 10 ms, our guess for four countries of
Europe. For one person, both of these real lines are faster than what we count. We know of no published measure of such a line full of people.

## What could make it wrong

- No giant has run on BLIN with its real weights. The testnet serves a small model.
- We have not timed any NVIDIA card: the 70 % and 30 % are assumptions for them.
- Nothing is lost on the way here: no machine leaves, no message is late, and every connection gives 1 Gbit/s.
- How many guesses are right is measured on our small model.
- With long conversations, each person takes more memory, and fewer people have a place.

[GIANTS.md](GIANTS.md) looks at the whole network instead, with the planner that runs in BLIN and more modest machines (memory of 273 to 1,792 GB/s).
