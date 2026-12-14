"""Audit numeric class origins without using accuracy to choose a mapping."""

from __future__ import annotations

import csv
import io
from array import array
from hashlib import sha256
from pathlib import Path
from typing import Any, Sequence

from .public_review import require, thresholds
from .review_risk import mask


def compare_flags(old: int, new: int, others: list[int], pos: int, n: int) -> dict[str, Any]:
    """Keep binary rejection separate from which side is significantly ahead."""
    need, _ = thresholds(n)

    def pair(a: int, b: int) -> list[int]:
        win = (a & ~b).bit_count()
        lose = (b & ~a).bit_count()
        decision = 1 if win >= need[lose] else -1 if lose >= need[win] else 0
        return [win, lose, decision]

    comparisons = []
    flips = changes = 0
    for index, other in enumerate(others):
        if index == pos:
            continue
        was, now = pair(old, other), pair(new, other)
        flips += int(was[2] * now[2] == -1)
        changes += int(bool(was[2]) != bool(now[2]))
        comparisons.append({"peer": index, "literal": was, "alternative": now})

    def rank(flags: int) -> int:
        return 1 + sum(
            other.bit_count() > flags.bit_count() for i, other in enumerate(others) if i != pos
        )

    return {
        "hits": [old.bit_count(), new.bit_count()],
        "rank": [rank(old), rank(new)],
        "rejection_changes": changes,
        "significant_reversals": flips,
        "comparisons": comparisons,
    }


def audit_columns(
    reference: Sequence[int], columns: Sequence[Sequence[int]], classes: int
) -> dict[str, Any]:
    n = len(reference)
    require(
        type(classes) is int
        and 2 <= classes <= 50000
        and 1 <= n <= 50000
        and 2 <= len(columns) <= 128
        and all(len(c) == n for c in columns),
        "invalid matrix size",
    )

    def origin(values: Sequence[int]) -> int | None:
        support = set(values)
        require(min(support) >= 0 and max(support) <= classes, "class outside 0..K")
        lower = min(support)
        return (
            lower
            if len(support) == classes and lower <= 1 and max(support) == lower + classes - 1
            else None
        )

    base = origin(reference)
    starts = [origin(c) for c in columns]
    # Determine candidates from code support alone. Never search for an
    # accuracy-maximizing remapping, and never edit the input file.
    candidates = []
    if base is not None:

        def hits(column: Sequence[int], delta: int) -> int:
            return mask(i for i, v in enumerate(column) if v + delta == reference[i])

        literal = [hits(c, 0) for c in columns]
        for pos, start in enumerate(starts):
            if start is None or start == base:
                continue
            delta = base - start
            candidates.append(
                {
                    "index": pos,
                    "offset": delta,
                    **compare_flags(literal[pos], hits(columns[pos], delta), literal, pos, n),
                }
            )
    return {
        "rows": n,
        "classes": classes,
        "reference_base": base,
        "column_bases": starts,
        "candidates": candidates,
        "scope": "Complete numeric vocabularies only. Null means inconclusive. Each hypothetical "
        "offset is evaluated separately. Verify the class dictionary with its source. "
        "Comparisons are [candidate-only hits, peer-only hits, decision]. "
        "+1 favors the candidate, -1 the peer, 0 means no rejection. "
        "Individual exact two-sided McNemar tests at .05.",
    }


def audit_csv(path: Path, classes: int) -> dict[str, Any]:
    data = path.read_bytes()
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    header = next(rows, [])
    require(
        4 <= len(header) <= 130
        and header[:2] == ["item_id", "reference"]
        and len(set(header)) == len(header)
        and all(h.strip() and h.strip() == h for h in header),
        "expected item_id,reference and distinct model columns",
    )
    require(2 <= classes <= 50000, "expected 2 to 50000 classes")
    tokens = {str(i): i for i in range(classes + 1)}
    values = [array("H") for _ in header[1:]]
    seen = set()
    for row in rows:
        require(
            len(row) == len(header)
            and bool(row[0])
            and row[0].strip() == row[0]
            and row[0] not in seen
            and len(seen) < 50000,
            "bad row or duplicate ID",
        )
        seen.add(row[0])
        for col, token in zip(values, row[1:], strict=True):
            require(token in tokens, "expected integer classes from 0 to K")
            col.append(tokens[token])
    return {
        "sha256": sha256(data).hexdigest(),
        "models": header[2:],
        **audit_columns(values[0], values[1:], classes),
    }
