# BLIN incentive mechanism

**BLIN pays for verified useful work, and each machine earns its own speed.** It does not pay for what a miner says about itself, how small or large its
hardware is, or how long it has been around. The code: `blin/validator.py`, `blin/router.py`, `blin/audit.py`, `blin/planner.py`, `blin/council.py`.

## In one page

**What is bought.** The words of a model too large for any one machine of its line. The machines of a line hold it together, and each is
paid for what it computes: the layers it holds × the words kept in the answers (§1). Faster machines get more layers, so they earn more.

**How it is checked.** A machine tells a digest of what crosses its layers while it answers. A validator then draws one of its requests and one of
its layers, and computes that layer again. Nobody knew which one it would be, and nothing is paid before (§4).

**Who decides.** No validator does alone. All of them compute the same plan and the same pay from the same signed facts, and two thirds of the stake make it valid (§5).

**Why honest work pays best.** One day of each strategy, played on the validator's own code (`scripts/strategies.py`), next to an honest machine
of the same speed. A machine is audited every 14 s, as in a region of 100, and users ask half of the questions:

| What a machine does | It waits for the end of its bans | It comes back at once with a new key |
|---|---:|---:|
| **Honest** | **100 %** | **100 %** |
| Lighter weights than asked, 6 bits or 4 | 0 % | 0 % |
| The same, with the right ones kept to show its work | 0 % | 0 % |
| Leaves out one layer in ten | 0 % | 3 % |
| Makes up one answer in ten | 0 % | 3 % |
| Makes up one answer in a hundred | 4 % | 31 % |
| Knows our questions, and uses 6-bit weights for users only | 57 % | 56 % |

The clock and the verdicts are simulated, with the chances that we measured on real weights ([MEASURES.md](MEASURES.md)). What we do not know counts for the cheater.

**Lying about itself does not pay either.** A machine that says it is twice as slow loses about half of its pay, one split into two keys
loses 21 to 58 %, and one that claims memory it does not have earns nothing. **Nor does copying the weights of another validator**: 37 % at best of what an honest one earns (§5).

**59 attacks are written down, each with its defence and an automatic test** (§6).

## 1. Price

```
units(miner) = layers it holds  (+ head_units if it holds the output head)
work         = Σ units over the tokens of the answers it worked on, released by a passed audit (§4)
weights      ∝ work of the last turn × payday of this epoch   (§5, "Why copying does not pay")
```

The last machine projects hidden states onto the vocabulary, checks the drafts of the pass and proposes the next ones. `head_units` pays it for that: 16 layers for
a small model, 1 to 3 for a giant, whose layers are so heavy that its head costs about one of them. **Each model has its own**, computed from what its head and its
layers read (`blin/engines.py`). Only the tokens kept in the answer are paid: refused drafts are the line's own cost, so nobody gains by proposing bad ones.

**A decision is paid for its reading.** Some questions have a choice for an answer: which team, how urgent, yes or no (`POST /v1/systemone`). The line reads the
text once and nothing is written. So ten tokens read are paid as one token written (`READ_PAID`), just under what they cost: nobody gains by asking such questions to itself.

