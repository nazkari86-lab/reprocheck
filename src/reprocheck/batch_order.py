"""Shared batch certificates for a ranked prefix under count-constrained exclusions."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from itertools import groupby

from .public_review import indices, require

Claim = tuple[int, int, int]


@dataclass(frozen=True)
class Panel:
    columns: list[int]
    batches: list[int]
    counts: list[int]

    @property
    def prices(self) -> list[int]:
        return [b.bit_count() for b in self.batches]

    def ranking(self, removed: int, k: int) -> list[list[int]]:
        scores = [(x & ~removed).bit_count() for x in self.columns]
        return rank(scores, k)


def rank(scores: list[int], k: int) -> list[list[int]]:
    require(type(k) is int and 1 <= k <= len(scores), "invalid cutoff")
    groups = []
    seen = 0
    for _, models in groupby(
        sorted(range(len(scores)), key=lambda m: -scores[m]), scores.__getitem__
    ):
        groups.append(list(models))
        seen += len(groups[-1])
        if seen >= k:
            break
    return groups


def assertions(groups: list[list[int]], m: int, k: int) -> list[Claim]:
    require(
        type(k) is int and 1 <= k <= m and isinstance(groups, list) and bool(groups),
        "invalid cutoff",
    )
    claims = []
    seen: set[int] = set()
    for r, group in enumerate(groups):
        require(isinstance(group, list) and bool(group) and len(seen) < k, "invalid tie group")
        require(
            all(type(j) is int and 0 <= j < m for j in group)
            and sorted(set(group)) == group
            and not seen.intersection(group),
            "invalid model list",
        )
        root = group[0]
        if r:
            claims.append((groups[r - 1][0], root, 1))
        for j in group[1:]:
            claims.extend([(root, j, 0), (j, root, 0)])
        seen.update(group)
    require(len(seen) >= k, "short prefix")
    claims.extend((groups[-1][0], j, 1) for j in range(m) if j not in seen)
    return claims


@dataclass
class Cover:
    # Opening batch b adds gain[r][b] to the guaranteed margin of row r.
    panel: Panel
    claims: list[Claim]
    lower: list[int]
    demand: list[int]
    gain: list[list[int]]
    widths: list[list[int]]
    opened: set[int]

    def guaranteed(self, chosen: set[int]) -> list[int]:
        return [start + sum(row[b] for b in chosen) for start, row in zip(self.lower, self.gain)]

    def valid(self, chosen: set[int]) -> bool:
        return all(x >= c[2] for x, c in zip(self.guaranteed(chosen), self.claims))

    def cost(self, chosen: set[int]) -> int:
        return sum(self.panel.batches[b].bit_count() for b in chosen)


def extremes(pos: int, neg: int, n: int, k: int) -> tuple[int, int]:
    # Extreme *removed* scores when selecting k entries from +1,0,-1.
    return (max(0, k + pos - n) - min(neg, k), min(k, pos) - max(0, k + neg - n))


def build(panel: Panel, claims: list[Claim], removed: int, opened: set[int]) -> Cover:
    low, deficits, changes, widths = [], [], [], []
    sizes = panel.prices
    for i, j, target in claims:
        left = panel.columns[i] & ~panel.columns[j]
        right = panel.columns[j] & ~panel.columns[i]
        floor = left.bit_count() - right.bit_count()
        row, span = [], []
        for b, (bits, k, n) in enumerate(zip(panel.batches, panel.counts, sizes, strict=True)):
            a, c = left & bits, right & bits
            lo, hi = extremes(a.bit_count(), c.bit_count(), n, k)
            floor -= hi
            span.append(hi - lo)
            row.append(
                hi - (a & removed).bit_count() + (c & removed).bit_count() if b in opened else 0
            )
        low.append(floor)
        deficits.append(max(0, target - floor))
        changes.append(row)
        widths.append(span)
    return Cover(panel, claims, low, deficits, changes, widths, opened)


def cheapest(gain: list[int], cost: list[int], need: int) -> tuple[int, set[int]]:
    """Exact 0/1 minimum cost for one scalar cover. Strict updates break ties."""
    if need <= 0:
        return 0, set()
    active = [i for i, g in enumerate(gain) if g > 0]
    cap = sum(cost[i] for i in active)
    best = [-1] * (cap + 1)
    masks = [0] * (cap + 1)
    best[0] = 0
    limit = 0
    for b in active:
        price, weight = cost[b], gain[b]
        flag = 1 << b
        for old in range(limit, -1, -1):
            if best[old] >= 0 and best[old] + weight > best[old + price]:
                best[old + price] = best[old] + weight
                masks[old + price] = masks[old] | flag
        limit += price
    for i, x in enumerate(best):
        if x >= need:
            return i, set(indices(masks[i]))
    raise ValueError("unattainable scalar demand")


def greedy(cover: Cover) -> set[int]:
    residual = cover.demand.copy()
    remaining = set(cover.opened)
    selected = set()
    cost = cover.panel.prices
    while any(residual):

        def benefit(b: int) -> int:
            return sum(min(d, r[b]) for d, r in zip(residual, cover.gain))

        i = max(remaining, key=lambda b: (Fraction(benefit(b), cost[b]), -b))
        require(benefit(i) > 0, "cannot certify with available flags")
        residual = [max(0, d - r[i]) for d, r in zip(residual, cover.gain)]
        selected.add(i)
        remaining.remove(i)
    return selected


def reduce_set(cover: Cover, selected: set[int]) -> set[int]:
    keep = selected.copy()
    for b in sorted(selected, key=lambda b: (-cover.panel.batches[b].bit_count(), b)):
        if cover.valid(keep - {b}):
            keep.remove(b)
    return keep


def public_caps(cover: Cover, weights: list[int]) -> tuple[int, list[int], list[int]]:
    """Maximum weighted gain from ONE compatible set of k flags in a hidden batch."""
    m = len(cover.claims)
    require(
        isinstance(weights, list)
        and len(weights) == m
        and all(type(w) is int and 0 <= w <= 10**12 for w in weights)
        and any(weights),
        "invalid prices",
    )
    p = cover.panel
    rows = [t for t, w in enumerate(weights) if w]
    target = sum(weights[t] * cover.demand[t] for t in rows)
    coeff = [0] * len(p.columns)
    for t in rows:
        a, b, _ = cover.claims[t]
        coeff[a] += weights[t]
        coeff[b] -= weights[t]
    features = [(p.columns[i], w) for i, w in enumerate(coeff) if w]
    sides = [
        (p.columns[i] & ~p.columns[j], p.columns[j] & ~p.columns[i]) for i, j, _ in cover.claims
    ]
    joint, loose = [], []
    for b, (bits, k) in enumerate(zip(p.batches, p.counts)):
        if b in cover.opened:
            value = sum(weights[t] * cover.gain[t][b] for t in rows)
            joint.append(value)
            loose.append(value)
            continue
        broad = sum(weights[t] * cover.widths[t][b] for t in rows)
        loose.append(broad)
        if len(rows) == 1 or not broad:
            joint.append(broad)
            continue
        base = sum(
            weights[t]
            * extremes(
                (bits & sides[t][0]).bit_count(),
                (bits & sides[t][1]).bit_count(),
                bits.bit_count(),
                k,
            )[1]
            for t in rows
        )
        delta = sorted(sum(w for col, w in features if (col >> i) & 1) for i in indices(bits))
        joint.append(base - sum(delta[:k]))
    return target, joint, loose
