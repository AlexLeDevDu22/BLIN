# The simulation: how many people the network would answer, and how fast

On [blin.garinio.com/simulation](https://blin.garinio.com/simulation/) you pick an open AI and how many people ask at once. The router makes the
lines of machines, and the page shows the same machines twice: the traditional way, where each one runs the whole AI by itself, and with BLIN. In the two cities, a tower is a line, a window is a person, lit as often as this person gets words, and
the lights that rise are the tokens computed. Below, the page shows where the traditional way loses its time. You can also change the line, to see. **It is a calculation: no AI runs there, and no giant has answered on BLIN from graphics cards yet.** This
page says how it is counted, what it was compared with, and what could make it wrong. The code is one short file: [speed.js](../site/public/speed.js).

## What the router makes for 10,000 people at once

| Model | The line that the router makes | People on a line | Lines | Machines | Tokens per second, for everyone | For each person |
|---|---|---:|---:|---:|---:|---:|
| Kimi K3.1 Pro | 14 NVIDIA B200 | 50 | 200 | 2,800 | 70,900 | 7.1 |
| DeepSeek V4 Pro | 11 NVIDIA H200 | 30 | 334 | 3,674 | 165,000 | 17 |
| GLM 5.3 | 10 NVIDIA H200 | 24 | 417 | 4,170 | 179,000 | 18 |
| DeepSeek V4.1 Flash | 6 RTX PRO 6000 | 27 | 371 | 2,226 | 180,000 | 18 |
| Mistral 5 Flash | 5 RTX PRO 6000 | 20 | 500 | 2,500 | 175,000 | 18 |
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

## The same machines, the traditional way

What if nobody shared anything: each of these machines alone, with the whole AI, and its share of the 10,000 people?

| Model | The same machines | With BLIN, for everyone | Each machine alone | With BLIN | For each person, with BLIN | alone |
|---|---:|---:|---:|---:|---:|---:|
| Kimi K3.1 Pro | 2,800 NVIDIA B200 | 70,900 | 6,880 | × 10.3 | 7.1 | 0.7 |
| DeepSeek V4 Pro | 3,674 NVIDIA H200 | 165,000 | 19,000 | × 8.7 | 17 | 1.9 |
| GLM 5.3 | 4,170 NVIDIA H200 | 179,000 | 12,900 | × 13.8 | 18 | 1.3 |
| DeepSeek V4.1 Flash | 2,226 RTX PRO 6000 | 180,000 | 40,300 | × 4.5 | 18 | 4.0 |
| Mistral 5 Flash | 2,500 RTX PRO 6000 | 175,000 | 50,400 | × 3.5 | 18 | 5.0 |
| Qwen3.5 397B | 2,895 RTX 4090 | 146,000 | 39,600 | × 3.7 | 15 | 4.0 |
| DeepSeek V4 Flash | 2,904 RTX 4090 | 189,000 | 55,600 | × 3.4 | 19 | 5.6 |
| Qwen3.5 122B | 2,928 RTX 5080 | 184,000 | 50,700 | × 3.6 | 18 | 5.1 |
| gpt-oss 120B | 1,491 RTX 5080 | 173,000 | 61,800 | × 2.8 | 17 | 6.2 |
| Qwen3.5 35B | 2,115 RTX 5060 | 175,000 | 126,000 | × 1.4 | 17 | 13 |
| Qwen3.5 9B | 2,684 RTX 5060 | 180,000 | 278,000 | × 0.7 | 18 | 28 |

**Why.** A card is fast because its own memory is fast, and no card here holds one of these AIs. What does not fit waits in the ordinary memory of the computer, 4 to 77 times
slower, and every answer goes through it. On a line, each machine only takes the layers that its fast memory holds.

**Where the time goes.** For DeepSeek V4 Pro and 10,000 people, a machine alone computes 7 % of the time and waits for the ordinary memory the other 93 %. On a line of BLIN, a machine computes 94 % of the time, and has
nothing to do the rest: it waits for its turn. Both come from the same calculation as the speeds (`time` in speed.js), as an average over the machines.

**The more people ask, the wider the gap.** The same line, with more and more people on it, in tokens per second for all of them:

| One line | People | The same machines, each alone | With BLIN | |
|---|---:|---:|---:|---:|
| DeepSeek V4 Pro, 11 NVIDIA H200 | 1 | 5.0 | 20.4 | × 4.1 |
| | 16 | 55.6 | 306 | × 5.5 |
| | 30 | 56.9 | 495 | × 8.7 |
| GLM 5.3, 10 NVIDIA H200 | 1 | 3.0 | 21.8 | × 7.3 |
| | 16 | 30.5 | 320 | × 10.5 |
| | 24 | 30.9 | 428 | × 13.8 |
| Kimi K3.1 Pro, 14 NVIDIA B200 | 1 | 2.3 | 8.8 | × 3.8 |
| | 16 | 32.8 | 134 | × 4.1 |
| | 50 | 34.4 | 354 | × 10.3 |

For one person, the machines of a line wait for one another. With a crowd they all work at the same time, each on the words of other people. A machine alone is already busy with one person or two:
it reads the slow memory all the time, and more people only share that.

**BLIN does not win everywhere.** Qwen3.5 9B almost fits in a card of 8 GB: each machine on its own does better, and the page says so. In general, the larger the AI is for the machine, the more a line brings.
A single person who asks also gains less (gpt-oss 120B: a machine alone would even be faster), because the machines of a line then wait for one another.

**We suppose the best for the machine alone:** the ordinary memory of its computer is large enough for the rest of the AI (1.4 TB next to one B200, for Kimi K3.1 Pro), gives 100 GB/s, is read by a processor
as fast as the card, only the experts are sent there first, and nothing crosses a network. This is not a comparison with a data centre, where the cards of one server share a model through cables hundreds of times faster than the internet: it says what machines that
belong to different people can do together, or each on its own.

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
- **Mistral 5 Flash** was released on 17 December 2026. Its layers are counted at their true size from the configuration that its maker publishes ([giants.json](../scripts/giants.json)): 233 GB, as the published
  file. Its guessing layer comes in a file of its own, and is not counted.
- **A day** counts 70 % of that speed: people read before they ask again, and the network checks the work.

Sizes, experts and cuts come from the header of the published files ([GIANTS.md](GIANTS.md), and `mission/ladder.json` for the smaller ones); for gpt-oss 120B, from its published configuration. Memory speeds and TFLOPS are those of the makers.

## Compared with real measures

| Measured | Measured value | This calculation |
|---|---:|---:|
| A layer of DeepSeek V4 Flash at its true size on an M5, 2 to 512 words together (15 measures, [MEASURES.md](MEASURES.md) §12) | 2.9 to 111 ms | within 25 % |
| The same, for one word | 1.4 ms | 1.8 ms |
| The same layer on an NVIDIA T4, 8 to 128 words together ([MEASURES.md](MEASURES.md) §20) | 5.2 to 38 ms | within 15 % |
| The same, for 512 words, as when a question is read | 151 ms | 64 ms |
| [Lampas](https://pluralis.ai/blog/decentralized-serving-of-1t-models/): DeepSeek V4 Pro, 11 cards of 96 GB, seven countries, one person | 17.8 tokens/s | 9 |
| [Shard](https://github.com/leyten/shard): DeepSeek V4 Flash, six RTX 5090, one person | 30 tokens/s | 22 |

The M5 is counted with the memory speed that it showed (166 GB/s), Lampas with its 12.6 ms between machines, and Shard with 10 ms, our guess for four countries of
Europe. For one person, both of these real lines are faster than what we count. We know of no published measure of such a line full of people.

## What could make it wrong

- One giant has run on BLIN with its real weights, on processors without a graphics card ([MEASURES.md](MEASURES.md) §19): it says nothing of the speeds here. The testnet serves a small model.
- The only NVIDIA card that we timed is a T4, of 2018. It writes as calculated, and reads questions 2.4 times slower. If the cards above did the same, DeepSeek V4 Pro would give
  147,000 tokens per second instead of 165,000, 7.9 times more than the same machines alone instead of 8.7; Kimi K3.1 Pro 9.4 times instead of 10.3, GLM 5.3 12.7 instead of 13.8.
- Nothing is lost on the way here: no machine leaves, no message is late, and every connection gives 1 Gbit/s.
- How many guesses are right is measured on our small model.
- With long conversations, each person takes more memory, and fewer people have a place.

[GIANTS.md](GIANTS.md) looks at the whole network instead, with the planner that runs in BLIN and more modest machines (memory of 273 to 1,792 GB/s).
