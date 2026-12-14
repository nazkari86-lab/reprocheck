"""Exploratory optimization after unsealing the first, retained results."""

from collections import Counter
from fractions import Fraction
from hashlib import sha256
from math import fsum
from pathlib import Path
import argparse
import json

from panels import HERE, PLAN, blocks, canonical, check, public
from score import truth, votes
from reprocheck.stopping import POLICIES, channel, pairs, policies, pooled, violations

METHODS = (*POLICIES, "pool")


def aggregate(raw):
    tables = public(raw)
    hist = {}
    for task in PLAN["tasks"]:
        labels = truth(raw, task)
        for name, ids in blocks(task):
            # Complement all four predictions AND the answer when the first
            # prediction is one. Drop IDs and store only 8x2 counts.
            counts = [[0, 0] for _ in range(8)]
            for row, i in zip(tables[name], ids, strict=True):
                bit = int(row[0])
                counts[int(row, 2) ^ (15 * bit)][int(labels[i]) ^ bit] += 1
            hist[name] = counts
    return canonical(hist)


def expand(counts):
    rows = []
    key = []
    for i, bins in enumerate(counts):
        for label, count in enumerate(bins):
            rows.extend([f"{i:04b}"] * count)
            key.extend([str(label)] * count)
    hits = [sum(x == y for x, y in zip(key, pred, strict=True)) for pred in zip(*rows, strict=True)]
    order = tuple(sum(y > x for y in hits) for x in hits)
    return rows, key, order


def experiment(hist):
    observed = json.loads((HERE / "observed.json").read_bytes())
    order_count = 0
    measured = {rule: {p: {} for p in METHODS} for rule in ("support", "half")}
    all_cases = {}
    digest = sha256()
    for name, counts in sorted(hist.items()):
        task = name.split("/")[0]
        rows, key, order = expand(counts)
        events = channel(rows)
        order_count += len(events)
        case = {}
        for rule in measured:
            half = rule == "half"
            plans = policies(events, half)
            plans["pool"] = pooled(events, half)
            for o in events:
                check(
                    pairs(plans["pool"].route[o]) >= pairs(plans["tree"].route[o]), "tree dominates"
                )
            base = next(iter(plans["silence"].groups.values()))
            case[rule] = {}
            for p, a in plans.items():
                digest.update(
                    canonical([name, rule, p, sorted(a.route.items()), sorted(a.groups.items())])
                )
                node = a.route[order]
                mass = a.groups[node]
                forced = violations(base, mass, False)
                bad = a.failed[node]
                check(
                    all(int(key[i]) * mass[0][0] == mass[0][i + 1] for i in forced),
                    "impossible key",
                )
                delta, brier = votes(base[1], mass[1], key)
                metric = measured[rule][p].setdefault(task, Counter())
                metric.update(delta)
                metric.update(
                    dict(
                        panels=1,
                        rows=len(rows),
                        possible=int(any(a.failed.values())),
                        violations=int(bool(bad)),
                        violating_rows=len(bad),
                        forced_panels=int(bool(forced)),
                        forced_rows=len(forced),
                        shown=pairs(node),
                        brier_sum=brier,
                        beats_fixed=int(pairs(node) > pairs(plans["fixed"].route[order])),
                        beats_tree=int(pairs(node) > pairs(plans["tree"].route[order])),
                    )
                )
                # In the UI, report the key count of both the isolated
                # prefix and the observation under the published rule.
                alone = sum(
                    x[0][0]
                    for o, x in events.items()
                    if tuple(min(node[0], q) for q in o) == node[1]
                )
                case[rule][p] = [node[0], pairs(node), len(forced), len(bad), mass[0][0], alone]
        all_cases[name] = case
    results = {}
    for rule, plans_data in measured.items():
        for p in POLICIES:
            for task in PLAN["tasks"]:
                m = plans_data[p][task]
                for k, v in observed["by_task"][rule][p][task].items():
                    check(
                        abs(m[k] - v) < 1e-10 if k == "brier_sum" else m[k] == v, (rule, p, task, k)
                    )
        bytask = plans_data["pool"]
        cov = sum(Fraction(x["shown"], 6 * x["panels"]) for x in bytask.values()) / len(bytask)
        totals = {
            k: sum(x[k] for x in bytask.values())
            for k in next(iter(bytask.values()))
            if k != "brier_sum"
        }
        totals.update(
            coverage=str(cov),
            tasks_improved=sum(x["beats_fixed"] > 0 for x in bytask.values()),
            tasks_beat_tree=sum(x["beats_tree"] > 0 for x in bytask.values()),
            mean_brier_reduction=fsum(x["brier_sum"] for x in bytask.values()) / totals["rows"],
        )
        results[rule] = dict(summary=totals, by_task=bytask)
    return dict(
        results=results, orders=order_count, transcripts_sha256=digest.hexdigest(), cases=all_cases
    )


def compare(name, data, create):
    path = HERE / name
    if create:
        with path.open("xb") as f:
            f.write(data)
    check(path.read_bytes() == data, "drift in " + name)
    print("MATCH", name, sha256(data).hexdigest())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path)
    ap.add_argument("--create", action="store_true")
    opts = ap.parse_args()
    if opts.raw:
        compare("patterns.json", aggregate(opts.raw), opts.create)
    hist = json.loads((HERE / "patterns.json").read_bytes())
    result = experiment(hist)
    compare("pool-results.json", canonical(result), opts.create)
    print(result["orders"], "orders")
    for rule, entry in result["results"].items():
        print(rule, 100 * float(Fraction(entry["summary"]["coverage"])), entry["summary"])
