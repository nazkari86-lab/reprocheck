"""Exhaustive comparisons against direct rescoring of every subset."""

import json
from itertools import combinations, product
from pathlib import Path
from random import Random

import pytest

from reprocheck.cli import main
from reprocheck.errata import summarize_errata, influence
from reprocheck.translations import summarize

EX = Path(__file__).resolve().parents[1] / "examples" / "errata.json"


def test_example(tmp_path, capsys):
    args = ["order-errata", "--panel", str(EX)]
    assert main(args) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["minimum"] == 2 and out["omitted"] == ["q4"] and not out["alone"]
    assert out["nonzero"] == ["q1", "q2"]
    assert out["required"]["q1"]["also"] == ["q2"]
    assert out["scopes"][0]["sensitive"][0]["pivotal"] == {"q1": "2", "q2": "2"}
    report = tmp_path / "audit.json"
    report.write_text(json.dumps(out))
    assert main([*args, "--check", str(report), "--sha256", out["panel_sha256"]]) == 0
    assert json.loads(capsys.readouterr().out)["verified"]
    assert main([*args, "--sha256", "0"]) == 2
    out["required"]["q1"]["also"] = []
    report.write_text(json.dumps(out))
    assert main([*args, "--check", str(report)]) == 2
    report.write_text('{"models":[],"models":[]}')
    assert main(["order-errata", "--panel", str(report)]) == 2


def test_sparse_keys_and_missing_slots():
    example = dict(models=["x", "y"], languages=["ru"], items=[["q", "F", ["FA"], "FG"]])
    assert summarize(example, 0, 0)["comparisons"][0]["example"]["shared"] == [["q", "G"]]
    assert summarize(example, 0, 1)["comparisons"][0]["example"]["local"] == [["q", "ru", "G"]]
    for slots in ["FHJH", "A", "FGK", "AB", "GF", 3, None]:
        with pytest.raises(ValueError):
            summarize(dict(example, items=[["q", "F", ["FA"], slots]]), 0, 0)
    data = dict(
        models=["x", "y"], languages=["ru"], subjects={"demo": example["items"]}, edits=[["q", "G"]]
    )
    assert summarize_errata(data)["scopes"][0]["after"] == [0, 0]
    for edits in [
        [["q", "A"]],
        [["q", "F"]],
        [["x", "C"]],
        [["q", "G"]] * 2,
        [["q"]],
        [["q", False]],
        [[]],
    ]:
        with pytest.raises(ValueError):
            summarize_errata(dict(data, edits=edits))
    with pytest.raises(ValueError):
        summarize_errata(dict(data, subjects={"a": example["items"], "b": example["items"]}))


def test_not_an_interval():
    # Reaching 0 is impossible for the unit change; an interval relaxation would include it.
    r = influence(-3, {"small": 1, "large": 6})
    assert r and r["pivotal"] == {"large": "2"}
    r = influence(1, {"first": -2, **{str(i): 0 for i in range(100)}})
    assert r and int(r["changed"]) == int(r["pivotal"]["first"]) == 2**100


def test_all_completions():
    rng = Random(572608)
    for _ in range(45):
        indices = list("abcdef")
        items = [[k, "A", ["".join(rng.choices("ABC-", k=3)) for _ in range(2)]] for k in indices]
        alts = {k: rng.choice("BC~") for k in indices}
        subjects = {"s": items[:3], "t": items[3:]}
        data = dict(
            models=list("xyz"),
            languages=list("en"),
            subjects=subjects,
            edits=[list(e) for e in alts.items()],
        )
        out = summarize_errata(data)
        pivotal = set()
        alone = set()
        for scope in out["scopes"]:
            block = subjects.get(scope["subject"], items)
            cols = {"*": [0, 1], "e": [0], "n": [1]}[scope["language"]]
            ids = [k for k, _, _ in block]
            scores = {}
            for flags in product([0, 1], repeat=len(ids)):
                selected = frozenset(k for k, flag in zip(ids, flags, strict=True) if flag)
                scores[selected] = [
                    sum(
                        row[t][i] == (alts[k] if k in selected else key)
                        for k, key, row in block
                        for t in cols
                    )
                    for i in range(3)
                ]
            assert (
                scores[frozenset()] == scope["before"] and scores[frozenset(ids)] == scope["after"]
            )
            for a, b in combinations(range(3), 2):
                signs = {s: (x[a] > x[b]) - (x[a] < x[b]) for s, x in scores.items()}
                old = signs[frozenset()]
                counts = {
                    k: sum(v != signs[s | {k}] for s, v in signs.items() if k not in s) for k in ids
                }
                alone.update(k for k in ids if signs[frozenset([k])] != old)
                expected = {k: str(n) for k, n in counts.items() if n}
                pivotal.update(expected)
                entry = next((e for e in scope["sensitive"] if e["pair"] == [a, b]), None)
                assert bool(entry) == bool(expected)
                if entry:
                    assert entry["pivotal"] == expected
                    assert int(entry["changed"]) == sum(x != old for x in signs.values())
        assert set(out["required"]) == pivotal and set(out["alone"]) == alone
        for idx, w in out["required"].items():
            assert idx not in w["also"]
            a, b = w["pair"]
            checked = []
            for s in [set(w["also"]), set(w["also"]) | {idx}]:
                checked.append(
                    sum(
                        (r[a] == y) - (r[b] == y)
                        for k, key, rows in subjects.get(w["subject"], items)
                        for lang, r in zip("en", rows, strict=True)
                        if w["language"] in ("*", lang)
                        for y in [alts[k] if k in s else key]
                    )
                )
            assert checked == [w["keep"], w["accept"]]
            assert checked[0] * checked[1] <= 0 and checked[0] != checked[1]
