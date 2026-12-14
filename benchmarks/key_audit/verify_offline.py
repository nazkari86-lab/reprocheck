"""Standard-library check of paired decisions, partial reviews and omission limits.

No raw questions, full model responses or third-party libraries are required.
This checks consistency of aggregate evidence. It does not authenticate data.
"""

import argparse
import json
from collections import Counter
from functools import cache
from itertools import combinations
from pathlib import Path


def expect(test, message):
    if not test:
        raise ValueError(message)


@cache
def critical(n):
    # Largest k with an inclusive tail <= 1/40, for discordant count n.
    limit = (1 << n) // 40
    term, tail = 1, 1
    k = 0
    while tail <= limit:
        k += 1
        term = term * (n - k + 1) // k
        tail += term
    return k - 1


def reject(x, y):
    return min(x, y) <= critical(x + y)


def minimum_omissions(x, y, free_x, free_y):
    """Least further eligible item exclusions needed to cross the individual threshold."""
    expect(0 <= free_x <= x and 0 <= free_y <= y, "invalid eligible counts")
    prior = reject(x, y)
    candidates = []
    for a, b, limit in ((x, y, free_x), (y, x, free_y)):
        if prior:
            if a <= b:
                continue
            limit = min(limit, a - b)
        if reject(a - limit, b) == prior:
            continue
        left, right = 0, limit
        while right - left > 1:
            mid = (left + right) // 2
            if reject(a - mid, b) == prior:
                left = mid
            else:
                right = mid
        candidates.append(right)
    return min(candidates, default=None)


def small_test():
    tests = 0
    for x in range(17):
        for y in range(17):
            for u in range(x + 1):
                for v in range(y + 1):
                    best = min(
                        (
                            a + b
                            for a in range(u + 1)
                            for b in range(v + 1)
                            if reject(x - a, y - b) != reject(x, y)
                        ),
                        default=None,
                    )
                    expect(minimum_omissions(x, y, u, v) == best, "wrong minimum")
                    tests += 1
    return tests


@cache
def cutoff_ratio(x, y, limit):
    # Use common denominator 2^limit for the Holm ordering.
    k, n = min(x, y), x + y
    if k > critical(n):
        return 1 << limit
    term, tail = 1, 1
    for t in range(k):
        term = term * (n - t) // (t + 1)
        tail += term
    return tail << (limit - n + 1)


def decisions(rows, limit):
    p = [cutoff_ratio(a, b, limit) for a, b, *_ in rows]
    individual = {i for i, n in enumerate(p) if 20 * n <= 1 << limit}
    holm = set()
    for j, i in enumerate(sorted(range(len(p)), key=p.__getitem__)):
        if 20 * (len(p) - j) * p[i] > 1 << limit:
            break
        holm.add(i)
    return individual, holm


