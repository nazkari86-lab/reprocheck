"""Exact clean-path planning with one globally incorrect binary reply allowed."""

from __future__ import annotations

from functools import lru_cache
from math import comb
from pathlib import Path
from typing import Any

from .adaptive_review import Block, State, Tree, _move, _rankings, blocks, projections
from .errata import FIELDS, Panel, sign, summarize_errata
from .public_review import encode, require
from .translations import _read

SCHEMA = "reprocheck.one-error.v1"
RECEIPT = {"schema", "panel_sha256", "replies"}
MAX_STATES = 250_000


def _solve(block: Block) -> Panel:
    """Exact Bellman prices times 2**remaining. Repeats convey no clean information."""
    size = block.sizes
    n = sum(size)
    start = (size, (0,) * len(size))

    def step(state: State, i: int) -> tuple[State, State]:
        r, y = state
        rem = _move(r, i, -1)
        return (rem, y), (rem, _move(y, i, 1))

    @lru_cache(maxsize=None)
    def solve(state: State) -> tuple[int, int, int, int]:
        r, y = state
        mass = 1 << sum(r)
        lo = list(block.start)
        hi = lo.copy()
        for i, ds in enumerate(block.effects):
            for j, d in enumerate(ds):
                lo[j] += y[i] * d + min(0, r[i] * d)
                hi[j] += y[i] * d + max(0, r[i] * d)
        known = all(sign(x) == sign(z) for x, z in zip(lo, hi, strict=True))
        needed = 0
        if known:
            for i, ds in enumerate(block.effects):
                for count, direction in [(y[i], -1), (size[i] - r[i] - y[i], 1)]:
                    if count and any(
                        sign(lo[j]) != sign(lo[j] + direction * d)
                        or sign(hi[j]) != sign(hi[j] + direction * d)
                        for j, d in enumerate(ds)
                    ):
                        needed += count
        best = ((needed if known else 2 * n + 1) * mass, -1)
        plain = (0, needed * mass) if known else ((n + 1) * mass, (2 * n + 1) * mass)
        # If at most one confirmation is due, a new bit cannot improve the cost.
        if not known or needed > 1:
            for i, m in enumerate(r):
                if not m:
                    continue
                left, right = step(state, i)
                x, z = solve(left), solve(right)
                best = min(best, (mass + x[0] + z[0], i))
                if not known:
                    plain = min(plain, (mass + x[1] + z[1], mass + x[2] + z[2]))
        return best[0], plain[0], plain[1], best[1]

    protected, base, selective, _ = solve(start)
    tree: Tree = [[]]
    nodes: dict[State, int] = {}

    def emit(s: State) -> int:
        if s in nodes:
            return nodes[s]
        i = solve(s)[3]
        if i < 0:
            return 0
        idx = block.ids[i][size[i] - s[0][i]]
        lft, rgt = step(s, i)
        row = [idx, emit(lft), emit(rgt)]
        nodes[s] = len(tree)
        tree.append(row)
        return nodes[s]

    require(
        emit(start) == len(tree) - 1 and base <= protected <= selective <= 2 * base,
        "planner invariant",
    )
    states = solve.cache_info().currsize
    solve.cache_clear()
    return dict(
        ids=sorted(k for g in block.ids for k in g),
        tree=tree,
        states=states,
        protected=protected,
        plain=base,
        selective=selective,
        denominator=1 << n,
    )


