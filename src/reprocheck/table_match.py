"""Compare prediction tables up to row, model and model-specific label permutations."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from array import array
from collections import Counter, defaultdict, deque
from collections.abc import Sequence
from pathlib import Path

Table = Sequence[Sequence[int]]  # columns, each indexed by row
FORMAT = "reprocheck.table-match.v1"


def _size(table: Table) -> tuple[int, int]:
    if not table or not table[0] or any(len(c) != len(table[0]) for c in table):
        raise ValueError("expected a nonempty rectangular table")
    return len(table[0]), len(table)


def read_csv(path: Path) -> tuple[Table, str]:
    with path.open("rb") as f:
        buf = f.read(80_000_001)
    if len(buf) > 80_000_000:
        raise ValueError("CSV too large")
    rows = csv.reader(io.StringIO(buf.decode("utf-8-sig"), newline=""), strict=True)
    names = [v.strip() for v in next(rows, [])]
    if not 1 <= len(names) <= 128 or not all(names) or len(set(names)) != len(names):
        raise ValueError("expected 1 to 128 unique nonempty model names")
    out = [array("I") for _ in names]
    for i, row in enumerate(rows):
        if i >= 50000 or len(row) != len(names):
            raise ValueError("wrong row width or over 50000 rows")
        for col, item in zip(out, row):
            if not (item.isascii() and item.isdecimal() and len(item) <= 10 and int(item) < 2**31):
                raise ValueError("expected nonnegative 31-bit decimal codes")
            col.append(int(item))
    _size(out)
    return out, hashlib.sha256(buf).hexdigest()


def _permutation(p: object, n: int) -> bool:
    return (
        isinstance(p, list)
        and len(p) == n
        and all(type(i) is int and 0 <= i < n for i in p)
        and len(set(p)) == n
    )


def verify(left: Table, right: Table, rows: list[int], columns: list[int]) -> dict:
    """Check the witness independently, without candidate search or anchor assumptions."""
    n, m = _size(left)
    if _size(right) != (n, m) or not _permutation(rows, n) or not _permutation(columns, m):
        raise ValueError("incompatible dimensions or invalid permutation")
    changes = []
    changed = 0
    for j, k in enumerate(columns):
        mapping: dict[int, int] = {}
        target = right[k]
        count = 0
        for x, i in zip(left[j], rows):
            y = target[i]
            if mapping.setdefault(x, y) != y:
                raise ValueError("one source code has multiple images")
            count += x != y
        if len(set(mapping.values())) != len(mapping):
            raise ValueError("non-injective label correspondence")
        if count:
            offsets = {b - a for a, b in mapping.items()}
            changes.append(
                {
                    "source_column": j,
                    "target_column": k,
                    "cells": count,
                    "offset": offsets.pop() if len(offsets) == 1 else None,
                }
            )
            changed += count
    return {"verified_cells": n * m, "recoded_cells": changed, "recoded_columns": changes}


def _profiles(table: Table):
    return [tuple(sorted(Counter(col).values())) for col in table]


def _refine(left: Table, right: Table, anchors, ca, cb):
    # A forced pair of columns induces a pair of partitions of the rows.
    # Color each class by its multiset of previous row colors. Use shared,
    # exact dictionaries on both sides. Old colors are never merged.
    na, nb = ca, cb
    for j, k in anchors:
        palette: dict[tuple, int] = {}
        pairs: dict[tuple, int] = {}

        def extend(column, old, current):
            buckets = defaultdict(list)
            for x, c in zip(column, old):
                buckets[x].append(c)
            colors = {
                x: palette.setdefault(tuple(sorted(group)), len(palette))
                for x, group in buckets.items()
            }
            return [pairs.setdefault((c, colors[x]), len(pairs)) for c, x in zip(current, column)]

        na, nb = extend(left[j], ca, na), extend(right[k], cb, nb)
    return na, nb


def _unique(table: Table, colors) -> int:
    # Within each non-singleton cell, count rows without a literal twin.
    cells = defaultdict(list)
    for i, color in enumerate(colors):
        cells[color].append(i)
    total = 0
    for indices in cells.values():
        if len(indices) == 1:
            total += 1
        else:
            counts = Counter(tuple(col[i] for col in table) for i in indices)
            total += sum(n == 1 for n in counts.values())
    return total


def _partition(column, order):
    seen = {}
    return array("I", (seen.setdefault(column[i], len(seen)) for i in order)).tobytes()


def _align(left, right, rows):
    order = range(len(rows))
    targets = defaultdict(deque)
    for k, col in enumerate(right):
        targets[_partition(col, rows)].append(k)
    columns = []
    for col in left:
        candidates = targets[_partition(col, order)]
        if not candidates:
            return None
        columns.append(candidates.popleft())
    return columns


def match(left: Table, right: Table) -> tuple[dict, dict | None]:
    n, m = _size(left)
    if (n, m) != _size(right):
        return {"status": "distinct", "reason": "shape"}, None
    a, b = _profiles(left), _profiles(right)
    counts = Counter(a)
    if counts != Counter(b):
        return {"status": "distinct", "reason": "column_histograms"}, None
    anchors = [(i, b.index(p)) for i, p in enumerate(a) if counts[p] == 1]
    ca = cb = [0] * n
    groups = 1
    for _ in range(3):
        ca, cb = _refine(left, right, anchors, ca, cb)
        sizes = Counter(ca)
        if sizes != Counter(cb):
            return {"status": "distinct", "reason": "row_colors"}, None
        if len(sizes) == groups or len(sizes) == n:
            break
        groups = len(sizes)
    slots = defaultdict(deque)
    for i, color in enumerate(cb):
        slots[color].append(i)
    rows = [slots[color].popleft() for color in ca]
    columns = _align(left, right, rows)
    if columns is None:
        return {"status": "unresolved", "reason": "ambiguous_rows"}, None
    facts = verify(left, right, rows, columns)
    facts.update(
        {
            "status": "equivalent",
            "anchors": len(anchors),
            "moved_rows": sum(i != r for i, r in enumerate(rows)),
            "moved_columns": sum(j != k for j, k in enumerate(columns)),
            "forced_rows_lower": sum(x == 1 for x in Counter(ca).values()),
            "forced_rows_upper": _unique(left, ca),
        }
    )
    return facts, {"rows": rows, "columns": columns}


def compare_csv(left: Path, right: Path, proof: Path, *, checking: bool) -> dict:
    a, ha = read_csv(left)
    b, hb = read_csv(right)
    meta = {"format": FORMAT, "left_sha256": ha, "right_sha256": hb}
    if checking:
        try:
            witness = json.loads(proof.read_bytes())
        except RecursionError as exc:
            raise ValueError("invalid proof") from exc
        if (
            not isinstance(witness, dict)
            or set(witness) != {*meta, "rows", "columns"}
            or any(witness[key] != value for key, value in meta.items())
        ):
            raise ValueError("wrong proof format or input hashes")
        return {**meta, "status": "verified", **verify(a, b, witness["rows"], witness["columns"])}
    facts, indices = match(a, b)
    if indices is not None:
        with proof.open("x", encoding="utf-8") as f:
            json.dump({**meta, **indices}, f, separators=(",", ":"))
            f.write("\n")
    return {**meta, **facts, "proof_written": indices is not None}