def verify(folder):
    def read(name):
        return json.loads((folder / (name + ".json")).read_text())

    summary, counts, pairs = read("summary"), read("counts"), read("pairs")
    tests = small_test()
    n = summary["items"]
    drop = summary["drop"]
    expect(n == 5653 and len(pairs) == summary["pairs"] == 861, "wrong study")
    expect(
        [tuple(row["indices"]) for row in pairs] == list(combinations(range(42), 2)), "pair order"
    )
    expect(set(counts) == set(drop["methods"]), "method inventory")
    outcomes = {}
    for key in ("original", "removed", "literal", "point", "exploratory_point", "non_ok_removed"):
        values = [p[key] for p in pairs]
        individual, holm = decisions(values, n)
        for i, (x, y, left, right) in enumerate(values):
            expect(0 <= x + y <= n and min(x, y) >= 0, "invalid paired counts")
            expect((i in individual) == left and (i in holm) == right, "original decision mismatch")
        outcomes[key] = (individual, holm)
    for key, ref in (
        ("removed", drop),
        ("non_ok_removed", summary["all_non_ok"]),
        ("point", summary["rekey"]["point"]),
        ("exploratory_point", summary["exploratory_integral_floats"]["point"]),
    ):
        expected = ref if key.endswith("point") else ref["outcomes"]
        base = "literal" if key.endswith("point") else "original"
        for j, mode in enumerate(("individual", "holm")):
            old, new = outcomes[base][j], outcomes[key][j]
            expect(
                expected[mode]
                == dict(
                    before=len(old),
                    after=len(new),
                    changed=len(old ^ new),
                    gained=len(new - old),
                    lost=len(old - new),
                ),
                "wrong transition summary",
            )
    report = {}
    for name, rounds in counts.items():
        curves = []
        for k, entry in enumerate(rounds):
            rows = entry["counts"]
            baseline = drop["methods"][name][k]
            expect(len(rows) == len(pairs), "pair count mismatch")
            expect(
                entry["reviewed"] == baseline["budget"] == (summary["percent"][k] * n + 99) // 100,
                "incorrect budget",
            )
            expect(entry["hits"] == baseline["hits"] <= entry["reviewed"], "wrong hit count")
            cost = Counter()
            events = error = 0
            remaining = drop["removed"] - entry["hits"]
            for i, (x, y, u, v) in enumerate(rows):
                a, b = pairs[i]["original"][:2]
                final_x, final_y = pairs[i]["removed"][:2]
                expect(x <= a and y <= b and a + b - x - y <= entry["hits"], "invalid exclusion")
                expect(
                    a + b - u - v <= entry["reviewed"] and u + v <= n - entry["reviewed"],
                    "invalid prefix",
                )
                expect(
                    0 <= x - final_x <= u
                    and 0 <= y - final_y <= v
                    and x + y - final_x - final_y <= remaining,
                    "inconsistent final table",
                )
                events += a + b - x - y
                error += abs((x - y) - (final_x - final_y))
                radius = minimum_omissions(x, y, u, v)
                if radius is None or radius > remaining:
                    expect(reject(x, y) == reject(final_x, final_y), "false guarantee")
                cost["never" if radius is None else str(radius)] += 1
            expect(
                events == baseline["captured_events"] and error == baseline["gap_error"],
                "primary mismatch",
            )
            for j, current in enumerate(decisions(rows, n)):
                start, finish = outcomes["original"][j], outcomes["removed"][j]
                reference = baseline[("individual", "holm")[j]]
                expect(
                    reference
                    == dict(
                        recovered=len((current ^ start) & (start ^ finish)),
                        spurious=len((current ^ start) - (start ^ finish)),
                        errors=len(current ^ finish),
                    ),
                    "review decisions differ",
                )
            curves.append(
                {
                    "minimum_exclusions": dict(cost),
                    "remaining": remaining,
                    "protected_at_actual_count": sum(
                        z for r, z in cost.items() if r == "never" or int(r) > remaining
                    ),
                }
            )
        expect(
            rounds[-1]["hits"] == drop["removed"] and drop["events"] == events,
            "incomplete full review",
        )
        report[name] = curves
    contender = drop["methods"]["impact"][3]
    control = drop["methods"]["consensus"][3]
    expect(
        drop["primary_pass"]
        == (
            contender["gap_error"] < control["gap_error"]
            and contender["captured_events"] > control["captured_events"]
        ),
        "incorrect primary result",
    )
    print(
        "PASS",
        tests,
        "small cases,",
        len(pairs),
        "pairs,",
        sum(map(len, counts.values())),
        "review conditions,",
        sum(map(len, counts.values())) * len(pairs),
        "decisions per mode",
    )
    for name in report:
        point = report[name][3]
        print(
            name,
            "protected with",
            point["remaining"],
            "remaining exclusions:",
            point["protected_at_actual_count"],
        )
    return report


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--results", type=Path, default=Path(__file__).resolve().parent / "results")
    args.add_argument("--write", action="store_true")
    options = args.parse_args()
    text = json.dumps(verify(options.results), sort_keys=True, separators=(",", ":")) + "\n"
    result = options.results / "stability.json"
    if options.write:
        with result.open("x") as file:
            file.write(text)
    else:
        expect(result.read_text() == text, "stability counters changed")
