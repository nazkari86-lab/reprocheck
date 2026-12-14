import sys
import json
import math
import itertools
import random
import time
import hashlib
import resource
from collections import Counter, defaultdict


def ranks(h):
    return "".join(str(sum(x > v for x in h)) for v in h)


def clip(o, k):
    return "".join(str(min(int(x), k)) for x in o)


def add(a, b):
    for i, x in enumerate(b):
        a[i] += x


def reference(rows):
    # Canonical prediction has model 0 predicting zero. t counts keys whose
    # hit vector is that canonical prediction rather than its complement.
    cs = Counter()
    for s in rows:
        v = tuple(int(x) ^ int(s[0]) for x in s[1:])
        cs[v] += 1
    unanimous = cs.pop((0, 0, 0), 0)
    groups = sorted(cs.items())
    G = len(groups)
    L = 2 + 2 * G
    d = {(0, 0, 0): [1, 1] + [0] * (2 * G)}
    for g, (v, c) in enumerate(groups):
        A = 1 + sum(v)
        B = 6 - A
        coeff = [(t, math.comb(c, t), math.comb(c, t) * A**t * B ** (c - t)) for t in range(c + 1)]
        nd = {}
        for z, old in d.items():
            for t, u, w in coeff:
                zz = tuple(z[j] + t * v[j] for j in range(3))
                new = nd.setdefault(zz, [0] * L)
                new[0] += old[0] * u
                new[1] += old[1] * w
                for j in range(G):
                    new[2 + 2 * j] += old[2 + 2 * j] * u
                    new[3 + 2 * j] += old[3 + 2 * j] * w
                new[2 + 2 * g] += t * old[0] * u
                new[3 + 2 * g] += t * old[1] * w
        d = nd
    offsets = [sum(c * v[j] for v, c in groups) for j in range(3)]
    orders = {}
    for z, a in d.items():
        h = [0] + [2 * z[j] - offsets[j] for j in range(3)]
        o = ranks(h)
        add(orders.setdefault(o, [0] * L), a)
    for a in orders.values():
        for i in range(L):
            a[i] *= 2**unanimous if i % 2 == 0 else 6**unanimous
    assert sum(a[0] for a in orders.values()) == 2 ** len(rows)
    assert sum(a[1] for a in orders.values()) == 6 ** len(rows)

    def violations(a, half):
        bad = 0
        for g, (v, c) in enumerate(groups):
            U, V = a[:2]
            u, w = a[2 + 2 * g : 4 + 2 * g]
            if not half:
                failed = u == 0 or u == c * U
            else:
                A = 1 + sum(v)
                B = 6 - A
                failed = (
                    4 * u < c * U
                    or 4 * (c * U - u) < c * U
                    or 12 * w < c * V * A
                    or 12 * (c * V - w) < c * V * B
                )
            if failed:
                bad += c
        return bad

    def coverage(o, k):
        return sum(min(int(o[i]), int(o[j])) < k for i in range(4) for j in range(i + 1, 4))

    prefixes = []
    for k in range(4):
        fibers = {}
        for o, a in orders.items():
            add(fibers.setdefault(clip(o, k), [0] * L), a)
        prefixes.append(fibers)
    results = {o: a[:2] for o, a in orders.items()}
    for half in (False, True):
        good = [{p: violations(a, half) == 0 for p, a in fs.items()} for fs in prefixes]
        fixed = max(k for k in range(4) if all(good[k].values()))
        local = {o: max(k for k in range(4) if good[k][clip(o, k)]) for o in orders}
        tree = {}

        def descend(os, k):
            if k == 3:
                for o in os:
                    tree[o] = k
                return
            children = defaultdict(list)
            for o in os:
                children[clip(o, k + 1)].append(o)
            if all(good[k + 1][p] for p in children):
                for child in children.values():
                    descend(child, k + 1)
            else:
                for o in os:
                    tree[o] = k

        descend(list(orders), 0)
        fibers = {}
        for o, a in orders.items():
            key = (local[o], clip(o, local[o]))
            add(fibers.setdefault(key, [0] * L), a)
        treefibers = {}
        for o, a in orders.items():
            key = (tree[o], clip(o, tree[o]))
            add(treefibers.setdefault(key, [0] * L), a)
        assert all(violations(a, half) == 0 for a in treefibers.values()), "Tree breach"
        assert all(violations(a, half) == 0 for a in prefixes[fixed].values()), "Fixed breach"
        for o in orders:
            assert coverage(o, tree[o]) >= coverage(o, fixed), "Tree coverage below Fixed"
            key = (local[o], clip(o, local[o]))
            results[o].extend([fixed, local[o], tree[o], violations(fibers[key], half)])
    return results, orders, groups


