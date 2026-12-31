# What the owner of a machine is left with

**A used RTX 4090 at home keeps $1.17 to $2.81 a day once its electricity is paid, and earns as much for each dollar of hardware as an owner who has 40 % of the network.** Customers are the only income here.
It takes 80 % of the emission for the machines, which is what we plan. With the 41 % that a subnet starts with, the same card would earn nothing in France, and lose money in Germany.

Calculated for 100, 500 and 1,000 machines, with the network's own planner and its own rule for the pay (`scripts/economy.py`). The model is Qwen3.5 397B, one of the nine of the catalogue and the one that suits cards of 24 GB, sold at the lowest price of the market.
The network has half of used RTX 4090, a third of RTX 5090, and the rest of RTX PRO 6000 of 96 GB.

## Who gets the customers' money

On Bittensor, a customer pays in [gamma](https://www.bittensor.com/docs/guides/gamma): one dollar of the subnet's alpha, burned. Nobody receives it. What the machines, the validators and the team receive is the alpha that the chain mints for them, 7,200 a day. So once customers burn as much as the chain mints,
**the split of the emission is the split of their money**, and the owner of the subnet [chooses it](https://www.bittensor.com/docs/concepts/emission-weights). We chose it for the smallest card. An RTX 4090 at home, a day of full lines, and the income for $1,000 of machines:

| The machines' part | United States | France | European Union | Germany | $1,000 of a small owner | $1,000 of the large one |
|---|---:|---:|---:|---:|---:|---:|
| 41 %, how the chain starts a subnet | $0.69 | $0.04 | -$0.23 | -$0.95 | -$0.06 | $0.24 |
| 66 %, as on lium.io, the subnet with the highest price | $2.05 | $1.41 | $1.13 | $0.41 | $0.33 | $0.44 |
| **80 %, what we plan after a year** | **$2.81** | **$2.17** | **$1.90** | **$1.17** | **$0.56** | **$0.55** |

- **Below 80 %, a dollar of hardware earns more for the large owner**, who pays half the price for electricity. Little by little, the network would be theirs.
- **Our rule**: 5 % for the team, 5 % for the validators once the chain has paid root out of their part, and all the rest for the machines.
- **It goes with the age of the subnet.** Root gets 33 % on a subnet of 27 days (133), 10 % after a year (114), 5 % after two (Chutes, lium.io), read on the chain on 31 December 2026. So the machines get 57 % at first, 80 % after a year, 85 % after two. On subnet 733, 15 days old and on the testnet, root gets 14.9 %, so the rule gives 75 % to the machines (`scripts/open_subnet.py` writes it on the chain).

## Before the customers, and beyond the emissions

A machine sells $9.78 of words a day on full lines, and its electricity costs $2.31 (mean of 1,000 machines, 40 % of which belong to one owner). Next to what the chain mints, if its alpha were at the price of:

| | Minted, a day | For the machines | It pays the electricity of | Customers burn as much with |
|---|---:|---:|---:|---:|
| the median subnet, $0.53 | $3,809 | $3,047 | 1,320 machines | **389 machines**, full lines |
| the 32nd subnet, $1.55 | $11,167 | $8,934 | 3,871 machines | 1,142 machines |
| Chutes, the second, $8.65 | $62,280 | $49,824 | 21,590 machines | 6,367 machines |

- **At first, the emission pays the lines**, while customers come. We do not know at what price our alpha would start, nor how it moves when machines sell what they earn.
- **Then the customers do.** At the price of the median subnet, 389 machines with full lines are enough for customers to burn each day all that the chain mints. Beyond that, customers take out more alpha than the subnet gives, and it no longer lives from its emission.
- **A subnet can be a customer as well.** Its owner may send up to 10 % of its emission to our gamma: a stable income for us, and checked answers for its validators ([who needs them](DEMAND.md)).

## Small and large owners

Net income of a day of full lines, once the electricity is paid (median):

| Machines | Owners | An RTX 4090 at home | A card of the large owner | **For $1,000 of machines**, the RTX 4090 | the large owner | Owners who gain |
|---:|---|---:|---:|---:|---:|---:|
| 100 | one machine each | **$2.18** | | **$0.68** | | 100 % |
| 100 | one owner has 20 % | **$2.60** | $8.72 | **$0.81** | $0.55 | 100 % |
| 100 | one owner has 40 % | **$1.78** | $8.71 | **$0.55** | $0.54 | 100 % |
| 500 | one machine each | **$1.99** | | **$0.62** | | 100 % |
| 500 | one owner has 20 % | **$1.75** | $8.62 | **$0.54** | $0.54 | 100 % |
| 500 | one owner has 40 % | **$1.84** | $8.65 | **$0.57** | $0.54 | 100 % |
| 1,000 | one machine each | **$1.84** | | **$0.57** | | 99.8 % |
| 1,000 | one owner has 20 % | **$1.84** | $8.77 | **$0.57** | $0.55 | 99.6 % |
| 1,000 | one owner has 40 % | **$1.79** | $8.78 | **$0.56** | $0.55 | 100 % |

**For each dollar of hardware, the small owner earns at least as much as the large one in ten of twelve cases** (two draws of the machines), up to 47 % more. In the two others, 4 and 6 % less.

**A large owner takes nothing from the others.** With 20 or 40 % of the machines in the same hands, a card of the large owner earns the same in a network of 100 or of 1,000. Pay is linear: each machine gets the price of the layers it computed, whoever it belongs to ([INCENTIVE.md](INCENTIVE.md) §1).

## Electricity, and lines that are not full

Net income of a day for one card, among 1,000 machines, 40 % of which belong to one owner:

| | United States | France | European Union | Germany |
|---|---:|---:|---:|---:|
| **Full lines**: RTX 4090, used | **$2.81** | **$2.17** | **$1.90** | **$1.17** |
| RTX 5090 | $5.21 | $4.33 | $3.96 | $2.97 |
| RTX PRO 6000 | $7.32 | $6.13 | $5.62 | $4.27 |
| **Three quarters full**: RTX 4090, used | **$2.00** | **$1.47** | **$1.24** | **$0.65** |
| RTX 5090 | $3.80 | $3.09 | $2.79 | $2.00 |
| RTX PRO 6000 | $5.38 | $4.44 | $4.03 | $2.97 |
| **Half full**: RTX 4090, used | **$1.18** | **$0.77** | **$0.59** | **$0.13** |
| RTX 5090 | $2.38 | $1.85 | $1.62 | $1.02 |
| RTX PRO 6000 | $3.44 | $2.75 | $2.45 | $1.68 |

The RTX 4090, the smallest card here, pays its electricity:

| | United States | France | European Union | Germany |
|---|---:|---:|---:|---:|
| as soon as its lines are full at | 14 % | 23 % | 27 % | 44 % |
| or, on full lines, even if words sell at this part of today's lowest price | 36 % | 50 % | 57 % | 73 % |

## How it is counted

- **Sales.** $0.36 for a million words read and $2.40 written, the lowest offer on [OpenRouter](https://openrouter.ai/qwen/qwen3.5-397b-a17b/providers) on 31 December 2026. Ten words read for one written. The machines get 80 % of it, by the work of each.
- **Alpha.** The price of each subnet is the one that the chain averages (`SubnetMovingPrice`, block 9,843,423, 31 December 2026), with TAO at $153.42 by its own oracle. 7,200 alpha a day go to the machines, the validators and the team; what the chain adds to the pool is not counted.
- **Work.** The planner makes the lines, around Paris. What they write and read follows from layers that we timed at their true size, scaled to the memory speed of each card ([GIANTS.md](GIANTS.md)).
- **Electricity**, a kWh: 18.64 cents in the [United States](https://www.eia.gov/electricity/monthly/epm_table_grapher.php?t=epmt_5_6_a), and in [Europe](https://www.euronews.com/2026/11/12/eu-household-electricity-and-gas-prices-fell-in-the-first-half-of-2026-who-pays-the-most) 24.9 euro cents in France,
  28 on average and 36.2 in Germany, for homes. 9 cents for the large owner (assumption). A card draws its power while it computes, 100 W with its computer while it waits. The RTX 4090 is held at 80 % of its power, [which costs it 3 % of its speed](https://www.tomshardware.com/uk/news/improving-nvidia-rtx-4090-efficiency-through-power-limiting).
- **Hardware**, in December 2026: [$3,218](https://www.pcprice.watch/search/RTX4090) for a used RTX 4090, [$6,995](https://aliteq.com/nvidia-rtx-5090-1999-msrp-quakecon) for an RTX 5090, $16,000 for an RTX PRO 6000. Income is what is left after electricity, before the price of the machine.
- **Keys.** The chain pays a key, which holds up to 64 machines. Owners who share one share its pay by the work of each machine, which the validators show.
- **The draw.** Which cards the owners have, and where, is drawn at random. The tables are those of the first draw. The second one gives $1.65 to $2.26 a day for an RTX 4090 at home instead of $1.75 to $2.60, and 98.8 to 100 % of owners who gain; the few others wait for a line, or hold the few layers left at the end of one.
- **The model.** Each model has its own price and its own cost: these figures are those of Qwen3.5 397B.

To do it again, in a few minutes: `uv run python scripts/economy.py`, and `scripts/economy.py 1` for the second draw.
