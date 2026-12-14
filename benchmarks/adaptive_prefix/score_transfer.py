"""Evaluate the registered transfer and preserve disjoint-task counts."""

from pathlib import Path
from collections import defaultdict, Counter
from hashlib import sha256
import argparse
import json

from transfer import tables, decision, seal
from panels import HERE, canonical, check
from score import votes
from verify_transfer import aggregate, METHODS
from reprocheck.stopping import pairs


def run(folder, create):
    views, reference = tables(folder, True)
    saved = json.loads((HERE / "transfer-forecast.json").read_bytes())
    check(
        saved["protocol"] == sha256((HERE / "transfer.json").read_bytes()).hexdigest(),
        "transfer protocol",
    )
    check(saved["public"] == sha256(canonical(views)).hexdigest(), "transfer tables")
    hist = {}
    tasks = defaultdict(lambda: defaultdict(Counter))
    for name, rows in views.items():
        digest, plans = decision(rows)
        check(saved["decisions"][name] == digest, "transfer plan")
        labels = reference[name]
        hits = [
            sum(p == q for p, q in zip(labels, col, strict=True)) for col in zip(*rows, strict=True)
        ]
        actual = tuple(sum(w > v for w in hits) for v in hits)
        base = next(iter(plans["silence"].groups.values()))
        for p in METHODS:
            plan = plans[p]
            node = plan.route[actual]
            delta, _ = votes(base[1], plan.groups[node][1], labels)
            count = tasks[name.split("/")[0]][p]
            count.update({k: delta[k] for k in ("twice_gain", "min_gain", "max_gain")})
            count.update(
                dict(
                    panels=1,
                    rows=len(rows),
                    orders=len(plan.route),
                    pairs=pairs(node),
                    forced=len(plan.failed[node]),
                    bad=int(bool(plan.failed[node])),
                    possible=int(any(plan.failed.values())),
                )
            )
        vec = [[0, 0] for _ in range(8)]
        for s, y in zip(rows, labels, strict=True):
            first = int(s[0])
            vec[int(s, 2) ^ (first * 15)][int(y) ^ first] += 1
        route = plans["pool"].route
        hist[name] = [vec, "".join(str(route[o][0]) for o in sorted(route))]
    results = aggregate(tasks)
    seal("counts", hist, create)
    seal("results", results, create)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    run(args.folder, args.create)
