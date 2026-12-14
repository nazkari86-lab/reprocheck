"""Post-outcome comparator with eight tunable probabilities on a cycle."""

import argparse
from fractions import Fraction as F
import json

from inputs import ROOT, freeze
from design import coeffs
from reprocheck.private_coin import Constraint, simplex


def cycle(parity):
    m, q = 16, 6
    period = 17 + parity
    total = q**m
    rows = []
    for h, weights in enumerate(coeffs(m, q)):
        for j in range(period):
            counts = [0] * 9
            for s, w in enumerate(weights):
                pos = (2 * (s - j) - parity) % (2 * period)
                counts[min(pos, 2 * period - pos) // 2] += 99 * w
            rows.append(
                Constraint(f"{h}/{j}/min", tuple([-v for v in counts[1:]] + [0, 100 * total, 0]), 0)
            )
            rows.append(Constraint(f"{h}/{j}/max", tuple(counts[1:] + [total, 0, -100 * total]), 0))
    for i in range(8):
        rows.append(
            Constraint(f"peak/{i + 1}", tuple([int(i == j) for j in range(8)] + [-1, 0, 0]), 0)
        )
    for name, co, bound in [
        ("unit", [1, 0, 0], 1),
        ("upper", [0, 0, 1], 1),
        ("yes", [0, -5, 4], 0),
        ("no", [0, -4, 5], 1),
    ]:
        rows.append(Constraint(name, tuple([0] * 8 + co), bound))
    x, y = simplex([0] * 9 + [1, 0], rows)
    return dict(
        p=["0"] + list(map(str, x[:8])),
        peak=str(x[8]),
        lower=str(x[9]),
        upper=str(x[10]),
        objective=str(x[9]),
        dual={k: str(v) for k, v in y.items()},
    )


def run(record):
    channels = [cycle(i) for i in range(2)]
    main = json.loads((ROOT / "results.json").read_bytes())["pairs"]
    stats = {}
    for key, report in main.items():
        task = report["main"]["tasks"]
        diff = []
        rival = []
        for v in task.values():
            a, b, _ = map(F, v["values"])
            diff.append(a - b)
            g = v["g"]
            period = 17 + g % 2
            val = g % (2 * period)
            rival.append(
                F(channels[g % 2]["p"][min(val, 2 * period - val) // 2]) if v["active"] else F(0)
            )
        mean = sum(rival) / len(rival)
        sorted_diff = sorted(diff)
        loss = [sum(sorted_diff[:n]) / n for n in range(len(diff), 0, -1)]
        first = next(i for i, d in enumerate(loss) if d < F(1, 50))
        stats[key] = dict(cycle=str(mean), paired_worst=list(map(str, loss)), first_miss=first)
        print(
            key,
            "main",
            float(F(report["main"]["macro"][0])),
            "cycle",
            float(mean),
            "minimum deletions for miss",
            first,
        )
    freeze("challenge", dict(channels=channels, stats=stats), record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true")
    run(parser.parse_args().record)
