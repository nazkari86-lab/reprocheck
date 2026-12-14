"""Compare the frozen publication rules against actual held-out columns."""

from collections import Counter
from fractions import Fraction
from hashlib import sha256
import argparse
import json
from math import fsum
from pathlib import Path

from forecast import PUBLIC, audit
from panels import HERE, PLAN, blocks, canonical, check, load_rows, public, token
from reprocheck.stopping import POLICIES, pairs, violations


def truth(folder, name):
    columns = []
    for model in PLAN["models"]:
        head, body = load_rows(folder, name, model)
        col = [token(row[0]) for row in body]
        hits = sum(token(row[1]) == x for row, x in zip(body, col, strict=True))
        check(
            abs(float(head[2][0]) - hits / len(col)) <= 1e-7,
            "reported accuracy mismatch " + model + " " + name,
        )
        columns.append(col)
    check(all(c == columns[0] for c in columns), "ordered labels differ " + name)
    return columns[0]


def votes(first, last, labels):
    # Twice the hits under equal splitting at ties. The per-row limits
    # choose the same deterministic label if the row ties both times.
    gain = lo = hi = ties = 0
    loss = Fraction()
    for x, y, label in zip(first[1:], last[1:], labels, strict=True):
        a, b = Fraction(x, first[0]), Fraction(y, last[0])
        if label == "0":
            a, b = 1 - a, 1 - b
        loss += (1 - a) ** 2 - (1 - b) ** 2
        change = int(2 * b >= 1) + int(2 * b > 1) - int(2 * a >= 1) - int(2 * a > 1)
        gain += change
        if (2 * a == 1) != (2 * b == 1):
            ties += change
            lo += min(0, change)
            hi += max(0, change)
        else:
            lo += change // 2
            hi += change // 2
    check(lo + hi == gain, "tie bounds")
    return {"twice_gain": gain, "ties_only": ties, "min_gain": lo, "max_gain": hi}, float(loss)


def score(folder):
    panels = public(folder)
    checkpoint = json.loads((HERE / "forecast.json").read_bytes())
    check(
        sha256(canonical(panels)).hexdigest() == PUBLIC == checkpoint["public_sha256"],
        "public drift",
    )
    for key in ("inputs", "protocol"):
        check(
            sha256((HERE / (key + ".json")).read_bytes()).hexdigest()
            == checkpoint[key + "_sha256"],
            key,
        )
    results = {k: {p: {} for p in POLICIES} for k in ("support", "half")}
    examples = {}
    rollup = sha256()
    for name, n in PLAN["tasks"].items():
        targets = truth(folder, name)
        metrics = {(rule, p): Counter() for rule in results for p in POLICIES}
        for panel, ids in blocks(name):
            rows = panels[panel]
            _, stamp, rules = audit(rows)
            check(stamp == checkpoint["panels"][panel], "policy drift " + panel)
            labels = [targets[i] for i in ids]
            hits = [
                sum(x == y for x, y in zip(labels, v, strict=True)) for v in zip(*rows, strict=True)
            ]
            order = tuple(sum(y > x for y in hits) for x in hits)
            for (rule, store), plans in zip(results.items(), rules, strict=True):
                base = next(iter(plans["silence"].groups.values()))
                for method, policy in plans.items():
                    node = policy.route[order]
                    mass = policy.groups[node]
                    bad = policy.failed[node]
                    forced = violations(base, mass, False)
                    for i in forced:
                        check(int(labels[i]) * mass[0][0] == mass[0][i + 1], "forced disagreement")
                    delta, brier = votes(base[1], mass[1], labels)
                    record = metrics[rule, method]
                    record.update(delta)
                    record.update(
                        {
                            "panels": 1,
                            "rows": len(ids),
                            "possible": int(any(policy.failed.values())),
                            "violations": int(bool(bad)),
                            "violating_rows": len(bad),
                            "forced_panels": int(bool(forced)),
                            "forced_rows": len(forced),
                            "shown": pairs(node),
                            "brier_sum": brier,
                            "beats_fixed": int(pairs(node) > pairs(plans["fixed"].route[order])),
                        }
                    )
                    rollup.update(canonical([panel, rule, method, node, bad, forced, delta]))
                    if method == "local" and bad:
                        examples.setdefault(rule, []).append([panel, len(bad), len(forced)])
        for (rule, p), record in metrics.items():
            check(record["rows"] == n, "row drift")
            results[rule][p][name] = dict(record)
    summary = {}
    for rule, methods in results.items():
        summary[rule] = {}
        for p, bytask in methods.items():
            data = list(bytask.values())
            totals = {k: sum(x[k] for x in data) for k in data[0] if k != "brier_sum"}
            totals.update(
                tasks_affected=sum(x["violations"] > 0 for x in data),
                tasks_improved=sum(x["beats_fixed"] > 0 for x in data),
                mean_brier_reduction=fsum(x["brier_sum"] for x in data) / totals["rows"],
                coverage=str(sum(Fraction(x["shown"], 6 * x["panels"]) for x in data) / len(data)),
            )
            summary[rule][p] = totals
    a = summary["support"]
    delta = Fraction(a["tree"]["coverage"]) - Fraction(a["fixed"]["coverage"])
    primary = {
        "local_forces_at_least_one": a["local"]["forced_rows"] > 0,
        "tree_covers_five_points_more": delta >= Fraction(1, 20),
        "change": str(delta),
    }
    return dict(
        summary=summary,
        by_task=results,
        local_failures=examples,
        primary=primary,
        observations_sha256=rollup.hexdigest(),
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    result = score(args.folder)
    data = canonical(result)
    path = HERE / "observed.json"
    if args.create:
        with path.open("xb") as f:
            f.write(data)
    check(path.read_bytes() == data, "result changed")
    print("MATCH", sha256(data).hexdigest(), result["primary"])
    for k, v in result["summary"].items():
        for p, row in v.items():
            print(
                k,
                p,
                "coverage",
                round(100 * float(Fraction(row["coverage"])), 3),
                {
                    a: row[a]
                    for a in (
                        "possible",
                        "violations",
                        "tasks_affected",
                        "violating_rows",
                        "forced_rows",
                        "beats_fixed",
                        "tasks_improved",
                        "twice_gain",
                        "ties_only",
                        "min_gain",
                        "max_gain",
                        "mean_brier_reduction",
                    )
                },
            )
