title: Prices and payment
description: BLIN is free on the test network. Customers pay in gamma, Bittensor's own way: no account, no card, no key.
---
# Prices and payment

The test network is free, [within limits](/docs/api/errors/). Who needs more pays by the token, with a wallet: **no account, no card, no API key.**

## How it works

Bittensor has a unit made to pay for services, [gamma](https://www.bittensor.com/docs/guides/gamma). One gamma is one dollar of the subnet's alpha, burned.

1. You mint gamma on the subnet, and spend some at a validator. The chain writes it down.
2. You sign your requests with the same hotkey. Bittensor's tools do it for you.
3. The validator counts what your answers cost. `GET /v1/balance?hotkey=...` says what is left, and [each receipt](/docs/api/receipts/) says its price.

The validator writes what it sells in [`/v1/service.json`](https://blin.garinio.com/v1/service.json), a document that any program of Bittensor reads:

```sh
btcli service call --document https://blin.garinio.com/v1/service.json --unsigned \
  create-chat-completion --model qwen3.5-0.8b --messages '[{"role": "user", "content": "Hello"}]'
```

`--unsigned` uses the free share. <span class="tag">Next</span> The test network serves this document from the next update of its validator, and paid requests open on subnet 733 when its owner turns gamma on: the code is written, and [tested](https://github.com/AlexLeDevDu22/BLIN/blob/main/tests/test_service.py) with Bittensor's own library.

## Prices

| Model | A million tokens read | A million written |
|---|---|---|
| Qwen3.5 397B | $0.36 | $2.40 |
| Qwen3.5 0.8B, for tests | $0.01 | $0.04 |

An answer with a [check](/docs/api/receipts/) costs twice as much, because its work is done twice at worst. You choose how many you check: one answer in twenty adds 5% to the bill, and a machine learns which one once its work is done. An answer that fails its check is free.

## Who gets the money

Gamma burns the alpha that it is made of: nobody receives it. The machines, the validators and the team receive the alpha that the chain mints each day. We plan to give 80% of it to the machines, so that the owner of one card earns as much for each dollar of hardware as the owner of a hundred ([every figure](https://github.com/AlexLeDevDu22/BLIN/blob/main/docs/ECONOMY.md)).

Spend a little at a time: what you spent at a validator can only be used there, and is never paid back.

A subnet can also pay with a share of its emissions: Bittensor lets its owner send up to 10% of them to the gamma of another subnet.

## A miner's right

Who lends a machine may use the model it serves. While `blin` runs, `blin --key` prints an address and a key: two tokens computed and checked give the right to one.
