"""Independent integer programs, one binary variable per potential opening."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csc_matrix

ROOT = Path(__file__).resolve().parent


def check(condition, why):
    if not condition:
        raise ValueError(why)


def tier(values, k):
    cutoff = sorted(values, reverse=True)[k - 1]
    return [
        [int(i) for i in np.flatnonzero(values == value)]
        for value in sorted(set(values), reverse=True)
        if value >= cutoff
    ]


def expand(f):
    n = len(f["ids"])

    def bits(s):
        return np.array([int(c) for c in f"{int(s, 16):0{n}b}"[::-1]])

    old = np.array([bits(c) for c in f["columns"]]).T
    new = np.array([bits(c) for c in f["new_hits"]]).T
    edit = bits(f["replaced"])
    out = bits(f["dropped"])
    base = (1 - out - edit) @ old
    u = (1 - old) * edit[:, None]
    check((new <= u).all() and max(edit + out) == 1, "mask")
    return old, out, base, u, new


def verify(f, r, k):
    old, out, base, u, new = expand(f)
    scores = base + new.sum(axis=0)
    groups = tier(scores, k)
    for policy, hits in (
        ("original", old.sum(axis=0)),
        ("old_keys", (1 - out) @ old),
        ("remove_edits", base),
        ("corrected", scores),
    ):
        check(hits.tolist() == r["hits"][policy] and tier(hits, k) == r["order"][policy], "scores")
    i, j = np.nonzero(u)
    actual = new[i, j]
    known = {(a, b): c for a, b, c in r["proof"]}
    check(len(known) == r["minimum"] == len(r["proof"]) and len(i) == r["all"], "sizes")
    chosen = np.array([int((x, y) in known) for x, y in zip(i, j, strict=True)])
    check(
        chosen.sum() == len(known) and all(new[a, b] == c for (a, b), c in known.items()), "opening"
    )
    optimistic = np.maximum(actual, 1 - chosen)
    maximum = base + u.sum(axis=0)
    # Compare every prefix member directly to every model at or below its tier.
    demands = [
        (a, b, int(scores[a] > scores[b]))
        for group in groups
        for a in group
        for b in range(len(scores))
        if a != b and scores[a] >= scores[b]
    ]
    rhs = np.array([t + maximum[b] - base[a] for a, b, t in demands])
    for goal, values in (("minimum", actual), ("public", optimistic)):
        rows = np.array(
            [((j == a) & (values == 1)) | ((j == b) & (values == 0)) for a, b, _ in demands],
            dtype=np.int32,
        )
        check((rows @ chosen >= rhs).all(), "not sufficient")
        if goal == "minimum" and chosen.any():
            # Every selected column is used by an inequality at equality.
            check(rows[rows @ chosen == rhs][:, chosen == 1].any(axis=0).all(), "redundant")
        constraints = LinearConstraint(csc_matrix(rows), rhs, np.inf)
        result = milp(
            np.ones(len(i)),
            integrality=1,
            bounds=Bounds(0, 1),
            constraints=constraints,
            options={"mip_rel_gap": 0},
        )
        check(
            result.success
            and abs(result.fun - r[goal]) < 1e-7
            and abs(result.mip_dual_bound - r[goal]) < 1e-7,
            "solver bound",
        )
        solution = np.rint(result.x).astype(int)
        check((rows @ solution >= rhs).all() and solution.sum() == r[goal], "solver feasible")


def supplement(f, r):
    from inputs import unpack

    p, truth = unpack(f)
    a = r["order"]["corrected"][0][0]
    proof = {(i, j): v for i, j, v in r["proof"]}
    hidden = sorted(c for c in truth if c[1] == a and c not in proof)
    check(len(hidden) == 11 and all(truth[c] == 0 for c in hidden), "winner")
    for bits in range(1 << len(hidden)):
        selected = {c: 0 for i, c in enumerate(hidden) if bits >> i & 1}
        bound = p.audit(proof | selected, 1)["lower_bound"]
        check(
            bound == (r["minimum"] if len(selected) == len(hidden) else r["public"]), "extra cost"
        )
    cheaper = []
    for cell in hidden:
        all_others = truth.copy()
        del all_others[cell]
        check(p.audit(all_others, 1)["lower_bound"] == r["public"], "necessity")
        changed = all_others | {cell: 1}
        compact = p.minimum(changed, 1)
        check(
            len(compact) == r["public"]
            and p.audit(compact, 1)["certified"] == r["order"]["corrected"],
            "counterexample",
        )
        cheaper.append(
            {"cell": list(cell), "smaller_proof": [[i, j, v] for (i, j), v in compact.items()]}
        )
    return {
        "additional_misses": [list(c) for c in hidden],
        "cost_to_show_optimality": len(hidden) + len(proof),
        "alternatives": cheaper,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    opt = ap.parse_args()
    fixtures, report = [
        json.loads((ROOT / f"{name}.json").read_bytes()) for name in ("fixtures", "report")
    ]
    gaps = {}
    for key, r in report.items():
        name, k = key.rsplit("-", 1)
        verify(fixtures[name], r, int(k))
        if r["minimum"] != r["public"]:
            check(k == "1" and name.startswith("redux"), "unexpected gap")
            gaps[key] = supplement(fixtures[name], r)
        print("PASS", key, r["minimum"], r["public"], flush=True)
    check(len(report) == 18 and len(gaps) == 2, "coverage")
    from inputs import save

    save("supplement-results", gaps, opt.create)
    print("PASS 36 MILPs, 4096 subsets, 22 counterexamples")
