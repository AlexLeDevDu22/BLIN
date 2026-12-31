# Who needs to know which model answered

You give an API the name of a model, and it gives you text back. Nothing says which model wrote it, nor with which weights. Read and measured on 31 December 2026.

## It happens, and it does not show

- **Between providers.** 11 of 31 endpoints of commercial providers did not give the answers of the Llama weights that Meta published ([Gao, Liang and Guestrin, ICLR 2025](https://arxiv.org/abs/2410.20247v2)).
- **The customer sees nothing.** We asked 600 questions about invoices, e-mails and complaints to Qwen3.5-0.8B, then to lighter copies of it under the same name ([MEASURES.md](MEASURES.md) §12):

| What answers | Weights | Right answers | Answers that changed | Passes one check of one layer |
|---|---:|---:|---:|---:|
| **the model that is sold**, 8 bits | 834 MB | 95.2 % | | 100 % |
| the same, on another chip | 834 MB | 95.2 % | 1.0 % | 100 % |
| 6 bits | 647 MB | 94.3 % | 1.2 % | **0.8 %** |
| 4 bits | 547 MB | 99.7 % | 5.3 % | **0.2 %** |
| 3 bits | 481 MB | 85.8 % | 13.0 % | **0.2 %** |

Someone who looks at the answers cannot tell 6 bits from an honest machine with another chip, and here 4 bits even look better. One layer computed again tells them apart.

## Subnets ask every day

138 subnets of the main chain give an address there. We could read the code of 120, and 36 name the API of an AI (`scripts/demand.py`). We read these lines one by one. Six subnets **score or judge their miners with an open
model that somebody else runs**:

| Subnet | What for | Models | Through |
|---|---|---|---|
| [11 TrajectoryRL](https://github.com/trajectoryRL/trajectoryRL/blob/ce7313ce9e95e88f05ef05787517a41658212c3e/trajectoryrl/utils/config.py#L11-L28) | the agent under test, and its judge | Qwen3.8 27B, GLM 5.2 | Engy |
| [15 ORO](https://github.com/ORO-AI/oro/blob/6b63d706dbac84f74a270eea485ab93b7ec85afc/docker/proxy/validate_model.js#L179-L186) | reads what an agent disclosed | gpt-oss 120B, Gemma 4 31B, Llama 4 Maverick | OpenRouter |
| [67 Harnyx](https://github.com/harnyx/harnyx/blob/26f165b4db1a5d2bdaa4ed6fa0edb8f0d1dbfd5a/validator/src/harnyx_validator/runtime/bootstrap.py#L155-L175) | scores, looks for copies | Gemma 4 31B, Qwen3.6 27B, then DeepSeek V4.1 Flash, GLM 5.2, Kimi K3 | Chutes |
| [69 Herald](https://github.com/HeraldMedia/herald/blob/28b4a992001b062e2d58d33ad1465940005600e5/herald/validator/clients/ChuteClient.py#L22-L24) | evaluates briefs | Qwen3 32B | Chutes, [OpenRouter](https://github.com/HeraldMedia/herald/blob/28b4a992001b062e2d58d33ad1465940005600e5/herald/validator/clients/OpenRouterClient.py#L20-L22) |
| [100 Cortex](https://github.com/CortexLM/cortex/blob/008610a142f62c113faede035ad5b3706a977ddd/src/cortex/rlm/offer.py#L20-L26) | judges | DeepSeek V4.1 Flash, in its [example](https://github.com/CortexLM/cortex/blob/008610a142f62c113faede035ad5b3706a977ddd/deploy/env/proof-vm-host.toml.example#L27-L31) | OpenRouter |
| [111 Claims](https://github.com/DeSciClaims/Claims/blob/3ec3c284bd6f6dc49edab63c20210d162c56f83f/competition/provisional_judges.py#L21-L29) | two pairs of judges and a tie-break | Qwen3 32B, gpt-oss 120B, DeepSeek V3.2, Llama 4 Maverick, Qwen3 235B | OpenRouter |

Six more use one for something else: [Pareton](https://github.com/Pareton-ai/pareton/blob/9745a76037b843707fb561ca94e753b86ece2a08/config.py#L369-L372) (10) to review code,
[Gradients](https://github.com/gradients-ai/G.O.D/blob/aa46fd1203c95b2b8006713a34a6bf91918bf075/validator/tasks/synthetics/constants.py#L21) (56) to write its tasks,
[Bitsec](https://github.com/Bitsec-AI/sandbox/blob/4a45339260bee0aac30b9d5aafe323b08995d3aa/validator/proxy/chutes_client.py#L11-L15) (60),
[Ridges](https://github.com/ridgesai/ridges/blob/0dbb41169fbb2555c7abe2c08c48fb6b9c968d80/miners/inference_client.py#L11) (62) and
[NeverPlayAlone](https://github.com/neverplayalone/neverplayalone_subnet/blob/257c81af54c0fe4c1675e4b3022cfb957ab5d95f/docker/proxy/model_pairs.json) (98) for the agents of their miners,
[Sentinel](https://github.com/Ayoshiss/sentinel-subnet/blob/09e174be531d101958298500f6ab786df78379e3/sentinel/mcp/tools/chat.py#L20-L30) (78) to chat.

**They already work around it.** TrajectoryRL locks the model and the endpoint in the code of all its validators, without which their scores could not be compared. ORO pins each model to named providers, down to the
precision of their weights. Claims freezes its judges for a whole round. Cortex signs the configuration of its own. All this says which model is *asked*, not which one *answers*. Harnyx and Sentinel go further and ask for machines with a
sealed processor (TEE), which prove the program they run: it takes servers that have one.

## What BLIN gives them

- **A receipt for each answer**, signed by the validator: the exact file of the weights, the machines, and with `"check": true` one layer of each machine computed again on this very text. A validator keeps it with its scores, and anybody can check it later.
- **On any card.** The proof is a computation, not a processor: the owner of one card can answer.
- **The same API.** The address changes, and nothing else.
- **They pay on the chain**, in gamma, with the key they already have. A subnet can even set aside [a share of its emission](https://www.bittensor.com/docs/concepts/emission-weights) for the gamma of another one ([ECONOMY.md](ECONOMY.md)).

None of these teams is a customer, and we have not talked to them yet. They are those we go to see first.

## What this count does not say

It reads the code that is published, up to 360 files for each repository, and the values that it has by default: what a validator really runs may differ. What these subnets spend is not public.
