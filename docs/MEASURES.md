# BLIN measurements

Every number comes from a script of this repository and can be computed again (commands at the end). What each optimization brings to the whole network is in [PERFORMANCE.md](PERFORMANCE.md).

## 1. The cut is exact

A chain of shards against the whole model, Qwen3.5-0.8B, prompts and 24 words of answer, down to one layer per shard:

| Engine and device | max \|Δlogit\| | Same tokens |
| ------------------------- | -------------: | ----------- |
| llama.cpp, Mac Metal | **0** | yes |
| llama.cpp, Mac CPU | **0** | yes |
| llama.cpp, Raspberry Pi 5 | **0** | yes |

Cutting the model does not change a single bit, at any layer. The same holds on **real weights of a mixture of experts**: Qwen3.5 35B whole, then cut in four, gives the same scores to the last bit ([the run](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52633004156)).
Several requests on one line give the same bits as each one alone (`tests/test_pipeline.py`).

## 2. Precision

Hidden states travel as 8-bit integers, with one scale for every 32 values. What fewer bits cost, against the full-precision model, with 8-bit weights and three cuts in a row:

| Wire | Bytes per token | Same next token | KL divergence |
| --------------------------------- | --------------: | --------------: | ------------: |
| float16 (until 18 December) | 2,048 | 99.0 % | 5.1e-4 |
| **8 bits, a scale for 32 values** | **1,088** | **99.3 %** | **5.8e-4** |
| 6 bits | 832 | 97.4 % | 1.8e-3 |
| 5 bits | 704 | 94.1 % | 6.0e-3 |
| 4 bits | 576 | 88.5 % | 2.6e-2 |

So 8 bits keep the answers, for half the bytes. 8-bit weights agree with the full-precision model on 99.0 % of next words.

**Between chips.** The same layers give slightly different numbers on different chips, because each has its own kernels: 1.21 to 1.24 % of relative difference after 8 layers between an Apple GPU, its processor and an Arm one,
and 99.0 to 99.7 % of the same next words. This is what the limits of the audits allow for.

## 3. Audits

A validator computes a miner's layers again on its own processor, and compares. The limits were set on 28,500 calls of honest machines, against cheats:

| Shard | Honest | Mildest cheat measured | Threshold |
| ------------------------------------------------- | -----------------------------------------------: | --------------------------------: | -----------------------------------------------: |
| Hidden states, median relative error of a request | 1.8 % (99.9 % of calls under 4.5 %) | 16 % (4-bit weights) | 8 % |
| Hidden states, one call | 12 % at worst, about one call in 8,000 above 8 % | 13 %, on _every_ call | 8 %, but for 2 calls + 1 in 32, never above 30 % |
| Last shard, median logit error per request | 0.05–0.16 | 1.10 (4-bit weights instead of 8) | 0.6 |
| Last shard, largest logit error per call | 0.97 | | 2.0 |

**What an audit costs.** The text is read in one go, by one copy of the model that switches from a layer to another in 0.4 ms: 237 ms on two cores for 8 layers and 284 tokens, 33 ms on a GPU. An audit of one layer takes an eighth of it.

**Weights a little lighter than the ones assigned.** Their errors are no larger than those of an honest chip, but their shape differs: a chip rounds each token its own way, wrong weights push all of them the same way.
With e_i the error of token i in share of the size of its hidden state, the auditor measures what the tokens of a text have in common, less three standard deviations of what unrelated errors would give by chance (P pairs of tokens):

```
shared² = mean(e_i · e_j, i ≠ j) − 3 · √(2 · mean((e_i · e_j)²) / P)
```

On 60 questions of a validator and 15 cuts of the model, one layer drawn each time, 900 audits for each line (`scripts/calibrate_audit.py`):

