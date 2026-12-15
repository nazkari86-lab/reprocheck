"""Independent stdlib checker. Direct truth tables, labeled states, no solver imports."""

import argparse
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import json
from math import factorial
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = {
    "panel": "424734d7baa528dcedc8995e935c1370237bf786ae4aed48122960da7d615753",
    "controls": "190e8a35bab8576f69b458afd461e6943b89c7f81024bc29c4fbdb20a6f0d26f",
    "forecast": "f70ddef0515a3d0467d9c9361b05a14c7c200bec58021968feddf1b3a28f5644",
    "batches": "51e062fdbf15d0e5145d4b8df3403644cbaa5ac0e91b8a63920dbd075af5dc93",
    "observed": "e298e0421c44a6d30e76cf60a894cecc8bd830296d21bbe083abe3fe70b13133",
    "plans": "871dc998140acb638fb7d99cc177edf1c2c9cdb112a7832573d6523689830b59",
}
RATES = [25, 50, 75]
MODES = ("adaptive", "priority", "minimax")


def check(test, error="mismatch"):
    if not test:
        raise ValueError(error)


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def read(name):
    path = HERE / (name + ".json")
    if not path.exists() and name in ("panel", "controls"):
        path = HERE.parent / "errata" / path.name
    raw = path.read_bytes()
    check(sha256(raw).hexdigest() == PINS[name], name)
    return json.loads(raw)


def sign(x):
    return (x > 0) - (x < 0)


def derive(panel):
    # Rebuild every comparison from individual responses. Remove a bit only if
    # flipping it makes no difference at any reachable sum of the other bits.
    events = []
    edits = dict(panel["edits"])
    n = len(panel["models"])
    count = 0
    for subject in sorted(panel["subjects"]) + ["*"]:
        rows = [
            r for name, items in panel["subjects"].items() if subject in ("*", name) for r in items
        ]
        for lang in panel["languages"] + ["*"]:
            scores = [0] * n
            shifts = {}
            for k, y, answers, _ in rows:
                diff = [0] * n
                for col, preds in zip(panel["languages"], answers, strict=True):
                    if lang not in ("*", col):
                        continue
                    for i, pred in enumerate(preds):
                        scores[i] += pred == y
                        diff[i] += (pred == edits.get(k)) - (pred == y)
                if k in edits:
                    shifts[k] = diff
            for i, j in combinations(range(n), 2):
                count += 1
                gap = scores[i] - scores[j]
                nonzero = {k: d[i] - d[j] for k, d in shifts.items() if d[i] != d[j]}
                if abs(gap) > sum(map(abs, nonzero.values())):
                    continue
                piv = {}
                for k, d in nonzero.items():
                    reachable = {gap}
                    for key, v in nonzero.items():
                        if key != k:
                            reachable |= {x + v for x in reachable}
                    if any(sign(x) != sign(x + d) for x in reachable):
                        piv[k] = d
                if piv:
                    events.append(
                        dict(subject=subject, language=lang, pair=[i, j], gap=gap, shifts=piv)
                    )
    return count, events


def solve(values, ids, percent, obs=0):
    # 0 unseen, 1 keep, 2 apply. The bit mask at each internal state is the
    # union of incident changing hypercube edges over all its completions.
    n = len(ids)
    full = (1 << n) - 1
    check(len(values) == 1 << n)
    p = Fraction(percent, 100)
    a, q = p.numerator, p.denominator
    b = q - a
    step = {1 << i: 3**i for i in range(n)}
    key = [sum(t for bit, t in step.items() if x & bit) for x in range(full + 1)]
    piv = [0] * 3**n
    cost = [0] * len(piv)
    depth = [0] * len(piv)
    prefix = [0] * (full + 1)
    ways = [1] * (full + 1)
    lo = [0] * (full + 1)
    hi = lo.copy()
    pl = lo.copy()
    ph = lo.copy()
    uniform = 0
    for m in range(full, -1, -1):
        left = full ^ m
        u = left.bit_count()
        bits = [bit for bit in step if bit & left]
        prices = dict.fromkeys(bits, 0)
        s = m
        live = 0
        scale = q**u
        weights = [a**i * b ** (n - u - i) * scale for i in range(n - u + 1)]
        while True:
            ix = key[m] + key[s]
            if not left:
                piv[ix] = sum(bit for bit in step if values[s] != values[s ^ bit])
            else:
                d = step[bits[0]]
                piv[ix] = piv[ix + d] | piv[ix + 2 * d]
                active = piv[ix] & left
                if s == (obs & m):
                    live = active
                if active:
                    w = weights[s.bit_count()]
                    best = scale * (n + 1)
                    worst = n + 1
                    options = []
                    while active:
                        bit = active & -active
                        active ^= bit
                        prices[bit] += w
                        k = ix + step[bit]
                        h = k + step[bit]
                        value = b * cost[k] + a * cost[h]
                        worst = min(worst, max(depth[k], depth[h]))
                        if value < best:
                            best = value
                            options = [m | bit]
                        elif value == best:
                            options.append(m | bit)
                    cost[ix] = best + scale
                    depth[ix] = worst + 1
                    if s == (obs & m):
                        lo[m] = 1 + min(lo[next_m] for next_m in options)
                        hi[m] = 1 + max(hi[next_m] for next_m in options)
            if not s:
                break
            s = (s - 1) & m
        if not left:
            continue
        prefix[m] = min(prices[t] + prefix[m | t] for t in bits)
        opts = [t for t in bits if prices[t] + prefix[m | t] == prefix[m]]
        ways[m] = sum(ways[m | t] for t in opts)
        pl[m] = min(int(bool(t & live)) + pl[m | t] for t in opts)
        ph[m] = max(int(bool(t & live)) + ph[m | t] for t in opts)
        uniform += live.bit_count() * factorial(n - u) * factorial(u - 1)
    check(piv[0] == full, "support")
    return (
        dict(
            expected=str(cost[0]),
            priority_expected=str(prefix[0]),
            denominator=str(q**n),
            worst=depth[0],
            optimal_orders=str(ways[0]),
        ),
        (lo[0], hi[0], pl[0], ph[0], Fraction(uniform, factorial(n))),
        key,
        piv,
    )


