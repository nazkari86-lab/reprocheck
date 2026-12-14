"""Construct the two exact LP witnesses for each setting and parity."""

from fractions import Fraction as F
import argparse

from inputs import PLAN, ROOT, encode, need, sha
from reprocheck.private_coin import Constraint, simplex

K = 8
DEST = ROOT.parents[1] / "src/reprocheck/whole_test.json"


def coeffs(m, q):
    for h in range(m + 1):
        weights = [1]
        for i in range(m):
            a, b = (1, q - 1) if i < h else (q - 1, 1)
            weights = [a * x + b * y for x, y in zip(weights + [0], [0] + weights)]
        yield weights


def histogram(weights, odd, j):
    counts = [0] * (K + 1)
    for s, v in enumerate(weights):
        counts[min(abs(2 * (s - j) - odd) // 2, K)] += v
    return counts


def program(m, q, odd, radius=False):
    total = q**m
    rows = []
    unit = 1 if radius else 100
    scale = 1 if radius else 99
    for h, w in enumerate(coeffs(m, q)):
        # For odd d the first gap at j=-K is 2K-1. Include the next
        # shift to represent a support entirely inside the constant tail.
        for j in range(-K - odd, (m - odd) // 2 + 1):
            c = [v * scale for v in histogram(w, odd, j)[1:]]
            rows.append(
                Constraint(f"{h}/{j}/min", tuple([-v for v in c] + [0, unit * total, 0]), 0)
            )
            rows.append(
                Constraint(f"{h}/{j}/max", tuple(c + [(unit - scale) * total, 0, -unit * total]), 0)
            )
    for i in range(K):
        rows.append(
            Constraint(f"peak/{i + 1}", tuple([int(i == k) for k in range(K)] + [-1, 0, 0]), 0)
        )
    rows.append(Constraint("unit", tuple([0] * K + [1, 0, 0]), 1))
    rows.append(Constraint("upper", tuple([0] * K + [0, 0, 1]), 1))
    if not radius:
        rows.append(Constraint("yes", tuple([0] * K + [0, -5, 4]), 0))
        rows.append(Constraint("no", tuple([0] * K + [0, -4, 5]), 1))
    obj = [0] * K + [0, 5, -4] if radius else [0] * K + [0, 1, 0]
    x, y = simplex(obj, rows)
    value = sum(a * b for a, b in zip(x, obj, strict=True))
    upper = x[-1]
    peak = max(x[:K])
    low = x[-2]
    need(peak == x[-3] or value == 0, "peak")
    record = dict(
        p=["0"] + list(map(str, x[:K])),
        peak=str(x[-3]),
        lower=str(low),
        upper=str(upper),
        objective=str(value),
        dual={k: str(v) for k, v in y.items()},
    )
    if radius:
        record["critical"] = str(value / (4 + value))
    return record


def baseline(m, q, odd):
    def scaled(masses):
        a = F(99 * min(masses), 100 * q**m)
        b = F(99 * max(masses) + q**m, 100 * q**m)
        f = min(F(1), 1 / (5 * b - 4 * a)) if 4 * b <= 5 * a else F(0)
        return dict(raw_lower=str(a), raw_upper=str(b), scale=str(f), floor=str(f * a))

    direct = scaled(
        [q**m - histogram(w, odd, j)[0] for w in coeffs(m, q) for j in range(-1 - odd, m + 1)]
    )
    options = {}
    for k in range(2, 17):
        if k == 2 and odd:
            options[str(k)] = dict(raw_lower="0", raw_upper="0", scale="0", floor="0")
        else:
            options[str(k)] = scaled(
                [
                    sum(v for s, v in enumerate(w) if (s - j) % k > odd)
                    for w in coeffs(m, q)
                    for j in range(k)
                ]
            )
    best = max(options, key=lambda k: (F(options[k]["floor"]), -int(k)))
    return dict(direct=direct, period=int(best), periods=options)


def build():
    rows = {}
    for name, (m, q) in PLAN["settings"].items():
        for odd in range(2):
            record = dict(
                m=m,
                q=q,
                parity=odd,
                protected=program(m, q, odd),
                margin=program(m, q, odd, True),
                reference=baseline(m, q, odd),
            )
            rows[name + "/" + str(odd)] = record
            ref = record["reference"]
            k = ref["period"]
            print(
                name,
                odd,
                "floor",
                float(F(record["protected"]["lower"])),
                "critical",
                float(F(record["margin"]["critical"])),
                "direct",
                ref["direct"]["floor"],
                "period",
                k,
                float(F(ref["periods"][str(k)]["floor"])),
                flush=True,
            )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    raw = encode(build())
    if args.record:
        with DEST.open("xb") as f:
            f.write(raw)
    need(raw == DEST.read_bytes(), "changed profiles")
    print("MATCH profiles", sha(raw))
