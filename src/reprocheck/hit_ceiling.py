"""Exact, realized change in marginal MAP hits after a single publication."""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations, product

from .public_review import require
from .stopping import Mass, Node, Order, Result, clip, combine, pairs, violations


def sign(v: int) -> int:
    return (v > 0) - (v < 0)


class Ceiling:
    """Attach exact extremal hit queries to the existing ranking channel.

    Complement each row and its target together so column zero predicts 0.
    All keys in a histogram induce the same order. Unanimous rows neither
    change this order nor change MAP action under either product prior.
    """

    def __init__(self, rows: list[str], events: dict[Order, Mass], both: bool = False):
        self.priors = (1, 0) if both else (1,)
        m = len(rows[0])
        require(m <= 4 and len(rows) <= 32, "gain cap supports at most 4 models and 32 rows")
        self.m = m
        self.events = events
        self.base = combine(list(events.values()))
        types: dict[Order, list[tuple[int, int]]] = defaultdict(list)
        for i, row in enumerate(rows, 1):
            v = tuple(int(x) ^ int(row[0]) for x in row)
            if any(v):
                types[v].append((i, 1 if row[0] == "0" else -1))
        self.reps = [xs[0] for xs in types.values()]
        self.sizes = tuple(len(xs) for xs in types.values())
        self.hist: dict[Order, list[Order]] = defaultdict(list)
        offsets = [tuple(j for j, v in enumerate(types) if v[i]) for i in range(m)]
        for counts in product(*(range(c + 1) for c in self.sizes)):
            # Score differences to model zero. A predicted 1 gains t and loses c-t.
            delta = [2 * x - n for x, n in zip(counts, self.sizes, strict=True)]
            hits = [sum(delta[j] for j in indices) for indices in offsets]
            order = tuple(sum(v > u for v in hits) for u in hits)
            self.hist[order].append(counts)
        require(self.hist.keys() == events.keys(), "histogram rank disagreement")
        self.cache: dict[tuple[Order, Order], int] = {}

    def worst(self, orders: list[Order], mass: Mass, prior: int = 1) -> int:
        """Tight upper bound over compatible keys and coupled per-row tie choices."""
        pre, post = self.base[prior], mass[prior]
        change = tuple(
            orient * (sign(2 * post[i] - post[0]) - sign(2 * pre[i] - pre[0]))
            for i, orient in self.reps
        )
        if not any(change):
            return 0
        # A move from 0 to 1 adds 2t-c. If one endpoint ties it can add t,
        # avoiding losses on zeros. Reverse moves exchange t and c-t.
        intercept = sum(
            c * {-2: 1, -1: 1, 0: 0, 1: 0, 2: -1}[d]
            for c, d in zip(self.sizes, change, strict=True)
        )
        for o in orders:
            if (o, change) not in self.cache:
                self.cache[o, change] = intercept + max(
                    sum(a * b for a, b in zip(t, change, strict=True)) for t in self.hist[o]
                )
        return max(self.cache[o, change] for o in orders)

    def bounds(self, plan: Result, prior: int = 1) -> dict[Node, int]:
        landed: dict[Node, list[Order]] = defaultdict(list)
        for o, node in plan.route.items():
            landed[node].append(o)
        return {n: self.worst(orders, plan.groups[n], prior) for n, orders in landed.items()}

    def group(self, orders: list[Order]) -> Mass:
        return combine([self.events[o] for o in orders])

    def questions(
        self, limit: int, half: bool = False
    ) -> tuple[tuple[Order, ...], dict[Order, list[Order]]]:
        """Largest fixed subset of nonconstant score equality questions."""
        require(type(limit) is int and 0 <= limit <= 32, "expected gain limit from 0 to 32")
        possible = [
            pair
            for pair in combinations(range(self.m), 2)
            if len({o[pair[0]] == o[pair[1]] for o in self.events}) == 2
        ]
        for size in reversed(range(len(possible) + 1)):
            for questions in combinations(possible, size):
                bins: dict[Order, list[Order]] = defaultdict(list)
                for o in self.events:
                    answer = tuple(int(o[i] == o[j]) for i, j in questions)
                    bins[answer].append(o)
                if all(self.allowed(g, limit, half) for g in bins.values()):
                    for g in bins.values():
                        fair = self.group(g)[0]
                        require(
                            all(2 * x == fair[0] for x in fair[1:]), "complement symmetry failed"
                        )
                    return questions, dict(bins)
        raise ValueError("no feasible questions")

    def allowed(self, orders: list[Order], limit: int, half: bool) -> bool:
        x = self.group(orders)
        return not violations(self.base, x, half) and all(
            self.worst(orders, x, p) <= limit for p in self.priors
        )

    def regroup(self, route: dict[Order, Node], half: bool) -> Result:
        bins: dict[Node, list[Order]] = defaultdict(list)
        for o, node in route.items():
            bins[node].append(o)
        actual = {n: self.group(orders) for n, orders in bins.items()}
        return Result(route, actual, {n: violations(self.base, x, half) for n, x in actual.items()})

    def fixed(self, limit: int, half: bool = False) -> Result:
        for depth in reversed(range(self.m)):
            plan = self.regroup({o: clip(o, depth) for o in self.events}, half)
            if not any(plan.failed.values()) and all(
                max(self.bounds(plan, p).values()) <= limit for p in self.priors
            ):
                return plan
        raise ValueError("no feasible depth")

    def optimize(self, limit: int, half: bool = False) -> Result:
        """Exact optimum within the whole-child class, even for nonconvex risk."""
        require(type(limit) is int and 0 <= limit <= 32, "expected gain limit from 0 to 32")
        choices: dict[Node, set[Node]] = {}

        def solve(prefix: Node, orders: list[Order]) -> int | None:
            k, _ = prefix
            value = pairs(prefix)
            weight = sum(self.events[o][1][0] for o in orders)
            if k == self.m - 1:
                return value * weight if self.allowed(orders, limit, half) else None
            branches: dict[Node, list[Order]] = defaultdict(list)
            for o in orders:
                branches[clip(o, k + 1)].append(o)
            mandatory = set()
            costs = {}
            # Failing to stop at a prefix does NOT rule out its refinements.
            for child, branch in sorted(branches.items()):
                best = solve(child, branch)
                if best is None:
                    mandatory.add(child)
                else:
                    costs[child] = best - value * sum(self.events[o][1][0] for o in branch)
            score = value * weight + sum(costs.values())
            if not mandatory:
                choices[prefix] = set()
                return score
            # Every additional hidden child sacrifices a nonnegative value.
            winner: tuple[int, int, tuple[Node, ...]] | None = None
            for size in range(len(costs) + 1):
                for subset in combinations(costs, size):
                    candidate = (sum(costs[n] for n in subset), size, subset)
                    if winner is not None and candidate >= winner:
                        continue
                    group = [o for n in mandatory.union(subset) for o in branches[n]]
                    if self.allowed(group, limit, half):
                        winner = candidate
                if winner is not None and winner[0] == 0:
                    break
            if winner is None:
                return None
            choices[prefix] = mandatory.union(winner[2])
            return score - winner[0]

        root = clip(next(iter(self.events)), 0)
        optimum = solve(root, list(self.events))
        route = {}
        for o in self.events:
            n = root
            for k in range(1, self.m):
                child = clip(o, k)
                if child in choices[n]:
                    break
                n = child
            route[o] = n
        result = self.regroup(route, half)
        require(not any(result.failed.values()), "unsupported transcript")
        for p in self.priors:
            require(max(self.bounds(result, p).values()) <= limit, "gain cap violated")
        require(
            sum(pairs(n) * x[1][0] for n, x in result.groups.items()) == optimum,
            "objective mismatch",
        )
        return result
