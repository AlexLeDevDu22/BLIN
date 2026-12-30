"""What a validator earns by copying the weights of the others, next to one that works, with and without paydays (blin/paydays.py).

The chain's own rules, read in its source (opentensor/subtensor: epoch/run_epoch.rs, epoch/math.rs, coinbase/reveal_commits.rs) and
with the settings of subnet 733: weights hidden for REVEAL epochs, consensus, bonds of Yuma 3 with liquid alpha, dividends. The copiers
are given more than they have: the exact score of each miner at any time, and the exact paydays of all the epochs already revealed.

    uv run python scripts/copiers.py            # 5 seconds
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from blin import paydays

KAPPA, ALPHA, STEEPNESS = 0.5, (0.7, 0.9), 10.0  # AlphaValues 45875 and 58982 of 65535, AlphaSigmoidSteepness 1000 / 100
NOISE = 0.05  # two honest validators never measure quite the same work
COPIES = "weights of the last epoch", "average of the past", "what is left of the turn", "a bet on a part of it"


def chain(stake: np.ndarray, weights: np.ndarray, bonds: np.ndarray, before: np.ndarray):
    """One epoch: (what each miner gets, dividends of each validator, bonds, consensus)."""
    w = weights / np.maximum(weights.sum(1, keepdims=True), 1e-12)
    order = np.argsort(-w, axis=0)
    agreed = np.array([w[o[min(np.searchsorted(np.cumsum(stake[o]), KAPPA, side="right"), len(o) - 1)], j] for j, o in enumerate(order.T)])
    w = np.minimum(w, agreed)
    incentive = stake @ w / max((stake @ w).sum(), 1e-12)
    ref = before if before.any() else agreed  # LiquidAlphaConsensusMode Auto, with a bonds penalty of 1: the previous one
    off = np.where(w >= bonds, np.clip(w - ref, 0, 1), np.clip(bonds - w, 0, 1))
    alpha = ALPHA[0] + (ALPHA[1] - ALPHA[0]) / (1 + np.exp(-STEEPNESS * (off - 0.5)))
    bonds = np.where(w > 0, (1 - alpha) * bonds + alpha * w, 0.0)
    dividends = stake * (bonds / np.maximum(bonds.sum(0), 1e-12) @ incentive)
    return incentive, dividends / dividends.sum(), bonds, agreed


def play(miners: int, on: bool, reveal: int = 1, copiers: float = 0.3, turns: int = 25, seed: int = 0, works=None):
    """(what each kind of copier earns next to an honest validator with the same stake, what each miner gets for its work, next to all of
    them). works(epoch, paid): whether the first miner works, knowing whether this turn has paid it already."""
    rng, wheel, n = np.random.default_rng(seed), paydays.Paydays(), paydays.TURN
    speed = rng.uniform(1, 4, miners)
    honest, kinds = 5, len(COPIES)
    stake = np.array([(1 - copiers) / honest] * honest + [copiers / kinds] * kinds)
    past, shown, bonds, agreed = [], [], np.zeros((len(stake), miners)), np.zeros(miners)
    earned, got, done = np.zeros(len(stake)), np.zeros(miners), np.zeros(miners)
    due, made = speed.copy(), np.zeros(miners)
    for epoch in range(turns * n):
        first = epoch // n * n
        if epoch == first:
            if epoch:
                due, made = made, np.zeros(miners)
            wheel.draw(epoch, dict(enumerate(due)))
        told = wheel.now(epoch) if on else dict.fromkeys(range(miners), 1.0)
        factor = np.array([told.get(j, 0.0) for j in range(miners)])
        work = speed.copy()
        if works:
            work[0] *= works(epoch, any(f[0] > 2 * paydays.FLOOR for f in shown[first:epoch]))
        made += work
        w = np.zeros((len(stake), miners))
        w[:honest] = due * np.exp(rng.normal(0, NOISE, (honest, miners))) * factor
        w[honest:] = due
        known = max(epoch - reveal + 1, 0)  # epochs whose weights are revealed when the copiers write theirs
        if known:
            w[honest], w[honest + 1] = past[known - 1], np.mean(past[max(known - 10 * n, 0):known], 0)
        if on:
            left = n - sum(shown[first:known], np.zeros(miners)) - paydays.FLOOR * (first + n - max(known, first))
            w[honest + 2] = due * (np.maximum(left, 0.0) + paydays.FLOOR)
        w[honest + 3] = w[honest + 2] * (rng.random(miners) < 0.3) + 1e-9
        incentive, dividends, bonds, agreed = chain(stake, w, bonds, agreed)
        past.append(due * factor / (due * factor).sum())
        shown.append(factor)
        if epoch >= n:  # what this turn pays is the work of the one before
            got += incentive
        if epoch < (turns - 1) * n:
            done += work
        if epoch >= 2 * n:
            earned += dividends
    each, pay = earned / stake, got / done
    return each[honest:] / each[:honest].mean(), pay / np.median(pay)


def main():
    print(f"{'miners':>7} {'paydays':>8} {'hidden for':>11}   " + "  ".join(f"{c:>26}" for c in COPIES) + f"  {'pay of a miner, off by':>23}")
    for miners in 20, 100, 250:
        for on, reveal in (False, 1), (True, 1), (True, 3):
            runs = [play(miners, on, reveal, seed=s) for s in range(4)]
            copy, pay = np.mean([r[0] for r in runs], 0), np.mean([np.abs(r[1] - 1).mean() for r in runs])
            print(f"{miners:>7} {'yes' if on else 'no':>8} {reveal:>4} epoch{'s' * (reveal > 1):<2}   " + "  ".join(f"{c:>26.0%}" for c in copy) + f"  {pay:>23.1%}")
    print("(share of what an honest validator earns with the same stake; a payday changes nothing to what a miner is paid for its work)")


if __name__ == "__main__":
    main()
