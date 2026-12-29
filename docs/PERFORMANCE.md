# What each optimization brings

BLIN was measured before the first optimization, then after each one: the same six devices, the same ten questions, the
same model (Qwen3.5-0.8B, 8 bits). Each step keeps all those before it. **What counts here is the gain of each step**: the speeds are those of small devices.
How fast a giant would answer on large machines is calculated in [SIMULATION.md](SIMULATION.md): [build a line](https://blin.garinio.com/simulation/).

![Four curves, from the start to the last optimization](perf/curve.jpg)

From the first line to the last, on the same devices: a user alone gets **2.8 times** more words per second, the whole network
makes **2.6 times** more, the first word of a long question comes **4.7 times** sooner, and the one of the next question of a
conversation **14 times** sooner.

| | Optimization | One user, tok/s | Every place taken, tok/s in all | First word, short question | First word, 500 words to read | First word, next question of a chat |
|---|---|---:|---:|---:|---:|---:|
| | Start | 9.5 | 56 | 454 ms | 4,071 ms | 2,582 ms |
| 1 | Planner | 14.3 | 72 | 217 ms | 1,365 ms | 816 ms |
| 2 | CPU kernels | 14.3 | 71 | 216 ms | 1,325 ms | 822 ms |
| 3 | MTP speculation | 24.9 | 85 | 231 ms | 1,422 ms | 857 ms |
| 4 | Prompt lookup | 25.7 | 93 | 222 ms | 1,310 ms | 831 ms |
| 5 | Adaptive draft length | 26.8 | 88 | 222 ms | 1,357 ms | 867 ms |
| 6 | int8 on the wire | 27.0 | 90 | 213 ms | 1,231 ms | 775 ms |
| 7 | Chunked prefill | 27.0 | 98 | 215 ms | 846 ms | 578 ms |
| 8 | Continuous batching | 27.0 | 150 | 217 ms | 858 ms | 579 ms |
| 9 | Conversation cache | **27.0** | **147** | **217 ms** | **868 ms** | **178 ms** |

Measured on the Docker simulation on 19 December 2026 (`docs/perf/*.json` has every answer). The start is the code of 18
December, which already worked on several questions at once.

## What each one does

1. **Planner.** Decides which device holds which layers. It now counts what a device really does in this network (a few
   tokens at a time, for several questions together, the question to read), makes a fast line for those who come first, and
   plans a network of any size. `blin/planner.py`
2. **CPU kernels.** Our own matrix code for the small batches this network makes: a token costs a Raspberry Pi 5 14 %
   less, four questions together 26 % less. `engines/llamacpp/`
3. **MTP speculation** (multi-token prediction). Qwen3.5 has a small extra block that guesses the words after the next
   one. The last device proposes them, the line checks them all in one trip. A wrong guess costs a little time, never a
   wrong word.
4. **Prompt lookup.** When the last words already stand earlier in the text, what followed them there is proposed too. It
   shines on a text to correct: twice as fast.
5. **Adaptive draft length.** Before each trip, the number of guesses that makes the most words per second, on this line,
   at this moment, from the confidence of each guess. `blin/router.py`
6. **int8 on the wire.** The numbers sent from device to device take half the bytes, with one scale for 32 values. It
   counts on slow uploads. `blin/wire.py`
7. **Chunked prefill.** A long question is cut into pieces: the second device starts on the first piece while the first
   device reads the second.
8. **Continuous batching.** A device computes together the questions that wait for it, in the groups that cost it the
   least time. `blin/worker.py`
9. **Conversation cache.** A line keeps what it has read: the next question of a conversation only has its new words read.

How each works, with its equations: [OPTIMIZATIONS.md](OPTIMIZATIONS.md).

## How it is measured

- **Six devices** (`docker/compose.yml`): a workstation, two servers, two PCs and an old server, ten times slower than the
  first, each with its memory limit, its network delay (2 to 35 ms) and its upload speed. None can hold the model alone.
- **Real computing, real durations.** Every device runs the real engine, and each pass takes the time that the same pass
  was measured to take on a Raspberry Pi 5 or an M5 GPU ([MEASURES.md](MEASURES.md) §9), times the slowness of the device.
- **One user**: ten questions (a chat, a story, a reasoning, code, French, a file to edit, an extraction, a translation, a
  summary, a long text), 128 words each, twice, one at a time.
- **Every place taken**: as many questions at once as the lines have places, a new one as soon as one ends, for 60 s.
- **The validator asks nothing itself** during these measures; its audits go on. On a real network it also gives work to
  devices that wait, in the time users leave: see *Users first* below.

## Checked a second time, on a virtual clock

`scripts/bench.py` runs the same router and the same devices on a virtual clock, where a laptop that gets hot changes
nothing. 300 s for each full network, mean of two starts. From the planner on, the two agree within 3 % for one user. With
every place taken, Docker is up to 10 % lower: the Mac plays six devices at once and cannot always keep up with them.

| Step | One user, tok/s | Every place taken, tok/s | First word | 500 words | Next question | Tokens per trip (mean of the ten questions) | Tokens per second of computing |
|---|---:|---:|---:|---:|---:|---:|---:|
| Start | 8.3 | 65.2 | 462 ms | 3,736 ms | 2,364 ms | 1.00 | 12.6 |
| + Planner | 14.2 | 71.3 | 212 | 1,101 | 716 | 1.00 | 13.8 |
| + CPU kernels | 14.2 | 72.6 | 212 | 1,101 | 716 | 1.00 | 14.2 |
| + MTP speculation | 25.3 | 91.0 | 228 | 1,148 | 745 | 2.61 | 22.3 |
| + Prompt lookup | 26.1 | 95.1 | 228 | 1,148 | 745 | 3.79 | 22.5 |
| + Adaptive draft length | 27.1 | 91.6 | 231 | 1,151 | 747 | 3.71 | 22.4 |
| + int8 on the wire | 27.7 | 95.0 | 220 | 1,100 | 715 | 3.71 | 22.2 |
| + Chunked prefill | 27.7 | 99.2 | 220 | 840 | 569 | 3.71 | 21.3 |
| + Continuous batching | 27.7 | 163.3 | 220 | 840 | 569 | 3.71 | 31.3 |
| + Conversation cache | **27.7** | **163.3** | **220** | **840** | **180** | 3.71 | **31.3** |

The last column is the fairest one between networks: how many tokens come out of one second of a device's work, all
devices added up. It went from 12.6 to 31.3: **the same devices do 2.5 times more with the same effort.**

## What the final network loses without each one

A step can look small because the one before has already done part of its work. So we also take the final network and
remove one optimization at a time (virtual clock):

| Without | One user | Every place taken | First word | 500 words | Next question |
|---|---:|---:|---:|---:|---:|
| CPU kernels | 0 | −2 % | 220 ms | 840 ms | 180 ms |
| MTP speculation | **−39 %** | **−20 %** | 200 | 815 | 165 |
| Prompt lookup | −2 % | −3 % | 220 | 840 | 180 |
| Adaptive draft length | −5 % | −1 % | 216 | 836 | 179 |
| int8 on the wire | −2 % | −1 % | 231 | 851 | 191 |
| Chunked prefill | 0 | −11 % | 220 | **1,100** | 180 |
| Continuous batching | 0 | **−40 %** | 220 | 840 | 180 |
| Conversation cache | 0 | 0 | 220 | 840 | **569** |

- **CPU kernels only count on the second line**, the one with the Raspberry Pis: the planner keeps them out of the fast one.
  In a network of Raspberry Pis, each would do a quarter more.
- **Adaptive length is worth 5 % on these two fast lines.** It matters more when lines are unequal: no fixed length is good
  at both. The best one for a full network (3 guesses) gives 26.0 and 163 tok/s, the best for a user alone (8) 26.8 and 140.

## It depends on the question

A user alone, tokens per second (virtual clock; the start gives 8.3 everywhere):

| | Edit a file | Extract a list | Code | Summary | Reasoning | Long text | Chat | Story | French | Translation |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| MTP | 48.1 | 46.6 | 29.3 | 27.1 | 30.1 | 26.8 | 21.2 | 19.1 | 19.2 | 16.8 |
| Everything | **105.3** | 59.4 | 30.7 | 30.4 | 29.3 | 28.5 | 23.9 | 20.9 | 19.6 | 16.7 |

The easier the next word is to guess, the faster the network goes. A text to edit comes out mostly as a copy.

## Users first

Devices that wait earn nothing, so the validator gives them questions of its own, and checks them on those. These must
not slow a user down: on each device, a validation pass goes in only if it should end before the user's next one comes.

| A user alone, six devices | Tokens per second |
|---|---:|
| Validation as it was | 14.8 |
| Validation that gives way | **24.8** |
| No validation at all | 29.2 |

Virtual clock: Docker cannot show it, because when all its devices work at once, 8 passes out of 10 of the two fast ones
take the Mac longer than they should.

## The answers stay the same

Speed that changes the answer is not an optimization. `tests/test_speculation.py` compares the optimized network with the
plain one, word for word: on a GPU, one question at a time, the answers are identical. On a CPU, or when questions are
computed together, a device rounds its numbers differently from one batch size to another, so two words that the model finds
equally good can swap; it is the same without any of these optimizations. int8 on the wire keeps the same next word 99.3 %
of the time against the full-precision model, as many as before (99.0 %).

## What we tried and did not keep

| Idea | What it gave | Decision |
|---|---|---|
| Weights in 4 bits on the least sensitive layers | 12 layers of 24: the same next word 90 % of the time instead of 99 % (`scripts/mixed_bits.py`) | No for a model this small |
| 6, 5 or 4 bits on the wire | the same next word 97.4, 94.1, 88.5 % of the time | No: the answers drift |
| Trees of guesses (SpecInfer) | 7 % more tokens per trip for 30 to 70 % more computing: the recurrent layers of Qwen3.5 compute each branch apart | No for this family |
| A trip that leaves before the last one is back (PipeInfer) | 15 % at most, for a user alone, paid in computing | Not now |
| A copy that takes the place of the guesses of MTP | when they differ, MTP is right 65 % of the time, the copy 10 % | The copy only extends them |
| A fixed number of guesses | 26.0 and 163 tok/s, or 26.8 and 140: never 27.7 and 163 | Adaptive length |
| Questions computed together that each guess as far as if alone | 160.0 tok/s; stopping when one more guess is not worth its time for the group: 163.4 | The group decides |
| Validation that never makes a user wait | a user alone 11 % faster, but its line makes 25 % fewer tokens: its devices would earn less with a user than without | No: serving users must never cost a device its pay |
| Everything that waits computed together | 17 % fewer tokens than groups chosen from measured times | Chosen groups |
| Ordering the devices of a line by distance | nothing while every trip went through the relay | Done since, with direct links |
| Moving layers between devices at work | 1 to 2 % | No |
| Tensor parallelism over the internet | 5 to 12 times slower (*modeled*) | Only inside a home, later |
| Accepting guesses that are only plausible | faster, but the answer changes and an audit could no longer tell a cheat | No |

## A network of any size

Nothing in BLIN grows with the size of the network: it is cut into regions of 500 machines at most, each with its relay. What
regions of large machines would make with a giant, and what a hundred thousand of them would make on the whole Earth, is simulated with
the validator's own code: [ARCHITECTURE.md](ARCHITECTURE.md) §10, [MEASURES.md](MEASURES.md) §14.

## On two real devices

A MacBook Air (GPU) and a Raspberry Pi 5 (processor), joined through the internet, 1,200 MiB each so that neither holds the
model alone. Three runs of each version, in turn, on 22 December 2026 (`docs/perf/real-*.json`); the median, and the
range between brackets.

| | Start | Now | |
|---|---:|---:|---|
| One user, tok/s | 29.7 (26.2 to 29.8) | **41.0** (40.1 to 41.1) | 1.4 times faster |
| The same, correcting a text | 30.1 | **150.9** | 5 times faster |
| First word, next question of a chat | 632 ms (589 to 834) | **155 ms** (147 to 157) | 4 times sooner |
| Every place taken, tok/s in all | 84 (39 to 94), 6 places | 86 (71 to 90), 8 places | no clear gain |
| First word, short question | **129 ms** (129 to 159) | 205 ms (176 to 219) | slower |
| First word, 500 words to read | **982 ms** (940 to 1,331) | 1,583 ms (1,583 to 1,596) | slower |

The gains are smaller than in the simulation, and two figures get worse. In these runs the plan gives the Pi six layers, against two
to four before, and the Pi is the slow one of the two. With only two devices there is one possible line, so most of what the planner does for a
larger network has nothing to choose from.

## What these figures do not say

- The table above comes from devices simulated from two real chips. Two real ones are measured below; the iPhone is not yet.
- One model, the smallest of its family. A larger one spends more time computing and less on the network, so speculation
  and batching keep their gains, and int8 on the wire counts less.
- The durations were measured with short texts in memory: with thousands of words, each pass is a little slower.

## Reproduce

```bash
BLIN_NO_BROWSER=1 BLIN_IDLE_UNLOAD=0 scripts/demo.sh up              # add BLIN_WITHOUT=mtp,lookup,... to switch some off
uv run python scripts/bench_network.py --label my-run                # about 5 minutes, nothing else running
scripts/demo.sh down
uv run python scripts/bench.py --record                              # once: what the model answers
uv run python scripts/bench.py --without mtp                         # the virtual clock, without one of them
uv run python scripts/video/curve.py                                 # draws the figure
```
