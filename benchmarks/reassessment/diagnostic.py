"""Post-hoc direction check. The primary offset diagnostic needs no image join."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from fetch import HERE, RESULTS, SOURCES, check_file, check_result, require
from scipy.stats import binomtest

sys.path.insert(0, str(HERE.parents[1] / "src"))
from reprocheck.class_audit import audit_columns, compare_flags
from reprocheck.review_risk import mask


def verify_tables(result, expected, old, new, models):
    require(result["hits"] == [int(old.sum()), int(new.sum())], "hits")
    for row in result["comparisons"]:
        peer = models[:, row["peer"]]
        for name, pred in [("literal", old), ("alternative", new)]:
            a, b = int((pred & ~peer).sum()), int((peer & ~pred).sum())
            sig = a + b > 0 and binomtest(a, a + b).pvalue <= 0.05
            require(row[name] == [a, b, (1 if a > b else -1) if sig else 0], "paired counts")
    require(result["rank"] == [expected[name]["rank"] for name in ("literal", "shifted")], "rank")
    require(result["rejection_changes"] == expected["changed"], "decision change")
    require(
        result["hits"] == [expected[name]["hits"] for name in ("literal", "shifted")], "agreement"
    )


def diagnostic(raw, create):
    sources = {
        key: check_file(raw / key, SOURCES[key])
        for key in ("oracle.npy", "predictions.npy", "overview.csv")
    }
    y = np.load(raw / "oracle.npy", allow_pickle=False).reshape(-1)
    raw_predictions = np.load(raw / "predictions.npy", allow_pickle=False)
    summary = json.loads((RESULTS / "summary.json").read_bytes())
    lines = [s.rsplit(",", 1) for s in (raw / "overview.csv").read_text().splitlines()]
    data = audit_columns(y.tolist(), raw_predictions.T.tolist(), 1000)
    (candidate,) = data["candidates"]
    j = candidate["index"]
    require(j == 58 and candidate["offset"] == 1, "column")
    scores = raw_predictions == y[:, None]
    new = raw_predictions[:, j] + 1 == y
    verify_tables(candidate, summary["offset"]["original"], scores[:, j], new, scores)
    totals = scores.sum(axis=0).tolist()
    require(
        all(
            abs(x / len(y) - float(line[1])) < 1e-12 for x, line in zip(totals, lines, strict=True)
        ),
        "overview mismatch",
    )
    result = {
        "inputs": sources,
        "models": [row[0] for row in lines],
        "totals": totals,
        "audit": data,
    }
    check_result("diagnostic", result, create)
    print(
        "DIRECT",
        candidate["hits"],
        candidate["rank"],
        candidate["rejection_changes"],
        candidate["significant_reversals"],
        "NO IMAGE JOIN",
    )
    return result


def by_label(raw, create):
    from alignment import N, aligned
    from replay import labels

    summary = json.loads((RESULTS / "summary.json").read_bytes())
    orig, panels, align = aligned(raw)
    if not align["gate"]["passed"]:
        return
    _, real = labels(raw, False)
    keep = real.any(axis=1)
    col = 58
    v = panels["literal"]
    alt = panels["shifted"][:, col]
    result = {}
    for key in ("original", "empty", "full"):
        if key == "full":
            scores = real[np.arange(N)[:, None], v]
            new = real[np.arange(N), alt]
        else:
            scores = v == orig[:, None]
            new = alt == orig
            if key == "empty":
                scores &= keep[:, None]
                new &= keep
        flags = [mask(map(int, np.flatnonzero(c))) for c in scores.T]
        change = compare_flags(flags[col], mask(map(int, np.flatnonzero(new))), flags, col, N)
        old = scores[:, col]
        verify_tables(change, summary["offset"][key], old, new, scores)
        gains = np.bincount(orig[new], minlength=1000) - np.bincount(orig[old], minlength=1000)
        result[key] = {
            "candidate": change,
            "class_gain": int((gains > 0).sum()),
            "class_loss": int((gains < 0).sum()),
            "class_tie": int((gains == 0).sum()),
            "acquired": int((new & ~old).sum()),
            "lost": int((old & ~new).sum()),
            "same_correct": int((old & new).sum()),
        }
        print(
            key,
            "significant reversals",
            change["significant_reversals"],
            "gained",
            result[key]["acquired"],
            "lost",
            result[key]["lost"],
        )
    direct = json.loads((RESULTS / "diagnostic.json").read_bytes())["audit"]["candidates"][0]
    require(
        result["original"]["candidate"]
        == {k: v for k, v in direct.items() if k not in ("index", "offset")},
        "original row-order invariance failed",
    )
    check_result("directions", result, create)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--create", action="store_true")
    ap.add_argument("--also-revised", action="store_true")
    args = ap.parse_args()
    diagnostic(args.raw, args.create)
    if args.also_revised:
        by_label(args.raw, args.create)
