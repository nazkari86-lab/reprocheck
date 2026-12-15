"""Identify the ordered prefix of fixed two-order judgments, including cutoff ties."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import re
from typing import Any

from .public_review import encode, require
from .translations import _read

Panel = dict[str, Any]
FIELDS = {"uids", "first", "weight", "top"}
RECEIPT = {"schema", "panel_sha256", "policy", "replies"}
SCHEMA = "reprocheck.swap.v1"
POLICIES = ("sided", "neutral", "loss", "peers")
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.:+/-]{0,95}")
Bounds = tuple[Fraction, Fraction]


def score(code: str, w: int) -> tuple[int, int]:
    return ((0, 2 * w), (0, 2), (1, 2), (2, 2), (2 * w, 2 * w))[int(code)]


def valid_rows(rows: Any, n: int) -> bool:
    return (
        type(rows) is dict
        and 2 <= len(rows) <= 150
        and all(
            type(m) is str
            and ID.fullmatch(m)
            and type(s) is str
            and len(s) == n
            and not set(s) - set("01234")
            for m, s in rows.items()
        )
    )


def validate(panel: Panel) -> str:
    require(type(panel) is dict and set(panel) == FIELDS, "expected uids, first, top and weight")
    u = panel["uids"]
    require(
        type(u) is list
        and 1 <= len(u) <= 2000
        and all(type(s) is str and ID.fullmatch(s) for s in u)
        and len(set(u)) == len(u),
        "bad or repeated UID",
    )
    require(valid_rows(panel["first"], len(u)), "invalid models or first results")
    require(
        type(panel["weight"]) is int
        and panel["weight"] in (1, 3)
        and type(panel["top"]) is int
        and 1 <= panel["top"] <= len(panel["first"]),
        "use weight 1 or 3 and a valid top count",
    )
    return sha256(encode(panel)).hexdigest()


@dataclass
class Row:
    pts: int
    total: int
    left: int
    weight: int

    def bounds(self) -> Bounds:
        extra = 2 * self.weight * self.left
        return Fraction(self.pts, self.total + extra), Fraction(
            self.pts + extra, self.total + extra
        )

    def reveal(self, c: str) -> None:
        p, d = score(c, self.weight)
        self.pts += p
        self.total += d
        self.left -= 1


def start(s: str, w: int) -> Row:
    pts, total = 0, 0
    for c in s:
        p, d = score(c, w)
        pts += p
        total += d
    return Row(pts, total, len(s), w)


def prefix(values: dict[str, Fraction], top: int) -> list[list[str]]:
    groups: list[list[str]] = []
    last = None
    for i, m in enumerate(sorted(values, key=lambda m: (-values[m], m))):
        if last != values[m]:
            if i >= top:
                break
            groups.append([])
            last = values[m]
        groups[-1].append(m)
    return groups


def schedule(panel: Panel, policy: str, ask: Callable[[str, int], str | None]) -> Panel:
    """The callback is the sole source of reverse verdicts. None pauses the audit."""
    validate(panel)
    require(policy in POLICIES, "invalid swap policy")
    uids = panel["uids"]
    first: dict[str, str] = panel["first"]
    k = panel["top"]
    states = {m: start(s, panel["weight"]) for m, s in first.items()}
    pre = {m: Fraction(r.pts, r.total) for m, r in states.items()}
    order = sorted(pre, key=lambda m: (-pre[m], m))
    items = sorted(range(len(uids)), key=lambda i: (sha256(uids[i].encode()).digest(), i))
    if policy == "peers":
        # Stable sort. Within equal own outcomes the current model adds a constant.
        items.sort(key=lambda i: sum(int(row[i]) for row in first.values()))
    bounds = {m: r.bounds() for m, r in states.items()}
    asked = 0

    def report(nxt: Panel | None) -> Panel:
        return dict(
            next=nxt,
            finished=nxt is None,
            reverse_calls=asked,
            maximum=len(uids) * len(first),
            original=prefix(pre, k),
            tiers=prefix({m: b[0] for m, b in bounds.items()}, k) if nxt is None else [],
            intervals={m: [str(a), str(b)] for m, (a, b) in bounds.items()},
        )

    for index, m in enumerate(order):
        others = [b for name, b in bounds.items() if name != m]
        floor = (
            sorted((a for a, _ in others), reverse=True)[k - 1]
            if k <= len(others)
            else Fraction(-1)
        )
        viable = [(a, b) for a, b in others if b >= floor]
        seq = (
            items
            if policy == "neutral"
            else sorted(items, key=first[m].__getitem__, reverse=policy == "sided" and index < k)
        )
        for i in seq:
            low, high = bounds[m]
            # The kth lower bound never falls. Resolved comparisons cannot reopen.
            if high < floor or not any(low <= b and high >= a for a, b in viable):
                break
            code = ask(m, i)
            if code is None:
                return report(dict(model=m, uid=uids[i]))
            require(type(code) is str and len(code) == 1 and code in "01234", "invalid swap reply")
            states[m].reveal(code)
            bounds[m] = states[m].bounds()
            asked += 1
    return report(None)


def audit(
    panel: Panel,
    policy: str = "sided",
    *,
    reverse: Panel | None = None,
    session: Panel | None = None,
    reply: list[str] | None = None,
) -> Panel:
    digest = validate(panel)
    uids = panel["uids"]
    receipt: Panel = dict(schema=SCHEMA, panel_sha256=digest, policy=policy, replies=[])
    if session is not None:
        require(
            type(session) is dict
            and set(session) == RECEIPT
            and all(session[f] == receipt[f] for f in RECEIPT - {"replies"})
            and type(session["replies"]) is list,
            "wrong swap session",
        )
    replies: list[Any] = list(session["replies"]) if session else []
    if reply is not None:
        replies.append(reply)
    if reverse is not None:
        require(
            session is None
            and reply is None
            and type(reverse) is dict
            and set(reverse) == {"panel_sha256", "second"}
            and reverse["panel_sha256"] == digest
            and valid_rows(reverse["second"], len(uids))
            and set(reverse["second"]) == set(panel["first"]),
            "wrong reverse table or mixed input",
        )
    trace = receipt["replies"]

    def ask(m: str, i: int) -> str | None:
        j = len(trace)
        if reverse is not None:
            c = reverse["second"][m][i]
        elif j < len(replies):
            row = replies[j]
            require(
                type(row) is list and len(row) == 3 and row[:2] == [m, uids[i]],
                "unexpected model or UID",
            )
            c = row[2]
            if type(c) is not str:
                raise ValueError("invalid verdict type")
        else:
            return None
        trace.append([m, uids[i], c])
        return c

    result = schedule(panel, policy, ask)
    require(len(replies) <= len(trace), "extra answers after the prefix was fixed")
    return dict(session=receipt, **result)


def inspect_swap(
    path: Path,
    policy: str,
    expected: str | None,
    reverse: Path | None,
    session: Path | None,
    reply: list[str] | None,
    save: Path | None,
    check: Path | None,
) -> Panel:
    result = audit(
        _read(path, FIELDS),
        policy,
        reverse=_read(reverse, {"panel_sha256", "second"}) if reverse else None,
        session=_read(session, RECEIPT, 70000000) if session else None,
        reply=reply,
    )
    digest = result["session"]["panel_sha256"]
    require(expected is None or expected == digest, "panel hash mismatch")
    if check:
        require(
            encode(_read(check, set(result), 70000000)) == encode(result), "incorrect swap audit"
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
