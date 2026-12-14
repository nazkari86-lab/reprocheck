"""A post-study, exact six-bit counterexample. No package, labels or network."""

from collections import Counter
from fractions import Fraction as F
from itertools import product
import json
from pathlib import Path


def require(ok):
    if not ok:
        raise ValueError("counterexample failed")


def check():
    raw = json.loads((Path(__file__).parent / "forecast.json").read_bytes())
    p = {int(k): F(x) for k, x in raw["rules"][6]["preserve"]["probabilities"].items()}
    require(p == {0: 0, 2: 1, 4: F(9, 23), 6: 1})
    keys = list(product((0, 1), repeat=6))
    base = {x: F(2 ** (4 - sum(x[2:])), 324) for x in keys}

    def projection(law, i):
        out = Counter()
        for x, weight in law.items():
            out[x[:i] + x[i + 1 :]] += weight
        return out

    def chance(law, known, target):
        subset = [x for x in keys if x[:2] == (known, target)]
        mass = sum(law[x] for x in subset)
        require(mass == F(1, 4))
        return sum(law[x] * p[abs(6 - 2 * sum(x))] for x in subset) / mass

    a, b = (chance(base, 0, t) for t in (0, 1))
    require(5 * a - 4 * b == 1)
    print("Product", a, b, "abstention likelihood ratio", (1 - b) / (1 - a))
    for delta in (F(1, 648), F(1, 324000000)):
        law = {x: base[x] + (-1) ** sum(x) * delta for x in keys}
        require(sum(law.values()) == 1 and min(law.values()) > 0)
        require(all(projection(law, i) == projection(base, i) for i in range(6)))
        require(sum(abs(law[x] - base[x]) for x in keys) / 2 == 32 * delta)
        c, d = (chance(law, 0, t) for t in (0, 1))
        require(c - a == F(592, 23) * delta and d - b == F(664, 23) * delta)
        ratio = (1 - d) / (1 - c)
        require(5 * c - 4 * d == 1 + F(304, 23) * delta and ratio > F(5, 4))
        print("PASS", delta, "all 6 five-bit marginals equal, refusal ratio", ratio)
    # At fair marginal probabilities, four-wise independence can still allow certainty.
    law = {x: F(1 - (sum(x[1:]) % 2), 32) for x in keys}
    require(sum(law.values()) == 1)
    for i in range(6):
        for j in range(i):
            require(set(projection(projection(law, i), j).values()) == {F(1, 16)})
    # Here the independent first bit is the target. Average out the second.
    a, b = (sum(chance(law, t, k) for k in (0, 1)) / 2 for t in (0, 1))
    require(a == 1 and b == F(27, 184))
    print("PASS uniform four-bit marginals, refusal reveals first bit without side information")


if __name__ == "__main__":
    check()
