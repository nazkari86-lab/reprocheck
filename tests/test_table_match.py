import json
from itertools import permutations, product
from pathlib import Path

import pytest

from reprocheck.cli import main
from reprocheck.table_match import match, read_csv, verify

EX = Path(__file__).resolve().parents[1] / "examples"


def test_discover_verify_tamper(tmp_path, capsys):
    proof = tmp_path / "witness.json"
    flags = [
        "--left",
        str(EX / "match-left.csv"),
        "--right",
        str(EX / "match-right.csv"),
        "--proof",
        str(proof),
    ]
    assert main(["table-match", *flags]) == 0
    facts = json.loads(capsys.readouterr().out)
    assert facts["forced_rows_lower"] == 4 and facts["forced_rows_upper"] == 6
    assert facts["moved_columns"] == 5 and facts["verified_cells"] == 40
    assert main(["table-verify", *flags]) == 0
    assert json.loads(capsys.readouterr().out)["recoded_cells"] == 34
    data = json.loads(proof.read_bytes())
    assert main(["table-match", *flags]) == 2  # no overwrite
    for changed in [
        {"rows": [0] * 8},
        {"rows": [False, 1, 2, 3, 4, 5, 6, 7]},
        {"columns": [4, 3, 2, 1, 0]},
        {"columns": []},
        {"left_sha256": "x"},
        {"unverified_score": 1},
    ]:
        proof.write_text(json.dumps({**data, **changed}))
        assert main(["table-verify", *flags]) == 2
    proof.write_text("[" * 3000 + "]" * 3000)
    assert main(["table-verify", *flags]) == 2


def test_non_bijections():
    with pytest.raises(ValueError, match="non-injective"):
        verify([[0, 1]], [[2, 2]], [0, 1], [0])
    with pytest.raises(ValueError, match="multiple images"):
        verify([[2, 2]], [[0, 1]], [0, 1], [0])
    with pytest.raises(ValueError):
        verify([[1]], [[2, 3]], [0], [0])
    assert match([[1]], [[2, 3]])[0]["reason"] == "shape"
    assert match([[1, 1]], [[2, 3]])[0]["reason"] == "column_histograms"
    shift = match([[1, 2, 1]], [[2, 3, 2]])[0]["recoded_columns"]
    assert shift[0]["offset"] == 1
    assert match([[0, 0, 1, 1]], [[0, 1, 0, 1]])[0]["status"] == "unresolved"


@pytest.mark.parametrize(
    "content",
    ["", "x\n", "x,x\n2,1", "x\n1,2", "x\n-2", "a\n2147483648", "a\n1.0", "a\n١", ",x\n2,1"],
)
def test_malformed(tmp_path, content):
    p = tmp_path / "bad.csv"
    p.write_text(content)
    with pytest.raises(ValueError):
        read_csv(p)


def test_exhaustive_small_orbits():
    # Every two-column binary partition on four rows, modulo flipping codes.
    # Independent exact oracle: all 24 row orders and both model orders.
    cols = [(0, *bits) for bits in product((0, 1), repeat=3)]
    tables = list(product(cols, repeat=2))
    totals = {"equivalent": 0, "distinct": 0, "unresolved": 0}
    for right in tables:
        exact = {}
        for rows in permutations(range(4)):
            for models in permutations(range(2)):
                left = tuple(tuple(right[k][i] ^ right[k][rows[0]] for i in rows) for k in models)
                exact.setdefault(left, set()).add(rows)
        for left in tables:
            facts, witness = match(left, right)
            totals[facts["status"]] += 1
            if facts["status"] == "equivalent":
                assert witness and tuple(witness["rows"]) in exact[left]
                forced = sum(len(set(targets)) == 1 for targets in zip(*exact[left]))
                assert facts["forced_rows_lower"] <= forced <= facts["forced_rows_upper"]
            elif facts["status"] == "distinct":
                assert left not in exact and witness is None
            else:
                assert witness is None
    assert all(totals.values()) and sum(totals.values()) == 4096
    print("Small orbits", totals)
