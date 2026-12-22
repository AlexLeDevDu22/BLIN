# How to split a model across devices on the internet

BLIN splits a model by layers (pipeline). Other ways exist: tensor parallelism, expert parallelism
for mixture-of-experts (MoE) models, speculative decoding on top. This page compares them with
BLIN's measurements and a cost model ([scripts/split_cost.py](../scripts/split_cost.py)), and says
which to use when. Written on 18 December 2026, with the small devices of our tests; [GIANTS.md](GIANTS.md) applies the
same physics to big machines and to the largest open models.

## What a generated token costs

When a model generates, each device reads every weight it holds once per token: its time is
(bytes it holds) / (its memory bandwidth). Between devices travels one hidden state per token:
hidden size × 2 bytes, 2 KB for Qwen3.5-0.8B, 16 KB for a 70B. At these sizes **the bandwidth of the
link does not matter; the number of times a token waits for the network does.** One wait costs:

| Link | One wait | Source |
|---|---:|---|
| Internet, through the validator (testnet, Cloudflare tunnel) | 34 to 48 ms | validator log, 18 Dec. |
| Internet, through an SSH tunnel (stage 1) | 17 ms | MEASURES.md §5 |
| Same machine | 0.3 ms | MEASURES.md §5 |

Measured compute per layer of Qwen3.5-0.8B Q8_0 on the testnet: Mac M5 0.5 to 1.5 ms, iPhone 15
1 to 2.4 ms, Raspberry Pi 5 2.5 ms. Today's line (iPhone 13 layers, Pi 1, Mac 10 and the output) spends
about 30 ms computing and 120 ms waiting: **80 % of a token's time is the network.**

## The ways to split

| Way | Waits per token | Splits the compute of one token | Memory per device |
|---|---|---|---|
| **Pipeline** (layers), BLIN today | one per device | no: devices take turns | its layers |
| **Tensor** (a slice of every layer) | two per layer (all-reduce) | yes: all compute at once | a slice of everything |
| **Experts** (MoE, experts spread out) | two per MoE layer (all-to-all) | yes | its experts |
| **Speculation** (on top of any) | the same, shared by τ tokens | – | + a small draft model |

A pipeline waits once per device (3 to 16 waits); tensor and expert parallelism wait at every layer
(120 to 160 waits for a 60 to 80 layer model). Speculation: a small model guesses the next tokens,
the big one checks them all in one pass (checking 4 tokens costs about as much as generating 1, since
the weights are read once), and keeps τ of them, 2.8 to 3.5 with trained drafts in published results.

## The numbers

Seconds per generated token, one request (`uv run python scripts/split_cost.py`). Llama 3.3 70B,
4-bit (40 GB):

| Devices | Link | Pipeline | Pipeline + speculation | Tensor |
|---|---|---:|---:|---:|
| 8 Raspberry Pi 5 | internet, via validator | 5.32 | **1.96** | 7.03 |
| 8 Raspberry Pi 5 | Ethernet, same home | 5.00 | 1.85 | **0.67** |
| 4 MacBook Air M5 | internet, via validator | 0.56 | **0.22** | 6.50 |
| 4 MacBook Air M5 | home Wi-Fi | 0.41 | **0.16** | 0.58 |
| 2 Macs, 2 iPhones, 4 Pis | internet, via validator | 1.45 | **0.55** | 6.54 |

Qwen3.5-397B-A17B, a MoE (220 GB held, 9.6 GB read per token), 16 MacBooks:

| Link | Pipeline | Pipeline + speculation | Tensor or experts |
|---|---:|---:|---:|
| internet, via validator | 0.74 | **0.28** | 4.81 |
| internet, direct between devices | 0.42 | **0.16** | 2.41 |
| Ethernet | 0.10 | 0.05 | **0.04** |

Check against the real world: the model gives 0.67 s per token for 70B on 8 Pis in tensor parallelism
over Ethernet; distributed-llama measured about 1.2 s (0.85 tokens/s) on such a Pi cluster.

**Read:**
1. **Over the internet, the pipeline wins, by 5 to 12×.** Tensor and expert parallelism pay the
   network at every layer.
2. **Speculation divides the pipeline's time by about 2.7**, everywhere. It is the largest gain
   available on the internet.
3. **Tensor parallelism wins on a local link, for slow devices and big layers.** Rule: splitting a
   layer over p devices pays when its compute time × (1 − 1/p) exceeds 2 waits. A 70B layer on a Pi
   takes ~60 ms: tensor parallelism pays even on Wi-Fi (3 ms). The same layer on a Mac takes ~5 ms:
   it needs Ethernet. A layer of Qwen3.5-0.8B (1 to 3 ms) never pays.
4. **For a MoE, the pipeline is still right, and cheap in compute**: a token reads 4 % of the weights.
   Memory decides how many devices a line needs, not speed. Expert parallelism has the same problem
   as tensor parallelism on the internet: two waits per layer.