def replay(graphs, order, ids, key, piv, mode):
    bits = {k: 1 << i for i, k in enumerate(ids)}
    check(sorted(order) == sorted(ids), "priority order")
    full = len(key) - 1
    result = []
    for v in range(full + 1):
        m = 0
        for graph in graphs:
            j = len(graph) - 1
            check(graph[0] == [])
            while j:
                idx, lower, r = graph[j]
                check(0 <= lower < j and 0 <= r < j, "cycle")
                active = piv[key[m] + key[m & v]] & (full ^ m)
                bit = bits[idx]
                check(bit & active, "redundant test")
                if mode == "priority":
                    check(idx == next(t for t in order if active & bits[t]), "priority step")
                m |= bit
                j = r if bit & v else lower
        check(not (piv[key[m] + key[m & v]] & (full ^ m)), "premature stop")
        result.append(m.bit_count())
    return result


def histogram(paths, percent):
    hist = [1]
    den = 1
    p = Fraction(percent, 100)
    for lengths in paths:
        n = len(lengths).bit_length() - 1
        den *= p.denominator**n
        h = [0] * (1 + max(lengths))
        for i, k in enumerate(lengths):
            j = i.bit_count()
            h[k] += p.numerator**j * (p.denominator - p.numerator) ** (n - j)
        tmp = [0] * (len(h) + len(hist) - 1)
        for i, x in enumerate(hist):
            for j, y in enumerate(h):
                tmp[i + j] += x * y
        hist = tmp
    check(sum(hist) == den)
    return dict(
        hist=list(map(str, hist)),
        denominator=str(den),
        total=str(sum(i * x for i, x in enumerate(hist))),
        keep=sum(t[0] for t in paths),
        apply=sum(t[-1] for t in paths),
    )


def verify_panels():
    plans = read("plans")
    panel = read("panel")
    for name in ("primary", "history"):
        if name == "history":
            panel["edits"] = read("controls")["latest"]["edits"]
        count, events = derive(panel)
        for percent in RATES:
            plan = plans[name][str(percent)]
            check(sha256(encode(panel)).hexdigest() == plan["panel_sha256"])
            check(plan["events"] == events and count == plan["comparisons"] == 630)
            seen = set()
            paths = {mode: [] for mode in MODES}
            depth = 0
            for comp in plan["components"]:
                ids = sorted(k for group in comp["ids"] for k in group)
                check(len(ids) == len(set(ids)) == comp["n"] and seen.isdisjoint(ids))
                seen.update(ids)
                part = [e for e in events if set(e["shifts"]).intersection(ids)]
                check(all(set(e["shifts"]).issubset(ids) for e in part))
                values = [
                    tuple(
                        sign(
                            e["gap"]
                            + sum(
                                e["shifts"].get(t, 0) for i, t in enumerate(ids) if mask & (1 << i)
                            )
                        )
                        for e in part
                    )
                    for mask in range(1 << len(ids))
                ]
                sol, _, key, piv = solve(values, ids, percent)
                check(all(comp[k] == x for k, x in sol.items()), "labeled optimum")
                depth += sol["worst"]
                for mode in MODES:
                    lengths = replay([comp["trees"][mode]], comp["priority"], ids, key, piv, mode)
                    if mode == "minimax":
                        check(max(lengths) == sol["worst"])
                    paths[mode].append(lengths)
            check(seen == {k for e in events for k in e["shifts"]} and len(seen) == plan["fixed"])
            check(depth == plan["worst"])
            for mode in MODES:
                for p in RATES:
                    h = histogram(paths[mode], p)
                    check(h == plan["costs"][mode][str(p)], "path distribution")
                    if mode != "minimax" and p == percent:
                        field = "expected" if mode == "adaptive" else "priority_expected"
                        check(h["total"] == plan[field] and h["denominator"] == plan["denominator"])
            print(
                "EXACT",
                name,
                percent,
                plan["expected"],
                plan["priority_expected"],
                plan["denominator"],
                flush=True,
            )


