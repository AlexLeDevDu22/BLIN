# BLIN measurements

Measured from 14 to 23 December 2026. Every number comes from a script in this repository and can
be reproduced (commands at the end). What each optimization brought to the whole network is in
[PERFORMANCE.md](PERFORMANCE.md).

**Setup**
- Model: **Qwen3.5-0.8B**: 24 layers (18 Gated DeltaNet, 6 full attention), hidden size 1,024,
  vocabulary 248,320.
- Devices: **MacBook Air M5** (16 GB, Metal GPU) and **Raspberry Pi 5** (16 GB, 4 Cortex-A76 cores).
- Engines: llama.cpp `2b4e7f6` + BLIN layer-range patch (GGUF Q4_0 / Q8_0 from ggml-org), MLX 0.32.5 /
  mlx-lm 0.32.2 (mlx-community 4-bit), transformers 5.27.1 in float32 as the reference. MLX left the code on 23 December
  (OPTIMIZATIONS, C5): its lines in sections 1 to 5 are kept as they were measured.
- Network: the Mac and the Pi are on two different internet connections. The Pi's worker dials
  out to the Mac's router through an SSH reverse tunnel, which stands in for the public address
  a validator will have.

## 1. Which engine on which device

One device alone, whole model, 64 generated tokens.

| Device | Engine | Prompt (tok/s) | Generation (tok/s) |
|---|---|---:|---:|
| Mac M5 | **MLX 4-bit** | 3,940 | **209** |
| Mac M5 | llama.cpp Q4_0, Metal | 3,397 | 151 |
| Mac M5 | llama.cpp Q8_0, Metal | 3,412 | 115 |
| Mac M5 | llama.cpp Q4_0, CPU | 540 | 104 |
| Mac M5 | MLX bfloat16 | 332 | 67 |
| Mac M5 | PyTorch MPS float16 | 315 | 65 |
| Mac M5 | PyTorch CPU float32 | 38 | 0.2 |
| Pi 5 | **llama.cpp Q4_0** | 170 | **15.0** |
| Pi 5 | llama.cpp Q8_0 | 129 | 10.1 |
| Pi 5 | MLX 4-bit (CPU) | 0.9 | 0.6 |

**No engine is best everywhere**: MLX wins on Apple GPUs (+38 % over llama.cpp), llama.cpp wins on
ARM CPUs (25× MLX). PyTorch is not an option on CPU: its Qwen3.5 implementation falls back to slow
reference kernels for linear attention. Hence BLIN's per-device engines.

## 2. Splitting is exact

Chain of shards vs whole model, three prompts, prompt + 24 greedy tokens each, cuts `[0,8,16,24]`,
`[0,3,4,13,24]` (shards with no attention layer) and `[0,1,2,3,4,5,24]` (one layer per shard).

| Engine and device | max \|Δlogit\| | Same tokens |
|---|---:|---|
| llama.cpp, Mac Metal | **0** | yes |
| llama.cpp, Mac CPU | **0** | yes |
| llama.cpp, Raspberry Pi 5 | **0** | yes |
| MLX, Mac | **0** | yes |

Bit-identical: cutting the model does not change a single bit, at any layer boundary.

## 3. Memory of a shard

llama.cpp, Q4_0, 4,096 tokens of context.

| Shard | Weights | KV cache | Recurrent state |
|---|---:|---:|---:|
| Whole model | 269 MiB layers + 258 MiB token table + 258 MiB output head | 48 MiB | 19.3 MiB |
| First third `[0,8)` | 90 MiB + 258 MiB token table | 16 MiB | 6.4 MiB |
| Middle third `[8,16)` | 90 MiB | 16 MiB | 6.4 MiB |
| Last third `[16,24)` | 90 MiB + 258 MiB output head | 16 MiB | 6.4 MiB |

On the Pi, the middle third uses 89 MiB of weights, 16 MiB of KV cache, 6.4 MiB of recurrent state and
33 MiB of compute buffers. The Python worker adds 51 MB. Weights of other layers are never read
from disk.

## 4. Precision

**Quality of each configuration** against the float32 reference, on a 304-token text (English,
French, code), next-token prediction at every position.

| Configuration | Same next token | KL divergence |
|---|---:|---:|
| llama.cpp Q8_0, Metal | **99.0 %** | 0.0005 |
| llama.cpp Q8_0, CPU | 97.7 % | 0.0015 |
| llama.cpp Q4_0, Metal | 84.9 % | 0.111 |
| MLX 4-bit | 75.3 % | 0.159 |
| MLX `[0,12)` → llama.cpp `[12,24)` | 85.2 % | 0.115 |
| llama.cpp `[0,12)` → MLX `[12,24)` | 74.0 % | 0.152 |
| MLX `[0,8)` → llama.cpp `[8,16)` → MLX `[16,24)` | 73.7 % | 0.150 |

- **Mixing engines costs nothing**: every mix sits between the two pure engines.
- **8-bit weights are near-lossless, 4-bit weights are not** (on this small model).
- **4 bits on a part of the layers does not help it** (`scripts/mixed_bits.py`, Metal). One layer out of 24 in Q4_0
  moves the answers at least five times as much as the whole network in Q8_0:

| Layers in Q4_0, the others in Q8_0 | Same next token | KL divergence |
|---|---:|---:|
| none | 99.0 % | 0.0005 |
| one: the least sensitive, the most sensitive (the first) | 97.7 %, 91.1 % | 0.0025, 0.0156 |
| the 6 least sensitive | 90.5 % | 0.013 |
| the 12 least sensitive | 90.1 % | 0.029 |
| `[4,20)` | 87.5 % | 0.059 |

**Wire format.** Hidden states travel as 8-bit integers, with one float16 scale for every 32 values: 1,088 bytes
per token per hop. What fewer bits cost, against the float32 reference, with Q8_0 weights and three cuts in a row
(18 December):

| Wire | Bytes per token | Same next token | KL divergence |
|---|---:|---:|---:|
| float16 (until 18 December) | 2,048 | 99.0 % | 5.1e-4 |
| **8 bits, a scale for 32 values** | **1,088** | **99.3 %** | **5.8e-4** |
| 8 bits, a scale for 64 values | 1,056 | 99.0 % | 6.0e-4 |
| 6 bits | 832 | 97.4 % | 1.8e-3 |
| 5 bits | 704 | 94.1 % | 6.0e-3 |
| 4 bits | 576 | 88.5 % | 2.6e-2 |

- Below 8 bits the model no longer says the same thing: rejected.
- Largest hidden value at any of the 23 possible cuts: **5.9** (float16 limit: 65,504), and float16 costs nothing
  against float32: KL 5.07e-4 against 5.08e-4 on Metal, 1.46e-3 against 1.50e-3 on CPU.
- On CPU, llama.cpp re-quantizes activations to 8 bits, so any perturbation (float16 rounding,
  or another chip) can flip a near-tie: a float16 and a float32 greedy generation forked once on
  the Mac CPU, never on Metal or on the Pi, with no loss of faithfulness.

