# BLIN incentive mechanism

**BLIN pays for verified useful work, and each device earns its own speed.** It does not pay for
what a miner says about itself, how small or large its hardware is, or how long it has been around.
A Raspberry Pi earns what it computes, not what the big machines leave over. Everything marked
*in code* is implemented in `blin/validator.py`, `blin/router.py`, `blin/audit.py` and
`blin/planner.py`, with the test or live run that proves it.

This is version 1. Version 0 paid the same price but served one request per line, so a line's fast
devices did nearly all the work and every device waited most of the time: on the six-device demo, the
two smallest had no work at all and the fastest was busy 40 % of the time. Version 1 changes who gets to
work and when work counts as verified, not the price.

## 1. Price

```
units(miner) = layers it holds  (+ HEAD_UNITS = 16 if it holds the output head)
work         = Σ units over the tokens of completed requests, released by a passed audit (§4)
score       ← 0.3 · work / epoch_seconds + 0.7 · score        (0 while banned)
weights      ∝ score
```

The last device projects hidden states onto the 248k-word vocabulary, checks the drafts of the pass and
proposes the next ones (speculation, [PERFORMANCE.md](PERFORMANCE.md)). For a pass of three tokens and
three drafts this costs as much as 15.5 layers of Qwen3.5-0.8B on an M5 and 15.9 on a Raspberry Pi 5
(`blin/timing.py`, measured). Only tokens kept in the answer are paid: refused drafts are the line's own
cost, so nobody gains by proposing bad ones. User tokens and validation tokens pay the same. Prompt
processing is not paid: its cost depends on prompt length, which the requester controls.

