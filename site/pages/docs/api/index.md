title: API overview
description: BLIN speaks the format of OpenAI's API. The address, the routes, and what this network does not follow.
---
# API overview

BLIN speaks the format of OpenAI's API. Any program that lets you choose the address of the model can use it.

| | |
|---|---|
| **Address** | `https://blin.garinio.com/v1` |
| **Key** | None. If your program wants one, write `none` |
| **Format** | JSON, UTF-8, requests up to 1 MiB |

Every validator serves the same API, at its own address.

## Routes

| Route | What it does |
|---|---|
| `GET /v1/models` | [The models](/docs/api/models/), awake and asleep |
| `POST /v1/chat/completions` | [An answer](/docs/api/chat/), at once or word by word |
| `POST /v1/systemone` | [A decision](/docs/api/decisions/): which option, how likely |
| `GET /v1/receipts/{id}` | <span class="tag">Next</span> [The signed receipt](/docs/api/receipts/) of an answer |
| `GET /v1/service.json` | <span class="tag">Next</span> [What is for sale here](/docs/api/payment/), in Bittensor's format |
| `GET /v1/balance?hotkey=...` | <span class="tag">Next</span> What a paying customer has left |

## What it is made for

Text in, text out. The network reads and writes text only, and a request holds 1,024 tokens, its question and its answer together.

These fields would change the answer in a way that the network cannot follow. It refuses them with an error instead of ignoring them: `tools`, `functions`, `response_format`, `logprobs`, `logit_bias`, `frequency_penalty`, `presence_penalty`, `audio`, `web_search_options`, and `n` above 1. Any other unknown field is ignored.

## Tools that already work

Anything built on OpenAI's libraries reads two variables:

```sh
export OPENAI_BASE_URL=https://blin.garinio.com/v1
export OPENAI_API_KEY=none
```
