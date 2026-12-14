"""One score-gap bit on a complete binary prediction table.

The profile is fixed before labels. See benchmarks/whole_test for the
exact envelope LP, its independently replayable proof and assumptions.
"""

from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
import json
from math import lcm
from pathlib import Path
import secrets

from .public_review import encode, read_object, require

PROFILE_SHA = "5045619fb3b6a0f972422c67bace32d13a91911f49316ef3ec613a256242ba95"
SETTINGS = {"main": (16, 6), "smaller": (12, 6), "example": (4, 3)}


@lru_cache(maxsize=1)
def _profiles() -> dict:
    data = Path(__file__).with_name("whole_test.json").read_bytes()
    require(sha256(data).hexdigest() == PROFILE_SHA, "whole-test profiles changed")
    return json.loads(data)


def whole_test(
    models: list[str],
    rows: list[str],
    digest: str,
    setting: str,
    release: Path | None,
    check: Path | None,
) -> dict:
    require(setting in SETTINGS, "unknown whole-test setting")
    require(release is None or check is None, "choose either a release or a check")
    d = sum(a != b for a, b in rows)
    m, q = SETTINGS[setting]
    row = _profiles()[f"{setting}/{d % 2}"]
    usable = d >= m + 2
    data = row["protected"]
    probabilities = list(map(Fraction, data["p"])) if usable else [Fraction(0)] * 9
    peak = max(probabilities)
    common = dict(
        schema="reprocheck.gap.whole.v1",
        panel_sha256=digest,
        profiles_sha256=PROFILE_SHA,
        setting=setting,
    )
    if release is not None:
        raw = release.read_bytes()
        require(len(raw) <= 262144, "label file too large")
        labels = read_object(raw, {"labels"})["labels"]
        require(
            type(labels) is str and len(labels) == len(rows) and set(labels) <= set("01"),
            "invalid private labels",
        )
        # A public grid even for zero or one, with one fresh private draw.
        unit = lcm(*(p.denominator for p in probabilities))
        table = [p.numerator * (unit // p.denominator) for p in probabilities]
        gap = abs(sum((a == y) - (b == y) for (a, b), y in zip(rows, labels, strict=True)))
        draw = secrets.randbelow(unit)
        return {**common, "certified": draw < table[min(8, gap // 2)]}
    if check is not None:
        raw = check.read_bytes()
        require(len(raw) <= 4096, "receipt too large")
        message = read_object(raw, set(common) | {"certified"})
        valid = {
            encode({**common, "certified": b})
            for b in (False, True)
            if not b or any(probabilities[: d // 2 + 1])
        }
        require(encode(message) in valid, "unreachable whole-test receipt")
        return {
            **common,
            "allowed": True,
            "scope": "Reachability only. No authentication of labels or sampling.",
        }
    return {
        **common,
        "models": models,
        "rows": len(rows),
        "disagreements": d,
        "public_guard": not usable,
        "has_positive": bool(any(probabilities[: d // 2 + 1])),
        "min_gap": 2,
        "known": 1,
        "odds_factor": "5/4",
        "core": m,
        "prior_denominator": q,
        "conditional_contamination": "1/100",
        "index": "min(8, floor(absolute hit gap / 2))",
        "probabilities": list(map(str, probabilities)),
        "peak": str(peak),
        "band": [data["lower"], data["upper"]] if usable else ["0", "0"],
        "scope": (
            "Single bit. After fixing a target and up to one other answer, assume a mixture of fixed offsets "
            f"plus {m} independent disagreement wins with rates in [1/{q},{q - 1}/{q}], "
            "with at most 1% arbitrary mass per conditional law. Band is over these distributions, "
            "not individual keys. False is inconclusive. No proof of assumptions or honest sampling. "
            "Never retry or disclose the draw."
        ),
    }