Every epoch (30 s, or longer when the chain's weight rate limit requires it), scores become weights
on chain through `bt.SetWeights`, which handles commit-reveal. They carry
`version_key = SPEC_VERSION`, so the subnet can reject validators that run outdated scoring.

## 2. A line carries several requests at once

A line is one copy of the model spread over a few devices ([ARCHITECTURE.md](ARCHITECTURE.md)). In
version 0 it served one request at a time: while one device computed, every other device of the line
waited, and every network round trip was added to every token. The demo's Raspberry Pi held one
layer and was busy 4 % of the time.

Now every shard holds **8 to 16 sequence slots** (llama.cpp `n_seq_max`, 1 024 tokens each): as many as
the memory of the line's devices allows once they hold their layers. A request
takes one slot on every device of its line, so the line works like an assembly line: while the
tablet computes a pass of request A, the Pi computes a pass of request B (a pass: one token and the
drafts of the next ones). Passes that wait for the same device are computed together. With u_i the
measured time of one layer on device i for one request of a batch, a_i how many times longer it is for a
request alone, k_i its layers and rtt_i its fixed hop cost (network, engine):

```
work        w_i = (k_i + 16 · head_i) · u_i
bottleneck  c   = max_i w_i + 0.8 ms                   the slowest device sets the pace of a full line
alone       L   = Σ_i (w_i · a_i + rtt_i)              a pass of a request that has the line for itself
full        T   = W + Z + (S − 1) · c · W / (W + Z)    a pass with S requests on the line (W = Σ w_i, Z = Σ rtt_i)
capacity    X   = S / T                                passes per second
```

T is the balanced-job bound of a closed queueing network. Against the 65 ways to make lines of the
demo's six devices, each run on the virtual network of `scripts/bench.py`, X follows the tokens each line
really makes with a correlation of 0.98.

Network time overlaps with computing, so a Pi on a home connection loses nothing to its round trip.
Slots are exact: a shard serving 6 interleaved sequences returns bit-identical logits and hidden
states to a shard serving one, on CPU and on Metal, and resetting one slot leaves the others
untouched (`tests/test_pipeline.py`: difference 0.0000). *In code.*

## 3. Balanced lines

Within a line, every device gets as many layers as it computes in the same stage time c
(water-filling). The planner searches the smallest c for which the line holds the whole model, for
every choice of which devices hold the token table and the output head, and for every number of slots
(more of them take memory from the layers). Memory is a hard limit. Lines are formed by speed tiers: a
device that can hold the whole model serves alone; the others, sorted by speed, are grouped until a group
holds the model; a device left over joins the line it speeds up most. The version 0 plan and a few
random ones are built too, then each is improved by moving or swapping one device at a time.

The best plan has the highest *capacity × √(speed users see) × share of the devices that have work*. Who
shares a line with whom hardly changes the capacity, since each device works at its own pace anyway, but
changes a lot what a user gets: fast devices together make an express line. Users take the fastest lines
first, so a line counts by how often the load reaches it. A device waits only if it would cost the network
more than its share: without work it would earn nothing and leave. On the demo network the result equals the
best of all 203 ways to group the devices, and stays the best when any one of them leaves
(`tests/test_planner.py`). *In code.*

So a slow device never caps a fast line, and a fast device never leaves a slow one a one-layer
scrap. In a balanced, full line every stage takes about c, and a device earns about its own measured
speed in layer-tokens per second, whoever its line-mates are.

**Traffic keeps every line full.** Every 0.2 s, a line with fewer than d = min(S − 1, ⌈L / c⌉) requests in
flight gets one more validation request (64 tokens, random prompt and seed). A user request takes a
slot on the proven line that should end its answer first: the time to read its prompt, then its passes
with the users already on that line. Validation never takes the last slot of a line, and gives its others when users
need them: one of its requests ends at once, its devices owed what they made. When all the slots hold users, the next
place goes to the one who has waited the longest; a question asked meanwhile cannot take it. Every line
therefore works all the time whoever sends the traffic, and the validator has no traffic to steer. *In code.*

**Users go first on every device.** The validator knows when the next pass of a user should come to a device: it
timed the ones before. A pass of its own goes in only if it should be over by then, give or take 5 % of a pass.
So validation fills the gaps, devices are paid for those gaps, and users keep most of their speed. On the demo network
(simulated: `scripts/scale.py region --demo --users 1`), tokens per second for each user and for their line, validation
included (validation alone has that line make 48):

| Users | Each user, before | Each user, now | The line, before | The line, now |
|---|---:|---:|---:|---:|
| 1, asks all the time | 14.8 | **24.8** | 54 | 40 |
| 1, reads 6 s between two questions | 14.5 | **24.5** | 52 | 47 |
| 3, ask all the time | 15.4 | **21.3** | 64 | 59 |
| 3, read 6 s between two questions | 15.0 | **24.4** | 59 | 47 |

A user alone would have 29.2 without any validation. One who wanted to lower the pay of a line could take 17 % from it at
most, by asking all the time. Miners are not told which passes are validation. *In code.*

Demo network, modelled from `docker/compose.yml` (pay: `tests/test_planner.py` prints it; "busy now":
the devices' engines on the virtual network of `scripts/bench.py`, every slot taken):

| Device | Pay v0 | Pay now | Compute share | Busy v0 | Busy now |
|---|---:|---:|---:|---:|---:|
| gaming-pc | 53.3 % | 40.1 % | 33.9 % | 40 % | 96 % |
| laptop | 11.3 % | 19.3 % | 25.5 % | 15 % | 82 % |
| phone | 22.1 % | 18.3 % | 17.0 % | 30 % | 81 % |
| raspberry-pi | 13.3 % | 12.2 % | 12.1 % | 30 % | 96 % |
| tablet | 0 % | 8.1 % | 8.5 % | 0 % | 95 % |
| pi-zero | 0 % | 2.0 % | 3.0 % | 0 % | 71 % |

The four small devices go from 35 % to 41 % of the rewards, matching their 41 % of the computing power, and
the two smallest had no work at all. The gaming-pc earns a little more than its share and the laptop a
little less: the laptop's memory holds no more layers, so its line-mate computes them. The whole network
makes 150 tokens per second, measured in Docker, where version 0 made 23 (modelled): how, step by step, is
in [PERFORMANCE.md](PERFORMANCE.md).

### Why pay stays linear

We pay no bonus to small devices. Any rule that pays a device more than its verified compute is
farmed by a big operator splitting itself:

| Rule we rejected | How it gets farmed |
|---|---|
| Concave pay (√work) | split into k hotkeys: pay × √k |
| Small-device bonus | the big box registers as many 1 GB hotkeys |
| Flat pool per device holding layers | weights are memory-mapped, so N hotkeys on one box share one copy of them |
| Bonus for being needed in a line | announce just-too-small memory to be needed |
| Cap per coldkey | coldkeys are free |

With linear pay and the same planner (`tests/test_planner.py`, demo network): the gaming-pc split
into two half-speed hotkeys sharing its memory earns 15.0 % instead of 40.1 %; 33.7 % if each of them
claims all of its memory (weights are memory-mapped, so both can hold the same copy), and 35.1 % split
into three; announcing itself 2× slower earns 16.7 %; a Pi announcing itself 2× slower earns 6.4 %
instead of 12.2 %. Small devices win because version 1 removed what starved them, not because of a bonus.

## 4. Verification (Q6)

The validator is the hub: every activation goes miner → validator → next miner. So it records, for
every call, what went in and what came out.

- **What is replayed.** One miner's shard over a whole request, recomputed on the validator's CPU
  from the exact inputs the validator sent it. Hidden-state shards: relative error of every call; the request's median
  and all its calls but a few (2, plus 1 in 32) must be within 8 %, and no call beyond 30 %.
  Last shard (it returns the top-20 next tokens and their logits): 32 consecutive words of the answer, drawn at
  random: its top token within 0.5 logit of the best, every logit within 2.0, the median error within 0.6. What
  followed a draft that was refused is not judged: nothing came out of it. *In code.*
- **What it costs.** The miner computed the text pass by pass; the auditor, which knows all of it, computes it in one go.
  One copy of the model does for every miner: it switches from a range of layers to another in 0.4 ms. An audit of 8 layers
  over 284 tokens takes 240 ms on two CPU cores of a MacBook Air (4.2 audits per second; 27 on its GPU), half of what it
  took pass by pass. *In code.*
- **Calibrated tolerances.** Different chips give slightly different numbers (Metal GPU vs CPU
  reference), and an honest device is very rarely further off on one call. Over 28,500 calls:

  | Shard | Honest miner, worst case | Mildest cheat measured | Threshold |
  |---|---|---|---|
  | Hidden states (median relative error per request) | 2–3 % | 16 % (4-bit weights instead of 8) | 8 % |
  | Hidden states (one call) | 12 %, about 1 call in 8,000 above 8 % | 13 %, on every call | 8 % but for a few calls, 30 % for any |
  | Last shard (median logit error per request) | 0.18 | 1.10 (4-bit weights instead of 8) | 0.6 |
  | Last shard (largest logit error per call) | 0.97 | | 2.0 |
- **Who is drawn, and when.** The auditor takes its work itself, one audit after the other: the paid miner whose last
  audit is the oldest, so that a small device is checked, and paid, as often as a big one. What it replays is **one
  request drawn at random among all those the miner worked on since its last audit**, with a chance proportional to what
  each one pays (reservoir sampling: one recorded request per miner is enough). A miner that cheats on a fraction *f* of
  its work is therefore caught at its next audit with probability *f* at least, whichever part it chose, however rare the
  audits are: it can neither wait for a quiet moment, nor hide in a busy one. It saves a fraction *f* of its computing and
  loses, with probability *f*, all the pay of the period and its place for a while: never worth it. `tests/test_draw.py`
  checks it on the validator's own code. The draws come from the operating system's random source, not from the generator
  of the seeds that miners see. *In code.*
- **Any size of network.** The number of audits is what the auditor can do, whatever the traffic: a larger network waits
  longer between two audits of a device, so for its pay, and nothing else changes. No request is ever refused or slowed
  down by the audits (until December 18 the validator paused its traffic when 8 audits were waiting, then refused users at
  32, which a region of 500 devices would have reached within a minute). In the simulated region of 100 devices
  (`scripts/scale.py`) each one is audited every 14 s, 31 s at most; 500 devices would wait 2 minutes on two CPU cores, 20 s
  on a GPU. On a small network the auditor rests: at most 0.3 audit of a paid miner per completed request, and one every
  10 s at least while pay is waiting. *In code.*
- **Paid only after a check.** A completed request credits its miners' layers × decode tokens to a
  pending balance. A passed audit releases everything earned up to its draw into work, which the
  score counts. A slow auditor delays pay but never pays unverified work, and a miner that cheats on
  every request is never paid at all. A failed attempt (disconnect, timeout, malformed output)
  credits no one. *In code.*
- **Probation, unpaid.** A device that joins, or that failed an audit, earns nothing until it passes 3 audits in a row;
  users only ride lines of proven devices. Newcomers are audited first, the line closest to serving users before the
  others, but never more than every other audit when paid miners wait: a crowd of new identities cannot stop the pay of the
  others. That is the entry price of every new identity. *In code.*
- **Penalty.** A failed audit wipes the score and everything pending, restarts probation, and bans
  the hotkey for 10 min × 2^(failures − 1). The validator replans the lines without it. *In code.*
- **Cheap checks on every call.** Non-finite numbers, negative or fractional token ids, or logits
  out of order fail the hop at once: the producer is blamed and the request moves to another line.
  What the miner says it loaded must equal its assignment (model, quantization, layers, slots),
  else the load counts as failed: its pay is computed from the validator's own record. *In code.*

## 5. Attacks and defenses

Reviewed by a red team of three agents (protocol, economics, systems) on 15 December 2026. "Jan 12"
marks what is designed and scheduled before the final submission.

| Attack | Defense | Status |
|---|---|---|
| Skip its layers, send noise, invent the next token | Replay: hidden states off by 79 % / 1 660 % (threshold 8 %), top token 24 logits below the best | in code, `tests/test_audit.py` |
| Run 4-bit weights instead of 8-bit | Request-median logit error 1.10 or more, vs 0.18 at most for honest miners (threshold 0.6) | in code, `tests/test_audit.py` |
| Lighter quantization inside the tolerance (Q6_K, Q5), truncated context | Measure these cheat cases and set the thresholds from them; per-request median on hidden states; 1 audit in 20 replays the whole line; 1 validation request in 20 near 1 024 tokens | Jan 12 |
| Cheat from the first request, or rotate identities | Unpaid probation, 3 audits in a row; ban doubles at each failure | in code; live: a cheater banned 3 s after its first request |
| Behave well, then cheat, or cheat on a fraction of the work | Drawn after the fact among all the work since the last audit: caught with at least the probability of the fraction; one failure wipes score and pending | in code; `tests/test_draw.py`, `tests/test_subnet.py` |
| Abort before the audit (disconnect, garbage final frame) | Only completed requests are credited; malformed output fails the hop | in code; Jan 12: a disconnect with requests in flight counts as a failure |
| Lie about the shard held, to earn the head's 16 units | Units come from the validator's assignment; a mismatching load fails | in code |
| Switch audits off: flood, dilute, wait for an audit-free moment | All the work since the last audit is in the draw, whenever it was done; pay released only by a later passed audit; picking a line or comparing only with `--demo` | in code |
| Guess the draws from the seeds of the validation questions | They come from the operating system's random source | in code |
| Crowd the auditor with new identities | Newcomers take at most every other audit | in code; `tests/test_draw.py` |
| Steer paid traffic through the public API | Validation keeps every line at its depth whatever users do; a user replaces one validation stream | in code |
| Long prompts to tax a rival line (prefill is unpaid) | 1 024-token context per request, checked before any miner sees it; one user slot per line | in code; Jan 12: per-client rate limit |
| Sybil: one box registers many hotkeys | Linear pay: 2 half-speed hotkeys sharing its memory −63 %, −16 % if both claim all of it; each extra hotkey pays a registration and an unpaid probation | in code, `tests/test_planner.py` |
| Look slower or faster than it is | The validator times every device itself; a device that looks slower gets fewer layers and earns less (Pi faking 2× slower: 6.4 % instead of 12.2 %); in-service times are measured only on hops with nothing queued ahead | in code; Jan 12: plan with the slower of probe and in-service values, keep measurements per hotkey across reconnections |
| Claim more memory than it has | Bigger shard, then it fails to load or serve and earns nothing until measured again | in code |
| Pivotal griefer slows a line of small devices | It loses its own pay; Jan 12: a line below 0.8 × its planned capacity is rebalanced, a member above 1.5 × its planned stage goes to standby | Jan 12 |
| Churn: join and leave to force reshuffles | A join is placed only for a 1.1 × gain; a leave, failure or ban replans at once; gain-only replans at most every 5 min; validation requests on a line being reloaded stop at once. Jan 12: leaves repair only their line | partly in code |
| Lazy output head: exact top token, cheap shortlist for the other 19 | Jan 12: every reference token above the 20th returned logit + 2.0 must be returned; head cost measured per device | Jan 12; residual accepted |
| Cached or duplicated deterministic requests | Validation prompts are random with random seeds; Jan 12: identical user requests credited once per hour | partly in code |
| Two consecutive miners collude | Each shard is replayed alone, on the inputs the validator itself sent | in code |
| Serve an impostor validator | Mutual hotkey authentication; miners serve only validators with a permit | in code |
| Go offline mid-generation | Failover to another line from the tokens already made; the failed attempt credits no one. A device that goes silent without leaving is left after 5 s without a pong | in code; `tests/test_subnet.py`, `tests/test_silent.py` |
| Re-register after a ban | New registration, score 0, unpaid probation | in code |
| Weight copying | Commit-reveal; weights are stable by design, so copying stays possible | accepted limit (§7) |

## 6. Parameters

| Parameter | Value | Why |
|---|---|---|
| `SLOTS` (`--slots`), `MAX_SLOTS` | 8, 16 | requests a line carries at once, at least and at most; one is always free for a user; `--slots 1` runs version 0 |
| `CTX_PER_SEQ` | 1 024 tokens | prompt + answer per request; HTTP 400 above, before any miner sees it |
| `O_MS` | 0.8 ms | fixed device cost per hop in the stage model |
| `VALIDATION_TOKENS` | 64 | long enough to fill a line, short enough to vary prompts |
| `LATE` | 0.05 | share of a pass that validation may make a user wait on a device: at 0.3 a user alone loses 15 % of its speed and the line makes 23 % more, at 0 the user gains 5 % and the line loses 10 % |
| `--audit-rate` | 0.3 | audits of paid miners per completed request, at most: a small network does not keep the auditor busy for nothing |
| `IDLE_AUDIT_S` | 10 s | however few the requests, one paid miner is audited this often: pay keeps flowing at low traffic |
| `BLOCK` | 32 words | part of an answer whose scores are checked, for a last shard: the output head is most of its cost |
| `PROBATION` | 3 audits in a row, unpaid | entry price of a new identity |
| `--ban` | 600 s × 2^(failures − 1) | repeat offenders are excluded for longer and longer |
| Replan gate | 1.1 × capacity when a device joins (`JOIN_GAIN`), 1.25 × for a gain alone, at most every 5 min (`REOPTIMIZE_S`); none for a broken line | moving layers costs a reload; on the demo, the cheater adds 24 % |
| `ALPHA`, `HEAD_UNITS` | 0.3, 16 | one epoch moves a score by 30 % at most; measured cost of the head and the drafts |
| Tolerances | 8 % (30 % for a few calls), 0.5, 2.0, 0.6 | between the honest worst case and the mildest cheat (§4) |

## 7. Limits we know of

1. **One planning validator.** Until miners serve several validators at once (designed: one shard,
   seq slots per validator; stretch goal before Jan 12), the top-stake validator is the only one
   that measures the miners, so Yuma consensus has nothing to clip against. Its planner, fill rule
   and draw rule are published. A network too large for one relay (limit 4) is cut into regions, and
   consensus would clip the weight of a miner that a single validator measured: either one validator runs
   a relay per region and adds up their scores, or validators exchange the records of their audits and
   replay a sample of each other's. Designed, not built.
2. **Weight copying.** Weights follow compute and are stable, so a copy is nearly lossless.
   Commit-reveal and multi-homed miners reduce it; validators also earn as paid API gateways.
3. **The pay waits for the audit.** The larger the region, the longer: about 2 minutes for 500 devices on two CPU cores.
   Weights are set every 20 minutes at most, so this hardly shows. Auditor miners are on the roadmap.
4. **The validator relays every activation.** One process on one core of a MacBook Air relays the hops of
   about 575 devices at full load (measured: 18,400 hops per second, a device makes 32), so a region is 500
   devices at most, and a million devices need 2,000 such processes. Each token written costs about 11 KB of
   traffic at the relay: nothing on a server with a flat rate, a lot at the price of cloud egress. Forwarding
   between miners with signed receipts would halve it: on the roadmap.
5. **Big operators earn their verified compute share** (40 % on the demo). This is deliberate: any
   rule that gives them less is beaten by splitting.
6. **256 UIDs per subnet.** Until pools exist (one hotkey, several devices, a ledger per device),
   pruning removes the lowest-earning, so the smallest, devices first.
7. **A user alone lowers the pay of a line by up to 17 %** (§3): the devices wait for the passes of the user, and
   validation cannot fill every gap. Letting validation make users wait longer would give it back, at their expense.
8. **The demo numbers in §3 are a model** of `docker/compose.yml`, where devices sleep instead of
   computing; [MEASURES.md](MEASURES.md) publishes what is measured live.
