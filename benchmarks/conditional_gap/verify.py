"""Stand-alone audit of conditional odds, optimality, and all reported endpoints."""

from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from math import comb
from pathlib import Path
import json


HERE = Path(__file__).resolve().parent
METHODS = ("direct", "parity", "modular", "silent", "optimal")


def check(value, why):
    if not value:
        raise ValueError(why)


def pinned(name, digest):
    data = (HERE / (name + ".json")).read_bytes()
    check(sha256(data).hexdigest() == digest, "changed " + name)
    return json.loads(data)


def contexts(d, s):
    # Direct binomial expansion at every possible number of actual known
    # labels. Use all upper vs lower splits, without complement pruning.
    for k in range(min(s, d - 1) + 1):
        n = d - k - 1
        for a in range(n + 1):
            b = n - a
            ways = [0] * (n + 1)
            for x in range(a + 1):
                for y in range(b + 1):
                    ways[x + y] += comb(a, x) * comb(b, y) * 2 ** (x + b - y)
            for j in range(k + 1):
                columns = []
                for target in (0, 1):
                    counts = [0] * (d + 1)
                    for t, w in enumerate(ways):
                        counts[abs(d - 2 * (j + t + target))] += w
                    columns.append(counts)
                yield (k, j, a), 3**n, *columns


def safe(gaps, events):
    for _, m, x, y in events:
        u = sum(x[i] for i in gaps)
        v = sum(y[i] for i in gaps)
        if 4 * max(u, v) > 5 * min(u, v) or 4 * (m - min(u, v)) > 5 * (m - max(u, v)):
            return False
    return True


def audit(d, s, rule, events):
    selected = rule["gaps"]
    check(
        selected == sorted(set(selected))
        and all(2 <= g <= d and (d - g) % 2 == 0 for g in selected),
        "bad mask",
    )
    support = sum(comb(d, t) for t in range(d + 1) if abs(d - 2 * t) in selected)
    check(
        rule["fair_keys"] == support
        and Fraction(rule["fair_probability"]) == Fraction(support, 1 << d),
        "utility",
    )
    worst = Fraction(1)
    witness = rule["example"]
    found = False
    for (k, j, u), m, x, y in events:
        a = sum(x[g] for g in selected)
        b = sum(y[g] for g in selected)
        for issue, p, q in [(True, a, b), (False, m - a, m - b)]:
            if p == q:
                continue
            if p * q == 0:
                worst = None
            elif worst is not None:
                worst = max(worst, Fraction(max(p, q), min(p, q)))
            if k == min(s, d - 1) and witness == dict(
                known_favor_first=j,
                other_upper_priors=u,
                issued=issue,
                likelihood_numerators=[p, q],
                denominator=m,
            ):
                found = True
                check(
                    rule["worst_odds_factor"]
                    == (str(Fraction(max(p, q), min(p, q))) if p * q else "infinite"),
                    "witness ratio",
                )
    check(found or (witness is None and worst == 1), "witness missing")
    check(rule["worst_odds_factor"] == (str(worst) if worst is not None else "infinite"), "factor")
    check(rule["admissible"] == (worst is not None and worst <= Fraction(5, 4)), "admissibility")


