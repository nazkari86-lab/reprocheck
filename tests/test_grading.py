from __future__ import annotations

import json
from itertools import product
from pathlib import Path

import pytest

from reprocheck.cli import main
from reprocheck.grading import GradingAudit, read_grades, same_integer
from reprocheck.paired import exact_p


def example() -> GradingAudit:
    audit = GradingAudit()
    for i in range(6):
        audit.add(str(i), "A", "x", 1)
        audit.add(str(i), "B", "y", 0)
    for m, val in zip("ABC", (1, 0, 0)):
        audit.add("q", m, "5600", val, "5600" if val else "5,600")
    return audit


def test_integer_variants(tmp_path: Path):
    assert same_integer("1,000,000", "1000000")
    assert same_integer("6000", "6,000")
    for bad in (
        "5 600",
        "05,600",
        "+5,600",
        "-5,600",
        "5,60,0",
        "５,600",
        "5,600\n",
        "5,600.00",
        "5600",
    ):
        assert not same_integer(bad, "5600")
    path = tmp_path / "table.csv"
    path.write_text(
        'item_id,model_id,cleaned_response,label,score\n1,A,5600,"5,600",0\n1,B,"5,600",5600,0\n'
    )
    g = read_grades(path)
    assert g.summary()["equivalent_integer_zeros"] == 2
    assert g.compare("A", "B")["accept_integer_equivalents"]["discordant"] == [0, 0]
    assert g.by_model["B"]["1"] == ("5,600", 0)
    path.write_text("item_id,model_id,answer,cleaned_response,score\n")
    with pytest.raises(ValueError):
        read_grades(path)


def test_shared_grade_can_only_tie():
    g = example()
    summary = g.summary()
    assert summary["minimum_score_edits"] == 1
    assert summary["conflicts"] == [
        {
            "item": "q",
            "answer": "5600",
            "zero": 2,
            "one": 1,
            "minimum_edits": 1,
            "zero_example": "B",
            "one_example": "A",
        }
    ]
    assert summary["varying_references"] == {"q": ["5,600", "5600"]}
    assert summary["absent_records"] == 6
    report = g.compare("A", "B")
    assert report["observed"]["gap"] == 7
    for scope in ("consistent", "fewest_edits"):
        r = report[scope]
        assert r["correct_count_difference"] == [6, 6]
        assert r["p_min"] == r["p_max"] == 1 / 32
        assert r["decision"] == "reject"
    assert report["consistent"]["shared_unknown_ties"] == 1
    assert report["fewest_edits"]["shared_unknown_ties"] == 0
    with pytest.raises(ValueError, match="cover"):
        g.compare("A", "C")
    for a, b in (("A", "A"), ("A", "missing"), ("missing", "A")):
        with pytest.raises(ValueError):
            g.compare(a, b)


def test_distinct_grade_choices_and_empty():
    g = example()
    for m, s, v in [("A", "k", 0), ("B", "l", 1), ("C", "k", 1), ("D", "l", 0)]:
        g.add("other", m, s, v)
    g.add("n", "A", " ", 0)
    g.add("n", "B", None, 0)
    assert g.summary()["unparsed"] == 2
    result = g.compare("A", "B")
    for scope in ("consistent", "fewest_edits"):
        assert result[scope]["decision"] == "undetermined"
        assert result[scope]["independent_score_choices"] == 2
        assert result[scope]["correct_count_difference"] == [5, 7]


def test_enumerated_group_oracle():
    # Each input has a shared, a one-sided, and a two-sided disputed key.
    for bits in product((0, 1), repeat=6):
        g = GradingAudit()
        for model, answers, scores in (
            ("L", "axz", bits[:3]),
            ("R", "ayw", bits[3:]),
            ("T", "axz", [1 - b for b in bits[:3]]),
            ("S", "abw", [0, 0, 1 - bits[5]]),
        ):
            for i, (key, score) in enumerate(zip(answers, scores)):
                g.add(str(i), model, key, score)
        for i in range(5):
            g.add(str(i + 3), "L", "L", 1)
            g.add(str(i + 3), "R", "R", 0)
        result = g.compare("L", "R")
        refs = {}
        for model in g.by_model.values():
            for i, (answer, score) in model.items():
                refs.setdefault((i, answer), []).append(score)
        disputed = [key for key, values in refs.items() if len(set(values)) == 2]
        costs = []
        for values in product((0, 1), repeat=len(disputed)):
            assignment = dict(zip(disputed, values))
            cost = sum(x != assignment[k] for k in disputed for x in refs[k])
            scores = [
                [assignment.get((i, key), v) for i, (key, v) in g.by_model[m].items()]
                for m in ("L", "R")
            ]
            pairs = list(zip(*scores))
            x, y = pairs.count((1, 0)), pairs.count((0, 1))
            costs.append((cost, x - y, float(exact_p(x, y))))
        minimum = min(row[0] for row in costs)
        assert g.summary()["minimum_score_edits"] == minimum
        for scope in ("consistent", "fewest_edits"):
            valid = [row for row in costs if scope == "consistent" or row[0] == minimum]
            assert result[scope]["correct_count_difference"] == [
                f(t[1] for t in valid) for f in (min, max)
            ]
            assert result[scope]["p_min"] == min(t[2] for t in valid)
            assert result[scope]["p_max"] == max(t[2] for t in valid)


def test_grading_cli(tmp_path: Path, capsys, monkeypatch):
    path = tmp_path / "rows.csv"
    text = 'item_id,model_id,answer,score,reference\n1,a,5600,0,"5,600"\n1,b,5600,1,5600\n'
    path.write_text(text)
    args = ["grade-audit", "--rows", str(path)]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["conflicting_groups"] == 1
    assert main([*args, "--pair", "a", "b"]) == 0
    assert json.loads(capsys.readouterr().out)["comparison"]["consistent"][
        "correct_count_difference"
    ] == [0, 0]
    assert main([*args, "--alpha", "0"]) == 2
    monkeypatch.setattr("reprocheck.grading.MAX_ITEMS", 0)
    assert main([*args, "--pair", "a", "b"]) == 2
    for bad in [
        "",
        text.splitlines()[0],
        text + text.splitlines()[1],
        text + "1,c,2,0",
        text + "1,d,3,2,4",
        text + "1,e,3,1,0,0",
    ]:
        path.write_text(bad)
        assert main(args) == 2
    path.write_text("item_id,model_id,answer,score\n1,a,,0\n")
    assert read_grades(path).summary()["unparsed"] == 1
    for row in [(" ", "x", "a", 0), ("i", "x", "a", True), ("i", "x", 1, 1), ("i", "x", "a", 0, 3)]:
        with pytest.raises(ValueError):
            GradingAudit().add(*row)
