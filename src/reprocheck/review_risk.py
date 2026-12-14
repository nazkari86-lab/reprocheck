"""Fixed-size sampling certificates for exclusions on a frozen binary score table."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations
from math import comb
from typing import Iterable

MODES = ("individual", "holm", "sign")


def mask(indices: Iterable[int]) -> int:
    bits = 0
    for i in indices:
        bits |= 1 << i
    return bits


@lru_cache(maxsize=8192)
def residual_cap(population: int, draws: int, hits: int, inverse_risk: int) -> int:
    """Invert a one-sided hypergeometric test, using integers even at equality."""
    if not (0 <= hits <= draws <= population and inverse_risk > 1):
        raise ValueError("invalid finite population parameters")
    denominator = comb(population, draws)
    low, high = hits, hits + population - draws
    while low < high:
        total = (low + high + 1) // 2
        others = population - total
        # Sum down from the last included point. Every division is exact.
        term = comb(total, hits) * comb(others, draws - hits)
        tail = term
        for i in range(hits, max(0, draws - others), -1):
            if tail * inverse_risk > denominator:
                break
            term = term * i * (others - draws + i) // ((total - i + 1) * (draws - i + 1))
            tail += term
        if tail * inverse_risk > denominator:
            low = total
        else:
            high = total - 1
    return low - hits


@lru_cache(maxsize=16384)
def _cutoffs(n: int, family: int) -> tuple[int, ...]:
    # Largest Holm divisor at .05 for each attainable gap, starting at the centre.
    i = n // 2
    mass = comb(n, i)
    den = 1 << n
    tail = (den + (mass if n % 2 == 0 else 0)) // 2
    out = []
    while True:
        limit = min(family, den // (40 * tail))
        out.append(limit)
        if limit == family or i == 0:
            return tuple(out)
        tail -= mass
        mass = mass * i // (n - i + 1)
        i -= 1


def strength(a: int, b: int, family: int) -> int:
    table = _cutoffs(a + b, family)
    return table[min(abs(a - b) // 2, len(table) - 1)]


def endpoints(a: int, b: int, left: int, right: int, family: int) -> tuple[int, int]:
    """Weakest and strongest evidence after at most left/right deletions."""
    weak = strength(a - min(left, max(0, a - b)), b - min(right, max(0, b - a)), family)
    strong = max(strength(a - left, b, family), strength(a, b - right, family))
    return weak, strong


def holm(limits: list[int]) -> list[bool]:
    # Sorting truncated floor(.05/p) preserves each step, even within ties.
    out = [False] * len(limits)
    for rank, i in enumerate(sorted(range(len(limits)), key=limits.__getitem__, reverse=True)):
        if limits[i] < len(limits) - rank:
            break
        out[i] = True
    return out


@dataclass(frozen=True)
class Evidence:
    pairs: list[tuple[int, int]]
    sides: list[tuple[int, int]]
    eligible: int

    @classmethod
    def from_columns(cls, columns: list[int]) -> Evidence:
        pairs = list(combinations(range(len(columns)), 2))
        sides = [(columns[i] & ~columns[j], columns[j] & ~columns[i]) for i, j in pairs]
        eligible = 0
        for a, b in sides:
            eligible |= a | b
        return cls(pairs, sides, eligible)


@dataclass
class Bounds:
    residual: int
    counts: list[tuple[int, int]]
    caps: list[tuple[int, int]]
    outcomes: dict[str, list[int | None]]


def certify(
    table: Evidence,
    frame: int,
    prefix: int,
    draw: int,
    excluded: int,
    *,
    joint: bool = True,
) -> Bounds:
    """The frame is the population AFTER the fully reviewed fixed prefix."""
    if (
        not table.pairs
        or min(frame, prefix, draw, excluded) < 0
        or prefix & frame
        or table.eligible & ~(frame | prefix)
        or draw & ~frame
        or excluded & ~(draw | prefix)
    ):
        raise ValueError("incomplete frame, overlapping samples or unreviewed labels")
    size, n = frame.bit_count(), draw.bit_count()
    found = excluded & draw
    family = len(table.pairs)
    residual = residual_cap(size, n, found.bit_count(), 40 if joint else 20)
    free = frame & ~draw

    def cap(side: int) -> int:
        available = min(residual, (free & side).bit_count())
        if not joint or not available:
            return available
        return min(available, residual_cap(size, n, (side & found).bit_count(), 80 * family))

    counts, caps, low, high = [], [], [], []
    signs: list[int | None] = []
    for x, y in table.sides:
        a, b = (x & ~excluded).bit_count(), (y & ~excluded).bit_count()
        left, right = cap(x), cap(y)
        counts.append((a, b))
        caps.append((left, right))
        weak, strong = endpoints(a, b, left, right, family)
        low.append(weak)
        high.append(strong)
        if a - left > b:
            signs.append(1)
        elif b - right > a:
            signs.append(-1)
        else:
            signs.append(0 if a == b and left == right == 0 else None)

    def agreed(lo: Iterable[bool], hi: Iterable[bool]) -> list[int | None]:
        return [int(x) if x == y else None for x, y in zip(lo, hi, strict=True)]

    outcomes = {
        "individual": agreed((v > 0 for v in low), (v > 0 for v in high)),
        "holm": agreed(holm(low), holm(high)),
        "sign": signs,
    }
    return Bounds(residual, counts, caps, outcomes)
