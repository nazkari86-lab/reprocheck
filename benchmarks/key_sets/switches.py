"""Post-hoc experiment with independently switchable singletons and item pairs."""

from itertools import combinations
from pathlib import Path
import argparse
import json

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp, linprog
from scipy.sparse import csc_matrix

from design import HERE, Items, certify, problem, prices, require, encode, options
from fetch import digest


def pack(p, key, changes):
    blocks = []
    covered = set()
    for row in changes:
        ids = [i for i, c in row]
        covered.update(ids)
        alt = [v for _, v in row]
        blocks.append(
            {"items": [p.ids[i] for i in ids], "options": sorted([[key[i] for i in ids], alt])}
        )
    blocks.extend(
        {"items": [s], "options": [[key[i]]]} for i, s in enumerate(p.ids) if i not in covered
    )
    return {"blocks": sorted(blocks, key=lambda b: b["items"])}


def build(p, key):
    _, slack, loss, incidence, values, labels = problem(p, key, 5, "joint")
    n = len(key)
    threshold = sum(loss[:, ix != 0].max(axis=1) for ix in incidence)
    active = slack < threshold
    # If two options have identical signed losses on every binding row,
    # one representative suffices, even when paired with a second item.
    single = []
    candidates = []
    for i in range(n):
        record = {}
        for j in np.flatnonzero(incidence[i] * values):
            d = loss[active, j]
            record.setdefault(tuple(d), ([(i, labels[j])], d))
        single.append(list(record.values()))
        candidates.extend(record.values())
    for a, b in combinations(single, 2):
        best = {}
        for row, va in a:
            for other, vb in b:
                cost = np.maximum(0, va + vb)
                best.setdefault(tuple(cost), (row + other, cost))
        candidates.extend(best.values())
    matrix = np.zeros((n + int(active.sum()), len(candidates)), np.int32)
    gains = []
    for j, (row, v) in enumerate(candidates):
        for i, c in row:
            matrix[i, j] = 1
        matrix[n:, j] = np.maximum(0, v)
        gains.append((n + 1) * len(row) + 1)
    scores = np.array(gains)
    cap = np.r_[np.ones(n, dtype=int), slack[active]]
    graph = csc_matrix(matrix)
    sol = milp(
        -scores,
        integrality=1,
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(graph, -np.inf, cap),
        options={"mip_rel_gap": 0, "time_limit": 50},
    )
    require(sol.x is not None, "no switch solution")
    used = np.rint(sol.x).astype(int)
    require(np.all(matrix @ used <= cap) and set(used) <= set([0, 1]), "switch packing")
    chosen = [candidates[j][0] for j in np.flatnonzero(used)]
    actual = int(used @ scores)
    lp = linprog(-scores, A_ub=graph, b_ub=cap)
    require(lp.success, "switch LP")
    scale, w = prices(-lp.ineqlin.marginals)
    # Fix any downward rounding in a dual coordinate conservatively.
    residual = np.maximum(0, scores * scale - np.asarray(w, dtype=np.int64) @ matrix)
    for j in np.flatnonzero(residual):
        w[candidates[j][0][0][0]] += int(residual[j])
    limit = sum(a * int(b) for a, b in zip(w, cap, strict=True)) // scale
    mask = np.zeros(len(slack), np.int64)
    mask[active] = w[n:]
    bound = {"scale": scale, "items": w[:n], "claims": mask.tolist()}
    public = pack(p, key, chosen)
    verdict = certify(p, public, 5)
    require(verdict["status"] == "certified", "wrong switches")
    return {
        "changes": chosen,
        "objective": actual,
        "bound": bound,
        "upper": limit,
        "fixed": len(verdict["fixed_keys"]),
        "switches": len(chosen),
    }


def larger(p, key, alternative):
    fixed = [i for i, (a, b) in enumerate(zip(key, alternative, strict=True)) if a == b]
    vectors = [key, alternative]
    _, slack, loss, incidence, reward, labels = problem(p, key, 5, "joint")
    while fixed:
        gains = reward * np.sum(incidence[fixed], axis=0)
        sol = milp(
            -gains,
            integrality=1,
            bounds=Bounds(0, 1),
            constraints=[LinearConstraint(loss, -np.inf, slack), LinearConstraint(incidence, 1, 1)],
            options={"mip_rel_gap": 0, "time_limit": 30},
        )
        require(sol.x is not None, "extra vector")
        keep = np.rint(sol.x).astype(int)
        if gains @ keep == 0:
            break
        v = [labels[i] for i in np.flatnonzero(keep)]
        require(len(v) == len(key) and np.all(incidence @ keep == 1), "invalid vector")
        vectors.append(v)
        fixed = [i for i in fixed if v[i] == key[i]]
    public = {"blocks": [{"items": p.ids, "options": sorted(vectors)}]}
    view = certify(p, public, 5)
    require(view["status"] == "certified" and len(view["fixed_keys"]) == len(fixed), "extra key")
    return vectors[2:]


def run(folder):
    main = json.loads((HERE / "results.json").read_bytes())
    output = {}
    for name, row in json.loads((HERE / "panels.json").read_bytes()).items():
        p = Items.parse(row["panel"])
        key = row["reference"]
        result = build(p, key)
        anchor = main[name + "-5"]["joint"]
        result["extra"] = larger(p, key, anchor["alternative"]) if anchor["fixed"] else []
        print(
            name,
            "fixed",
            result["fixed"],
            "switches",
            result["switches"],
            "bounds",
            result["objective"],
            result["upper"],
            "extra",
            len(result["extra"]),
            flush=True,
        )
        output[name] = result
        if folder:
            path = Path(folder) / name
            with (path / "linked.json").open("xb") as f:
                f.write(encode(pack(p, key, result["changes"])))
            if result["extra"]:
                doc = options(p, key, "joint", anchor["alternative"])
                doc["blocks"][0]["options"] = sorted([key, anchor["alternative"], *result["extra"]])
                with (path / "extended.json").open("xb") as f:
                    f.write(encode(doc))
    return output


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--create", action="store_true")
    ap.add_argument("--export", type=Path)
    opt = ap.parse_args()
    blob = encode(run(opt.export))
    out = HERE / "switches.json"
    if opt.create:
        with out.open("xb") as f:
            f.write(blob)
    require(out.read_bytes() == blob, "alternate switch solution, run verify.py")
    print("MATCH switches", digest(blob))
