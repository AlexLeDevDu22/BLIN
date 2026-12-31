title: API keys, planned
description: The hosted access that BLIN prepares: one key, a price per token, the same address. What it will do, and what you can use today.
---
# API keys <span class="tag">Planned</span>

Today the test address is open, free and limited. The next step is an access for teams who need more: **one key, a price per token, the same API**. This page says how we plan it. Nothing here is on sale yet.

## Why a key

- **Limits that fit your work.** They follow your key instead of your address, so a job of a hundred thousand documents is welcome.
- **One bill, whatever the model.** You pay for the tokens read and written, at the price of each model.
- **Work that can wait, for less.** A job sent for tomorrow fills the hours when lines have free places.

## How a program will use it

The change is one line:

{{ code(python='''from openai import OpenAI

blin = OpenAI(
    base_url="https://blin.garinio.com/v1",
    api_key="YOUR_KEY",  # planned; today, "none"
)''', js='''import OpenAI from "openai";

const blin = new OpenAI({
  baseURL: "https://blin.garinio.com/v1",
  apiKey: "YOUR_KEY",  // planned; today, "none"
});''') }}

## Where the money goes

| | |
|---|---|
| Most of it | To the machines that computed, by layers held and words written |
| A part | To the validator that served you and checked the work |

You will pay in dollars or on chain.

## What works today

- **The open address**, for trials: [quickstart](/docs/quickstart/).
- **A miner's key.** Who lends a machine may use the model it serves. While `blin` runs, `blin --key` prints an address and a key: two tokens computed and checked give the right to one.

## Tell us what you need

A model, a volume, a deadline: [open an issue on GitHub]({{ GITHUB }}/issues). What you write there is public.
