import csv
import json
from pathlib import Path

import pytest

from reprocheck.class_audit import audit_columns, audit_csv
from reprocheck.cli import main
from reprocheck.rescore import review_csv

EX = Path(__file__).resolve().parents[1] / "examples"


def test_class_command(capsys):
    p = EX / "class-codes.csv"
    original = p.read_bytes()
    assert main(["class-audit", "--rows", str(p), "--classes", "3"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert p.read_bytes() == original
    assert r["column_bases"] == [0, 1, 1]
    (candidate,) = r["candidates"]
    assert candidate["hits"] == [0, 12] and candidate["rank"] == [3, 1]
    assert candidate["offset"] == 1
    assert candidate["rejection_changes"] == candidate["significant_reversals"] == 1
    assert candidate["comparisons"][0] == {
        "peer": 1,
        "literal": [0, 6, -1],
        "alternative": [6, 0, 1],
    }


def test_candidate_by_codes_only():
    ref = [0, 1, 2] * 4
    sparse = [1, 2, 1] * 4
    same_origin_low_accuracy = [1, 2, 0] * 4
    assert not audit_columns(ref, [sparse, same_origin_low_accuracy], 3)["candidates"]
    assert not audit_columns(sparse, [ref, ref], 3)["candidates"]
    opposite = [1, 2, 3] * 4
    result = audit_columns(ref, [opposite, opposite, sparse], 3)
    assert [r["offset"] for r in result["candidates"]] == [-1, -1]
    assert result["candidates"][0]["comparisons"][0]["literal"] == [0, 0, 0]
    # A shift can be harmful. Do not filter it out or silently mutate the scores.
    changed = audit_columns(ref, [[3, 1, 2] * 4, sparse], 3)["candidates"][0]
    assert changed["hits"] == [8, 0] and changed["offset"] == -1
    with pytest.raises(ValueError):
        audit_columns(ref, [[4] * 12, sparse], 3)
    with pytest.raises(ValueError):
        audit_columns(ref, [opposite], 3)


def test_bad_matrices(tmp_path):
    p = tmp_path / "x.csv"
    for text in [
        "a,b\n",
        "item_id,reference,a,a\n",
        "item_id,reference,a,b\n",
        "item_id,reference,a,b\nx,0,1,0\nx,1,1,1\n",
        "item_id,reference,a,b\nx,1,1,13\n",
    ]:
        p.write_text(text)
        with pytest.raises(ValueError):
            audit_csv(p, 3)


def test_label_sets_and_unknown(tmp_path, capsys):
    p = EX / "reassessment.csv"
    assert main(["review-rescore", "--rows", str(p)]) == 0
    r = json.loads(capsys.readouterr().out)
    assert r["original_counts"] == [0, 0] and r["minimum_revisions_to_change_original"] == 6
    assert r["minimum_proof"]["reject"] and r["minimum_proof"]["size"] == 8
    assert r["minimum_proof"]["neutral"] == ["q7", "q8"]
    assert r["unknown_different"] == 0
    temp = tmp_path / "x.csv"
    temp.write_text(p.read_text().replace(",[]", ","))
    x = review_csv(temp)
    assert x["unknown_different"] == 1 and x["minimum_proof"] is None
    with temp.open("w") as f:
        out = csv.writer(f)
        out.writerow(["item_id", "left", "right", "original", "accepted"])
        for i in range(6):
            out.writerow([i, "L", "R", "L", '["R"]'])
    assert len(review_csv(temp)["minimum_proof"]["right_only"]) == 6
    for value in ["null", "[1]", '["a","a"]', '[""]', "{}"]:
        with temp.open("w") as f:
            out = csv.writer(f)
            out.writerow(["item_id", "left", "right", "original", "accepted"])
            out.writerow([1, "L", "R", "X", value])
        with pytest.raises(ValueError):
            review_csv(temp)
