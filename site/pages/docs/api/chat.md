title: Chat completions
description: POST /v1/chat/completions on BLIN: parameters, answer, streaming.
---
# Chat completions

`POST /v1/chat/completions` writes the next message of a conversation.

{{ code(**ASK) }}

## Parameters

| Name | Type | |
|---|---|---|
| `model` | string | **Required.** A name of [`/v1/models`](/docs/api/models/) |
| `messages` | list | **Required.** Each has a `role` (`system`, `developer`, `user`, `assistant`) and a `content`: a string, or a list of text parts |
| `max_tokens` | integer | The longest answer. Also `max_completion_tokens` |
| `temperature` | number | 0 takes the likeliest word each time. Higher is more varied |
| `top_p` | number | Draws among the likeliest words that make this share together |
| `seed` | integer | Repeats the same draw |
| `stop` | string or list | Ends the answer before this text |
| `stream` | boolean | Sends the words as they are written |
| `stream_options` | object | `{"include_usage": true}` adds the count of tokens at the end of a stream |
| `check` | boolean | <span class="tag">Next</span> Computes one layer of every machine again for this answer, and writes the verdicts on its [receipt](/docs/api/receipts/) |

The question and the answer hold 1,024 tokens together.

## Answer

| Field | |
|---|---|
| `id` | Its own name, and the address of its [receipt](/docs/api/receipts/) |
| `choices[0].message.content` | The text |
| `choices[0].finish_reason` | `stop` when the model ended by itself, `length` when it reached the limit |
| `usage` | Tokens read and written |
| `usage.prompt_tokens_details.cached_tokens` | Tokens that the line had already read, in an earlier message of the same conversation |

## Stream

With `"stream": true`, the answer comes as events, each a line `data: {...}`, then `data: [DONE]`:

```
data: {"object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"content": "Lis"}, "finish_reason": null}]}

data: {"object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {"content": "bon"}, "finish_reason": null}]}

data: [DONE]
```

One event may hold several words: the line often checks a few guesses in one trip. If you close the connection, the line stops at once.

## Conversations

Send the whole conversation each time, as with OpenAI's API. The line that answered keeps what it has read, and only reads the new words.
