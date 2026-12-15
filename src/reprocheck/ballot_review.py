"""Majority audits with fixed ballot identities and at most one incorrect reading."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import cast

from .adaptive_review import _rankings
from .errata import Panel, FIELDS
from .one_error import assess, plan_one
from .public_review import encode, require
from .translations import _read

SCHEMA = "reprocheck.ballots.v1"
FIELDS_LOG = {"schema", "panel_sha256", "ballots", "readings"}
Request = tuple[str, int, str]
Dialog = Generator[Request, bool, Panel]


def dialog(plan: Panel, n: int) -> Dialog:
    """True means support the old key. One-based ballot IDs within each item."""
    require(type(n) is int and 1 <= n <= 101, "ballots must be from 1 to 101")
    thresholds = (n - n // 2, n // 2 + 1)
    decisions: dict[str, bool] = {}
    records: dict[str, list[bool]] = {}

    def discover(k: str, stage: str) -> Generator[Request, bool, None]:
        counts = [0, 0]
        readings: list[bool] = []
        records[k] = readings
        for slot in range(1, n + 1):
            vote = yield (k, slot, stage)
            readings.append(vote)
            counts[vote] += 1
            if counts[vote] == thresholds[vote]:
                decisions[k] = not vote
                return
        raise ValueError("majority unresolved")

    for comp in plan["components"]:
        tree = comp["tree"]
        node = len(tree) - 1
        while node:
            idx, no, yes = tree[node]
            yield from discover(idx, "read")
            node = yes if decisions[idx] else no
    pending, critical = assess(plan["events"], decisions)
    require(not pending, "unfinished ballot discovery")
    conflict = None
    for idx in list(decisions):
        if idx not in critical:
            continue
        votes = records[idx]
        winner = not decisions[idx]
        # Seeing one more winning ballot makes any single reading expendable.
        for slot in range(len(votes) + 1, n + 1):
            vote = yield (idx, slot, "margin")
            votes.append(vote)
            if vote == winner:
                break
        else:
            # Every unobserved ballot has now voted against this winner.
            # A wrong losing report would only increase its true majority.
            for slot, v in enumerate(votes, 1):
                if v != winner:
                    continue
                again = yield (idx, slot, "repeat")
                if again == v:
                    continue
                third = yield (idx, slot, "decide")
                conflict = dict(id=idx, slot=slot, corrected=third != v)
                votes[slot - 1] = third
                decisions[idx] = sum(votes) * 2 <= n
                break
            if conflict is not None:
                break
    if conflict is not None:
        while True:
            unknown, _ = assess(plan["events"], decisions)
            if not unknown:
                break
            yield from discover(min(unknown), "repair")
    return dict(values=decisions, conflict=conflict)


def replay(plan: Panel, n: int, rows: list[list[object]]) -> Panel:
    require(type(n) is int and 1 <= n <= 101, "invalid ballot count")
    require(type(rows) is list and len(rows) <= 2 * n * plan["fixed"] + 1, "invalid readings")
    stream = dialog(plan, n)
    pos = 0
    try:
        req = next(stream)
        while pos < len(rows):
            row = rows[pos]
            require(
                type(row) is list
                and len(row) == 3
                and row[0] == req[0]
                and type(row[1]) is int
                and row[1] == req[1]
                and type(row[2]) is bool,
                "unexpected or malformed reading",
            )
            pos += 1
            req = stream.send(cast(bool, row[2]))
        return dict(phase=req[2], next=dict(id=req[0], slot=req[1]), values={}, conflict=None)
    except StopIteration as complete:
        require(pos == len(rows), "extra reading after stop")
        return dict(phase="done", next=None, **complete.value)


def ballot_session(
    panel: Panel, n: int, receipt: Panel | None = None, decide: list[str] | None = None
) -> Panel:
    plan = plan_one(panel)
    if receipt is None:
        receipt = dict(schema=SCHEMA, panel_sha256=plan["panel_sha256"], ballots=n, readings=[])
    require(
        type(receipt) is dict
        and set(receipt) == FIELDS_LOG
        and receipt["schema"] == SCHEMA
        and receipt["panel_sha256"] == plan["panel_sha256"]
        and type(receipt["ballots"]) is int
        and receipt["ballots"] == n,
        "incompatible ballot session",
    )
    rows = receipt["readings"]
    require(type(rows) is list, "invalid readings")
    if decide is not None:
        require(
            len(decide) == 2 and decide[1] in ("support", "oppose"), "use ID:SLOT support or oppose"
        )
        idx, _, slot = decide[0].partition(":")
        require(
            slot.isascii() and slot.isdecimal() and not slot.startswith("0") and len(slot) <= 3,
            "invalid ballot slot",
        )
        rows = [*rows, [idx, int(slot), decide[1] == "support"]]
    state = replay(plan, n, rows)
    finished = state["next"] is None
    return dict(
        session=dict(receipt, readings=rows),
        phase=state["phase"],
        next=state["next"],
        finished=finished,
        conflict=state["conflict"],
        fault_budget=1,
        comparisons=plan["comparisons"],
        rankings=_rankings(panel, state["values"]) if finished else [],
    )


def inspect_ballots(
    path: Path,
    n: int,
    expected: str | None,
    session: Path | None,
    decide: list[str] | None,
    save: Path | None,
    check: Path | None,
) -> Panel:
    receipt = _read(session, FIELDS_LOG, 4_000_000) if session else None
    result = ballot_session(_read(path, FIELDS), n, receipt, decide)
    digest = result["session"]["panel_sha256"]
    require(expected is None or expected == digest, "panel hash mismatch")
    if check is not None:
        require(encode(_read(check, set(result))) == encode(result), "incorrect ballot result")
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
