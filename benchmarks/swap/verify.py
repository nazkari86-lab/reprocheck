"""Portable order-free certificate checker. No imports from ReproCheck.

All-low and one-high-at-a-time suffice. Witnesses are feasible counterfactuals.
"""

import argparse
import hashlib
from fractions import Fraction
import json
from pathlib import Path
import re


def need(ok, why):
    if not ok:
        raise ValueError(why)


def unique(items):
    result = dict(items)
    need(len(result) == len(items), "duplicate key")
    return result


def load(path):
    with path.open("rb") as f:
        text = f.read(70000001)
    need(len(text) <= 70000000, "oversize file")
    return json.loads(text.decode("utf8"), object_pairs_hook=unique)


def digest(data):
    return hashlib.sha256(
        (json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
    ).hexdigest()


def rank(values, k):
    keep = sorted(values.values(), reverse=True)[k - 1]
    groups = {}
    for name in sorted(values):
        if values[name] >= keep:
            groups.setdefault(values[name], []).append(name)
    return [groups[x] for x in sorted(groups, reverse=True)]


def parse(panel, receipt):
    need(type(panel) is dict and set(panel) == {"first", "top", "uids", "weight"}, "invalid panel")
    first, u, k, w = [panel[key] for key in ("first", "uids", "top", "weight")]

    def name(x):
        return type(x) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:+/-]{0,95}", x)

    need(
        type(u) is list
        and 1 <= len(u) <= 2000
        and all(name(s) for s in u)
        and len(set(u)) == len(u),
        "invalid UIDs",
    )
    need(
        type(first) is dict and 2 <= len(first) <= 150 and all(name(m) for m in first),
        "invalid models",
    )
    need(type(k) is int and 1 <= k <= len(first) and type(w) is int and w in (1, 3), "bad settings")

    def codes(seq, allowed):
        return type(seq) is str and len(seq) == len(u) and set(seq) <= set(allowed)

    need(all(codes(seq, "01234") for seq in first.values()), "bad first votes")
    need(
        type(receipt) is dict and receipt.get("panel_sha256") == digest(panel),
        "panel digest mismatch",
    )
    if set(receipt) == {"visible", "panel_sha256", "tiers"}:
        mask = receipt["visible"]
        need(
            type(mask) is dict
            and set(mask) == set(first)
            and all(codes(seq, "01234?") for seq in mask.values()),
            "invalid mask",
        )
    else:
        need(
            set(receipt) == {"schema", "panel_sha256", "policy", "replies"}
            and receipt["schema"] == "reprocheck.swap.v1"
            and receipt["policy"] in ("neutral", "loss", "sided", "peers")
            and type(receipt["replies"]) is list,
            "invalid receipt",
        )
        pos = {s: i for i, s in enumerate(u)}
        table = {m: ["?"] * len(u) for m in first}
        for item in receipt["replies"]:
            need(
                type(item) is list and len(item) == 3 and all(type(x) is str for x in item),
                "malformed answer",
            )
            m, j, v = item
            need(m in first and j in pos and v in list("01234"), "bad cell")
            need(table[m][pos[j]] == "?", "repeated answer")
            table[m][pos[j]] = v
        mask = {m: "".join(row) for m, row in table.items()}
    return mask


def check(panel, receipt, truth=None):
    table = parse(panel, receipt)
    if truth is not None:
        need(
            type(truth) is dict
            and set(truth) == {"panel_sha256", "second"}
            and truth["panel_sha256"] == digest(panel),
            "wrong reference",
        )
        rows = truth["second"]
        need(type(rows) is dict and set(rows) == set(table), "wrong models")
        for m, v in rows.items():
            need(
                type(v) is str and len(v) == len(table[m]) and set(v) <= set("01234"),
                "bad reference",
            )
            need(
                all(a == "?" or a == b for a, b in zip(table[m], v, strict=True)),
                "published verdict disagrees with reference",
            )
    k = panel["top"]
    w = panel["weight"]

    def total(seq):
        n = (seq.count("4") + seq.count("0")) * (w - 1) + len(seq)
        return Fraction(2 * w * seq.count("4") + 2 * seq.count("3") + seq.count("2"), 2 * n)

    strings = {m: panel["first"][m] + v for m, v in table.items()}
    lows = {m: total(s.replace("?", "0")) for m, s in strings.items()}
    tiers = rank(lows, k)
    witness = None
    for m, s in strings.items():
        if "?" in s:
            alt = rank({**lows, m: total(s.replace("?", "4"))}, k)
            if alt != tiers:
                witness = dict(base_all_zero=tiers, raise_to_four=m, alternative=alt)
                break
    if "tiers" in receipt:
        need(witness is None and receipt["tiers"] == tiers, "claimed order is not forced")
    return dict(
        forced=witness is None,
        tiers=tiers if witness is None else [],
        witness=witness,
        shown=sum(len(v) - v.count("?") for v in table.values()),
        reference_checked=truth is not None,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("panel", type=Path)
    p.add_argument("receipt", type=Path)
    p.add_argument("--reverse", type=Path)
    a = p.parse_args()
    result = check(load(a.panel), load(a.receipt), load(a.reverse) if a.reverse else None)
    print(json.dumps(result, sort_keys=True))
    if not result["forced"]:
        raise SystemExit(2)
