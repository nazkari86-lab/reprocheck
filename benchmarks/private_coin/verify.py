"""Standard-library replay of all statement bounds, public panels and paired outcomes.

Does not import the optimizer, CLI, benchmark pipeline, NumPy or SciPy.
Run with Python 3.11 or newer. No network required.
"""

from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
from math import comb, lcm
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
PINS = {
    "auc": "903c0a6c99880712a2d0b17b4b7e1a4b96d69a4923197b526a92280461a40ac2",
    "follow_forecast": "58aa12262cb3da5cb532953791356ede6ed23588e8f55bcc523890e303d613c2",
    "follow_inputs": "bc1d92eb0bd5995aaa6439d1c602112329092e80d2197238436d6762045382d9",
    "follow_observed": "c8de7997c12feb5883ad592bcfb6df21c13996561d53be825e3c7ed9c4eca34a",
    "follow_results": "8f73a6844d60d1642b5bc9a0baf77d09f1cc125c4251cdede5e3a3054dea5ce8",
    "followup": "961879ac803fd0310331e7895504aa0526d2d8bee5748be195a1423d2be03321",
    "forecast": "f39dd5a6ac572c1f5cd899ec798ee9cf30cfe9423d0f5ef63ba4dc159f42ad23",
    "inputs": "83359e90bc147cb1ede0252f11ea5ca0ba8076f773c1ad504d40a1307a41b399",
    "observed": "97599a22d83c310952b492843a520de53be19371f23a9b3576e04308643dc854",
    "protocol": "9114e54f88d47833329ad00ef6dc9a30f6f22490868b9d98b6ca093024052a05",
    "results": "a7d68e7d06afd8f2fae32709eaff9edd947c942c4d61169ee2a5f67228839f86",
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read(name):
    b = (ROOT / (name + ".json")).read_bytes()
    check(sha256(b).hexdigest() == PINS[name], "drift " + name)
    return json.loads(b)


def contexts(d, q):
    for known in range(min(2, d)):
        n = d - known - 1
        for high in range(n + 1):
            low = n - high
            mass = [0] * (n + 1)
            for x in range(high + 1):
                for y in range(low + 1):
                    mass[x + y] += comb(high, x) * comb(low, y) * (q - 1) ** (x + low - y)
            check(sum(mass) == q**n, "mass")
            for j in range(known + 1):
                a = [0] * (d + 1)
                b = [0] * (d + 1)
                for t, w in enumerate(mass):
                    a[abs(d - 2 * (j + t))] += w
                    b[abs(d - 2 * (j + t + 1))] += w
                yield j, high, known, q**n, a, b


def legal(gaps, events):
    for _, _, _, total, x, y in events:
        a = sum(x[i] for i in gaps)
        b = sum(y[i] for i in gaps)
        if 4 * max(a, b) > 5 * min(a, b) or 4 * (total - min(a, b)) > 5 * (total - max(a, b)):
            return False
    return True


def deterministic(d, events, rule, levels, weights):
    # Recompute the exact first admissible mask, not just the feasibility of the incumbent.
    def gaps(mask):
        return [x for i, x in enumerate(levels) if mask & (1 << i)]

    def objective(mask):
        return -sum(weights[g] for g in gaps(mask)), mask

    candidates = range(1 << len(levels))
    best = next(gaps(m) for m in sorted(candidates, key=objective) if legal(gaps(m), events))
    check(best == rule["deterministic"], "deterministic optimum")
    modular = [0]
    for k in range(2, d + 1):
        bad = {t % k for t in range(d + 1) if abs(2 * t - d) < 2}
        m = sum(1 << i for i, g in enumerate(levels) if (d - g) // 2 % k not in bad)
        if legal(gaps(m), events):
            modular.append(m)
    check(gaps(min(modular, key=objective)) == rule["modular"], "modular")
    check(legal(levels, events) == rule["direct_legal"], "direct")
    return len(candidates)


def bound(d, events, levels, weights, channel, mandatory):
    pr = {int(g): F(x) for g, x in channel["probabilities"].items()}
    check(set(pr) == set(range(d % 2, d + 1, 2)), "domain")
    check(
        all(int(g in mandatory) <= v <= int(g >= 2) for g, v in pr.items()),
        "truthfulness or dominance",
    )
    value = sum(comb(d, t) * pr[abs(d - 2 * t)] for t in range(d + 1))
    check(value == F(channel["fair_probability"]) * 2**d, "expected utility")
    scale = lcm(*(v.denominator for v in pr.values()))
    check(scale == int(channel["denominator"]), "coin grid")
    grid = {g: int(p * scale) for g, p in pr.items()}
    dual = {name: F(x) for name, x in channel["dual"].items()}
    check(all(v > 0 for v in dual.values()), "dual sign")
    free = set(levels) - set(mandatory)
    prices = {g: dual.pop(f"box/{g}", F(0)) for g in free}
    cost = sum(prices.values()) + sum(weights[g] for g in mandatory)
    for j, h, k, total, a, b in events:
        left = sum(a[g] * grid[g] for g in levels)
        right = sum(b[g] * grid[g] for g in levels)
        for u, v in [(left, right), (right, left)]:
            check(
                4 * u <= 5 * v and 4 * (total * scale - u) <= 5 * (total * scale - v),
                "conditional odds",
            )
        if k != min(1, d - 1):
            continue
        for direction, (x, y) in enumerate(((a, b), (b, a))):
            low = dual.pop(f"{j}/{h}/{direction}/lo", F(0))
            high = dual.pop(f"{j}/{h}/{direction}/hi", F(0))
            if low == high == 0:
                continue
            cost += high * total
            for g in levels:
                price = (5 * x[g] - 4 * y[g]) * (high - low)
                if g in free:
                    prices[g] += price
                else:
                    cost -= price
    check(not dual and all(prices[g] >= weights[g] for g in free), "dual coverage")
    check(cost == value, "strict duality gap")
    return value


def certificates(all_rules):
    masks = 0
    impossible = {}
    for key, table in all_rules.items():
        q = int(key)
        impossible[q] = []
        check(len(table) == 33, "table size")
        for d, rule in enumerate(table):
            events = list(contexts(d, q))
            levels = list(range(d % 2 + 2, d + 1, 2))
            weights = Counter()
            for t in range(d + 1):
                weights[abs(d - 2 * t)] += comb(d, t)
            masks += deterministic(d, events, rule, levels, weights)
            keep = bound(d, events, levels, weights, rule["preserve"], rule["deterministic"])
            best = bound(d, events, levels, weights, rule["unrestricted"], [])
            check(keep <= best, "nested feasible sets")
            if not best:
                impossible[q].append(d)
        print("q", q, "no truthful positives possible at d", impossible[q])
    print("PASS", masks, "masks, 99 deterministic optima, 198 exact randomized optima")
    return impossible


def shapes(name, item, models):
    a, b = item["first"], item["second"]
    check(len(a) == len(b) > 0 and set(a + b) <= set("01"), "predictions")
    indices = sorted(range(len(a)), key=lambda i: sha256(f"rc51/{name}/{i}".encode()).digest())
    queue = [indices[i : i + 64] for i in range(0, len(a), 64)]
    expected = []
    while queue:
        ids = queue.pop(0)
        rows = [a[i] + b[i] for i in ids]
        d = rows.count("01") + rows.count("10")
        if d > 32:
            split = len(ids) // 2
            queue[:0] = [ids[:split], ids[split:]]
        else:
            raw = (
                json.dumps(dict(models=models, rows=rows), separators=(",", ":")) + "\n"
            ).encode()
            expected.append([len(ids), d, sha256(raw).hexdigest()])
    check([p[:3] for p in item["panels"]] == expected, "public panels")


def outcomes(tasks, observed, rules, report, impossible, draw):
    check(tasks.keys() == observed.keys() == report["tasks"].keys(), "roster")
    blocked = 0
    eligible = 0
    all_totals = Counter()
    distribution = Counter()
    summaries = {}
    for name, item in tasks.items():
        totals = Counter()
        for (n, d, _, u), (a, b) in zip(item["panels"], observed[name]["hits"], strict=True):
            t = (d + a - b) // 2
            check(
                (a - b + d) % 2 == 0 and 0 <= t <= d and 0 <= a - t <= n - d,
                "infeasible score pair",
            )
            g = abs(a - b)
            rule = rules[d]
            distribution[str(d)] += 1
            blocked += int(d in impossible)
            eligible += int(d in impossible and g >= 2)
            keep = F(rule["preserve"]["probabilities"][str(g)])
            best = F(rule["unrestricted"]["probabilities"][str(g)])
            fixed = int(g in rule["deterministic"])
            totals.update(
                dict(
                    n=1,
                    disagreements=d,
                    first_hits=t,
                    modular=int(g in rule["modular"]),
                    direct=int(g >= 2),
                    deterministic=fixed,
                    preserve=keep,
                    unrestricted=best,
                    extra_chances=int(keep > fixed),
                    free_loss=int(best < fixed),
                    unsafe=int(not rule["direct_legal"]),
                    fair_preserve=F(rule["preserve"]["fair_probability"]),
                    fair_unrestricted=F(rule["unrestricted"]["fair_probability"]),
                )
            )
            if draw:
                den = int(rule["preserve"]["denominator"])
                check(type(u) is int and 0 <= u < den, "draw range")
                totals["draw"] += int(F(u, den) < keep)
            else:
                check(u is None, "unexpected follow-up draw")
        summaries[name] = totals
        check(dict(totals) == {k: F(v) for k, v in report["tasks"][name].items()}, "task outcomes")
        all_totals.update(totals)
    check(
        dict(distribution) == report["by_d"]
        and dict(all_totals) == {k: F(v) for k, v in report["counts"].items()},
        "aggregate outcomes",
    )
    keys = [
        "modular",
        "direct",
        "deterministic",
        "preserve",
        "unrestricted",
        "fair_preserve",
        "fair_unrestricted",
    ] + (["draw"] if draw else [])
    avg = {k: sum(F(t[k], t["n"]) for t in summaries.values()) / len(tasks) for k in keys}
    check(avg == {k: F(v) for k, v in report["macro"].items()}, "task-weighted averages")
    for k in ["preserve", "unrestricted"] + (["draw"] if draw else []):
        v = [x[k] - x["deterministic"] for x in summaries.values()]
        check(
            dict(
                improved=sum(x > 0 for x in v),
                same=v.count(0),
                worse=sum(x < 0 for x in v),
                delta=str(avg[k] - avg["deterministic"]),
            )
            == report["differences"][k],
            "sign comparisons",
        )
    check(
        (avg["preserve"] - avg["deterministic"] >= F(1, 100)) == report["target"],
        "primary endpoint",
    )
    print(
        "PASS",
        len(tasks),
        "tasks",
        all_totals["n"],
        "panels",
        blocked,
        "forced silence,",
        eligible,
        "of those with gap >= 2",
    )
    return avg


def verify():
    plan, primary = read("protocol"), read("forecast")
    follow, all_rules = read("followup"), read("follow_forecast")
    check(
        primary["protocol"] == PINS["protocol"]
        and primary["inputs"] == PINS["inputs"]
        and all_rules["plan"] == PINS["followup"]
        and all_rules["inputs"] == PINS["follow_inputs"],
        "commitments",
    )
    rules = all_rules["rules"]
    check(set(rules) == {"3", "6", "10"} and primary["rules"] == rules["3"], "unchanged prior")
    impossible = certificates(rules)
    raw = read("inputs")
    extra = read("follow_inputs")
    check(raw.keys() == extra.keys() == plan["tasks"].keys() and len(raw) == 43, "selected names")
    tasks = primary["tasks"]
    check({k for k, v in raw.items() if "missing" not in v} == set(tasks), "coverage")
    for name, item in tasks.items():
        shapes(name, item, plan["models"])
    first = read("results")
    check(first["forecast"] == PINS["forecast"], "first result lock")
    print("Initial study")
    outcomes(tasks, read("observed"), rules["3"], first, impossible[3], True)
    observed, results = read("follow_observed"), read("follow_results")
    check(all(observed[n]["overlap"] == 0 for n in tasks), "overlap")
    tests = []
    reversals = []
    for key, models in follow["pairs"].items():
        data = all_rules["pairs"][key]
        check(
            {k for k, v in extra.items() if "missing" not in v[key]} == set(data), "second coverage"
        )
        subset = {k: v["pairs"][key] for k, v in observed.items() if key in v["pairs"]}
        for name, item in data.items():
            shapes(name, item, models)
        for q in ["3", "6", "10"]:
            report = results["pairs"][key][q]
            check(report["forecast"] == PINS["follow_forecast"], "second result lock")
            print(key, q, end=" ")
            avg = outcomes(data, subset, rules[q], report, impossible[int(q)], False)
            if q == "6":
                tests.append(report["target"])
            if q == "3":
                reversals.append(avg["preserve"] > avg["unrestricted"])
    check(
        all(tests) == results["target"] and all(reversals) == results["reversal"],
        "paired endpoints",
    )
    scores = read("auc")
    check(
        len(scores) == 242
        and all(abs(float(1 - F(v)) - err) == delta <= 1e-6 for v, err, delta in scores.values()),
        "archived AUC summaries",
    )
    print("PASS registered criteria", first["target"], results["target"], results["reversal"])


if __name__ == "__main__":
    verify()
