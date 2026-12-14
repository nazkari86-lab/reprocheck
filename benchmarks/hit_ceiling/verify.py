"""Independent integer replay from oriented counts. No ReproCheck installation."""

from collections import defaultdict
from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
from itertools import combinations, product
from math import prod, comb
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
shared = runpy.run_path(str(HERE / "aggregate.py"))
METHODS = shared["METHODS"]
PAIRS = tuple(combinations(range(4), 2))


def checked(test):
    if not test:
        raise ValueError("certificate mismatch")


def checked_file(name, expected):
    data = (HERE / name).read_bytes()
    checked(sha256(data).hexdigest() == expected)
    return json.loads(data)


def visible(order, k):
    return tuple(min(k, v) for v in order)


def panel(counts, routes, cert):
    # Direct binomial enumeration, no DP for marginal masses. Include the
    # inactive rows algebraically. All active patterns begin with zero.
    indices = [i for i in range(1, 8) if sum(counts[i])]
    sizes = [sum(counts[i]) for i in indices]
    true = tuple(counts[i][1] for i in indices)
    columns = [tuple((i >> j) & 1 for i in indices) for j in (3, 2, 1, 0)]
    informative = [(a, b) for a, b in PAIRS if columns[a] != columns[b]]
    by_rank = defaultdict(list)
    actual = None
    for t in product(*(range(c + 1) for c in sizes)):
        hits = [
            sum(x if p else c - x for x, p, c in zip(t, col, sizes, strict=True)) for col in columns
        ]
        o = tuple(sorted(hits, reverse=True).index(x) for x in hits)
        if t == true:
            actual = o
        u = prod(comb(c, x) for c, x in zip(sizes, t, strict=True))
        w = u * prod(
            (1 + i.bit_count()) ** x * (5 - i.bit_count()) ** (c - x)
            for c, x, i in zip(sizes, t, indices, strict=True)
        )
        by_rank[o].append((t, w, u))
    orders = tuple(sorted(by_rank))
    checked(actual is not None and len(routes) == len(METHODS))
    total = 6 ** sum(sizes)
    weights = {o: sum(x[1] for x in by_rank[o]) for o in orders}
    checked(sum(weights.values()) == total)

    @lru_cache(None)
    def audit(group):
        records = [r for o in group for r in by_rank[o]]
        forced = 0
        scores = []
        for p in (1, 2):
            mass = sum(row[p] for row in records)
            options = []
            for j, (i, c) in enumerate(zip(indices, sizes, strict=True)):
                ones = sum(row[p] * row[0][j] for row in records)
                if p == 1 and ones in (0, c * mass):
                    forced += c
                prior = (5 - i.bit_count(), 1 + i.bit_count()) if p == 1 else (1, 1)
                after = (c * mass - ones, ones)
                gains = []
                for target in (0, 1):
                    g = []
                    for tie in (0, 1):
                        a = max([0, 1], key=lambda s: (prior[s], s == tie))
                        b = max([0, 1], key=lambda s: (after[s], s == tie))
                        g.append(int(target == b) - int(target == a))
                    gains.append((min(g), max(g)))
                options.append(gains)

            def gain(t, high):
                return sum(
                    (c - x) * g[0][high] + x * g[1][high]
                    for c, x, g in zip(sizes, t, options, strict=True)
                )

            scores.append((max(gain(row[0], 1) for row in records), gain(true, 0), gain(true, 1)))
        return forced, *scores

    def split(group, k):
        parts = defaultdict(list)
        for o in group:
            parts[visible(o, k)].append(o)
        return tuple(tuple(v) for v in parts.values())

    def allowed(group, limit, both):
        if not group:
            return True
        forced, v, u = audit(group)
        return forced == 0 and v[0] <= limit and (not both or u[0] <= limit)

    def utility(o, k, pairs=PAIRS):
        return sum(o[a] < k or o[b] < k for a, b in pairs)

    # Enumerate every subset of children that has a viable continuation.
    # Try all continuations first; branches provide explicit fallback cost.
    def solve(group, k, limit, both):
        base = utility(group[0], k)
        if k == 3:
            if not allowed(group, limit, both):
                return None
            return base * sum(weights[o] for o in group), {o: k for o in group}
        branches = split(group, k + 1)
        children = [solve(g, k + 1, limit, both) for g in branches]
        viable = [j for j, x in enumerate(children) if x is not None]
        best = None
        for n in range(len(viable), -1, -1):
            for selected in combinations(viable, n):
                hidden = [j for j in range(len(branches)) if j not in selected]
                stopped = tuple(o for j in hidden for o in branches[j])
                score = sum(children[j][0] for j in selected) + base * sum(
                    weights[o] for o in stopped
                )
                key = (-score, len(hidden), tuple(visible(branches[j][0], k + 1) for j in hidden))
                if (best is None or key < best[0]) and allowed(stopped, limit, both):
                    best = (
                        key,
                        {
                            **{o: k for o in stopped},
                            **{o: d for j in selected for o, d in children[j][1].items()},
                        },
                    )
                    if n == len(viable):
                        return score, best[1]
        return None if best is None else (-best[0][0], best[1])

    out = {}
    extra = {}
    for method, route in zip(METHODS, routes, strict=True):
        if method in ("silence", "full", "fixed1"):
            k = {"silence": 0, "full": 3}.get(method)
            if k is None:
                k = max(d for d in range(4) if all(allowed(g, 1, False) for g in split(orders, d)))
            depths = dict.fromkeys(orders, k)
        else:
            limit = 32 if method == "pool" else int(method[-1])
            _, depths = solve(orders, 0, limit, method == "both1")
        checked(route == "".join(str(depths[o]) for o in orders))
        landed = defaultdict(list)
        for o in orders:
            landed[depths[o], visible(o, depths[o])].append(o)
        metrics = {key: audit(tuple(g)) for key, g in landed.items()}
        k = depths[actual]
        f, (_, lo, hi), (_, _, h) = metrics[k, visible(actual, k)]
        expected = sum(utility(o, depths[o]) * weights[o] for o in orders)
        out[method] = [
            utility(actual, k),
            f,
            max(x[0] for x in metrics.values()),
            lo,
            lo + hi,
            hi,
            max(x[1][0] for x in metrics.values()),
            max(x[2][0] for x in metrics.values()),
            h,
            len(landed),
            str(Fraction(expected, total)),
        ]
        extra[method] = [utility(actual, k, informative), int(len(metrics) > 1)]

    def string(o, questions):
        return "".join(str(int(o[a] == o[b])) for a, b in questions)

    checked(string(actual, PAIRS) == cert["actual"])
    patterns = {q: tuple(string(o, [q]) for o in orders) for q in PAIRS}
    candidates = [q for q in PAIRS if len(set(patterns[q])) == 2]
    eq = []

    def note(qs):
        return (
            len(qs),
            len({patterns[q] for q in qs}),
            int(bool(qs)),
            string(actual, qs).count("1"),
        )

    eq.append(note(candidates))
    for limit in (0, 1):
        optimal = ()
        outputs = None
        for mask in range(1 << len(candidates)):
            selected = tuple(q for j, q in enumerate(candidates) if (mask >> j) & 1)
            if outputs and (-len(selected), selected) >= (-len(optimal), optimal):
                continue
            bins = defaultdict(list)
            for o in orders:
                bins[string(o, selected)].append(o)
            if all(allowed(tuple(g), limit, True) for g in bins.values()):
                optimal = selected
                outputs = []
                for answer, g in sorted(bins.items()):
                    forced, v, u = audit(tuple(g))
                    checked(forced == u[0] == 0)
                    keys = sum(row[2] for o in g for row in by_rank[o]) * 2 ** sum(counts[0])
                    outputs.append([answer, keys, v[0]])
        checked(cert[str(limit)] == [list(map(list, optimal)), outputs])
        eq.append(note(optimal))
    return out, extra, len(informative), len(orders), eq


