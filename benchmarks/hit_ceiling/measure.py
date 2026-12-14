"""Read the target column, validate the archive, then score committed releases."""

from fractions import Fraction
from pathlib import Path
import argparse
import json

from source import HERE, check, tables, seal
from freeze import metadata, decide
from both import dual
from score import votes
from aggregate import METHODS, aggregate
from reprocheck.stopping import pairs


def run(folder, create):
    forecast = json.loads((HERE / "forecast.json").read_bytes())
    supplement = json.loads((HERE / "both.json").read_bytes())
    views, targets = tables(folder, True)
    check({**metadata(views), "panels": forecast["panels"]} == forecast, "forecast metadata")
    check(views.keys() == forecast["panels"].keys() == supplement.keys(), "panel inventory")
    stats = {}
    hist = {}
    for name, rows in views.items():
        stamp, audit, plans = decide(rows)
        other, plans["both1"] = dual(rows)
        check(
            stamp == forecast["panels"][name] and other == supplement[name],
            "forecast drift " + name,
        )
        labels = targets[name]
        hits = [
            sum(p == q for p, q in zip(col, labels, strict=True)) for col in zip(*rows, strict=True)
        ]
        actual = tuple(sum(v > w for v in hits) for w in hits)
        counts = [[0, 0] for _ in range(8)]
        for r, b in zip(rows, labels, strict=True):
            f = int(r[0])
            counts[int(r, 2) ^ (15 * f)][int(b) ^ f] += 1
        stats[name] = {}
        routes = []
        for key in METHODS:
            plan = plans[key]
            node = plan.route[actual]
            vote, _ = votes(audit.base[1], plan.groups[node][1], labels)
            uniform, _ = votes(audit.base[0], plan.groups[node][0], labels)
            hi = max(audit.bounds(plan).values())
            fair = max(audit.bounds(plan, 0).values())
            forced = max(map(len, plan.failed.values()))
            check(vote["max_gain"] <= hi and uniform["max_gain"] <= fair, "invalid bound")
            if key not in ("full", "pool"):
                bound = int(key[-1]) if key != "silence" else 0
                check(hi <= bound and forced == 0, "ceiling or support")
            if key == "both1":
                check(fair <= 1, "uniform ceiling")
            weighted = sum(pairs(n) * x[1][0] for n, x in plan.groups.items())
            stats[name][key] = [
                pairs(node),
                len(plan.failed[node]),
                forced,
                vote["min_gain"],
                vote["twice_gain"],
                vote["max_gain"],
                hi,
                fair,
                uniform["max_gain"],
                len(plan.groups),
                str(Fraction(weighted, audit.base[1][0])),
            ]
            routes.append("".join(str(plan.route[o][0]) for o in sorted(plan.route)))
        hist[name] = [counts, routes]
    seal("counts", hist, create)
    seal("results", aggregate(stats), create)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    run(args.folder, args.create)
