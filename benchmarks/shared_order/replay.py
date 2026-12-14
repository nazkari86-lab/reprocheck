"""Replay the registered comparisons and prove private optimality using integer arithmetic."""

import argparse
import json

from inputs import HERE, LOCK, SCENARIOS, SIZES, case, counts, load, require, save
from reprocheck.batch_order import build, cheapest, greedy
from reprocheck.order_proof import lower_bounds


def certificate(c, tree, inside=frozenset(), outside=frozenset()):
    fixed = inside | outside
    paid = c.cost(set(inside))
    free = [i for i in range(len(c.panel.batches)) if i not in fixed]
    d = [max(0, t - sum(row[b] for b in inside)) for row, t in zip(c.gain, c.demand)]
    if set(tree) == {"paid"}:
        return paid
    if set(tree) == {"impossible"}:
        require(any(sum(row[b] for b in free) < q for row, q in zip(c.gain, d)), "possible branch")
        return sum(c.panel.prices) + 1
    if set(tree) == {"prices"}:
        w = tree["prices"]
        require(len(w) == len(d) and all(type(v) is int and v >= 0 for v in w), "private prices")
        target = sum(v * q for v, q in zip(w, d))
        cap = [sum(v * min(row[b], q) for v, row, q in zip(w, c.gain, d)) for b in free]
        prices = c.panel.prices
        return paid + cheapest(cap, [prices[b] for b in free], target)[0]
    require(
        set(tree) == {"batch", "with", "without"}
        and type(tree["batch"]) is int
        and tree["batch"] in free,
        "invalid split",
    )
    b = tree["batch"]
    return min(
        certificate(c, tree["with"], inside | {b}, outside),
        certificate(c, tree["without"], inside, outside | {b}),
    )


def record(panel, flags, k, solution, tree, weights):
    order, full = case(panel, flags, k)
    opened = set(solution["opened"])
    upper = full.cost(opened)
    require(
        full.valid(opened) and upper == solution["cost"] == certificate(full, tree),
        "private optimum gap",
    )
    public = build(panel, full.claims, flags & sum(panel.batches[b] for b in opened), opened)
    single, loose, joint = lower_bounds(public, weights)
    require(single <= loose <= joint <= upper and public.valid(opened), "public evidence")
    union = set()
    separate = []
    for j, d in enumerate(full.demand):
        if not d:
            continue
        cost, blocks = cheapest(full.gain[j], panel.prices, d)
        require(
            sum(full.gain[j][b] for b in blocks) >= d and cost == full.cost(blocks), "single cover"
        )
        union |= blocks
        separate.append([j, cost])
    baseline = greedy(full)
    require(full.valid(union) and full.valid(baseline), "invalid baseline")
    return {
        "k": k,
        "order": order,
        "claims": len(full.claims),
        "initial_deficits": len(separate),
        "private_minimum": upper,
        "opened_count": len(opened),
        "single_lower": single,
        "separate_lower": loose,
        "shared_lower": joint,
        "per_claim_costs": separate,
        "greedy": full.cost(baseline),
        "union": full.cost(union),
        "union_count": len(union),
        "saved": full.cost(union) - upper,
    }


def replay():
    candidates, prices, trees = [
        json.loads((HERE / (n + ".json")).read_bytes())
        for n in ("candidates", "multipliers", "integer_trees")
    ]
    results = {}
    for name in SCENARIOS:
        p, flags, names = load(name)
        pairs = counts(p, flags)
        runs = []
        for k in SIZES:
            key = name + "-" + str(k)
            out = record(p, flags, k, candidates[key], trees[key], prices[key])
            runs.append(out)
            print(
                key,
                out["union"],
                out["greedy"],
                out["private_minimum"],
                out["shared_lower"],
                flush=True,
            )
        results[name] = {
            "batches": len(names),
            "size_range": [min(p.prices), max(p.prices)],
            "dropped": sum(p.counts),
            "nonempty": sum(k > 0 for k in p.counts),
            "pairs": pairs,
            "runs": runs,
        }
    return {
        "models": LOCK["targets"],
        "panels": results,
        "target_met": results["primary"]["runs"][1]["saved"] > 0,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    save("summary", replay(), args.create)
