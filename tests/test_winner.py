"""Small explicit checks of robust publication, the draw lattice and receipt boundary."""

from fractions import Fraction
import json
from pathlib import Path

import pytest
from reprocheck.cli import main
from reprocheck.winner import (
    BLOCKS,
    ROWS,
    DENOMINATOR,
    DELTA,
    bound,
    inspect_winner,
    transfer,
    ROW,
    BLOCK,
)

EX = Path("examples/winner.json")
KEY = Path("examples/winner-key.json")


def write(path: Path, data) -> Path:
    path.write_text(json.dumps(data))
    return path


def test_mixed_path_and_draw(tmp_path, monkeypatch, capsys):
    plan = inspect_winner(EX)
    data = inspect_winner(EX, audit=KEY)
    assert data["leader"] == "A" and data["blocks_to_lose"] == 4
    p = Fraction(data["probability"])
    assert p == Fraction(61, 16_000_000) < min(bound(5, 0), bound(0, 3)) == 7 * DELTA
    assert data["limit"] == dict(
        rival="B", paid_blocks=[0], free_blocks=[1], paid_rows=[6, 7], order_to_boundary="RRB"
    )
    assert transfer(transfer(DELTA, ROW), BLOCK) > p
    assert main(["order-winner", "--panel", str(EX), "--audit", str(KEY)]) == 0
    assert json.loads(capsys.readouterr().out) == data
    for k, v in [(int(p * DENOMINATOR) - 1, "A"), (int(p * DENOMINATOR), None)]:
        calls = []

        def chosen(n):
            calls.append(n)
            return k

        monkeypatch.setattr("secrets.randbelow", chosen)
        report = inspect_winner(EX, expected=plan["panel_sha256"], release=KEY)
        assert calls == [DENOMINATOR]
        assert (
            set(report)
            == {
                "schema",
                "winner",
                "corrections",
                "panel_sha256",
                "delta",
                "row_factor",
                "block_factor",
            }
            and report["winner"] == v
        )
        path = write(tmp_path / "receipt", report)
        result = inspect_winner(EX, check=path)
        assert result["reachable"] and not result["draw_authenticated"]
        with pytest.raises(ValueError, match="policy"):
            inspect_winner(EX, corrections=0, check=path)
        with pytest.raises(ValueError, match="unknown model"):
            inspect_winner(EX, check=write(path, dict(report, winner="X")))
        with pytest.raises(ValueError, match="policy"):
            inspect_winner(EX, check=write(path, dict(report, corrections=True)))


def test_lattice_and_saturation():
    assert bound(ROWS, 0) == bound(0, BLOCKS) == 1
    assert bound(ROWS - 1, 0) < 1 and bound(0, BLOCKS - 1) < 1
    for i in range(ROWS + 1):
        for j in range(BLOCKS + 1):
            p = bound(i, j)
            assert DENOMINATOR % p.denominator == 0
            if i:
                assert bound(i - 1, j) <= p <= transfer(bound(i - 1, j), ROW)
            if j:
                assert bound(i, j - 1) <= p <= transfer(bound(i, j - 1), BLOCK)


def test_clones_ties_and_free_corrections(tmp_path, monkeypatch):
    panel = write(
        tmp_path / "panel",
        dict(models=["a", "b", "c"], rows=[[0, 1, 1]] * 15, groups=list(range(15))),
    )
    tie = write(tmp_path / "key", dict(labels=[1] * 15))
    calls = []
    monkeypatch.setattr("secrets.randbelow", lambda n: calls.append(n) or 0)
    assert inspect_winner(panel, release=tie)["winner"] is None and calls == [DENOMINATOR]
    report = inspect_winner(panel, release=KEY)
    assert report["winner"] == "a"
    with pytest.raises(ValueError, match="unreachable"):
        inspect_winner(panel, check=write(tmp_path / "receipt", dict(report, winner="c")))
    assert inspect_winner(EX, corrections=4, audit=KEY)["probability"] == "0"
    big = write(
        tmp_path / "big", dict(models=["a", "b"], rows=[[0, 1]] * 500, groups=list(range(500)))
    )
    assert inspect_winner(big, audit=write(tie, dict(labels=[0] * 500)))["probability"] == "1"


def test_reject_invalid_inputs(tmp_path):
    panel = json.loads(EX.read_bytes())
    for change in [
        dict(models=["a", "a", "c"]),
        dict(rows=[[1, True, 0]] * 15),
        dict(groups=[0]),
        dict(rows=[]),
    ]:
        with pytest.raises(ValueError):
            inspect_winner(write(tmp_path / "p", dict(panel, **change)))
    for value in [-1, 12, True]:
        with pytest.raises(ValueError):
            inspect_winner(EX, value)
    with pytest.raises(ValueError, match="hash"):
        inspect_winner(EX, expected="ab")
    with pytest.raises(ValueError, match="one mode"):
        inspect_winner(EX, release=KEY, audit=KEY)
    with pytest.raises(ValueError, match="labels"):
        inspect_winner(EX, release=write(tmp_path / "key", dict(labels=[False] * 15)))
    key = tmp_path / "bad"
    key.write_text("[" * 5000 + "]" * 5000)
    with pytest.raises(ValueError):
        inspect_winner(EX, release=key)
    key.write_text(" " * 4100)
    with pytest.raises(ValueError, match="oversized"):
        inspect_winner(EX, check=key)
