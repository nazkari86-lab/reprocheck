"""Propose witnesses and integer prices. Run certificates.py for the proof."""

import argparse
import json

import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint, linprog

from certificates import (
    COHORTS,
    POLICIES,
    HERE,
    case,
    problem,
    load,
    require,
    save,
    separate,
    build,
    certificate,
)
from reprocheck.batch_order import reduce_set
from choose import choose
from prices import candidate
from private_min import build as cover_tree


def individual(c, traces):
    best = min((set(path) for path in traces.values()), key=len)
    best = reduce_set(c, best)
    gain = np.asarray(c.gain, dtype=float)
    d = np.asarray(c.demand, dtype=float)
    v = np.ones(gain.shape[1])
    lp = linprog(v, A_ub=-gain, b_ub=-d, bounds=(0, 1), method="highs")
    require(lp.success, "LP")
    raw = -lp.ineqlin.marginals
    scale = 1000000
    w = np.rint(raw * scale).astype(np.int64)
    w //= max(1, int(np.gcd.reduce(w)))
    weights = [
        w.tolist(),
        [
            int(x == max(c.demand)) if j == c.demand.index(max(c.demand)) else 0
            for j, x in enumerate(c.demand)
        ],
    ]
    tree = max(({"prices": x} for x in weights), key=lambda t: certificate(c, t))
    sol = milp(
        v,
        integrality=1,
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(gain, d, np.inf),
        options={"time_limit": 15, "mip_rel_gap": 0.0},
    )
    if sol.x is not None:
        choice = set(np.flatnonzero(sol.x > 0.5).tolist())
        if len(choice) < len(best) and c.valid(choice):
            best = choice
    print("rows", len(best), certificate(c, tree), sol.status, lp.fun, flush=True)
    return {"opened": sorted(best), "tree": tree}


def main():
    online = json.loads((HERE / "online.json").read_bytes())
    record = {"batch": {}, "hindsight": {}}
    for group in COHORTS:
        for policy in POLICIES:
            p, ids, t, names = load(group, policy)
            _, c = case(p, t, 5)
            choice = set(choose(c)["opened"])
            union = separate(c)
            if c.cost(union) < c.cost(choice):
                choice = union
            view = build(p, c.claims, t & sum(p.batches[b] for b in choice), choice)
            key = f"{group}-{policy}"
            weights = candidate(view)
            print("batches", key, c.cost(union), c.cost(choice), flush=True)
            tree = cover_tree(c, c.cost(choice))
            record["batch"][key] = {"opened": sorted(choice), "weights": weights, "tree": tree}
            for k in (5, 1, 10):
                name = f"{key}-{k}"
                c = problem(p, len(ids), t, k)
                record["hindsight"][name] = individual(c, online[name]["paths"])
    return record


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    result = main()
    if args.create:
        save("proofs", result, True)
    else:
        from certificates import check

        print(check(result))
