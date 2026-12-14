"""Offline stdlib-only verifier. Independent integer arithmetic, all panels, all test keys on tiny graphs."""

from fractions import Fraction as F
from itertools import product
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = {
    "alignment": "52320aca4148e4e2b15e98d6e4ed195c6ab3afae426cba44703110c33eda696c",
    "results": "c1f7c76c65e25fdf1b1ee60d60c3a042ceb8f8c1d162fd25e1fb01b490db257b",
    "protocol": "ec54e64505fec74565428141c428ba42d0302b67d93330f3e6799d1ce7d46a3e",
    "forecast": "8d7f4d3e0c48d464b8f493b437a09180ca50e9cff0850125d21e9b65dd7cd26d",
    "observed": "b0d6523d059b3b1157f1ee4e2b97360a641662e03f106ed8059f89be6ac9527f",
    "precision": "73a5e729b83323e75016e95c30c74e98d396bf2f9bb27dae62359d60bbab114b",
}


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def load(name):
    raw = (HERE / (name + ".json")).read_bytes()
    need(hashlib.sha256(raw).hexdigest() == PINS[name], "changed " + name)
    return json.loads(raw)


# All non-saturated paths have fewer than 106 row and 38 block steps.
U = 20**106 * 2**38
Q = 10**6 * U


def step(p, block):
    a, b = (2, 1) if block else (5, 4)
    x, r = divmod(a * p, b)
    y, s = divmod(b * (Q - p - U), a)
    need(r == s == 0, "insufficient fixed point precision")
    return min(Q, x + U, Q - y)


def lattice():
    table = [[Q] * 39 for _ in range(107)]
    table[0][0] = 0
    for i in range(107):
        for j in range(39):
            if i:
                table[i][j] = min(table[i][j], step(table[i - 1][j], False))
            if j:
                table[i][j] = min(table[i][j], step(table[i][j - 1], True))
    need(
        table[106][0] == table[0][38] == Q and table[105][0] < Q and table[0][37] < Q, "saturation"
    )
    return table


D = lattice()


def prob(i, j):
    return D[min(i, 106)][min(j, 38)]


def controls():
    out = []
    for t in range(1, 5):
        r = F(5, 4) if t <= 3 else F(1189, 1000)
        d = F(1, 10**6) * (r - 1) / (r**t - 1)
        need(r**t <= 2 and d > 0, "control budget")
        curve = [F(0)]
        while curve[-1] < 1:
            p = curve[-1]
            if r * p + d <= (r - 1 + p + d) / r:
                curve.append(r * p + d)
            else:
                curve.append(min(F(1), (r - 1 + p + d) / r))
        out.append(curve)
    return out


C = controls()


