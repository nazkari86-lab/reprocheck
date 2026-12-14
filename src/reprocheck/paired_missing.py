"""Sensitivity of the same paired decision to unobserved binary outcomes."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from .paired import MAX_ITEMS, exact_p, significance_level


@dataclass(frozen=True)
class PartialPairs:
    n: int
    a_only: int
    b_only: int
    possible_a: int
    possible_b: int
    either: int

    @classmethod
    def from_rows(cls, rows: Iterable[tuple[int | None, int | None]]) -> PartialPairs:
        n = a_only = b_only = possible_a = possible_b = either = 0
        for a, b in rows:
            if any(v is not None and (type(v) is not int or v not in (0, 1)) for v in (a, b)):
                raise ValueError("use binary scores or missing values")
            n += 1
            if a is None and b is None:
                either += 1
            elif a is None or b is None:
                if a == 1 or b == 0:
                    possible_a += 1
                else:
                    possible_b += 1
            elif a != b:
                a_only += int(a == 1)
                b_only += int(b == 1)
        if not 1 <= n <= MAX_ITEMS:
            raise ValueError(f"require between 1 and {MAX_ITEMS} paired items")
        return cls(n, a_only, b_only, possible_a, possible_b, either)

    def limits(self) -> tuple[tuple[int, int], tuple[int, int]]:
        # A row with one missing value can create one direction of discordance
        # or a tie. A wholly missing row can create either direction or a tie.
        left = self.a_only + self.possible_a + self.either, self.b_only
        right = self.a_only, self.b_only + self.possible_b + self.either
        strongest = min((left, right), key=lambda pair: exact_p(*pair))
        if left[0] < left[1]:
            weakest = left
        elif right[1] < right[0]:
            weakest = right
        else:
            tied = max(self.a_only, self.b_only)
            weakest = tied, tied
        return strongest, weakest

    def analyze(self, alpha: str) -> dict:
        level = significance_level(alpha)
        strongest, weakest = self.limits()
        lower, upper = exact_p(*strongest), exact_p(*weakest)
        decision = "undetermined"
        if upper <= level:
            decision = "reject"
        elif lower > level:
            decision = "retain"
        return {
            "items": self.n,
            "missing_pairs": self.possible_a + self.possible_b + self.either,
            "both_missing": self.either,
            "alpha": alpha,
            "decision": decision,
            "correct_count_difference": [
                self.a_only - self.b_only - self.possible_b - self.either,
                self.a_only - self.b_only + self.possible_a + self.either,
            ],
            "min_p_discordant_counts": strongest,
            "max_p_discordant_counts": weakest,
            "p_min": float(lower),
            "p_max": float(upper),
        }