| Machine | Passed | In doubt | Caught |
| ------------------------ | ------: | -------: | -----: |
| Honest, GPU | 100.0 % | 0.0 % | 0.0 % |
| Honest, CPU | 100.0 % | 0.0 % | 0.0 % |
| 6 bits | 3.0 % | 40.6 % | 56.4 % |
| 5 bits | 0.9 % | 12.1 % | 87.0 % |
| 4 bits | 0.1 % | 9.1 % | 90.8 % |
| 6 bits, then the right ones to show its work | 0.4 % | 49.6 % | 50.0 % |
| 5 bits, then right | 0.1 % | 21.3 % | 78.6 % |
| 4 bits, then right | 0.1 % | 6.3 % | 93.6 % |

- **A doubt is not paid, and two in a row are a failure.**
- **Odd texts do not harm honest machines**: 34 texts (code, words at random, one word 400 times, line breaks, emojis, Arabic, base64, zeros), whole and cut: the 2,040 audits of an honest GPU and of an honest processor all pass.
- **Taking the shift away does not help**: with a fixed shift learned from 80,000 words, no audit passes. With a full matrix, two of three are still in doubt.

**What cheating earns.** `scripts/strategies.py` plays a day of each strategy on the validator's own code, with the chances above. The cheater gets the benefit of what we do not know: all the time it saves becomes paid work, keys are free, and a new one
gets its layers at once. "Right where told": it holds both sets of weights, and uses the right ones for the tokens whose numbers it will have to show. Users ask half of the questions. Pay next to an honest machine; the first figure if it waits for the end of its bans, the second if it comes back at once with a new key:

| What a machine does | Audit every 14 s | Audit every 2 min |
| --------------------------------------------------------------- | ---------------: | ----------------: |
| 6 bits, 4 bits, or everything made up | 0 / 0 % | 0 / 0 % |
| 6 bits, then right | 0 / 0 % | 0 / 0 % |
| 6 bits, right where told | 0 / 1 % | 1 / 7 % |
| The same, for users only | 0 / 5 % | 4 / 29 % |
| Leaves out one layer in ten | 0 / 3 % | 1 / 20 % |
| Makes up one answer in ten | 0 / 3 % | 3 / 23 % |
| Makes up one answer in a hundred | 4 / 31 % | 62 / 74 % |
| 6 bits for users only, with a client that cannot show one layer | **57 / 56 %** | 55 / 55 % |

In every case, honest work pays more.

## 4. How long a pass takes

`scripts/calibrate.py` times the real engine on every shape of pass. The planner, the router and the simulated machines all use these times (`blin/timing.py`), scaled to each machine by what the validators measure. One layer of Qwen3.5-0.8B, milliseconds:

| Pass | Raspberry Pi 5 | M5 GPU |
| ---------------------------------- | -------------: | -----: |
| 1 token | 2.45 | 0.245 |
| 4 tokens (3 drafts to check) | 2.97 | 0.311 |
| 8 tokens | 4.54 | 0.343 |
| 64 tokens (a piece of prompt) | 22.5 | 1.13 |
| 512 tokens | 211 | 5.61 |
| 4 requests together, 1 token each | 4.15 | 0.389 |
| 4 requests together, 4 tokens each | 8.61 | 0.606 |
| Output head, 1 token | 19.0 | 2.07 |
| One more draft (MTP block) | 5.6 | 0.86 |

Checking 3 drafts costs 21 to 27 % more than computing one token, for 2.2 tokens instead of 1 on average: this is why speculation pays on every machine.

## 5. What one relay carries

The real router and real WebSockets, with machines that answer at once, on one core:

| | Before | Now |
| -------------------------------------- | ------: | ----------: |
| Hops per second, 8 lines of 4 devices | 12,765 | **21,165** |
| Hops per second, 32 lines of 3 devices | 12,911 | **18,412** |
| Choosing a line among 8 | 1.08 ms | 0.32 ms |
| Choosing a line among 512 | 49 ms | **1.75 ms** |

It hands hidden states on without decoding them. A machine makes about 32 hops per second at full load, so one process serves about **575 machines** when everything goes through it; with direct links, machines hand their work to each other.