def solve(rows, groups, hits, b):
    total = list(map(sum, zip(*hits, strict=True)))
    w = total.index(max(total))
    if total.count(total[w]) != 1:
        return None, 0, 0, 0, [F(0)] * 4, {}
    limits = {}
    pure = Q
    radius = len(hits)
    weights = [len(rows)] * 4
    for v in range(3):
        if v == w:
            continue
        margin = total[w] - total[v]
        drop = [x[w] - x[v] for x in hits]
        for row, g in zip(rows, groups, strict=True):
            drop[g] += int(row[w] != row[v])
        need(min(drop) >= 0, "impossible drop")
        drop.sort()
        k = 0
        while True:
            if k >= b or margin <= 0:
                i = max(0, (margin + 1) // 2)
                j = max(0, k - b)
                if not i * j:
                    pure = min(pure, prob(i, j))
                if i < 106 and j < 38:
                    limits[v, i, j] = prob(i, j)
                for u in range(4):
                    weights[u] = min(weights[u], i + (u + 1) * j)
            if margin <= 0:
                break
            margin -= drop.pop()
            k += 1
        radius = min(radius, k)
    ctrl = [curve[min(cost, len(curve) - 1)] for curve, cost in zip(C, weights, strict=True)]
    p = min(limits.values(), default=Q)
    need(max(ctrl) <= F(p, Q) <= F(pure, Q) and bool(p) == (radius > b), "optimality bounds")
    return w, p, radius, pure, ctrl, limits


def compare(name, models, rows, hits, stress, b, record):
    order = sorted(
        range(len(rows)),
        key=lambda i: (
            rows[i] if stress else [],
            hashlib.sha256(f"rc53/{name}/{i}".encode()).digest(),
            i,
        ),
    )
    ids = [0] * len(rows)
    for j, x in enumerate(order):
        ids[x] = j // 8
    need(
        len(hits) == (len(rows) + 7) // 8
        and all(
            len(r) == 3 and all(0 <= k <= min(8, len(rows) - 8 * j) for k in r)
            for j, r in enumerate(hits)
        ),
        "blocks",
    )
    need(list(map(sum, zip(*hits, strict=True))) == record["hits"], "scores")
    w, p, r, pure, ctrl, limits = solve(rows, ids, hits, b)
    need(record["leader"] == (None if w is None else models[w]) and record["radius"] == r, "leader")
    need(
        F(record["exact"]) == F(p, Q)
        and F(record["separate"]) == F(pure, Q)
        and list(map(F, record["controls"])) == ctrl,
        "probabilities",
    )
    cert = record["limiting"]
    need(bool(cert) == (w is not None and p < Q), "certificate presence")
    if cert:
        order = cert["order"]
        v = models.index(cert["rival"])
        need(limits[v, order.count("R"), order.count("B")] == p, "limiting rival")
        x = 0
        for letter in reversed(order):
            need(letter in "RB", "bad step")
            x = step(x, letter == "B")
        need(x == p, "transfer order")
    return F(p, Q), ctrl[0], max(ctrl), F(pure, Q), r


def replay():
    protocol, forecast, observed, results, loss, clipped = map(
        load, ["protocol", "forecast", "observed", "results", "alignment", "precision"]
    )
    need(forecast["protocol"] == PINS["protocol"] and observed["lock"] == PINS["forecast"], "lock")
    tasks = forecast["tasks"]
    need(
        len(tasks) == 42
        and set(tasks) == set(protocol["tasks"])
        and {n for n, v in tasks.items() if not v["missing"]}
        == set(results)
        == set(observed["tasks"])
        == set(loss)
        == set(clipped)
        and len(results) == 37,
        "coverage",
    )
    raw_err = []
    diag = []
    stats = {}
    for name, rec in results.items():
        rows = tasks[name]["rows"]
        need(
            len(rows) == tasks[name]["n"]
            and all(len(r) == 5 and 0 <= min(r) <= max(r) < tasks[name]["classes"] for r in rows),
            "decisions",
        )
        for i, (ref, raw, _, _) in enumerate(loss[name]):
            raw_err.append(abs(ref - raw))
            diag.append(abs(ref - (raw if i < 3 else clipped[name][i])))
        for key, cols in protocol["panels"].items():
            names = [protocol["models"][i].split("_")[0] for i in cols]
            view = [[r[i] for i in cols] for r in rows]
            for mode, b in [("hash", 1), ("hash", 0), ("stress", 1)]:
                k = f"{key}-{mode}-{b}"
                pair = observed["tasks"][name][key][mode]
                stats.setdefault(k, []).append(
                    compare(name, names, view, pair, mode == "stress", b, rec[k])
                )
    print(
        len(results),
        "complete tasks,",
        sum(tasks[n]["n"] for n in results),
        "rows,",
        len(raw_err),
        "external losses",
    )
    print(
        "raw error >.001",
        sum(e > 0.001 for e in raw_err),
        "max",
        max(raw_err),
        "post hoc max",
        max(diag),
    )
    for k, table in stats.items():
        p, u, s, z, r = zip(*table, strict=True)
        means = [sum(col) / len(table) for col in [p, u, s, z]]
        strong = [a - v for a, v in zip(p, s, strict=True)]
        gain = [a - v for a, v in zip(p, u, strict=True)]
        print(
            k,
            "exact/common/strong/separate %",
            *[round(100 * float(x), 6) for x in means],
            "eligible",
            sum(x > 0 for x in p),
            "strict gains",
            sum(x > 0 for x in strong),
            "mixed",
            sum(x > y for x, y in zip(z, p, strict=True)),
            "ties",
            r.count(0),
            "leave-one-out min pp",
            round(float((sum(gain) - max(gain)) * 100 / (len(gain) - 1)), 6),
        )
        if k.endswith("-hash-1"):
            print("target met", means[0] - means[1] >= F(1, 50))


def oracle():
    # Enumerate ternary labels. Each row is canonical up to renaming its classes.
    patterns = ["000", "001", "010", "011", "012"]
    keys = list(product(range(3), repeat=3))
    models = range(3)
    cases = edges = 0
    for partition in ["000", "001", "010", "011", "012"]:
        gs = list(map(int, partition))
        adj = []
        for x in keys:
            moves = []
            for i, y in enumerate(keys):
                diff = [k for k in models if x[k] != y[k]]
                if len(diff) == 1:
                    moves.append((i, False))
                if len({gs[k] for k in diff}) == 1:
                    moves.append((i, True))
            adj.append(moves)
        for mat in product(patterns, repeat=3):
            rows = [list(map(int, row)) for row in mat]
            totals = []
            wins = []
            for key in keys:
                grouped = [[0] * 3 for _ in range(max(gs) + 1)]
                for g, r, y in zip(gs, rows, key, strict=True):
                    for v in models:
                        grouped[g][v] += int(r[v] == y)
                totals.append(grouped)
                hits = list(map(sum, zip(*grouped, strict=True)))
                wins.append(hits.index(max(hits)) if hits.count(max(hits)) == 1 else None)
            for b in [0, 1]:
                ok = [
                    w if not b or all(wins[j] == w for j, _ in adj[i]) else None
                    for i, w in enumerate(wins)
                ]
                graph = [0 if w is None else Q for w in ok]
                while True:
                    new = [
                        min(
                            [p]
                            + [
                                step(graph[j] if ok[j] == ok[i] else 0, block)
                                for j, block in adj[i]
                            ]
                        )
                        if p
                        else 0
                        for i, p in enumerate(graph)
                    ]
                    if new == graph:
                        break
                    graph = new
                for i, hits in enumerate(totals):
                    w, p, *_ = solve(rows, gs, hits, b)
                    need(graph[i] == p and (w if p else None) == ok[i], "oracle")
                    cases += 1
                    for j, block in adj[i]:
                        a, d = (2, 1) if block else (5, 4)
                        q = graph[j]
                        # Max over all events by adding the positive singleton differences.
                        excess = max(0, d * (Q - p) - a * (Q - q)) + max(
                            0, d * p - (a * q if ok[i] == ok[j] else 0)
                        )
                        need(excess <= d * U, "privacy violation")
                        edges += 1
    # A longer mixed path. Independently relabel two rows and a block, then correct a block.
    toy = [[0, 1, 2]] * 15
    ids = [0] * 3 + [1] * 3 + list(range(2, 11))
    chain = []
    for edited in [[], [6], [6, 7], [6, 7, 0, 1, 2], [6, 7, 0, 1, 2, 3, 4, 5]]:
        hits = [[0] * 3 for _ in range(11)]
        for k, g in enumerate(ids):
            hits[g][int(k in edited)] += 1
        w, p, _, sep, *_ = solve(toy, ids, hits, 1)
        chain.append((w, F(p, U), F(sep, U)))
    need(chain[0][1:] == (F(61, 16), 7) and chain[3][1] == 0 and chain[4][0] == 1, "mixed path")
    need(
        any(
            x[2] > (F(5, 4) if i < 2 else 2) * y[2] + 1
            for i, (x, y) in enumerate(zip(chain[:3], chain[1:4], strict=True))
        ),
        "unsafe shortcut",
    )
    print(cases, "graph optima,", edges, "directed all-event checks, toy per million", chain)


if __name__ == "__main__":
    replay()
    oracle()