def plan_one(panel: Panel) -> Panel:
    report = summarize_errata(panel)
    events = projections(panel, report)
    parts = blocks(events)
    require(
        sum(t.bound for t in parts) <= MAX_STATES
        and sum(t.bound * len(t.start) for t in parts) <= 2_000_000,
        "one-error state limit exceeded",
    )
    components = [_solve(t) for t in parts]
    denom = 1 << report["minimum"]
    means = {
        k: sum(c[k] * (denom // c["denominator"]) for c in components)
        for k in ("protected", "plain", "selective")
    }
    return dict(
        panel_sha256=report["panel_sha256"],
        fixed=report["minimum"],
        events=events,
        components=components,
        comparisons=len(report["scopes"]) * comb(len(panel["models"]), 2),
        denominator=denom,
        **means,
    )


def assess(events: list[Panel], values: dict[str, bool]) -> tuple[set[str], set[str]]:
    """Unsettled signs' remaining variables and singly critical responses."""
    unresolved: set[str] = set()
    critical: set[str] = set()
    for e in events:
        low = high = e["gap"]
        shifts = e["shifts"]
        for k, d in shifts.items():
            if k in values:
                low += d * values[k]
                high += d * values[k]
            else:
                low += min(0, d)
                high += max(0, d)
        if sign(low) != sign(high):
            unresolved.update(k for k in shifts if k not in values)
            continue
        for k, d in shifts.items():
            if k in values:
                change = -d if values[k] else d
                if sign(low + change) != sign(low) or sign(high + change) != sign(high):
                    critical.add(k)
    return unresolved, critical


def progress(plan: Panel, replies: list[list[Any]]) -> Panel:
    """Replay the ordered transcript, never trusting saved stage or rankings."""
    require(type(replies) is list and len(replies) <= 2 * plan["fixed"] + 1, "invalid reply count")
    first: dict[str, bool] = {}
    position = 0
    conflict = None

    def take(idx: str) -> bool:
        nonlocal position
        row = replies[position]
        require(
            type(row) is list and len(row) == 2 and row[0] == idx and type(row[1]) is bool,
            "unexpected or malformed reply",
        )
        position += 1
        return row[1]

    def status(phase: str, idx: str | None) -> Panel:
        return dict(phase=phase, id=idx, values=first, conflict=conflict)

    for c in plan["components"]:
        graph = c["tree"]
        node = len(graph) - 1
        while node:
            idx, left, right = graph[node]
            if position == len(replies):
                return status("ask", idx)
            first[idx] = take(idx)
            node = right if first[idx] else left
    unknown, critical = assess(plan["events"], first)
    require(not unknown, "incomplete discovery")
    for idx in first:
        if idx not in critical:
            continue
        if position == len(replies):
            return status("confirm", idx)
        if take(idx) == first[idx]:
            continue
        conflict = idx
        if position == len(replies):
            return status("decide", idx)
        first[idx] = take(idx)
        # The only allowed faulty answer is in the disagreeing pair.
        while True:
            unknown, _ = assess(plan["events"], first)
            if not unknown:
                break
            k = min(unknown)
            if position == len(replies):
                return status("repair", k)
            first[k] = take(k)
        break
    require(position == len(replies), "extra reply after completion")
    return status("done", None)


def one_session(
    panel: Panel, receipt: Panel | None = None, decide: list[str] | None = None
) -> Panel:
    plan = plan_one(panel)
    if receipt is None:
        receipt = dict(schema=SCHEMA, panel_sha256=plan["panel_sha256"], replies=[])
    require(
        type(receipt) is dict
        and set(receipt) == RECEIPT
        and receipt["schema"] == SCHEMA
        and receipt["panel_sha256"] == plan["panel_sha256"],
        "wrong session or panel",
    )
    rows = receipt["replies"]
    require(type(rows) is list, "invalid replies")
    if decide is not None:
        require(len(decide) == 2 and decide[1] in ("keep", "apply"), "use ID keep or ID apply")
        rows = [*rows, [decide[0], decide[1] == "apply"]]
    result = progress(plan, rows)
    idx = result["id"]
    question = None
    if idx is not None:
        subject, old = next(
            (s, r[1]) for s, items in panel["subjects"].items() for r in items if r[0] == idx
        )
        question = dict(id=idx, subject=subject, key=old, proposed=dict(panel["edits"])[idx])
    return dict(
        session=dict(receipt, replies=rows),
        phase=result["phase"],
        next=question,
        conflict=result["conflict"],
        finished=idx is None,
        comparisons=plan["comparisons"],
        fault_budget=1,
        maximum_replies=2 * plan["fixed"] + 1 if plan["fixed"] else 0,
        fair_clean_cost={
            key: str(plan[key]) for key in ("protected", "plain", "selective", "denominator")
        },
        rankings=_rankings(panel, result["values"]) if idx is None else [],
    )


def inspect_one(
    path: Path,
    expected: str | None,
    session: Path | None,
    decide: list[str] | None,
    save: Path | None,
    check: Path | None,
) -> Panel:
    answers = _read(session, RECEIPT, 128_000) if session else None
    result = one_session(_read(path, FIELDS), answers, decide)
    digest = result["session"]["panel_sha256"]
    require(expected is None or expected == digest, "panel hash mismatch")
    if check is not None:
        require(encode(_read(check, set(result))) == encode(result), "incorrect protected result")
    if save is not None:
        with save.open("xb") as f:
            f.write(encode(result["session"]))
    if check is not None:
        return dict(
            verified=True,
            panel_sha256=digest,
            finished=result["finished"],
            conflict=result["conflict"],
        )
    return result
