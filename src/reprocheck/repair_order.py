"""Minimal updated-grade evidence for an ordered prefix after single-key changes."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from .batch_order import assertions, rank
from .order_proof import scores
from .public_review import encode, require
from .review_draw import _digest

Cell = tuple[int, int]
Updates = dict[Cell, int]
HEADER = ["item_id", "model", "hit"]


@dataclass(frozen=True)
class Repair:
    """Each bit in uncertain[j] is an old miss whose new grade is unknown."""

    fixed: list[int]
    uncertain: list[int]

    @classmethod
    def build(cls, columns: list[int], removed: int, replaced: int) -> Repair:
        require(removed >= 0 and replaced >= 0 and not removed & replaced, "conflicting changes")
        return cls(
            [(c & ~(removed | replaced)).bit_count() for c in columns],
            [replaced & ~c for c in columns],
        )

    @property
    def widths(self) -> list[int]:
        return [u.bit_count() for u in self.uncertain]

    def intervals(self, updates: Updates) -> tuple[list[int], list[int]]:
        low = self.fixed.copy()
        high = [a + u for a, u in zip(low, self.widths, strict=True)]
        for (i, j), value in updates.items():
            require(
                0 <= j < len(low)
                and 0 <= i < self.uncertain[j].bit_length()
                and bool(self.uncertain[j] >> i & 1)
                and type(value) is int
                and value in (0, 1),
                "expected one updated grade per disclosed old miss on a replaced item",
            )
            low[j] += value
            high[j] -= 1 - value
        return low, high

    def audit(self, updates: Updates, k: int) -> dict:
        """Either certify the entire prefix or exhibit two feasible completions."""
        lo, hi = self.intervals(updates)
        order = rank(lo, k)
        for a, b, threshold in assertions(order, len(lo), k):
            if lo[a] - hi[b] < threshold:
                other = lo.copy()
                other[b] = hi[b]
                second = rank(other, k)
                require(second != order, "invalid alternative")
                return {
                    "certified": None,
                    "all_hidden_zero": order,
                    "only_hidden_ones_in_column": b,
                    "alternative": second,
                    "lower_bound": None,
                }
        hits, misses = self._counts(order, hi)
        return {"certified": order, "lower_bound": sum(hits) + sum(misses)}

    def _counts(self, groups: list[list[int]], caps: list[int]) -> tuple[list[int], list[int]]:
        """Fewest opened hits and misses per model given attainable upper scores.

        Every reported tie requires point intervals. For the remaining strict
        comparisons each edge uses the left lower bound and right upper bound.
        These use disjoint grades, even when a middle model occurs on two edges.
        The cutoff model's hits can pay for several outsider comparisons at once.
        """
        widths = self.widths
        n = len(widths)
        inside = {j for g in groups for j in g}
        outside = [j for j in range(n) if j not in inside]
        tied = {j for g in groups if len(g) > 1 for j in g}
        hits = [caps[j] - self.fixed[j] if j in tied else 0 for j in range(n)]
        misses = [widths[j] - hits[j] if j in tied else 0 for j in range(n)]
        for r, group in enumerate(groups):
            a = group[0]
            right = [groups[r + 1][0]] if r + 1 < len(groups) else outside
            if not right:
                continue
            need = {
                j: max(0, self.fixed[j] + widths[j] - misses[j] + 1 - self.fixed[a]) for j in right
            }
            if a not in tied:
                hits[a] = min(caps[a] - self.fixed[a], max(need.values()))
            for j in right:
                extra = max(0, need[j] - hits[a])
                require(j not in tied or extra == 0, "infeasible tie")
                misses[j] += extra
        return hits, misses

    def minimum(self, truth: Updates, k: int) -> Updates:
        lo, hi = self.intervals(truth)
        require(lo == hi, "publishing needs all revised old misses")
        hits, misses = self._counts(rank(lo, k), hi)
        result: Updates = {}
        for (i, j), value in sorted(truth.items()):
            quota = hits if value else misses
            if quota[j]:
                result[i, j] = value
                quota[j] -= 1
        require(not any(hits + misses), "insufficient grades")
        require(self.audit(result, k)["certified"] == rank(lo, k), "invalid selection")
        return result


def _rows(buf: bytes, head: list[str]):
    reader = csv.reader(io.StringIO(buf.decode("utf-8-sig"), newline=""), strict=True)
    require(next(reader, []) == head, "expected " + ",".join(head))
    for row in reader:
        require(len(row) == len(head), "invalid CSV field count")
        yield row


def write_updates(ids: list[str], names: list[str], data: Updates) -> bytes:
    target = io.StringIO(newline="")
    writer = csv.writer(target, lineterminator="\r\n")
    writer.writerow(HEADER)
    writer.writerows((ids[i], names[j], data[i, j]) for i, j in sorted(data))
    return target.getvalue().encode()


def repair(
    source: Path,
    changes: Path,
    updates: Path | None,
    k: int,
    publish: Path | None,
    pin: str | None,
) -> dict:
    ids, names, _, _, cols, original = scores(source)
    pos = {item: i for i, item in enumerate(ids)}
    models = {name: j for j, name in enumerate(names)}
    edits = changes.read_bytes()
    dropped = replaced = 0
    for item, action in _rows(edits, ["item_id", "action"]):
        require(item in pos and action in ("replace", "drop"), "invalid edit")
        bit = 1 << pos[item]
        require(not bit & (dropped | replaced), "repeated edit")
        if action == "drop":
            dropped |= bit
        else:
            replaced |= bit
    data = updates.read_bytes() if updates else write_updates(ids, names, {})
    values: Updates = {}
    for item, model, value in _rows(data, HEADER):
        require(item in pos and model in models and value in ("0", "1"), "invalid update")
        key = (pos[item], models[model])
        require(key not in values, "repeated grade")
        values[key] = int(value)

    def digest(buf: bytes) -> str:
        return _digest(
            encode({"scores": original, "edits": _digest(edits), "grades": _digest(buf), "top": k})
        )

    require(pin is None or pin == digest(data), "changed scores, edits, grades or cutoff")
    panel = Repair.build(cols, dropped, replaced)
    state = panel.audit(values, k)
    lo, hi = panel.intervals(values)

    def named(groups):
        return [[names[j] for j in g] for g in groups]

    alternative = None
    if state["certified"] is None:
        b = state["only_hidden_ones_in_column"]
        alternative = {
            "all_hidden_zero": named(state["all_hidden_zero"]),
            "change_hidden_to_one_only_for": names[b],
            "other_order": named(state["alternative"]),
        }
    issued = None
    if publish:
        proof = panel.minimum(values, k)
        content = write_updates(ids, names, proof)
        with publish.open("xb") as f:
            f.write(content)
        issued = {
            "minimum_cells": len(proof),
            "public_lower_bound": panel.audit(proof, k)["lower_bound"],
            "sha256": digest(content),
        }
    return {
        "status": "certified" if state["certified"] else "undetermined",
        "certified_order": named(state["certified"]) if state["certified"] else None,
        "alternative": alternative,
        "top": k,
        "sha256": digest(data),
        "dropped": dropped.bit_count(),
        "replaced": replaced.bit_count(),
        "unknown_at_start": sum(panel.widths),
        "disclosed": len(values),
        "public_lower_bound": state["lower_bound"],
        "hit_intervals": {name: [lo[j], hi[j]] for j, name in enumerate(names)},
        "published": issued,
        "assumptions": "Trusted original hits, exhaustive edits and disclosed grades. One distinct replacement key. All hidden old misses can independently become hits. Cost counts disclosed grades only.",
    }
