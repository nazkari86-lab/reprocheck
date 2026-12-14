"""Rebuild the eight public views for the fixed top-five demonstration."""

import argparse
import json

from ambiguity import exact
from cost_audit import residual
from inputs import HERE, case, load, require, save


def main():
    p, flags, names = load("primary")
    _, c = case(p, flags, 5)
    chosen = set(json.loads((HERE / "candidates.json").read_bytes())["primary-5"]["opened"])
    meta = json.loads((HERE / "minimality.json").read_bytes())
    extra = meta["extra"]
    require(c.valid(chosen) and len(extra) == 3 and chosen.isdisjoint(extra), "primary")
    stages = []
    for bits in range(1 << len(extra)):
        more = {b for i, b in enumerate(extra) if bits & (1 << i)}
        view, seen = residual(p, flags, c.claims, chosen | more)
        floor = exact(view, seen)["minimum"]
        stages.append({"cost": c.cost(more), "floor": floor})
        print(bits, c.cost(more), floor, flush=True)
        require(floor <= c.cost(chosen), "feasible certificate")
        for i in range(len(extra)):
            require(floor >= stages[bits & ~(1 << i)]["floor"], "monotonicity")
    require(stages[-1]["floor"] == c.cost(chosen), "supplement")
    return {
        "batches": names,
        "prices": p.prices,
        "counts": p.counts,
        "opened": sorted(chosen),
        "extra": extra,
        "claims": c.claims,
        "before": c.lower,
        "after": c.guaranteed(chosen),
        "views": stages,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    save("stages", main(), args.create)