5. **Many requests at once hide the waits.** With enough requests in flight, a pipeline's throughput
   is one token per slowest stage, whatever the network: the subnet as a whole is not slowed by the
   internet; one person's answer is. Latency is what the levers above fix.

## Prompts: there, bytes do count

A prompt is computed in one pass: its hidden states for all its tokens travel at once. 2,000 tokens of
a 70B are 33 MB per hop: 13 s on a 20 Mb/s home upload, 0.9 s on 300 Mb/s fibre.

**Measured on Qwen3.5-0.8B: sending hidden states in 8 bits costs almost nothing.** Against the
float32 reference, next-token prediction on a 304-token text, Q8_0 weights:

| Wire | Bytes per token | Same next token | KL divergence |
|---|---:|---:|---:|
| float16 | 2,048 | 99.0 to 99.3 % | 5.1e-4 |
| int8, one scale per token | 1,028 | 98.0 to 99.0 % | 6.3e-4 to 8.9e-4 |
| **int8, one scale per 64 values** | 1,088 | 99.0 to 99.3 % | **5.2e-4 to 5.7e-4** |

(cuts after layers 4, 12 and 20; for scale, 4-bit weights cost a KL of 0.11.) Half the bytes, the same
quality. The prompt can also flow in chunks, so that the second device starts on the first chunk while
the first device sends the next: the transfer of a long prompt is then paid about once, not per hop.
**Both are in the code since 18 December** (one scale for 32 values): [PERFORMANCE.md](PERFORMANCE.md).

## Other ideas, judged

| Idea | Verdict |
|---|---|
| **Direct routing between devices**, the validator checking by sampling | Halves the network time of long lines (16 devices: 0.74 → 0.42 s). Needs NAT traversal and a new audit design: later stage. |
| **Fewest devices per line** when latency matters | The planner already counts the measured cost of a hop; it can prefer short lines for interactive requests and long ones for batch work. |
| **Output head on the fastest device** | Done (stage 1: the chain was 31 % faster). |
| **Local groups**: devices of one home form one stage, tensor parallel inside, pipeline between homes | The optimum when several devices share a LAN (rule 3 above). |
| **Prompt lookup** (drafting from the prompt, no model) | Speculation without a draft model; pays on summaries, code edits, extraction. The only speculation for the 0.8B, which has no smaller sibling. |
| **Sequence / context parallelism** | For very long prompts on fast links only. Not now. |
| **Early exit, layer skipping** | Changes the answers: breaks the audit by replay. No. |

## What BLIN should do

In order of gain on the internet:
1. **Speculative decoding on the pipeline** (×2.7). The draft runs next to the validator or on the
   first device; for the Qwen3.5 family, **Qwen3.5-0.8B, the model the subnet runs today, is the natural
   draft** of the 27B and the 397B (same tokenizer). Audits stay valid: the big model's output is
   unchanged by speculation.
2. **int8 hidden states, one scale per 64 values** (measured: half the bytes, no loss), and chunked
   prompts: makes long prompts work on home uploads.
3. **Latency-aware planning**: short lines and close devices for interactive requests.
4. **Local groups with tensor parallelism**, for devices on one LAN, when the subnet serves 27B+ models.
5. **Direct routing between devices**, once audits by sampling are designed.

Tensor and expert parallelism over the internet: no.

**State on 19 December:** 1 (with the draft head that ships with the model) and 2 are in the code. 3 became the choice
of the line, by the time it needs to end the answer, and of a relay near its devices: in a star, the order of the devices
changes nothing. The others are for later ([OPTIMIZATIONS.md](OPTIMIZATIONS.md)).

## Sources

- Petals, pipeline over the internet: [arXiv 2209.01188](https://arxiv.org/abs/2209.01188), [arXiv 2312.08361](https://arxiv.org/abs/2312.08361)
- TPI-LLM, tensor parallelism on edge devices on a local network: [arXiv 2410.00531](https://arxiv.org/abs/2410.00531)
- All-reduce as the cost of tensor parallelism across nodes: [arXiv 2511.09557](https://arxiv.org/abs/2511.09557)
- MoE all-to-all cost: [Speculative MoE, arXiv 2503.04398](https://arxiv.org/abs/2503.04398)
- Speculation on a pipeline across edge devices: [FlowSpec, arXiv 2507.02620](https://arxiv.org/abs/2507.02620), [arXiv 2510.11331](https://arxiv.org/abs/2510.11331)
- Acceptance lengths of drafts: [EAGLE-3, arXiv 2503.01840](https://arxiv.org/abs/2503.01840)
- 70B on a Raspberry Pi cluster with distributed-llama: [Jeff Geerling](https://www.jeffgeerling.com/blog/2025/i-regret-building-3000-pi-ai-cluster/), [distributed-llama](https://github.com/b4rtaz/distributed-llama)