## 6. Any open model, and the giants

The engine finds by itself where a model can be cut and what crosses each cut (`engines/llamacpp/llama-blin.cpp`). Checked on every architecture that llama.cpp can build, 157 tiny models with the real structure and random weights: `tests/test_architectures.py` cuts each one
everywhere it can be, and compares every bit with the model in one piece. **150 give the same bits at every possible cut**; the seven others do not write word after word, or have layers that all read one another. None is wrong.

**The largest ones** also go through the router, with 8-bit states and audits. Inventing any one of the things a machine sends is caught:

| Architecture | What crosses a cut, for one token | Where it can be cut |
| ------------------------- | ----------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| Amazon Ergo, Qwen 3.5 MoE | 1 vector | before every layer |
| GLM 5.3 | 1 vector | before layers 1, 2, 6, 10, …: the layers between share the choice of what they attend to |
| DeepSeek V4 | 4 vectors | before every layer from the fourth on: the first three choose their experts by the word itself |
| Kimi K3.1 | 1 vector, plus one per finished block of layers | before every layer |
| DeepSeek V4.1 | 4 vectors, and in its second half one row of the memory that its layers share | between the layers that share a memory, and every four layers in its second half |
| Mistral Large 4 | 1 vector | before some layers |
| Mistral 5 | 3 vectors: it carries three versions of each word side by side | before every layer |

**How long a layer of a giant takes.** Layers of DeepSeek V4 Flash at their true size (3.6 GB each), on the GPU of an M5 that reads 153 GB/s. The weights are holes in a file, and the experts are drawn at random for each token, the
worst case (`scripts/calibrate.py --label moe`):

| Tokens computed together | 1 | 2 | 3 | 8 | 32 | 128 | 512 |
| ------------------------ | ---: | ---: | ---: | ---: | ---: | ---: | ----: |
| ms per layer | 1.4 | 2.9 | 3.6 | 8.4 | 31.2 | 72.8 | 111.0 |
| ms per token | 1.37 | 1.47 | 1.20 | 1.05 | 0.98 | 0.57 | 0.22 |

- For one token, a layer takes about what its memory needs to be read (0.23 GB: 1.5 ms). Another model follows what it reads: a layer of DeepSeek V4.1 Flash (7.6 GB) takes 2.6 to 3.0 ms where we count 2.7.
- **Reading costs 5.5 times less than writing**: 0.22 ms for a word read by 512, 1.19 ms for a word written among three conversations.

**Many conversations on one line**: what our engine changed, on two of these layers with 16 places:

| One pass, two layers | llama.cpp's way | Now |
| --------------------------------------- | --------------: | ------: |
| one conversation | 21.7 ms | **5.0** |
| 4 conversations, in neighbouring places | 28 | **11** |
| 4 conversations, in places apart | 118 | **12** |
| 8 conversations, in neighbouring places | 40 | **18** |
| 8 conversations, one place out of two | 230 | **20** |

## 7. Direct links

The machines of a line hand their work straight to each other, encrypted ([ARCHITECTURE.md](ARCHITECTURE.md) §5). `tests/test_links.py`: same words as through a validator, audits included; a link that breaks goes back through the validator, and nobody loses an answer.

After a pause, TCP starts again with a few packets. So a machine sends a few bytes every 0.1 s to its neighbour (`BEAT_S`). Time to deliver a message after a pause, between two Linux containers, 300 Mbit/s:

| Message | Round trip | Without the beat | With it |
| ----------------------------------- | ---------: | ---------------: | ------: |
| 30 KB (one word of DeepSeek V4 Pro) | 40 ms | 88 ms | **43** |
| 30 KB | 100 ms | 212 ms | **104** |
| 30 KB | 200 ms | 410 ms | **203** |
| 90 KB (three words) | 100 ms | 212 ms | **106** |

## 8. Giants on a virtual clock