**An answer that moves to another line may choose another word later** (29 Dec., rehearsal of the mission). The two lines were cut at layers 8 and 22,
and 8 and 21. For the same text, the scores of the two likeliest words, on the Mac's processor (Qwen3.5-0.8B, Q8_0):

| | " whispered" | " blew" |
|---|---:|---:|
| Whole model, or either line without rounding | 16.522 | 16.301 |
| Line cut at 8 and 22, int8 between machines | **16.521** | 16.513 |
| Line cut at 8 and 21, int8 between machines | 16.429 | **16.533** |

No word is lost or written twice when the answer moves: the text goes on from the right word, and may then take another path.

**Gap between chips.** Same shard `[8,16)` (Q4_0), same input, then the same tail on the Mac:

| Compared | Hidden state, relative difference | Same next token | KL |
|---|---:|---:|---:|
| Mac CPU vs Mac GPU | 1.21 % | 99.7 % | 1.6e-4 |
| Pi 5 vs Mac GPU | 1.21 % | 99.0 % | 1.5e-4 |
| Pi 5 vs Mac CPU | 1.24 % | 99.3 % | 1.2e-4 |

Bit-exact results hold on the same kind of device only; even two ARM CPUs differ, because they use
different optimized kernels. Cross-device verification needs a tolerance, and this is its
measured noise floor.

## 5. Pipelines through the router

Router + workers as separate processes talking over WebSockets (the miner/validator architecture),
prompt of 23 tokens, 64 generated tokens, medians of 3 runs. Per shard: compute + network time per
generated token.

**On the Mac alone**

| Pipeline | Generation (tok/s) | First token (ms) | Per shard, ms |
|---|---:|---:|---|
| llama.cpp `[0,24)` Metal | 129.5 | 25.8 | 7.41 + 0.30 |
| MLX `[0,24)` | 127.0 | 10.9 | 7.54 + 0.32 |
| llama.cpp `[0,12)` + `[12,24)` | 115.6 | 30.7 | 2.64 + 0.35 · 5.29 + 0.36 |
| llama.cpp × 3 | 107.0 | 33.7 | 1.83 + 0.29 · 1.79 + 0.37 · 4.73 + 0.31 |
| MLX `[0,12)` + llama.cpp `[12,24)` | 109.2 | 24.0 | 2.81 + 0.42 · 5.46 + 0.44 |
| llama.cpp `[0,24)` CPU | 65.7 | 43.9 | 14.92 + 0.29 |

A local hop costs about **0.3 ms**. The last shard is always the slowest: the output head (248k-word
vocabulary) costs about as much as ten layers, and as much as sixteen now that the same device also drafts
the next tokens (section 9).

**Mac + Raspberry Pi 5 over the internet**

| Pipeline | Generation (tok/s) | First token (ms) | Pi shard: compute + network |
|---|---:|---:|---|
| Mac MLX `[0,8)` → **Pi `[8,16)`** → Mac MLX `[16,24)` | **20.4** | 183 | 14.95 + 16.86 ms |
| Mac llama.cpp `[0,8)` → **Pi `[8,16)`** → Mac llama.cpp `[16,24)` | 20.1 | 192 | 14.89 + 17.08 ms |
| Mac MLX `[0,16)` → **Pi `[16,24)` + head** | 15.5 | 139 | 38.97 + 15.49 ms |

- The chain works between two real machines on two different networks, with the Pi behind a home
  router and no port opened for BLIN.
- **The network round trip (~17 ms) now costs as much as the Pi's compute.** Checking several
  tokens per round trip (speculative decoding) is the lever for the next stages.
- **Placing the output head matters**: on the Pi it costs 24 ms, more than 8 layers (15 ms). Giving
  it to the fastest device makes the whole chain 31 % faster.
- The Mac's GPU computes about twice slower when it waits for the Pi between tokens (power
  management lowers its clock): the scheduler must use measured times, not benchmarks.

## 6. Audits by replay

The validator recomputes a miner's layers on its own CPU, on the inputs it recorded, and compares.
The limits were set on honest devices of the running demo (miners on the Mac's GPU, reference on its CPU;
16,000 calls with hidden states and 12,500 with logits), against cheats:

| Shard | Honest | Mildest cheat measured | Threshold |
|---|---:|---:|---:|
| Hidden states, median relative error of a request | 1.8 % (99.9 % of calls under 4.5 %) | 16 % (4-bit weights) | 8 % |
| Hidden states, one call | 12 % at worst, about one call in 8,000 above 8 % | 13 %, on *every* call | 8 %, but for 2 calls + 1 in 32, never above 30 % |
| Last shard, median logit error per request | 0.05–0.16 | 1.10 (4-bit weights instead of 8) | 0.6 |
| Last shard, largest logit error per call | 0.97 | | 2.0 |

An honest device very rarely returns one call further off: a single activation that two chips round
differently. With the same limit for every call, such a spike banned an honest device after a few hours
(17 December). A cheat is off on every call, so the rule now allows a few spikes per request and still
judges the request by its median.

`tests/test_audit.py` passes the honest shards and catches the cheats (skipped layers, noise, invented
answer, 4-bit weights), and checks that a few spikes pass when many, or one enormous, do not.

**The whole text in one go** (19 December). The validator first replayed a request call by call, as the miner had
computed it. It now reads the text of the request once, with one copy of the model that switches from one range of layers
to another in 0.4 ms, and checks a last shard on 32 words in a row drawn at random:

| Where the audits run | Before | Now | Audits per second |
|---|---:|---:|---:|
| Mac CPU, 2 threads | 363 ms | **237 ms** | 4.2 |
| Mac CPU, 4 threads | | 155 ms | 6.3 |
| Mac GPU | | **33 ms** | 27 |

(8 layers and 284 tokens on average.) Five hundred devices are each checked every two minutes by two CPU cores. Honest
devices stay as far from the limits as before: hidden states off by 1.9 % for the median call and 3.5 % for the worst of
559 (limit: 8 % for the median of a request), logits by 0.10 and 0.33 over 1,280 words (limit: 0.6).

**Memory.** The last shard computes the scores of all 248k words for a whole micro-batch of tokens:
485 MiB at llama.cpp's default of 512 tokens, which got three of the validator's audit shards killed
for lack of memory in Docker. At 64 tokens it is 61 MiB, and only the prompt is processed a little
slower, on that shard only.

**Weights a little lighter than the ones assigned** (22 December). A device could load 6-bit weights in place of 8-bit ones:
a fifth less to hold and to read. Their errors are no larger than those of an honest chip, so no limit on the size of the
error finds them. Median error of the hidden states, over 30 texts and 13 ways to cut the model:

| Honest GPU | 6 bits (Q6_K) | 5 bits (Q5_K_M) | 5 bits (Q5_0) | 4 bits (Q4_K_M) | 4 bits (Q4_0) |
|---:|---:|---:|---:|---:|---:|
| 0.8–2.3 % | 1.5–6.0 % | 2.1–10.5 % | 3.0–12.9 % | 3.8–18.9 % | 5.7–26.5 % |

