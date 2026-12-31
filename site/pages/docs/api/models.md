title: Models
description: GET /v1/models on BLIN: which models are awake, and how much memory the others wait for.
---
# Models

```sh
curl https://blin.garinio.com/v1/models
```

```json
{"object": "list", "data": [
  {"id": "qwen3.5-0.8b", "object": "model", "owned_by": "blin", "status": "awake"},
  {"id": "gpt-oss-120b", "object": "model", "owned_by": "blin", "status": "asleep", "wakes_at_gib": 79}
]}
```

## The nine names

| `model` | Parameters | Wakes up with |
|---|---:|---:|
| `kimi-k3.1-pro` | 2.78 trillion | 883 GiB |
| `deepseek-v4-pro` | 1.6 trillion | 1,042 GiB |
| `glm-5.3` | 753 billion | 570 GiB |
| `deepseek-v4.1-flash` | 748 billion | 366 GiB |
| `qwen3.5-397b` | 397 billion | 302 GiB |
| `deepseek-v4-flash` | 291 billion | 194 GiB |
| `gpt-oss-120b` | 117 billion | 79 GiB |
| `qwen3.5-35b` | 35 billion | 29 GiB |
| `qwen3.5-0.8b` | 0.8 billion | always awake |

## Awake and asleep

- **`awake`**: ask it now.
- **`asleep`**: it wakes up by itself once machines with `wakes_at_gib` of memory are free for it. Asking for it counts as a wish: models that people want wake up first. Until then the network answers 503.

The address stays the same. If a model runs on another relay, you receive a redirection (307), which most libraries follow.

A validator can also serve [any other open model](/docs/validator/#another-model).