def run():
    data = checked_file(
        "counts.json", "7c433382c236c48da06cf307b3c029f76438d318d98cf6cb44129bb2949098e8"
    )
    results = checked_file(
        "results.json", "8faa05e88f9cd075076b5fc37433f4e28fddfe14aa1e58a8a844d0ed1482ac6b"
    )
    plan = checked_file(
        "protocol.json", "4a136e6af4903faac349ab6a5df48b05f04e287c5cdfbb56b2ee72119f68a866"
    )
    files = {}
    opportunities = defaultdict(int)
    useful = {m: defaultdict(int) for m in METHODS}
    active = dict.fromkeys(METHODS, 0)
    orders = rows = 0
    questions = checked_file(
        "questions.json", "319a90e2a51e0a9498c02fc6cacab438a66520265dcac7e506105cebcaa140de"
    )
    eq = []
    for task, (n, c) in plan["tasks"].items():
        panels = (n + 31) // 32
        for j in range(panels):
            name = f"{task}/{j}"
            counts, routes = data[name]
            size = sum(map(sum, counts))
            checked(size == len(range(j, n, panels)) and len(counts) == 8)
            files[name], info, possible, length, observations = panel(
                counts, routes, questions[name]
            )
            eq.append(observations)
            opportunities[task] += possible
            orders += length
            rows += size
            for m, (hits, changed) in info.items():
                useful[m][task] += hits
                active[m] += changed
    checked(data.keys() == files.keys() and shared["aggregate"](files) == results)
    checked(questions.keys() == data.keys())
    for i, kind in enumerate(("available", "cap0", "cap1")):
        print(
            "Equality",
            kind,
            "pairs/distinct/panels/tied",
            [sum(x[i][j] for x in eq) for j in range(4)],
        )
    print("PASS", len(files), "panels", rows, "rows", orders, "orders", len(METHODS), "rules")
    print(
        "Possible novel pairs",
        sum(opportunities.values()),
        "tasks",
        sum(v > 0 for v in opportunities.values()),
    )
    for m in METHODS:
        fractions = [Fraction(useful[m][t], v) for t, v in opportunities.items() if v]
        print(
            m,
            "variable outputs",
            active[m],
            "newly compared",
            sum(useful[m].values()),
            "macro variable pairs",
            round(float(sum(fractions) / len(fractions)), 6),
        )
    print("PASS exact policies, bounds, tie ranges, expected utilities and observed aggregates")


if __name__ == "__main__":
    run()
