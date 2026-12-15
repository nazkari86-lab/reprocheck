"""Exhaustive independent disclosure oracles on small boards. Standard library only."""

from fractions import Fraction as F
from itertools import combinations, combinations_with_replacement, product
from random import Random

from oracle import direct, minimum, Profile


def board_opt(panel, actual, order):
    seq = [(m, i) for m, s in actual.items() for i, c in enumerate(s) if c != "?"]
    for k in range(len(seq) + 1):
        for subset in combinations(seq, k):
            mask = {m: ["?"] * len(s) for m, s in actual.items()}
            for m, i in subset:
                mask[m][i] = actual[m][i]
            if direct(panel, {m: "".join(s) for m, s in mask.items()}) == order:
                return k
    raise AssertionError


def profiles():
    count = 0
    for w, n in product([1, 3], range(1, 7)):
        first = "412032"[:n]
        for seq in combinations_with_replacement("01234?", n):
            second = "".join(seq)
            row = Profile(first, second, w)
            all_bounds = []
            for mask in product(*[("?",) if c == "?" else (c, "?") for c in seq]):
                other = Profile(first, "".join(mask), w)
                all_bounds.append((row.n - other.n, other.low, other.high))
            assert row.outside() == [
                min(b for i, a, b in all_bounds if i == h) for h in range(row.n + 1)
            ]
            for cap in [F(2), F(1), F(5, 7), F(1, 2), F(1, 5), row.high]:
                want = {}
                for h, a, b in all_bounds:
                    if b < cap:
                        want[h] = max(want.get(h, -1), a)
                got = {}
                for h, lower, choice in row.options(cap, F(-1)):
                    cand = Profile(first, row.hide(choice), w)
                    assert cand.low == lower and cand.high < cap and sum(choice) == h
                    got[h] = lower
                assert got == want, (w, seq, got, want)
                count += 1
    print("PASS weighted rectangles", count)


def boards():
    rng = Random(19253)
    total = 0
    for w, n, size in product([1, 3], [1, 2, 3], [2, 3]):
        names = "ABC"[:size]
        for j in range(35):

            def generate():
                return {m: "".join(rng.choices("01234", k=n)) for m in names}

            panel = dict(top=1 + j % size, first=generate(), weight=w)
            second = generate()
            tiers = direct(panel, second)
            for _ in range(2):
                k, mask = minimum(panel, second, tiers)
                assert all(
                    c in (s, "?") for m in names for c, s in zip(mask[m], second[m], strict=True)
                )
                assert (
                    k
                    == board_opt(panel, second, tiers)
                    == sum(len(s) - s.count("?") for s in mask.values())
                )
                assert direct(panel, mask) == tiers
                second = mask
                total += 1
    print("PASS exhaustive publication sizes", total)


if __name__ == "__main__":
    profiles()
    boards()
