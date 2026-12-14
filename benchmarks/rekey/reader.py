"""Standalone updated-grade checker. Python 3.11+, no packages or hidden grades."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def order(scores, k):
    floor = sorted(scores, reverse=True)[k - 1]
    return [
        [i for i, s in enumerate(scores) if s == v]
        for v in sorted(set(scores), reverse=True)
        if v >= floor
    ]


def csv_rows(data):
    return csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)


def inputs(matrix, changes, opened):
    rows = csv_rows(matrix)
    header = next(rows, [])
    models = header[2:]
    check(
        header[:2] == ["item_id", "batch"]
        and len(set(header)) == len(header)
        and 2 <= len(models) <= 64
        and all(m.strip() == m and m for m in models),
        "models",
    )
    data = {}
    for r in rows:
        check(
            len(r) == len(header)
            and r[0] not in data
            and all(x.strip() == x and x for x in r[:2])
            and set(r[2:]) <= set("01"),
            "scores",
        )
        data[r[0]] = list(map(int, r[2:]))
    check(1 <= len(data) <= 10000, "size")
    edits = {}
    rows = csv_rows(changes)
    check(next(rows, []) == ["item_id", "action"], "edits")
    for key, action in rows:
        check(key in data and key not in edits and action in ("replace", "drop"), "change")
        edits[key] = action
    rows = csv_rows(opened)
    check(next(rows, []) == ["item_id", "model", "hit"], "grades")
    grades = {}
    for key, m, val in rows:
        check(m in models and edits.get(key) == "replace" and val in ("0", "1"), "opening")
        j = models.index(m)
        check((key, j) not in grades and not data[key][j], "duplicate or impossible update")
        grades[key, j] = int(val)
    fixed = [sum(c[j] for i, c in data.items() if i not in edits) for j in range(len(models))]
    potential = [
        sum(1 - data[i][j] for i, t in edits.items() if t == "replace") for j in range(len(models))
    ]
    return models, fixed, potential, grades


def certify(fixed, potential, grades, k):
    check(type(k) is int and 1 <= k <= len(fixed), "cutoff")
    lo = fixed.copy()
    upper = [v + w for v, w in zip(fixed, potential, strict=True)]
    hi = upper.copy()
    for (_, j), v in grades.items():
        lo[j] += v
        hi[j] -= 1 - v
    groups = order(lo, k)
    # Check all single-column extrema. Any different prefix violates a
    # comparison and that comparison still fails at its column extremum.
    for j, x in enumerate(hi):
        test = lo.copy()
        test[j] = x
        if order(test, k) != groups:
            return None, None
    # Lower bound by disjoint opening costs. Each tie needs all its bits.
    tied = {m for g in groups if len(g) > 1 for m in g}
    cost = sum(potential[j] for j in tied)
    outside = set(range(len(fixed))).difference(*groups)
    for r, g in enumerate(groups):
        a = g[0]
        other = groups[r + 1][:1] if r + 1 < len(groups) else outside
        if not other:
            continue
        left = lo[a] if a in tied else fixed[a]
        need = sorted(
            [max(0, 1 + (lo[b] if b in tied else upper[b]) - left) for b in other], reverse=True
        )
        # Largest requirement counts each possible left hit once. Every
        # additional deficit beyond that capacity needs distinct right misses.
        cost += need[0] + sum(max(0, d - (hi[a] - left)) for d in need[1:])
    check(cost <= len(grades), "bound exceeds observed cost")
    return groups, cost


def read(folder, name, k, pin):
    files = [(folder / (name + s + ".csv")).read_bytes() for s in ("", "-edits", "-proof")]
    binding = dict(zip(["scores", "edits", "grades"], map(sha, files), strict=True), top=k)
    fingerprint = sha((json.dumps(binding, sort_keys=True, separators=(",", ":")) + "\n").encode())
    check(pin is None or pin == fingerprint, "digest changed")
    names, base, potential, grades = inputs(*files)
    groups, bound = certify(base, potential, grades, k)
    check(groups is not None, "order not established")
    return {
        "top": k,
        "ordered_groups": [[names[j] for j in g] for g in groups],
        "opened": len(grades),
        "lower_bound": bound,
        "minimum_proved": bound == len(grades),
        "sha256": fingerprint,
        "pin_checked": pin is not None,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    p.add_argument("--name", choices=["initial", "later", "redux"], default="later")
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--sha256")
    opts = p.parse_args()
    try:
        print(json.dumps(read(opts.folder, opts.name, opts.top, opts.sha256), indent=2))
    except (OSError, ValueError, csv.Error) as e:
        raise SystemExit("REJECT " + str(e)) from e
