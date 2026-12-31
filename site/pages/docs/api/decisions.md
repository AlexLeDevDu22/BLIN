title: Decisions
description: POST /v1/systemone on BLIN: ask a question whose answer is a choice, a level, or a yes or no, and get a probability for each option.
---
# Decisions

`POST /v1/systemone` asks a question whose answer is a choice. The model reads the text once and writes nothing, so it is fast even on a long line.

{{ code(curl=DECIDE) }}

```json
{{ DECIDED }}
```

## Request

| Name | |
|---|---|
| `state` | The text to judge, or any JSON |
| `questions` | One to eight questions, each under a name of your choice |
| `model` | Optional. The model of this address by default |

Each question has a `type`, its `instructions`, and its `criteria`:

| Type | Criteria | For |
|---|---|---|
| `choice` | 2 to 10 named options, each with what it means | A route, a category |
| `score` | A list of 2 to 10 levels, from low to high | An urgency, a risk |
| `noul` | Nothing, or what `true` and `false` mean | A yes or a no |

## Answer

| Field | |
|---|---|
| `choice` | The likeliest option |
| `score` | The mean of the levels, by their probability |
| `noul` | How likely a yes is, from 0 to 1 |
| `probabilities` | How likely each option is. They add up to 1 |
| `confidence` | From 0, when all options look alike, to 1 |
| `label_mass` | How likely the model found your options in all, before we made them add up to 1. When it is low, rewrite the instructions |

It is the format of TypeSafe's API, which llama.cpp and vLLM speak too.
