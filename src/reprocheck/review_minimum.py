"""Smallest sufficient exclusion proof, triage and deterministic next-row selection."""

from __future__ import annotations

import csv
import io
from functools import lru_cache
from pathlib import Path
from typing import Callable, NamedTuple

from .review_draw import _digest, _matrix
from .review_risk import strength


class Proof(NamedTuple):
    reject: bool
    keep_a: int
    keep_b: int
    drop_a: int
    drop_b: int

    @property
    def size(self) -> int:
        return sum(self[1:])


def _first(limit: int, qualifies: Callable[[int], bool]) -> int:
    """First true value of a monotone predicate known to hold at limit."""
    low = 0
    while low < limit:
        mid = (low + limit) // 2
        if qualifies(mid):
            limit = mid
        else:
            low = mid + 1
    return low


def wins(a: int, b: int) -> bool:
    return a > b and bool(strength(a, b, 1))


def _block(a: int, b: int, available: int) -> tuple[int, int]:
    """Prove no A rejection. Use retained B wins before dropping A wins."""
    if not wins(a, b):
        return 0, _first(b, lambda k: not wins(a, k))
    return _first(available, lambda k: not wins(a - k, b)), b


def minimum(a: int, b: int, keep_a: int, keep_b: int, drop_a: int, drop_b: int) -> Proof | None:
    """Minimize over revealed labels only. Every unrevealed row remains free."""
    if min(keep_a, keep_b, drop_a, drop_b) < 0 or keep_a + drop_a > a or keep_b + drop_b > b:
        raise ValueError("inconsistent discordant counts")
    upper_a, upper_b = a - drop_a, b - drop_b
    if wins(keep_a, upper_b):
        return Proof(True, _first(keep_a, lambda x: wins(x, upper_b)), 0, 0, drop_b)
    if wins(keep_b, upper_a):
        return Proof(True, 0, _first(keep_b, lambda x: wins(x, upper_a)), drop_a, 0)
    if wins(upper_a, keep_b) or wins(upper_b, keep_a):
        return None
    da, kb = _block(a, keep_b, drop_a)
    db, ka = _block(b, keep_a, drop_b)
    return Proof(False, ka, kb, da, db)


@lru_cache(maxsize=32768)
def distance(a: int, b: int) -> int | None:
    """Fewest arbitrary exclusions changing a decision on the original rows."""
    if a < b:
        a, b = b, a
    if wins(a, b):
        return _first(a - b, lambda k: not wins(a - k, b))
    if not wins(a, 0):
        return None
    return _first(b, lambda k: wins(a, b - k))


def next_side(upper_a: int, upper_b: int, keep_a: int, keep_b: int) -> int | None:
    """Return 0 or 1 for the next side. None means every completion agrees."""
    if wins(keep_a, upper_b) or wins(keep_b, upper_a):
        return None
    if wins(upper_a, upper_b):
        return 0
    if wins(upper_b, upper_a):
        return 1
    possible_a, possible_b = wins(upper_a, keep_b), wins(upper_b, keep_a)
    if possible_a and (upper_a >= upper_b or not possible_b):
        return 1
    return 0 if possible_b else None


def _labels(ids: list[str], raw: bytes) -> dict[str, str]:
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if next(rows, []) != ["item_id", "exclude"]:
        raise ValueError("expected item_id,exclude")
    values: dict[str, str] = {}
    valid = set(ids)
    for row in rows:
        if len(row) != 2 or row[0] not in valid or row[0] in values or row[1] not in ("", "0", "1"):
            raise ValueError("invalid or repeated ID or exclusion value")
        values[row[0]] = row[1]
    return values


def triage(scores: Path) -> dict[str, object]:
    """Rank unadjusted comparisons by the closest attainable decision change."""
    raw = scores.read_bytes()
    ids, names, table = _matrix(raw)
    result = []
    for (i, j), (left, right) in zip(table.pairs, table.sides, strict=True):
        a, b = left.bit_count(), right.bit_count()
        radius = distance(a, b)
        result.append(
            (
                radius if radius is not None else len(ids) + 1,
                {
                    "systems": [names[i], names[j]],
                    "discordances": [a, b],
                    "original_reject": bool(strength(a, b, 1)),
                    "minimum_exclusions_to_change_original": radius,
                },
            )
        )
    result.sort(key=lambda row: row[0])
    return {
        "scores_sha256": _digest(raw),
        "scope": "Individual exact two-sided McNemar at .05. A small distance means fragility, "
        "not an observed error. A null distance means no exclusion can change the test.",
        "pairs": [row for _, row in result],
    }


def review_minimum(scores: Path, pair: list[str], labels: Path | None) -> dict[str, object]:
    raw = scores.read_bytes()
    ids, names, table = _matrix(raw)
    if len(set(pair)) != 2 or not set(pair).issubset(names):
        raise ValueError("choose two distinct systems from the score table")
    i, j = (names.index(v) for v in pair)
    left, right = table.sides[table.pairs.index((min(i, j), max(i, j)))]
    if i > j:
        left, right = right, left
    reviews = labels.read_bytes() if labels else b"item_id,exclude\n"
    answers = _labels(ids, reviews)
    kept: tuple[list[str], list[str]] = ([], [])
    drops: tuple[list[str], list[str]] = ([], [])
    queue: tuple[list[tuple[int, int]], list[tuple[int, int]]] = ([], [])
    rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    next(rows)
    for index, row in enumerate(rows):
        bit = 1 << index
        if not (left | right) & bit:
            continue
        side = int(bool(right & bit))
        item = row[0]
        if not answers.get(item):
            queue[side].append((-row[1:].count("1"), index))
        elif answers[item] == "1":
            drops[side].append(item)
        else:
            kept[side].append(item)

    a, b = left.bit_count(), right.bit_count()
    ka, kb, da, db = map(len, (*kept, *drops))
    proof = minimum(a, b, ka, kb, da, db)
    side = next_side(a - da, b - db, ka, kb)
    return {
        "systems": pair,
        "scores_sha256": _digest(raw),
        "labels_sha256": _digest(reviews) if labels else None,
        "scope": "One exact two-sided McNemar decision at .05 under all remaining exclusions. "
        "Assumes trusted scores and reviewed flags. No Holm, sign or model quality guarantee.",
        "discordances": [a, b],
        "reviewed_discordances": ka + kb + da + db,
        "original_reject": bool(strength(a, b, 1)),
        "minimum_exclusions_to_change_original": distance(a, b),
        "decision": "unresolved" if proof is None else ("reject" if proof.reject else "retain"),
        "next_item_id": ids[min(queue[side])[1]] if side is not None else None,
        "minimum_proof_from_reviewed": None
        if proof is None
        else {
            "size": proof.size,
            "keep": kept[0][: proof.keep_a] + kept[1][: proof.keep_b],
            "exclude": drops[0][: proof.drop_a] + drops[1][: proof.drop_b],
        },
    }
