"""Validate a proposed continuum certificate with quadratic vertex tests.

No imports from the scheduler. A supplied truth table additionally checks each
published cell. Never trusts a floating point interval or the query policy.
"""

import argparse
import json
from fractions import Fraction as F
from hashlib import sha256
from math import isqrt
from pathlib import Path
import re


def need(ok, message):
    if not ok:
        raise ValueError(message)


def distinct(entries):
    output = dict(entries)
    need(len(entries) == len(output), "repeated key")
    return output


def read(path):
    with path.open("rb") as fp:
        body = fp.read(180000001)
    need(len(body) <= 180000000, "oversized file")
    return json.loads(body.decode("utf-8"), object_pairs_hook=distinct)


def canonical(data):
    return (
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def point(text):
    need(type(text) is str and 0 < len(text) <= 130, "bad exact weight")
    if re.fullmatch(r"-?[0-9]{1,30}(/[1-9][0-9]{0,29})?", text):
        q = F(text)
        return q.numerator, q.denominator, 0, 0
    match = re.fullmatch(r"\((-?[0-9]{1,30})([-+])sqrt\(([0-9]{1,44})\)\)/([1-9][0-9]{0,29})", text)
    need(match is not None, "unrecognized algebraic weight")
    a, op, r, d = match.groups()
    r = int(r)
    need(isqrt(r) ** 2 != r, "radical must be irrational")
    return int(a), int(d), r, 1 if op == "+" else -1


def sign(y):
    return (y > 0) - (y < 0)


def evaluate(at, poly):
    """Sign by reducing modulo the defining quadratic, then comparing squares."""
    u, v, r, s = at
    a, b, c = poly
    if not s:
        return sign(a * u * u + b * u * v + c * v * v)
    linear = 2 * u * v * a + v * v * b
    constant = (r - u * u) * a + v * v * c
    if not linear:
        return sign(constant)
    # Compare at with -constant/linear relative to the vertex u/v.
    distance = -v * constant - u * linear
    if sign(distance) * sign(linear) != s:
        return s * sign(linear)
    return s * sign(linear) * sign(r * linear * linear - distance * distance)


def compare(x, y):
    b, d, r, s = y
    dif = evaluate(x, (0, d, -b))
    if s == 0 or dif != s:
        return dif if dif else -s
    return s * evaluate(x, (d * d, -2 * b * d, b * b - r))


def positive(poly, left, right):
    if right is None:
        return evaluate(left, poly) > 0
    a, b, c = poly
    if not any(poly) or evaluate(left, poly) < 0 or evaluate(right, poly) < 0:
        return False
    if a > 0 and evaluate(left, (0, 2 * a, b)) < 0 and evaluate(right, (0, 2 * a, b)) > 0:
        return 4 * a * c > b * b
    return True


def samples(text, fill):
    # Evaluate at 1, 2 and 3. Recover the comparison polynomial by differences.
    s = text.replace("?", fill)
    z = s.count("4")
    t = z + s.count("0")
    total = len(s)
    p = 2 * (z + s.count("3")) + s.count("2")
    return [(p + 2 * i * z, total + i * t) for i in range(3)]


def gap(x, y):
    f, g, h = [a * d - b * c for (a, b), (c, d) in zip(x, y, strict=True)]
    a = (f - 2 * g + h) // 2
    b = g - f - 3 * a
    return a, b, f - a - b


def valid_order(tiers, k, extremes, left, right=None):
    need(type(tiers) is list and tiers, "no ranked groups")
    remaining = set(extremes)
    taken = 0
    for group in tiers:
        need(
            taken < k
            and type(group) is list
            and group
            and all(type(x) is str and x in remaining for x in group),
            "wrong group",
        )
        need(sorted(set(group)) == group, "duplicate or unordered tie")
        remaining -= set(group)
        taken += len(group)
        lead = group[0]
        if len(group) > 1:
            for m in group:
                lo, hi = extremes[m]
                need(lo == hi, "unresolved tie")
                delta = gap(lo, extremes[lead][0])
                need(evaluate(left, delta) == 0 if right is None else not any(delta), "wrong tie")
        for other in remaining:
            need(
                positive(gap(extremes[lead][0], extremes[other][1]), left, right),
                "unproved strict comparison",
            )
    need(taken >= k, "prefix too short")


def verify_events(panel, visible, events):
    extremes = {
        m: (samples(s + visible[m], "0"), samples(s + visible[m], "4"))
        for m, s in panel["first"].items()
    }
    need(type(events) is list and 2 <= len(events) <= len(extremes) ** 2 + 2, "event count")
    need(all(type(e) is dict and set(e) == {"weight", "at", "after"} for e in events), "event keys")
    cuts = [point(e["weight"]) for e in events]
    need(cuts[0] == point("1") and cuts[-1] == point("3"), "domain endpoints")
    for i, x in enumerate(cuts):
        e = events[i]
        valid_order(e["at"], panel["top"], extremes, x)
        if i + 1 == len(events):
            need(e["after"] is None, "right endpoint")
        else:
            y = cuts[i + 1]
            need(compare(x, y) < 0, "nonincreasing weights")
            valid_order(e["after"], panel["top"], extremes, x, y)
            if i:
                need(not (events[i - 1]["after"] == e["at"] == e["after"]), "unnecessary event")


def verify_panel(panel):
    need(
        type(panel) is dict and set(panel) == {"uids", "top", "first", "weight"},
        "wrong panel schema",
    )
    ids = panel["uids"]

    def key(x):
        return type(x) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:+/-]{0,95}", x)

    need(
        type(ids) is list
        and 1 <= len(ids) <= 2000
        and all(map(key, ids))
        and len(ids) == len(set(ids)),
        "UIDs",
    )
    models = panel["first"]
    need(
        type(models) is dict and 2 <= len(models) <= 150 and all(map(key, models)), "invalid models"
    )
    need(
        type(panel["top"]) is int
        and 1 <= panel["top"] <= len(models)
        and type(panel["weight"]) is int
        and panel["weight"] in (1, 3),
        "settings",
    )
    need(
        all(
            type(v) is str and len(v) == len(ids) and set(v) <= set("01234")
            for v in models.values()
        ),
        "first codes",
    )
    return sha256(canonical(panel)).hexdigest()


