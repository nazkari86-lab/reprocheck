"""Price all combinations of minimum-cost single-comparison disclosures."""

import argparse
from collections import Counter
from functools import cache
from math import prod

from inputs import case, load, require, save
from reprocheck.batch_order import cheapest
from reprocheck.public_review import indices


def optima(gain, prices, need):
    items = [b for b, g in enumerate(gain) if g > 0]
    inf = sum(prices) + 1

    @cache
    def price(t, residual):
        if residual <= 0:
            return 0
        if t == len(items):
            return inf
        b = items[t]
        return min(price(t + 1, residual), prices[b] + price(t + 1, residual - gain[b]))

    def visit(t, residual, mask):
        if residual <= 0:
            yield mask
            return
        b = items[t]
        goal = price(t, residual)
        if price(t + 1, residual) == goal:
            yield from visit(t + 1, residual, mask)
        if prices[b] + price(t + 1, residual - gain[b]) == goal:
            yield from visit(t + 1, residual - gain[b], mask | (1 << b))

    cost = price(0, need)
    require(cost < inf, "infeasible comparison")
    return cost, list(visit(0, need, 0))


def audit():
    panel, flags, _ = load("primary")
    _, full = case(panel, flags, 5)
    amounts = panel.prices
    options, claims = [], []
    unions = Counter({0: 1})
    for j, (need, gain) in enumerate(zip(full.demand, full.gain)):
        if not need:
            continue
        cost, masks = optima(gain, amounts, need)
        base, chosen = cheapest(gain, amounts, need)
        require(cost == base and sum(1 << b for b in chosen) in masks, "baseline")
        require(len(set(masks)) == len(masks), "duplicate proof")
        for mask in masks:
            require(
                full.cost(set(indices(mask))) == cost
                and sum(gain[b] for b in indices(mask)) >= need,
                "cost",
            )
        claims.append({"claim": j, "minimum": cost, "sets": len(masks)})
        options.append(masks)
        after = Counter()
        for old, n in unions.items():
            for mask in masks:
                after[old | mask] += n
        unions = after
        print(j, cost, len(masks), len(unions), flush=True)
    times = prod(map(len, options))
    require(sum(unions.values()) == times, "lost multiplicity")
    hist = Counter()
    best = None
    for mask, n in unions.items():
        cost = full.cost(set(indices(mask)))
        hist[cost] += n
        if best is None or cost < best[0]:
            best = (cost, mask)
    low, witness = best
    require(full.valid(set(indices(witness))), "invalid best union")
    separate = [next(m for m in ms if (m & witness) == m) for ms in options]
    require(set().union(*(set(indices(m)) for m in separate)) == set(indices(witness)), "union")
    return {
        "claims": claims,
        "combinations": times,
        "distinct_unions": len(unions),
        "minimum": low,
        "maximum": max(hist),
        "counts": [[k, hist[k]] for k in sorted(hist)],
        "best_sets": [list(indices(m)) for m in separate],
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    record = audit()
    print(record["minimum"], record["maximum"], record["combinations"])
    save("ties", record, args.create)
