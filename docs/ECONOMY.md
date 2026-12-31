# What the owner of a machine is left with

**A small owner earns, and is not crushed by the large ones.** 100, 500 and 1,000 machines, owners of every size, four prices of electricity, and customers as the only income:
**the emissions of Bittensor are not counted, they come on top**. Calculated, with the network's own planner and its own rule for the pay (`scripts/economy.py`).

The model is Qwen3.5 397B, one of the nine of the catalogue and the one that suits cards of 24 GB, sold at the lowest price of the market. The network has half of used RTX 4090, a third of RTX 5090, and the rest of RTX PRO 6000 of 96 GB.

## Small and large owners

Net income of a day of full lines, once the electricity is paid (median):

| Machines | Owners | An RTX 4090 at home | A card of the large owner | **For $1,000 of machines**, the RTX 4090 | the large owner | Owners who gain |
|---:|---|---:|---:|---:|---:|---:|
| 100 | one machine each | **$2.73** | | **$0.85** | | 100 % |
| 100 | one owner has 20 % | **$3.26** | $9.99 | **$1.01** | $0.62 | 100 % |
| 100 | one owner has 40 % | **$2.49** | $9.98 | **$0.77** | $0.62 | 100 % |
| 500 | one machine each | **$2.55** | | **$0.79** | | 100 % |
| 500 | one owner has 20 % | **$2.25** | $9.87 | **$0.70** | $0.62 | 100 % |
| 500 | one owner has 40 % | **$2.38** | $9.90 | **$0.74** | $0.62 | 100 % |
| 1,000 | one machine each | **$2.44** | | **$0.76** | | 100 % |
| 1,000 | one owner has 20 % | **$2.40** | $10.04 | **$0.74** | $0.63 | 99.9 % |
| 1,000 | one owner has 40 % | **$2.29** | $10.06 | **$0.71** | $0.63 | 100 % |

- **For each dollar of hardware, the small owner earns 6 to 62 % more than the large one**, in each of the twelve cases of two draws of the machines. Yet the large one pays half the price for electricity and has its cards in one room.
- **A large owner takes nothing from the others.** With 20 or 40 % of the machines in the same hands, a card of the large owner earns the same ten dollars in a network of 100 or of 1,000. Pay is linear:
  each machine gets the price of the layers it computed, whoever it belongs to ([INCENTIVE.md](INCENTIVE.md) §1).

## Electricity, and lines that are not full

Net income of a day for one card, among 1,000 machines, 40 % of which belong to one owner:

| | United States | France | European Union | Germany |
|---|---:|---:|---:|---:|
| **Full lines**: RTX 4090, used | **$3.36** | **$2.71** | **$2.44** | **$1.72** |
| RTX 5090 | $6.13 | $5.25 | $4.87 | $3.89 |
| RTX PRO 6000 | $8.60 | $7.40 | $6.89 | $5.55 |
| **Three quarters full**: RTX 4090, used | **$2.40** | **$1.88** | **$1.65** | **$1.06** |
| RTX 5090 | $4.49 | $3.78 | $3.48 | $2.68 |
| RTX PRO 6000 | $6.34 | $5.39 | $4.99 | $3.93 |
| **Half full**: RTX 4090, used | **$1.45** | **$1.04** | **$0.86** | **$0.40** |
| RTX 5090 | $2.84 | $2.31 | $2.08 | $1.48 |
| RTX PRO 6000 | $4.08 | $3.38 | $3.09 | $2.31 |

The RTX 4090, the smallest card here, pays its electricity:

| | United States | France | European Union | Germany |
|---|---:|---:|---:|---:|
| as soon as its lines are full at | 12 % | 19 % | 23 % | 35 % |
| or, on full lines, even if words sell at this part of today's lowest price | 32 % | 45 % | 50 % | 65 % |

## How it is counted

- **Sales.** $0.36 for a million words read and $2.40 written, the lowest offer on [OpenRouter](https://openrouter.ai/qwen/qwen3.5-397b-a17b/providers) on 31 December 2026. Ten words read for one written. The validator that brings the customer keeps 10 % (assumption).
- **Work.** The planner makes the lines, around Paris. What they write and read follows from layers that we timed at their true size, scaled to the memory speed of each card ([GIANTS.md](GIANTS.md)).
- **Electricity**, a kWh: 18.64 cents in the [United States](https://www.eia.gov/electricity/monthly/epm_table_grapher.php?t=epmt_5_6_a), and in [Europe](https://www.euronews.com/2026/11/12/eu-household-electricity-and-gas-prices-fell-in-the-first-half-of-2026-who-pays-the-most) 24.9 euro cents in France,
  28 on average and 36.2 in Germany, for homes. 9 cents for the large owner (assumption). A card draws its power while it computes, 100 W with its computer while it waits. The RTX 4090 is held at 80 % of its power, [which costs it 3 % of its speed](https://www.tomshardware.com/uk/news/improving-nvidia-rtx-4090-efficiency-through-power-limiting).
- **Hardware**, in December 2026: [$3,218](https://www.pcprice.watch/search/RTX4090) for a used RTX 4090, [$6,995](https://aliteq.com/nvidia-rtx-5090-1999-msrp-quakecon) for an RTX 5090, $16,000 for an RTX PRO 6000. Income is what is left after electricity, before the price of the machine.
- **Keys.** The chain pays a key, which holds up to 64 machines. Owners who share one share its pay by the work of each machine, which the validators show.

- **The draw.** Which cards the owners have, and where, is drawn at random. The tables are those of the first draw. The second one gives $2.10 to $2.77 a day for an RTX 4090 at home instead of $2.25 to $3.26, and 99.2 to 100 % of owners who gain; the few others wait for a line, or hold the few layers left at the end of one.
- **The model.** Each model has its own price and its own cost: these figures are those of Qwen3.5 397B.

To do it again, two minutes: `uv run python scripts/economy.py`, and `scripts/economy.py 1` for the second draw.
