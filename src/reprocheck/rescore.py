"""Exact guarantees for multi-label reassessment of categorical predictions."""

from __future__ import annotations

import csv
import io
import json
from bisect import bisect_left
from hashlib import sha256
from pathlib import Path
from typing import Any, NamedTuple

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


def review_csv(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    records = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    require(
        next(records, []) == ["item_id", "left", "right", "original", "accepted"],
        "expected item_id,left,right,original,accepted",
    )
    seen = set()
    buckets: list[list[str]] = [[], [], []]
    d = a = b = 0
    for row in records:
        require(
            len(row) == 5
            and all(x and x.strip() == x for x in row[:4])
            and row[0] not in seen
            and len(seen) < 50000,
            "invalid prediction record",
        )
        item, left, right, original, raw = row
        seen.add(item)
        accepted = []
        if raw:
            accepted = json.loads(raw)
            require(
                isinstance(accepted, list)
                and all(isinstance(x, str) and x and x == x.strip() for x in accepted)
                and len(set(accepted)) == len(accepted),
                "accepted must be a JSON array of distinct class strings",
            )
        if left == right:
            continue
        d += 1
        a += int(left == original)
        b += int(right == original)
        if raw:
            x, y = left in accepted, right in accepted
            buckets[2 if x == y else int(y)].append(item)
    require(bool(seen), "empty table")
    engine = Reassessment(len(seen))
    i, j, z = map(len, buckets)
    proof = engine.minimum(i, j, z, d)
    outcome = None
    if proof is not None:
        outcome = {
            "reject": proof.reject,
            "size": proof.size,
            "left_only": buckets[0][: proof.left],
            "right_only": buckets[1][: proof.right],
            "neutral": buckets[2][: proof.neutral],
        }
    return {
        "sha256": sha256(data).hexdigest(),
        "rows": len(seen),
        "different_predictions": d,
        "original_counts": [a, b],
        "original_reject": min(a, b) <= engine.critical[a + b],
        "minimum_revisions_to_change_original": engine.radius(a, b, d),
        "unknown_different": d - i - j - z,
        "reviewed_counts": [i, j, z],
        "minimum_proof": outcome,
        "scope": "Exact two-sided McNemar at .05. Blank accepted cells allow any label set. "
        "An empty array excludes that row. Null proof means unresolved.",
    }