**Simulated**: the validator's own code measures 40 machines, cuts the model, forms the lines, links the neighbours, answers and audits, on a clock that jumps from one event to the next (`scripts/scale.py region`). A pass takes the time measured on layers at their true size (§6),
scaled by what the model reads and by 70 % of the memory speed that the maker gives.

| Model, middle of the region | Lines | Users at once | Tokens per second, in all | A user alone |
| --- | ---: | ---: | ---: | ---: |
| DeepSeek V4 Pro, Paris | 7 | 169 | 285 | 14.7 |
| DeepSeek V4 Pro, Chicago | 10 | 207 | 400 | 15.4 |
| GLM 5.3, Paris | 6 | 137 | 273 | 11.9 |
| GLM 5.3, Chicago | 8 | 158 | 354 | 14.6 |
| Kimi K3.1 Pro, Paris | 3 | 82 | 53 | 3.4 |
| Kimi K3.1 Pro, Chicago | 5 | 72 | 77 | 3.3 |

- **Direct links make 1.7 to 2.2 times more** than hops through the validator.
- **Drafts stop by themselves on a full line**: the same region writes 337 tokens per second instead of 265, and a user alone keeps them, 14 instead of 11.
- **A server is as many machines as it has graphics cards** (*calculated*, `scripts/servers.py`): 7.4 times more passes for DeepSeek V4 Pro on two servers of 8 cards, 5.2 for GLM 5.3, 7.8 for Kimi K3.1 Pro.
- What a region makes is 0.7 times what the planner promises, on average: `scripts/scale.py world` counts that.

**Machines that come and go.** DeepSeek V4 Pro, 20 machines, one that starts again every two minutes. Its line waits for it, and it takes its place again:

| | Paris, without | Paris, with | Chicago, without | Chicago, with |
| ---------------------------- | -------------: | ----------: | ---------------: | ------------: |
| Machines at work | 23 % | **99 %** | 34 % | **91 %** |
| Tokens per second, for users | 40 | **73** | 41 | **93** |
| Downloaded again | 3.5 TB | **0** | 1.6 TB | **0** |

## 9. On the testnet

**69 hours in a row** (26 to 29 December), subnet 733: the validator on a rented server of 2 processors and 4 GB, and Qwen3.5-0.8B cut in two.

| | |
| -------------------------------- | ------: |
| Time without a minute missing | 69.3 h |
| Restarts, or memory that ran out | 0 |
| Answers | 32,999 |
| Words written | 941,943 |
| Audits | 24,158 |
| Honest machines accused | 0 |
| Weights written on chain | 204 |

The pay follows the work: two machines that share the layers had weights of 0.49 and 0.51 at the end. After 75 hours: 35,530 answers, 1,015,968 words, 26,051 audits, no honest machine accused, 222 writes of the weights.
Ten of these audits are kept in [evidence/testnet-733](../evidence/testnet-733/README.md): `scripts/verify.py` computes them again on your computer, and refuses their copies with made-up numbers.

**Incidents**, caused on purpose (`scripts/testnet.sh day`):

| What happens | How long until every device serves |
| ----------------------------------------------------------------------- | ---------------------------------------------- |
| A device is unplugged while it computes | 5 s |
| It comes back, is measured, and gets layers again | 12 s |
| An iPhone never seen before joins, registered on chain by the validator | 16 s |
| A device makes its work up, after a minute of honest work | **caught 25 s later**, banned, replaced in 5 s |
| The validator restarts | 28 s; it has kept the scores and the ban |

**Two other validators**, on other computers, chips and another network, find the first one from the chain, draw its audits and compute them again: **3,689 audits, 3,689 times the same verdict** ([the logs](../evidence/testnet-733/)).
Of 24 audits of an Apple GPU sent to a small Arm computer, the latter accepted the 24 honest ones and refused the same 24 with made-up numbers. The share of one machine, as each of the two found it at nearly the same time:

| | 10:15 | 10:40 | 11:00 | 11:30 | 11:50 | 12:15 |
| ---------------- | -----: | -----: | -----: | -----: | -----: | -----: |
| One validator | 52.4 % | 51.4 % | 50.5 % | 59.1 % | 58.8 % | 56.1 % |
| The other | 53.9 % | 52.2 % | 53.7 % | 59.3 % | 61.3 % | 56.2 % |

## 10. A giant answers

**DeepSeek V4 Flash, 291 billion parameters, with its real weights** compressed to 97 GB (`UD-Q2_K_XL`), on one line of 14 computers lent by GitHub: **16 GB of memory**, **4 processor**
threads and 2 to 4 layers each, <u>**no graphics card**</u>. They share nothing but the internet, and nobody can call them: everything goes through the validator. [The run](https://github.com/AlexLeDevDu22/BLIN/actions/runs/53019373486) can be
read, and started again for nothing by anyone who copies the repository: `gh workflow run giant.yml -f model="DeepSeek V4 Flash"`, about 45 minutes.

| | |
| ------------------------------------- | -----------------------------------: |
| Loaded, from the disk of each machine | 75 s |
| Right answers | 3 of 3 |
| 25 people at once, in all | 0 failed |
| Audits | 14 of 14 machines checked, 0 refused |

**One answer was kept with its receipt**, and what the 14 machines computed for it. Right after the run, three other computers drew two machines each, downloaded their layers from Hugging Face, 4.5 GB of the 97, and computed them again:

| | Machines drawn | Hidden states, median and worst | In all |
|---|---|---:|---:|
| x86 server, 4 threads, 16 GB | the 5th and the 7th of the line | 0.02 % and 0.32 %, 0.77 % and 0.85 % | 76 s |
| Arm server, 4 threads, 16 GB | the 10th and the 13th | 0.34 % and 3.37 %, 0.14 % and 0.27 % | 52 s |
| Mac, 7 GB of memory | the 2nd and the 5th | 0.47 % and 6.68 %, 0.45 % and 0.62 % | 147 s |

Anybody can do it, [in a browser](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/check_giant.ipynb) or with `scripts/receipt.py --file evidence/giant-2026-12-31`. On a bare computer, `scripts/check_giant.sh` took 63 seconds for one machine: Python and the engine, the layer of 2.2 GB, and the computing. GitHub [does it again every day](https://github.com/AlexLeDevDu22/BLIN/actions/workflows/check.yml).

**The day before, 14 other computers had given the same answer to the same question**, word for word over 53 tokens, with the model cut in other places ([its run](https://github.com/AlexLeDevDu22/BLIN/actions/runs/52662654143)).

Kept here: the reports, the figures and the logs of [31 December](../evidence/giant-2026-12-31/) and of [30 December](../evidence/giant-2026-12-30/).

## 11. An NVIDIA card

A Tesla T4 (2018, 16 GB), lent by Google for nothing. [One notebook](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/new_card.ipynb) builds the engine for CUDA, computes on the card and has the processor check it, as a validator does.

| | |
| ------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------: |
| Audits of an honest card (100 questions, 15 ways to cut Qwen3.5-0.8B) | 1,500 of 1,500 pass, none in doubt |
| Error that all the words share, 99 of 100 audits | 0.18 % at most (limit 0.40 %) |
| Scatter of the scores, 99 of 100 audits | 0.023 at most (limit 0.038) |
| Cheats of `tests/test_audit.py` (layers skipped, 4-bit weights, one call in five...) | all caught; 6-bit weights on several layers are in doubt, then caught the second time |
| Cheats on the four machines of a line, drafts included | 4 of 4 caught |

**A mixture of experts, with its real weights**: Qwen3.5 35B in 2 bits, 12.2 GB, whole on the same kind of card ([the notebook](https://colab.research.google.com/github/AlexLeDevDu22/BLIN/blob/main/scripts/new_card_moe.ipynb), 15 minutes). With the limits of models in 4 bits or fewer ([INCENTIVE.md](INCENTIVE.md) §4), 598 audits of 600 pass, 2 are in doubt and none accuses the card: [the log](../evidence/nvidia-t4-2026-12-31/moe.txt).

A layer of DeepSeek V4 Flash at its true size (3.6 GB, random weights), next to the calculation of [SIMULATION.md](SIMULATION.md):

| Words computed together | Measured | Calculated |
| ----------------------- | -------: | ---------: |
| 1 | 0.93 ms | 1.26 ms |
| 8 | 5.2 ms | 5.3 ms |
| 32 | 15.5 ms | 16.7 ms |
| 128 | 38.1 ms | 42.7 ms |
| 256 | 77.5 ms | 52.1 ms |
| 512 | 150.7 ms | 63.7 ms |

To write, the calculation holds: within 14 % from 8 to 128 words. What the slower reading of this card would change: [SIMULATION.md](SIMULATION.md). Kept here: [the report, the log and the times](../evidence/nvidia-t4-2026-12-30/).

## 12. Can a customer tell?

A model is sold under one name and in one precision. Someone serves it lighter: same name, same price, less memory. We asked 600 questions with known answers, to fill in forms: a total, a date, an order number, among others that look like it (`scripts/same_name.py`). Qwen3.5-0.8B, sold in 8 bits,
always writes its likeliest word:

| What answers | Weights | Right answers | Answers that changed |
| ------------------------------------------- | -----: | ------------------: | ------------------: |
| **8 bits, what is sold** | 834 MB | 95.2 % (93 to 97) | |
| The same on a processor: an honest machine | 834 MB | 95.2 % (93 to 97) | 1.0 % (0 to 2) |
| 6 bits | 647 MB | 94.3 % (92 to 96) | 1.2 % (1 to 2) |
| 4 bits | 547 MB | 99.7 % (99 to 100) | 5.3 % (4 to 7) |
| 3 bits | 481 MB | 85.8 % (83 to 88) | 13.0 % (11 to 16) |

In brackets, where the figure would be 95 times in 100 with other questions. The lighter files are made from the file in 8 bits by `llama-quantize`.

**No.** In 6 bits, the answers change as often as with an honest machine that has another chip, and here 4 bits even do better at this easy job: whoever looks at answers finds nothing. The same files in front of our auditor, one layer computed again each time, 600 audits for each line (40 questions, 15 cuts):

| What answers | Passes one check | In doubt | Caught |
| ------------ | ---------------: | -------: | -----: |
| 6 bits | 0.8 % | 52.8 % | 46.3 % |
| 4 bits | 0.2 % | 10.3 % | 89.5 % |
| 3 bits | 0.2 % | 4.8 % | 95.0 % |

With other questions, section 3 found 3.0 % for 6 bits. A doubt is not paid, and two in a row are a failure. Someone who also keeps the right weights, only to show their work, does no better: 0.3, 0.2 and 0.0 % of checks passed. The one who uses them for the very words that it will have to show passes more often (52, 27 and 20 %), and is caught after a few checks: section 3 says what it earns.

## Reproduce

```bash
./scripts/build_engine.sh                                      # builds engines/llamacpp/build/blin-shard
uv run python tests/test_reference.py                          # sections 1 and 2
uv run python tests/test_audit.py                              # section 3
uv run python scripts/calibrate_audit.py                       # section 3, lighter weights (--odd --only honest: strange texts)
uv run python scripts/strategies.py                            # section 3, what cheating earns
uv run python scripts/calibrate.py                             # section 4 (see the script's help)
./scripts/tiny_models.sh && uv run python tests/test_architectures.py   # section 6
uv run python tests/test_links.py                              # section 7
uv run python scripts/scale.py region --devices 20 --km 1500 --churn 120 --back 10 --seconds 1200   # section 8
uv run python scripts/verify.py                                # section 9, work of the testnet computed again on your computer
gh workflow run giant.yml -f model="DeepSeek V4 Flash"         # section 10, from your own copy of the repository
uv run python scripts/same_name.py                             # section 12, with llama-quantize on the PATH
```