**A miner may use the model it serves.** For every token whose computing an audit has cleared, whole model counted, it may ask for half a token (`blin --key` gives it
a key for any program that speaks OpenAI's API). Its questions take the place of the validators' own tests, never that of a user.
The right cannot be given or sold, fades over a week, and a failed audit erases it.

**The same machine earns about the same, whatever model it is given.** Work is counted between models in what a machine has to read from its memory for one word on a
full line (`blin/relays.py`, `price`): within 2 % between DeepSeek V4 Pro, V4.1 Flash and GLM 5.3, in the simulation of 10,000 machines.

**Never more than the machines proved they can compute.** The validators time each machine before they give it work, and audit the answers of that test. Nobody on a line
is paid for more passes than it can make, so an answer known by heart earns nothing more than honest work would.

Every epoch, scores become weights on chain through `bt.SetWeights`, with commit-reveal. When nobody has earned anything, the whole weight goes to the owner of the subnet, whose share the chain burns.

### Why pay stays linear

Any rule that pays a machine more than its verified compute is farmed by a big operator splitting itself:

| Rule we rejected | How it gets farmed |
|---|---|
| Concave pay (√work) | split into k hotkeys: pay × √k |
| Small-device bonus | the big box registers as many small hotkeys |
| Flat pool per machine holding layers | weights are memory-mapped, so N hotkeys on one box share one copy of them |
| Bonus for being needed in a line | announce just-too-small memory to be needed |
| Cap per coldkey | coldkeys are free |

With linear pay, a small owner is not crushed by a large one: each is paid for its own work, whoever its neighbours are, and in our simulation of up to 1,000 machines a used
RTX 4090 at home earns at least as much for each dollar of hardware as the cards of an owner who has 40 % of the network. It takes 80 % of the emission for the machines, which is what we plan after a year ([ECONOMY.md](ECONOMY.md)). Splitting does not pay: the demo's workstation earns 16.5 to 31.9 % once split, instead of 39.3 % (`tests/test_planner.py`).

## 2. A line carries several requests at once

A line is one copy of the model spread over a few machines ([ARCHITECTURE.md](ARCHITECTURE.md)). Served one request at a time, every machine would wait while another one computes.
So every shard holds **up to 128 sequence slots**, as many as fit in the memory left on the line, as long as a pass on a full line takes at most twice what it takes on an empty one.
The line then works like an assembly line: while one machine computes a pass of request A, the next one computes a pass of request B. Passes that wait for the same machine are computed together.

What a line makes follows from what the validators measure of each machine. For a machine with k layers:

```
work      w    = (k + head) · u                          u: time of a layer, for one request of a full batch
batch     B(b) = 0.8 ms + w · (lone + (b − 1)(3 − lone)/2)    b requests computed together
question  r    = its share of the reading of the question, for each pass
link      l    = the numbers it sends on, on its own connection
alone     L    = Σ (w · lone + l + rtt)                  a pass of a request that has the line for itself
stage     c    = max (w + 0.8 ms, l)                     the slowest machine sets the pace of a full line
```

When the line makes X passes per second, a machine finds b = X · B(b) requests to compute together each time it comes back to its queue. The times of all the machines, added
up and multiplied by X, give the number of requests on the line (Little's law): the planner solves this for X. On 36 lines of 1 to 20 machines with 1 to 128 requests, run by the real
router on a virtual clock (`scripts/capacity.py`), the formula is within 24 %.

Slots are exact: a shard that serves 6 interleaved sequences returns bit-identical results to a shard that serves one (`tests/test_pipeline.py`).

## 3. Balanced lines

**Inside a line, every machine takes the same time.** Each gets as many layers as it computes in c milliseconds, among those that fit in its memory, and the planner searches the
smallest c for which the line holds the whole model. A cut falls only where the model can be cut, and layers are counted one by one, because those of a large model differ.
So a slow machine never caps a fast line, and a machine earns about its own measured speed, whoever its line-mates are.

**Who shares a line with whom** decides what a user gets: fast machines together make an express line. The best plan has the highest *capacity ×
√(speed users see) × share of the machines that have work*. The search starts from machines sorted by speed, then changes one or two lines at a time and keeps what makes the plan better.
On the demo network the result equals the best of all 203 ways to group the devices.

**When a machine leaves**, a machine without work takes exactly the layers it held, and nobody else moves. When 30 of 100 leave and 30 others join, 5 of those that stay load other layers.

**Traffic keeps every line full.** A line with a free place gets a validation request; a user takes its place at once. **Users go first on every machine**: a pass of a validator goes in only if it should
be over before the next one of a user comes. On the demo network, a user alone gets 24.8 tokens per second this way instead of 14.8, and the line stays at work.

**Pay follows the computing that a machine brings.** The six very different machines of the demo network, as the planner shares the work out:

| Machine | Share of the pay | Share of the computing power |
|---|---:|---:|
| workstation | 39.3 % | 34.8 % |
| gpu-server | 24.6 % | 26.1 % |
| mini-pc | 17.3 % | 17.4 % |
| cpu-server | 8.6 % | 10.3 % |
| old-pc | 8.6 % | 8.7 % |
| old-server | 1.6 % | 2.6 % |

## 4. Verification

A validator knows, for every call, what went into a shard and what came out. Between two machines with a direct link, both ends declare a digest of the numbers, and show them
when the request is drawn: a machine whose numbers do not match its digest, or that does not show them, loses the pay that was waiting and is on probation again.

- **One layer, drawn after the work.** While it serves, a machine keeps what it had between its layers: 32 sums of groups of the numbers for every token, and the numbers themselves for
  the first 32 tokens of a text, then one in 8. It tells one digest of all this with each answer. When one of its requests is drawn, the validator picks one of its layers at random, and
  only then asks what went into it and what came out. Whoever skips a share of its layers is caught with that probability at least, for the price of one layer: 14 GB to read instead of 425 for 30 layers of DeepSeek V4 Pro.
- **What is compared.** The machine computes the text again up to this layer, and the result must match the sums it told when it served. The validator then computes the layer
  on its CPU and judges the numbers told after it. For the last layer it judges the answer itself: the 20 likeliest next tokens and their scores.
- **What it costs.** An audit of 8 layers of a small model over 284 tokens takes 240 ms on two CPU cores; one of a single layer takes an eighth of it.
- **Large errors are a failure.** Different chips give slightly different numbers. Over 28,500 calls:

  | What is judged | Honest miner, worst case | Threshold |
  |---|---|---|
  | Hidden states (median relative error per request) | 2–3 % | 8 % |
  | Hidden states (one call) | 12 %, about 1 call in 8,000 above 8 % | 8 % but for a few calls, 30 % for any |
  | Last shard (median logit error per request) | 0.18 | 0.6 |
  | Last shard (largest logit error per call) | 0.97 | 2.0 |

  Skipped layers (79 % off), noise (1,700 %), invented words (21 logits) and 4-bit weights on several layers are far beyond.
- **Small errors have a signature.** Weights a little lighter than the ones assigned give errors as small as those of an honest GPU. Their shape tells them apart: **wrong weights push every token
  the same way, a chip rounds each token its own way.** So the auditor measures the error that all the tokens of a text have in common. On 60 questions, for 15 cuts of the model (`scripts/calibrate_audit.py`), one layer drawn each time:

  | In 99 audits of 100 | Limit | Honest devices, at most | 6 bits, at least | 5 bits, at least | 4 bits, at least |
  |---|---:|---:|---:|---:|---:|
  | Error in common, on the numbers told | 0.25 % | 0.09 % | 0.33 % | 0.67 % | 1.6 % |
  | Scatter of the scores, last layer | 0.038 | 0.031 | 0.045 | 0.072 | 0.170 |
  | **Audits passed** | | **all 1,800** | **3.0 %** | **0.9 %** | **0.1 %** |
  | The same, with the right weights kept to show its work | | | **0.4 %** | **0.1 %** | **0.1 %** |

- **Models in 4 bits have their own limits**, three times wider, because a cheater has to go down to 3 bits: its last layer then scatters the scores by 0.198 at least, against 0.058 at most for an honest
  device. All 570 audits of an honest GPU pass, on 4-bit and 2-bit weights; 239 of 240 audits of 3-bit weights do not (`scripts/calibrate_audit.py --weights`, `tests/test_coarse.py`).
- **A small error is a doubt, two in a row are a failure.** A doubt is never paid. The second one in a row is a failure like the others, on a question of a validator only: nobody can write a text that
  gets honest machines banned. 2,040 audits of an honest GPU and of an honest processor on 34 odd texts: not one doubt.
- **Who is drawn, and when.** The paid miner whose last audit is the oldest, so that a small machine is checked, and paid, as often as a big one. What is replayed is **one
  request drawn at random among all those it worked on since its last audit**, with a chance proportional to what each one pays. A miner that cheats on a fraction *f* of
  its work is caught at its next audit with probability *f* at least, however rare the audits are, and loses all the pay of the period and its place.
- **Any size of network.** The number of audits is what the auditors can do, whatever the traffic. In a simulated region of 100 machines each one is audited every 14 s. Validators share the work: each audits what it asked for.
- **Paid only after a check.** A completed request goes to a pending balance. A passed audit releases it. When a machine breaks an answer, the others of its line are owed what they had made, and it gets nothing.
- **Probation, unpaid.** A machine that joins, or that failed an audit, earns nothing until it passes 3 audits in a row; users only ride lines of proven machines. That is the entry price of every new identity.
- **Penalty.** A failed audit wipes the score and everything pending, restarts probation, and bans the hotkey for 10 min × 2^(failures − 1).
- **A machine that lets its line down** starts its probation again. From the third time in an hour it also waits before it gets layers again: 1 min, then 2, 4... up to an hour.
- **Speed is measured, not believed.** The validators time each machine themselves, before they give it layers, then in service.
- **Users have limits too.** One client asks 8 questions at once at most, and spends 12,000 tokens, then 50 per second. A visitor cannot pick the machines that answer.

## 5. No validator runs the network: all of them do

**Every validator runs the same algorithm, and two thirds of the stake decide**, for the lines, the pay and the models that are served (`blin/council.py`). It takes no central planner, and there is nobody to trust:

1. **See.** Each validator measures the machines by itself, and signs what it saw.
2. **Compute.** The same function, on the same signed facts, gives everyone the same plan to the last bit: which machine holds which layers, on which line, and which places of that line belong to which validator.
3. **Vote.** Each one signs the digest of the plan that it computed itself. A validator drawn by the hash of a block says which facts to start from; it can neither change them nor leave out more than a third. If it is silent or lies, another one is drawn a few seconds later.
4. **Obey.** A machine moves only for an order that carries these signatures, 1 to 4 KB, and checks them itself against the stakes that it reads on chain.

Each machine is connected to every validator, and each validator has its own places on every line: one at least, then in proportion to its stake. So a user may ask any of them, and **when one stops, even the largest, the answers of the others go on**.
What a minority can do, below a third of the stake: nothing to the plan.

Played on the real code, up to the 64 validators that Bittensor allows (`scripts/council.py`: messages of 20 to 150 ms, times and faults simulated):

| Validators | Machines | Away or lying | Machines at work | First plan | A line made again when a machine stops | Order received by a machine |
|---:|---:|---|---:|---:|---:|---:|
| 4 | 100 | none | 100 % | 4.9 s | 3.4 s | 1.3 KB |
| 16 | 100 | 5 lie | 100 % | 5.1 s | 3.4 s | 1.9 KB |
| 16 | 1,000 | none | 100 % | 15.2 s | 3.7 s | 2.1 KB |
| 16 | 1,000 | 5 away | 100 % | 15.2 s | 3.7 s | 2.2 KB |
| 64 | 1,000 | none | 100 % | 15.2 s | 3.9 s | 4.4 KB |
| **64** | **1,000** | **21 lie** | **100 %** | 15.2 s | 3.8 s | 4.4 KB |
| 64 | 1,000 | 21 away | 100 % | 30.2 s | 4.0 s | 4.4 KB |

And with real programs, four validators and three machines that really compute a model (`tests/test_together.py`): the same answer from any validator, the largest one killed while another one writes an answer that goes on, new lines in under a second when a machine
is killed, half of the stake gone and the network still at work.

**The pay is voted too.** What a machine made is the median, by stake, of what the validators counted: with one validator in four that lies for a friend, the friend gets nothing more, and the three others write identical weights.

**A validator with little hardware can check only** (`python -m blin.second`): one processor core and a copy of the model. It draws audits of the others, computes them again *before* it is shown what the machine answered, and writes its own weights.
With 2 to 64 of them (`tests/test_validators.py`), a validator that lies pays its friend nothing as soon as the others hold most of the stake.

### Why copying does not pay

A validator can skip all this work and write on chain the weights of another one. Bittensor hides the weights for a while (commit-reveal), which is enough when the ranking
of the miners changes, and [not when it is stable](https://docs.learnbittensor.org/concepts/weight-copying-in-bittensor), as with any subnet that pays for steady work. So we do not touch what a machine earns, and draw **when** the chain pays it (`blin/paydays.py`):

1. **A turn** is 8 epochs of the chain, 9.6 hours. It pays the work of the turn before, exactly.
2. **The wheel.** At each turn the machines are laid around a wheel in an order drawn at random, each on an arc as long as its work. Each epoch pays one eighth of the wheel, and almost nothing to the others.
3. **The weights of an hour ago are now those of other machines.** Whoever copies them is far from what the others write, and the chain takes its dividends away.
4. **The payday comes from the secrets of all the validators together**, whose digests were written down beforehand, so nobody can choose it. A validator gets the secrets of the others only by computing some of their audits again, *each time before seeing the answer of the machine*.

What a validator earns with the same stake, next to an honest one. `scripts/copiers.py` plays the chain's rules (hidden weights, consensus, bonds of Yuma 3, liquid alpha) with the settings of our subnet and 100 miners:

| The validator | Without paydays | With paydays |
|---|---:|---:|
| Checks the work | 100 % | **100 %** |
| Copies the last weights shown on chain | 102 % | **5 %** |
| Writes the average of all the past ones | 102 % | **16 %** |
| Knows the exact score of each miner and every past payday, and deduces who is left | 102 % | **37 %** |
| Bets on some of those left | 30 % | **22 %** |

Over a turn each machine receives exactly its share, and working only at the start of a turn, or leaving once paid, brings no more than the work done.

## 6. Attacks and defenses

`tests/test_attacks.py` checks that every line of this table names a test that exists; the names in brackets are its own tests.

| Attack | Defense | Test |
|---|---|---|
| Skip its layers, send noise, invent the next word | Replay: hidden states off by 79 % / 1,700 % (threshold 8 %), top word 13 logits below the best | `tests/test_audit.py` |
| Run 4-bit weights instead of 8-bit | Hidden states off by up to 27 %, logits by 1.1 and more in the median word; a single layer shows in the shape of its errors | `tests/test_audit.py` |
| Run weights only a little lighter (6-bit, 5-bit) | The error that all the tokens share: a doubt, and a failure the second time in a row (§4) | `tests/test_audit.py`, `tests/test_attacks.py` (`frame`) |
| Forget the start of a long text, to save memory | Hidden states off by more than 8 % | `tests/test_audit.py` |
| Compute the scores of the most common words only | A word left out may not beat the last one returned by more than 2 logits: one audit catches every shortlist of 65,000 words | `tests/test_audit.py` |
| Run lighter weights to answer, and keep the right ones to show its work | What a machine had is told while it serves: what it computes again does not match it | `tests/test_one_layer.py`, `scripts/calibrate_audit.py` |
| Arrange what it shows, so that it matches the sums it told | The numbers themselves were told for one token in 8: what went into a layer and what came out can no longer be moved | `tests/test_links.py`, `tests/test_one_layer.py` |
| Take away the shift that lighter weights are known to give | It depends on the text: once a fixed shift was removed, 91 audits of 6-bit weights out of 91 were still in doubt, and two doubts in a row are a failure | `tests/test_audit.py` |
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
| Have a friend ask for checks of one's own work, to be proven or paid sooner | To pass a check that a client asked for changes nothing: no pay, no probation, no reputation. To fail it counts as any audit | `tests/test_one_layer.py`, `tests/test_api.py` |
| Spend the gamma of a customer: send its signed request a second time, or to another validator | A signature is good for one request, at one validator, once | `tests/test_api.py` |
| Have one's own machine fail the check of one's own answer, to get it for nothing | The price of one answer comes back; the machine loses its score and its unpaid work, and is banned | `tests/test_api.py` |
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
| Stay on the model that pays best | Work is counted in what a machine reads for it (§1), and the council chooses. To claim less memory in order to be sent elsewhere means fewer layers, so less pay | `tests/test_relays.py` |
| Earn a lot, then stop, and live on the last weights | Scores fade; when nobody earns, the weight goes to the owner of the subnet, which burns it | `tests/test_attacks.py` (`old_weights`) |
| A validator favours a miner, or bans one for nothing | The others draw its audits and compute them again. What a machine made is the median, by stake, of what the validators counted: the word of one changes nothing (§5) | `tests/test_council.py`, `tests/test_second.py`, `tests/test_together.py pay` |
| Copy the weights of another validator instead of checking the work | Each machine is paid at an epoch drawn at random in its turn: the best copy earns 37 % of an honest validator (§4) | `tests/test_copiers.py`, `scripts/copiers.py` |
| Say that it checks, to be told the paydays, and compute nothing | It tells its result before it sees the machine's; whatever can be made without computing is refused, and an audit counts once | `tests/test_second.py`, `tests/test_api.py` |
| A validator that uses the paydays to favour a miner, or to starve one | The payday comes from the secrets of all the validators together, written down before: nobody can choose it. Over a turn each machine gets exactly its due | `tests/test_council.py`, `tests/test_copiers.py` |
| Stop working once paid, until the next turn | A turn pays the work of the one before: what is not done is not paid | `tests/test_copiers.py` |
| **Organise the lines for oneself, as a validator** | Every validator computes the plan with the same function on the same signed facts. A plan that is not theirs gets no other signature, and a machine obeys two thirds of the stake (§5) | `tests/test_council.py`, `tests/test_together.py` |
| Give a machine a false order, an old one, or the order of another | It checks the signatures itself against the stakes that it reads on chain; an order names its machine and its number, and counts once | `tests/test_council.py` |
| Lie about the speed, the memory or the presence of the machines | Each measure is the median by stake; a machine counts if most of the stake sees it | `tests/test_council.py` |
| Ban a rival, as a validator | It takes more than a third of the stake that caught it cheating | `tests/test_council.py` |
| Vote twice, for two plans | Two majorities of two thirds share a third of the stake at least: up to a third of liars, two plans never pass | `tests/test_council.py` |
| Stop the network by taking down its largest validator | The machines are connected to all of them: the answers of the others go on, and they remake the lines without it | `tests/test_together.py` |
| Keep silent to block the votes | Below a third of the stake it changes nothing. Beyond, the lines go on as they are, and who has been away for 10 minutes no longer counts | `tests/test_council.py`, `tests/test_together.py` |
| Sign a statement that makes no sense, to crash the others | It is not read | `tests/test_council.py` |
| Claim a lot of memory to wake up a model that nobody asks for | One key counts for a third of what wakes a model, at most | `tests/test_council.py` |

## 7. Parameters

| Parameter | Value | Why |
|---|---|---|
| Split of the emission, planned | 5 % team, 5 % validators once root is paid, the rest for the machines: 80 % after a year | what the owner of one card needs to earn as much, for each dollar of hardware, as the owner of a hundred ([ECONOMY.md](ECONOMY.md)). A subnet starts at 18, 41 and 41 % |
| `SLOTS` (`--slots`), `MAX_SLOTS` | 8, 128 | requests a machine always has room for, and the most a line carries; one is always free for a user |
| `CROWD` | 2 | a pass on a full line takes at most this many times what it takes alone: beyond, more requests only make everybody wait |
| `CTX_PER_SEQ` | 1 024 tokens | prompt + answer per request; HTTP 400 above, before any miner sees it |
| `VALIDATION_TOKENS` | 64 | long enough to fill a line, short enough to vary prompts |
| `--audit-rate` | 0.3 | audits of paid miners per completed request, at most: a small network does not keep the auditor busy for nothing |
| `IDLE_AUDIT_S` | 10 s | however few the requests, one paid miner is audited this often: pay keeps flowing at low traffic |
| `BLOCK` | 32 words | part of an answer whose scores are checked, for a last shard: the output head is most of its cost |
| `PROBATION` | 3 audits in a row, unpaid | entry price of a new identity |
| `--ban` | 600 s × 2^(failures − 1) | repeat offenders are excluded for longer and longer |
| `TOL_HIDDEN`, `TOL_SPIKE`, `TOL_TOP1_GAP`, `TOL_LOGIT`, `TOL_LOGIT_MEDIAN` | 8 %, 30 % for a few calls, 0.5, 2.0, 0.6 | far beyond the honest worst case (§4) |
| `LIGHT_SHARED`, `LIGHT_SPREAD` | 0.9 % (0.25 % for one layer), 0.045 + 0.003 per layer (0.038 for a single one) | between honest devices and 6-bit weights (§4) |
| `LIGHT_SUMS` | 0.4 % | the same for the sums told of every token |
| `SUMS` | 32 | sums told of every token between two layers: enough to see lighter weights in them, and 900 times less than the numbers of DeepSeek V4 Pro |
| `COARSE` | 3 × | the three limits above, for models whose right weights have 4 bits or fewer: chips differ more there, and lighter weights a lot more |
| `SURE` | 2 × `LIGHT_SHARED` | beyond, no doubt is left: a failure at once |
| `PARTS` | 64 | machines that one key may connect: the graphics cards of a server, or several computers. Each is measured, placed and paid for its own work, and they share the reputation of the key |
| `DROPS`, `RETRY_S` | 2 in an hour, 60 s | how often a device may let its line down before it waits, and the first wait, which doubles |
| `BACK_S` | 5 min | how long a line waits for a machine that vanished, and never longer than its layers take to load |
| `MEASURED_S` | 1 hour | how long the speed of a device that left is remembered |
| `SAG`, `SAG_S` | 0.8, 10 s | a line that lost more than a fifth of its speed, for more than a moment, is cut again |
| `CREDIT_S` | 10 min | passes that a line had the time to compute and was not paid for: it may catch up on them, no more |
| `AT_ONCE`, `TOKENS`, `TOKENS_S` | 8, 12,000, 50 | what one client may ask: a busy reader never sees these limits, and one address cannot take a line for itself |
| Replan gate | 1.1 × the value of the present lines when a device joins (`JOIN_GAIN`), 1.25 × for a gain alone, at most every 5 min (`REOPTIMIZE_S`); none for a broken line, nor to give work to a device that has none | moving layers costs a reload; on the demo, the cheater adds 24 % |
| `READ_PAID` | 10 | tokens read that are paid as one written, for a decision: just under what they cost |
| `RIGHT`, `WEEK_S` | 0.5, 168 hours | what a miner may ask for, for each token it computed, and how long it takes to fade: at half, the promise holds even when paid users fill two thirds of the network |
| `ROOM`, `SHARE` | 1.3, 0.05 | memory gathered for the first line of a model, in times its size, and the least part of a model that a machine must hold to work for it |
| `REPORT_S`, `LOST_S` | 10 s, 40 s | how often a relay tells the main validator the work it has checked, and the silence after which it gets nobody |
| `TURN`, `FLOOR` | 8, 0.05 | epochs that a turn of the paydays lasts, and the part of its pay that a machine gets at every epoch. |
| `PROOFS`, `PROVED_S`, `GUESS` | 20, 1 hour, 0.25 | audits that a validator computes again, in how long, to be told the payday, and how far its result may be, next to what entered the layer (another chip: 0.023 at most) |
| `ALPHA`, `HEAD_UNITS` | 0.3, 16 | one epoch moves a score by 30 % at most; measured cost of the head and the drafts of Qwen3.5-0.8B (another model has its own, §1) |
| `PERIOD_S`, `GAP_S` | 300 s, 3 s | the council looks at its plan again this often, at once when a machine comes or goes, and leaves this long between two decisions at least |
| `ROUND_S`, `EACH_S` | 10 s, 0.02 s | the time to agree on a plan before another validator is drawn to propose, and more for each machine |
| `STALE_S` | 15 min | what a validator said is forgotten after that |
| `MOVE_GAIN`, `WORK_GAIN` | 1.25, 1.02 | what a new plan must bring to move machines that work, and to give work to one that has none |
| `WAKE_S`, `SLEEP_S`, `REST_S` | 30 min, 1 hour, 10 min | a model that wakes up has this long to get a line, sleeps this long if it does not, and a machine without work there goes home after this long |
