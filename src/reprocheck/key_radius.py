"""Bound how many arbitrary edits can be extended to one public ranked prefix."""

from __future__ import annotations

from math import comb
from pathlib import Path

from .batch_order import assertions, rank
from .key_sets import Items, PANEL
from .public_review import encode, read_object, require
from .review_draw import _digest


def radius(panel: Items, center: list[int], k: int) -> dict:
    n = len(panel.ids)
    hits = panel.totals(center)
    groups = rank(hits, k)
    claims = assertions(groups, len(hits), k)
    lower = upper = n
    obstruction = None
    for a, b, t in claims:
        losses = []
        widths = []
        best = panel.fixed[a] - panel.fixed[b] - t
        for i, (old, chosen, vs) in enumerate(
            zip(panel.old, center, panel.predictions, strict=True)
        ):

            def delta(c: int) -> int:
                return int(vs[a] == c) - int(vs[b] == c)

            outcomes = [(delta(c), c) for c in range(panel.classes) if c != old]
            low, label = min(outcomes)
            high = max(outcomes)[0]
            best += high
            losses.append(delta(chosen) - low)
            widths.append((high - low, i, label))
        remaining = hits[a] - hits[b] - t
        for j, loss in enumerate(sorted(losses, reverse=True)):
            remaining -= loss
            if remaining < 0:
                lower = min(lower, j)
                break
        # Minimize selected coordinates, maximize all others. A negative
        # best slack obstructs every completion of this partial assignment.
        adverse = []
        for j, (width, i, label) in enumerate(sorted(widths, key=lambda w: -w[0])):
            if j >= upper:
                break
            adverse.append([panel.ids[i], label])
            best -= width
            if best < 0:
                upper = j
                obstruction = {
                    "claim": [panel.names[a], panel.names[b], t],
                    "assigned": adverse,
                    "best_slack": best,
                }
                break
    require(0 <= lower <= upper <= n, "inconsistent extension bounds")
    return {
        "top": k,
        "order": [[panel.names[j] for j in g] for g in groups],
        "edited_items": n,
        "claims": len(claims),
        "lower": lower,
        "upper": upper,
        "exact": lower == upper,
        "obstruction": obstruction,
        "guaranteed_assignments_at_lower": str(comb(n, lower) * (panel.classes - 1) ** lower),
        "scope": "Any assignment to at most lower edited rows extends to the listed order. Other rows may change. This is not robustness around the actual reference.",
    }


def inspect_radius(panel: Path, witness: Path, k: int, pin: str | None) -> dict:
    data, sample = panel.read_bytes(), witness.read_bytes()
    stamp = _digest(encode({"panel": _digest(data), "witness": _digest(sample), "top": k}))
    require(pin is None or pin == stamp, "panel, center or cutoff changed")
    try:
        p = Items.parse(read_object(data, PANEL))
        result = radius(p, read_object(sample, {"center"})["center"], k)
    except RecursionError as exc:
        raise ValueError("excessive nesting") from exc
    return {**result, "sha256": stamp}
