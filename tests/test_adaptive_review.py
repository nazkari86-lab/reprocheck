"""Test the solver against explicit labeled orders and full assignments."""

from fractions import Fraction
from functools import cache
from itertools import combinations, permutations
import json
from pathlib import Path
from random import Random

import pytest

from reprocheck import adaptive_review as ar
from reprocheck.cli import main

EX = Path(__file__).resolve().parents[1] / "examples" / "errata.json"


def test_cli(tmp_path, capsys):
    saved = tmp_path / "review"
    report = tmp_path / "report"
    args = ["order-session", "--panel", str(EX)]
    assert main([*args, "--decide", "q1", "apply", "--save", str(saved)]) == 0
    a = json.loads(capsys.readouterr().out)
    assert a["next"]["id"] == "q2" and a["session"] == json.loads(saved.read_bytes())
    assert not a["rankings"] and a["settled"] == 0
    assert main([*args, "--save", str(saved)]) == 2
    assert main([*args, "--sha256", "bad"]) == 2
    assert main([*args, "--decide", "q1", "abc"]) == 2
    args.extend(["--session", str(saved), "--decide", "q2", "apply"])
    assert main(args) == 0
    b = json.loads(capsys.readouterr().out)
    assert b["next"] is None and b["finished"] and b["settled"] == 3
    assert all(s["tiers"] == [["Atlas", "Beryl"]] for s in b["rankings"])
    report.write_text(json.dumps(b))
    assert main([*args, "--check", str(report)]) == 0
    assert json.loads(capsys.readouterr().out)["verified"]
    b["settled"] = 2
    report.write_text(json.dumps(b))
    assert main([*args, "--check", str(report)]) == 2


def test_session_contract():
    panel = json.loads(EX.read_bytes())
    r = ar.review_session(panel, policy="priority", percent=25)["session"]
    s = ar.review_session(panel, r, decide=["q1", "keep"])
    assert s["finished"] and s["rankings"][0]["tiers"] == [["Atlas"], ["Beryl"]]
    assert r["decisions"] == []
    for kw in [dict(policy="adaptive"), dict(percent=75)]:
        with pytest.raises(ValueError):
            ar.review_session(panel, r, **kw)
    for bad in (
        [dict(percent=x) for x in (True, 0, 100, 25.0, None)]
        + [dict(panel_sha256="z"), dict(extra=1), dict(policy=None), dict(policy="bad")]
        + [
            dict(decisions=ds)
            for ds in (None, [["q2", False]], [["q1", 1]], [["q1", False], ["q2", False]], [{}])
        ]
    ):
        with pytest.raises(ValueError):
            ar.review_session(panel, {**r, **bad})
    assert ar.review_session(dict(panel, edits=[]))["finished"]


def test_limits(monkeypatch):
    monkeypatch.setattr(ar, "MAX_STATES", 3)
    with pytest.raises(ValueError, match="state limit"):
        ar.plan_panel(json.loads(EX.read_bytes()))


def brute(codes, p):
    n = len(codes)
    worlds = tuple(range(1 << n))
    outcomes = []
    for v in worlds:
        scores = [
            sum(c[i] == "A" for j, c in enumerate(codes) if not v & (1 << j)) for i in range(3)
        ]
        outcomes.append(tuple(ar.sign(x - y) for x, y in combinations(scores, 2)))

    @cache
    def search(pool, order):
        if len({outcomes[v] for v in pool}) == 1:
            return 0, 0
        choices = []
        for i in order:
            if not any(outcomes[v] != outcomes[v ^ (1 << i)] for v in pool):
                continue
            todo = tuple(j for j in order if j != i)
            a, b = search(tuple(v for v in pool if not v & (1 << i)), todo)
            c, d = search(tuple(v for v in pool if v & (1 << i)), todo)
            choices.append((1 + (1 - p) * a + p * c, 1 + max(b, d)))
            if not optimize:
                break
        return min(x for x, _ in choices), min(y for _, y in choices)

    optimize = True
    mean, depth = search(worlds, tuple(range(n)))
    search.cache_clear()
    optimize = False
    best = min(search(worlds, order)[0] for order in permutations(range(n)))
    return mean, depth, best


def test_priority_permutations():
    rng = Random(9172)
    for _ in range(12):
        codes = ["".join(rng.choices("AB", k=3)) for _ in range(5)]
        rows = [[str(i), "A", [c]] for i, c in enumerate(codes)]
        panel = dict(
            models=list("xyz"),
            languages=["en"],
            subjects={"s": rows},
            edits=[[r[0], "~"] for r in rows],
        )
        for p in (25, 50, 75):
            plan = ar.plan_panel(panel, p)
            mean, depth, best = brute(codes, Fraction(p, 100))
            den = int(plan["denominator"])
            assert mean * den == int(plan["expected"])
            assert best * den == int(plan["priority_expected"])
            assert depth == plan["worst"]
            for mode in ar.MODES:
                s = ar.review_session(panel, policy=mode, percent=p)
                while not s["finished"]:
                    s = ar.review_session(
                        panel, s["session"], decide=[s["next"]["id"], rng.choice(["apply", "keep"])]
                    )
                assert s["settled"] == 3 and len(s["rankings"]) == 1
