import json
import random
from itertools import permutations, product
from pathlib import Path

import pytest

from reprocheck.cli import main
from reprocheck.link_bounds import Block, check, endpoint, link_csv, verdict

EX = Path(__file__).resolve().parents[1] / "examples" / "linkage.csv"


def compare(block: Block):
    scores = [
        sum((a in block[j][2]) - (b in block[j][2]) for (a, b, _), j in zip(block, perm))
        for perm in permutations(range(len(block)))
    ]
    for sign, expected in [(1, min(scores)), (-1, max(scores))]:
        assert check(block, endpoint(block, sign), sign) == expected


def test_all_three_row_binary():
    types = list(product(range(2), range(2), map(frozenset, [[], [0], [1], [0, 1]])))
    for block in product(types, repeat=3):
        compare(list(block))


def test_larger_multilabel():
    rng = random.Random(145)
    for size in range(1, 8):
        for _ in range(10):
            compare(
                [
                    (
                        rng.randrange(4),
                        rng.randrange(4),
                        frozenset(j for j in range(4) if rng.randrange(2)),
                    )
                    for _ in range(size)
                ]
            )


def test_gap_verdict():
    assert [verdict(a, b) for a, b in [(1, 3), (-3, -1), (-1, 1), (0, 0), (0, 1), (-1, 0)]] == [
        "a_always_ahead",
        "b_always_ahead",
        "both_leads_possible",
        "always_tied",
        "a_or_tie",
        "b_or_tie",
    ]
    # Every matching gives +1 or -1. Zero need not be feasible.
    small = [(0, 1, frozenset([0])), (0, 0, frozenset([1]))]
    for side in (1, -1):
        assert check(small, endpoint(small, side), side) == -side


def test_cli_links(tmp_path, capsys):
    p = tmp_path / "certificate.json"
    flags = ["--rows", str(EX), "--proof", str(p)]
    assert main(["link-bounds", *flags]) == 0
    a = json.loads(capsys.readouterr().out)
    assert a["retained"] == 4 and a["nominal_gap"] == 2
    assert (a["min_gap"], a["max_gap"], a["order"]) == (1, 2, "a_always_ahead")
    original = p.read_bytes()
    assert main(["link-verify", *flags]) == 0
    b = json.loads(capsys.readouterr().out)
    assert b == {**a, "status": "verified"}
    assert main(["link-bounds", *flags]) == 2 and p.read_bytes() == original
    for field, value in [
        ("map", [1, 1]),
        ("map", [False, 1]),
        ("row", [999, 1]),
        ("label", [-10, -10]),
    ]:
        data = json.loads(original)
        data["bounds"][0][0][field] = value
        p.write_text(json.dumps(data))
        assert main(["link-verify", *flags]) == 2
    for key, value in [
        ("sha256", "abc"),
        ("answer", "tampered"),
        ("bounds", []),
        ("bounds", [[], [], []]),
        ("bounds", [[None, None]] * 3),
    ]:
        p.write_text(json.dumps({**json.loads(original), key: value}))
        assert main(["link-verify", *flags]) == 2
    p.write_text("[" * 3000 + "]" * 3000)
    assert main(["link-verify", *flags]) == 2


@pytest.mark.parametrize(
    "line",
    ["", "b,1,0,-", "b,1,1", "a,0,1,1|01", "b,1,1,1.0", "b,-2,1,0", ",1,1,0", "x,0,1,2\n" * 129],
)
def test_link_fields(tmp_path, line):
    p = tmp_path / "input"
    p.write_text("block,a,b,accepted\n" + line)
    with pytest.raises(ValueError):
        link_csv(p, tmp_path / "new", checking=False)
    p.write_text("a,b\n")
    with pytest.raises(ValueError):
        link_csv(p, tmp_path / "new", checking=False)
