"""Tighten proof size bounds. Floating point proposes, exact integers certify."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from sources import ROOT, dump, inputs, require
from verify_offline import edges

SCALE = 1000000
WEIGHTS = ((1, 0), (0, 1), (1, 1), (20, 21), (2, 3))


def constraints(matrix, flags, rows, need):
    weights = []
    limits = []
    ids = []
    checks = []
    for j, r in enumerate(rows):
        i, k, a, b, da, db = r[:6]
        left = matrix[:, i] & ~matrix[:, k]
        right = matrix[:, k] & ~matrix[:, i]
        x, y = a - da, b - db
        target = bool(r[7])
        require(
            [
                int(left.sum()),
                int(right.sum()),
                int((left & flags).sum()),
                int((right & flags).sum()),
            ]
            == [a, b, da, db],
            "sources",
        )
        require(target == (x >= need[y] or y >= need[x]), "test")
        for d, (leader, trailer, p, q) in enumerate(((left, right, x, y), (right, left, y, x))):
            # For a rejection protect only the realized winning direction.
            if target and p < need[q]:
                continue
            if target:
                first = leader & ~flags
                second = trailer & flags
                # Hide u kept wins, v excluded losses.
                envelope = [p - need[q + v] for v in range(int(second.sum()) + 1)]
            else:
                first = leader & flags
                second = trailer & ~flags
                # Hide u excluded wins, v kept losses.
                envelope = [need[q - v] - 1 - p for v in range(q + 1)]
            m = int(first.sum())
            # Retain the exact boundary to validate the proposed omission set.
            checks.append((first, second, envelope))
            pts = [(min(m, bound), v) for v, bound in enumerate(envelope) if bound >= 0]
            for w, (lcoef, rcoef) in enumerate(WEIGHTS):
                cap = max(lcoef * u + rcoef * v for u, v in pts)
                row = first.astype(np.int8) * lcoef + second.astype(np.int8) * rcoef
                if cap < int(row.sum()):
                    ids.append((j, d, w))
                    weights.append(row)
                    limits.append(cap)
    return np.stack(weights), np.array(limits), ids, checks


def candidate(A, b, checks):
    from scipy.optimize import linprog
    from scipy.sparse import csr_matrix

    n = A.shape[1]
    possible = ~(A[b == 0] > 0).any(axis=0)
    reduced = A[:, possible]
    active = reduced.sum(axis=1) > b
    lp = linprog(
        -np.ones(int(possible.sum())),
        A_ub=csr_matrix(reduced[active]),
        b_ub=b[active],
        bounds=(0, 1),
        method="highs-ds",
    )
    require(lp.success, "LP failed")
    prices = np.zeros(len(b), dtype=np.int64)
    prices[active] = np.rint(np.maximum(0, -lp.ineqlin.marginals) * SCALE).astype(np.int64)
    prices[b == 0] = SCALE
    available = np.flatnonzero(possible)
    # Verify the true nonlinear constraints while hiding labels in LP order.
    first = np.array([x[0] for x in checks]).T
    second = np.array([x[1] for x in checks]).T
    envelope = np.full((len(checks), 1 + max(len(e) for _, _, e in checks)), -1, dtype=int)
    for i, (_, _, e) in enumerate(checks):
        envelope[i, : len(e)] = e
    order = available[np.argsort(-np.round(lp.x, 8), kind="stable")]
    u = np.zeros(len(checks), dtype=int)
    v = np.zeros(len(checks), dtype=int)
    idx = np.arange(len(checks))
    hidden = []
    for r in order:
        a, c = u + first[r], v + second[r]
        if (a <= envelope[idx, c]).all():
            u, v = a, c
            hidden.append(int(r))
    return {
        "weights": [[int(i), int(prices[i])] for i in np.flatnonzero(prices)],
        "hidden": sorted(hidden),
        "items": n,
    }


def price_bound(A, b, values):
    # Exact integer dual, including unit upper bounds on each hidden variable.
    prices = np.zeros(len(b), dtype=np.int64)
    for j, w in values:
        require(
            type(j) is int
            and 0 <= j < len(b)
            and type(w) is int
            and 0 < w <= 100 * SCALE
            and not prices[j],
            "invalid price",
        )
        prices[j] = w
    deficits = np.maximum(SCALE - prices @ A, 0)
    numerator = int(prices @ b) + int(deficits.sum())
    return numerator


def check(A, b, ids, checks, cert):
    n = cert["items"]
    require(n == A.shape[1] and n == 10000, "wrong size")
    numerator = price_bound(A, b, cert["weights"])
    lower = n - numerator // SCALE
    hidden = cert["hidden"]
    require(
        sorted(set(hidden)) == hidden and all(type(x) is int and 0 <= x < n for x in hidden),
        "bad IDs",
    )
    upper = n - len(hidden)
    for first, second, envelope in checks:
        u, v = int(first[hidden].sum()), int(second[hidden].sum())
        require(u <= envelope[v], "counterexample to the proposed certificate")
    require(lower <= upper, "inverted dual")
    return {
        "lower": lower,
        "upper": upper,
        "scale": SCALE,
        "numerator": numerator,
        "inequalities": len(ids),
        "nonzero": len(cert["weights"]),
        "order_sha256": hashlib.sha256(json.dumps(ids).encode()).hexdigest(),
    }


def split_certificate(A, b, checks, solve):
    # Data-specific integer split chosen after inspecting the fractional relaxation.
    # Direction 112, at most 14 hidden rows versus at least 15. Both cases checked.
    first, second, _ = checks[112]
    group = (first | second).astype(np.int8)
    cert = {} if solve else json.loads((ROOT / "results/split.json").read_text())
    bounds = []
    for name, extra, cap in (("at_most", group, 14), ("at_least", -group, -15)):
        augmented = np.vstack([A, extra])
        rhs = np.append(b, cap)
        if solve:
            from scipy.optimize import linprog
            from scipy.sparse import csr_matrix

            free = ~(A[b == 0] > 0).any(axis=0)
            reduced = augmented[:, free]
            active = np.maximum(reduced, 0).sum(axis=1) > rhs
            lp = linprog(
                -np.ones(int(free.sum())),
                A_ub=csr_matrix(reduced[active]),
                b_ub=rhs[active],
                bounds=(0, 1),
                method="highs-ds",
            )
            require(lp.success, "split infeasible")
            prices = np.zeros(len(rhs), dtype=np.int64)
            prices[active] = np.rint(np.maximum(0, -lp.ineqlin.marginals) * SCALE).astype(np.int64)
            prices[rhs == 0] = SCALE
            cert[name] = [[int(i), int(prices[i])] for i in np.flatnonzero(prices)]
        bounds.append(price_bound(augmented, rhs, cert[name]))
    dump("split", cert)
    return bounds


def run(raw, solve):
    panels, rules, _ = inputs(raw)
    need = edges(10000)[1]
    report = {}
    exact = {}
    terms = {}
    for panel, matrix in panels.items():
        for rule, flags in rules.items():
            key = panel + "-" + rule
            pairs = json.loads((ROOT / "results" / (key + ".json")).read_text())
            selected = [pairs["values"][i] for i in pairs["ranked"][:158]]
            A, b, ids, checks = constraints(matrix, flags, selected, need)
            path = ROOT / "results" / ("witness-" + key + ".json")
            if solve:
                proof = candidate(A, b, checks)
            else:
                proof = json.loads(path.read_text())
            report[key] = check(A, b, ids, checks, proof)
            bounds = [report[key]["numerator"]]
            schemes = [proof["weights"]]
            if key == "5592-agreement":
                bounds = split_certificate(A, b, checks, solve)
                split = json.loads((ROOT / "results/split.json").read_text())
                schemes = [split["at_most"], split["at_least"]]
            terms[key] = []
            for scheme in schemes:
                translated = []
                for index, price in scheme:
                    if index == len(ids):
                        translated.append([-1, 0, 0, 0, price])
                    else:
                        rank, side, w = ids[index]
                        translated.append([rank, side, *WEIGHTS[w], price])
                terms[key].append(translated)
            lower = 10000 - max(bounds) // SCALE
            require(lower == report[key]["upper"], "gap remains")
            exact[key] = {"minimum": lower, "hidden": 10000 - lower, "dual_numerators": bounds}
            dump("witness-" + key, proof)
            print(key, report[key], flush=True)
    dump("dual", report)
    dump("exact", exact)
    dump("terms", terms)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--solve", action="store_true")
    run(**vars(parser.parse_args()))
