# The models that BLIN can serve

**259 of the 300 most downloaded open models that write text have an architecture that BLIN cuts: 85% of their downloads.**

Counted on 29 December 2026 by `scripts/models.py`, from the public list of [Hugging Face](https://huggingface.co/models?pipeline_tag=text-generation&sort=downloads)
(text generation, and text with images, of which BLIN serves the text; downloads of 30 days).

BLIN has no list of models. The engine reads the graph of a model and finds by itself where it can be cut and what must travel, so a new model works once
llama.cpp, which computes the layers, knows it. To serve one, a validator names its file, and each machine downloads only its own layers:

```sh
python -m blin.validator --model owner/repository/file.gguf
```

| Family | Made by | Among the 300 | Downloads | Largest, parameters |
|---|---|---:|---:|---:|
| Qwen 4, Qwen 3.8 | Alibaba | 37 | 171.7 million | 177 billion |
| Qwen 3.5 to 3.8, dense | Alibaba | 67 | 116.4 million | 35 billion |
| Qwen 3 | Alibaba | 20 | 52.7 million | 33 billion |
| Gemma 4 (26B, 31B) | Google | 14 | 43.7 million | 31 billion |
| Qwen 3.5, mixture of experts | Alibaba | 24 | 34.3 million | 403 billion |
| GPT-2 | OpenAI | 5 | 29.5 million | 1 billion |
| Qwen 2 and 2.5, DeepSeek R1 Distill | Alibaba, DeepSeek | 16 | 23.9 million | 33 billion |
| Llama 2 and 3, Mistral, Yi | Meta, Mistral AI, 01.AI | 11 | 16.9 million | 34 billion |
| Muse Glimmer | Meta | 7 | 16.2 million | 30 billion |
| DeepSeek V3.2 | DeepSeek | 1 | 12.9 million | 685 billion |
| Qwen 3 VL (text) | Alibaba | 7 | 10.1 million | 9 billion |
| DeepSeek V2, V3 and R1 | DeepSeek | 5 | 8.9 million | 684 billion |
| gpt-oss | OpenAI | 5 | 8.4 million | 117 billion |
| Qwen 3, mixture of experts | Alibaba | 6 | 6.8 million | 31 billion |
| Qwen 2.5 VL (text) | Alibaba | 3 | 5.0 million | 8 billion |
| DeepSeek V4.1 | DeepSeek | 4 | 4.9 million | 763 billion |
| LFM 2.5, mixture of experts | Liquid AI | 3 | 4.3 million | 24 billion |
| GLM 5.3 Flash | Z.ai | 3 | 3.7 million | 321 billion |
| Mistral 5 | Mistral AI | 3 | 3.3 million | 95 billion |
| GLM 5.2 and 5.3 | Z.ai | 3 | 2.3 million | 753 billion |
| Gemma 3 | Google | 2 | 1.8 million | 4 billion |
| Nemotron 3 | NVIDIA | 2 | 1.3 million | 124 billion |
| BLOOM | BigScience | 1 | 1.0 million | 1 billion |
| LFM 2.5 | Liquid AI | 1 | 0.8 million | 1 billion |
| Gemma 2 | Google | 1 | 0.8 million | 9 billion |
| Mistral Large 4 | Mistral AI | 1 | 0.8 million | |
| Phi 3 and 4 | Microsoft | 1 | 0.7 million | 4 billion |
| Ergo | Amazon | 1 | 0.6 million | 1,106 billion |

The largest open models are in [GIANTS.md](GIANTS.md): Kimi K3.1 Pro (2.78 trillion parameters), DeepSeek V4 Pro (1.6 trillion), GLM 5.3, DeepSeek V4.1 Flash.

**109 more architectures** are cut the same way: afmoe, apertus, arcee, arctic, baichuan, bailingmoe, bailingmoe2, bailingmoe3, beam, bienenelfe1, chatglm, clover_moe, codeshell, cogvlm, cohere2, cohere2moe, command-r, dbrx, deci, deepseek, domynedge, dots1, dots3note, ernie4_5, ernie4_5-moe, exaone, exaone-moe, exaone4, falcon, falcon-h1, flint, gemma, glm4, glm4moe, gptneox, granite, granite_swa, granitehybrid, granitemoe, grok, grovemoe, hunyuan-dense, hunyuan-moe, hunyuan_vl, hy_v3, hy_v4, hy_v4_flash, inkling2, internlm2, jais, jais2, jamba, k2-horizon, kimi-linear, laguna, lfm3, limite, maincoder, maion-coder, mamba, mamba2, maple, mellum, mimo2, minicpm, minicpm3, minicpm5_moe, minimax-01, mistral3, mistral4, moshi, mpt, muse-spark, nanbeige, nemotron, nemotron_h_moe, olmo, olmo2, olmoe, openelm, orion, paddleocr, pangu-embedded, phi2, phimoe, plamo, plamo2, plamo3, pockettts, qwen, qwen2moe, qwen3next, qwen3tts, qwen3vlmoe, raon1, refact, ricursive, seed_oss, smallthinker, smollm3, spark2_5, stablelm, starcoder, starcoder2, talkie, xing4_0, xverse, zaya1, zonos3.

## What this means, exactly

- **Checked:** for each of these 143 architectures, a tiny model with the exact structure and random weights, cut everywhere it can be, answers the same as in one piece, to the
  last bit (`tests/test_architectures.py`, 40 s). The largest ones also go through the router and the audits.
- **Served with its real weights so far:** Qwen3.5-0.8B, on the testnet; off the chain, on processors, DeepSeek V4 Flash (291 billion
  parameters, cut in 14: [MEASURES.md](MEASURES.md) §19) and Qwen3.5 35B. The others are ready, not yet tried whole with theirs.
- **What it takes:** a file in the GGUF format. The makers or the community publish one for most models. Copies in other formats (MLX, NVFP4) are counted here with their architecture.
- **The 41 others:** models whose page gives no architecture, those that came out after our version of llama.cpp, models that do not write word after word, and the two small Gemma 4
  made for phones, whose layers all read one another and which one phone holds anyway. The most frequent: no architecture given (10), gemma4 (7), inkling2_loop (6), strata-ple (4), dflash (3).
