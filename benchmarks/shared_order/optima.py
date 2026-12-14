"""Enumerate all optimal primary shared proofs using integer demand vectors."""

import argparse
import json
from functools import cache

from inputs import HERE, case, load, require, save


def shared(c):
    price = c.panel.prices
    active = [j for j, need in enumerate(c.demand) if need]
    target = tuple(c.demand[j] for j in active)
    gains = [tuple(c.gain[j][b] for j in active) for b in range(len(price))]
    items = sorted((b for b in range(len(price)) if any(gains[b])), key=lambda b: -sum(gains[b]))
    inf = sum(price) + 1
    remaining = [
        tuple(sum(gains[b][i] for b in items[t:]) for i in range(len(active)))
        for t in range(len(items) + 1)
    ]

    def take(residual, b):
        return tuple(max(0, d - g) for d, g in zip(residual, gains[b]))

    @cache
    def minimum(t, residual):
        if not any(residual):
            return 0
        if any(a > b for a, b in zip(residual, remaining[t])):
            return inf
        b = items[t]
        return min(minimum(t + 1, residual), price[b] + minimum(t + 1, take(residual, b)))

    def paths(t, residual, history):
        if not any(residual):
            yield sorted(history)
            return
        b = items[t]
        low = minimum(t, residual)
        if minimum(t + 1, residual) == low:
            yield from paths(t + 1, residual, history)
        after = take(residual, b)
        if price[b] + minimum(t + 1, after) == low:
            yield from paths(t + 1, after, history + [b])

    best = minimum(0, target)
    require(best < inf, "impossible ranking")
    solutions = list(paths(0, target, []))
    require(all(c.valid(set(s)) and c.cost(set(s)) == best for s in solutions), "invalid optimum")
    print("minimum", best, "sets", len(solutions), minimum.cache_info(), flush=True)
    return best, sorted(solutions)


def audit():
    p, flags, _ = load("primary")
    _, c = case(p, flags, 5)
    saved = json.loads((HERE / "candidates.json").read_bytes())["primary-5"]
    best, sets = shared(c)
    require(saved["cost"] == best and saved["opened"] in sets, "primary not optimal")
    return {"minimum": best, "sets": sets}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    save("optima", audit(), args.create)
