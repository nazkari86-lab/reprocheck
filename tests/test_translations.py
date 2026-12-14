"""Public edit certificates compared with direct enumeration of final answer tables."""

from itertools import product
import json
from pathlib import Path
from random import Random

import pytest
from reprocheck.cli import main
from reprocheck.translations import profiles, summarize, validate, witness

EX = Path(__file__).resolve().parents[1] / "examples" / "translations.json"


def direct(items, loose):
    # In this oracle all predictions/keys are A, B or invalid. C covers any other class.
    possible = [99] * (len(items) + 1)
    for flat in product("ABC", repeat=len(items) * 2):
        changes = []
        gap = 0
        for i, (_, key, rows) in enumerate(items):
            keys = flat[2 * i : 2 * i + 2]
            gap += sum(int(r[0] == y) - int(r[1] == y) for r, y in zip(rows, keys, strict=True))
            old = sum(x != key for x in keys)
            best = 0 if loose else min(sum(x != k for x in keys) for k in "ABC")
            changes.append((old, old - best))
        if gap <= 0:
            paid = sum(x for x, _ in changes)
            gains = sorted((g for _, g in changes), reverse=True)
            for q in range(len(items) + 1):
                possible[q] = min(possible[q], paid - sum(gains[:q]))
    return possible


def test_small_oracle():
    rng = Random(104)
    checked = 0
    for _ in range(120):
        items = [
            (str(i), rng.choice("AB"), ["".join(rng.choices("AB-", k=2)) for _ in range(2)])
            for i in range(2)
        ]
        if sum((s[0] == k) - (s[1] == k) for _, k, rows in items for s in rows) < 0:
            continue
        checked += 1
        for mode, curve in enumerate(profiles(items, 0, 1)):
            assert direct(items, mode) == [
                curve.local[min(j, len(curve.local) - 1)] for j in range(3)
            ]
            for q in range(len(curve.local)):
                example = witness(items, ["x", "y"], 0, 1, curve, q)
                assert example["margin_after"] <= 0
    assert checked > 50


def test_invalid_rival_and_tradeoffs():
    items = [("q", "A", ["A-", "A-", "--", "--"])]
    curve, _ = profiles(items, 0, 1)
    assert curve.local == [2, 0] and curve.shortcut == [1, 0]
    assert curve.radius(1) == 1
    hard = [
        ("0", "A", ["--", "AA", "A-", "--", "A-"]),
        ("1", "A", ["A-", "A-", "A-", "A-", "B-"]),
        ("2", "A", ["AC", "--", "AC", "A-", "--"]),
        ("3", "A", ["BA", "AA", "--", "--", "BA"]),
    ]
    for c in profiles(hard, 0, 1):
        assert 1 in c.extra
        assert c.local == [5, 2, 0]
        proof = witness(hard, list("abcde"), 0, 1, c, 1)
        assert proof["margin_after"] <= 0 and len(proof["local"]) == 2 and len(proof["shared"]) == 1
    infinite = dict(
        models=["a", "b"],
        languages=list("abcdefghij"),
        items=[["q", "A", [k + "-" for k in "ABCDEFGHIJ"]]],
    )
    result = summarize(infinite, 1, 0)
    assert result["radius"] is None and result["survives"]
    assert result["comparisons"][0]["example"] is None
    assert summarize(infinite, 0, 1)["radius"] == 0


def test_tie_and_invalid():
    panel = dict(models=["a", "b"], languages=["en"], items=[["x", "A", ["AA"]]])
    assert summarize(panel, 0, 0)["leader"] is None
    with pytest.raises(ValueError, match="budget"):
        summarize(panel, 1, 2)
    for change in [
        dict(models=["X", "X"]),
        dict(more=True),
        dict(items=[]),
        dict(items=[0]),
        dict(items=panel["items"] * 2),
        dict(items=[["i", "X", ["AB"]]]),
        dict(items=[["i", "A", ["A?"]]]),
    ]:
        with pytest.raises(ValueError):
            validate(dict(panel, **change))


def test_cli(tmp_path, capsys):
    args = ["order-translations", "--panel", str(EX), "--local", "1", "--common", "1"]
    assert main(args) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["hits"] == [10, 1, 0] and d["radius"] == 2 and d["survives"]
    report = tmp_path / "check.json"
    report.write_text(json.dumps(d))
    check = [*args, "--check", str(report)]
    assert main(check) == 0
    assert json.loads(capsys.readouterr().out)["verified"]
    assert main([*check, "--sha256", "ff"]) == 2
    for key in ("radius", "leader", "overrides"):
        report.write_text(json.dumps(dict(d, **{key: True})))
        assert main(check) == 2
    d["comparisons"][0]["example"]["shared"][0][1] = "J"
    report.write_text(json.dumps(d))
    assert main(check) == 2
    report.write_text("[" * 5000 + "]" * 5000)
    assert main(check) == 2
