"""Second implementation of all online decisions. NumPy only, no ReproCheck imports."""

from hashlib import sha256
import json
from pathlib import Path
from statistics import median

import numpy as np

HERE = Path(__file__).resolve().parent


def check(ok):
    if not ok:
        raise ValueError("online reproduction failed")


def tiers(x, k):
    result = []
    for total in sorted(set(x.tolist()), reverse=True):
        result.append(np.flatnonzero(x == total).tolist())
        if sum(map(len, result)) >= k:
            return result
    raise ValueError("invalid prefix")


def decision(matrix, seen, excluded, k, unit):
    remaining = ~seen
    score = matrix[:, ~excluded].sum(1)
    order = tiers(score, k)
    edges = []
    for t, tier in enumerate(order):
        if t:
            edges.append((order[t - 1][0], tier[0], 1))
        for item in tier[1:]:
            edges.extend([(tier[0], item, 0), (item, tier[0], 0)])
    leftover = sorted(set(range(len(score))).difference(*order))
    edges.extend((order[-1][0], j, 1) for j in leftover)
    i, j, goal = np.array(edges).T
    delta = matrix[i] - matrix[j]
    # Observed retained differences and all adverse unknown differences.
    margin = delta[:, seen & ~excluded].sum(1) + np.minimum(0, delta[:, remaining]).sum(1)
    active = margin < goal
    if not active.any():
        return order, None
    importance = 1 + 1000 // (1 + score[i] - score[j] - goal)
    if unit:
        importance[:] = 1
    vote = (importance[active, None] * (delta[active] > 0)).sum(0)
    vote[seen] = -1
    check(vote.max() > 0)
    return order, int(vote.argmax())


def walk(matrix, flags, k, schedule=(), unit=False):
    log = []
    seen = np.zeros(len(flags), dtype=bool)
    removed = np.zeros_like(seen)
    while True:
        order, next_item = decision(matrix, seen, removed, k, unit)
        if next_item is None:
            check(order == tiers(matrix[:, ~flags].sum(1), k))
            return log
        item = schedule[len(log)] if len(log) < len(schedule) else next_item
        check(not seen[item])
        seen[item] = True
        removed[item] = flags[item]
        log.append(item)


def earliest(matrix, flags, k, path, count):
    for size in [count, count - 1]:
        if size < 0:
            continue
        seen = np.zeros(len(flags), dtype=bool)
        seen[path[:size]] = True
        order, next_item = decision(matrix, seen, seen & flags, k, False)
        check((size == count) == (next_item is None))
        if next_item is None:
            check(order == tiers(matrix[:, ~flags].sum(1), k))


def main():
    study = json.loads((HERE / "online.json").read_bytes())
    fixtures = json.loads((HERE / "fixtures.json").read_bytes())
    check(len(study) == 12)
    for group, f in fixtures.items():
        n = len(f["ids"])

        def unpack(s):
            return np.array([int(ch) for ch in f"{int(s, 16):0{n}b}"[::-1]], dtype=np.int16)

        matrix = np.stack(list(map(unpack, f["columns"])))
        hits = matrix.sum(0)
        spread = np.argsort(-hits * (matrix.shape[0] - hits), kind="stable").tolist()
        for k in (1, 5, 10):
            plan = walk(matrix, np.zeros(n, dtype=bool), k)
            for policy in ("unchanged", "present"):
                key = f"{group}-{policy}-{k}"
                case = study[key]
                flags = unpack(f[policy]).astype(bool)
                check(case["original"] == tiers(matrix.sum(1), k))
                check(case["order"] == tiers(matrix[:, ~flags].sum(1), k))
                paths = case["paths"]
                check(walk(matrix, flags, k) == paths["pivot"])
                check(walk(matrix, flags, k, unit=True) == paths["equal"])
                check(walk(matrix, flags, k, schedule=plan) == paths["static"])
                check(paths["spread"] == spread[: len(paths["spread"])])
                earliest(matrix, flags, k, spread, len(paths["spread"]))
                check(case["costs"] == {x: len(seq) for x, seq in paths.items()})
                check(len(case["random"]) == 32 and median(case["random"]) == case["random_median"])
                for seed, amount in enumerate(case["random"]):
                    order = sorted(
                        range(n),
                        key=lambda i: sha256(
                            (str(seed) + "/" + str(f["ids"][i])).encode()
                        ).digest(),
                    )
                    earliest(matrix, flags, k, order, amount)
                last = case["last"]
                seen = np.zeros(n, dtype=bool)
                seen[paths["pivot"][:-1]] = True
                removed = seen & flags
                check(tiers(matrix[:, ~removed].sum(1), k) == last["if_kept"])
                check(not seen[last["also_drop"]].any() and last["if_kept"] != last["other"])
                removed[last["also_drop"]] = True
                check(tiers(matrix[:, ~removed].sum(1), k) == last["other"])
                check(
                    matrix[last["a"], ~removed].sum() - matrix[last["b"], ~removed].sum()
                    == last["minimum"]
                )
                print("PASS", key, flush=True)
    print("PASS 48 deterministic traces, 384 random stopping points and 12 counterexamples")


if __name__ == "__main__":
    main()