def solve(d, s, rules):
    possible = tuple(range(2 + d % 2, d + 1, 2))
    events = list(contexts(d, s))
    for method in METHODS:
        audit(d, s, rules[method], events)
        check(method == "direct" or rules[method]["admissible"], "unsafe certificate")
    check(tuple(rules["direct"]["gaps"]) == possible and not rules["silent"]["gaps"], "controls")
    weight = {g: 2 * comb(d, (d + g) // 2) for g in possible}

    def key(gaps):
        return sum(weight[g] for g in gaps), -sum(1 << possible.index(g) for g in gaps)

    residues = []
    for q in range(2, max(2, d) + 1):
        implied = {}
        for t in range(d + 1):
            implied.setdefault(t % q, set()).add(abs(2 * t - d))
        pool = {g for r in implied.values() if min(r) >= 2 for g in r}
        check(
            all((abs(2 * t - d) in pool) == (min(implied[t % q]) >= 2) for t in range(d + 1)),
            "orientation",
        )
        residues.append(sorted(pool) if safe(pool, events) else [])
    check(residues[0] == rules["parity"]["gaps"], "parity")
    check(max(residues, key=key) == rules["modular"]["gaps"], "modular")
    best = key(rules["optimal"]["gaps"])
    rejected = 0
    for count in range(len(possible) + 1):
        for subset in combinations(possible, count):
            if sum(weight[g] for g in subset) >= best[0] and key(subset) > best:
                check(not safe(subset, events), "better policy")
                rejected += 1
    return 2 ** len(possible), rejected


def check_results(plan, forecast, obs, results):
    sizes = Counter()
    blocks = defaultdict(set)
    for identifier, (n, d, b) in forecast["panels"].items():
        task, f, j = identifier.split("/")
        sizes[task] += n
        blocks[task, f].add(int(j))
        check(0 <= int(j) < b and 0 <= d <= min(n, 32), "panel")
        g = obs["gaps"][identifier]
        check(0 <= g <= d and (d - g) % 2 == 0, "gap")
    check(set(obs["gaps"]) == set(forecast["panels"]) and len(blocks) == 200, "panel IDs")
    for task, (_, n, r1, r2) in plan["tasks"].items():
        check(sizes[task] == n, "coverage")
        for f in map(str, range(10)):
            ids = [f"{task}/{f}/{j}" for j in blocks[task, f]]
            records = [forecast["panels"][p] for p in ids]
            check(all(b == len(ids) for _, _, b in records), "block count")
            first, second = [obs["accuracies"][str(r)][f] for r in (r1, r2)]
            check(first[1] == second[1] == sum(row[0] for row in records), "fold sizes")
            signed = {0}
            for p in ids:
                signed = {x + sign * obs["gaps"][p] for x in signed for sign in (-1, 1)}
            check(first[0] - second[0] in signed, "fold difference")
        for r in (r1, r2):
            accuracy = obs["accuracies"][str(r)]
            check(
                list(map(sum, zip(*(accuracy[str(f)] for f in range(10)), strict=True)))
                == accuracy["-1"],
                "totals",
            )
    for s, out in results.items():
        taskstats = {}
        for t in sizes:
            rows = [
                (obs["gaps"][i], b, forecast["rules"][f"{d}/{s}"])
                for i, (_, d, b) in forecast["panels"].items()
                if i.split("/")[0] == t
            ]
            counts = dict(n=len(rows), whole=sum(b == 1 for _, b, _ in rows))
            for m in METHODS:
                counts[m] = sum(g in r[m]["gaps"] for g, b, r in rows)
                counts["whole_" + m] = sum(b == 1 and g in r[m]["gaps"] for g, b, r in rows)
                counts["unsafe_" + m] = sum(not r[m]["admissible"] for g, b, r in rows)
            taskstats[t] = counts
        total = {k: sum(z[k] for z in taskstats.values()) for k in out["total"]}
        check(taskstats == out["tasks"] and total == out["total"], "observed tasks")
        for m in METHODS:
            avg = sum(Fraction(v[m], v["n"]) for v in taskstats.values()) / len(taskstats)
            predicted = sum(
                Fraction(forecast["rules"][f"{d}/{s}"][m]["fair_probability"])
                / taskstats[k.split("/")[0]]["n"]
                for k, (_, d, _) in forecast["panels"].items()
            ) / len(taskstats)
            check(
                avg == Fraction(out["macro"][m]) and predicted == Fraction(out["design"][m]),
                "coverage",
            )
        macro = {k: Fraction(n) for k, n in out["macro"].items()}
        check(
            out["target_parity"] == (macro["optimal"] - macro["parity"] >= Fraction(1, 10)),
            "target 1",
        )
        check(out["target_modular"] == (macro["optimal"] > macro["modular"]), "target 2")
        print(
            "Known",
            s,
            "issued",
            total["optimal"],
            "modular",
            total["modular"],
            "parity",
            total["parity"],
            "whole",
            total["whole_optimal"],
            "/",
            total["whole"],
        )


def run():
    plan = pinned("protocol", "9f19f26b660db4663676914c3d92402e1c5422f435729cf5309f482f8ab7c132")
    forecast = pinned(
        "forecast", "be95bb909c225ae87408e7f9dda681cc42b2083cefeea0b992b7a77512f55120"
    )
    obs = pinned("observed", "6744539574e72820649c443f4e31a757c6dd8fa3652dff553427e929d8966df4")
    results = pinned("results", "a980f75f7d3143190470063e80d920e83194943dc826befe0564c749cfca84af")
    counts = [solve(d, s, forecast["rules"][f"{d}/{s}"]) for d in range(33) for s in range(3)]
    print(
        "PASS",
        len(counts),
        "optima",
        sum(v[0] for v in counts),
        "masks",
        sum(v[1] for v in counts),
        "higher-priority candidates excluded",
    )
    check_results(plan, forecast, obs, results)
    print(
        "PASS",
        len(plan["tasks"]),
        "tasks",
        len(obs["gaps"]),
        "panels",
        sum(r[0] for r in forecast["panels"].values()),
        "rows",
    )


if __name__ == "__main__":
    run()
