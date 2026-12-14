"""Exact optimization of one truthful bit with hidden, label-independent randomness."""

from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from math import lcm
import secrets

from .conditional_gap import Rule, plan
from .public_review import require


@dataclass(frozen=True)
class Constraint:
    name: str
    row: tuple[int, ...]
    bound: int


def constraints(rule: Rule, fixed: set[int]) -> list[Constraint]:
    """Substitute the mandatory probabilities of one before pivoting."""
    out: list[Constraint] = []
    levels = rule.levels
    total = rule.prior ** max(0, rule.d - 2)

    def add(name: str, row: tuple[int, ...], bound: int) -> None:
        coeff = dict(zip(levels, row, strict=True))
        out.append(
            Constraint(
                name,
                tuple(coeff[g] for g in levels if g not in fixed),
                bound - sum(coeff[g] for g in fixed),
            )
        )

    for c in rule.cases:
        for orient, (a, b) in enumerate(((c.zero, c.one), (c.one, c.zero))):
            prefix = f"{c.fixed_first}/{c.upper_priors}/{orient}"
            line = tuple(5 * x - 4 * y for x, y in zip(a, b, strict=True))
            add(prefix + "/lo", tuple(-v for v in line), 0)
            add(prefix + "/hi", line, total)
    for g in levels:
        if g not in fixed:
            add(f"box/{g}", tuple(int(i == g) for i in levels), 1)
    return out


def simplex(
    weights: list[int], rows: list[Constraint]
) -> tuple[list[Fraction], dict[str, Fraction]]:
    """Maximize w.x with A.x <= b, x >= 0, b >= 0, and explicit box bounds.

    Common positive denominator D. Each row represents
    D * basic + coefficients * nonbasic = rhs. The last row tracks the
    objective. Bareiss-style updates keep integers throughout. Bland's
    ordering also applies to zero-ratio pivots at the origin.
    """
    n = len(weights)
    matrix = [[*r.row, r.bound] for r in rows] + [[-w for w in weights] + [0]]
    nonbasic = list(range(n))
    basic = list(range(n, n + len(rows)))
    denom = 1
    while True:
        entering = [k for k, v in enumerate(matrix[-1][:-1]) if v < 0]
        if not entering:
            break
        k = min(entering, key=nonbasic.__getitem__)
        choices = (i for i in range(len(rows)) if matrix[i][k] > 0)
        h = min(choices, key=lambda i: (Fraction(matrix[i][-1], matrix[i][k]), basic[i]))
        pivot = matrix[h]
        p = pivot[k]
        for i, row in enumerate(matrix):
            if i == h:
                continue
            u = row[k]
            matrix[i] = [(p * x - u * y) // denom for x, y in zip(row, pivot, strict=True)]
            matrix[i][k] = -u
        pivot[k] = denom
        denom = p
        basic[h], nonbasic[k] = nonbasic[k], basic[h]
    x = [Fraction(0)] * n
    for i, j in enumerate(basic):
        if j < n:
            x[j] = Fraction(matrix[i][-1], denom)
    dual = {
        rows[j - n].name: Fraction(matrix[-1][i], denom)
        for i, j in enumerate(nonbasic)
        if j >= n and matrix[-1][i]
    }
    # Check the witness from the original rows, independently of pivot history.
    assert all(v >= 0 for v in x) and all(v > 0 for v in dual.values())
    assert all(sum(a * b for a, b in zip(r.row, x, strict=True)) <= r.bound for r in rows)
    used = [(r, dual[r.name]) for r in rows if r.name in dual]
    assert all(sum(r.row[j] * v for r, v in used) >= w for j, w in enumerate(weights))
    assert sum(w * v for w, v in zip(weights, x, strict=True)) == sum(r.bound * v for r, v in used)
    return x, dual


@dataclass(frozen=True)
class Channel:
    d: int
    policy: str
    probabilities: tuple[Fraction, ...]
    fair: Fraction
    dual: tuple[tuple[str, Fraction], ...]
    denominator: int

    def sample(self, gap: int) -> bool:
        # Draw from the same range even on a forced response. No seed or
        # probability belongs in the receipt. An actual deployment must also
        # handle timing, retries, storage and the origin of randomness.
        draw = secrets.randbelow(self.denominator)
        p = self.probabilities[gap]
        return draw < p.numerator * (self.denominator // p.denominator)

    def report(self) -> dict:
        return dict(
            probabilities={
                str(g): str(self.probabilities[g]) for g in range(self.d % 2, self.d + 1, 2)
            },
            fair_probability=str(self.fair),
            dual={name: str(v) for name, v in self.dual},
            denominator=str(self.denominator),
        )


@lru_cache(maxsize=198, typed=True)
def optimize(d: int, policy: str, prior: int = 3) -> Channel:
    require(policy in ("preserve", "unrestricted"), "unknown private coin policy")
    rule = plan(d, prior=prior)
    fixed = set(rule.gaps("optimal")) if policy == "preserve" else set()
    free = [g for g in rule.levels if g not in fixed]
    w = dict(zip(rule.levels, rule.weights, strict=True))
    xs, dual = simplex([w[g] for g in free], constraints(rule, fixed))
    p = [Fraction(int(g in fixed)) for g in range(d + 1)]
    for g, v in zip(free, xs, strict=True):
        p[g] = v
    fair = sum((w[g] * p[g] for g in w), Fraction(0)) / (2**d)
    return Channel(
        d, policy, tuple(p), fair, tuple(sorted(dual.items())), lcm(*(f.denominator for f in p))
    )
