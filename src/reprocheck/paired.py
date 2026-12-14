"""Sharp paired-test bounds and minimum row witnesses for trusted exact totals."""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from math import comb
from typing import Literal

Decision = Literal["reject", "retain", "undetermined"]
Cells = tuple[int, int, int, int]  # 00, 01, 10, 11 (one means correct)
EMPTY: Cells = (0, 0, 0, 0)
MAX_ITEMS = 20_000


def significance_level(text: str) -> Fraction:
    if not isinstance(text, str) or not re.fullmatch(r"0\.[0-9]{1,9}", text) or not Fraction(text):
        raise ValueError("alpha must be a decimal strictly between 0 and 1 (up to 9 places)")
    return Fraction(text)


@lru_cache(maxsize=16_384)
def _probability(smaller: int, gap: int) -> Fraction:
    # The exact conditional test doubles the smaller binomial tail. With
    # similar discordant counts, subtracting the central mass is much faster.
    if gap <= 1:
        return Fraction(1)
    m = 2 * smaller + gap
    total = 1 << m
    if gap - 1 <= smaller:
        term = comb(m, smaller + 1)
        middle = term
        for i in range(smaller + 1, smaller + gap - 1):
            term = term * (m - i) // (i + 1)
            middle += term
        return Fraction(total - middle, total)
    term = tail = 1
    for i in range(smaller):
        term = term * (m - i) // (i + 1)
        tail += term
    return Fraction(2 * tail, total)


def exact_p(first_only: int, second_only: int) -> Fraction:
    return _probability(min(first_only, second_only), abs(first_only - second_only))


@dataclass(frozen=True)
class Margins:
    n: int
    a: int
    b: int

    def __post_init__(self) -> None:
        if not all(type(v) is int for v in (self.n, self.a, self.b)) or not (
            1 <= self.n <= MAX_ITEMS and 0 <= self.a <= self.n and 0 <= self.b <= self.n
        ):
            raise ValueError(f"require integer counts 0 <= a,b <= n and 1 <= n <= {MAX_ITEMS}")

    def bounds(self, seen: Cells = EMPTY) -> tuple[int, int]:
        """Extrema of the count correct on both models, given visible rows."""
        if len(seen) != 4 or any(type(x) is not int or x < 0 for x in seen):
            raise ValueError("invalid revealed cell counts")
        neither, b_only, a_only, both = seen
        low = max(both, self.a + self.b - self.n + neither)
        high = min(self.a - a_only, self.b - b_only)
        if low > high:
            raise ValueError("revealed outcomes contradict the supplied totals")
        return low, high

    def table(self, overlap: int) -> Cells:
        return self.n - self.a - self.b + overlap, self.b - overlap, self.a - overlap, overlap

    def p(self, overlap: int) -> Fraction:
        return exact_p(self.a - overlap, self.b - overlap)

    def threshold(self, alpha: Fraction) -> int:
        """First overlap that rejects. One past the maximum if none rejects."""
        if not 0 < alpha < 1:
            raise ValueError("invalid significance level")
        lo, hi = self.bounds()
        if self.p(lo) <= alpha:
            return lo
        if self.p(hi) > alpha:
            return hi + 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if self.p(mid) <= alpha:
                hi = mid
            else:
                lo = mid
        return hi

    def decide(self, threshold: int, seen: Cells = EMPTY) -> Decision:
        low, high = self.bounds(seen)
        if low >= threshold:
            return "reject"
        if high < threshold:
            return "retain"
        return "undetermined"

    def requirements(self, threshold: int, reject: bool) -> tuple[tuple[int, int], ...]:
        """Each (cell, count) is individually sufficient. Either one must hold."""
        if reject:
            return ((0, self.n - self.a - self.b + threshold), (3, threshold))
        return ((1, self.b - threshold + 1), (2, self.a - threshold + 1))

    def minimum(self, threshold: int, reject: bool) -> tuple[int, int]:
        return min(self.requirements(threshold, reject), key=lambda item: item[1])
