# Five ideas we looked into, and what we decided

Each one was studied in December 2026, with one question: does it help BLIN run the largest open models, now? Two are built.
Sources were read on 23 December 2026.

| Idea | Verdict |
|---|---|
| Answers that are a choice (yes or no, A or B), read in one pass | **Built**: `POST /v1/systemone` |
| Miners use the network in return for what they computed | **Built**, as a right. It is never sold |
| Hide the question and the answer from the miners | **Not now.** We say that machines can read them, and prepare lines that a client chooses |
| Train models, block by block | **No.** The bridge we see is to produce answers for reinforcement learning |
| A miner for Android | **No.** One layer of a giant is 14 to 17 GB; an app in the background gets 4 |

## 1. Answers that are a choice

**The idea.** Models such as [Jev](https://typesafe.ai/blog/introducing-system-one-models-and-jev) (TypeSafe AI, September 2026)
write nothing: they read a text and say how likely each choice is. Reading is all they cost: $0.042 per million tokens, and the
answer is free ([prices](https://docs.typesafe.ai/models.md)).

**What we found.** Any language model can do it: read the question once, then compare the scores of the words "A", "B", "yes",
"no". For a model cut into a line this is the best case. A written answer crosses the line once for every few words, a choice
crosses it **once**.

**What we built.** `POST /v1/systemone`, in Jev's format: `choice`, `score` and yes/no questions, 2 to 10 options, up to 8
questions about one text. Measured with Qwen3.5-0.8B cut in three, on one computer: about 240 ms for a decision, 1.26 s to
write 64 tokens; the same 12 choices as the model in one piece, 11 of them right. Miners are paid for the reading, which they
are not for a normal answer ([INCENTIVE.md](INCENTIVE.md)). Not done yet: the same measure on a giant.

**What we do not say.** That we are cheaper. Small models that fit on one card sell this for a few cents per million tokens. A
giant earns its place when the choice needs knowledge.

## 2. Miners spend what they computed

**The idea.** A miner who computed X tokens may ask the network X tokens' worth of questions, or a part of it. Perhaps it may
sell them.

**What we built.** A right to **half** of the tokens it computed and that passed an audit; what is not used fades over a week
(`blin --key` gives the key). The machine must be online. Its questions only take the place of the tests that
the validator would have sent: they never make a user wait, and they change nobody's pay.

**Why half?** At one for one, the promise breaks as soon as paying users fill half of the network. At one half it holds until
they fill two thirds.

**Why never sold?** The worry in the idea was right: tokens for sale would compete with our own service, at the price of
electricity. A miner already has something to sell, the alpha it is paid. And the chain has its own way to pay a subnet with
alpha: [gamma](https://www.bittensor.com/docs/guides/gamma), a credit made by burning alpha, one per dollar, which can never be
turned back. It is the natural way to pay when BLIN has paying clients.

## 3. Hide the question and the answer from the miners

**The idea.** Encrypt from end to end, so that only the user and the AI can read, thanks to the secure enclaves (TEE) of some chips.

**What we found.** It is possible, but not on the machines BLIN is made for.

- NVIDIA's list of [cards that can do it](https://docs.nvidia.com/datacenter/cloud-native/confidential-containers/latest/supported-platforms.html)
  holds server cards only: H100, H200, B200, B300 and RTX PRO 6000 BSE. No workstation or gaming card is on it, and the
  [DGX Spark cannot](https://forums.developer.nvidia.com/t/confidential-computing-support-for-dgx-spark-gb10/347945).
- Sending "only numbers" from layer to layer does not hide the text. One machine of a line can
  [find back 87 to 93 % of the words](https://arxiv.org/html/2503.09022) from what passes through it.

**What we did.** The interface and the documents say that machines can read. No machine is told who asks. The questions of others
no longer appear on the public status page. Machines encrypt what they hand to each other, which stops those who listen on the
way, not the machines.

**What we prepare.** A client who needs secrecy will choose the machines of its line: its own, or attested server cards in
verified data centres. The encrypted channel between neighbours is there already. Such a line must be paid by its client and
never by the subnet, because the validator cannot check what it cannot read.

## 4. Train models, block by block

**The idea.** With [DiffusionBlocks](https://arxiv.org/abs/2506.14202) (Sakana AI), each block of a model learns alone: one machine,
one block, nothing to send to the others.

**What we found.** The idea is beautiful and the worry noted with it, "too many blocks and quality falls", is confirmed by the
authors' own table (images from ImageNet, lower is better):

| Blocks | 1 (normal training) | 2 | 3 | 4 | 6 |
|---|---|---|---|---|---|
| FID | 12.09 | 9.90 | 11.11 | 11.90 | 14.43 |

So a model is cut for four machines or so, not for thousands. The models tried have 12 to 24 layers, the
[published code](https://github.com/SakanaAI/DiffusionBlocks) covers image classification, and turning an existing large model into
one of these is left for later. It would not help to run Kimi, DeepSeek or GLM.

**The bridge we keep.** Reinforcement learning spends most of its compute on *producing answers*, not on learning from them: about
four times more in [INTELLECT-2](https://arxiv.org/html/2505.07291). Producing answers with a large model is what our lines do.
A team that trains could become a client. Nothing to build now.

## 5. A miner for Android

**What we found.** Lines are cut by layers, and one layer weighs 14 GB (DeepSeek V4 Pro) to 17 GB (Kimi K3.1 Pro). On a phone with
12 GB of memory, [Android 17 gives an app](https://source.android.com/docs/core/perf/memory-limiter) 4 GiB in the background and 8 on
screen. A phone cannot hold even one.

**What we keep.** A phone is a good place to use the network and to follow one's machines, and a web page does that on any phone.
We would look again if small models that only choose (idea 1) became a product: they fit on a phone whole, without a line.
