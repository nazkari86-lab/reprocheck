import json
from itertools import product
from pathlib import Path

import pytest

from reprocheck.batch_order import rank
from reprocheck.cli import main
from reprocheck.repair_order import Repair, repair

ROOT = Path(__file__).resolve().parents[1] / "examples"
SCORES = ROOT / "batches.csv"
CHANGES = ROOT / "edits.csv"
UPDATES = ROOT / "new-grades.csv"


def test_issue_then_read(tmp_path, capsys):
    path = tmp_path / "small.csv"
    argv = ["order-repair", "--scores", str(SCORES), "--changes", str(CHANGES), "--top", "2"]
    assert main(argv) == 0
    before = json.loads(capsys.readouterr().out)
    assert before["status"] == "undetermined"
    assert before["alternative"]["all_hidden_zero"] != before["alternative"]["other_order"]
    assert before["unknown_at_start"] == 3
    assert main([*argv, "--publish", str(path)]) == 2
    assert not path.exists()
    issuer = [*argv, "--updates", str(UPDATES), "--publish", str(path)]
    assert main(issuer) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["certified_order"] == [["North"], ["West", "East"]]
    public = data["published"]
    assert public["minimum_cells"] == public["public_lower_bound"] == 1
    assert main(issuer) == 2
    read = [*argv, "--updates", str(path), "--sha256", public["sha256"]]
    assert main(read) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["certified_order"] == data["certified_order"]
    assert result["disclosed"] == result["public_lower_bound"] == 1
    assert main([*read, "--top", "1"]) == 2
    path.write_bytes(path.read_bytes().replace(b"East,0", b"East,1"))
    assert main(read) == 2


@pytest.mark.parametrize(
    "body",
    ["p2,West,1", "p5,East,1", "missing,X,0", "p2,North,0\np2,North,0", "p2,North,2", "p4,East"],
)
def test_reject_irrelevant_and_repeated(tmp_path, body):
    path = tmp_path / "grades.csv"
    path.write_text("item_id,model,hit\n" + body)
    with pytest.raises(ValueError):
        repair(SCORES, CHANGES, path, 2, None, None)


@pytest.mark.parametrize("body", ["p1,replace\np1,drop", "p1,keep", "p0,drop", ""])
def test_reject_bad_edit(tmp_path, body):
    path = tmp_path / "edits.csv"
    path.write_text(("item_id,action\n" + body) if body else "action,item_id\n")
    with pytest.raises(ValueError):
        repair(SCORES, path, UPDATES, 2, None, None)


def test_minimum_can_require_nonpublic_information():
    # The leader has no new hits. A previously unseen leader hit could protect
    # against both outsiders at once. A public reader cannot rule this out.
    panel = Repair([1, 0, 0], [1, 1, 1])
    truth = {(0, i): 0 for i in range(3)}
    proof = panel.minimum(truth, 1)
    assert len(proof) == 2 and panel.audit(proof, 1)["lower_bound"] == 1
    assert panel.audit(truth, 1)["lower_bound"] == 2


@pytest.mark.parametrize(
    "fixed,mask",
    [
        ([0, 0, 0], [3, 3, 3]),
        ([1, 0, 1, 0], [5, 2, 1, 9]),
        ([4, 1, 2, 3, 3], [0, 7, 4, 8, 1]),
        ([5, 0], [0, 0]),
    ],
)
def test_all_complete_and_partial_worlds(fixed, mask):
    panel = Repair(fixed, mask)
    cells = [
        (i, j) for j, bits in enumerate(mask) for i in range(bits.bit_length()) if bits >> i & 1
    ]
    full = list(product([0, 1], repeat=len(cells)))

    def decode(row):
        return {cell: v for cell, v in zip(cells, row, strict=True) if v >= 0}

    def counts(row):
        values = fixed[:]
        for (_, j), value in decode(row).items():
            values[j] += value
        return values

    for k in range(1, len(fixed) + 1):
        orders = {row: rank(counts(row), k) for row in full}
        costs = {row: len(row) for row in full}
        certified = []
        for part in product([-1, 0, 1], repeat=len(cells)):
            possible = [
                row for row in full if all(x < 0 or y == x for x, y in zip(part, row, strict=True))
            ]
            state = panel.audit(decode(part), k)
            if any(orders[row] != orders[possible[0]] for row in possible):
                assert state["certified"] is None
                b = state["only_hidden_ones_in_column"]
                other = tuple(
                    v if v >= 0 else int(j == b) for v, (_, j) in zip(part, cells, strict=True)
                )
                assert state["alternative"] == orders[other] != orders[possible[0]]
                continue
            assert state["certified"] == orders[possible[0]]
            certified.append((possible, state["lower_bound"]))
            for row in possible:
                costs[row] = min(costs[row], len(decode(part)))
        for row in full:
            assert len(panel.minimum(decode(row), k)) == costs[row]
        for possible, bound in certified:
            assert bound == min(costs[row] for row in possible)
