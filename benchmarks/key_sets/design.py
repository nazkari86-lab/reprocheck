"""Construct an answer-set certificate and an exact bound on its disclosure cost."""

import argparse
from fractions import Fraction
from math import lcm
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from reprocheck.key_sets import Items, certify  # noqa: E402
from reprocheck.batch_order import assertions, rank  # noqa: E402
from reprocheck.public_review import encode, require  # noqa: E402

MODES = ("open", "pairs", "joint")


def options(p, key, mode, deployed):
    if mode == "joint":
        vectors = sorted(set([tuple(key), tuple(deployed)]))
        return {"blocks": [{"items": p.ids, "options": [list(s) for s in vectors]}]}
    blocks = []
    for i, (old, actual, candidate) in enumerate(zip(p.old, key, deployed, strict=True)):
        values = (
            [v for v in range(p.classes) if v != old]
            if mode == "open" and candidate != actual
            else sorted({actual, candidate})
        )
        blocks.append({"items": [p.ids[i]], "options": [[v] for v in values]})
    return {"blocks": blocks}


def problem(p, key, k, mode):
    scores = p.totals(key)
    groups = rank(scores, k)
    claims = assertions(groups, len(p.names), k)
    slack = np.array([scores[a] - scores[b] - t for a, b, t in claims])
    left, right, _ = np.array(claims).T
    columns = []
    row = []
    labels = []
    for i, (old, true) in enumerate(zip(p.old, key, strict=True)):
        preds = np.array(p.predictions[i])

        def diff(v):
            return (preds[left] == v).astype(int) - (preds[right] == v).astype(int)

        base = diff(true)
        losses = {true: np.zeros_like(base)}
        for c in range(p.classes):
            if c == old or c == true:
                continue
            change = base - diff(c)
            losses[c] = change if mode == "joint" else np.maximum(0, change)
        if mode == "open" and len(losses) > 1:
            losses = {
                true: losses[true],
                next(v for v in losses if v != true): np.max(list(losses.values()), axis=0),
            }
        for v, x in losses.items():
            labels.append(v)
            columns.append(x)
            row.append(i)
    reward = np.array([int(key[i] != v) for i, v in zip(row, labels, strict=True)])
    incidence = (np.arange(len(key))[:, None] == row).astype(np.int32)
    return groups, slack, np.asarray(columns, dtype=np.int32).T, incidence, reward, labels


def prices(raw):
    # Round proposed dual multipliers only. The bound itself uses integers.
    small = [Fraction(max(0, float(v))).limit_denominator(1000) for v in raw]
    scale = lcm(*(q.denominator for q in small))
    if scale > 10**8:
        scale = 10**8
    return scale, [int(round(x * scale)) for x in small]


def upper(slack, loss, incidence, rewards, allowed, scale, w):
    total = sum(int(a) * b for a, b in zip(slack, w, strict=True))
    for g in incidence:
        total += max(
            int(rewards[j]) * scale - sum(int(loss[r, j]) * v for r, v in enumerate(w) if v)
            for j in np.flatnonzero((g != 0) & allowed)
        )
    return total // scale


def solve(p, key, k, mode):
    require(mode in MODES, "unknown mode")
    groups, slack, loss, incidence, reward, labels = problem(p, key, k, mode)
    n = len(key)
    res = milp(
        -reward,
        integrality=1,
        bounds=Bounds(0, 1),
        constraints=[LinearConstraint(loss, -np.inf, slack), LinearConstraint(incidence, 1, 1)],
        options={"mip_rel_gap": 0, "time_limit": 30},
    )
    require(res.x is not None, "no incumbent")
    chosen = np.rint(res.x).astype(int)
    require(
        np.all((chosen == 1) | (chosen == 0))
        and np.all(incidence @ chosen == 1)
        and np.all(loss @ chosen <= slack),
        "integer feasibility",
    )
    deployed = [labels[j] for j in np.flatnonzero(chosen)]
    optimum = int(chosen @ reward)
    data = options(p, key, mode, deployed)
    view = certify(p, data, k)
    require(
        view["order"] == [[p.names[j] for j in g] for g in groups]
        and len(view["fixed_keys"]) == n - optimum,
        "witness",
    )

    def bound(allowed, depth=0):
        f = linprog(
            -reward,
            A_ub=loss,
            b_ub=slack,
            A_eq=incidence,
            b_eq=np.ones(n),
            bounds=np.column_stack((np.zeros(len(reward)), allowed.astype(int))),
        )
        if f.status == 2:
            # A nonnegative combination that all allowed vectors violate
            # rules out this entire branch, even with signed losses.
            t = linprog(
                np.r_[np.zeros(len(reward)), 1],
                A_ub=np.column_stack((loss, -np.ones(len(slack)))),
                b_ub=slack,
                A_eq=np.column_stack((incidence, np.zeros(n))),
                b_eq=np.ones(n),
                bounds=[(0, int(ok)) for ok in allowed] + [(0, None)],
            )
            require(t.success, "separation failure")
            scale, w = prices(-t.ineqlin.marginals)
            require(
                upper(slack, loss, incidence, reward * 0, allowed, scale, w) < 0,
                "no exact separator",
            )
            return 0, {"infeasible": w}
        require(f.success, "relaxation failed")
        scale, w = prices(-f.ineqlin.marginals)
        u = upper(slack, loss, incidence, reward, allowed, scale, w)
        if u <= optimum or depth >= 24 or not res.success:
            return u, {"scale": scale, "weights": w}
        j = int(np.argmax(np.minimum(f.x, 1 - f.x)))
        require(allowed[j] and 1e-7 < f.x[j] < 1 - 1e-7, "fractional branching unavailable")
        row = incidence[:, j].argmax()
        no = allowed.copy()
        no[j] = False
        yes = allowed.copy()
        yes[incidence[row] != 0] = False
        yes[j] = True
        a, reject = bound(no, depth + 1)
        b, accept = bound(yes, depth + 1)
        return max(a, b), {"split": [int(row), labels[j]], "reject": reject, "accept": accept}

    up, proof = bound(np.ones(len(reward), bool))
    require(up >= optimum, "broken bound")
    return {
        "alternative": deployed,
        "fixed": n - optimum,
        "lower": n - up,
        "worlds": view["possible_keys"],
        "bound": proof,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", required=True, type=Path)
    ap.add_argument("--reference", required=True, type=Path)
    ap.add_argument("--top", required=True, type=int)
    ap.add_argument("--mode", required=True, choices=MODES)
    ap.add_argument("--out", required=True, type=Path)
    opt = ap.parse_args()
    from reprocheck.public_review import read_object
    from reprocheck.key_sets import PANEL

    p = Items.parse(read_object(opt.panel.read_bytes(), PANEL))
    key = read_object(opt.reference.read_bytes(), {"labels"})["labels"]
    result = solve(p, key, opt.top, opt.mode)
    obj = options(p, key, opt.mode, result["alternative"])
    with opt.out.open("xb") as handle:
        handle.write(encode(obj))
    print("fixed bounds", result["lower"], result["fixed"], "possible keys", result["worlds"])
