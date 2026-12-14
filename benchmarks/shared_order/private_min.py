"""Build small integer lower-bound trees. Only their exact replay counts as proof."""

import argparse

import numpy as np
from inputs import HERE, SCENARIOS, SIZES, case, load, require, save
from scipy.optimize import linprog
import json

from reprocheck.batch_order import cheapest


def build(c, goal, forced=frozenset(), out=frozenset()):
    paid = c.cost(set(forced))
    if paid >= goal:
        return {"paid": paid}
    d = np.array([max(0, t - sum(g[b] for b in forced)) for t, g in zip(c.demand, c.gain)])
    ids = [i for i in range(len(c.panel.batches)) if i not in forced | out]
    prices = np.array(c.panel.prices)[ids]
    mat = np.minimum(np.array(c.gain)[:, ids], d[:, None])
    if (mat.sum(axis=1) < d).any():
        return {"impossible": True}
    opt = linprog(prices, A_ub=-mat, b_ub=-d, bounds=(0, 1), method="highs")
    require(opt.success, "private prices")
    w = np.rint(-opt.ineqlin.marginals * 100000).astype(np.int64)
    w //= max(1, int(np.gcd.reduce(w)))
    lower = cheapest((w @ mat).tolist(), prices.tolist(), int(w @ d))[0]
    if lower + paid >= goal:
        return {"prices": w.tolist()}
    frac = np.minimum(opt.x, 1 - opt.x)
    b = ids[int(frac.argmax())]
    require(len(forced) + len(out) < 18 and frac.max() > 1e-7, "need deeper proof")
    return {
        "batch": b,
        "without": build(c, goal, forced, out | {b}),
        "with": build(c, goal, forced | {b}, out),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    data = json.loads((HERE / "candidates.json").read_bytes())
    trees = {}
    for s in SCENARIOS:
        p, r, _ = load(s)
        for k in SIZES:
            key = s + "-" + str(k)
            _, c = case(p, r, k)
            trees[key] = build(c, data[key]["cost"])
            print(key, json.dumps(trees[key]).count("batch") + 1, flush=True)
    save("integer_trees", trees, args.create)
