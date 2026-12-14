"""One truthful winner with simultaneous row and disjoint-block privacy constraints."""

from __future__ import annotations

import hashlib
import re
import secrets
from collections import Counter
from fractions import Fraction
from functools import lru_cache
from itertools import accumulate
from pathlib import Path
from typing import Any, Iterator

from .public_review import encode, read_object, require

DELTA = Fraction(1, 1_000_000)
ROW = Fraction(5, 4)
BLOCK = Fraction(2)
ONE = Fraction(1)
ZERO = Fraction(0)
SCHEMA = "reprocheck.winner.v1"


def transfer(p: Fraction, rate: Fraction, delta: Fraction = DELTA) -> Fraction:
    return min(ONE, rate * p + delta, ONE - (ONE - p - delta) / rate)


def _limit(rate: Fraction) -> int:
    p, count = ZERO, 0
    while p < ONE:
        p = transfer(p, rate)
        count += 1
    return count


ROWS = _limit(ROW)
BLOCKS = _limit(BLOCK)
# The same lattice covers all panels, ties and key-dependent path lengths.
DENOMINATOR = 1_000_000 * 20**ROWS * 2**BLOCKS


@lru_cache(maxsize=(ROWS + 1) * (BLOCKS + 1))
def _bound(i: int, j: int) -> tuple[Fraction, str]:
    if i == j == 0:
        return ZERO, ""
    options: list[tuple[Fraction, str]] = []
    for a, b, rate, letter in ((i - 1, j, ROW, "R"), (i, j - 1, BLOCK, "B")):
        if a >= 0 and b >= 0:
            p, tail = _bound(a, b)
            options.append((transfer(p, rate), letter + tail))
    return min(options)


def bound(i: int, j: int) -> Fraction:
    if i >= ROWS or j >= BLOCKS:
        return ONE
    return _bound(i, j)[0]


def frontier(margin: int, drops: list[int], b: int) -> Iterator[tuple[int, int]]:
    """Pareto candidates (paid row edits, paid block edits) to lose eligibility."""
    remaining = margin - sum(drops[:b])
    yield max(0, (remaining + 1) // 2), 0
    for j, drop in enumerate(drops[b:], 1):
        if remaining <= 0:
            break
        remaining -= drop
        yield max(0, (remaining + 1) // 2), j


def optimum(
    hits: list[int], w: int, losses: dict[int, dict[int, int]], b: int
) -> tuple[Fraction, int, int, int, int]:
    """Probability, limiting rival, row and block path counts, edit radius to tie."""
    best: tuple[Fraction, int, int, int] = (ONE, w, 0, 0)
    radius = max(len(d) for d in losses.values()) + 1
    for v, groups in losses.items():
        margin = hits[w] - hits[v]
        drops = sorted(groups.values(), reverse=True)
        radius = min(radius, next(k for k, c in enumerate(accumulate(drops), 1) if c >= margin))
        for i, j in frontier(margin, drops, b):
            if j >= BLOCKS:
                break
            best = min(best, (bound(i, j), v, i, j))
    return best[0], best[1], best[2], best[3], radius


def _assess(
    names: list[str], rows: list[list[int]], groups: list[int], key: list[int], b: int, detail: bool
) -> tuple[str | None, Fraction, dict[str, Any]]:
    hits = [sum(row[k] == y for row, y in zip(rows, key, strict=True)) for k in range(len(names))]
    w = hits.index(max(hits))
    info: dict[str, Any] = {"hits": hits, "blocks_to_lose": 0, "limit": None}
    if hits.count(hits[w]) != 1:
        return None, ZERO, info
    losses: dict[int, dict[int, int]] = {}
    for v in range(len(names)):
        if v == w:
            continue
        costs: Counter[int] = Counter()
        for row, g, y in zip(rows, groups, key, strict=True):
            if row[w] != row[v]:
                costs[g] += 1 + int(row[w] == y) - int(row[v] == y)
        losses[v] = dict(costs)
    p, v, i, j, radius = optimum(hits, w, losses, b)
    info["blocks_to_lose"] = radius
    if detail and p < ONE:
        ranked = sorted(losses[v], key=lambda g: (-losses[v][g], g))
        changes = ranked[: b + j]
        used = set(changes)
        edits = [
            k
            for k, (row, g, y) in enumerate(zip(rows, groups, key, strict=True))
            if g not in used and row[w] != row[v] and row[w] == y
        ][:i]
        info["limit"] = dict(
            rival=names[v],
            paid_blocks=changes[:j],
            free_blocks=changes[j:],
            paid_rows=edits,
            order_to_boundary=_bound(i, j)[1],
        )
    return names[w], p, info


def _read(path: Path, fields: set[str], limit: int = 16_000_000) -> dict[str, Any]:
    with path.open("rb") as file:
        raw = file.read(limit + 1)
    require(len(raw) <= limit, "oversized input")
    try:
        return read_object(raw, fields)
    except RecursionError as exc:
        raise ValueError("input too deeply nested") from exc


def _vector(x: Any, n: int, limit: int = 256) -> bool:
    return type(x) is list and len(x) == n and all(type(k) is int and 0 <= k < limit for k in x)


def inspect_winner(
    panel: Path,
    corrections: int = 1,
    expected: str | None = None,
    release: Path | None = None,
    audit: Path | None = None,
    check: Path | None = None,
) -> dict[str, Any]:
    require(sum(x is not None for x in (release, audit, check)) <= 1, "select one mode")
    public = _read(panel, {"models", "groups", "rows"})
    names, groups, rows = (public[k] for k in ("models", "groups", "rows"))
    require(
        type(names) is list
        and 2 <= len(names) <= 32
        and all(
            type(x) is str and re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", x) for x in names
        )
        and len(set(names)) == len(names),
        "invalid model names",
    )
    require(
        type(rows) is list
        and 0 < len(rows) <= 20_000
        and all(_vector(x, len(names)) for x in rows),
        "invalid predictions",
    )
    require(_vector(groups, len(rows), 2**31), "invalid group IDs")
    require(
        type(corrections) is int and 0 <= corrections <= len(set(groups)),
        "invalid correction budget",
    )
    digest = hashlib.sha256(encode(public)).hexdigest()
    require(expected is None or expected == digest, "panel hash mismatch")
    plan = dict(
        schema=SCHEMA,
        panel_sha256=digest,
        corrections=corrections,
        row_factor=str(ROW),
        block_factor=str(BLOCK),
        delta=str(DELTA),
    )
    if check is not None:
        receipt = _read(check, {*plan, "winner"}, 4096)
        value = receipt.pop("winner")
        require(encode(receipt) == encode(plan), "receipt policy mismatch")
        if value is not None:
            require(value in names, "unknown model")
            # This column maximizes all surviving margins against every rival.
            key = [row[names.index(value)] for row in public["rows"]]
            _, mass, _ = _assess(names, rows, groups, key, corrections, False)
            require(mass > ZERO, "unreachable winner")
        return dict(**plan, winner=value, reachable=True, draw_authenticated=False)
    path = release if release is not None else audit
    if path is None:
        return dict(**plan, models=names, rows=len(rows), blocks=len(set(groups)))
    key = _read(path, {"labels"}, 1_000_000)["labels"]
    require(_vector(key, len(rows)), "invalid labels")
    name, p, info = _assess(names, rows, groups, key, corrections, audit is not None)
    if audit is not None:
        return dict(**plan, private=True, leader=name, probability=str(p), **info)
    draw = secrets.randbelow(DENOMINATOR)
    return dict(**plan, winner=name if draw * p.denominator < DENOMINATOR * p.numerator else None)
