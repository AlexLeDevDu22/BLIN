title: Receipts
description: The signed receipt of each answer of BLIN: which weights, which machines, which layers were computed again, and how to check all of it yourself.
---
# Receipts

Each answer has a receipt, signed by the validator. Its address is the `id` of the answer:

```sh
curl https://blin.garinio.com/v1/receipts/chatcmpl-...
```

It is as hard to guess as a password, and it holds nothing of your text, only its digest.

<span class="tag">Next</span> The test network gives them from the next update of its validator. Until then, [the answer of a giant](/docs/verify/) has its own, that you can check in your browser.

## Ask for a check

Add `"check": true` to a request. Once the answer is written, the validator draws one layer of every machine that worked on it, computes it again on your own text, and writes the verdict on the receipt.

{{ code(curl="""curl https://blin.garinio.com/v1/chat/completions \\
  -H 'content-type: application/json' \\
  -d '{
    "model": "qwen3.5-0.8b",
    "check": true,
    "messages": [{"role": "user", "content": "Why is the sky blue?"}]
  }'""", python="""answer = blin.chat.completions.create(
    model="qwen3.5-0.8b",
    messages=[{"role": "user", "content": "Why is the sky blue?"}],
    extra_body={"check": True},
)
print(answer.id)  # the receipt: https://blin.garinio.com/v1/receipts/<id>""") }}

A machine that fails is banned, and the answer is free. To pass brings it nothing: whoever asks chooses the text and the moment, and could be its friend.

## What it says

| Field | |
|---|---|
| `status` | `answering`, `answered`, `checking`, `checked` |
| `weights`, `weights_sha256` | The file on Hugging Face, and its digest |
| `question_sha256`, `answer_sha256` | The digests of what you sent in `messages`, and of the text you got |
| `tokens` | Read and written |
| `machines` | For each: its number on the subnet, its key, its layers, the audits it passed and failed, and the `check` |
| `check.verdict` | `waiting`, `pass`, `doubt`, `fail`, `not shown` |
| `check.layers`, `check.work_sha256` | The layer that was computed again, and the digest of the work |
| `paid` | What the answer cost, [if you pay](/docs/api/payment/) |
| `network`, `netuid`, `block` | Where, and when |
| `validator`, `signature` | Who signs all of this: sr25519, over the other fields in JSON, keys in order, without spaces |

`GET /v1/receipts/{id}/0` gives what the first machine received and answered for the layer that was checked: enough to compute it yourself.

## Check it on your own computer

```sh
git clone https://github.com/AlexLeDevDu22/BLIN && cd BLIN
uv sync && scripts/build_engine.sh                        # once, a few minutes
uv run python scripts/receipt.py "Why is the sky blue?"
```

This program asks a question, then believes nobody. It checks the digests and the signature, reads on the chain that the signer is a validator, compares the weights with its own copy of the model, and computes the layers again.

With `--light`, it checks everything but the computing, and needs neither the engine nor the model.

`--save folder` keeps an answer with its receipt and the work of its machines, and `--file folder` checks it later, on any computer. Of a model that your computer could never hold, it downloads only the layers that it computes: [try it with the answer of a giant](/docs/verify/).
