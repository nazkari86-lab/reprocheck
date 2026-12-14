"""Certify an ordered prefix while inspecting individual keep/drop decisions."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from .batch_order import Panel, assertions
from .order_proof import scores
from .public_review import indices, require
from .review_draw import _digest


@dataclass(frozen=True)
class Margin:
    a: int
    b: int
    threshold: int
    provisional: int
    positive: int  # Unseen wins for a over b, encoded as an item bit set.

    @property
    def lower(self) -> int:
        return self.provisional - self.positive.bit_count()


@dataclass(frozen=True)
class State:
    groups: list[list[int]]
    claims: list[Margin]

    def pending(self) -> list[Margin]:
        return [q for q in self.claims if q.lower < q.threshold]


def inspect(panel: Panel, n: int, k: int, seen: int, excluded: int) -> State:
    """No labels beyond seen, no batch or global exclusion counts."""
    require(0 <= seen < 1 << n and 0 <= excluded and not (excluded & ~seen), "unseen exclusion")
    groups = panel.ranking(excluded, k)
    hits = [(col & ~excluded).bit_count() for col in panel.columns]
    rows = []
    for a, b, t in assertions(groups, len(hits), k):
        positive = panel.columns[a] & ~panel.columns[b] & ~seen
        rows.append(Margin(a, b, t, hits[a] - hits[b], positive))
    return State(groups, rows)


def propose(state: State, equal: bool = False) -> int | None:
    """Accumulate scores in parallel bit planes, then choose the first maximum."""
    planes: list[int] = []
    active = 0
    for q in state.pending():
        active |= q.positive
        weight = 1 if equal else 1 + 1000 // (1 + q.provisional - q.threshold)
        while weight:
            t = (weight & -weight).bit_length() - 1
            weight &= weight - 1
            carry = q.positive
            while carry:
                if t >= len(planes):
                    planes.extend([0] * (t + 1 - len(planes)))
                planes[t], carry = planes[t] ^ carry, planes[t] & carry
                t += 1
    if not active:
        return None
    for plane in reversed(planes):
        if active & plane:
            active &= plane
    return (active & -active).bit_length() - 1


def reviewed(ids: list[str], path: Path | None) -> tuple[int, int, str | None]:
    if path is None:
        return 0, 0, None
    data = path.read_bytes()
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    require(next(rows, []) == ["item_id", "exclude"], "expected item_id,exclude")
    mapping = {v: i for i, v in enumerate(ids)}
    seen = dropped = 0
    for row in rows:
        require(
            len(row) == 2 and row[0] in mapping and row[1] in ("0", "1"),
            "unknown or repeated item, or invalid decision",
        )
        bit = 1 << mapping.pop(row[0])
        seen |= bit
        if row[1] == "1":
            dropped |= bit
    return seen, dropped, _digest(data)


def review(source: Path, path: Path | None, k: int, pin: str | None) -> dict:
    ids, names, _, _, cols, digest = scores(source)
    require(pin is None or pin == digest, "score file changed")
    seen, excluded, review_hash = reviewed(ids, path)
    p = Panel(cols, [], [])
    state = inspect(p, len(ids), k, seen, excluded)
    index = propose(state)
    pending = state.pending()

    def named(groups: list[list[int]]) -> list[list[str]]:
        return [[names[i] for i in group] for group in groups]

    alternative = None
    if pending:
        issue = pending[0]
        alt = p.ranking(excluded | issue.positive, k)
        require(alt != state.groups and index is not None, "invalid alternative")
        alternative = {
            "also_exclude": [ids[i] for i in indices(issue.positive)],
            "keep_other_unseen": True,
            "ranking": named(alt),
        }
    return {
        "status": "needs_review" if pending else "certified",
        "scores_sha256": digest,
        "reviewed_sha256": review_hash,
        "top": k,
        "seen": seen.bit_count(),
        "excluded": excluded.bit_count(),
        "unseen": len(ids) - seen.bit_count(),
        "if_all_unseen_kept": named(state.groups),
        "certified_order": None if pending else named(state.groups),
        "alternative": alternative,
        "unresolved_claims": len(pending),
        "next_item": ids[index] if index is not None else None,
        "comparisons": [
            {
                "left": names[q.a],
                "right": names[q.b],
                "required": q.threshold,
                "if_kept": q.provisional,
                "minimum": q.lower,
            }
            for q in state.claims
        ],
        "assumptions": "Trusted binary hits and reviewed rows. Any subset of remaining rows may be dropped globally. Count hits including ties. Batch labels ignored.",
    }
