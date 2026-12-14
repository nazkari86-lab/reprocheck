"""Propose public multipliers by separation. Only submitted integers enter verification."""

import argparse
import json

import numpy as np
from inputs import HERE, SCENARIOS, SIZES, case, load, require, save
from scipy.optimize import linprog

from reprocheck.batch_order import build, cheapest, public_caps
from reprocheck.public_review import indices


def suggest(c, loose=False):
    use = np.flatnonzero(c.demand)
    costs = np.array(c.panel.prices)
    active = np.flatnonzero(np.array(c.widths)[use].sum(axis=0))
    # A separate slack variable for each batch caps its profit above its cost.
    n, m = len(use), len(active)
    templates = np.array(c.gain, dtype=int)[use]
    cap = np.array(c.widths, dtype=int)[use]
    price = costs[active]
    initial = np.zeros((m, n + m))
    initial[:, n:] = -np.eye(m)
    unknown = {}
    for t, b in enumerate(active):
        if b in c.opened:
            initial[t, :n] = templates[:, b]
        elif loose:
            initial[t, :n] = cap[:, b]
        else:
            items = list(indices(c.panel.batches[b]))
            values = np.array([[(col >> i) & 1 for i in items] for col in c.panel.columns])
            delta = np.stack([values[c.claims[j][0]] - values[c.claims[j][1]] for j in use])
            k = c.panel.counts[b]
            limit = np.sort(delta, axis=1)[:, -k:].sum(axis=1)
            unknown[t] = (delta, k, limit)
    a = initial
    rhs = price.astype(float)
    obj = np.r_[-np.array(c.demand)[use], np.ones(m)]
    for turns in range(200):
        opt = linprog(obj, A_ub=a, b_ub=rhs, bounds=(0, 10000000), method="highs")
        require(opt.success, "weight LP")
        w = opt.x[:n]
        add = []
        for t, (delta, k, limit) in unknown.items():
            chosen = np.argsort(w @ delta, kind="stable")[:k]
            best = limit - delta[:, chosen].sum(axis=1)
            if best @ w > price[t] + opt.x[n + t] + 1e-7:
                row = initial[t].copy()
                row[:n] = best
                add.append((row, price[t]))
        if not add:
            weights = np.zeros(len(c.demand), dtype=np.int64)
            weights[use] = np.rint(w * 100000).astype(np.int64)
            div = max(1, int(np.gcd.reduce(weights)))
            require(weights.max() > 0, "no multiplier")
            return (weights // div).tolist()
        a = np.vstack([a, *[row for row, _ in add]])
        rhs = np.r_[rhs, [p for _, p in add]]
    raise ValueError("separation limit")


def candidate(c):
    proposals = [suggest(c), suggest(c, True), [int(bool(v)) for v in c.demand]]
    return [w for i, w in enumerate(proposals) if w not in proposals[:i]]


def bounds(c, proposals):
    costs = c.panel.prices
    base = max(
        [
            cheapest(
                [g if b in c.opened else c.widths[j][b] for b, g in enumerate(c.gain[j])], costs, d
            )[0]
            for j, d in enumerate(c.demand)
            if d
        ]
        or [0]
    )
    joint = loose = base
    for weights in proposals:
        target, a, b = public_caps(c, weights)
        joint = max(joint, cheapest(a, costs, target)[0])
        loose = max(loose, cheapest(b, costs, target)[0])
    return base, loose, joint


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    data = json.loads((HERE / "candidates.json").read_bytes())
    prices = {}
    for name in SCENARIOS:
        p, e, _ = load(name)
        for k in SIZES:
            key = name + "-" + str(k)
            _, full = case(p, e, k)
            open_set = set(data[key]["opened"])
            flags = e & sum(p.batches[i] for i in open_set)
            view = build(p, full.claims, flags, open_set)
            rows = candidate(view)
            prices[key] = rows
            print(
                key,
                "cost",
                view.cost(open_set),
                "public",
                bounds(view, rows),
                "private",
                bounds(full, [suggest(full)]),
                flush=True,
            )
    if args.create:
        save("multipliers", prices, True)
