"""Plan two tied rank releases from public inputs, before observing their orders."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from itertools import product
from math import prod
from pathlib import Path

from .key_sets import Items, PANEL
from .order_overlap import _axes
from .public_review import read_object, require
from .review_draw import _digest

MAX_LAYER = 1_000_000
MAX_WORK = 12_000_000
MAX_CELLS = 36_000_000
MAX_OUTPUTS = 12_000
PRIORS = ("uniform", "votes")
Cuts = tuple[int, int]
Event = tuple[tuple[int, ...], tuple[int, ...]]
Term = tuple[int, int, int]
Bins = dict[Event, list[int]]


def _panels(data: dict) -> tuple[Items, Items]:
    require(
        type(data) is dict and set(data) == PANEL, "expected shared rows and two fixed vectors only"
    )
    scores = data["fixed"]
    require(isinstance(scores, list) and len(scores) == 2, "expected two fixed vectors")
    a, b = [Items.parse({**data, "fixed": v}) for v in scores]
    require(
        a.classes == 3 and len(a.names) <= 8 and len(a.ids) <= 256,
        "expected 3 classes, at most 8 models and at most 256 edits",
    )
    return a, b


def event_of(a: list[int], b: list[int]) -> Event:
    # Zero-based competition ranks. Clipping at k preserves all boundary ties.
    def positions(values: list[int]) -> tuple[int, ...]:
        indices = sorted(range(len(values)), key=values.__getitem__, reverse=True)
        ranks = [0] * len(values)
        for place, j in enumerate(indices):
            ranks[j] = (
                ranks[indices[place - 1]]
                if place and values[j] == values[indices[place - 1]]
                else place
            )
        return tuple(ranks)

    return positions(a), positions(b)


def prefix(event: Event, cuts: Cuts) -> Event:
    return tuple(min(x, cuts[0]) for x in event[0]), tuple(min(x, cuts[1]) for x in event[1])


def _product(start: int, terms: list[Term]) -> dict[int, int]:
    # Sparse product of a + b*z**s. Each axis has its own radix.
    hist = {start: 1}
    work = 1
    for s, a, b in terms:
        nxt = {}
        for i, value in hist.items():
            nxt[i] = nxt.get(i, 0) + a * value
            nxt[i + s] = nxt.get(i + s, 0) + b * value
        work += len(nxt)
        require(len(nxt) <= MAX_LAYER and work <= MAX_WORK, "planning state budget exceeded")
        hist = nxt
    require(sum(hist.values()) == prod(a + b for _, a, b in terms), "lost probability mass")
    return hist


def _outputs(
    states: list[int], sizes: list[int], offsets: list[int], a: Items, b: Items
) -> tuple[list[Event], list[int]]:
    lookup: dict[Event, int] = {}
    slots = []
    for state in states:
        diff = [0]
        for size, off in zip(sizes, offsets, strict=True):
            state, digit = divmod(state, size)
            diff.append(off + digit)
        rank = event_of(
            [x + y for x, y in zip(a.fixed, diff, strict=True)],
            [x + y for x, y in zip(b.fixed, diff, strict=True)],
        )
        slots.append(lookup.setdefault(rank, len(lookup)))
        require(len(lookup) <= MAX_OUTPUTS, "too many possible rankings")
    return list(lookup), slots


def _joint(
    states: list[int], slots: list[int], hist: dict[int, int], term: Term, n: int
) -> list[int]:
    # For one occurrence let P(z) = (a + b*z**s) Q(z).
    # In ascending order P[i] determines Q[i] from Q[i-s]. All factors
    # have positive coefficients, so Q's support is contained in P's.
    s, a, b = term
    quotient: dict[int, int] = {}
    hits = [0] * n
    for state, slot in zip(states, slots, strict=True):
        mass = b * quotient.get(state - s, 0)
        q, r = divmod(hist[state] - mass, a)
        if r or q < 0:
            raise ValueError("nonintegral marginal")
        if q:
            quotient[state] = q
        hits[slot] += mass
    require(sum(hits) == b * sum(quotient.values()), "marginal support mismatch")
    return hits


def _bins(
    states: list[int],
    slots: list[int],
    events: list[Event],
    hist: dict[int, int],
    terms: list[Term],
) -> Bins:
    totals = [0] * len(events)
    for state, slot in zip(states, slots, strict=True):
        totals[slot] += hist[state]
    cells = [[t] for t in totals]
    for term in terms:
        marginals = _joint(states, slots, hist, term, len(events))
        for row, value in zip(cells, marginals, strict=True):
            row.append(value)
    return dict(zip(events, cells, strict=True))


@dataclass
class Channel:
    models: int
    # For each edit store the oriented type, whether flipped, and vote weights
    # in the original (smaller, larger) order. Type -1 denotes an inert edit.
    layout: list[tuple[int, bool, int, int]]
    tables: dict[str, Bins]
    states: int

    def aggregate(self, prior: str, cuts: Cuts) -> Bins:
        require(
            prior in PRIORS
            and len(cuts) == 2
            and all(type(k) is int and 0 <= k < self.models for k in cuts),
            "unknown prior or invalid depth",
        )
        joint: Bins = {}
        for event, row in self.tables[prior].items():
            key = prefix(event, cuts)
            if key in joint:
                target = joint[key]
                for j, x in enumerate(row):
                    target[j] += x
            else:
                joint[key] = row.copy()
        return joint

    def marginals(self, prior: str, row: list[int]) -> list[Fraction]:
        out = []
        for j, flipped, a, b in self.layout:
            if j < 0:
                out.append(Fraction(1, 2) if prior == "uniform" else Fraction(b, a + b))
            else:
                z = Fraction(row[j + 1], row[0])
                out.append(1 - z if flipped else z)
        return out


def build_channel(data: dict) -> Channel:
    a, b = _panels(data)
    start, steps, sizes, offsets = _axes(a)
    layout = []
    types: dict[Term, int] = {}
    for step, old, pred in zip(steps, a.old, a.predictions, strict=True):
        left, right = [1 + pred.count(x) for x in range(3) if x != old]
        if step < 0:
            start += step
        term = (abs(step), right, left) if step < 0 else (step, left, right)
        i = types.setdefault(term, len(types)) if step else -1
        layout.append((i, step < 0, left, right))
    terms = list(types)
    freq = Counter(abs(s) for s in steps)
    active = sorted(
        (i for i, _, _, _ in layout if i >= 0), key=lambda i: (-freq[terms[i][0]], terms[i][0])
    )
    unit = [(s, 1, 1) for s, _, _ in terms]
    hist = _product(start, [unit[i] for i in active])
    require(len(hist) * len(terms) <= MAX_CELLS, "too many marginal states")
    states = sorted(hist)
    events, slots = _outputs(states, sizes, offsets, a, b)
    m = len(a.names)
    require(len(events) * (len(terms) + 1) * m * m <= MAX_CELLS, "planning output budget exceeded")
    uniform = _bins(states, slots, events, hist, unit)
    del hist
    votes = _product(start, [terms[i] for i in active])
    weighted = _bins(states, slots, events, votes, terms)
    return Channel(m, layout, {"uniform": uniform, "votes": weighted}, len(states))


def _measures(rows: Bins, multiplicity: list[int], baseline: Fraction) -> dict:
    total = correct = forced_mass = worst = 0
    witness = None
    for event, counts in rows.items():
        mass = counts[0]
        total += mass
        forced = 0
        for repeat, x in zip(multiplicity, counts[1:], strict=True):
            correct += repeat * max(x, mass - x)
            if x == 0 or x == mass:
                forced += repeat
        if forced:
            forced_mass += mass
            if forced > worst or (forced == worst and (witness is None or event < witness)):
                worst, witness = forced, event
    extra = Fraction(correct, total) - baseline
    require(extra >= 0, "negative ex ante gain")
    return {
        "extra": str(extra),
        "forced_probability": str(Fraction(forced_mass, total)),
        "max_forced": worst,
        "witness": list(map(list, witness)) if witness else None,
        "outcomes": len(rows),
    }


def assess(channel: Channel) -> list[dict]:
    m = channel.models
    repeats = Counter(i for i, _, _, _ in channel.layout if i >= 0)
    weights = [repeats[i] for i in range(len(repeats))]
    base = {}
    for prior in PRIORS:
        silent = next(iter(channel.aggregate(prior, (0, 0)).values()))
        base[prior] = sum(
            (
                n * Fraction(max(x, silent[0] - x), silent[0])
                for n, x in zip(weights, silent[1:], strict=True)
            ),
            Fraction(0),
        )
    options = []
    for a, b in product(range(m), repeat=2):
        both = [_measures(channel.aggregate(p, (a, b)), weights, base[p]) for p in PRIORS]
        first, second = both
        row: dict = {"cuts": [a, b], "relations": sum(k * (2 * m - k - 1) // 2 for k in (a, b))}
        for key in ("outcomes", "max_forced", "witness"):
            row[key] = first.pop(key)
            require(second.pop(key) == row[key], "support differs between positive priors")
        for name, item in zip(PRIORS, both, strict=True):
            row[name] = item
        options.append(row)
    return options


def choose(options: list[dict], budget: Fraction, limit: int) -> list[int]:
    require(budget >= 0 and type(limit) is int and limit >= 0, "negative or invalid risk limit")
    allowed = []
    for row in options:
        worse = max(Fraction(row[p]["extra"]) for p in PRIORS)
        if worse <= budget and row["max_forced"] <= limit:
            allowed.append((row["relations"], -worse, row["cuts"]))
    require(bool(allowed), "no admissible schedule")
    return max(allowed)[2]


def report(channel: Channel, milli: int = 1000, limit: int = 0) -> dict:
    require(type(milli) is int and milli >= 0, "invalid budget")
    budget = Fraction(milli, 1000)
    rows = assess(channel)
    return {
        "edits": len(channel.layout),
        "models": channel.models,
        "states": channel.states,
        "inert": sum(i < 0 for i, _, _, _ in channel.layout),
        "max_expected_extra": str(budget),
        "max_forced": limit,
        "recommended": choose(rows, budget, limit),
        "expected_only": choose(rows, budget, len(channel.layout)),
        "options": rows,
        "scope": "Before seeing the two rankings. Exact expected additional correct guesses under two product priors. Worst forced counts cover all possible outputs. Zero depth withholds the table. Other information or further releases can change the risk.",
    }


def inspect_plan(path: Path, pin: str | None, milli: int, limit: int) -> dict:
    raw = path.read_bytes()
    digest = _digest(raw)
    require(pin is None or digest == pin, "public inputs changed")
    require(milli >= 0 and limit >= 0, "negative risk budget")
    try:
        return {**report(build_channel(read_object(raw, PANEL)), milli, limit), "sha256": digest}
    except RecursionError as exc:
        raise ValueError("excessive nesting") from exc
