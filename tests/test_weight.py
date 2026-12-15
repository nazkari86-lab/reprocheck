from fractions import Fraction as Q
from pathlib import Path
from itertools import product
import json

import pytest

from reprocheck import swap
from reprocheck import weight as w
from reprocheck.cli import main


def example() -> w.Panel:
    return dict(
        first={"A": "432111", "B": "440011"}, uids=["i" + str(i) for i in range(6)], top=1, weight=3
    )


def revealed() -> w.Panel:
    return dict(panel_sha256=swap.validate(example()), second=dict(A="331111", B="440111"))


def test_exact_weight_roots_and_tangent() -> None:
    result = w.audit(example(), reverse=revealed())
    assert result["reverse_calls"] == 12
    assert result["events"] == [
        dict(weight="1", at=[["A"]], after=[["A"]]),
        dict(weight="7/3", at=[["A", "B"]], after=[["B"]]),
        dict(weight="5/2", at=[["A", "B"]], after=[["A"]]),
        dict(weight="3", at=[["A"]], after=None),
    ]
    # An isolated tie cannot be recovered by detecting sign changes.
    r = w.diagram(
        {"A": w.bounds("000000000000003344")[0], "B": w.bounds("001111111112222222")[0]}, 1
    )
    assert len(r) == 3 and r[1] == dict(weight="5/2", at=[["A", "B"]], after=[["A"]])
    assert w.roots((1, -2, 3)) == ()
    assert w.roots((0, 0, 0)) == ()
    assert w.roots((0, 4, -6)) == (w.Point(3, 2),)
    assert w.roots((3, -12, 9)) == (w.ONE, w.THREE)
    x, y = w.roots((-2, 8, -7))
    assert (x.text(), y.text()) == ("(8-sqrt(8))/4", "(8+sqrt(8))/4")
    assert x == w.roots((6, -24, 21))[0] and x.sign((2, -8, 7)) == 0
    limit = w.rational(Q(x.floor(110), 1 << 110))
    assert limit < x < w.between(x, y) < y and not x < limit
    assert y.sign((0, 1, -2)) == 1 and x.sign((0, 1, -2)) == -1


def test_weight_resume_and_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    p = example()
    t = revealed()
    initial = w.audit(p)
    assert not initial["finished"] and initial["witness"]
    m, j = initial["next"].values()
    initial = w.audit(p, reply=[m, j, t["second"][m][p["uids"].index(j)]])
    first = initial["session"]["replies"][0]
    assert w.audit(p, session=initial["session"]) == initial
    with pytest.raises(ValueError):
        w.audit(p, reply=["fake", "q", "2"])
    with pytest.raises(ValueError):
        w.audit(p, reply=[m, j, "9"])
    with pytest.raises(ValueError):
        w.audit(p, prior={"policy": "bad"})
    with pytest.raises(ValueError):
        w.certificate(p, {})
    with pytest.raises(ValueError):
        w.audit(p, policy="unknown")
    old = swap.audit(p, "loss", reverse=t)["session"]
    short = dict(old, replies=old["replies"][:2])
    merged = w.audit(p, prior=short, reverse=t)
    assert merged["total_calls"] == 12 and merged["previous_calls"] == 2
    assert merged == w.audit(p, session=merged["session"])
    wrong = dict(old, replies=[[m, j, "1" if first[2] != "1" else "3"]])
    with pytest.raises(ValueError, match="contradicts"):
        w.audit(p, prior=wrong, reverse=t)
    with pytest.raises(ValueError):
        w.audit(p, session=merged["session"], reply=first)
    with pytest.raises(ValueError):
        w.audit(p, session=merged["session"], prior=short)
    with pytest.raises(ValueError):
        w.audit(p, reverse=t, reply=first)
    with pytest.raises(ValueError):
        w.audit(p, session=short)
    path, rev, seed, report, log = [tmp_path / k for k in ("p", "r", "s", "out", "log")]
    for file, value in [(path, p), (rev, t), (seed, short)]:
        file.write_text(json.dumps(value))
    call = ["order-weight", "--panel", str(path)]
    assert main(call + ["--reuse", str(seed), "--reverse", str(rev), "--save", str(log)]) == 0
    report.write_text(capsys.readouterr().out)
    args = call + ["--session", str(log), "--check", str(report)]
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["verified"]
    report.write_text(report.read_text().replace("7/3", "7/2"))
    assert main(args) != 0
    assert main(call + ["--sha256", "0" * 64]) != 0


def test_completions_over_every_weight() -> None:
    # For two one-cell rows, enumerate every full curve. Verify the stopping
    # rule on all partial disclosures, without using it as the completion oracle.
    for a, b in product("01234", repeat=2):
        p = dict(uids=["x"], top=1, weight=3, first=dict(A=a, B=b))
        all_diagrams = {
            (x, y): w.diagram({"A": w.bounds(a + x)[0], "B": w.bounds(b + y)[0]}, 1)
            for x, y in product("01234", repeat=2)
        }
        for r, s in product("01234?", repeat=2):
            expected = [d for (x, y), d in all_diagrams.items() if r in ("?", x) and s in ("?", y)]
            result = w.certificate(p, dict(A=r, B=s))
            assert result["finished"] == all(d == expected[0] for d in expected)
            if result["finished"]:
                assert result["events"] == expected[0]
            else:
                v = result["witness"]
                assert v["all_loss"] != v["alternative"]
        for (x, y), want in all_diagrams.items():
            result = w.schedule(p, "neutral", lambda m, i: x if m == "A" else y)
            assert result["events"] == want