The shape of the error does. A chip rounds each token its own way; wrong weights push all of them the same way. With e_i the
error of token i in share of the size of its hidden state, the auditor measures what the tokens of a text have in common,
less three standard deviations of what unrelated errors would give by chance (P pairs of tokens):

```
shared² = mean(e_i · e_j, i ≠ j) − 3 · √(2 · mean((e_i · e_j)²) / P)
```

Tokens that look like an earlier one (cosine of 0.6 or more) are left out: in a text that repeats itself, a chip rounds them
alike. Our first version compared each token to the mean of the text instead, and took an honest GPU for a cheater on a page
of line breaks. A last shard returns scores: there, what counts is how much the errors of the 20 scores of a word are
scattered, in the median word.

On questions of the validator itself, with its own auditor (`scripts/calibrate_audit.py`): the highest value of 99 % of the
audits for honest devices, the lowest of 99 % for the others, and how many passed / were in doubt / were caught. Up to
layer 22 it is the error in common, then the scatter of the scores.

| Layers held | Limit | Honest, GPU | Honest, same CPU | Honest, CPU, engine of a Raspberry Pi 5 | 6 bits (Q6_K) | 5 bits (Q5_K_M) | 4 bits (Q4_0) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 alone | 0.25 % | 0.00 % | 0.00 % | 0.00 % | 1.61 % (0/0/100) | 3.03 % (0/0/100) | by its size (0/0/100) |
| 0 to 7 | 0.90 % | 0.28 % | 0.05 % | 0.18 % | 1.20 % (0/100/0) | by its size (0/0/100) | by its size (0/0/100) |
| 0 to 15 | 0.90 % | 0.52 % | 0.21 % | 0.31 % | 1.32 % (0/95/5) | by its size (0/0/100) | by its size (0/0/100) |
| 0 to 22 | 0.90 % | 0.59 % | 0.17 % | 0.36 % | 1.03 % (1/96/3) | by its size (0/0/100) | by its size (0/0/100) |
| 1 to 2 | 0.90 % | 0.13 % | 0.00 % | 0.00 % | 1.11 % (0/100/0) | 1.73 % (0/9/91) | by its size (0/0/100) |
| 1 to 22 | 0.90 % | 0.31 % | 0.18 % | 0.28 % | 1.13 % (0/100/0) | 2.38 % (0/0/100) | by its size (0/0/100) |
| 4 to 19 | 0.90 % | 0.19 % | 0.11 % | 0.16 % | 1.22 % (0/100/0) | 2.24 % (0/0/100) | by its size (0/0/100) |
| 8 alone | 0.25 % | 0.03 % | 0.00 % | 0.00 % | 0.48 % (0/26/74) | 0.75 % (0/0/100) | 2.11 % (0/0/100) |
| 8 to 15 | 0.90 % | 0.15 % | 0.03 % | 0.12 % | 1.14 % (0/100/0) | 1.97 % (0/0/100) | by its size (0/0/100) |
| 22 alone | 0.25 % | 0.00 % | 0.00 % | 0.00 % | 0.50 % (0/2/98) | 0.78 % (0/0/100) | 2.27 % (0/0/100) |
| 23 alone | 0.048 (0.038 since) | 0.030 | 0.000 | 0.000 | 0.059 (3/97/0) | 0.077 (3/97/0) | 0.171 (2/81/17) |
| 20 to 23 | 0.057 | 0.041 | 0.000 | 0.036 | 0.074 (3/97/0) | 0.099 (3/97/0) | 0.247 (0/6/94) |
| 16 to 23 | 0.069 | 0.046 | 0.000 | 0.052 | 0.092 (3/97/0) | 0.138 (3/92/5) | by its size (0/0/100) |
| 8 to 23 | 0.093 | 0.058 | 0.000 | 0.062 | 0.116 (3/96/1) | 0.185 (2/81/17) | by its size (0/0/100) |
| all 24 | 0.117 | 0.084 | 0.000 | 0.081 | 0.143 (3/89/8) | 0.250 (0/3/97) | by its size (0/0/100) |

- **No honest audit is in doubt, out of 4,500.** In each case, 99 of 100 stay at least 20 % under their limit.
- **"By its size"**: the errors are large enough for the first limits of this section to catch them.
- **The lighter weights that pass** at the end of the model are answers of fewer than 16 words: too short to tell.
- **Texts that suit no chip**: a few words in a loop, words at random, line breaks, emojis, numbers, base64. With ordinary
  ones, 30 texts, whole or cut at 46 tokens: the 2,040 audits of an honest GPU and of the engine of a Raspberry Pi 5 all pass.
- **The engine of a Raspberry Pi 5** is ours as Linux builds it there (GCC, no instruction that a Cortex-A76 lacks), run on the
  Mac. On layers 0 to 7 it is off by 1.86 % (median of 100 audits, 2.12 % at most); the real one was by 1.71 % over 130
  audits of the testnet (1.94 % at most), with activations sent in 16 bits instead of 8. The real one has not been judged on
  the shape of its errors yet.

**One layer instead of all** (24 December). Everything above computes all the layers of a machine again. A machine with 30 layers of DeepSeek V4
Pro holds 425 GB: no validator can read them at each audit. Now it draws one layer, once the work is done, and computes only this one:
14 GB. For that, a machine tells a digest, with each pass, of what it had between its layers
([INCENTIVE.md](INCENTIVE.md), section 4). Errors no longer pile up over many layers, so honest machines are closer to zero and the
limit is lower: 0.25 % for the error in common on the numbers told, 0.40 % on the sums told of every token, 0.038 for the scatter of
the scores. On 60 questions of the validator and the 15 cuts of the table above, 900 audits for each line:

| Machine | Passed | In doubt | Caught |
|---|---:|---:|---:|
| Honest, GPU | 100.0 % | 0.0 % | 0.0 % |
| Honest, CPU | 100.0 % | 0.0 % | 0.0 % |
| 6 bits | 3.0 % | 40.6 % | 56.4 % |
| 5 bits | 0.9 % | 12.1 % | 87.0 % |
| 4 bits | 0.1 % | 9.1 % | 90.8 % |
| 6 bits, then right | 0.4 % | 49.6 % | 50.0 % |
| 5 bits, then right | 0.1 % | 21.3 % | 78.6 % |
| 4 bits, then right | 0.1 % | 6.3 % | 93.6 % |
| 6 bits, right where told | 57.4 % | 32.3 % | 10.2 % |
| 5 bits, right where told | 35.7 % | 26.8 % | 37.6 % |
| 4 bits, right where told | 27.7 % | 12.6 % | 59.8 % |

- **"Then right"**: the machine answers with lighter weights, keeps the right ones on its disk, and shows its work with those. The digest
  was told when it answered: it does not help.
