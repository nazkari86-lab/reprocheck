"""Exploratory sensitivity to multiplicity, using integer binomial thresholds."""

import json
from scipy.stats import binomtest
from fetch import RESULTS, check_result, require


def exact_table(n, tests):
    scale = 40 * tests
    critical = [-1] * (n + 1)
    first = (scale - 1).bit_length()
    running = point = 1
    k = 0
    critical[first] = 0
    for m in range(first + 1, n + 1):
        running = 2 * running - point
        point = point * m // (m - k)
        candidate = point * (m - k) // (k + 1)
        if (running + candidate) * scale <= 1 << m:
            running += candidate
            point = candidate
            k += 1
        critical[m] = k
    return critical


def corrected(directions):
    result = {}
    for family in [1, 5151, 2 * 5151]:
        limit = exact_table(50000, family)

        def decide(row):
            x, y, _ = row
            reject = min(x, y) <= limit[x + y]
            require(
                reject == (x + y > 0 and binomtest(x, x + y).pvalue <= 0.05 / family),
                "binomial mismatch",
            )
            return (1 if x > y else -1) if reject else 0

        results = {}
        for name, panel in directions.items():
            flips = []
            changed = []
            for c in panel["candidate"]["comparisons"]:
                p, q = map(decide, [c["literal"], c["alternative"]])
                if p * q == -1:
                    flips.append(c["peer"])
                if bool(p) != bool(q):
                    changed.append(c["peer"])
            if family == 1:
                require(len(flips) == panel["candidate"]["significant_reversals"], "unadjusted")
            results[name] = {"reversed": flips, "rejection_changed": changed}
        result[str(family)] = results
    return result


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    report = corrected(json.loads((RESULTS / "directions.json").read_bytes()))
    for size, table in report.items():
        print(
            size,
            {name: (len(d["reversed"]), len(d["rejection_changed"])) for name, d in table.items()},
        )
    check_result("correction", report, args.create)
