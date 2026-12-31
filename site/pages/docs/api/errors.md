title: Errors and limits
description: The limits of each client on BLIN's test network, the errors of the API, and what to do about each.
---
# Errors and limits

## Limits

The test network is shared. Each client, known by its address, has:

| | |
|---|---|
| Answers at the same time | 8 |
| Tokens in one go, questions included | 12,000 |
| Then, given back | 50 per second |
| Tokens of one request, with its answer | 1,024 |
| Size of a request | 1 MiB |

## Errors

They have OpenAI's format:

```json
{"error": {"message": "kimi-k3.1-pro sleeps: it wakes up by itself as soon as 883 GiB of machines are free for it",
           "type": "server_error", "param": null, "code": null}}
```

| Status | Why | What to do |
|---|---|---|
| 307 | This model runs at another address | Follow it. Most libraries do |
| 400 | A field is wrong, or asks for something the network cannot follow | Read the message: it names the field |
| 404 | No model has this name | Take one of [`/v1/models`](/docs/api/models/) |
| 413 | The request is over 1 MiB | Send less text |
| 429 | You reached a limit | Wait for the seconds given in `Retry-After` |
| 503 | The model sleeps, or its line is being made again | Try again after `Retry-After`, or take a model that is awake |

OpenAI's libraries wait and try again by themselves for 429 and 503.
