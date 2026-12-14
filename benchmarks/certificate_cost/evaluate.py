"""Measure per-request effort, using the same scheduling rule for both panels."""

import argparse
import json
import sys
from itertools import combinations
from pathlib import Path
from statistics import median

import numpy as np
from sources import ROOT, dump, inputs, require

sys.path.insert(0, str(ROOT.parents[1] / "src"))
from reprocheck.review_minimum import distance, minimum, next_side, wins  # noqa: E402

METHODS = ("index", "direction", "adaptive", "committee")
FIELDS = [
    "i",
    "j",
    "a",
    "b",
    "drop_a",
    "drop_b",
    "original",
    "final",
    "distance",
    "minimum",
    *METHODS,
]


def static(left, exclusions):
    """Evaluate independent fixed-order prefixes by binary search."""
    statuses = np.stack(
        (left & ~exclusions, ~left & ~exclusions, left & exclusions, ~left & exclusions)
    )
    cum = np.cumsum(statuses, axis=1, dtype=np.int32)
    a = int(left.sum())
    b = len(left) - a

    def done(n):
        x, y, u, v = map(int, cum[:, n - 1]) if n else (0, 0, 0, 0)
        return next_side(a - u, b - v, x, y) is None

    lo, hi = 0, len(left)
    while lo < hi:
        mid = (lo + hi) // 2
        if done(mid):
            hi = mid
        else:
            lo = mid + 1
    require(done(lo) and (lo == 0 or not done(lo - 1)), "static boundary")
    return lo


def adaptive(a_ids, b_ids, flags, final):
    # Only reveal one selected flag at a time. No look-ahead, including at ties.
    a, b = len(a_ids), len(b_ids)
    x = y = i = j = 0
    while True:
        side = next_side(a, b, x, y)
        if side is None:
            require((wins(a, b) or wins(b, a)) == final, "premature certificate")
            return i + j
        if side == 0:
            if flags[a_ids[i]]:
                a -= 1
            else:
                x += 1
            i += 1
        else:
            if flags[b_ids[j]]:
                b -= 1
            else:
                y += 1
            j += 1


def pair(left, right, weights, flags, flags_list):
    ids = np.flatnonzero(left != right)
    positive = left[ids]
    first = ids[positive]
    second = ids[~positive]
    a, b = len(first), len(second)
    da, db = int(flags[first].sum()), int(flags[second].sum())
    proof = minimum(a, b, a - da, b - db, da, db)
    require(proof is not None, "full result missing")
    original = wins(a, b) or wins(b, a)
    final = wins(a - da, b - db) or wins(b - db, a - da)
    require(proof.reject == final, "incorrect proof")
    cols = positive if (a >= b) == original else ~positive
    order = np.argsort(~cols, kind="stable")
    # On discordant rows the two target models contribute a constant one vote.
    sorted_a = first[np.argsort(weights[first], kind="stable")]
    sorted_b = second[np.argsort(weights[second], kind="stable")]
    costs = [
        static(positive, flags[ids]),
        static(positive[order], flags[ids[order]]),
        adaptive(first.tolist(), second.tolist(), flags_list, final),
        adaptive(sorted_a.tolist(), sorted_b.tolist(), flags_list, final),
    ]
    require(proof.size <= min(costs) and max(costs) <= a + b, "cost outside possible range")
    return [a, b, da, db, int(original), int(final), distance(a, b), proof.size, *costs]


def summarize(rows):
    metrics = {}
    for name in ["minimum", *METHODS]:
        costs = [r[name] for r in rows]
        metrics[name] = {"sum": sum(costs), "median": median(costs) if costs else None}
    for control in ("direction", "adaptive"):
        margins = [r[control] - r["committee"] for r in rows]
        metrics["vs_" + control] = {
            "wins": sum(x > 0 for x in margins),
            "ties": margins.count(0),
            "losses": sum(x < 0 for x in margins),
        }
    metrics["count"] = len(rows)
    return metrics


def evaluate(matrix, flags):
    weights = -matrix.sum(axis=1)
    rows = []
    flag_list = flags.tolist()
    for i, j in combinations(range(matrix.shape[1]), 2):
        rows.append([i, j, *pair(matrix[:, i], matrix[:, j], weights, flags, flag_list)])
    items = [dict(zip(FIELDS, row, strict=True)) for row in rows]
    ranking = sorted(
        range(len(rows)),
        key=lambda k: items[k]["distance"] if items[k]["distance"] is not None else len(matrix) + 1,
    )
    changed = [r for r in items if r["original"] != r["final"]]
    n = (len(rows) + 19) // 20
    summary = {
        "all": summarize(items),
        "changed": summarize(changed),
        "gained": sum(r["final"] for r in changed),
        "triage_n": n,
        "found": sum(items[k]["original"] != items[k]["final"] for k in ranking[:n]),
        "cutoff": items[ranking[n - 1]]["distance"],
    }
    return {"fields": FIELDS, "values": rows, "ranked": ranking}, summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    panels, rules, _ = inputs(parser.parse_args().raw)
    report = {}
    for panel, mat in panels.items():
        for rule, flags in rules.items():
            name = panel + "-" + rule
            rows, report[name] = evaluate(mat, flags)
            dump(name, rows)
            print(name, json.dumps(report[name]), flush=True)
    dump("summary", report)
