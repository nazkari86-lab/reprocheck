"""Independent, standard-library checks on published pair summaries."""

import json
from itertools import combinations
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"


def require(value, why):
    if not value:
        raise ValueError(why)


def edges(limit):
    # Track the maximal significant minority count via Pascal's identity.
    ncrit = [-1] * 6 + [0]
    k = 0
    mass = tail = 1
    for n in range(7, limit + 1):
        tail = 2 * tail - mass
        mass = mass * n // (n - k)
        next_mass = mass * (n - k) // (k + 1)
        if 40 * (tail + next_mass) <= 1 << n:
            tail += next_mass
            mass = next_mass
            k += 1
        ncrit.append(k)

    def rejects(x, y):
        return min(x, y) <= ncrit[x + y]

    # needed[y] is the smallest x proving A rejection; block[x] the smallest y
    # preventing it. A sentinel means impossible at this total sample limit.
    needed, block = [], []
    x = 0
    for y in range(limit + 1):
        while x + y <= limit and not (x > y and rejects(x, y)):
            x += 1
        needed.append(x if x + y <= limit else limit + 1)
    y = 0
    for x in range(limit + 1):
        while x + y <= limit and x > y and rejects(x, y):
            y += 1
        block.append(y if x + y <= limit else limit + 1)
    return rejects, needed, block


def validate(rows, summary, tables):
    rejects, needed, block = tables
    changed = []

    def stop(a, b, da, db, final):
        # Independently enumerate feasible exclusion counts on one side.
        if final and a - da > b - db:
            return min(v + needed[b - v] for v in range(db + 1) if needed[b - v] <= a - da)
        if final:
            return min(u + needed[a - u] for u in range(da + 1) if needed[a - u] <= b - db)
        left = min(u + block[a - u] for u in range(da + 1) if block[a - u] <= b - db)
        right = min(v + block[b - v] for v in range(db + 1) if block[b - v] <= a - da)
        return left + right

    records = [dict(zip(rows["fields"], v, strict=True)) for v in rows["values"]]
    for item, (i, j) in zip(records, combinations(range(80), 2), strict=True):
        require((item["i"], item["j"]) == (i, j), "index")
        a, b, da, db = [item[k] for k in ("a", "b", "drop_a", "drop_b")]
        initial = rejects(a, b)
        final = rejects(a - da, b - db)
        require(initial == item["original"] and final == item["final"], "decision")
        if initial != final:
            changed.append(item)
        size = stop(a, b, da, db, final)
        require(size == item["minimum"], "minimum")
        if initial:
            dist = max(a, b) - needed[min(a, b)] + 1
        else:
            options = [y - block[x] + 1 for x, y in ((a, b), (b, a)) if 0 < block[x] <= y]
            dist = min(options, default=None)
        require(item["distance"] == dist, "distance")
        require(
            all(size <= item[k] <= a + b for k in ("index", "direction", "adaptive", "committee")),
            "cost range",
        )
    order = sorted(range(len(records)), key=lambda i: records[i]["distance"] or 10001)
    require(rows["ranked"] == order and summary["triage_n"] == 158, "ranking")
    require(
        summary["found"] == sum(records[i]["final"] != records[i]["original"] for i in order[:158]),
        "triage",
    )
    require(summary["cutoff"] == records[order[157]]["distance"], "cutoff")
    require(summary["gained"] == sum(r["final"] for r in changed), "gain")
    for subset, key in ((records, "all"), (changed, "changed")):
        report = summary[key]
        require(report["count"] == len(subset), "count")
        for method in ("index", "direction", "adaptive", "committee", "minimum"):
            costs = [item[method] for item in subset]
            require(
                report[method] == {"sum": sum(costs), "median": median(costs)}, "aggregate cost"
            )
        for method in ("direction", "adaptive"):
            delta = [item[method] - item["committee"] for item in subset]
            require(
                report["vs_" + method]
                == {
                    "wins": sum(v > 0 for v in delta),
                    "losses": sum(v < 0 for v in delta),
                    "ties": delta.count(0),
                },
                "comparison",
            )
    return len(records)


def main():
    tables = edges(10000)
    summary = json.loads((RESULTS / "summary.json").read_text())
    require(
        set(summary) == {p + "-" + m for p in ("5592", "4070") for m in ("majority", "agreement")},
        "grid",
    )
    total = sum(
        validate(json.loads((RESULTS / (key + ".json")).read_text()), report, tables)
        for key, report in summary.items()
    )
    print("PASS", total, "pair scenarios: decisions, minimum witnesses, triage, cost aggregates")


if __name__ == "__main__":
    main()
