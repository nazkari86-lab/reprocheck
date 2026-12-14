"""Generate full-information candidate disclosures. Verifiers do not trust solver status."""

import argparse
import json

import numpy as np
from inputs import HERE, SCENARIOS, SIZES, case, load, require, save
from scipy.optimize import Bounds, LinearConstraint, milp
from reprocheck.batch_order import greedy, reduce_set


def choose(c):
    g = np.array(c.gain, dtype=float)
    demand = np.array(c.demand, dtype=float)
    cost = np.array(c.panel.prices, dtype=float)
    candidate = reduce_set(c, greedy(c))
    answer = milp(
        cost,
        integrality=1,
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(g, demand, np.inf),
        options={"time_limit": 40, "mip_rel_gap": 0},
    )
    if answer.x is not None:
        witness = set(np.flatnonzero(answer.x > 0.5).tolist())
        if c.valid(witness) and c.cost(witness) <= c.cost(candidate):
            candidate = witness
    require(c.valid(candidate), "invalid solver candidate")
    return {
        "opened": sorted(candidate),
        "cost": c.cost(candidate),
        "status": answer.status,
        "dual_hint": round(float(answer.mip_dual_bound), 6)
        if answer.mip_dual_bound is not None
        else None,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    solutions = {}
    for name in SCENARIOS:
        p, e, names = load(name)
        for k in SIZES:
            _, c = case(p, e, k)
            key = name + "-" + str(k)
            row = choose(c)
            print(key, row["cost"], row["status"], row["dual_hint"], flush=True)
            solutions[key] = row
    if args.create:
        save("candidates", solutions, True)
    else:
        reference = json.loads((HERE / "candidates.json").read_bytes())
        require(
            {k: v["cost"] for k, v in solutions.items()}
            == {k: v["cost"] for k, v in reference.items()},
            "new candidate cost",
        )
        print("PASS regenerated candidate costs")
