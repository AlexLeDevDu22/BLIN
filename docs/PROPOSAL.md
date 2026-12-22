# BLIN: project proposal

2026 Bittensor Global Hackathon, Track 1 (Build a Subnet), Checkpoint #1. Written on 22 December 2026, after that
checkpoint had closed: it therefore says what already works, and what is still to do.

## 1. The problem and the solution

A large open model does not fit in the devices people own, so inference runs in data centers, on Bittensor too: the
inference subnets of today ask their miners for data-center GPUs. Meanwhile laptops, phones and small computers sit idle.

**BLIN (Bittensor Lightweight Intelligence Network) splits an open-source model by layers across those devices.** Each
one loads only the layers its memory allows; a few of them form a *line* that holds the whole model and answers together
over the internet. Miners are paid for the work a validator has checked, not for the hardware they declare.

The commodity is verified inference of open models. It suits work where cost and throughput matter more than the last
millisecond: correcting, extracting, classifying, agents in the background. There is no paying customer yet.

## 2. Technical architecture

| Part | What it does | State |
|---|---|---|
| Shard engine | llama.cpp with our layer-range patch, or MLX: runs layers `[a, b)` only. The split model gives the same bits as the whole one on the same engine | works |
| Miners | Python client (Linux, macOS) and a native app (iPhone, Mac). They dial out: no port to open | works |
| Validator, relay | Every hop goes through it: it times the devices, keeps what goes in and out, and sends a request to another line when a device disappears | works |
| Planner | Gives each device the layers it computes in the same time as the others, from measured speeds and memory | works |
| Speculation | The model's own MTP head and prompt lookup draft several tokens, the line checks them in one pass | works |
| Regions | One relay per region of 500 devices at most | one region runs, many are simulated |
| Bigger models | The same cut on models that no single device can hold; only Qwen3.5-0.8B has run so far | planned |

Hidden states travel as 8-bit integers, 1,088 bytes per token and per hop. On six simulated devices, nine optimizations
took one user from 9.5 to 27 tokens per second. Details: [ARCHITECTURE.md](ARCHITECTURE.md),
[PERFORMANCE.md](PERFORMANCE.md).

## 3. Bittensor integration

- **Subnet.** BLIN is registered on the Bittensor testnet, NetUID **733**. A MacBook Air, a Raspberry Pi 5 and an
  iPhone 15 have served one model together there.
- **Miners** are hotkeys that hold layers. The test clients make their own key, and the validator registers it.
- **Validators** publish their address on chain, signed by their hotkey. They send requests, record every activation, and
  recompute on their own CPU a request drawn at random among each miner's work.
- **Score.** `work = (layers held, + 16 for the output head) × tokens kept in the answer`, counted only once an audit has
  passed. Scores become weights on chain through commit-reveal.
- **Against cheating.** Three audits in a row, unpaid, before serving users; a failed audit wipes the score and bans the
  miner; pay is linear, so splitting one machine into several identities brings nothing. In our Docker simulation the
  cheating miner is caught and its weight falls to 0.
- **Why Bittensor.** The supply is thousands of devices that nobody controls. It takes an open market that pays strangers
  for work that can be verified, which is what a subnet is.

Known limits: one validator plans the network today, and a subnet has 256 places, so a larger network needs pools of
devices behind one key. Price, attacks and defences, limits: [INCENTIVE.md](INCENTIVE.md).

## 4. Roadmap

| When | What |
|---|---|
| Done, 14–22 December | Layer-split engine, validator, miners, audits, planner, Docker simulation, testnet subnet 733, iPhone, Mac and Linux clients, nine measured optimizations |
| Until early January | The optimizations measured again on the real devices of the testnet |
| 3–8 January | Final incentive mechanism, an automatic test for each defence, OpenAI-compatible API, 24 hours on testnet with moving weights |
| 8–19 January | Installation tested by someone outside the project, pitch deck, final video, submission |
| After | Bigger models, several validators, one relay per region, pools beyond 256 places, privacy of the prompts, external review, then mainnet |

The detailed plan, with its decisions, is in [ROADMAP.md](ROADMAP.md) (in French).
