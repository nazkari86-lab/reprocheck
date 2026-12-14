"""Audit a data-dependent leaderboard length including the decision to stop."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
from math import comb
from pathlib import Path

from .public_review import encode, read_object, require
from .release_planner import PRIORS, build_channel, event_of
from .review_draw import _digest

Order = tuple[int, ...]
Node = tuple[int, Order]
# For each prior retain integer total mass followed by masses for Y_i=1.
Mass = tuple[tuple[int, ...], ...]
POLICIES = ("silence", "full", "fixed", "local", "tree")
MAX_BYTES = 65536


def clip(order: Order, depth: int) -> Node:
    return depth, tuple(min(r, depth) for r in order)


def pairs(node: Node) -> int:
    depth, visible = node
    return comb(len(visible), 2) - comb(visible.count(depth), 2)


def combine(groups: list[Mass]) -> Mass:
    return tuple(
        tuple(map(sum, zip(*vectors, strict=True))) for vectors in zip(*groups, strict=True)
    )


def violations(base: Mass, counts: Mass, half: bool) -> list[int]:
    """Row indices whose two labels fail the selected condition in either prior."""
    bad = set()
    for prior, current in zip(base, counts, strict=True):
        total, mass = prior[0], current[0]
        for i, (p, q) in enumerate(zip(prior[1:], current[1:], strict=True)):
            if not 0 < q < mass or (
                half and (2 * q * total < p * mass or 2 * (mass - q) * total < (total - p) * mass)
            ):
                bad.add(i)
    return sorted(bad)


def channel(rows: list[str]) -> dict[Order, Mass]:
    require(type(rows) is list and 1 <= len(rows) <= 64, "expected 1 to 64 public rows")
    require(type(rows[0]) is str and 2 <= len(rows[0]) <= 5, "expected 2 to 5 models")
    m = len(rows[0])
    require(
        all(type(r) is str and len(r) == m and set(r) <= set("01") for r in rows),
        "all predictions must be binary strings of equal length",
    )
    # The existing counter accepts two non-old labels. A dummy third class
    # is never predicted and both score vectors represent the very same order.
    c = build_channel(
        dict(
            classes=3,
            models=list(map(str, range(m))),
            fixed=[[0] * m] * 2,
            rows=[[str(i), 2, list(map(int, row))] for i, row in enumerate(rows)],
        )
    )
    out: dict[Order, list[tuple[int, ...]]] = defaultdict(list)
    for p, prior in enumerate(PRIORS):
        bins = c.tables[prior]
        # Reinsert factors from unanimous rows, inert for ranking but needed
        # for the vote baseline. Normalize back to integer key weights.
        scale, rem = divmod((m + 2 if p else 2) ** len(rows), sum(x[0] for x in bins.values()))
        require(not rem, "inexact channel scale")
        for (order, b), row in sorted(bins.items()):
            require(order == b, "unexpected second order")
            weights = [scale * row[0]]
            for t, flip, left, right in c.layout:
                if t < 0:
                    hit = weights[0] * right // (left + right) if p else weights[0] // 2
                else:
                    hit = scale * row[t + 1]
                    if flip:
                        hit = weights[0] - hit
                weights.append(hit)
            out[order].append(tuple(weights))
    return {o: tuple(masses) for o, masses in out.items()}


@dataclass
class Result:
    route: dict[Order, Node]
    groups: dict[Node, Mass]
    failed: dict[Node, list[int]]

    def summary(self) -> dict:
        result: dict = {
            "outputs": len(self.groups),
            "violating_outputs": sum(bool(v) for v in self.failed.values()),
            "max_violating_rows": max(map(len, self.failed.values())),
        }
        for j, p in enumerate(PRIORS):
            total = sum(x[j][0] for x in self.groups.values())
            bad = sum(x[j][0] for node, x in self.groups.items() if self.failed[node])
            useful = sum(pairs(node) * x[j][0] for node, x in self.groups.items())
            result[p] = dict(
                violation_mass=str(Fraction(bad, total)),
                expected_pairs=str(Fraction(useful, total)),
            )
        return result


def policies(events: dict[Order, Mass], half: bool) -> dict[str, Result]:
    """Regroup every policy by *actual transcript*, including its length."""
    m = len(next(iter(events)))
    parts: dict[Node, list[Mass]] = defaultdict(list)
    for order, masses in events.items():
        for k in range(m):
            parts[clip(order, k)].append(masses)
    bins = {node: combine(xs) for node, xs in parts.items()}
    base = bins[clip(next(iter(events)), 0)]
    failed = {node: violations(base, mass, half) for node, mass in bins.items()}
    unsafe = set()
    blocked = set()
    for (k, vis), bad in failed.items():
        if bad:
            unsafe.add(k)
            blocked.add(clip(vis, k - 1))
    fixed = max(k for k in range(m) if k not in unsafe)
    routes: dict[str, dict[Order, Node]] = {p: {} for p in POLICIES}
    for o in events:
        local = max(k for k in range(m) if not failed[clip(o, k)])
        depth = 0
        while depth < m - 1 and clip(o, depth) not in blocked:
            depth += 1
        require(depth >= fixed, "tree shorter than feasible fixed cut")
        for p, k in zip(POLICIES, (0, m - 1, fixed, local, depth), strict=True):
            routes[p][o] = clip(o, k)
    results = {}
    for p, route in routes.items():
        landed: dict[Node, list[Mass]] = defaultdict(list)
        for o, node in route.items():
            landed[node].append(events[o])
        actual = {node: combine(xs) for node, xs in landed.items()}
        failures = {node: violations(base, mass, half) for node, mass in actual.items()}
        if p in ("tree", "fixed", "silence"):
            require(
                all(not failures[n] and v == bins[n] for n, v in actual.items()),
                "stopping decision changed an accepted group",
            )
        results[p] = Result(route, actual, failures)
    return results


def pooled(events: dict[Order, Mass], half: bool) -> Result:
    """Maximize vote-weighted explicit comparisons with one-child lookahead.

    A node may hide a subset of whole children behind a shared stop output.
    It may never move just some descendants of a child into this output.
    """
    m = len(next(iter(events)))
    require(m <= 4 or not half, "half pooling supports at most four models")
    base = combine(list(events.values()))
    choices: dict[Node, set[Node]] = {}

    def solve(prefix: Node, orders: list[Order]) -> int:
        depth, _ = prefix
        value = pairs(prefix)
        if depth == m - 1:
            return sum(events[o][1][0] for o in orders) * value
        branches: dict[Node, list[Order]] = defaultdict(list)
        for o in orders:
            branches[clip(o, depth + 1)].append(o)
        mass = {child: combine([events[o] for o in branch]) for child, branch in branches.items()}
        # If a cylinder fails, no partition of that cylinder can pass
        # everywhere. All its keys must land at this parent together.
        stop = {c for c, v in mass.items() if violations(base, v, half)}
        price = {}
        for c in sorted(set(mass) - stop):
            price[c] = solve(c, branches[c]) - value * mass[c][1][0]
        if stop:
            mandatory = combine([mass[c] for c in stop])
            if violations(base, mandatory, half):
                if not half:
                    # Any passing child supplies both alternatives.
                    stop.add(min(price, key=lambda c: (price[c], c)))
                else:
                    # At most 15 siblings, and at least one is mandatory.
                    # Taking all siblings reproduces the passing parent.
                    best = (sum(price.values()), len(price), tuple(price))
                    for size in range(1, len(price)):
                        for subset in combinations(price, size):
                            key = (sum(price[c] for c in subset), size, subset)
                            if key < best and not violations(
                                base, combine([mandatory] + [mass[c] for c in subset]), True
                            ):
                                best = key
                    stop.update(best[2])
        choices[prefix] = stop
        return value * sum(x[1][0] for x in mass.values()) + sum(
            cost for c, cost in price.items() if c not in stop
        )

    root = clip(next(iter(events)), 0)
    optimum = solve(root, list(events))
    route = {}
    landing: dict[Node, list[Mass]] = defaultdict(list)
    for order, v in events.items():
        node = root
        for k in range(1, m):
            child = clip(order, k)
            if child in choices[node]:
                break
            node = child
        route[order] = node
        landing[node].append(v)
    actual = {node: combine(xs) for node, xs in landing.items()}
    failed = {node: violations(base, x, half) for node, x in actual.items()}
    require(not any(failed.values()), "invalid stop group")
    require(sum(pairs(n) * x[1][0] for n, x in actual.items()) == optimum, "objective mismatch")
    return Result(route, actual, failed)


def inspect_stop(
    path: Path,
    pin: str | None,
    half: bool,
    release: Path | None,
    check: Path | None,
    pool: bool = False,
    max_gain: int | None = None,
    also_uniform: bool = False,
    ties_only: bool = False,
) -> dict:
    require(
        not ties_only or (max_gain is not None and not pool),
        "--ties-only requires --max-gain and cannot use --pool",
    )
    require(not also_uniform or max_gain is not None, "--also-uniform requires --max-gain")
    raw = path.read_bytes()
    require(len(raw) <= MAX_BYTES, "panel too large")
    digest = _digest(raw)
    require(pin is None or pin == digest, "public inputs changed")
    try:
        obj = read_object(raw, {"models", "rows"})
        rows = obj["rows"]
        if max_gain is not None and isinstance(rows, list) and rows and isinstance(rows[0], str):
            require(
                len(rows) <= 32 and len(rows[0]) <= 4,
                "gain cap supports at most 4 models and 32 rows",
            )
        events = channel(rows)
        models = obj["models"]
        m = len(rows[0])
        require(
            type(models) is list
            and len(models) == m
            and all(type(v) is str and v.strip() == v and 1 <= len(v) <= 80 for v in models)
            and len(set(models)) == m,
            "invalid model names",
        )
        if ties_only and max_gain is not None:
            from .hit_ceiling import Ceiling

            audit = Ceiling(rows, events, True)
            questions, bins = audit.questions(max_gain, half)
            header = dict(
                panel_sha256=digest,
                policy="ties-only",
                rule="half" if half else "support",
                max_gain=max_gain,
                observer="votes-and-uniform-map-coupled-v1",
                pairs=[list(pair) for pair in questions],
            )
            if release is not None:
                ranks_private = private_order(release, rows)
                answers = [int(ranks_private[i] == ranks_private[j]) for i, j in questions]
                return {**header, "equal": answers}
            if check is not None:
                data = read_object(check.read_bytes(), set(header) | {"equal"})
                require(
                    encode(data) in {encode({**header, "equal": list(v)}) for v in bins},
                    "impossible equality report",
                )
                return {
                    **header,
                    "allowed": True,
                    "scope": "Possible output only. No authentication of scores or labels.",
                }
            return {
                **header,
                "models": models,
                "items": len(rows),
                "possible_orders": len(events),
                "outputs": [
                    dict(
                        equal=list(v),
                        keys=str(audit.group(g)[0][0]),
                        worst_extra_hits=audit.worst(g, audit.group(g)),
                    )
                    for v, g in sorted(bins.items())
                ],
                "uniform_sensitivity": 0,
                "scope": "One joint release of score equality bits for zero-based model pairs. 1 means tied, 0 means unequal with direction hidden. Gain limit covers smoothed vote MAP and uniform MAP with coupled per-row ties only. No repeated disclosures or auxiliary facts.",
            }
        plans = policies(events, half)
        if pool or max_gain is not None:
            plans["pool"] = pooled(events, half)
        policy = "pool" if pool else "tree"
        observer = None
        if max_gain is not None:
            from .hit_ceiling import Ceiling

            observer = Ceiling(rows, events, also_uniform)
            policy = "capped"
            plans[policy] = observer.optimize(max_gain, half)
            plans["fixed_capped"] = observer.fixed(max_gain, half)
        tree = plans[policy]
        common: dict = {
            "panel_sha256": digest,
            "rule": "half" if half else "support",
            "policy": policy,
        }
        if observer is not None:
            common.update(
                max_gain=max_gain,
                observer="votes-and-uniform-map-coupled-v1"
                if also_uniform
                else "votes-map-coupled-v1",
            )
        if release is not None:
            order = private_order(release, rows)
            k, ranks = tree.route[order]
            # No private order, key, score, or hash thereof in the output.
            return {**common, "depth": k, "ranks": list(ranks)}
        if check is not None:
            data = read_object(check.read_bytes(), set(common) | {"depth", "ranks"})
            allowed = {encode({**common, "depth": k, "ranks": list(v)}) for k, v in tree.groups}
            require(encode(data) in allowed, "output not permitted by this tree")
            return {
                **common,
                "allowed": True,
                "scope": "Reachable tree leaf only. Actual labels and model performance not authenticated.",
            }
        details = {}
        limits = {}
        if observer is not None:
            limits = observer.bounds(tree)
            details = {
                "worst_extra_hits": {p: max(observer.bounds(x).values()) for p, x in plans.items()},
                "uniform_sensitivity": max(observer.bounds(tree, 0).values()),
                "gain_scope": "Per panel for marginal MAP before and after release under independent smoothed votes. All keys and per-item tie choices, unchanged ties coupled. "
                + (
                    "The same limit holds separately for uniform MAP."
                    if also_uniform
                    else "Uniform MAP is a separate diagnostic outside this limit."
                ),
            }
        return {
            **common,
            **details,
            "models": models,
            "items": len(rows),
            "possible_orders": len(events),
            "policies": {p: x.summary() for p, x in plans.items()},
            "outputs": [
                {
                    "depth": k,
                    "ranks": list(v),
                    "keys": str(x[0][0]),
                    **({"worst_extra_hits": limits[k, v]} if limits else {}),
                }
                for (k, v), x in sorted(tree.groups.items())
            ],
            "scope": "One release with known binary predictions. Rank equals the number of better models, clipped at depth. Equal to depth means hidden. No guarantee for auxiliary information or repeat releases.",
        }
    except RecursionError as exc:
        raise ValueError("excessive nesting") from exc


def private_order(path: Path, rows: list[str]) -> Order:
    key = read_object(path.read_bytes(), {"labels"})["labels"]
    require(
        type(key) is str and len(key) == len(rows) and set(key) <= set("01"),
        "invalid private labels",
    )
    hits = [
        sum(row[j] == bit for row, bit in zip(rows, key, strict=True)) for j in range(len(rows[0]))
    ]
    return event_of(hits, hits)[0]
