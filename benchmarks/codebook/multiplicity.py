"""Post-hoc robustness to repeated columns. No changes to the original family."""

import argparse
import json
import sys
from collections import Counter, defaultdict
from math import comb
from pathlib import Path

import numpy as np
from scipy.stats import binomtest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))
from sources import acquire, require, result  # noqa: E402
from reprocheck.table_match import _partition, _profiles, _refine  # noqa: E402


def bundles(table):
    groups = defaultdict(list)
    for j, col in enumerate(table.T):
        groups[col.tobytes()].append(j)
    return list(groups.values())


def single(rows):
    return sum(v == 1 for v in Counter(row.tobytes() for row in rows).values())


def forced(table):
    cols = table.T.tolist()
    profiles = _profiles(cols)
    by_type = defaultdict(list)
    for j, p in enumerate(profiles):
        by_type[p].append(j)
    anchors = [(block[0], block[0]) for block in by_type.values() if len(block) == 1]
    c = [0] * len(table)
    for _ in range(3):
        c, _ = _refine(cols, cols, anchors, c, c)
    values = []
    for refine in (False, True):
        blocks = []
        # The class descriptors have one shared, fixed encoding within this table.
        # Any automorphism must therefore preserve the code for each descriptor.
        for block in by_type.values():
            palette = {}
            counts = []
            for j in block:
                x = cols[j]
                if refine:
                    buckets = defaultdict(list)
                    for label, color in zip(x, c):
                        buckets[label].append(color)
                    code = {
                        label: palette.setdefault(tuple(sorted(g)), len(palette))
                        for label, g in buckets.items()
                    }
                else:
                    code = Counter(x)
                counts.append([code[label] for label in x])
            blocks.append(np.sort(np.array(counts, dtype=np.int32), axis=0))
        signatures = np.vstack(blocks).T
        values.append(single(signatures))
    upper = single(table)
    lower = sum(x == 1 for x in Counter(c).values())
    require(max(lower, *values) <= upper, "impossible bounds")
    return {
        "unique_histogram_columns": len(anchors),
        "initial_lower": lower,
        "frequency": values[0],
        "refined": values[1],
        "lower": max(lower, *values),
        "upper": upper,
    }


def run(raw):
    acquire(raw)
    x, y, z = (
        np.load(raw / filename, allow_pickle=False)
        for filename in ["predictions.npy", "oracle.npy", "selector_predictions.npy"]
    )
    j = 58
    require(np.all(z[:, j] == x[:, j] + 1) and np.count_nonzero(z != x) == len(x), "shift")
    same = bundles(x)
    require(same == bundles(z) and [j] in same, "different duplicate classes")
    representatives = [g[0] for g in same]
    scores = [x == y, z == y]
    records = {}
    for name, selected, family in [
        ("all", list(range(x.shape[1])), comb(x.shape[1], 2)),
        ("collapsed_fixed", representatives, comb(x.shape[1], 2)),
        ("collapsed_reduced", representatives, comb(len(same), 2)),
    ]:

        def decision(a, b):
            wins, losses = int((a & ~b).sum()), int((~a & b).sum())
            if wins + losses and binomtest(wins, wins + losses).pvalue <= 0.05 / family:
                return 1 if wins > losses else -1
            return 0

        reversed_peers = []
        for k in selected:
            if (
                k != j
                and decision(scores[0][:, j], scores[0][:, k])
                * decision(scores[1][:, j], scores[1][:, k])
                == -1
            ):
                reversed_peers.append(k + 1)
        records[name] = {
            "families": family,
            "models": len(selected),
            "rank": [
                1 + int(np.count_nonzero(t[:, selected].sum(axis=0) > t[:, j].sum()))
                for t in scores
            ],
            "reversals": len(reversed_peers),
            "peers_one_based": reversed_peers,
        }
    meta = json.loads((HERE.parent / "reassessment/results/diagnostic.json").read_bytes())
    return {
        "raw_groups": [
            {"columns": [k + 1 for k in g], "names": [meta["models"][k] for k in g]}
            for g in same
            if len(g) > 1
        ],
        "distinct_partition_counts": [
            len({_partition(col, range(len(t))) for col in t.T.tolist()}) for t in (x, z)
        ],
        "distinct_correctness_counts": [len(bundles(t)) for t in scores],
        "rows": forced(x),
        "sensitivity": records,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    report = run(args.raw)
    result("multiplicity", report, args.create)
    print(report["rows"])
    print([g["columns"] for g in report["raw_groups"]])
    print([(k, r["rank"], r["reversals"]) for k, r in report["sensitivity"].items()])