def batch(codes, flags, row):
    n = len(codes)
    check(len(flags) == n and 0 < n <= 9 and all(type(x) is int and x in (0, 1) for x in flags))
    k = len(codes[0])
    values = []
    for m in range(1 << n):
        scores = [
            sum(code[i] == "A" for j, code in enumerate(codes) if not (m & (1 << j)))
            for i in range(k)
        ]
        values.append(tuple(sign(x - y) for x, y in combinations(scores, 2)))
    live = [i for i in range(n) if any(values[v] != values[v ^ (1 << i)] for v in range(1 << n))]
    ids = list(map(str, live))
    obs = sum(flags[t] << i for i, t in enumerate(live))
    truth = [
        values[sum(1 << j for i, j in enumerate(live) if m & (1 << i))]
        for m in range(1 << len(ids))
    ]
    sol, limits, key, piv = solve(truth, ids, 50, obs)
    check(
        row["fixed"] == len(ids)
        and all(row[t] == z for t, z in sol.items() if t != "optimal_orders"),
        "transfer optimum",
    )
    order = [idx for part in row["orders"] for idx in part]
    paid = []
    for mode, field in (("adaptive", "expected"), ("priority", "priority_expected")):
        lengths = replay(row[mode], order, ids, key, piv, mode)
        check(sum(lengths) == int(sol[field]))
        paid.append(lengths[obs])
    lower, h, pl, ph, r = limits
    check(lower <= paid[0] <= h and pl <= paid[1] <= ph)
    return [*paid, lower, h, pl, ph, str(r)]


def summarize(rows, cases):
    out = dict(
        blocks=len(rows),
        adaptive=sum(r[0] for r in rows),
        priority=sum(r[1] for r in rows),
        min_adaptive=sum(r[2] for r in rows),
        max_adaptive=sum(r[3] for r in rows),
        min_priority=sum(r[4] for r in rows),
        max_priority=sum(r[5] for r in rows),
        forced_wins=sum(r[3] < r[4] for r in rows),
        forced_losses=sum(r[2] > r[5] for r in rows),
        fixed_draws=sum(r[2] == r[3] == r[4] == r[5] for r in rows),
        random_priority=str(sum(Fraction(r[6]) for r in rows)),
        support=sum(r["fixed"] for r in cases),
    )
    out["ambiguous"] = len(rows) - out["forced_wins"] - out["forced_losses"] - out["fixed_draws"]
    for k in ("expected", "priority_expected"):
        out[k] = str(sum(Fraction(int(r[k]), int(r["denominator"])) for r in cases))
    return out


def verify_transfer():
    observed, forecast, batches = read("observed"), read("forecast"), read("batches")
    check(set(observed["flags"]) == set(forecast) == set(batches) == set(observed["splits"]))
    all_rows = {}
    totals = {}
    for tag, blocks in batches.items():
        flags = observed["flags"][tag]
        rows = [batch(c, f, r) for c, f, r in zip(blocks, flags, forecast[tag], strict=True)]
        all_rows[tag] = rows
        result = summarize(rows, forecast[tag])
        details = {k: result[k] for k in ("adaptive", "priority", "support")}
        details.update(
            wins=sum(r[0] < r[1] for r in rows),
            losses=sum(r[0] > r[1] for r in rows),
            ties=sum(r[0] == r[1] for r in rows),
            removed=sum(map(sum, flags)),
            rows=sum(map(len, blocks)),
        )
        check(details == observed["splits"][tag])
        totals[tag] = result
    for suffix in ("test", "dev"):
        tags = [x for x in batches if x.endswith("_" + suffix)]
        t = summarize(
            [r for x in tags for r in all_rows[x]], [r for x in tags for r in forecast[x]]
        )
        totals[suffix] = t
        print(suffix, t, flush=True)
    check(observed["target"] is (totals["test"]["adaptive"] < totals["test"]["priority"]))
    return dict(totals=totals, blocks=all_rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true")
    opts = parser.parse_args()
    verify_panels()
    raw = encode(verify_transfer())
    path = HERE / "bounds.json"
    if opts.record:
        with path.open("xb") as f:
            f.write(raw)
    check(raw == path.read_bytes(), "bounds drift")
    print("PASS", sha256(raw).hexdigest())
