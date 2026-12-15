"""Order-free transcript check against pinned public panels. Uses no ReproCheck code."""

import argparse
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

PINS = {
    "424734d7baa528dcedc8995e935c1370237bf786ae4aed48122960da7d615753",
    "26c3488b4482d3c67062627006f2eb1bf3e57d62581e82022e6447f8f5794ddf",
    "4298408d7439e96dc0e97dd279f809b7e6d27c5f5f934090616f86d1528f098a",
}


def check(b):
    if not b:
        raise ValueError("unexpected audit file")


def encoded(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def load(path):
    def pairs(rows):
        check(len(dict(rows)) == len(rows))
        return dict(rows)

    with path.open("rb") as f:
        raw = f.read(4_000_001)
    check(len(raw) <= 4_000_000)
    obj = json.loads(raw, object_pairs_hook=pairs)
    check(type(obj) is dict)
    return obj


def prices(ids, log):
    if log["schema"] == "reprocheck.one-error.v1":
        check(set(log) == {"schema", "panel_sha256", "replies"} and type(log["replies"]) is list)
        out = {k: [0, 0] for k in ids}
        for row in log["replies"]:
            check(
                type(row) is list
                and len(row) == 2
                and type(row[0]) is str
                and row[0] in out
                and type(row[1]) is bool
            )
            out[row[0]][int(not row[1])] += 1
        return out
    check(
        log["schema"] == "reprocheck.ballots.v1"
        and set(log) == {"schema", "panel_sha256", "readings", "ballots"}
    )
    n = log["ballots"]
    check(type(n) is int and 1 <= n <= 101 and type(log["readings"]) is list)
    counts = {k: [[0, 0] for _ in range(n)] for k in ids}
    for row in log["readings"]:
        check(type(row) is list and len(row) == 3)
        k, i, y = row
        check(type(k) is str and k in counts and type(i) is int and 1 <= i <= n and type(y) is bool)
        counts[k][i - 1][int(not y)] += 1
    out = {}
    for k, items in counts.items():
        vals = [sum(a for a, b in items)]
        for d in sorted(b - a for a, b in items):
            vals.append(vals[-1] + d)
        out[k] = [min(vals[n // 2 + 1 :]), min(vals[: n // 2 + 1])]
    return out


def sgn(x):
    return (x > 0) - (x < 0)


def audit(panel, log):
    digest = sha256(encoded(panel)).hexdigest()
    check(digest in PINS and digest == log.get("panel_sha256") and "schema" in log)
    edits = dict(panel["edits"])
    cost = prices(edits, log)
    floor = sum(min(pair) for pair in cost.values())
    base = {k for k, (x, y) in cost.items() if y < x}
    alt = None
    groups = []
    models = panel["models"]
    subjects = panel["subjects"]
    langs = panel["languages"]
    comparisons = 0
    for name in sorted(subjects) + (["*"] if len(subjects) > 1 else []):
        items = [r for sub, group in subjects.items() if name in ("*", sub) for r in group]
        for lang in langs + (["*"] if len(langs) > 1 else []):
            scores = [0] * len(models)
            deltas = {}
            for k, y, rows, _ in items:
                change = [0] * len(models)
                z = edits.get(k)
                for tag, preds in zip(langs, rows, strict=True):
                    if lang not in (tag, "*"):
                        continue
                    for i, x in enumerate(preds):
                        scores[i] += x == (z if k in base else y)
                        if z is not None:
                            change[i] += (x == z) - (x == y)
                if z is not None:
                    deltas[k] = change
            groups.append(
                dict(
                    subject=name,
                    language=lang,
                    tiers=[
                        [m for m, v in zip(models, scores, strict=True) if v == score]
                        for score in sorted(set(scores), reverse=True)
                    ],
                )
            )
            for i, j in combinations(range(len(models)), 2):
                comparisons += 1
                gap = scores[i] - scores[j]
                # Every toggle adds its own excess mismatch price. The
                # floor includes even decisions outside this subject.
                dp = {gap: (floor, ())}
                for k, row in deltas.items():
                    step = (row[i] - row[j]) * (-1 if k in base else 1)
                    if not step:
                        continue
                    extra = abs(cost[k][0] - cost[k][1])
                    for v, (w, ids) in list(dp.items()):
                        cand = (w + extra, ids + (k,))
                        if v + step not in dp or cand < dp[v + step]:
                            dp[v + step] = cand
                for v, (w, ids) in dp.items():
                    if sgn(v) != sgn(gap) and (alt is None or w < alt["mismatches"]):
                        alt = dict(
                            mismatches=w,
                            subject=name,
                            language=lang,
                            pair=[i, j],
                            gap=gap,
                            other_gap=v,
                            toggle=list(ids),
                        )
    consistent = floor <= 1
    fixed = consistent and (alt is None or alt["mismatches"] > 1)
    return dict(
        panel_sha256=digest,
        minimum_inconsistent_readings=floor,
        compatible_with_budget=consistent,
        ranking_forced=fixed,
        comparisons=comparisons,
        ranking=groups if fixed else [],
        one_minimum_choice=sorted(base),
        nearest_other=alt,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("panel", type=Path)
    ap.add_argument("session", type=Path)
    ap.add_argument("--report", type=Path)
    args = ap.parse_args()
    result = audit(load(args.panel), load(args.session))
    if args.report:
        out = load(args.report)
        check(
            out["session"] == load(args.session)
            and out["finished"] is True
            and result["ranking_forced"]
            and result["ranking"] == out["rankings"]
        )
    result.pop("ranking")
    print(json.dumps(result, sort_keys=True))
    if not result["ranking_forced"]:
        raise SystemExit(1)
