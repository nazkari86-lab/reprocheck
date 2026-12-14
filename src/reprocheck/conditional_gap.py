"""Exact model-conditional odds bounds for a single absolute score-gap claim."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from math import comb
from pathlib import Path
import re

from .public_review import encode, read_object, require
from .review_draw import _digest

Vector = tuple[int, ...]


def subset_sums(v: Vector) -> list[int]:
    out = [0]
    for x in v:
        out += [y + x for y in out]
    return out


@dataclass(frozen=True)
class Corner:
    fixed_first: int
    upper_priors: int
    zero: Vector
    one: Vector


def corners(d: int, known: int, levels: Vector, prior: int = 3) -> list[Corner]:
    """Enumerate extreme priors on unknown disagreements except the target."""
    if not d:
        return []
    s = min(known, d - 1)
    n = d - 1 - s
    result = []
    for u in range(n + 1):
        # Product (b+x)^(n-u) (1+bx)^u, b=prior-1. Cancel prior^n.
        w = [1]
        for i in range(n):
            a, b = (1, prior - 1) if i < u else (prior - 1, 1)
            w = [a * x + b * y for x, y in zip(w + [0], [0] + w, strict=True)]
        for j in range(s + 1):
            # Complementing the entire key reverses the ratio.
            if (j, u) > (s - j, n - u):
                continue
            columns = []
            for bit in (0, 1):
                counts = [0] * (d + 1)
                for t, mass in enumerate(w):
                    counts[abs(2 * (t + j + bit) - d)] += mass
                columns.append(tuple(counts[g] for g in levels))
            result.append(Corner(j, u, *columns))
    return result


@dataclass(frozen=True)
class Rule:
    d: int
    known: int
    minimum: int
    factor: Fraction
    levels: Vector
    choices: dict[str, int]
    weights: Vector
    cases: tuple[Corner, ...]
    prior: int = 3

    def gaps(self, method: str) -> list[int]:
        return [g for j, g in enumerate(self.levels) if (self.choices[method] >> j) & 1]

    def report(self, method: str) -> dict:
        hits = self.gaps(method)
        active = [j for j, g in enumerate(self.levels) if g in hits]
        weight = sum(self.weights[j] for j in active)
        top, bottom = 1, 1
        witness = None
        total = self.prior ** max(0, self.d - 1 - self.known)
        for c in self.cases:
            a, b = (sum(v[i] for i in active) for v in (c.zero, c.one))
            for bit, x, y in [(True, a, b), (False, total - a, total - b)]:
                high, low = max(x, y), min(x, y)
                if high * bottom > low * top:
                    top, bottom = high, low
                    witness = dict(
                        known_favor_first=c.fixed_first,
                        other_upper_priors=c.upper_priors,
                        issued=bit,
                        likelihood_numerators=[x, y],
                        denominator=total,
                    )
        return dict(
            gaps=hits,
            fair_keys=weight,
            fair_probability=str(Fraction(weight, 2**self.d)),
            worst_odds_factor=str(Fraction(top, bottom)) if bottom else "infinite",
            admissible=top * self.factor.denominator <= bottom * self.factor.numerator,
            example=witness,
        )


@lru_cache(maxsize=128, typed=True)
def plan(
    d: int, known: int = 1, minimum: int = 2, factor: Fraction = Fraction(5, 4), prior: int = 3
) -> Rule:
    require(type(prior) is int and prior in (3, 6, 10), "expected prior denominator 3, 6 or 10")
    require(type(d) is int and 0 <= d <= 32, "expected 0 to 32 disagreements")
    require(type(known) is int and 0 <= known <= 32, "expected 0 to 32 known answers")
    require(type(minimum) is int and 1 <= minimum <= 32, "expected a minimum gap of 1 to 32")
    require(factor >= 1, "odds factor must be at least one")
    levels = tuple(g for g in range(d % 2, d + 1, 2) if g >= minimum)
    weights = tuple(2 * comb(d, (d - g) // 2) for g in levels)
    cases = tuple(corners(d, known, levels, prior))
    p, q = factor.numerator, factor.denominator
    # Each possible outcome requires p*a >= q*b and p*b >= q*a.
    # The complement of the positive message gives the upper bound.
    limit = (p - q) * prior ** max(0, d - 1 - known)
    split = len(levels) // 2
    test = []
    for c in cases:
        for a, b in [(c.zero, c.one), (c.one, c.zero)]:
            coeff = tuple(p * x - q * y for x, y in zip(a, b, strict=True))
            test.append((subset_sums(coeff[:split]), subset_sums(coeff[split:])))

    def allowed(m: int) -> bool:
        low, high = m & ((1 << split) - 1), m >> split
        return all(0 <= x[low] + y[high] <= limit for x, y in test)

    def modular(k: int) -> int:
        bad = {t % k for t in range(d + 1) if abs(2 * t - d) < minimum}
        mask = sum(1 << j for j, g in enumerate(levels) if ((d - g) // 2) % k not in bad)
        return mask if allowed(mask) else 0

    mass = subset_sums(weights)

    def objective(m: int) -> tuple[int, int]:
        return -mass[m], m

    optimum = next(m for m in sorted(range(len(mass)), key=objective) if allowed(m))
    choices = dict(
        silent=0,
        direct=len(mass) - 1,
        parity=modular(2),
        modular=min((modular(k) for k in range(2, max(2, d) + 1)), key=objective),
        optimal=optimum,
    )
    return Rule(d, known, minimum, factor, levels, choices, weights, cases, prior)


def inspect_gap(
    path: Path,
    pin: str | None,
    known: int,
    minimum: int,
    multiplier: str,
    release: Path | None,
    check: Path | None,
    private_coin: str | None = None,
    prior: int | None = None,
    whole: str | None = None,
) -> dict:
    require(
        re.fullmatch(r"[1-9][0-9]{0,5}(?:/[1-9][0-9]{0,5})?", multiplier) is not None,
        "expected a positive integer or fraction like 5/4",
    )
    factor = Fraction(multiplier)
    raw = path.read_bytes()
    require(len(raw) <= 262144, "public panel too large")
    digest = _digest(raw)
    require(pin is None or pin == digest, "public inputs changed")
    try:
        obj = read_object(raw, {"models", "rows"})
        names, rows = obj["models"], obj["rows"]
        require(
            type(names) is list
            and len(names) == 2
            and all(type(s) is str and s.strip() == s and 1 <= len(s) <= 80 for s in names)
            and names[0] != names[1],
            "expected two distinct model names",
        )
        require(
            type(rows) is list
            and 1 <= len(rows) <= 20000
            and all(type(r) is str and r in ("00", "01", "10", "11") for r in rows),
            "expected 1 to 20000 binary prediction pairs",
        )
        if whole is not None:
            from .whole_test import whole_test

            require(
                private_coin is None
                and prior is None
                and (known, minimum, factor) == (1, 2, Fraction(5, 4)),
                "whole-test settings fix the prior, policy, known=1, min-gap=2 and factor=5/4",
            )
            return whole_test(names, rows, digest, whole, release, check)
        prior = 3 if prior is None else prior
        d = sum(r in ("01", "10") for r in rows)
        rule = plan(d, known, minimum, factor, prior)
        allowed = rule.gaps("optimal")
        common = dict(
            schema="reprocheck.gap.v1",
            panel_sha256=digest,
            known=known,
            min_gap=minimum,
            odds_factor=str(factor),
        )
        if prior != 3:
            common.update(schema="reprocheck.gap.box.v1", prior_denominator=prior)
        channel = None
        if private_coin is not None:
            from .private_coin import optimize

            require(
                (known, minimum, factor) == (1, 2, Fraction(5, 4)),
                "private coin requires known=1, min-gap=2, factor=5/4",
            )
            channel = optimize(d, private_coin, prior)
            common.update(schema="reprocheck.gap.coin.v1", policy=private_coin)
        if release is not None:
            labels = read_object(release.read_bytes(), {"labels"})["labels"]
            require(
                type(labels) is str and len(labels) == len(rows) and set(labels) <= set("01"),
                "invalid private labels",
            )
            diff = sum((r[0] == y) - (r[1] == y) for r, y in zip(rows, labels, strict=True))
            bit = channel.sample(abs(diff)) if channel else abs(diff) in allowed
            return {**common, "certified": bit}
        if check is not None:
            msg = read_object(check.read_bytes(), set(common) | {"certified"})
            # For these symmetric rules a small enough gap always gives no
            # claim, unless every attainable gap is certified with certainty.
            probs = [
                channel.probabilities[g] if channel else Fraction(int(g in allowed))
                for g in range(d % 2, d + 1, 2)
            ]
            possible = {
                encode({**common, "certified": bit})
                for bit, ok in [(False, min(probs) < 1), (True, max(probs) > 0)]
                if ok
            }
            require(encode(msg) in possible, "unreachable gap report")
            return {
                **common,
                "allowed": True,
                "scope": "Reachability only. No authentication of labels or scores.",
            }
        if channel:
            return {
                **common,
                "models": names,
                "rows": len(rows),
                "disagreements": d,
                "deterministic": rule.report("optimal"),
                "channel": channel.report(),
                "scope": f"One Boolean only. Keep the draw private. Never reroll, disclose the draw or publish a second message. Uniform-key optimum with independent priors in [1/{prior},{prior - 1}/{prior}]. No proof of honest sampling.",
            }
        return {
            **common,
            "models": names,
            "rows": len(rows),
            "disagreements": d,
            "methods": {k: rule.report(k) for k in rule.choices},
            "scope": f"One precommitted bit. True certifies the minimum absolute hit difference. False is inconclusive. Independent binary truths with each probability between 1/{prior} and {prior - 1}/{prior} before observing up to the stated number of exact labels. No repeated releases or other side information.",
        }
    except RecursionError as exc:
        raise ValueError("excessive nesting") from exc
