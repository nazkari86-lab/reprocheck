"""Replay every loss threshold from the archived histograms. No network or solver."""

import argparse
import csv
import io
from collections import Counter
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def profile(field, total):
    rows = [tuple(map(int, item.split(":"))) for item in field.split()]
    require(
        all(0 <= cost <= 100 and count > 0 for cost, count in rows)
        and [cost for cost, _ in rows] == sorted({cost for cost, _ in rows}, reverse=True)
        and sum(n for _, n in rows) == 1000
        and sum(cost * n for cost, n in rows) == total,
        "invalid profile or disagreement with separate bound",
    )
    return rows


def threshold(records, margin):
    used = 0
    for impact, count in records:
        if impact * count >= margin:
            return used + (margin + impact - 1) // impact
        used += count
        margin -= count * impact
    return None


def write(file, header, rows, create):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    expected = buf.getvalue().encode()
    target = HERE / file
    if create and not target.exists():
        target.write_bytes(expected)
    require(target.read_bytes() == expected, "replay mismatch in " + file)


def main(create=False):
    table = (HERE.parent / "infomatrix_2027/pairs.csv").read_text().splitlines()
    profiles = (HERE / "profiles.csv").read_text().splitlines()
    counts = Counter()
    distinct = Counter()
    losses = []
    kept = set()
    for (i, j), p, r in zip(
        combinations(range(1, 103), 2), csv.DictReader(profiles), csv.DictReader(table), strict=True
    ):
        for d in (p, r):
            require((int(d["column_A"]), int(d["column_B"])) == (i, j), "pair order")
        lo, hi, L, H = [
            int(r[x]) for x in ("shared_min", "shared_max", "separate_min", "separate_max")
        ]
        require(L <= lo <= hi <= H, "interval nesting")
        decrease = profile(p["lower_losses"], lo - L)
        increase = profile(p["upper_gains"], H - hi)
        first = threshold(decrease, lo) if lo > 0 else threshold(increase, -hi) if hi < 0 else 0
        require((first is None) == (L > 0 or H < 0), "separate verdict mismatch")
        require(p["deduplicated"] in ("0", "1"), "selection flag")
        counts[first] += 1
        if p["deduplicated"] == "1":
            kept.update((i, j))
            distinct[first] += 1
        losses.append((i, j, "all_strict" if first is None else first))
    require(len(kept) == 92 and sum(distinct.values()) == 4186, "distinct vectors")
    write("thresholds.csv", ["column_A", "column_B", "first_loss"], losses, create)
    strict = [5151, 4186]
    curve = []
    for k in range(1001):
        strict[0] -= counts[k]
        strict[1] -= distinct[k]
        curve.append((k, *strict))
    require(curve[0] == (0, 1622, 1299) and curve[-1] == (1000, 774, 613), "boundary counts")
    write("curve.csv", ["unpaired_classes", "strict_pairs", "strict_deduplicated"], curve, create)
    studio = HERE.parents[1] / "src/reprocheck/static/pairing.csv"
    require(studio.read_bytes() == (HERE / "curve.csv").read_bytes(), "Studio curve is stale")
    print(
        "Verified 5151 pairs, 1001 budgets. At k=10:",
        curve[10][1],
        "strict,",
        curve[10][1] - 774,
        "of 848 extra decisions survive.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--create", action="store_true", help="write missing tables only")
    main(parser.parse_args().create)
