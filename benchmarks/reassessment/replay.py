"""Rebuild the frozen rankings first, then open ReaL and score the new panels."""

import argparse
import hashlib
import json
from itertools import combinations
from pathlib import Path
from statistics import median

import numpy as np
from alignment import N
from fetch import acquire, check_result, encode, require
from rank import counts, decisions, freeze


def labels(raw, fetch):
    digest = acquire(raw, fetch=fetch, revised=True)["real.json"]
    real = json.loads((raw / "real.json").read_bytes())
    require(type(real) is list and len(real) == N, "wrong ReaL length")
    accepted = np.zeros((N, 1001), dtype=bool)
    for i, row in enumerate(real):
        require(
            type(row) is list
            and all(type(j) is int and 0 <= j < 1000 for j in row)
            and len(row) == len(set(row)),
            "malformed ReaL entry",
        )
        accepted[i, row] = True
    # Last column remains False, including for the out-of-vocabulary sentinel -1.
    return digest, accepted


def compare(first, last):
    gaining = [i for i, (x, y) in enumerate(zip(first, last, strict=True)) if not x and y]
    losing = [i for i, (x, y) in enumerate(zip(first, last, strict=True)) if x and not y]
    return {
        "to_reject": len(gaining),
        "to_retain": len(losing),
        "changed": len(gaining) + len(losing),
    }, set(gaining + losing)


def evaluate(engine, scores, base, full):
    final = counts(scores)
    new, _ = decisions(final, engine)
    report, flips = compare(base["reject"], new)
    report["rejections"] = sum(new)
    report["decision_sha256"] = hashlib.sha256(encode(new)).hexdigest()
    report["counts_sha256"] = hashlib.sha256(encode(final)).hexdigest()
    k = (len(final) + 19) // 20
    report.update(budget=k, expected_random_hits=round(k * len(flips) / len(final), 5), methods={})
    for name, rank in base["rank"].items():
        hits = sum(j in flips for j in rank[:k])
        report["methods"][name] = {
            "hits": hits,
            "missed": len(flips) - hits,
            "recall": round(hits / len(flips), 7) if flips else None,
            "precision": round(hits / k, 7),
        }
    hits = report["methods"]["exclusion"]["hits"]
    report["exclusion_at_least_90pct"] = 10 * hits >= 9 * len(flips) if flips else None
    report["exclusion_strictly_best"] = all(
        hits > m["hits"] for name, m in report["methods"].items() if name != "exclusion"
    )
    if full:
        minimum = []
        for r, ((a, b), d) in enumerate(zip(final, base["different"], strict=True)):
            proof = engine.minimum(a, b, d - a - b, d)
            require(proof is not None and proof.reject == new[r], "certificate decision")
            x, y, z = proof[1:]
            require(x <= a and y <= b and z <= d - a - b, "unavailable certificate")
            cutoff = engine.critical[d - z]
            require(
                (max(x, y) >= d - z - cutoff) if new[r] else min(x, y) > cutoff,
                "insufficient certificate",
            )
            minimum.append(proof.size)
        indices = base["rank"]["exclusion"][:k]
        report["minimum"] = {
            "median": median(minimum),
            "top_median": median(minimum[i] for i in indices),
            "sum": sum(minimum),
            "different_median": median(base["different"]),
            "sha256": hashlib.sha256(encode(minimum)).hexdigest(),
        }
    return report, new


def sensitivity(flags, decisions_by_name, mask):
    outcome = {}
    for name, scored in flags.items():
        hits = scored.sum(axis=0)
        n = int(hits[58])
        outcome[name] = {"hits": n, "rank": int(1 + np.sum(hits > n))}
    report, _ = compare(decisions_by_name["literal"], decisions_by_name["shifted"])
    return {"size": int(mask.sum()), **outcome, **report}


def replay(raw, fetch=False, create=False):
    engine, orig, panels, ranks = freeze(raw, fetch)
    digest, real = labels(raw, fetch)
    keep = real.any(axis=1)
    result = {
        "revised_sha256": digest,
        "empty": int((~keep).sum()),
        "multiple": int((real.sum(axis=1) > 1).sum()),
        "original_absent_nonempty": int((keep & ~real[np.arange(N), orig]).sum()),
        "panels": {name: {} for name in panels},
    }
    result["offset"] = {}
    for mode in ["original", "empty", "full"]:
        outputs = {}
        verdict = {}
        for name, pred in panels.items():
            if mode == "full":
                scores = real[np.arange(N)[:, None], pred]
            else:
                scores = pred == orig[:, None]
                if mode == "empty":
                    scores &= keep[:, None]
            if mode == "original":
                verdict[name] = ranks[name]["reject"]
            else:
                result["panels"][name][mode], verdict[name] = evaluate(
                    engine, scores, ranks[name], mode == "full"
                )
            if name in ("literal", "shifted"):
                outputs[name] = scores
        if outputs:
            result["offset"][mode] = sensitivity(
                outputs, verdict, np.ones(N, bool) if mode == "original" else keep
            )
            indices = [i for i, pair in enumerate(combinations(range(102), 2)) if 58 not in pair]
            require(
                [verdict["literal"][i] for i in indices]
                == verdict["omitted"]
                == [verdict["shifted"][i] for i in indices],
                "unaffected pairs changed",
            )
    check_result("summary", result, create)
    for name, panel in result["panels"].items():
        for mode, row in panel.items():
            print(
                name,
                mode,
                "changes",
                row["changed"],
                "budget",
                row["budget"],
                "hits",
                {k: v["hits"] for k, v in row["methods"].items()},
            )
    print("OFFSET", result["offset"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    replay(args.raw, args.fetch, args.create)
