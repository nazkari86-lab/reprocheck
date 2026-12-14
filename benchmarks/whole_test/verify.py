"""Independent stdlib replay, no optimizer, project imports, network or dependency."""

from fractions import Fraction as F
from hashlib import sha256
import json
from math import comb, lcm
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PINS = {
    "auc": "e04c0f587947e008735547bfa8a35d6c41c213c1b3f99449c4dc1d1f25322e19",
    "forecast": "38f0b338b4b99977fc176249659cb818de8a615f40b750286ecb887d7cf3a886",
    "inputs": "7305e27149ca83228755301bf0bd1ac11871a34d61226534f9d050455ed08a41",
    "observed": "20500aab954c512cf19c4e447bff5eff4b9dd32711fdd1025f430941475fc43d",
    "protocol": "b95e45335601b14cdfe015c24f928ee4147085206e468542faf0a35920dbf235",
    "results": "3f13825b328315abadceceb6fce279290166b5261227b0fda7206b6856e5c616",
    "locked_profiles": "c92f591a8b030fc470fe01f06f76322e8ee47285408d2cc5637c73621c9f72f5",
    "whole_test": "5045619fb3b6a0f972422c67bace32d13a91911f49316ef3ec613a256242ba95",
    "challenge": "8a4fed3f47ee55bbd8b61f8ce209072bf4befa10483d3a4454675be35fed4225",
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def load(name):
    path = ROOT / (name + ".json")
    if name == "whole_test" and not path.is_file():
        path = ROOT.parents[1] / "src/reprocheck/whole_test.json"
    data = path.read_bytes()
    require(sha256(data).hexdigest() == PINS[name], "changed " + name)
    return json.loads(data)


def masses(m, q):
    for h in range(m + 1):
        values = [0] * (m + 1)
        for a in range(h + 1):
            for b in range(m - h + 1):
                values[a + b] += comb(h, a) * comb(m - h, b) * (q - 1) ** (a + m - h - b)
        require(sum(values) == q**m, "mass")
        yield h, values


def bound(m, q, odd, proof, radius=False, cycle=False):
    p = list(map(F, proof["p"]))
    require(p[0] == 0 and len(p) == 9, "truth")
    peak, lo, hi = map(F, (proof["peak"], proof["lower"], proof["upper"]))
    target = [0] * 9 + ([5, -4] if radius else [1, 0])
    x = p[1:] + [peak, lo, hi]
    scale = lcm(*(v.denominator for v in x))
    ints = [int(v * scale) for v in x]
    require(min(ints) >= 0 and max(ints) <= scale, "domain")
    dual = {k: F(v) for k, v in proof["dual"].items()}
    covered = [F(0)] * 11
    cost = F(0)

    def row(key, coeff, rhs=0):
        nonlocal cost
        require(
            sum(v * c for v, c in zip(ints, coeff, strict=True)) <= rhs * scale, "primal " + key
        )
        if key in dual:
            price = dual.pop(key)
            require(price > 0, "sign")
            cost += rhs * price
            for j, y in enumerate(coeff):
                covered[j] += price * y

    for j in range(8):
        row("peak/" + str(j + 1), [int(k == j) for k in range(8)] + [-1, 0, 0])
    row("unit", [0] * 8 + [1, 0, 0], 1)
    row("upper", [0] * 10 + [1], 1)
    if not radius:
        row("yes", [0] * 9 + [-5, 4])
        row("no", [0] * 9 + [-4, 5], 1)
    unit = 1 if radius else 100
    core = 1 if radius else 99
    total = q**m
    period = 17 + odd
    for h, w in masses(m, q):
        # Enumerate both reflections, including shifts outside the active span.
        for j in range(period) if cycle else range(-10, m + 11):
            b = [0] * 9
            for s, v in enumerate(w):
                g = abs(2 * s - 2 * j - odd)
                if cycle:
                    g = abs((g + period) % (2 * period) - period)
                b[min(g // 2, 8)] += core * v
            row(f"{h}/{j}/min", [-c for c in b[1:]] + [0, unit * total, 0])
            row(f"{h}/{j}/max", b[1:] + [(unit - core) * total, 0, -unit * total])
    objective = 5 * lo - 4 * hi if radius else lo
    require(not dual and all(a >= b for a, b in zip(covered, target, strict=True)), "dual")
    require(cost == objective == F(proof["objective"]), "duality")
    if radius:
        require(F(proof["critical"]) == objective / (4 + objective), "critical fraction")
        require(not objective or max(p) == 1, "normalization")


def baselines(m, q, odd, ref):
    choices = {}
    for k in range(1, 17):
        if k == 1:
            data = ref["direct"]
        else:
            data = ref["periods"][str(k)]
        values = []
        for h, w in masses(m, q):
            for j in range(-3, m + 4) if k == 1 else range(k):
                values.append(
                    sum(
                        v
                        for i, v in enumerate(w)
                        if ((i - j not in (0, odd)) if k == 1 else ((i - j) % k not in (0, odd)))
                    )
                )
        low = F(99 * min(values), 100 * q**m)
        high = F(99 * max(values) + q**m * int(bool(max(values))), 100 * q**m)
        weight = min(F(1), 1 / (5 * high - 4 * low)) if high and 4 * high <= 5 * low else F(0)
        require(
            [F(data[key]) for key in ("raw_lower", "raw_upper", "scale", "floor")]
            == [low, high, weight, weight * low],
            "scaled comparator",
        )
        if k > 1:
            choices[k] = weight * low
    require(ref["period"] == max(choices, key=lambda k: (choices[k], -k)), "period")


def stress(profiles):
    # First bit known zero. Conditional mass of four other bits after fixing the target.
    base = [0, 1, F(9, 23), 1]
    new = list(map(F, profiles["example/0"]["protected"]["p"]))
    eps = F(1, 324000000)
    require(324 * eps <= F(1, 100), "contamination")

    def ratio(p):
        a, b = [
            sum(
                comb(4, i)
                * (F(2 ** (4 - i), 81) + 4 * eps * (-1) ** (i + t))
                * (1 - p[abs(3 - i - t)])
                for i in range(5)
            )
            for t in (0, 1)
        ]
        return b / a

    a, b = ratio(base), ratio(new)
    require(a == F(394999917, 315999926) and F(4, 5) <= b <= F(5, 4) < a, "old dependence")
    print("PASS six-bit refusal", str(a), "to", str(b))


def observations(key, tasks, profile, observed, plan, reports, challenge):
    for name, task in tasks.items():
        v, w = task["first"], task["second"]
        require(len(v) == len(w) > 0 and set(v + w) <= set("01"), "forecasts")
        d = sum(x != y for x, y in zip(v, w, strict=True))
        pairs = [a + b for a, b in zip(v, w, strict=True)]
        encoded = (
            json.dumps(
                dict(models=plan["pairs"][key], rows=pairs), sort_keys=True, separators=(",", ":")
            )
            + "\n"
        )
        require(
            task["panel"] == sha256(encoded.encode()).hexdigest() and d == task["d"],
            "hash or disagreement",
        )
        a, b = observed[name]["hits"][key]
        require(
            0 <= min(a, b) <= max(a, b) <= len(v)
            and abs(a - b) <= d
            and (a + b - d) % 2 == 0
            and 0 <= a + b - d <= 2 * (len(v) - d),
            "unreachable score",
        )
    for setting, (m, q) in plan["settings"].items():
        report = reports[key][setting]
        sums = [F(0)] * 3
        groups = [[], []]
        differences = []
        rival = F(0)
        direct = 0
        extra = 0
        require(set(tasks) == set(report["tasks"]), "all tasks")
        for name, t in tasks.items():
            d = t["d"]
            odd = d % 2
            a, b = observed[name]["hits"][key]
            gap = abs(a - b)
            active = d >= m + 2
            direct += gap >= 2
            extra += d > 32
            code = f"{setting}/{odd}"
            require(t["selected"][setting] == (code if active else None), "assignment")
            values = [F(0)] * 3
            if active:
                rec = profile[code]
                ref = rec["reference"]
                period = ref["period"]
                k = (d + gap) // 2
                if (k % period) not in {d // 2 % period, ((d + 1) // 2) % period}:
                    values[1] = F(ref["periods"][str(period)]["scale"])
                if gap >= 2:
                    values[2] = F(ref["direct"]["scale"])
                values[0] = F(rec["protected"]["p"][min(gap // 2, 8)])
                groups[odd].append(values[0])
                if setting == "main":
                    r = 17 + odd
                    g = abs((gap + r) % (2 * r) - r)
                    rival += F(challenge["channels"][odd]["p"][g // 2])
            require(
                report["tasks"][name]
                == dict(d=d, g=gap, active=active, values=list(map(str, values))),
                "cell",
            )
            sums = [a + b for a, b in zip(sums, values, strict=True)]
            differences.append(values[0] - values[1])
        for i, group in enumerate(groups):
            sub = report["by_parity"][str(i)]
            require(sub["n"] == len(group) and F(sub["expected"]) == sum(group), "stratum")
        n = len(tasks)
        require(
            n - sum(map(len, groups)) == report["guarded"]
            and extra == report["beyond32"]
            and direct == report["direct_gaps"],
            "totals",
        )
        require(
            [str(v / n) for v in sums] == report["macro"]
            and F(report["delta"]) == sum(differences) / n,
            "task mean",
        )
        if setting == "main":
            data = challenge["stats"][key]
            require(rival / n == F(data["cycle"]), "post-outcome rival")
            ordered = sorted(differences, reverse=True)
            worst = [sum(ordered[j:]) / (n - j) for j in range(n)]
            require(
                worst == list(map(F, data["paired_worst"]))
                and next(j for j, v in enumerate(worst) if v < F(1, 50)) == data["first_miss"],
                "deletions",
            )
            print(
                key,
                n,
                "win/tie/loss",
                sum(v > 0 for v in differences),
                differences.count(0),
                sum(v < 0 for v in differences),
                "minimum deletions",
                data["first_miss"],
            )
        print("PASS", key, setting, n, "tasks, delta", round(float(sum(differences) / n), 7))


def verify():
    plan = load("protocol")
    profiles = load("whole_test")
    locked = load("locked_profiles")
    for name, old in locked.items():
        new = profiles[name]
        require(old["protected"] == new["protected"], "changed policy")
        a, b = old["reference"], new["reference"]
        require(a["period"] == b["period"] and a["periods"] == b["periods"], "changed period")
        require(a["direct"]["scale"] == b["direct"]["scale"] == "0", "direct scale")
        require(b["direct"]["raw_upper"] == "1", "missing extreme shift")
    print("PASS all 6 frozen decisions and all baseline scales unchanged")
    extra = load("challenge")
    for name, (m, q) in plan["settings"].items():
        for parity in range(2):
            rec = profiles[f"{name}/{parity}"]
            require([rec["m"], rec["q"], rec["parity"]] == [m, q, parity], "profile")
            for key in ("protected", "margin"):
                bound(m, q, parity, rec[key], key == "margin")
            baselines(m, q, parity, rec["reference"])
            if name == "main":
                bound(m, q, parity, extra["channels"][parity], cycle=True)
    print("PASS 14 exact LP certificates and 96 scaled comparators")
    stress(profiles)
    forecast = load("forecast")
    observed = load("observed")
    results = load("results")
    inputs = load("inputs")
    require(
        forecast["pins"]
        == dict(protocol=PINS["protocol"], inputs=PINS["inputs"], profiles=PINS["locked_profiles"])
        and results["forecast"] == PINS["forecast"],
        "locks",
    )
    require(len(inputs) == 43 and set(inputs) == set(observed), "selection")
    require(
        all(x["overlap"][-1] == 0 and x["overlap"][0] in (0, None) for x in observed.values()),
        "row overlap",
    )
    for key, tasks in forecast["tasks"].items():
        require(
            {k for k, v in inputs.items() if "missing" not in v[key]} == set(tasks)
            and len(tasks) >= 35,
            "covered",
        )
        observations(key, tasks, profiles, observed, plan, results["pairs"], extra)
    scores = load("auc")
    require(
        len(scores) == 164
        and all(abs(float(1 - F(v)) - err) == diff <= 1e-6 for v, err, diff in scores.values()),
        "published alignment",
    )
    ok = all(
        F(profiles[f"main/{i}"]["protected"]["lower"]) >= bound_
        for i, bound_ in enumerate([F(3, 5), F(7, 20)])
    )
    success = all(F(r["main"]["delta"]) >= F(1, 50) for r in results["pairs"].values())
    require([ok, success] == results["targets"], "endpoint mismatch")
    print("PASS registered endpoints", ok, success)


if __name__ == "__main__":
    verify()
