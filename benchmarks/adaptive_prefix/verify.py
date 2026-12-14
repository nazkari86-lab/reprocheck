"""Check the pooled policy using grouped moments and direct subset optimization.

No application imports, evaluation server, model files or private labels.
Run python3 -B -S verify.py on macOS or Linux.
"""

from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import json

from reference import clip, ranks, reference

HERE = Path(__file__).resolve().parent


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def plus(seq):
    return tuple(map(sum, zip(*seq, strict=True)))


def utility(rank, k):
    return sum(min(i, j) < str(k) for i, j in combinations(rank, 2))


def valid(a, patterns, half):
    n, w = a[:2]
    for j, (v, c) in enumerate(patterns):
        hits, weighted = a[2 + 2 * j : 4 + 2 * j]
        for u, t, q in [(hits, weighted, 1 + sum(v)), (c * n - hits, c * w - weighted, 5 - sum(v))]:
            if not u or (half and (4 * u < c * n or 12 * t < q * c * w)):
                return False
    return True


def optimum(orders, patterns, half):
    # Return None for a subtree with no feasible standalone solution.
    # Search every continuation subset that could improve the bound.
    def solve(nodes, k):
        root = plus(orders[o] for o in nodes)
        u = utility(nodes[0], k)
        if k == 3:
            return u * root[1] if valid(root, patterns, half) else None
        parts = defaultdict(list)
        for o in nodes:
            parts[clip(o, k + 1)].append(o)
        children = []
        for subtree in parts.values():
            score = solve(subtree, k + 1)
            vec = plus(orders[o] for o in subtree)
            children.append((score, vec))
        if all(score is not None for score, _ in children):
            # Each such child could itself stop and earns at least
            # the parent reward. Continuing all of them is optimal.
            return sum(score for score, _ in children)
        feasible = [j for j, (score, _) in enumerate(children) if score is not None]
        best = None
        for size in range(len(feasible), -1, -1):
            for exposed in combinations(feasible, size):
                score = sum(children[j][0] for j in exposed)
                hidden = plus(v for j, (_, v) in enumerate(children) if j not in exposed)
                value = score + u * hidden[1]
                if (best is None or value > best) and valid(hidden, patterns, half):
                    best = value
        return best

    return solve(list(orders), 0)


def verify(orders, patterns, depths, half):
    keys = sorted(orders)
    check(len(keys) == len(depths) and set(depths) <= set("0123"), "depth encoding")
    decisions = {}
    groups = defaultdict(list)
    value = 0
    for o, s in zip(keys, depths, strict=True):
        k = int(s)
        for j in range(1, min(k + 1, 3) + 1):
            # All orders in this next child must agree to stop or continue.
            child = (j, clip(o, j))
            check(decisions.setdefault(child, j <= k) == (j <= k), "split child")
        groups[k, clip(o, k)].append(orders[o])
        value += orders[o][1] * utility(o, k)
    check(all(valid(plus(xs), patterns, half) for xs in groups.values()), "inadmissible transcript")
    check(value == optimum(orders, patterns, half), "suboptimal rule")
    return dict(zip(keys, map(int, depths), strict=True))


def main():
    check(__debug__, "enable Python assertions")
    data = (HERE / "patterns.json").read_bytes()
    check(
        sha256(data).hexdigest()
        == "c3b3e50f9dbdc5047e2155491f8ae40e6087b8176a46e311cb5a04e51d30e05e",
        "pattern drift",
    )
    tables = json.loads(data)
    certificate = json.loads((HERE / "certificate.json").read_bytes())
    check(set(tables) == set(certificate) and len(tables) == 883, "panel list")
    task_sums = defaultdict(Counter)
    totals = Counter()
    for name, table in tables.items():
        rows = []
        y = []
        for i, (a, b) in enumerate(table):
            rows.extend([f"{i:04b}"] * (a + b))
            y.extend("0" * a + "1" * b)
        observed = ranks(
            [sum(x == t for x, t in zip(v, y, strict=True)) for v in zip(*rows, strict=True)]
        )
        stats, orders, patterns = reference(rows)
        totals["orders"] += len(orders)
        totals["rows"] += len(rows)
        fixed, local, tree, bad = stats[observed][2:6]
        totals["local"] += bad
        totals["leaks"] += int(bad > 0)
        counts = task_sums[name.split("/")[0]]
        counts["n"] += 1
        for method, k in (("fixed", fixed), ("local", local), ("tree", tree)):
            counts[method] += utility(observed, k)
        check(len(certificate[name]) == 2, "rules")
        for half, depths in enumerate(certificate[name]):
            picked = verify(orders, patterns, depths, bool(half))
            check(all(k >= stats[o][4 + 4 * half] for o, k in picked.items()), "shorter than tree")
            counts["half" if half else "pool"] += utility(observed, picked[observed])
        if name == "FordB/13":
            for changes, why in [
                ("0" * len(orders), "suboptimal rule"),
                ("3" * len(orders), "inadmissible transcript"),
            ]:
                try:
                    verify(orders, patterns, changes, False)
                except ValueError as e:
                    check(str(e) == why, "wrong rejection")
                else:
                    raise ValueError("accepted negative control")
    check(
        len(task_sums) == 38 and totals == dict(orders=13331, rows=27708, local=48, leaks=21),
        "audit totals",
    )
    print("PASS", len(tables) * 2, "verified optima,", dict(totals))
    for p in ["fixed", "local", "tree", "pool", "half"]:
        score = sum(Fraction(x[p], 6 * x["n"]) for x in task_sums.values()) / len(task_sums)
        print(p, score, round(100 * float(score), 6))
    print("PASS rejected blanket silence and full disclosure for FordB/13")


if __name__ == "__main__":
    main()