def brute(rows):
    # Direct keys, raw four hit counts, per-original-row posteriors.
    data = []
    n = len(rows)
    for y in itertools.product((0, 1), repeat=n):
        h = [sum(int(rows[i][m]) == y[i] for i in range(n)) for m in range(4)]
        weight = math.prod(1 + sum(int(b) == y[i] for b in rows[i]) for i in range(n))
        data.append((ranks(h), y, weight))
    os = sorted(set(o for o, y, w in data))
    out = {
        o: [sum(oo == o for oo, y, w in data), sum(w for oo, y, w in data if oo == o)] for o in os
    }

    def bad(keys, half):
        U = len(keys)
        V = sum(w for o, y, w in keys)
        count = 0
        for i in range(n):
            u = sum(y[i] for o, y, w in keys)
            v = sum(y[i] * w for o, y, w in keys)
            if half:
                A = 1 + rows[i].count("1")
                B = 6 - A
                fail = 4 * u < U or 4 * (U - u) < U or 12 * v < V * A or 12 * (V - v) < V * B
            else:
                fail = u == 0 or u == U
            count += fail
        return count

    def cov(o, k):
        return sum(int(o[i]) < k or int(o[j]) < k for i, j in itertools.combinations(range(4), 2))

    for half in (False, True):
        ok = {}
        for k in range(4):
            for o in os:
                p = clip(o, k)
                ok[k, p] = bad([z for z in data if clip(z[0], k) == p], half) == 0
        f = max(k for k in range(4) if all(ok[k, clip(o, k)] for o in os))
        loc = {o: max(k for k in range(4) if ok[k, clip(o, k)]) for o in os}
        tr = {}
        for o in os:
            k = 0
            while k < 3:
                compatible = [oo for oo in os if clip(oo, k) == clip(o, k)]
                if all(ok[k + 1, clip(oo, k + 1)] for oo in compatible):
                    k += 1
                else:
                    break
            tr[o] = k
            assert cov(o, k) >= cov(o, f)
        for o in os:
            actual = [
                z for z in data if (loc[z[0]], clip(z[0], loc[z[0]])) == (loc[o], clip(o, loc[o]))
            ]
            actual_tree = [
                z for z in data if (tr[z[0]], clip(z[0], tr[z[0]])) == (tr[o], clip(o, tr[o]))
            ]
            assert bad(actual_tree, half) == 0
            out[o].extend([f, loc[o], tr[o], bad(actual, half)])
    return out


def selftest():
    rng = random.Random(180047)
    tests = [
        [],
        ["0000"],
        ["1111"],
        ["0101"],
        ["0000", "1111"],
        ["0001", "0010", "0100", "1000"],
        ["0111"] * 5,
        ["0001", "1110", "0011", "1100"],
    ]
    patterns = [format(i, "04b") for i in range(16)]
    tests += [[a, b] for a in patterns for b in patterns]
    tests += [[rng.choice(patterns) for j in range(rng.randrange(3, 9))] for i in range(100)]
    for rows in tests:
        r, _, _ = reference(rows)
        b = brute(rows)
        assert r == b, ("selftest discrepancy", rows, r, b)
    print("synthetic brute-force cases:", len(tests), flush=True)


if __name__ == "__main__":
    start = time.monotonic()
    selftest()
    if len(sys.argv) != 3:
        raise SystemExit("usage: check.py public.json expected.json")
    raw = open(sys.argv[1], "rb").read()
    public = json.loads(raw)
    print("input_sha256:", hashlib.sha256(raw).hexdigest(), flush=True)
    expected = {}
    orders = 0
    for panel, rows in public.items():
        assert all(isinstance(s, str) and len(s) == 4 and set(s) <= set("01") for s in rows)
        expected[panel], _, _ = reference(rows)
        orders += len(expected[panel])
    encoded = (json.dumps(expected, sort_keys=True, separators=(",", ":")) + "\n").encode()
    open(sys.argv[2], "wb").write(encoded)
    print(
        "panels:",
        len(public),
        "reachable_orders:",
        orders,
        "seconds:",
        round(time.monotonic() - start, 3),
        flush=True,
    )
    print("expected_sha256:", hashlib.sha256(encoded).hexdigest(), flush=True)
    print("script_sha256:", hashlib.sha256(open(__file__, "rb").read()).hexdigest(), flush=True)
    print("peak_rss:", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, flush=True)