- **"Right where told"**: the machine holds both sets of weights in memory, and uses the right ones for the tokens whose numbers it will have to
  show, one in 8. Only the sums of the other tokens can betray it. It needs almost twice the memory to save a fifth of the reading, so it has
  little reason to exist; it is the limit 7.8 of INCENTIVE.md.
- **A shift learned beforehand.** Whoever knows the lighter weights can measure their usual error on other texts, and take it away. On 80,000
  words of documents, 7 layers with 6-bit weights and 13 texts for each, an audit that would have passed:

| What is taken away | Nothing | A fixed shift | A correction of rank 16 | Of rank 128 | A full matrix |
|---|---:|---:|---:|---:|---:|
| Audits passed | 0 % | 0 % | 2 % | 12 % | 33 % |

  A pass needs luck each time, and two doubts in a row are a failure. We have not tried to learn it from more words.

**What cheating earns** (25 December). `scripts/strategies.py` plays a day of each strategy on the validator's own code: what is owed, the draw,
the audits, the doubts, the bans, the scores. The clock is simulated, and each verdict is drawn with the chances of the tables above. The cheater gets the benefit of
what we do not know: reading the weights is all its work (6 bits are read 1.3 times faster than 8), all the time it saves becomes paid work,
keys are free, and a new one gets its layers at once. Pay next to an honest machine, mean of four days; the first figure if it waits for
the end of its bans, the second if it comes back at once with a new key:

| What a machine does | Audit every 14 s | Audit every 2 min |
|---|---:|---:|
| 6 bits, 4 bits, or everything made up | 0 / 0 % | 0 / 0 % |
| 6 bits, then right | 0 / 0 % | 0 / 0 % |
| 6 bits, right where told | 0 / 1 % | 1 / 7 % |
| The same, for users only | 0 / 5 % | 4 / 29 % |
| Leaves out one layer in ten | 0 / 3 % | 1 / 20 % |
| Makes up one answer in ten | 0 / 3 % | 3 / 23 % |
| Makes up one answer in a hundred | 4 / 31 % | 62 / 74 % |
| 6 bits for users only, with a client that cannot show one layer | **57 / 56 %** | 55 / 55 % |

- **The last line used to pay.** A device checked on all its layers at once is only ever in doubt with 6 bits (table above), and a doubt on the question of
  a user delayed its pay without taking any. Whoever told our questions from the others earned 113 %. Now what a doubt was drawn from is lost: it earns 57 % when
  users ask half of the questions, 92 % when they ask a tenth.
- **Honest devices lose nothing to it.** On 34 texts, whole and cut at 46 tokens (questions, documents, code, words at random, one word 400 times, line breaks, emojis,
  Chinese characters at random, Arabic, base64, zeros), the 2,040 audits of an honest GPU and of an honest processor all pass. The error in common stays under 0.20 % for
  99 of 100 audits (limit 0.25 %), the scatter of the scores under 0.034 (limit 0.038). An NVIDIA card: §20. Not measured on an AMD one.

What it costs a machine to keep what it had between its layers, for 16 layers of Qwen3.5-0.8B (15 places between them):

| | Before | Now |
|---|---:|---:|
| 8 requests, one word each, on the GPU | 8.9 ms | 9.8 ms |
| The same on the CPU | 12.7 to 13.0 ms | 14.5 to 16.5 ms |
| A text of 400 words to read | | 0 to 5 % more |

This model is tiny: 1 ms is a tenth of its pass. A pass of a giant takes tens of milliseconds for a few times as many numbers, so the
share should be smaller; we have not measured it. In memory, for each request and layer: 0.3 MB for Qwen3.5-0.8B, 0.5 for GLM 5.3, 8 for DeepSeek V4 Pro
(0.5 % of its layers for 8 requests), 11 for Kimi K3.1 Pro. The planner counts it.

## 7. Pipelined lines and fair pay (15 December)

The planner has changed since: today's lines and pay are in [INCENTIVE.md](INCENTIVE.md) §3, and what they bring in
[PERFORMANCE.md](PERFORMANCE.md). This section is how it began.

**Several requests in one line, bit for bit.** Each shard held 6 sequence slots (llama.cpp
`n_seq_max`; 8 to 16 today), so a line works on several requests at once, like an assembly line.
`tests/test_pipeline.py` runs 3 prompts interleaved through a 2-shard line and compares each with
the same prompt alone: top-20 ids and logits, and the hidden states between the shards, are
**identical (error 0.0)** on CPU and on the Metal GPU. A slot reset mid-run does not disturb the
others.

**Plan and pay of the six demo devices** (`tests/test_planner.py`, with the speeds, memory and
network delays of `docker/compose.yml`; the planner's choice matches the best of all 203 ways to
group the devices). No device lends enough memory to hold more than two thirds of the model. (On 23 December the six were
given the names of larger machines; their settings are the same.)

