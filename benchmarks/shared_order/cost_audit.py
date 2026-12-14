"""Post-hoc exact minimum additional disclosures to prove primary minimality."""

import argparse
import json
from itertools import combinations

from ambiguity import exact
from inputs import HERE, case, load, require, save
from prices import bounds, suggest
from reprocheck.batch_order import build


def mask(panel, batches):
    return sum(panel.batches[b] for b in batches)


def universe(panel, primary):
    possible = [
        b for b, k in enumerate(panel.counts) if 0 < k < panel.prices[b] and b not in primary
    ]
    require(len(possible) == 13, "unexpected primary size")
    return sorted(
        (sum(panel.prices[b] for b in group), group)
        for size in range(len(possible) + 1)
        for group in combinations(possible, size)
    )


def residual(panel, flags, claims, revealed):
    disclosed = flags & mask(panel, revealed)
    return build(panel, claims, disclosed, revealed), disclosed


def verify_challenge(panel, flags, claims, primary, counter, upper):
    opened = set(counter["opened"])
    require(len(opened) == len(counter["opened"]), "duplicate choice")
    changes = {b: set(v) for b, v in counter["hypothetical_flags"]}
    require(
        set(changes) == opened - primary and len(changes) == len(counter["hypothetical_flags"]),
        "partial alternative",
    )
    modified = flags & mask(panel, primary)
    mismatch = set()
    for b, rows in changes.items():
        alt = sum(1 << i for i in rows)
        require(not (alt & ~panel.batches[b]) and len(rows) == panel.counts[b], "bad count")
        if (flags & panel.batches[b]) != alt:
            mismatch.add(b)
        modified |= alt
    hypothetical = build(panel, claims, modified, opened)
    require(
        bool(mismatch) and hypothetical.valid(opened) and hypothetical.cost(opened) < upper,
        "invalid counterexample",
    )
    return mismatch


def hit(candidates, conflicts):
    return next(
        (cost, list(group))
        for cost, group in candidates
        if all(not x.isdisjoint(group) for x in conflicts)
    )


def audit(create):
    p, flags, _ = load("primary")
    _, full = case(p, flags, 5)
    primary = set(json.loads((HERE / "candidates.json").read_bytes())["primary-5"]["opened"])
    upper = full.cost(primary)
    require(full.valid(primary), "primary decision")
    choices = universe(p, primary)
    saved = [] if create else json.loads((HERE / "minimality.json").read_bytes())["challenges"]
    failures = []
    edges = []
    while True:
        spent, extra = hit(choices, edges)
        opened = primary | set(extra)
        view, published = residual(p, flags, full.claims, opened)
        if create or len(failures) == len(saved):
            result = exact(view, published)
            print("candidate", spent, extra, "floor", result["minimum"], flush=True)
            if result["minimum"] == upper:
                break
            require(create and result["minimum"] < upper, "unverified final bound")
            test = {k: result[k] for k in ("opened", "hypothetical_flags")}
        else:
            test = saved[len(failures)]
        # Change flags only outside the original primary proof. Where any extra
        # rows have already been fixed, the alternative agrees with their truth.
        fixed_used = set(extra) & set(test["opened"])
        base = test["hypothetical_flags"].copy()
        for b in sorted(fixed_used):
            row = [b, [i for i in range(5653) if ((p.batches[b] & flags) >> i) & 1]]
            if row not in base:
                base.append(row)
        test["hypothetical_flags"] = sorted(base)
        mismatch = verify_challenge(p, flags, full.claims, primary, test, upper)
        require(mismatch.isdisjoint(extra) and mismatch not in edges, "cut repeated")
        failures.append(test)
        edges.append(mismatch)
    if create:
        w = suggest(view)
    else:
        w = json.loads((HERE / "minimality.json").read_bytes())["prices"]
    signed = bounds(view, [w])
    require(signed[-1] <= upper, "public lower contradiction")
    require(
        all(
            any(conflict.isdisjoint(group) for conflict in edges)
            for cost, group in choices
            if cost < spent
        ),
        "uncovered cheaper candidate",
    )
    return {
        "additional": spent,
        "extra": extra,
        "all_disclosed": upper + spent,
        "verified_minimum": upper,
        "prices": w,
        "weighted_bounds": signed,
        "possible_extra_sets": len(choices),
        "necessary_cuts": [sorted(c) for c in edges],
        "challenges": failures,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    data = audit(args.create)
    print("certified", data["additional"], data["weighted_bounds"], len(data["challenges"]))
    save("minimality", data, args.create)
