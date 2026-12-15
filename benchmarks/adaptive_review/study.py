"""Produce the full policy distributions, including misspecified rates."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
from transfer import save

from reprocheck.adaptive_review import MODES, plan_panel
from reprocheck.public_review import require

RATES = (25, 50, 75)
SOURCE = Path(__file__).resolve().parents[1] / "errata"


def distribution(plan, mode, percent):
    rate = Fraction(percent, 100)
    a, q = rate.numerator, rate.denominator
    hist = [1]
    keep = apply = 0
    for comp in plan["components"]:
        tree = comp["trees"][mode]
        polys = [[Fraction(1)]]
        low = [0]
        high = [0]
        for _, lower, r in tree[1:]:
            poly = [Fraction(0)] * (1 + max(len(polys[lower]), len(polys[r])))
            for index, p in ((lower, q - a), (r, a)):
                for i, v in enumerate(polys[index]):
                    poly[i + 1] += v * p / q
            polys.append(poly)
            low.append(low[lower] + 1)
            high.append(high[r] + 1)
        keep += low[-1]
        apply += high[-1]
        out = [0] * (len(hist) + len(polys[-1]) - 1)
        for i, x in enumerate(hist):
            for j, y in enumerate(polys[-1]):
                count = y * q ** comp["n"]
                require(count.denominator == 1, "fractional count")
                out[i + j] += x * int(count)
        hist = out
    den = q ** plan["fixed"]
    total = sum(i * x for i, x in enumerate(hist))
    require(sum(hist) == den, "mass")
    if mode == "minimax":
        require(len(hist) - 1 == plan["worst"], "depth")
    elif plan["percent"] == percent:
        key = "expected" if mode == "adaptive" else "priority_expected"
        require(str(total) == plan[key], "mean")
    return dict(
        hist=list(map(str, hist)), denominator=str(den), total=str(total), keep=keep, apply=apply
    )


def study():
    panel = json.loads((SOURCE / "panel.json").read_bytes())
    ctrl = json.loads((SOURCE / "controls.json").read_bytes())
    plans = {}
    for name in ["primary", "history"]:
        if name == "history":
            panel["edits"] = ctrl["latest"]["edits"]
        plans[name] = {}
        for p in RATES:
            plan = plan_panel(panel, p)
            plan["costs"] = {m: {str(t): distribution(plan, m, t) for t in RATES} for m in MODES}
            plans[name][str(p)] = plan
            print(
                name,
                p,
                plan["fixed"],
                plan["worst"],
                *(
                    str(Fraction(int(plan[k]), int(plan["denominator"])))
                    for k in ("expected", "priority_expected")
                ),
            )
    return plans


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true")
    save("plans", study(), parser.parse_args().record)
