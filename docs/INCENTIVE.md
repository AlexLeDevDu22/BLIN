# BLIN incentive mechanism

**BLIN pays for verified useful work.** It does not pay for what a miner says about itself, how
small or large its hardware is, or how long it has been around. Everything below is implemented in
`blin/validator.py`, `blin/router.py`, `blin/audit.py` and `blin/planner.py`. Each defense points to
the test or live run that proves it.

## 1. What a miner earns

The validator splits the model into **lines**. A line is a chain of devices that together hold every
layer once (see [ARCHITECTURE.md](ARCHITECTURE.md)). Requests ride the lines. Each time a miner
computes its layers for one generated token (a *decode hop*), it earns **work units**:

```
units(miner) = layers it holds  (+ 10 if it holds the output head)
```

The output head (the projection onto the 248k-word vocabulary) is measured to cost about as much as
ten layers of Qwen3.5-0.8B: 10 on an M5, 13 on a Raspberry Pi 5 ([MEASURES.md](MEASURES.md) §5).
Prompt processing is not paid. Its cost depends on prompt length, which the requester controls. The
generated token is the unit a user consumes.

Every epoch (30 s, or longer when the chain's weight rate limit requires it), each miner's score
becomes a moving average of its work rate:

```
score ← α · work / epoch_seconds + (1 − α) · score        α = 0.3
score = 0 while the miner is banned
```

Weights on chain are proportional to the scores. They carry `version_key = SPEC_VERSION`, so the
subnet's `weights_version` can reject validators that run outdated scoring. Weights are written as
often as the chain allows (`weights_rate_limit`: 100 blocks, about 20 minutes on testnet), through
`bt.SetWeights`, which handles commit-reveal.

What a miner earns therefore grows with:
- **layers held**, bounded by the memory it really has;
- **speed**: a faster line serves more tokens, and the planner puts the fastest devices on lines;
- **availability**: no work while disconnected, and the average decays.

## 2. How the work is verified

The validator is the hub: every activation goes miner → validator → next miner. So the validator
records, for every hop, **what went in and what came out**.

- **Audit by replay.** After a request, the validator draws at most one miner of the line. It then
  recomputes that miner's layers on the recorded inputs, on its own CPU copy of the model, and
  compares the results.
  - For a hidden-state shard, the check is the relative error of every call.
  - For the last shard, the miner returns the top-20 next tokens with their logits. Its top token
    must be within 0.5 logit of the best one, every logit within 2.0, and the request's median
    error within 0.6.
- **Unannounced.** Who gets audited is drawn *after* the request is over. A miner cannot behave
  well only when watched. Audits cover user requests and validation requests alike (random prompts,
  random seeds), so telling them apart gains a miner nothing.
- **Calibrated tolerances.** Different chips give slightly different numbers (Metal GPU vs CPU
  reference), so exact equality is impossible across devices. Over 448 calls of 14 requests:

  | Shard | Honest miner, worst case | Mildest cheat measured | Threshold |
  |---|---|---|---|
  | Hidden states (relative error per call) | 3.7 % | 13 % | 8 % |
  | Last shard (median logit error per request) | 0.18 | 1.53 (4-bit weights instead of 8) | 0.6 |
  | Last shard (largest logit error per call) | 0.97 | | 2.0 |
- **Probation.** A device that joins, or that failed an audit, does not serve users yet. It serves
  validation traffic and is audited on *every* request until it passes 3 audits in a row. Users
  only ride lines made of proven devices.
- **Penalty.** A failed audit resets the score to 0 (the miner loses everything it had earned, not
  just the cheated request), bans the hotkey for 10 minutes, and restarts its probation. The
  validator then replans the lines without it.

Audits cost the validator one CPU replay per audited request: 30 % of requests are drawn, with at
most 2 audits running at once. Measured on localnet: 22 audits in the first 88 s with 5 devices,
including 4 probations.

## 3. Attacks and defenses

| Attack | Defense | Evidence |
|---|---|---|
| Skip its layers (hand the input on unchanged) | Replay: hidden states off by 79 % (threshold 8 %) | `tests/test_audit.py`: "middle shard skips its layers" |
| Send noise instead of computing | Replay: off by 1 660 % | `tests/test_audit.py`: "first shard sends noise" |
| Invent the next token (last shard) | Replay: top token 24 logits below the best | `tests/test_audit.py`: "last shard invents its answer" |
| Run a smaller or more quantized model (4-bit weights instead of 8-bit) | Median logit error over a request: 1.53 or more vs 0.18 at most for honest miners | `tests/test_audit.py`: "last shard runs 4-bit weights"; calibration in §2 |
| Cheat from the first request | Probation: audited on every request until 3 passes, no user traffic meanwhile | Live: a cheating miner was banned 3 s after it served its first request, before any user request reached it (`scripts/demo.sh cheat`) |
| Behave well, then cheat | Unannounced post-hoc audits; one failure wipes the whole score and bans for 10 min | `tests/test_subnet.py`: a miner honest for 90 s passed probation and earned a weight of 0.067 on chain, then was caught at its first cheated audit and fell back to 0 |
| Cheat on a small fraction of tokens | Each audit replays every call of the request (24+), so one bad call fails it | `blin/audit.py`: `Auditor.replay` |
| Two consecutive miners collude (one cheats, the next covers) | Every shard is replayed alone on the inputs the validator itself sent it | Star topology, `tests/test_audit.py` (each case audits one shard of a 3-shard line) |
| Claim to be faster than it is | Self-reported speed is ignored: the validator times each device itself, on its own clock (two-point probe, then every hop). A miner can look slower, never faster. | `blin/validator.py`: `probe`, `blin/router.py`: `Worker.record` |
| Claim more memory than it has | It gets a bigger shard, fails to load or serve it, and is marked failed. It earns nothing until the validator measures it again 60 s later. | `blin/validator.py`: `reassign`, `planner_loop` |
| Sybil: one machine registers as many small devices | Pay is per verified layer-token, not per device: splitting a machine into N hotkeys earns the same work minus the extra hops. Each hotkey pays a registration and goes through probation. There is no "small device bonus" to farm. | Formula in §1 |
| Re-register after a ban | A new hotkey pays the registration again, starts at score 0, and goes through probation | `blin/validator.py`: `Score.streak`, `PROBATION` |
| Go offline mid-generation | The request is replayed on another line from the tokens already generated: the user gets the full answer. The dropped miner earns nothing while away, and its average decays. | `tests/test_subnet.py`: a device unplugged mid-answer, 1 failover, 200 of 200 tokens delivered; its weight on chain fell from 0.382 to 0.206 while it was away |
| Serve someone else's validator, or an impostor | Mutual authentication: the miner signs its connection with its hotkey, and the validator proves its own hotkey back. Miners only serve validators with a permit on chain. | `blin/miner.py`: `find_validator`, `welcome` |
| Copy another validator's weights | Commit-reveal (on by default on testnet) hides weights until they are revealed a tempo later | Chain setting, `SetWeights` |

## 4. Parameters

| Parameter | Value | Why |
|---|---|---|
| `ALPHA` | 0.3 | one lucky or unlucky epoch moves a score by 30 % at most |
| `HEAD_UNITS` | 10 | measured cost of the output head, in layers |
| `PROBATION` | 3 audits in a row | enough to catch a cheat from the start, cheap: 3 replays per new device |
| `--audit-rate` | 0.3 | share of requests drawn for an audit after probation |
| `--ban` | 600 s | a cheater loses its score and 10 minutes of work |
| `TOL_HIDDEN`, `TOL_TOP1_GAP`, `TOL_LOGIT`, `TOL_LOGIT_MEDIAN` | 8 %, 0.5, 2.0, 0.6 | between the honest worst case and the mildest cheat (§2) |

## 5. Limits we know of (next steps)

- **The validator audits with its own CPU.** Auditing capacity grows with validator hardware, not
  with the network. Designed next: auditor miners that replay other miners' shards. Each verdict is
  cross-checked, so auditors need no trust.
- **Standby devices earn nothing.** A device the planner does not need waits on standby. Designed: a
  coverage term that pays for holding layers that are scarce, so that small devices always have a
  place.
- **Each validator runs its own audits.** With several validators, Yuma consensus combines their
  weights. Validators do not share audit verdicts yet.
- **Planned before testnet:** a red-team review of this mechanism (roadmap, holiday break), with
  one test per defense.
