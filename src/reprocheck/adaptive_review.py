"""Exact shared review trees for every pairwise comparison on a public panel."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from math import comb, prod
from pathlib import Path
from typing import Any

from .errata import FIELDS, Panel, sign, summarize_errata
from .public_review import encode, require
from .translations import _read

MODES = ("adaptive", "priority", "minimax")
Vector = tuple[int, ...]
State = tuple[Vector, Vector]
Tree = list[list[Any]]
MAX_STATES = 250_000


def _move(v: Vector, i: int, d: int) -> Vector:
    return v[:i] + (v[i] + d,) + v[i + 1 :]


def projections(panel: Panel, report: Panel) -> list[Panel]:
    """Each nonpivotal variable can be fixed to keep in this comparison."""
    items = {idx: (y, rows) for block in panel["subjects"].values() for idx, y, rows, *_ in block}
    edits = dict(panel["edits"])
    events = []
    for scope in report["scopes"]:
        lang = scope["language"]
        for event in scope["sensitive"]:
            a, b = event["pair"]
            shifts = {}
            for k in sorted(event["pivotal"]):
                y, rows = items[k]
                v = edits[k]
                shifts[k] = sum(
                    (q[a] == v) - (q[b] == v) - (q[a] == y) + (q[b] == y)
                    for lng, q in zip(panel["languages"], rows, strict=True)
                    if lang in (lng, "*")
                )
            events.append(
                dict(
                    subject=scope["subject"],
                    language=lang,
                    pair=[a, b],
                    gap=scope["before"][a] - scope["before"][b],
                    shifts=shifts,
                )
            )
    return events


@dataclass(frozen=True)
class Block:
    ids: tuple[tuple[str, ...], ...]
    # One row per variable type, one coordinate per ternary comparison.
    effects: tuple[Vector, ...]
    start: Vector

    @property
    def sizes(self) -> Vector:
        return tuple(map(len, self.ids))

    @property
    def bound(self) -> int:
        return prod(comb(n + 2, 2) for n in self.sizes)


def blocks(events: list[Panel]) -> list[Block]:
    todo = list(events)
    result = []
    while todo:
        part = [todo.pop(0)]
        support = set(part[0]["shifts"])
        while True:
            rest = []
            for e in todo:
                if support.intersection(e["shifts"]):
                    support.update(e["shifts"])
                    part.append(e)
                else:
                    rest.append(e)
            if len(rest) == len(todo):
                break
            todo = rest
        groups: dict[Vector, list[str]] = defaultdict(list)
        for k in sorted(support):
            groups[tuple(e["shifts"].get(k, 0) for e in part)].append(k)
        result.append(
            Block(tuple(map(tuple, groups.values())), tuple(groups), tuple(e["gap"] for e in part))
        )
    return result


@dataclass
class Choice:
    signed: Vector
    expected: int
    worst: int
    active: tuple[int, ...]
    action: int
    robust: int


def _build(block: Block, a: int, b: int) -> Panel:
    """Solve the two decision-tree objectives and the stronger priority baseline."""
    sizes = block.sizes
    n = sum(sizes)
    k = len(sizes)
    effects = block.effects
    denominator = a + b
    weights: dict[Vector, list[int]] = defaultdict(lambda: [0] * k)
    state: dict[State, Choice] = {}
    origin = (sizes, (0,) * k)

    def children(r: Vector, y: Vector, i: int) -> tuple[State, State]:
        rem = _move(r, i, -1)
        return (rem, y), (rem, _move(y, i, 1))

    def visit(s: State) -> Choice:
        if s in state:
            return state[s]
        r, y = s
        unknown = sum(r)
        lo = list(block.start)
        hi = lo.copy()
        ways = 1
        for i, delta in enumerate(effects):
            yes, rem = y[i], r[i]
            ways *= comb(sizes[i] - rem, yes) * a**yes * b ** (sizes[i] - rem - yes)
            for j, d in enumerate(delta):
                lo[j] += d * yes + min(0, rem * d)
                hi[j] += d * yes + max(0, rem * d)
        if all(sign(l) == sign(h) for l, h in zip(lo, hi, strict=True)):
            value = Choice(tuple(sign(x) << unknown for x in lo), 0, 0, (), -1, -1)
        else:
            candidates = []
            total: Vector = ()
            for i, left in enumerate(r):
                if not left:
                    continue
                keep, take = children(r, y, i)
                x, z = visit(keep), visit(take)
                if not total:
                    total = tuple(l + h for l, h in zip(x.signed, z.signed, strict=True))
                # A sign coordinate is monotone in one bit, in its own direction.
                # Equal sums imply pointwise equality for each coordinate.
                if x.signed == z.signed:
                    continue
                weights[r][i] += ways * denominator**unknown
                candidates.append((b * x.expected + a * z.expected, max(x.worst, z.worst), i))
            expected, _, action = min(candidates)
            depth, robust = min((w, i) for _, w, i in candidates)
            value = Choice(
                total,
                denominator**unknown + expected,
                1 + depth,
                tuple(i for _, _, i in candidates),
                action,
                robust,
            )
        state[s] = value
        return value

    root = visit(origin)

    @lru_cache(maxsize=None)
    def order(r: Vector) -> tuple[int, Vector, int]:
        # For a fixed prefix its virtual answers have the same relevance as
        # the paid prefix. The cost of its next test depends only on counts.
        if not any(r):
            return 0, (), 1
        opts = []
        for i, left in enumerate(r):
            if not left:
                continue
            cost, tail, ways = order(_move(r, i, -1))
            opts.append((weights[r][i] + cost, (i, *tail), ways * left))
        best, sequence, _ = min(opts)
        return best, sequence, sum(w for c, _, w in opts if c == best)

    optimum, sequence, ways = order(sizes)
    order.cache_clear()
    seen = [0] * k
    priority = []
    for i in sequence:
        priority.append(block.ids[i][seen[i]])
        seen[i] += 1
    positions = {idx: t for t, idx in enumerate(priority)}

    def graph(mode: str) -> Tree:
        nodes: Tree = [[]]
        built: dict[State, int] = {}

        def compile_node(s: State) -> int:
            if s in built:
                return built[s]
            node = state[s]
            if not node.active:
                return 0
            r, y = s

            def next_id(i: int) -> str:
                return block.ids[i][sizes[i] - r[i]]

            if mode == "priority":
                i = min(node.active, key=lambda j: positions[next_id(j)])
            else:
                i = node.action if mode == "adaptive" else node.robust
            left, right = children(r, y, i)
            row = [next_id(i), compile_node(left), compile_node(right)]
            built[s] = len(nodes)
            nodes.append(row)
            return built[s]

        require(compile_node(origin) == len(nodes) - 1, "tree root")
        return nodes

    require(optimum >= root.expected, "priority lower bound")
    result = dict(
        ids=block.ids,
        n=n,
        states=len(state),
        upper_bound=block.bound,
        expected=str(root.expected),
        priority_expected=str(optimum),
        denominator=str(denominator**n),
        worst=root.worst,
        priority=priority,
        optimal_orders=str(ways),
        trees={mode: graph(mode) for mode in MODES},
    )
    state.clear()
    return result


def plan_panel(panel: Panel, percent: int = 50) -> Panel:
    require(type(percent) is int and 1 <= percent <= 99, "invalid probability")
    rate = Fraction(percent, 100)
    report = summarize_errata(panel)
    events = projections(panel, report)
    parts = blocks(events)
    require(
        sum(t.bound for t in parts) <= MAX_STATES
        and sum(t.bound * len(t.start) for t in parts) <= 2_000_000,
        "exact review state limit exceeded",
    )
    components = [_build(t, rate.numerator, rate.denominator - rate.numerator) for t in parts]
    denom = rate.denominator ** report["minimum"]

    def total(key: str) -> str:
        return str(sum(int(c[key]) * (denom // int(c["denominator"])) for c in components))

    num = len(panel["models"])
    return dict(
        schema="reprocheck.review-plan.v1",
        panel_sha256=report["panel_sha256"],
        percent=percent,
        comparisons=len(report["scopes"]) * comb(num, 2),
        fixed=report["minimum"],
        expected=total("expected"),
        priority_expected=total("priority_expected"),
        denominator=str(denom),
        worst=sum(c["worst"] for c in components),
        events=events,
        components=components,
    )
