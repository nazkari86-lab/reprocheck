"""Solve the public extension problem using only an order and response panel."""

import json
from pathlib import Path
from itertools import product
from math import comb

import numpy as np
from scipy.optimize import LinearConstraint, Bounds, milp

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent / "key_sets"


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def edges(order, m):
    for i, group in enumerate(order):
        if i:
            yield order[i - 1][0], group[0], 1
        for j in group[1:]:
            yield group[0], j, 0
            yield j, group[0], 0
    for j in sorted(set(range(m)).difference(*order)):
        yield order[-1][0], j, 1


def compute(panel, order):
    n = len(panel["rows"])
    w = panel["classes"] - 1
    fixed = panel["fixed"]
    domains = [[v for v in range(w + 1) if v != old] for _, old, _ in panel["rows"]]
    rows = [vs for _, _, vs in panel["rows"]]
    live = []
    upper = n
    obstruction = None
    for a, b, t in edges(order, len(fixed)):
        effect = np.array(
            [
                [int(x[a] == c) - int(x[b] == c) for c in d]
                for d, x in zip(domains, rows, strict=True)
            ]
        )
        lo = effect.min(axis=1)
        low = int(fixed[a] - fixed[b] - t + sum(lo))
        if low >= 0:
            continue
        gain = effect - lo[:, None]
        live.append((gain, low))
        width = gain.max(axis=1)
        high = int(low + sum(width))
        check(high >= 0, "impossible order")
        chosen = []
        for j in sorted(range(n), key=lambda j: -width[j]):
            chosen.append([j, domains[j][int(effect[j].argmin())]])
            high -= int(width[j])
            if high < 0:
                if len(chosen) - 1 < upper:
                    upper = len(chosen) - 1
                    obstruction = {"claim": [a, b, t], "assigned": chosen, "best_slack": high}
                break

    support = np.array([[x.count(c) for c in d] for d, x in zip(domains, rows, strict=True)])
    unconstrained = [d[int(v.argmax())] for d, v in zip(domains, support, strict=True)]

    def solve(radius, vote=False):
        if not live:
            return unconstrained if vote else [d[0] for d in domains]
        check(len(live) <= 12, "increase disjunction limit only for new data")
        one = LinearConstraint(np.repeat(np.eye(n), w, axis=1), 1, 1)
        for h in product([1, 2] if radius else [2], repeat=len(live)):
            mat = []
            need = []
            for (gain, low), cap in zip(live, h, strict=True):
                mat.append(np.minimum(gain, cap).ravel())
                need.append(radius * cap - low)
            cost = -support.ravel() if vote else np.zeros(n * w)
            result = milp(
                cost,
                integrality=1,
                bounds=Bounds(0, 1),
                constraints=[one, LinearConstraint(np.array(mat), need, np.inf)],
                options={"mip_rel_gap": 0, "time_limit": 15},
            )
            if result.status == 2:
                continue
            check(result.success, "unresolved solve")
            x = np.rint(result.x).astype(int).reshape(n, w)
            check(np.all(x.sum(axis=1) == 1) and np.all((x == 0) | (x == 1)), "invalid solution")
            check(np.all(np.array(mat) @ x.ravel() >= np.array(need)), "constraints")
            return [d[int(i.argmax())] for d, i in zip(domains, x, strict=True)]
        return None

    for r in range(upper, -1, -1):
        center = solve(r)
        if center is not None:
            break
    check(center is not None, "missing center")
    losses = []
    for gain, low in live:
        advantages = sorted(
            [int(g[d.index(c)]) for g, d, c in zip(gain, domains, center, strict=True)],
            reverse=True,
        )
        losses.append(low + sum(advantages[r:]))
    check(all(x >= 0 for x in losses), "uncertified ball")
    top = solve(0, True)
    check(top is not None, "missing vote")

    def valid(key):
        return all(
            low + sum(int(g[d.index(c)]) for g, d, c in zip(gain, domains, key, strict=True)) >= 0
            for gain, low in live
        )

    check(valid(top), "infeasible vote")
    return dict(
        lower=r,
        upper=upper,
        obstruction=obstruction,
        center=center,
        order=order,
        singles=n * w if r >= 1 else None,
        pairs=comb(n, 2) * w * w if r >= 2 else None,
        unrestricted=unconstrained,
        unrestricted_feasible=valid(unconstrained),
        vote=unconstrained if valid(unconstrained) else top,
    )


def run():
    raw = json.loads((STUDY / "panels.json").read_bytes())
    reports = json.loads((STUDY / "results.json").read_bytes())
    return {name: compute(row["panel"], reports[name + "-5"]["order"]) for name, row in raw.items()}


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    opt = ap.parse_args()
    output = run()
    for name, row in output.items():
        print(
            name,
            row["lower"],
            row["upper"],
            row["singles"],
            row["pairs"],
            row["unrestricted_feasible"],
        )
    path = HERE / "centers.json"
    data = (json.dumps(output, sort_keys=True, separators=(",", ":")) + "\n").encode()
    if opt.create:
        with path.open("xb") as f:
            f.write(data)
    check(path.read_bytes() == data, "solver witness drift")
