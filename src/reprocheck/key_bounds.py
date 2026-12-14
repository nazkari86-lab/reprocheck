"""Sharp paired-test limits when a question has a set of possible answer keys."""

from __future__ import annotations

import csv
from collections.abc import Iterable
from pathlib import Path

from .paired import MAX_ITEMS, exact_p, significance_level

LETTERS = frozenset("ABCD")
PREDICTIONS = LETTERS | {"-"}
FIELDS = ["item_id", "pred_a", "pred_b", "key", "allowed_keys"]


def shared_limits(
    fixed_a: int, fixed_b: int, changes: Iterable[tuple[int, int]], alpha: str
) -> dict:
    """Each pair gives the min and max attainable signed contribution of one item.

    A jump from -1 to +1 need not allow a zero. Different items vary independently.
    Shared corrections across models are mandatory within an item.
    """
    level = significance_level(alpha)
    if any(type(x) is not int or x < 0 for x in (fixed_a, fixed_b)):
        raise ValueError("invalid fixed counts")
    a, b = fixed_a, fixed_b
    moves = []
    for lo, hi in changes:
        if not -1 <= lo <= hi <= 1 or type(lo) is not int or type(hi) is not int:
            raise ValueError("invalid item limits")
        a += int(lo == 1)
        b += int(lo == -1)
        moves.append((lo, hi))
    if fixed_a + fixed_b + len(moves) > MAX_ITEMS:
        raise ValueError("too many items")
    left = (a, b)
    # Increasing a single signed contribution cannot reduce the upper-tail
    # evidence for A. When crossing zero, a unit gap already gives two-sided p=1.
    closest = left
    for lo, hi in moves:
        a += int(hi == 1) - int(lo == 1)
        b += int(hi == -1) - int(lo == -1)
        if abs(a - b) < abs(closest[0] - closest[1]):
            closest = a, b
    right = a, b
    strongest = min((left, right), key=lambda counts: exact_p(*counts))
    p_min, p_max = exact_p(*strongest), exact_p(*closest)
    return {
        "decision": "reject" if p_max <= level else "retain" if p_min > level else "undetermined",
        "correct_count_difference": [left[0] - left[1], right[0] - right[1]],
        "min_p_discordant_counts": strongest,
        "max_p_discordant_counts": closest,
        "p_min": float(p_min),
        "p_max": float(p_max),
    }


def key_audit(path: Path, alpha: str) -> dict:
    ids: set[str] = set()
    effects = []
    a = b = ambiguous = replaced = 0
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, strict=True)
        if next(reader, []) != FIELDS:
            raise ValueError("required CSV header " + ",".join(FIELDS))
        for row in reader:
            if len(row) != len(FIELDS):
                raise ValueError(f"invalid row at line {reader.line_num}")
            item, x, y, original, allowed = row
            if not item.strip() or item in ids or item != item.strip():
                raise ValueError("item IDs must be unique and nonempty without outer whitespace")
            ids.add(item)
            if len(ids) > MAX_ITEMS:
                raise ValueError("too many questions")
            if x not in PREDICTIONS or y not in PREDICTIONS or original not in LETTERS:
                raise ValueError("expected A-D, with - reserved for invalid predictions")
            if not allowed or not set(allowed) <= LETTERS or len(set(allowed)) != len(allowed):
                raise ValueError("allowed_keys must contain distinct letters from ABCD")
            ambiguous += len(allowed) > 1
            replaced += original not in allowed
            a += x == original and y != original
            b += y == original and x != original
            values = [int(x == key) - int(y == key) for key in allowed]
            effects.append((min(values), max(values)))
    if not ids:
        raise ValueError("empty key audit")
    p = exact_p(a, b)
    observed = "reject" if p <= significance_level(alpha) else "retain"
    limits = shared_limits(0, 0, effects, alpha)
    return {
        "items": len(ids),
        "ambiguous_keys": ambiguous,
        "excluded_original_keys": replaced,
        "alpha": alpha,
        "observed": {"discordant": [a, b], "p": float(p), "decision": observed},
        "bounds": limits,
        "forced_change": limits["decision"] not in (observed, "undetermined"),
    }
