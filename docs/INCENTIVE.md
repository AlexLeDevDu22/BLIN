# BLIN incentive mechanism

**BLIN pays for verified useful work, and each device earns its own speed.** It does not pay for
what a miner says about itself, how small or large its hardware is, or how long it has been around.
A machine that holds a tenth of a giant model earns what it computes, no more and no less. All of it is implemented, in
`blin/validator.py`, `blin/router.py`, `blin/audit.py` and `blin/planner.py`, and each attack we know of has an
automatic test (§5).

## In one page

**What is bought.** The words of a model too large for any one machine of its line. The machines of a line hold it together, and each is
paid for what it computes: the layers it holds × the words kept in the answers (§1). Faster machines get more layers, so they earn more.

**How it is checked.** A machine tells a digest of what crosses its layers while it answers. The validator then draws one of its requests and one of
its layers, and computes that layer again. Nobody knew which one it would be, and nothing is paid before (§4).

**Why honest work pays best.** One day of each strategy, played on the validator's own code (`scripts/strategies.py`), next to an honest machine
of the same speed:

| What a machine does | It waits for the end of its bans | It comes back at once with a new key |
|---|---:|---:|
| **Honest** | **100 %** | **100 %** |
| Lighter weights than asked, 6 bits or 4 | 0 % | 0 % |
| The same, with the right ones kept to show its work | 0 % | 0 % |
| Leaves out one layer in ten | 0 % | 3 % |
| Makes up one answer in ten | 0 % | 3 % |
| Makes up one answer in a hundred | 4 % | 31 % |
| Knows our questions, and uses 6-bit weights for users only | 57 % | 56 % |

Only the clock and the verdicts are simulated, with the chances that we measured on real weights ([MEASURES.md](MEASURES.md), section 6). What we do not
know counts for the cheater: all the time it saves becomes paid work, a new key is free and gets its layers at once. A machine is audited
every 14 s here, as in a region of 100, and users ask half of the questions. With an audit every 2 minutes, no strategy earns more than 74 %. The last line
goes a little faster and loses all that users bring: when they ask a tenth of the questions, it earns 92 %.

**Lying about itself does not pay either.** On the demo network, a machine that says it is twice as slow loses about half of its pay, one split into two keys
loses 21 to 58 % (§3), and one that claims memory it does not have earns nothing.

