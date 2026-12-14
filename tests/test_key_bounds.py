from __future__ import annotations

import json
from fractions import Fraction
from itertools import combinations_with_replacement
from pathlib import Path

import pytest

from reprocheck import key_bounds
from reprocheck.cli import main
from reprocheck.paired import exact_p


def test_all_reachable_p_and_gap_extrema():
    # Preserve the distinction between {-1,1} and {-1,0,1}.
    groups = [(0,), (1,), (-1,), (-1, 0), (0, 1), (-1, 1), (-1, 0, 1)]
    for cells in combinations_with_replacement(groups, 9):
        feasible = {(0, 0)}
        for row in cells:
            feasible = {(a + (d == 1), b + (d == -1)) for a, b in feasible for d in row}
        ps = {exact_p(*pair) for pair in feasible}
        gaps = {a - b for a, b in feasible}
        result = key_bounds.shared_limits(0, 0, ((min(r), max(r)) for r in cells), "0.05")
        assert result["correct_count_difference"] == [min(gaps), max(gaps)]
        for side, expected in (("min", min(ps)), ("max", max(ps))):
            witness = result[side + "_p_discordant_counts"]
            assert witness in feasible
            assert exact_p(*witness) == expected
            assert result["p_" + side] == float(expected)
        assert result["decision"] == (
            "retain"
            if min(ps) > Fraction(1, 20)
            else "reject"
            if max(ps) <= Fraction(1, 20)
            else "undetermined"
        )


def test_one_shared_key_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    path = tmp_path / "case.csv"
    head = ",".join(key_bounds.FIELDS) + "\n"
    fixed = "".join(f"{i},A,B,A,A\n" for i in range(5))
    path.write_text(head + fixed + "q,A,B,A,BC\nr,C,C,B,AC\ns,-,-,D,D\n")
    assert main(["key-bounds", "--rows", str(path)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["observed"]["p"] == 0.03125
    assert report["bounds"]["correct_count_difference"] == [4, 5]
    assert report["forced_change"] and report["excluded_original_keys"] == 2
    path.write_text(head + fixed + "q,A,B,A,AB\n")
    assert key_bounds.key_audit(path, "0.05")["bounds"]["decision"] == "undetermined"
    assert key_bounds.key_audit(path, "0.01")["bounds"]["decision"] == "retain"
    path.write_text(head + fixed + "q,A,B,A,A\n")
    assert key_bounds.key_audit(path, "0.05")["bounds"]["decision"] == "reject"
    path.write_text(head + fixed + "q,A,B,A,AA\n")
    assert main(["key-bounds", "--rows", str(path)]) == 2
    assert "allowed_keys" in capsys.readouterr().err


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "q,A,B,A",
        "q,A,B,A,",
        "q,A,C,E,A",
        "q,?,B,A,B",
        "q,A,B,A,BB",
        " ,A,B,A,B",
        "q,A,B,A,A\nq,A,C,C,B",
    ],
)
def test_malformed(tmp_path: Path, bad: str):
    file = tmp_path / "bad.csv"
    file.write_text(",".join(key_bounds.FIELDS) + "\n" + bad)
    with pytest.raises(ValueError):
        key_bounds.key_audit(file, "0.05")


def test_limits(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    path = tmp_path / "x.csv"
    path.write_text("wrong\n")
    with pytest.raises(ValueError):
        key_bounds.key_audit(path, "0.05")
    monkeypatch.setattr(key_bounds, "MAX_ITEMS", 1)
    path.write_text(",".join(key_bounds.FIELDS) + "\nx,A,B,A,A\ny,A,B,A,A\n")
    with pytest.raises(ValueError):
        key_bounds.key_audit(path, "0.05")
    for a, b, moves in [(-1, 0, []), (0, 0, [(1, -1)]), (1, 1, [])]:
        with pytest.raises(ValueError):
            key_bounds.shared_limits(a, b, moves, "0.05")