| | Version 0 (one request per line) | Version 1 (balanced pipelined lines) |
|---|---|---|
| Lines | gpu-server → workstation; cpu-server → mini-pc; old-pc and old-server without work | old-server → mini-pc → gpu-server; cpu-server → old-pc → workstation |
| Network throughput (planner's estimate) | 28.0 tok/s | **90.5 tok/s** |
| Pay of the four small devices | 33 % | **41 %**, for 41 % of the compute |

| Device | Pay v0 | Pay v1 | Share of the compute | Busy v0 | Busy v1 |
|---|---:|---:|---:|---:|---:|
| workstation | 51.6 % | 34.1 % | 33.7 % | 44 % | 94 % |
| gpu-server | 15.9 % | 25.0 % | 25.3 % | 18 % | 92 % |
| cpu-server | 15.3 % | 13.0 % | 12.6 % | 35 % | 96 % |
| mini-pc | 17.2 % | 17.1 % | 16.8 % | 30 % | 95 % |
| old-pc | 0 % | 8.1 % | 8.4 % | 0 % | 90 % |
| old-server | 0 % | 2.6 % | 3.2 % | 0 % | 78 % |

"Share of the compute" is each device's speed over the total. In version 1 every device has work and is
paid about its share, with no bonus for being small, so splitting one machine into many hotkeys does not
pay: the workstation earns 34.1 % as one hotkey, 33.8 % as two half-speed ones sharing its memory, 13.5 %
as three, 35.6 % as four with 2.4 times its memory (the rounding of whole layers), and 19.6 % if it
pretends to be twice slower.

**The whole simulation on one MacBook Air.** Docker on a Mac has no GPU, so `scripts/demo.sh` lends the
Mac's own to the simulated devices (`scripts/engine_host.py`): each still computes as many times slower as
its profile says, and still sits behind its own network delay. The six devices, their validator and its
audits then make **about 50 tokens per second** together (78.6 at best; 21 on the processor alone). It is
one fanless laptop doing everybody's work: the estimate above is for devices with their own hardware.

**A device pulled out mid-answer** (17 December, on the running demo): the validator has a new plan about
1 s after the cut; the five others load their new layers and serve again 2 to 8 s later, and the answer
goes on from the words already written, on another line (`tests/test_move.py`).

**Measuring a fast device on a busy network.** A layer of a fast device costs less than the jitter of its
network: timed by the validator's clock alone while the other lines were working, the workstation once
seemed to compute for free (0.01 ms per layer) and was handed 19 layers out of 24. The cost of a layer is
now the larger of two values, the validator's and the one the device reports, over the fastest quarter of
24 calls, and never less than half of what the device computes for the whole test: a report can only make
a device look slower.

**Measuring devices in service.** A hop's time is the device's compute plus a cost per hop
(network, the validator's own work). On the Docker simulation, a hop took 25 to 280 ms more than the
device's own compute (medians). Charged per layer, it made a 4-layer device look 8 times slower than its probe
(old-server: 76 → 639 ms per layer), so the planner sidelined the small devices. In-service times now
charge a layer what the device computes (never less than the validator's own measurement) and the
rest of the hop per hop.

## 8. More questions at once (17 December)

On the simulation (six devices, two lines, one laptop computing for all), the same 32-word answer asked 1 to
24 times at the same instant, and the time until the last one is finished:

| Questions at once | 1 | 2 | 3 | 4 | 6 | 8 | 12 | 16 | 24 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| All answered after (s) | 2.3 | 2.7 | 2.6 | 2.5 | 3.4 | 6.8 | 10.2 | 11.8 | 20.8 |
| One after the other, it would take (s) | 2.3 | 4.6 | 7.0 | 9.3 | 13.9 | 18.6 | 27.8 | 37.1 | 55.7 |

Four questions take about the time of one, because a single question leaves every device idle while the
others work. Past six, the lines are full and the time grows with the number of questions, as it must:
a network only goes further with more devices. The seconds are those of one simulated laptop; the shape is
what carries over. The dashboard's Lab measures this curve again on any network (`/api/curve`).

## 9. How long a pass takes a device (18 December)

`scripts/calibrate.py` times the real engine on every shape of pass, on the Pi 5 (4 cores) and on the M5 (GPU). The
planner, the router and the simulated devices all use these times (`blin/calibration/`, `blin/timing.py`), scaled to each
device by what the validator measures. One layer of Qwen3.5-0.8B (Q8_0), milliseconds:

| Pass | Raspberry Pi 5 | M5 GPU |
|---|---:|---:|
| 1 token | 2.45 | 0.245 |
| 4 tokens (3 drafts to check) | 2.97 | 0.311 |
| 8 tokens | 4.54 | 0.343 |
| 64 tokens (a piece of prompt) | 22.5 | 1.13 |
| 512 tokens | 211 | 5.61 |
| 4 requests together, 1 token each | 4.15 | 0.389 |
| 4 requests together, 4 tokens each | 8.61 | 0.606 |
| Output head, 1 token | 19.0 | 2.07 |
| One more draft (MTP block) | 5.6 | 0.86 |

- **Checking 3 drafts costs 21 to 27 % more than computing one token**, for 2.2 tokens instead of 1 on average: this is why
  speculation pays on every device, not only because of the network.
- **Our CPU kernels** for small batches (`engines/llamacpp/`) took a token from 2.84 to 2.45 ms per layer on the Pi 5,
  and four requests together from 5.60 to 4.15 ms.
- The times were taken with 64 tokens already in memory: they are a little optimistic for long texts.

## 10. What one relay can carry (19 December)

The real router and real WebSockets, with devices that answer at once, on one core of the MacBook Air:

| | Before | Now |
|---|---:|---:|
| Hops per second, 8 lines of 4 devices | 12,765 | **21,165** |
| Hops per second, 32 lines of 3 devices | 12,911 | **18,412** |
| Choosing a line among 8 | 1.08 ms | 0.32 ms |
| Choosing a line among 512 | 49 ms | **1.75 ms** |

The relay now hands hidden states on without decoding them, and looks closely at a sample of the lines only. A device
makes about 32 hops per second at full load, so one process serves about **575 devices**. Hidden states make 5 KB per
hop each way: 11 KB per token written.

## 11. Incidents on the public testnet (22 December)

Subnet 733, with the final mechanism. The devices are three clients on the slow cores of one MacBook Air, and the iPhone app in
Apple's simulator; each reaches the validator through the internet. `scripts/testnet.sh day` causes the incidents, here
with an hour cut to a minute.

| What happens | How long until every device serves |
|---|---|
| A device is unplugged while it computes | 5 s |
| It comes back, is measured, and gets layers again | 12 s |
| An iPhone never seen before joins, registered on chain by the validator | 16 s |
| A device makes its work up, after a minute of honest work | **caught 25 s later**, banned, replaced in 5 s |
| The validator restarts | 28 s; it has kept the scores and the ban |
| The validator changes address: its Mac slept, the tunnel lost its name | 90 s after the new address is on chain |

## 12. Any open model (23 December)

The engine finds by itself where a model can be cut and what crosses each cut (`engines/llamacpp/llama-blin.cpp`). We checked it
on every architecture that our version of llama.cpp knows, with **tiny models whose weights are drawn at random**
(`scripts/tiny_models.sh` makes them, nothing is downloaded): 157 models, 3.5 GB in all (Mistral 5 since 29 December). They have the real structure of each
model, not its size: this proves the cut, not the speed nor the quality of the answers.

`tests/test_architectures.py` cuts each one everywhere it can be, sends real frames from piece to piece and compares every bit
with the model in one piece:

| Models | Result |
|---:|---|
| **150** | the same bits, at every possible cut |
| 3 | cannot be cut: every layer reads the others (Gemma's dense model for phones, HRM-Text, Metis 1.6) |
| 4 | do not write word after word (Dream, LLaDA, LLaDA-MoE, RND1): not for a line of machines |
| **0** | wrong |

Sixteen more, eight architectures with weights compressed to 8 and to 4 bits, give the same bits too.

**The largest open models**, through the router with 8-bit states, each device then audited by replay. Inventing any one of the
things a device sends is caught:

| Architecture | What crosses a cut, for one token | Where it can be cut |
|---|---|---|
| Amazon Ergo, Qwen 3.5 MoE | 1 vector | before every layer |
| GLM 5.3 | 1 vector | before layers 1, 2, 6, 10, …: the layers between share the choice of what they attend to |
| DeepSeek V4 | 4 vectors | before every layer from the fourth on: the first three choose their experts by the word itself |
| Kimi K3.1 | 1 vector, plus one per finished block of layers | before every layer |
| DeepSeek V4.1 | 4 vectors, and in its second half one row of the memory that its layers share | between the layers that share a memory, and every four layers in its second half |
| Mistral Large 4 | 1 vector | before some layers |
| Mistral 5 | 3 vectors: it carries three versions of each word side by side | before every layer |

**Models that look at a few words only** (GLM 5.3 and Mistral 5 read again the 2,048 earlier words that count most). In the tiny copies this number is 4 and 16, so that a text of 300 words really makes them choose.
Several people at once give the same bits as each one alone, as long as a pass has fewer than 32 words. From 32 words on, the processor adds in another order: the difference is a hair (10⁻⁹), but with random weights
two words are often almost equal, and the hair changes which one is read. One person alone gives exactly the same difference with passes of the same size: it does not come from sharing.

**Cost.** Same speed as our previous engine within 3 % on Qwen3.5-0.8B, on the GPU and on the CPU. A machine opens a model with
93 layers to plan it in 0.06 s, without loading any weight. Each pass spends 0.1 to 1.6 ms to keep its part of such a deep graph.

**How long a layer of a giant takes.** Layers of DeepSeek V4 Flash at their true size (3.6 GB each), on the GPU of an M5 that
reads 153 GB/s. The weights are holes in a file, so nothing is downloaded, and the experts are drawn at random for each token, the
worst case (`scripts/calibrate.py --label moe`). The answer means nothing; the time does, since a chip takes as long to multiply
zeros:

| Tokens computed together | 1 | 2 | 3 | 8 | 32 | 128 | 512 |
|---|---:|---:|---:|---:|---:|---:|---:|
| ms per layer | 1.4 | 2.9 | 3.6 | 8.4 | 31.2 | 72.8 | 111.0 |
| ms per token | 1.37 | 1.47 | 1.20 | 1.05 | 0.98 | 0.57 | 0.22 |

A pass takes 1.7 ms more, whatever the number of layers.

- For one token, a layer takes about what its memory needs to be read (0.23 GB: 1.5 ms).
- Tokens share little, because each one goes through its own experts: three together cost 2.6 times one. Sharing starts for good
  beyond 64 tokens. So a line of giants gains little from drafts when it is full, and much when it waits for the network.
- A layer of DeepSeek V4.1 Flash reads twice as much (7.6 GB, 0.46 GB for a word) and takes 2.6 to 3.0 ms for a word, where twice the
  time above is 2.7. For 24 words of 8 conversations it takes 38 ms, where twice the time of V4 Flash is 50.
- The output head takes 0.7 of a layer, and the layer that drafts 2.5 more. On Qwen3.5-0.8B both take 16.
- These are the best times of each shape: with a nearly full memory, a pass now and then waits 50 to 150 ms for the system.

**The memory to work.** Beside its layers, a machine needs room for the numbers of a pass (as the engine reserves it on a GPU):

| Requests on the line | 8 | 16 | 64 | 256 |
|---|---:|---:|---:|---:|
| Kimi K3.1 Pro | 0.3 GB | 0.4 | 0.8 | 2.7 |
| DeepSeek V4 Pro | 2.4 GB | 4.5 | 4.6 | 4.9 |
| GLM 5.3 | 0.4 GB | 0.4 | 0.5 | 1.0 |
| DeepSeek V4 Flash | 1.2 GB | 2.3 | 2.4 | 2.7 |

The planner counts it, and once more on the last machine if it drafts.

**Many conversations on one line.** What the engine had to learn (`engines/llamacpp/llama-blin.cpp`), measured on two of these
layers with 16 places, before and after:

| One pass, two layers | llama.cpp's way | Now |
|---|---:|---:|
| one conversation | 21.7 ms | **5.0** |
| 4 conversations, in neighbouring places | 28 | **11** |
| 4 conversations, in places apart | 118 | **12** |
| 8 conversations, in neighbouring places | 40 | **18** |
| 8 conversations, one place out of two | 230 | **20** |

- A line opened for 64 conversations costs what a line opened for 8 costs: 2.3 ms per layer for a single word in both (45 ms before
  with 64 places). DeepSeek V4 copied the long memory of every place for each word; it now lives in a ring.
- On Apple's GPUs, llama.cpp multiplies the words that share an expert as a matrix. With hundreds of experts they hardly ever share
  one, and one row at a time is faster up to about 64 words: 45 → 36 ms for 32 words through a layer. Beyond, the matrix wins again.

**The draft layer.** DeepSeek V4 and GLM 5.3 come with a layer that guesses the next words. On tiny copies of both, cut or whole,
on the GPU and on the processor, the answers are the same words with the guesses and without, and the guesses are the same
whether the model is cut or not.

**Real weights** (30 December). Qwen3.5 35B, a mixture of experts of 12.2 GB (UD-Q2_K_XL), on one of GitHub's computers (x86, no graphics card): whole, then cut before its
layers 10, 20 and 30, each part loaded alone. Over 24 passes, the scores of the words are the same to the last bit ([the run](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52633004156)). To do it again: `python -m mission.ladder exact "Qwen3.5 35B" UD-Q2_K_XL`.

**Not checked:** how often their guesses are right.

## 13. Direct links (23 December)

The machines of a line hand their work straight to each other, encrypted, without going back to the validator
([ARCHITECTURE.md](ARCHITECTURE.md) §4). `tests/test_links.py` runs real miners on one computer: same words as through the validator,
audits included; a link that breaks goes back through the validator, and nobody loses an answer.

**A connection that rests forgets its speed.** After a pause, TCP starts again with a few packets and waits for a round trip before
it sends more. In a line, each connection rests between two passes. So a machine sends a few bytes every 0.1 s to its neighbour
(`BEAT_S`). Time to deliver a message after a pause of 0.5 to 1 s, between two Linux containers, 300 Mbit/s:

| Message | Round trip | Without the beat | With it |
|---|---:|---:|---:|
| 30 KB (one word of DeepSeek V4 Pro) | 40 ms | 88 ms | **43** |
| 30 KB | 100 ms | 212 ms | **104** |
| 30 KB | 200 ms | 410 ms | **203** |
| 90 KB (three words) | 100 ms | 212 ms | **106** |

The time counts the way there and the acknowledgement back. **The beat halves it.**

**Not checked:** machines in different cities, IPv6, home routers that open no port.

## 14. Giants on a virtual clock (23 December)

No giant has run on BLIN on graphics cards yet. What a network of large machines would do is **simulated**: the validator's own code (`blin/`) measures 40 machines,
cuts the model, forms the lines, links the neighbours, answers and audits, on a clock that jumps from one event to the next
(`scripts/scale.py region`). What is not real is the machines: a pass takes the time measured on layers at their true size (§12), scaled by what
the model reads and by 70 % of the memory speed that the maker gives. The answers are those of our small model.

40 machines within 1,000 km of Paris, then within 1,500 km of Chicago. Each user asks, reads, and asks again:

| Model, middle of the region | Lines | Users at once | Tokens per second, in all | Each user | First word |
|---|---:|---:|---:|---:|---:|
| DeepSeek V4 Pro, Paris, every place taken | 7 | 169 | 285 | 4.2 | 2.4 s |
| a single user | 7 | 1 | 11 | 14.7 | 2.7 s |
| DeepSeek V4 Pro, Chicago, every place taken | 10 | 207 | 400 | 3.6 | 2.4 s |
| a single user | 10 | 1 | 11 | 15.4 | 2.7 s |
| GLM 5.3, Paris, every place taken | 6 | 137 | 273 | 2.3 | 2.3 s |
| a single user | 6 | 1 | 10 | 11.9 | 3.5 s |
| GLM 5.3, Chicago, every place taken | 8 | 158 | 354 | 2.4 | 2.1 s |
| a single user | 10 | 1 | 11 | 14.6 | 3.3 s |
| Kimi K3.1 Pro, Paris, every place taken | 3 | 82 | 53 | 1.5 | 2.9 s |
| a single user | 3 | 1 | 3 | 3.4 | 7.2 s |
| Kimi K3.1 Pro, Chicago, every place taken | 5 | 72 | 77 | 2.0 | 6.8 s |
| a single user | 5 | 1 | 3 | 3.3 | 8.4 s |

- **Direct links make 1.7 to 2.2 times more** than hops through the validator, in the same region with every place taken (DeepSeek V4 Pro: 183 tokens
  per second instead of 82 within 2,000 km of Paris, 284 instead of 165 with machines anywhere on the Earth).
- **Drafts are for lines with time to spare.** On a full line of DeepSeek V4 Pro they cost more than they bring, because three words wake three times
  the experts. Since the line stops them by itself, the same region writes 337 tokens per second instead of 265 (330 when they are
  switched off for good), and a user alone keeps them: 14 tokens per second instead of 11. From one run to another these figures move by about 4 %.
- **A server is as many machines as it has graphics cards** (*calculated* by the planner, `scripts/servers.py`). Two servers of 8 cards of 96 GB
  that hold DeepSeek V4 Pro make 39 passes per second if each is one machine, because one card computes while seven wait, and 291 if each
  card is a link of the line: 7.4 times more. A user alone gets 6.9 passes per second instead of 10.5, for the seven more hand-overs of each server. 5.2 times
  more for GLM 5.3, 7.8 for Kimi K3.1 Pro on three servers. So a miner connects once for each card.
- **The first word is slow.** Every word of a question wakes its own experts here, the worst case: we drew them at random. Words of a real text probably share some.
- What a region makes is 0.56 to 0.82 times what the planner promises, 0.7 on average: `scripts/scale.py world` counts that.

## 15. Machines that come and go (24 December)

Simulated as in §14, with DeepSeek V4 Pro (865 GB). Here a machine downloads at 1 Gbit/s the layers that it never held: 400 GB take an hour.

**One starts again every two minutes**, and is back 10 s later. 20 machines, every place taken, for 20 minutes. Without: its line is made again
with whoever is there (`BACK_S = 0`). With: the line waits for it, and it takes its place again.

| | Paris, without | Paris, with | Chicago, without | Chicago, with |
|---|---:|---:|---:|---:|
| Machines at work | 23 % | **99 %** | 34 % | **91 %** |
| Tokens per second, for users | 40 | **73** | 41 | **93** |
| Downloaded again | 3.5 TB | **0** | 1.6 TB | **0** |

A machine that comes back proves itself again in 50 to 70 s, and its line serves no user meanwhile if another one can. So the tokens
grow less than the machines at work, and users still wait for a place: this is far more restarts than a real network should see.

**One leaves for good every 15 minutes**, and a stranger joins: the machines stay 5 hours with 20 of them, 10 hours with 40. For 4 hours, with one user.
Before, the whole network waited for the downloads of a line under repair, and began again when anybody else left.

| Machines at work | Paris, 20 | Paris, 40 | Chicago, 20 | Chicago, 40 |
|---|---:|---:|---:|---:|
| Before | 34 % | 63 % | 32 % | 39 % |
| A broken line is repaired apart | **41 %** | **72 %** | **43 %** | **70 %** |

- **A giant wants machines that stay.** Each departure costs its line up to an hour of download, and no plan can change that.
- The planner also makes ten times fewer plans while a line loads: 397 instead of 4,048 in the first two hours of 24 machines around Chicago.
- One run of each: from one run to another such figures move by several points. The second table comes from a look every minute, without
  the validator's own questions; the command below looks just before each departure, with them.

## 16. Sixty-nine hours on the testnet (26 to 29 December)

The validator of subnet 733 on a rented server (2 processors, 4 GB, shared with other services), with two machines of ours on the same server that each hold half of
Qwen3.5-0.8B. `docker/validator.yml` starts it, and a line a minute of what it does is kept.

| | |
|---|---:|
| Time without a minute missing | 69.3 h |
| Restarts, or memory that ran out | 0 |
| Answers | 32,999 |
| Words written | 941,943 |
| Audits | 24,158 |
| Honest machines accused | 0 |
| Weights written on chain | 204 |

- **The pay follows the work.** Both machines are the same and share the layers: their weights were 0.49 and 0.51 at the end, and moved between a third and two thirds from one hour to the next.
- **Machines that lost their connection** came back by themselves, within a minute, and took their place again.
- A validator stopped on purpose, before this run, was at work again after 20 s.
- **What it does not show:** no cheater came, both machines are ours and on one server, and the model is small. Cheaters are played elsewhere ([INCENTIVE.md](INCENTIVE.md) §4 and §5);
  machines on different networks, in section 11.

## 17. A second validator (29 December)

`tests/test_second.py`, with Qwen3.5-0.8B on two machines that hold 9 and 15 layers. The records of the first validator's audits go through the format in which they travel, and another copy of
the model computes them again:

| | |
|---|---|
| Honest work | the same verdict for 8 audits of 8 |
| The same work with made-up numbers or words, accepted by the first validator | refused, 8 of 8: no weight |
| A machine that the first validator bans for nothing | keeps its weight |
| Work that the second validator has not looked at | no weight |
| A record of an audit | 0.45 MB for one layer and 37 passes |

**On another computer, with another chip.** 24 audits of work done by an Apple GPU, sent to a small Arm computer that has its own copy of the model: it accepted the 24 honest
ones and refused the same 24 with made-up numbers. **48 verdicts right of 48**, 0.07 s each on two of its cores.

**Live on the testnet.** The same small computer, on another network than the validator of subnet 733, with a key of its own (uid 2). It finds the first validator from the chain and checks one
audit every 30 seconds, on one core. Its first five hours ([its log](../evidence/testnet-733/second-validator.log)):

| | |
|---|---:|
| Audits it drew and computed again | 551 |
| The same verdict as the first validator | 551 |

The share of one of the two machines, as each validator found it at nearly the same time (they do not write at the same block):

| | 10:15 | 10:40 | 11:00 | 11:30 | 11:50 | 12:15 |
|---|---:|---:|---:|---:|---:|---:|
| First validator | 52.4 % | 51.4 % | 50.5 % | 59.1 % | 58.8 % | 56.1 % |
| Second validator | 53.9 % | 52.2 % | 53.7 % | 59.3 % | 61.3 % | 56.2 % |

- They follow each other within about 3 points, although each one counts over its own hours.
- **What it does not show:** no cheater came during these hours, both validators are ours, and the second one has about a thousandth of the stake of the first, too little to change what the machines receive.

**Anyone can compute it again.** `scripts/verify.py` takes ten of these audits, kept in [evidence/testnet-733](../evidence/testnet-733/README.md) with the validator's counters: 10 of 10 match, and
their copies with made-up numbers are refused, 10 of 10. In 75 hours: 35,530 answers, 1,015,968 words, 26,051 audits, no honest machine accused, 222 writes of the weights.

**With 2 to 64 validators** (`tests/test_validators.py`, simulated on the validators' own code and the rule of Yuma consensus): [INCENTIVE.md](INCENTIVE.md) §4.

## 18. What it costs to read (29 December)

A giant reads its customers' texts by 512 words at once. On a layer of DeepSeek V4 Flash at its true size (section 12), a word read that way takes 0.22 ms, a word written among three
conversations 1.19 ms: **5.5 times less**. `scripts/earns.py` puts it next to prices and electricity, in the lines that the planner makes, where the slowest upload of a line
often decides, since a word weighs the same on the network whether it is read or written ([PROPOSAL.md](PROPOSAL.md) §5).

## 19. A giant answers (30 December)

**DeepSeek V4 Flash, 291 billion parameters, with its real weights** compressed to 97 GB (`UD-Q2_K_XL`), on one line of 14 computers lent by GitHub: 16 GB of memory, 4 processor
threads and 2 to 4 layers each, no graphics card. They share nothing but the internet, and nobody can call them: everything goes through the validator. [The run](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52662654143) can be
read, and started again for nothing by anyone who copies the repository: `gh workflow run giant.yml -f model="DeepSeek V4 Flash"`, about 45 minutes.

| | |
|---|---:|
| Loaded, from the disk of each machine | 78 s |
| Right answers | 3 of 3 |
| One person: words written, first word | 0.8 tokens/s, 12.4 s |
| Reading 573 tokens | 33.8 s |
| 21 people at once, in all | 3.7 tokens/s, 0 failed |
| Audits | 14 of 14 machines checked, 0 refused |

- **What it shows**: a model that no machine of the line can hold, cut, relayed and checked, with its real weights. **What it does not**: a speed. Four processor threads read their memory
  tens of times slower than a graphics card.
- **Not done**: the chain (the pay was computed, not written), a machine killed during an answer (a single line has nobody to take over), a cheater.
- **The run before it found a fault of ours.** [An hour earlier](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52652198995), the same giant answered as well (157 audits, 0 failed), but the machine that held its last layers never passed one. What a machine keeps
  between its layers was written in 16 bits, which end at 65,504, and the first token of a text reaches 68,457 there: the numbers it showed were not finite, and its work was not paid. No tiny copy with
  random weights could show it. They are now divided by 128 (`wide16` in `blin/wire.py`), and `tests/test_links.py` holds a model with such numbers.
- In the same run Qwen3.5 0.8B had four lines: 164.9 tokens per second for 61 people, an answer that goes on after its machine is killed (2.08 s of silence at most), a cheater caught in 6 s.
- Kept here, since GitHub forgets: [the report, the figures and the log](../evidence/giant-2026-12-30/).

## 20. An NVIDIA card (30 December)

A Tesla T4 (2018, 16 GB), lent by Google for nothing. [One notebook](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/new_card.ipynb) builds the engine for CUDA, computes on the card and has the processor check it, as a validator does.

| | |
|---|---:|
| Audits of an honest card (100 questions, 15 ways to cut Qwen3.5-0.8B) | 1,500 of 1,500 pass, none in doubt |
| Error that all the words share, 99 of 100 audits | 0.18 % at most (limit 0.40 %) |
| Scatter of the scores, 99 of 100 audits | 0.023 at most (limit 0.038) |
| Cheats of `tests/test_audit.py` (layers skipped, 4-bit weights, one call in five...) | all caught; 6-bit weights on several layers are in doubt, then caught the second time |
| Cheats on the four machines of a line, drafts included | 4 of 4 caught |

A layer of DeepSeek V4 Flash at its true size (3.6 GB, random weights), next to the calculation of [SIMULATION.md](SIMULATION.md):

| Words computed together | Measured | Calculated |
|---|---:|---:|
| 1 | 0.93 ms | 1.26 ms |
| 8 | 5.2 ms | 5.3 ms |
| 32 | 15.5 ms | 16.7 ms |
| 128 | 38.1 ms | 42.7 ms |
| 256 | 77.5 ms | 52.1 ms |
| 512 | 150.7 ms | 63.7 ms |

- **To write, the calculation holds**: within 14 % from 8 to 128 words, and the card is faster than it below. **To read a long text, this card is 2.4 times slower than it.** What that changes: SIMULATION.md, "Compared with real measures".
- **One test failed, and the test was wrong.** It wanted the very same words with and without drafts, which is true on Apple's cards only. On the T4, 2 answers of 4 part at a word whose two best choices
  are 0.15 and 0.04 logit apart, under the 0.3 that we allow everywhere else. It now allows them there too. The corrected test has not run again on the card.
- **Not done**: a whole giant on such cards, the limits on a mixture of experts computed by one, an AMD card, a miner with one on the testnet.
- Kept here: [the report, the log and the times](../evidence/nvidia-t4-2026-12-30/).

## Reproduce

```bash
./scripts/build_engine.sh                      # builds engines/llamacpp/build/blin-shard
uv run python tests/test_reference.py          # sections 2 and 4 (add --gpu-layers 0 for CPU)
uv run python tests/test_audit.py              # section 6
uv run python scripts/calibrate_audit.py       # section 6, lighter weights
uv run python scripts/calibrate_audit.py --odd --only honest   # section 6, strange texts (15 minutes)
uv run python scripts/strategies.py            # section 6, what cheating earns (20 seconds; --every 120, --users 0.1)
uv run python tests/test_move.py               # section 7, an answer changes lines
uv run python tests/test_pipeline.py           # section 7 (add --gpu-layers 99 for Metal)
uv run python tests/test_planner.py            # section 7, plan and pay of the demo devices, today's planner
uv run python scripts/calibrate.py             # section 9 (see the script's help)
uv run python scripts/chip_gap.py dump in.npz  # section 4, chip gap (see the script's help)
uv run python scripts/pipeline_bench.py "llama:0:24" "llama:0:12 llama:12:24"   # section 5
uv run python scripts/bench_engines.py mlx     # section 1 (with mlx-lm installed; llama.cpp: llama-bench)
HOUR=60 scripts/testnet.sh day                 # section 11, after `up` and `local`
./scripts/tiny_models.sh && uv run python tests/test_architectures.py   # section 12
uv run python scripts/scale.py region --devices 20 --km 1500 --churn 120 --back 10 --seconds 1200               # section 15
uv run python scripts/scale.py region --devices 20 --km 1500 --churn 900 --seconds 14400 --users 1              # section 15
scripts/deploy_validator.sh user@server docker_network https://site            # section 16
uv run python tests/test_second.py             # section 17
uv run python tests/test_validators.py         # section 17, 2 to 64 validators
uv run python scripts/verify.py                # section 17, work of the testnet computed again on your computer
uv run python scripts/earns.py                 # section 18
```
