"""Exact guarantees for multi-label reassessment of categorical predictions."""

from __future__ import annotations

from bisect import bisect_left
from typing import NamedTuple

from .public_review import critical_counts, require


class Certificate(NamedTuple):
    reject: bool
    left: int
    right: int
    neutral: int

    @property
    def size(self) -> int:
        return self.left + self.right + self.neutral


class Reassessment:
    """Hidden label sets are unconstrained. Equal predictions always score equally."""

    def __init__(self, limit: int):
        require(type(limit) is int and 0 <= limit <= 50000, "expected up to 50000 rows")
        self.critical = critical_counts(limit)

    def radius(self, left: int, right: int, different: int) -> int | None:
        """Fewest independently revised rows needed to flip a complete decision."""
        n = left + right
        require(min(left, right) >= 0 and n <= different < len(self.critical), "invalid counts")
        minor = min(left, right)
        k = self.critical[n]
        if minor <= k:
            return k + 1 - minor
        if k >= 0:
            return minor - k
        return 6 - max(left, right) if different >= 6 else None

    def minimum(self, left: int, right: int, neutral: int, different: int) -> Certificate | None:
        """Minimum sufficient subset of available rows where predictions differ.

        A neutral row means that both systems score identically after reassessment.
        Unreviewed rows can each become a win for either system or a tie.
        """
        require(
            min(left, right, neutral) >= 0
            and left + right + neutral <= different < len(self.critical),
            "invalid counts",
        )
        k = self.critical
        # With z disclosed neutrals, a worst-case endpoint has L=D-z discordances.
        start = different - neutral
        major = max(left, right)
        if start - major <= k[start]:
            # The opposing endpoint puts every unreviewed row on the losing side.
            # Maximize L subject to L-k[L] <= major, minimizing D-k[L].
            lo, hi = start, different
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if mid - k[mid] <= major:
                    lo = mid
                else:
                    hi = mid - 1
            wins = lo - k[lo]
            return Certificate(
                True, wins if left > right else 0, wins if right > left else 0, different - lo
            )
        # To prevent either rejection, expose k[L]+1 on each side. Since
        # k[L+2] <= k[L]+1, cost cannot increase as L grows by two.
        largest = bisect_left(k, min(left, right), 0, different + 1) - 1
        if largest < start:
            return None

        def proof(n: int) -> Certificate:
            return Certificate(False, k[n] + 1, k[n] + 1, different - n)

        best = proof(largest)
        if largest > start:
            other = proof(largest - 1)
            if other.size < best.size:
                best = other
        return best
