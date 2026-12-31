title: Security and privacy
description: What each part of BLIN sees of your text, what is encrypted, and what to keep for yourself.
---
# Security and privacy

**Send only text that is not confidential.** To compute a word, a machine must read what it computes, and these machines belong to other people.

## Who sees what

| | Your text | Your address |
|---|---|---|
| **The validator you ask** | Yes | Yes |
| **The machines of the line** | Yes: the first and last ones directly, the others through the numbers they compute | No |
| **The public page and the chain** | No. It shows that someone asks, not what | No |

## What is protected

- **Between machines.** Direct links are encrypted and authenticated, with a secret that a validator gives to both ends.
- **Who gives orders.** A machine obeys orders signed by two thirds of the stake, and checks the signatures itself.
- **Who is who.** Validators and machines prove their key to each other before anything else.
- **Your machine.** It opens the connection itself, so no port is open. It receives numbers and gives numbers back.

## Good habits

- Remove names, addresses and secrets from a text before you send it.
- Keep `~/.config/blin` for yourself: it is the key of your machine.
- Do not rely on the answers of the small test model: it makes mistakes.

## Report a problem

Something looks wrong? [Tell us on GitHub]({{ GITHUB }}/issues). What you write there is public.
