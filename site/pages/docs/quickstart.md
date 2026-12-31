title: Quickstart
description: Ask BLIN a question in one minute, from your terminal, Python or JavaScript. No key, no account.
---
# Quickstart

One minute, no key and no account.

## Ask a question

{{ code(**ASK) }}

The answer has the format of OpenAI's API:

```json
{
  "id": "chatcmpl-72447e26e6b348c1a71d18c65cb56649",
  "model": "qwen3.5-0.8b",
  "object": "chat.completion",
  "choices": [{
    "index": 0,
    "message": {"role": "assistant", "content": "Lisbon"},
    "finish_reason": "stop"
  }],
  "usage": {"prompt_tokens": 38, "completion_tokens": 3, "total_tokens": 41}
}
```

The Python and JavaScript examples use OpenAI's own libraries: `pip install openai` or `npm install openai`.

## See which models are awake

```sh
curl https://blin.garinio.com/v1/models
```

Each model says `awake` or `asleep`, and how much memory it waits for. Qwen3.5 0.8B is always awake: it is a small model, made for trials, and it makes mistakes. To use another one, change the name in `model`, and nothing else.

## Receive words as they come

Add `"stream": true`, or `stream=True` in Python:

```python
stream = blin.chat.completions.create(
    model="qwen3.5-0.8b",
    messages=[{"role": "user", "content": "Write three lines about the sea."}],
    stream=True,
)
for part in stream:
    print(part.choices[0].delta.content or "", end="", flush=True)
```

## Next

- [Chat completions](/docs/api/chat/): every parameter.
- [Decisions](/docs/api/decisions/): a choice instead of a text, in one pass.
- [Install the client](/docs/machine/): lend your machine to the network.
