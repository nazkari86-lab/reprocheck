"""A two-order leaderboard over every real decisive weight in [1,3]."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from fractions import Fraction
from functools import cmp_to_key, lru_cache
from hashlib import sha256
from itertools import combinations
from math import gcd, isqrt
from pathlib import Path

from .public_review import encode, require
from .swap import audit as audit_swap
from .swap import FIELDS, Panel, validate, valid_rows
from .translations import _read

SCHEMA = "reprocheck.weight.v1"
OLD_LOG = {"schema", "panel_sha256", "policy", "replies"}
LOG = OLD_LOG | {"prior"}
Quad = tuple[int, int, int]
Curve = tuple[int, int, int, int]  # (p*w+q)/(r*w+s), twice the score
Bounds = tuple[Curve, Curve]


@dataclass(frozen=True)
class Point:
    """(b + branch * sqrt(discriminant)) / d, from a primitive polynomial."""

    b: int
    d: int = 1
    discriminant: int = 0
    branch: int = 0

    def floor(self, bits: int) -> int:
        # A nonsquare radical scaled by 2**bits has nonzero fractional part.
        z = self.b << bits
        if self.branch:
            z += self.branch * isqrt(self.discriminant << (2 * bits)) - (self.branch < 0)
        return z // self.d

    def __lt__(self, other: Point) -> bool:
        if self == other:
            return False
        bits = 16
        while True:
            left, right = self.floor(bits), other.floor(bits)
            if left != right:
                return left < right
            bits *= 2

    def text(self) -> str:
        if not self.branch:
            return str(Fraction(self.b, self.d))
        op = "+" if self.branch == 1 else "-"
        return f"({self.b}{op}sqrt({self.discriminant}))/{self.d}"

    def sign(self, p: Quad) -> int:
        a, b, c = p
        x, y, r = self.b, self.d, self.discriminant
        u = a * (x * x + r) + b * x * y + c * y * y
        v = self.branch * (2 * a * x + b * y)
        if not v or (u and (u > 0) == (v > 0)):
            return (u > 0) - (u < 0)
        if u * u > r * v * v:
            return (u > 0) - (u < 0)
        return (v > 0) - (v < 0)


ONE = Point(1)
THREE = Point(3)


def rational(q: Fraction) -> Point:
    return Point(q.numerator, q.denominator)


def between(x: Point, y: Point) -> Point:
    bits = 4
    while True:
        start = x.floor(bits) + 1
        if start < y.floor(bits):
            return rational(Fraction((start + y.floor(bits)) // 2, 1 << bits))
        bits *= 2


@lru_cache(maxsize=65536)
def roots(poly: Quad) -> tuple[Point, ...]:
    """All roots in the closed range. Identical functions need no cut."""
    a, b, c = poly
    if not a:
        if not b:
            return ()
        candidates = (rational(Fraction(-c, b)),)
    else:
        common = gcd(a, b, c) * (1 if a > 0 else -1)
        a, b, c = a // common, b // common, c // common
        delta = b * b - 4 * a * c
        if delta < 0:
            return ()
        d = isqrt(delta)
        if d * d == delta:
            candidates = tuple(rational(Fraction(-b + t, 2 * a)) for t in sorted({d, -d}))
        else:
            candidates = tuple(Point(-b, 2 * a, delta, side) for side in (-1, 1))
    return tuple(x for x in candidates if not x < ONE and not THREE < x)


def difference(x: Curve, y: Curve) -> Quad:
    a, b, c, d = x
    e, f, g, h = y
    return a * g - e * c, a * h + b * g - e * d - f * c, b * h - f * d


def bounds(text: str) -> Bounds:
    """Question marks are as yet unopened reverse games."""
    h = text.count("?")
    a, b = 2 * text.count("4"), text.count("2") + 2 * text.count("3")
    c = text.count("0") + text.count("4") + h
    d = len(text) - c
    return (a, b, c, d), (a + 2 * h, b, c, d)


def order(rows: dict[str, Curve], k: int, x: Point) -> list[list[str]]:
    def compare(i: str, j: str) -> int:
        return x.sign(difference(rows[j], rows[i]))

    names = sorted(sorted(rows), key=cmp_to_key(compare))
    tiers: list[list[str]] = []
    for i, m in enumerate(names):
        if not i or compare(names[i - 1], m):
            if i >= k:
                break
            tiers.append([])
        tiers[-1].append(m)
    return tiers


def diagram(rows: dict[str, Curve], k: int) -> list[Panel]:
    points = {ONE, THREE}
    for a, b in combinations(rows.values(), 2):
        points.update(roots(difference(a, b)))
    events = []
    cuts = sorted(points)
    prev = None
    for i, x in enumerate(cuts):
        at = order(rows, k, x)
        after = order(rows, k, between(x, cuts[i + 1])) if i + 1 < len(cuts) else None
        if prev != at or at != after:
            events.append(dict(weight=x.text(), at=at, after=after))
        prev = after
    return events


def blockers(m: str, rows: dict[str, Bounds]) -> list[tuple[Quad, Quad]]:
    lo, hi = rows[m]
    return [
        (difference(other[0], hi), difference(lo, other[1]))
        for key, other in rows.items()
        if key != m
    ]


def relevant(x: Point, pairs: list[tuple[Quad, Quad]], k: int) -> bool:
    above = 0
    overlap = False
    for a, b in pairs:
        if x.sign(a) > 0:
            above += 1
            if above >= k:
                return False
        elif not overlap and x.sign(b) <= 0:
            overlap = True
    return overlap


def find_weight(m: str, rows: dict[str, Bounds], k: int, previous: Point = THREE) -> Point | None:
    """Relevance uses only closed inequalities, so it suffices to check event points."""
    if rows[m][0] == rows[m][1]:
        return None
    pairs = blockers(m, rows)
    if relevant(previous, pairs, k):
        return previous
    # Relevance may occur only at a single weight. Keep repeated roots.
    seen = {previous}

    def events() -> Iterable[Point]:
        yield THREE
        yield ONE
        for a, b in pairs:
            yield from roots(a)
            yield from roots(b)

    for x in events():
        if x not in seen:
            if relevant(x, pairs, k):
                return x
            seen.add(x)
    return None


def alternative(rows: dict[str, Bounds], k: int, x: Point) -> Panel:
    low = {m: v[0] for m, v in rows.items()}
    normal = order(low, k, x)
    for m in sorted(rows):
        if rows[m][0] == rows[m][1]:
            continue
        high = order({**low, m: rows[m][1]}, k, x)
        if high != normal:
            return dict(weight=x.text(), all_loss=normal, raise_to_win=m, alternative=high)
    raise AssertionError("a relevant row implies two feasible orders")


def certificate(panel: Panel, mask: dict[str, str]) -> Panel:
    validate(panel)
    first = panel["first"]
    n = len(panel["uids"])
    k = panel["top"]
    require(
        type(mask) is dict
        and set(mask) == set(first)
        and all(type(s) is str and len(s) == n and set(s) <= set("01234?") for s in mask.values()),
        "invalid reverse mask",
    )
    rows = {m: bounds(first[m] + mask[m]) for m in first}
    for m in sorted(rows):
        x = find_weight(m, rows, k)
        if x is not None:
            return dict(finished=False, witness=alternative(rows, k, x), events=[])
    return dict(finished=True, witness=None, events=diagram({m: v[0] for m, v in rows.items()}, k))


def schedule(
    panel: Panel,
    policy: str,
    ask: Callable[[str, int], str | None],
    known: dict[tuple[str, int], str] | None = None,
) -> Panel:
    validate(panel)
    require(policy in ("loss", "neutral"), "select loss or neutral")
    k = panel["top"]
    first: dict[str, str] = panel["first"]
    uids = panel["uids"]
    n = len(uids)
    seen = {} if known is None else known
    rows = {
        m: bounds(s + "".join(seen.get((m, i), "?") for i in range(n))) for m, s in first.items()
    }

    def priority(m: str) -> tuple[Fraction, str]:
        a, b, c, d = bounds(first[m])[0]
        return -Fraction(3 * a + b, 3 * c + d), m

    uid_order = sorted(range(n), key=lambda i: sha256(uids[i].encode()).digest())
    count = 0
    for m in sorted(first, key=priority):
        seq = sorted(uid_order, key=first[m].__getitem__) if policy == "loss" else uid_order
        x = THREE
        for i in seq:
            if (m, i) in seen:
                continue
            witness = find_weight(m, rows, k, x)
            if witness is None:
                break
            x = witness
            value = ask(m, i)
            if value is None:
                return dict(
                    finished=False,
                    next=dict(model=m, uid=uids[i]),
                    reverse_calls=count,
                    witness=alternative(rows, k, x),
                    events=[],
                )
            require(
                type(value) is str and len(value) == 1 and value in "01234", "invalid weight reply"
            )
            a, b, c, d = rows[m][0]
            a += 2 * (value == "4")
            b += int(value) - 1 if value in "123" else 0
            weak = int(value in "123")
            c -= weak
            d += weak
            rows[m] = ((a, b, c, d), (a + rows[m][1][0] - rows[m][0][0] - 2, b, c, d))
            count += 1
    return dict(
        finished=True,
        next=None,
        reverse_calls=count,
        witness=None,
        events=diagram({m: v[0] for m, v in rows.items()}, k),
    )


def audit(
    panel: Panel,
    policy: str = "loss",
    *,
    reverse: Panel | None = None,
    session: Panel | None = None,
    reply: list[str] | None = None,
    prior: Panel | None = None,
) -> Panel:
    digest = validate(panel)
    require(prior is None or session is None, "resume the saved prior directly")
    if session is not None:
        require(type(session) is dict, "wrong weight session")
        prior = session.get("prior")
    receipt: Panel = dict(
        schema=SCHEMA, policy=policy, panel_sha256=digest, replies=[], prior=prior
    )
    if session is not None:
        require(
            type(session) is dict
            and set(session) == LOG
            and all(session[i] == receipt[i] for i in LOG - {"replies"})
            and type(session["replies"]) is list,
            "incompatible weight session",
        )
    supplied = list(session["replies"]) if session else []
    if reply is not None:
        supplied.append(reply)
    uids = panel["uids"]
    if reverse is not None:
        require(
            session is None
            and reply is None
            and type(reverse) is dict
            and set(reverse) == {"panel_sha256", "second"}
            and reverse["panel_sha256"] == digest
            and valid_rows(reverse["second"], len(uids))
            and set(reverse["second"]) == set(panel["first"]),
            "bad reverse table or mixed mode",
        )
    known: dict[tuple[str, int], str] = {}
    if prior is not None:
        if type(prior) is not dict or prior.get("policy") not in (
            "loss",
            "sided",
            "neutral",
            "peers",
        ):
            raise ValueError("unsupported prior")
        audit_swap(panel, prior["policy"], session=prior)
        positions = {name: i for i, name in enumerate(uids)}
        for m, j, code in prior["replies"]:
            i = positions[j]
            require(
                reverse is None or reverse["second"][m][i] == code, "prior contradicts reverse data"
            )
            known[m, i] = code
    replies = receipt["replies"]

    def ask(m: str, i: int) -> str | None:
        if reverse is not None:
            v = reverse["second"][m][i]
        elif len(replies) < len(supplied):
            row = supplied[len(replies)]
            if (
                type(row) is not list
                or len(row) != 3
                or row[:2] != [m, uids[i]]
                or type(row[2]) is not str
            ):
                raise ValueError("wrong cell or verdict")
            v = row[2]
        else:
            return None
        replies.append([m, uids[i], v])
        return v

    result = schedule(panel, policy, ask, known)
    require(len(supplied) <= len(replies), "extra answers after certificate")
    return dict(
        session=receipt,
        domain=[1, 3],
        previous_calls=len(known),
        total_calls=len(known) + len(replies),
        **result,
    )


def inspect_weight(
    path: Path,
    policy: str,
    expected: str | None,
    reverse: Path | None,
    session: Path | None,
    reply: list[str] | None,
    save: Path | None,
    check: Path | None,
    reuse: Path | None,
) -> Panel:
    result = audit(
        _read(path, FIELDS),
        policy,
        reverse=_read(reverse, {"panel_sha256", "second"}) if reverse else None,
        session=_read(session, LOG, 140000000) if session else None,
        prior=_read(reuse, OLD_LOG, 70000000) if reuse else None,
        reply=reply,
    )
    digest = result["session"]["panel_sha256"]
    require(expected is None or expected == digest, "panel hash mismatch")
    if check:
        require(
            encode(_read(check, set(result), 180000000)) == encode(result),
            "weight verification failed",
        )
    if save:
        with save.open("xb") as f:
            f.write(encode(result["session"]))
    if check:
        return dict(
            verified=True,
            panel_sha256=digest,
            finished=result["finished"],
            reverse_calls=result["reverse_calls"],
        )
    return result