def as_mask(panel, receipt, stamp):
    need(
        type(receipt) is dict
        and receipt.get("panel_sha256") == stamp
        and set(receipt) == {"panel_sha256", "replies", "schema", "policy", "prior"},
        "session fields or digest",
    )
    need(
        receipt["schema"] == "reprocheck.weight.v1" and receipt["policy"] in ("neutral", "loss"),
        "weight format",
    )
    pos = {j: i for i, j in enumerate(panel["uids"])}
    result = {m: ["?"] * len(pos) for m in panel["first"]}
    for source in (receipt["prior"], receipt):
        if source is None:
            continue
        if source is not receipt:
            need(
                type(source) is dict
                and set(source) == {"schema", "policy", "panel_sha256", "replies"}
                and source["schema"] == "reprocheck.swap.v1"
                and source["policy"] in ("loss", "sided", "peers", "neutral")
                and source["panel_sha256"] == stamp,
                "old log",
            )
        need(type(source["replies"]) is list, "missing replies")
        for row in source["replies"]:
            need(
                type(row) is list and len(row) == 3 and all(type(x) is str for x in row),
                "bad observation",
            )
            m, uid, code = row
            need(m in result and uid in pos and code in list("01234"), "wrong cell")
            need(result[m][pos[uid]] == "?", "repeated observation")
            result[m][pos[uid]] = code
    return {m: "".join(values) for m, values in result.items()}


def verify(panel, report, reference=None):
    stamp = verify_panel(panel)
    need(
        type(report) is dict
        and set(report)
        == {
            "next",
            "finished",
            "reverse_calls",
            "previous_calls",
            "total_calls",
            "domain",
            "events",
            "session",
            "witness",
        }
        and canonical(report["domain"]) == b"[1,3]\n",
        "report schema",
    )
    session = report["session"]
    mask = as_mask(panel, session, stamp)
    if reference is not None:
        need(
            type(reference) is dict
            and set(reference) == {"panel_sha256", "second"}
            and reference["panel_sha256"] == stamp
            and type(reference["second"]) is dict
            and set(reference["second"]) == set(mask),
            "wrong reference",
        )
        for m, s in reference["second"].items():
            need(
                type(s) is str
                and len(s) == len(mask[m])
                and set(s) <= set("01234")
                and all(a == "?" or a == b for a, b in zip(mask[m], s, strict=True)),
                "reference mismatch",
            )
    shown = sum(len(s) - s.count("?") for s in mask.values())
    new = len(session["replies"])
    for k, v in [("previous_calls", shown - new), ("total_calls", shown), ("reverse_calls", new)]:
        need(type(report[k]) is int and report[k] == v, "cost mismatch")
    if report["finished"] is True:
        need(report["next"] is None and report["witness"] is None, "unexpected extra witness")
        verify_events(panel, mask, report["events"])
    else:
        w = report["witness"]
        nxt = report["next"]
        need(
            report["finished"] is False
            and report["events"] == []
            and type(w) is dict
            and set(w) == {"weight", "all_loss", "alternative", "raise_to_win"},
            "incomplete claim",
        )
        need(
            type(nxt) is dict
            and set(nxt) == {"model", "uid"}
            and type(nxt["model"]) is str
            and nxt["model"] in mask
            and nxt["uid"] in panel["uids"]
            and mask[nxt["model"]][panel["uids"].index(nxt["uid"])] == "?",
            "wrong next cell",
        )
        x = point(w["weight"])
        raised = w["raise_to_win"]
        need(
            type(raised) is str
            and raised in mask
            and compare(x, point("1")) >= 0
            and compare(x, point("3")) <= 0,
            "witness input",
        )
        need(w["all_loss"] != w["alternative"], "identical orders")
        for key, best in [("all_loss", None), ("alternative", raised)]:
            scores = {
                m: samples(s + mask[m], "4" if m == best else "0")
                for m, s in panel["first"].items()
            }
            valid_order(w[key], panel["top"], {m: (s, s) for m, s in scores.items()}, x)
    return dict(
        finished=report["finished"],
        shown=shown,
        events=len(report["events"]),
        matched_reference=reference is not None,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("panel", type=Path)
    p.add_argument("report", type=Path)
    p.add_argument("--reverse", type=Path)
    args = p.parse_args()
    try:
        result = verify(
            read(args.panel), read(args.report), read(args.reverse) if args.reverse else None
        )
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as e:
        raise SystemExit("Rejected: " + str(e)) from e
    print(json.dumps(result, sort_keys=True))
    if not result["finished"]:
        raise SystemExit(2)