**Copying the weights of another validator does not pay either.** On most subnets a copier earns as much as a validator that works. Here it earns 37 % of it at best (§4, simulated with the chain's own rules).

We know of 47 attacks, and each has a defence with an automatic test (§5). What these defences do not stop is in §7.

**Versions.** This is version 4, `SPEC_VERSION` 5. Version 0 paid the same price but served one request per line, so a line's fast
devices did nearly all the work and every device waited most of the time: on the six-device demo, the
two smallest had no work at all and the fastest was busy 40 % of the time. Version 1 changed who gets to
work and when work counts as verified, not the price. Version 2 closes what our red team had found: weights lighter than
the ones assigned, answers known by heart, devices that slow down or leave again and again, users who flood the network.
Version 3 pays the reading of a question whose answer is a choice, where nothing is written, lets miners use the model
they serve, and no longer pays what an audit left in doubt. Version 4 does not change the pay of anybody: it draws the hour when it comes, so that weights cannot be copied.

## 1. Price

```
units(miner) = layers it holds  (+ head_units if it holds the output head)
work         = Σ units over the tokens of the answers it worked on, released by a passed audit (§4)
score       ← 0.3 · work / epoch_seconds + 0.7 · score        (0 while banned)
weights      ∝ score                                          (where the chain shows them at once: the demo)
weights      ∝ work of the last turn × payday of this epoch   (where it hides them for an hour: the testnet. §4, "Why copying does not pay")
```

The last device projects hidden states onto the 248k-word vocabulary, checks the drafts of the pass and
proposes the next ones (speculation, [PERFORMANCE.md](PERFORMANCE.md)). For a pass of three tokens and
three drafts this costs as much as 15.5 layers of Qwen3.5-0.8B on a graphics chip and 15.9 on a small processor
(`blin/timing.py`, measured), so `head_units` is 16 there. **Each model has its own**, computed from what its head and its
layers read (`blin/engines.py`, `head_units`): the layers of a giant are so heavy that its head costs about one of them, and
the layer that drafts two or three more. `head_units` is 1 for Kimi K3.1 Pro, which has no such layer in our engine, and 3 for
DeepSeek V4 Pro and GLM 5.3. Paying 16 would give the last machine of their lines the pay of 17 layers for the work of a few.
Only tokens kept in the answer are paid: refused drafts are the line's own cost, so nobody gains by proposing bad ones. User
tokens and validation tokens pay the same. Prompt processing is not paid: its cost depends on prompt length, which the
requester controls. The first word of an answer comes with the prompt, and is not paid either.

**A decision is paid for its reading.** Some questions have a choice for an answer: which team, how urgent, yes or no
(`POST /v1/systemone`). The line reads the text once, the last machine says how likely each choice is, and nothing is
written. So ten tokens read are paid as one token written (`READ_PAID`). To read ten costs a graphics card 1.2 to 1.7 times
what it costs to write one that is kept (`blin/calibration`): the price stays just under the cost, and nobody gains by
asking such questions to itself.

**A miner may use the model it serves.** For every token whose computing an audit has cleared, whole model counted, it may ask
for half a token (`blin --key` gives it a key for any program that speaks OpenAI's API). Its questions take the place of the
validator's own tests: paid and audited like them, never in the place of a user, stopped when one arrives, and on a line
the miner is not part of when there is one. So the right moves nobody's pay and costs nothing that would have been sold. It
is not a token: it cannot be given or sold, what is not used fades over a week, and a failed audit erases it.

**The same machine earns about the same, whatever model it is given.** A network can run several models, each on its own relay
([ARCHITECTURE.md](ARCHITECTURE.md) §10), and the validator decides which machine works for which. A layer of Kimi K3.1 Pro is much more
work than a layer of a small model, so work is counted between models in what a machine has to read from its memory for one word on a full
line (`blin/relays.py`, `price`). In the simulation of 10,000 machines (`docs/perf/world.json`), a machine earns the same, within 2 %, on DeepSeek V4 Pro, V4.1 Flash and GLM 5.3, and
26 % less on Kimi, whose long lines wait more for the network.

**Never more than the devices proved they can compute.** The validator times each device itself before it gives it work,
and audits the answers of that test. From it comes the number of passes per second that a line can make at best, and
nobody on the line is paid for more. So an answer known by heart, which costs nothing to send, earns nothing more than
honest work would. Honest devices lose nothing to it: on the demo network, and in a simulated region of 100 devices where one
leaves and another joins every 5 seconds, each device was paid for all of its passes, and the median one used 67 % and 48 %
of what its limit allows (`scripts/scale.py region`).

Every epoch (30 s, or longer when the chain's weight rate limit requires it), scores become weights
on chain through `bt.SetWeights`, which handles commit-reveal (on on the testnet, off on the local chain of the demo). They carry
`version_key = SPEC_VERSION`, so the subnet can reject validators that run outdated scoring. When nobody has earned
anything, the whole weight goes to the owner of the subnet, whose share the chain burns: without this, the last weights
written would go on paying devices that left.

## 2. A line carries several requests at once

A line is one copy of the model spread over a few machines ([ARCHITECTURE.md](ARCHITECTURE.md)). If it served one request at a
time, every machine would wait while another one computes, and every round trip would be added to every token.

So every shard holds **up to 128 sequence slots** (llama.cpp `n_seq_max`, 1,024 tokens each): as many as fit in the memory that
the machines of the line have left once they hold their layers, as long as a pass on a full line takes at most twice what it
takes on an empty one. A line has at least as many as make 90 % of what 8 requests would: four are enough for two large
workstations that share DeepSeek V4 Pro, and each user then gets words almost twice as fast as with eight. A request takes one
slot on every machine of its line, which then works like an assembly line: while one machine computes a pass of request A, the
next one computes a pass of request B (a pass: one token and the drafts of the next ones). Passes that wait for the same
machine are computed together.

**A full line of giants does not draft.** In a mixture of experts each word wakes its own experts: three words computed
together cost 2.4 times one, and bring 2.1. So the planner counts one word per pass on such a line, and the router stops the
drafts when they take more time from the others than they give. A user who has the line almost for itself keeps them.

What a line makes follows from what the validator measures of each machine: the time of a layer, how many times longer it is
for a request alone, its round trip, the speed of its upload (of two answers that leave one behind the other, the second
arrives when the connection has carried it). For a machine with k layers:

```
work      w    = (k + head) · u                          u: time of a layer, for one request of a full batch
batch     B(b) = 0.8 ms + w · (lone + (b − 1)(3 − lone)/2)    b requests computed together
question  r    = its share of the reading of the question, for each pass
link      l    = the numbers it sends on, on its own connection
alone     L    = Σ (w · lone + l + rtt)                  a pass of a request that has the line for itself
stage     c    = max (w + 0.8 ms, l)                     the slowest machine sets the pace of a full line
```

When the line makes X passes per second, a machine finds b = X · B(b) requests to compute together each time it comes back to
its queue. A request stays there for that batch, a quarter of the one under way, and r. The times of all the machines, added
up and multiplied by X, give the number of requests on the line (Little's law): the planner solves this for X. On 36 lines of
1 to 20 devices with 1 to 128 requests, run by the real router and the real miner's loop on a virtual clock
(`scripts/capacity.py`), the formula says 1.12 times what the line makes, within 22 %: from 1.24 times with one request to 0.88
with 128. A factor common to all the lines changes nothing to a choice between them.

Slots are exact: a shard that serves 6 interleaved sequences returns bit-identical logits and hidden states to a shard that
serves one, on CPU and on Metal, and resetting one slot leaves the others untouched (`tests/test_pipeline.py`: difference 0.0000).

## 3. Balanced lines

**Inside a line, every machine takes the same time.** Each gets as many layers as it computes in c milliseconds, among those
that fit in its memory, and the planner searches the smallest c for which the line holds the whole model. A cut falls only
where the model can be cut: our engine finds these places, and what crosses each of them, from the header of the file. Layers
are counted one by one, because those of a large model differ (2 to 17 GB in the same one). The end of the model, with the
output head and the drafts, goes to one of the fastest machines, the token table to one with room to spare.

So a slow machine never caps a fast line, and a fast one never leaves a slow one a scrap of one layer. In a balanced, full
line every stage takes about c, and a machine earns about its own measured speed, whoever its line-mates are.

**Who shares a line with whom** hardly changes what the network makes in all, since each machine works at its own pace anyway,
but changes a lot what a user gets: fast machines together make an express line. The best plan has the highest *capacity ×
√(speed users see) × share of the machines that have work*. Users take the fastest lines first, so a line counts by how often
the load reaches it, and the reading of their question counts as well. A machine waits only if it would cost the network more
than its share: without work it would earn nothing and leave.

Finding the best groups is a hard problem (bin covering). The search starts from machines sorted by speed, each line closed as
soon as it holds the model, then changes one or two lines at a time, at random, and keeps what makes the plan better: swap two
machines, move one, deal the machines of two lines again. On the demo network the result equals the best of all 203 ways to
group the devices, and stays the best when any one of them leaves (`tests/test_planner.py`).

**A large network is planned a few lines at a time**, among machines of about the same speed: the first plan of 100 large
machines for a model of 1.56 TB takes 4 seconds on a laptop, the next ones 1 at most. When one leaves, a machine without work takes
exactly the layers it held, and nobody else moves; a machine without work joins the line it helps the most; and one group of
lines, each in its turn, is drawn again when that brings 10 %. When 30 devices out of 100 leave and 30 others join, 5 of those that stay load other layers.

**Traffic keeps every line full.** Every 0.2 s, a line with fewer than d = min(S − 1, ⌈L / c⌉) requests in
flight gets one more validation request (64 tokens, random prompt and seed). A user request takes a
slot on the proven line that should end its answer first: the time to read its prompt, then its passes
with the users already on that line. Validation never takes the last slot of a line, and gives its others when users
need them: one of its requests ends at once, its devices owed what they made. When all the slots hold users, the next
place goes to the one who has waited the longest; a question asked meanwhile cannot take it. Every line
therefore works all the time whoever sends the traffic, and the validator has no traffic to steer.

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
most, by asking all the time. A machine may guess which passes are validation, since the public page shows our questions as they
run: it gains nothing by it (§4).

**Pay follows the computing that a device brings.** The six very different devices of the demo network (`docker/compose.yml`),
as the planner shares the work out (`tests/test_planner.py` prints it):

| Device | Share of the pay | Share of the computing power |
|---|---:|---:|
| workstation | 39.3 % | 34.8 % |
| gpu-server | 24.6 % | 26.1 % |
| mini-pc | 17.3 % | 17.4 % |
| cpu-server | 8.6 % | 10.3 % |
| old-pc | 8.6 % | 8.7 % |
| old-server | 1.6 % | 2.6 % |

The slowest devices earn a little less than their share, because fixed costs weigh more on them. No device is left out.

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

With linear pay and the same planner (`tests/test_planner.py`, demo network): the workstation split
into two half-speed hotkeys sharing its memory earns 16.5 % instead of 39.3 %; 30.9 % if each of them
claims all of its memory (weights are memory-mapped, so both can hold the same copy), and 31.9 % split
into three; announcing itself 2× slower earns 19.8 %; the CPU server announcing itself 2× slower earns 4.9 %
instead of 8.6 %.

## 4. Verification (Q6)

The validator knows, for every call, what went into a shard and what came out. Between machines that cannot reach each other,
the numbers go through it. Between two machines with a direct link ([ARCHITECTURE.md](ARCHITECTURE.md), section 4), both ends
declare a digest of them, and show the numbers themselves when the request is drawn: two digests that disagree close the link, and a
machine whose numbers do not match its digest, or that does not show them, loses the pay that was waiting and is on probation again.

- **One layer, drawn after the work.** A machine with 30 layers of DeepSeek V4 Pro holds 425 GB: the validator could not compute all
  of them again for each audit. So while it serves, a machine keeps what it had between its layers: 32 sums of groups of the numbers
  for every token, and the numbers themselves for the first 32 tokens of a text, then one in 8. It tells one digest of all this with
  each answer. When one of its requests is drawn, the validator picks one of its layers at random, each with as many chances as it
  is paid, and only then asks what went into this layer and what came out. The digest was told before anybody knew which layer it
  would be, so nothing can be arranged afterwards. Whoever skips a share of its layers is caught with that probability at least,
  for the price of one layer: 14 GB to read instead of 425.
- **What is compared.** The validator needs what went into the layer for every token. For those whose numbers the machine kept, it takes
  them as they were told. For the others, the machine computes the text again up to this layer, from what it had received, between two
  passes of its other requests, and the result must match the sums it told when it served. The validator then computes the layer
  on its CPU: the numbers told after it are judged one by one, the sums of all the tokens as well. For the last layer it judges the
  answer itself (the 20 likeliest next tokens and their scores): 32 consecutive words drawn at random, and up to 32 of those whose input it
  knows exactly. What followed a draft that was refused is not judged: nothing came out of it.
- **What it costs.** The machine computed the text pass by pass; the auditor, which knows all of it, computes it in one go. One copy of
  the model does for every machine: it switches from a layer to another in 0.4 ms. An audit of 8 layers of Qwen3.5-0.8B over 284
  tokens took 240 ms on two CPU cores of a MacBook Air; one of a single layer takes an eighth of it. For the machine, keeping what
  it had between 15 layers adds about 1 ms to a pass of 8 requests (measured on the small model, not yet on a giant). The memory
  that this takes, 8 MB for each request and layer of DeepSeek V4 Pro, where a layer weighs 14 GB, is counted by the planner.
- **A client that cannot do it** (older ones, the phone app) is checked on all its layers at once.
- **Large errors are a failure.** Different chips give slightly different numbers (Metal GPU vs CPU
  reference), and an honest device is very rarely further off on one call. Over 28,500 calls:

  | What is judged | Honest miner, worst case | Threshold |
  |---|---|---|
  | Hidden states (median relative error per request) | 2–3 % | 8 % |
  | Hidden states (one call) | 12 %, about 1 call in 8,000 above 8 % | 8 % but for a few calls, 30 % for any |
  | Last shard (median logit error per request) | 0.18 | 0.6 |
  | Last shard (largest logit error per call) | 0.97 | 2.0 |

  Skipped layers (79 % off), noise (1,700 %), invented words (21 logits) and 4-bit weights on several layers are far beyond.
- **Small errors have a signature.** Weights a little lighter than the ones assigned save memory and time, and their errors
  are as small as those of an honest GPU: 6-bit ones are off by 1.5 to 6 %, one 4-bit layer by 4 %. No limit on the size of
  the error tells them apart. Its shape does: **wrong weights push every token the same way, a chip rounds each token its
  own way.** So the auditor measures the error that all the tokens of a text have in common (tokens that look alike are
  left out: a chip rounds them alike). For a last shard, which returns scores, it measures how much they are scattered around the right
  ones. On 60 questions of the validator, for 15 cuts of the model (`scripts/calibrate_audit.py`), one layer drawn each time:

  | In 99 audits of 100 | Limit | Honest devices, at most | 6 bits, at least | 5 bits, at least | 4 bits, at least |
  |---|---:|---:|---:|---:|---:|
  | Error in common, on the numbers told | 0.25 % | 0.09 % | 0.33 % | 0.67 % | 1.6 % |
  | Scatter of the scores, last layer | 0.038 | 0.031 | 0.045 | 0.072 | 0.170 |
  | **Audits passed** | | **all 1,800** | **3.0 %** | **0.9 %** | **0.1 %** |
  | The same, with the right weights kept to show its work | | | **0.4 %** | **0.1 %** | **0.1 %** |

  The sums told of every token have their own limit, 0.4 % (honest devices: 0.09 % at most). They are there for a machine that
  would compute well only the tokens whose numbers it shows (§7.8). Two passes in a row with 6-bit weights: one time in a thousand.
- **A small error is a doubt, two in a row are a failure.** A doubt is never paid: the device loses what it earned since its last
  audit, whoever asked the question. Until 25 December its pay only waited for the next audit, so a device that knew our questions
  could use lighter weights for users alone, and earn 13 % more than an honest one. The second time in a row, it is a failure like the
  others, but only on a question of the validator: nobody can write a text that gets honest devices banned. Nor one that costs them their pay, as far
  as we know: ordinary texts, words at random, one word 400 times, line breaks, emojis, base64... 2,040 audits of an honest
  GPU and of an honest processor on 34 such texts, and not one doubt (`scripts/calibrate_audit.py --odd`).
- **Who is drawn, and when.** The auditor takes its work itself, one audit after the other: the paid miner whose last
  audit is the oldest, so that a small device is checked, and paid, as often as a big one. What it replays is **one
  request drawn at random among all those the miner worked on since its last audit**, with a chance proportional to what
  each one pays (reservoir sampling: one recorded request per miner is enough). A miner that cheats on a fraction *f* of
  its work is therefore caught at its next audit with probability *f* at least, whichever part it chose, however rare the
  audits are: it can neither wait for a quiet moment, nor hide in a busy one. It saves a fraction *f* of its computing and
  loses, with probability *f*, all the pay of the period and its place for a while: never worth it. `tests/test_draw.py`
  checks it on the validator's own code. The draws come from the operating system's random source, not from the generator
  of the seeds that miners see.
- **Any size of network.** The number of audits is what the auditor can do, whatever the traffic: a larger network waits
  longer between two audits of a device, so for its pay, and nothing else changes. No request is ever refused or slowed
  down by the audits (until December 18 the validator paused its traffic when 8 audits were waiting, then refused users at
  32, which a region of 500 devices would have reached within a minute). In the simulated region of 100 devices
  (`scripts/scale.py`) each one is audited every 14 s, 31 s at most; 500 devices would wait 2 minutes on two CPU cores, 20 s
  on a GPU. On a small network the auditor rests: at most 0.3 audit of a paid miner per completed request, and one every
  10 s at least while pay is waiting.
- **Paid only after a check.** A completed request credits its miners' layers × decode tokens to a
  pending balance. A passed audit releases everything earned up to its draw into work, which the
  score counts. A slow auditor delays pay but never pays unverified work, and a miner that cheats on
  every request is never paid at all. When a device breaks an answer (disconnect, timeout, malformed output), the
  others of its line are owed what they had made, and it gets nothing. The same when the user leaves before the end: the answer stops
  at once, and its devices are owed what they made.
- **Probation, unpaid.** A device that joins, or that failed an audit, earns nothing until it passes 3 audits in a row;
  users only ride lines of proven devices. Newcomers are audited first, the line closest to serving users before the
  others, but never more than every other audit when paid miners wait: a crowd of new identities cannot stop the pay of the
  others. That is the entry price of every new identity. The answers of the speed test are audited too.
- **Penalty.** A failed audit wipes the score and everything pending, restarts probation, and bans
  the hotkey for 10 min × 2^(failures − 1). The validator replans the lines without it, and remembers it after a restart.
- **A device that lets its line down** (it leaves with work to do, breaks an answer, or cannot load the layers it said it had
  the memory for) starts its probation again. From the third time in an hour it also waits before it gets layers again: 1 min, then
  2, 4... up to an hour. One that comes back soon takes its place in the line again, but not its record: whoever is asked
  for a layer that it skipped would only have to hang up. When all the devices vanish within seconds, it is the validator's own
  network that went, and nobody is blamed.
- **Speed is measured, not believed.** The validator times each device itself before it gives it layers, then in service:
  in a queue, the time between two answers of a device is what a pass costs it, whatever it reports. A device that
  slows down makes its line lose a fifth of the speed its plan promised: after 10 s the line is cut again, with fewer layers for it.
  Its speed in service is remembered for an hour, so that leaving and coming back does not make it look faster.
- **Cheap checks on every call.** Non-finite numbers, negative or fractional token ids, or logits
  out of order fail the hop at once: the producer is blamed and the request moves to another line.
  What the miner says it loaded must equal its assignment (model, quantization, layers, slots),
  else the load counts as failed: its pay is computed from the validator's own record.
- **Users have limits too.** One client asks 8 questions at once at most, and spends 12,000 tokens, then 50 per second, read and
  written. Past that, HTTP 429 says when to come back. A text longer than a request can hold is refused before
  it is read. A visitor cannot pick the devices that answer.

### Who checks the validator

A second validator does (`blin/second.py`). It has its own key, its own computer and its own copy of the model, and does not have to believe the first one:

1. The first validator publishes the list of its audits: which machine, which layers, its verdict, and what this audit paid.
2. The second one **draws** which of them to look at, those of the machine it has looked at the longest ago first. The first cannot know which, and the list came before.
3. It gets the record (what went into the layers and what the machine answered, 0.45 MB for 37 passes of the small model) and **computes it again itself**. When what
   comes out goes to another layer (6 audits of 8 in our test), it has to tell what it finds *before* it is shown what the machine answered.
4. It writes **its own weights**. A machine counts only if the second validator has found some of its work right since its last weights; one whose work is wrong gets nothing from it, whatever the first one says.

So a validator that favours a friend, or bans somebody for nothing, no longer writes the same weights as the other, and everybody sees it on chain. Yuma consensus then has
two opinions to compare, and cuts what the majority of the stake does not confirm. The records are shown to the validators of the subnet only, since they hold a part of what people ask.

**There can be as many as Bittensor allows, 64.** They need nothing from each other: each draws its own audits, on one processor core. A record weighs about 0.4 MB, so 63 of them that look at
one audit every 30 seconds take less than 1 MB per second from the first validator. `tests/test_validators.py` plays 2 to 64 of them on this code and on the rule of Yuma consensus, with a first
validator that pays a friend ten times for made-up work and refuses to pay an honest machine. Each of the others sees both. As long as the liar holds most of the stake, it gets its way (at 60 %, its friend
takes 27.5 % of the pay of 20 machines, and the victim nothing); below half, the friend gets nothing and the victim more than half of its fair share.

### Why copying does not pay

A validator can skip all this work and write on chain the weights of another one. Bittensor hides the weights for a while (commit-reveal), so a copier is late. That is enough when the ranking
of the miners changes. It [is not when it is stable](https://docs.learnbittensor.org/concepts/weight-copying-in-bittensor), and ours is on purpose: a machine is paid for what it computes, which hardly
changes from one hour to the next. A copy one hour late earned 102 % of what an honest validator earns: more, since it makes no error of its own.

So we do not touch what a machine earns, and draw **when** the chain pays it (`blin/paydays.py`):

1. **A turn** is 8 epochs of the chain, 9.6 hours. It pays the work of the turn before, exactly.
2. **The wheel.** At each turn the machines are laid around a wheel in an order drawn at random, each on an arc as long as its work. Each epoch pays one eighth of the wheel, and almost nothing to the others.
3. **The weights of an hour ago are now those of other machines.** Whoever writes them is far from what the others write, and the chain takes its dividends away.
4. **The payday of the hour is earned by working.** The first validator tells it only to validators that have computed 20 audits again in the last hour, or half of them if there were fewer, *each time before seeing the answer of the
   machine*. Zeros, noise, the result of another audit, or what entered the layer are all refused: a result must be 4 times closer to the right one than what entered the layer. An honest one is 43 times closer at least, on another chip.

What a validator earns with the same stake, next to an honest one. `scripts/copiers.py` plays the chain's rules (hidden weights, consensus, bonds of Yuma 3, liquid alpha) with the settings of our subnet and 100 miners:

| The validator | Before | With paydays | And if the chain hid weights for 3 epochs |
|---|---:|---:|---:|
| Checks the work | 100 % | **100 %** | 100 % |
| Copies the last weights shown on chain | 102 % | **5 %** | 8 % |
| Writes the average of all the past ones | 102 % | **16 %** | 16 % |
| Knows the exact score of each miner and every past payday, and deduces who is left | 102 % | **37 %** | 22 % |
| Bets on some of those left | 30 % | **22 %** | 19 % |

**The machines lose nothing but time.** Over a turn each one receives exactly its share, and a unit of work is worth the same at every epoch: the simulation finds 0.7 % of difference, which comes from the errors of the validators. Working only at
the start of a turn, or leaving once paid, brings no more than the work done. A machine waits 9.6 hours for its pay on average, and a cheater loses what it is still owed: up to 19 hours of work.
It gets 5 % of its pay at every epoch whatever the wheel says, because the chain drops the miner that earned the least at the last one.

**The first validator cannot use it to favour a friend.** The others keep count: over a turn, they give each machine its due and never more, whatever the first one tells them (`Due`), and pay a machine that it leaves out.

**If the first validator stops**, its machines look on chain again and go to the next validator, by stake, that has published an address and proves its name (`blin/miner.py`). The iPhone app only knows the
subnet owner's validator for now.

**What it does not check yet:** how many words a machine made between two audits. It takes that count from the first validator, and checks that the work is right.

## 5. Attacks and defenses

Reviewed by a red team of three agents (protocol, economics, systems) on 15 December 2026, then line by line against the
code on 22 December. `tests/test_attacks.py` checks that every line of this table names a test that exists; the names in
brackets are its own tests.

| Attack | Defense | Test |
|---|---|---|
| Skip its layers, send noise, invent the next word | Replay: hidden states off by 79 % / 1,700 % (threshold 8 %), top word 13 logits below the best | `tests/test_audit.py` |
| Run 4-bit weights instead of 8-bit | Hidden states off by up to 27 %, logits by 1.1 and more in the median word; a single layer shows in the shape of its errors | `tests/test_audit.py` |
| Run weights only a little lighter (6-bit, 5-bit) | The error that all the tokens share: a doubt, and a failure the second time in a row (§4) | `tests/test_audit.py`, `tests/test_attacks.py` (`frame`) |
| Forget the start of a long text, to save memory | Hidden states off by more than 8 % | `tests/test_audit.py` |
| Compute the scores of the most common words only | A word left out may not beat the last one returned by more than 2 logits: one audit catches every shortlist of 65,000 words, and 73 % of those of 131,000 (of 248,000) | `tests/test_audit.py` |
| Run lighter weights to answer, and keep the right ones to show its work | What a machine had is told while it serves: what it computes again does not match it | `tests/test_one_layer.py`, `scripts/calibrate_audit.py` |
| Arrange what it shows, so that it matches the sums it told | The numbers themselves were told for one token in 8: what went into a layer and what came out can no longer be moved | `tests/test_links.py`, `tests/test_one_layer.py` |
| Take away the shift that lighter weights are known to give | It depends on the text: once a fixed shift was removed, 91 audits of 6-bit weights out of 91 were still in doubt. A heavier correction, learned on 80,000 words, passes one audit in three ([MEASURES.md](MEASURES.md), section 6): not enough, since two doubts in a row are a failure | `tests/test_audit.py` |
| Refuse to show its work, or say that it lost it | Never paid for anything unchecked, and on probation again | `tests/test_one_layer.py` |
| Two neighbours help each other: one computes nothing, the other has the right numbers from elsewhere | Each shard is replayed alone, on the inputs the validator itself sent: both are caught | `tests/test_audit.py` |
| Cheat from the first request, or rotate identities | Unpaid probation, 3 audits in a row; the ban doubles at each failure, and stays after a restart of the validator | `tests/test_attacks.py` (`rotate`, `come_back`) |
| Behave well, then cheat, or cheat on a fraction of the work | Drawn after the fact among all the work since the last audit: caught with at least the probability of the fraction; one failure wipes score and pending | `tests/test_draw.py`, `tests/test_subnet.py` |
| Leave, or break the answer, before the audit | It gets nothing for that answer, the others of its line are paid; it starts its probation again, and waits from the third time in an hour | `tests/test_attacks.py` (`abort`) |
| Lie about the shard held, to earn the head's 16 units | Units come from the validator's assignment; a mismatching load fails | `tests/test_attacks.py` (`lie_about_the_shard`) |
| Switch audits off: flood, dilute, wait for an audit-free moment | All the work since the last audit is in the draw, whenever it was done; pay is released only by a later passed audit | `tests/test_draw.py` |
| Guess the draws from the seeds of the validation questions | They come from the operating system's random source | `tests/test_attacks.py` (`guess_the_draws`) |
| Crowd the auditor with new identities | Newcomers take at most every other audit | `tests/test_draw.py` |
| Steer paid traffic through the public API | Validation keeps every line at its depth whatever users do; a visitor cannot pick a line | `tests/test_attacks.py` (`steer`), `tests/test_api.py` |
| Flood the network, or tax a rival line with long prompts (reading is unpaid) | 1,024 tokens per request, and a longer text is refused before it is read; limits for each client (§4) | `tests/test_api.py` |
| Ask oneself for decisions, whose reading is paid | Ten tokens read pay one, less than they cost; the limits of each client; the pay of a line never passes what it proved it can compute | `tests/test_api.py` |
| Use the right of the miners to earn more, or to pass before users | The questions of a miner only replace the validator's tests; they start on proven lines when tests may run, and stop when a user needs the place. The right counts work, so splitting a machine gives nothing more | `tests/test_api.py` |
| Make up a key, use an old one, go on asking after leaving | Sealed by the validator for one hotkey that signed for it, valid for an hour, refused as soon as that machine is not at work | `tests/test_api.py` |
| Read on the public page what other people ask | Only the operator's own computer gets the text of a question and of its answer; everyone else sees that there is one | `tests/test_api.py` |
| Ask, and leave before the answer | It stops at once; the devices are owed what they made | `tests/test_api.py` |
| Answers known by heart: identical questions, or our validation questions, whose list is public | A line is never paid for more passes than its devices proved they can compute | `tests/test_attacks.py` (`known_answers`) |
| Sybil: one box registers many hotkeys | Linear pay: 2 half-speed hotkeys sharing its memory −58 %, −21 % if both claim all of it; each extra hotkey pays a registration and an unpaid probation | `tests/test_planner.py` |
| Look slower than it is | It gets fewer layers and earns less (a CPU server faking 2× slower: 4.9 % instead of 8.6 %) | `tests/test_planner.py` |
| Look faster than it is: slow down once in place, report small times, come back to be measured again | The validator's own clock; the speed in service counts, and is remembered for an hour | `tests/test_attacks.py` (`look_fast`), `tests/test_assign.py` |
| Claim more memory than it has | It fails to load, earns nothing, and waits longer each time | `tests/test_attacks.py` (`lie_about_memory`) |
| Slow down a line of small devices, to harm them | A line below 0.8 × the speed its plan promised, for 10 s, is cut again | `tests/test_attacks.py` (`slow_a_line`) |
| Churn: join and leave to have the others move their layers | When a device leaves, only its line is made again, unless more is worth a lot; nobody moves for a newcomer that no line wants; leaving counts even while it loads its layers. A line waits for a machine that vanished no longer than its layers take to load, and the third time in an hour it does not wait | `tests/test_attacks.py` (`churn`, `abort`), `tests/test_assign.py` |
| Get an honest device banned, with texts that suit no chip | Two small errors in a row are a failure on our own questions only; tokens that look alike are left out of the measure | `tests/test_attacks.py` (`frame`), `tests/test_audit.py` |
| Tell our questions from those of users, and use lighter weights for users only | A doubt is never paid, whoever asked: it loses the share of its pay that users bring | `tests/test_attacks.py` (`tell_ours_apart`), `scripts/strategies.py` |
| Serve an impostor validator | Both sides prove their hotkey; a device obeys nobody before that, and serves only a validator with a permit. The phone app checks the https address that its validator wrote on chain | `tests/test_attacks.py` (`impostor`) |
| Go offline mid-generation | Failover to another line from the tokens already made. A device that goes silent without leaving is left after 5 s without a pong | `tests/test_subnet.py`, `tests/test_silent.py` |
| Hide what went straight from one device to the next, or show something else when an audit asks | Both ends of a direct link tell the digest of the states for each pass. States that are not shown, or that do not match, are never paid, nor anything unchecked before them, and the device goes back on probation | `tests/test_attacks.py` (`hide_the_states`), `tests/test_links.py` |
| Harm a neighbour over a direct link: say that it sent something else, or something that cannot be read | When two neighbours disagree, nobody is blamed and their states go through the validator again, which sees for itself. It looks at states said to be unreadable before it blames anyone | `tests/test_links.py` |
| Listen to a direct link, or speak in the place of a neighbour | Encrypted and authenticated with a secret that the validator gives to both ends; a device only calls the address the validator sees | `tests/test_links.py` |
| Be caught on one model, or with one machine, then go on with another | The relays share their bans within 10 seconds: a key banned by one is out everywhere, with all its machines and graphics cards, and the pay it had not received is lost. To cheat on one card out of 8 is to risk the pay of the 8 | `tests/test_relays.py`, `tests/test_cards.py` |
| Pretend to be a relay to write oneself work, or send an old report again | A report is signed by the validator's own key; each one has a number, and counts once | `tests/test_relays.py` |
| Stay on the model that pays best | Work is counted in what a machine reads for it (§1), and the validator chooses. To claim less memory in order to be sent elsewhere means fewer layers, so less pay | `tests/test_relays.py` |
| Earn a lot, then stop, and live on the last weights | Scores fade; when nobody earns, the weight goes to the owner of the subnet, which burns it | `tests/test_attacks.py` (`old_weights`) |
| A validator favours a miner, or bans one for nothing | A second validator draws its audits, computes them again, and writes its own weights: work that it finds wrong is worth nothing to it, and a verdict that it does not confirm shows on chain (§4) | `tests/test_second.py`, `tests/test_api.py` |
| Copy the weights of another validator instead of checking the work | Each machine is paid at an epoch drawn at random in its turn: the best copy earns 37 % of an honest validator (§4) | `tests/test_copiers.py`, `scripts/copiers.py` |
| Say that it checks, to be told the paydays, and compute nothing | It tells its result before it sees the machine's; whatever can be made without computing is refused, and an audit counts once | `tests/test_second.py`, `tests/test_api.py` |
| A first validator that uses the paydays to favour a miner, or to starve one | The other validators give each machine exactly its due over a turn, whatever it tells them | `tests/test_copiers.py` |
| Stop working once paid, until the next turn | A turn pays the work of the one before: what is not done is not paid | `tests/test_copiers.py` |

Four defenses we had planned turned out useless, and are not in the code:
an audit in 20 on the whole line (each shard is already replayed on exact inputs, so a whole line adds nothing),
long validation questions (a device that forgets the start of a text is caught on users' long texts, and holding the last 512
tokens instead of 1,024 saves 6 % of the memory of its layers), the cost of the output head measured on each device
(a fixed price of 16 units rewards those who compute it fast), and identical questions paid once per hour (one digit
changed gets around it; the limit on the pay does not care).

## 6. Parameters

| Parameter | Value | Why |
|---|---|---|
| `SLOTS` (`--slots`), `MAX_SLOTS` | 8, 128 | requests a machine always has room for, and the most a line carries; one is always free for a user |
| `CROWD` | 2 | a pass on a full line takes at most this many times what it takes alone: beyond, more requests only make everybody wait |
| `ENOUGH` | 0.9 | a short line of large machines carries as few requests as make this share of what 8 make |
| `DRAFTED`, `REST` | 2.1, 16 passes | words that a pass with drafts brings: they must be worth more than the time they take from the line. A request whose drafts were not goes without for this long |
| `CTX_PER_SEQ` | 1 024 tokens | prompt + answer per request; HTTP 400 above, before any miner sees it |
| `O_MS`, `WAIT` | 0.8 ms, 0.25 | fixed cost of a hop, and share of the batch under way that a pass waits for: they fit 288 runs of lines (§2) |
| `VALIDATION_TOKENS` | 64 | long enough to fill a line, short enough to vary prompts |
| `LATE` | 0.05 | share of a pass that validation may make a user wait on a device: at 0.3 a user alone loses 15 % of its speed and the line makes 23 % more, at 0 the user gains 5 % and the line loses 10 % |
| `--audit-rate` | 0.3 | audits of paid miners per completed request, at most: a small network does not keep the auditor busy for nothing |
| `IDLE_AUDIT_S` | 10 s | however few the requests, one paid miner is audited this often: pay keeps flowing at low traffic |
| `BLOCK` | 32 words | part of an answer whose scores are checked, for a last shard: the output head is most of its cost |
| `PROBATION` | 3 audits in a row, unpaid | entry price of a new identity |
| `--ban` | 600 s × 2^(failures − 1) | repeat offenders are excluded for longer and longer |
| `TOL_HIDDEN`, `TOL_SPIKE`, `TOL_TOP1_GAP`, `TOL_LOGIT`, `TOL_LOGIT_MEDIAN` | 8 %, 30 % for a few calls, 0.5, 2.0, 0.6 | far beyond the honest worst case (§4) |
| `LIGHT_SHARED`, `LIGHT_SPREAD` | 0.9 % (0.25 % for one layer), 0.045 + 0.003 per layer (0.038 for a single one) | between honest devices and 6-bit weights (§4) |
| `LIGHT_SUMS` | 0.4 % | the same for the sums told of every token |
| `SUMS` | 32 | sums told of every token between two layers: enough to see lighter weights in them, and 900 times less than the numbers of DeepSeek V4 Pro |
| `KEPT_S` | 10 s | how long a machine keeps what it had after the end of a request that was not drawn |
| `AHEAD` | 3 | audits prepared at once: one is computed while machines show their work for the next ones |
| `SURE` | 2 × `LIGHT_SHARED` | beyond, no doubt is left: a failure at once |
| `PARTS` | 64 | machines that one key may connect: the graphics cards of a server, or several computers. Each is measured, placed and paid for its own work, and they share the reputation of the key |
| `DROPS`, `RETRY_S` | 2 in an hour, 60 s | how often a device may let its line down before it waits, and the first wait, which doubles |
| `BACK_S` | 5 min | how long a line waits for a machine that vanished, and never longer than its layers take to load |
| `STINT_MS` | 5 s of work | what it takes to measure a device in service: much shorter, and the network's jitter shows |
| `MEASURED_S` | 1 hour | how long the speed of a device that left is remembered |
| `SAG`, `SAG_S` | 0.8, 10 s | a line that lost more than a fifth of its speed, for more than a moment, is cut again |
| `CREDIT_S` | 10 min | passes that a line had the time to compute and was not paid for: it may catch up on them, no more |
| `AT_ONCE`, `TOKENS`, `TOKENS_S` | 8, 12,000, 50 | what one client may ask: a busy reader never sees these limits, and one address cannot take a line for itself |
| Replan gate | 1.1 × the value of the present lines when a device joins (`JOIN_GAIN`), 1.25 × for a gain alone, at most every 5 min (`REOPTIMIZE_S`); none for a broken line, nor to give work to a device that has none | moving layers costs a reload; on the demo, the cheater adds 24 % |
| `READ_PAID` | 10 | tokens read that are paid as one written, for a decision: just under what they cost |
| `RIGHT`, `WEEK_S` | 0.5, 168 hours | what a miner may ask for, for each token it computed, and how long it takes to fade: at half, the promise holds even when paid users fill two thirds of the network |
| `ROOM`, `SHARE` | 1.3, 0.05 | memory gathered for the first line of a model, in times its size, and the least part of a model that a machine must hold to work for it |
| `BUSIER`, `SETTLED_S`, `CALM` | 0.3, 1 hour, 0.02 | a machine goes to a model whose places are this much fuller than those of its own, then stays that long: it has just downloaded its layers. What users ask is averaged over about 50 reports, so a rush moves nobody |
| `REPORT_S`, `LOST_S` | 10 s, 40 s | how often a relay tells the main validator the work it has checked, and the silence after which it gets nobody |
| `TURN`, `FLOOR` | 8, 0.05 | epochs that a turn of the paydays lasts, and the part of its pay that a machine gets at every epoch. With 4 epochs the best copy earns 56 %, with 16 it earns 24 % and a machine waits 19 hours |
| `PROOFS`, `PROVED_S`, `GUESS` | 20, 1 hour, 0.25 | audits that a validator computes again, in how long, to be told the payday, and how far its result may be, next to what entered the layer (another chip: 0.023 at most) |
| `ALPHA`, `HEAD_UNITS` | 0.3, 16 | one epoch moves a score by 30 % at most; measured cost of the head and the drafts of Qwen3.5-0.8B (another model has its own, §1) |

## 7. Limits we know of

1. **One validator places the machines, all the others judge it.** One validator places the machines and sends them their work. Others can compute its audits again and write their own
   weights (§4), so its verdicts are no longer taken on trust; the number of words that it counts still is. Two validators do so on the testnet since 29 December ([MEASURES.md](MEASURES.md) §17). Both are ours, and
   the first one has nearly all of the stake: a disagreement would show, it would not win. A second *planner* is designed, not built: machines would serve several validators at once.
   One validator can already run several relays, which add up their scores (`--main`).
2. **Copying weights pays little; it is not impossible.** The best copy still earns 37 % of an honest validator, and 22 % if the owner of the subnet hides the weights for 3 epochs instead of 1, which also hides a
   ban for as long. With few miners there is little to hide: 39 % with 10, 45 % with 5, 67 % with 2, as on our testnet today. A validator that works can give the paydays to a friend that does not: no subnet can
   prevent it. The first validator can refuse them to a rival, which then earns no more than a copier; it cannot use them to favour a machine. All this is played on the chain's rules: no copier has come to our subnet yet, and
   our validators on the testnet still have to be updated to it (30 December).
3. **The pay waits for the audit.** The larger the region, the longer: about 2 minutes for 500 devices on two CPU cores.
   Weights are set every 20 minutes at most, so this hardly shows. Auditor miners are on the roadmap.
4. **The validator relays every activation of the machines that cannot be reached** (`--port` opens a machine to its
   neighbours, which then hand it their states directly, [ARCHITECTURE.md](ARCHITECTURE.md)). One process on one core of a MacBook Air relays the hops of
   about 575 devices at full load (measured: 18,400 hops per second, a device makes 32), so a region is 500
   devices at most, and a hundred thousand machines need 200 such processes at least. Each token of the small model costs about
   11 KB of traffic at the relay: nothing on a server with a flat rate, a lot at the price of cloud egress.
5. **Big operators earn their verified compute share** (39 % on the demo). This is deliberate: any
   rule that gives them less is beaten by splitting.
6. **256 UIDs per subnet.** One hotkey holds up to 64 machines (`PARTS`), so the subnet has room for 16,000 on each relay, and the
   validator's API shows what each of them made. But the chain pays the key: sharing its income between several owners is up to
   whoever holds it. Pruning removes the lowest-earning keys first, so the smallest.
7. **A user alone lowers the pay of a line by up to 17 %** (§3): the devices wait for the passes of the user, and
   validation cannot fill every gap. Letting validation make users wait longer would give it back, at their expense.
8. **Two sets of weights.** A machine that holds the right weights and lighter ones could use the first only for the tokens whose
   numbers it tells. Only the sums of the other tokens can betray it: an audit of such a machine ends in a doubt or a failure 43 times
   of 100 with 6-bit weights, 64 with 5, 72 with 4. It needs the memory of both, which is what lighter weights were meant to save.
   It could also recognise our questions, which are drawn from a public list, and use the lighter weights for users only. It then loses
   more pay than it saves time, but it is not banned as long as its errors stay small: whoever wants to do harm at a loss still can.
9. **Chips we have not measured.** The limits on small errors come from an Apple GPU, an Apple processor, and that
   processor running the engine as it is built for a small Arm computer. An honest NVIDIA T4 stays under them: 1,500 audits of 1,500 pass
   ([MEASURES.md](MEASURES.md) §20). On an AMD card, `scripts/calibrate_audit.py` must say first that an honest one is not taken for a cheater.
   **A decision gives the auditor one word to check**, not 32, on the last machine of a line. Its layers are checked on the
   whole text like the others, and its other work is in the same draw.
10. **The demo numbers in §3 are a model** of `docker/compose.yml`, where devices sleep instead of
   computing; [MEASURES.md](MEASURES.md) publishes what is measured live.
