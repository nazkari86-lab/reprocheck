"""Stand-alone replay of the later, disjoint-task projection."""

from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
import json

from reference import ranks, reference, clip
from verify import verify, check, utility, plus

HERE = Path(__file__).resolve().parent
METHODS = ("fixed", "local", "tree", "full", "pool")


def aggregate(tasks):
    summary = {}
    for p in METHODS:
        rows = [v[p] for v in tasks.values()]
        data = {k: sum(v[k] for v in rows) for k in rows[0]}
        cov = sum(Fraction(v["pairs"], 6 * v["panels"]) for v in rows) / len(rows)
        data.update(coverage=str(cov), affected_tasks=sum(v["bad"] > 0 for v in rows))
        summary[p] = data
    gain = Fraction(summary["pool"]["coverage"]) - Fraction(summary["fixed"]["coverage"])
    return dict(
        summary=summary,
        by_task=tasks,
        change=str(gain),
        gain_pass=gain >= Fraction(1, 20),
        no_forced_pass=not summary["pool"]["possible"],
    )


def recover(hist):
    tasks = defaultdict(lambda: defaultdict(Counter))
    for name, (counts, digits) in hist.items():
        rows = []
        answers = []
        for i, (a, b) in enumerate(counts):
            rows.extend([f"{i:04b}"] * (a + b))
            answers.extend([0] * a + [1] * b)
        report, events, patterns = reference(rows)
        actual = ranks(
            [
                sum(int(p) == y for p, y in zip(col, answers, strict=True))
                for col in zip(*rows, strict=True)
            ]
        )
        policy = verify(events, patterns, digits, False)
        for j, method in enumerate(METHODS):
            routes = (
                policy
                if method == "pool"
                else {o: (report[o][2 + j] if j < 3 else 3) for o in events}
            )
            outputs = defaultdict(list)
            for o, k in routes.items():
                outputs[k, clip(o, k)].append(events[o])
            k = routes[actual]
            node = (k, clip(actual, k))
            possible = any(
                any(z[2 + 2 * t] in (0, c * z[0]) for t, (_, c) in enumerate(patterns))
                for z in map(plus, outputs.values())
            )
            group = plus(outputs[node])
            delta = Counter(dict(forced=0, twice_gain=0, min_gain=0, max_gain=0))
            for i, (x, c) in enumerate(patterns):
                a, b = counts[4 * x[0] + 2 * x[1] + x[2]]
                u, w = group[2 + 2 * i : 4 + 2 * i]
                if u in (0, c * group[0]):
                    check(b == 0 if u == 0 else a == 0, "inconsistent truths")
                    delta["forced"] += c
                d0 = sum(x) - 2
                d1 = 2 * w - c * group[1]
                s = ((d1 > 0) - (d1 < 0)) - ((d0 > 0) - (d0 < 0))
                delta["twice_gain"] += (b - a) * s
                for n, v in ((a, -s), (b, s)):
                    delta["min_gain"] += n * (v // 2)
                    delta["max_gain"] += n * ((v + 1) // 2)
            dest = tasks[name.split("/")[0]][method]
            dest.update(delta)
            dest.update(
                dict(
                    panels=1,
                    rows=len(rows),
                    orders=len(events),
                    pairs=utility(actual, k),
                    bad=int(delta["forced"] > 0),
                    possible=int(possible),
                )
            )
    return aggregate(tasks)


if __name__ == "__main__":
    check(__debug__, "enable assertions")
    result = recover(json.loads((HERE / "transfer-counts.json").read_bytes()))
    check(
        result == json.loads((HERE / "transfer-results.json").read_bytes()), "transfer disagreement"
    )
    print(
        "PASS transfer",
        len(result["by_task"]),
        "tasks,",
        result["summary"]["pool"]["orders"],
        "orders",
    )
    for name, row in result["summary"].items():
        print(
            name,
            round(100 * float(Fraction(row["coverage"])), 6),
            row["forced"],
            row["twice_gain"] / 2,
            [row["min_gain"], row["max_gain"]],
        )
    print("Zero forced", result["no_forced_pass"], "gain >= 5pp", result["gain_pass"])
