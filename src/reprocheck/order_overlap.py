"""Exact counts for two rankings over the same ternary regrading decisions."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from .batch_order import Claim, assertions
from .key_sets import Items
from .public_review import read_object, require
from .review_draw import _digest

FIELDS = {"models", "classes", "rows", "A", "B"}
MAX_STATES = 7_000_000
MAX_LAYER = 1_000_000
NAMES = ("A", "B", "AB")


def _table(data: dict, name: str) -> tuple[Items, list[Claim]]:
    view: dict = data[name]
    require(type(view) is dict and set(view) == {"fixed", "order", "top"}, "invalid ranking fields")
    panel = Items.parse(
        {k: data[k] for k in ("models", "classes", "rows")} | {"fixed": view["fixed"]}
    )
    require(
        panel.classes == 3 and len(panel.names) <= 8 and len(panel.ids) <= 256,
        "expected 3 classes, at most 8 models and at most 256 edits",
    )
    order, top = view["order"], view["top"]
    if not isinstance(order, list) or not isinstance(top, int):
        raise ValueError("invalid ranking")
    claims = assertions(order, len(panel.names), top)
    return panel, [(a, b, t - panel.fixed[a] + panel.fixed[b]) for a, b, t in claims]


def _axes(p: Items) -> tuple[int, list[int], list[int], list[int]]:
    # Each digit is a score difference from model zero. Shift each axis by
    # its minimum, so all sums lie in the mixed-radix box without carries.
    base = [0] * len(p.names)
    deltas = []
    for old, responses in zip(p.old, p.predictions, strict=True):
        low, high = [j for j in range(3) if j != old]
        change = [int(v == high) - int(v == low) for v in responses]
        deltas.append([x - change[0] for x in change[1:]])
        for j, v in enumerate(responses):
            base[j] += int(v == low)
    stride = 1
    steps = [0] * len(p.ids)
    sizes = []
    offsets = []
    start = 0
    for j, axis in enumerate(zip(*deltas, strict=True), 1):
        negative = sum(min(v, 0) for v in axis)
        sizes.append(1 + sum(map(abs, axis)))
        offsets.append(base[j] - base[0] + negative)
        start -= negative * stride
        for i, v in enumerate(axis):
            steps[i] += stride * v
        stride *= sizes[-1]
    return start, steps, sizes, offsets


def _accept(
    state: int,
    sizes: list[int],
    offsets: list[int],
    first: list[Claim],
    second: list[Claim],
    width: int,
) -> int:
    values = [0]
    for s, v in zip(sizes, offsets, strict=True):
        state, digit = divmod(state, s)
        values.append(digit + v)
    a = int(all(values[i] - values[j] >= gap for i, j, gap in first))
    b = int(all(values[i] - values[j] >= gap for i, j, gap in second))
    return a | (b << width) | ((a & b) << (2 * width))


def count_orders(data: dict) -> dict:
    require(type(data) is dict and set(data) == FIELDS, "invalid shared table")
    p, first = _table(data, "A")
    _, second = _table(data, "B")
    start, steps, sizes, offsets = _axes(p)
    n = len(steps)
    freq = Counter(map(abs, steps))
    active = sorted(
        (i for i in range(n) if steps[i]), key=lambda i: (-freq[abs(steps[i])], abs(steps[i]))
    )
    layers = [{start: 1}]
    states = 1
    for i in active:
        prev = layers[-1]
        layer = prev.copy()
        for s, paths in prev.items():
            v = s + steps[i]
            layer[v] = layer.get(v, 0) + paths
        states += len(layer)
        require(len(layer) <= MAX_LAYER and states <= MAX_STATES, "exact state budget exceeded")
        layers.append(layer)
    # Three counters share one integer. Even all 2^n compatible paths
    # cannot overflow any (n+1)-bit channel.
    width = n + 1
    terminal = layers.pop()
    suffix = {s: _accept(s, sizes, offsets, first, second, width) for s in terminal}
    ends = len(terminal)
    del terminal
    by_row = [0] * n
    for i in reversed(active):
        totals = 0
        nxt = {}
        for s, paths in layers.pop().items():
            right = suffix[s + steps[i]]
            totals += paths * right
            nxt[s] = suffix[s] + right
        by_row[i] = totals << freq[0]
        suffix = nxt
    combined = suffix[start] << freq[0]
    if freq[0]:
        for i, step in enumerate(steps):
            if not step:
                by_row[i] = combined >> 1
    results = {}
    for j, name in enumerate(NAMES):

        def unpack(value: int) -> int:
            return (value >> (width * j)) & ((1 << width) - 1)

        total = unpack(combined)
        support = [unpack(t) for t in by_row]
        forced = [p.ids[i] for i, t in enumerate(support) if total and t in (0, total)]
        results[name] = {
            "keys": str(total),
            "larger_class_keys": list(map(str, support)),
            "forced": forced,
        }
    return {
        "unrestricted": str(1 << n),
        "inert_rows": freq[0],
        "states": states,
        "end_states": ends,
        "counts": results,
        "scope": "Counts of keys satisfying the listed rankings. Each edit admits the two non-old classes. Larger-class counts follow row order. No probability model or authenticity check.",
    }


def inspect_overlap(path: Path, pin: str | None) -> dict:
    raw = path.read_bytes()
    digest = _digest(raw)
    require(pin is None or pin == digest, "changed public rankings")
    try:
        return {**count_orders(read_object(raw, FIELDS)), "sha256": digest}
    except RecursionError as exc:
        raise ValueError("excessive nesting") from exc
