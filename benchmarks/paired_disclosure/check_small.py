"""Exhaustive finite oracle independent of the cutoff and endpoint code."""

from fractions import Fraction
from itertools import product
from math import comb

from reprocheck.paired import Margins


def oracle(b: int, c: int) -> Fraction:
    n = b + c
    return min(Fraction(1), Fraction(2 * sum(comb(n, j) for j in range(min(b, c) + 1)), 2**n))


def run() -> dict[str, int]:
    tables = openings = 0
    for n in range(1, 13):
        for a, b in product(range(n + 1), repeat=2):
            margins = Margins(n, a, b)
            # Generate every compatible complete table without the solver.
            feasible = []
            for z in range(n + 1):
                table = (n - a - b + z, b - z, a - z, z)
                if min(table) >= 0:
                    p = oracle(table[1], table[2])
                    assert margins.p(z) == p
                    feasible.append((table, p))
                    tables += 1
            for alpha in (Fraction(1, 20), Fraction(1, 100)):
                cut = margins.threshold(alpha)
                for table, prob in feasible:
                    best = n
                    for visible in product(*(range(x + 1) for x in table)):
                        possible = [
                            (t[3], p <= alpha)
                            for t, p in feasible
                            if all(x >= y for x, y in zip(t, visible))
                        ]
                        answers = {decision for _, decision in possible}
                        assert margins.bounds(visible) == (possible[0][0], possible[-1][0])
                        if len(answers) == 1:
                            best = min(best, sum(visible))
                            verdict = "reject" if True in answers else "retain"
                        else:
                            verdict = "undetermined"
                        assert margins.decide(cut, visible) == verdict
                        openings += 1
                    cell, cost = margins.minimum(cut, prob <= alpha)
                    assert cost == best and table[cell] >= cost
    return {"complete_tables": tables, "opening_checks": openings}


if __name__ == "__main__":
    print(run())
