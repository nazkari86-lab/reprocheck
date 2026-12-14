from itertools import product

import pytest

from reprocheck.paired import exact_p
from reprocheck.rescore import Reassessment


def test_rescoring_against_every_completion_and_competing_subset():
    # Equal predictions never matter. Each remaining row can be a win on
    # either side or neutral. Literal multiset comparisons avoid frontiers.
    engine = Reassessment(16)
    truth = {
        (x, y): 20 * exact_p(x, y) <= 1 for x, y in product(range(17), repeat=2) if x + y <= 16
    }
    for n in range(17):
        totals = [(x, y, n - x - y) for x, y in truth if x + y <= n]
        lower = {}
        for remaining in range(n, -1, -1):
            # Iterate by visible size, so every smaller proof is already known.
            for a, b, z in totals:
                if z < remaining:
                    continue
                observed = (a, b, z - remaining)
                sufficient = {
                    truth[i, j] for i, j, k in totals if i >= a and j >= b and k >= z - remaining
                }
                result = engine.minimum(*observed, n)
                if len(sufficient) > 1:
                    assert result is None
                    continue
                assert result is not None and result.reject == truth[a, b]
                lower[observed] = sum(observed)
                assert result[1:] in lower
                assert all(u <= v for u, v in zip(result[1:], observed, strict=True))
                assert result.size == min(
                    c for (i, j, k), c in lower.items() if i <= a and j <= b and k <= z - remaining
                )
        for a, b, z in totals:
            # Minimal Hamming changes between histograms are half the L1 distance.
            cost = min(
                (
                    (abs(a - i) + abs(b - j) + abs(z - k)) // 2
                    for i, j, k in totals
                    if truth[i, j] != truth[a, b]
                ),
                default=None,
            )
            assert engine.radius(a, b, n) == cost


def test_extreme_counts_and_limits():
    small = Reassessment(1)
    assert small.radius(0, 0, 1) is None
    big = Reassessment(50000)
    assert all(b - a in (0, 1) for a, b in zip(big.critical, big.critical[2:]))
    assert big.radius(0, 0, 50000) == 6
    proof = big.minimum(0, 0, 50000, 50000)
    assert proof is not None and proof.size == 49995
    with pytest.raises(ValueError):
        Reassessment(50001)
    with pytest.raises(ValueError):
        big.radius(1, 1, 1)
    with pytest.raises(ValueError):
        big.minimum(1, 1, 2, 3)
