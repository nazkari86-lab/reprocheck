import json
from itertools import product
from pathlib import Path

import pytest

from reprocheck.cli import main
from reprocheck.paired import exact_p
from reprocheck.review_minimum import distance, minimum, next_side, review_minimum

ROOT = Path(__file__).resolve().parents[1]
SCORES = ROOT / "examples/review.csv"


def test_every_small_proof_and_schedule():
    # Independent, literal enumeration. Zero up to eight wins on each side.
    results = {(x, y): 20 * exact_p(x, y) <= 1 for x, y in product(range(9), repeat=2)}
    for a, b in product(range(9), repeat=2):
        alternatives = [
            a - x + b - y
            for x, y in product(range(a + 1), range(b + 1))
            if results[x, y] != results[a, b]
        ]
        assert distance(a, b) == min(alternatives, default=None)
        sufficient = {}
        for x, y in product(range(a + 1), range(b + 1)):
            for u, v in product(range(a - x + 1), range(b - y + 1)):
                possible = {results[i, j] for i in range(x, a - u + 1) for j in range(y, b - v + 1)}
                if len(possible) == 1:
                    sufficient[x, y, u, v] = possible.pop()
                proof = minimum(a, b, x, y, u, v)
                side = next_side(a - u, b - v, x, y)
                if (x, y, u, v) not in sufficient:
                    assert proof is None
                    assert (side == 0 and x < a - u) or (side == 1 and y < b - v)
                else:
                    assert side is None
                    assert proof is not None
                    assert proof.reject == sufficient[proof[1:]]
                    assert all(i <= j for i, j in zip(proof[1:], (x, y, u, v), strict=True))
                    # All proper subsets appear earlier in the loop.
                    assert proof.size == min(
                        i + j + k + h
                        for i, j, k, h in sufficient
                        if i <= x and j <= y and k <= u and h <= v
                    )
    with pytest.raises(ValueError):
        minimum(1, 0, 1, 0, 1, 0)


def test_cli_and_read_minimum(capsys, tmp_path):
    def call(cmd, *args):
        assert main([cmd, "--scores", str(SCORES), *args]) == 0
        return json.loads(capsys.readouterr().out)

    order = call("review-triage")["pairs"]
    assert len(order) == 3
    assert order[-1]["minimum_exclusions_to_change_original"] is None
    assert order[0]["systems"] == ["A", "B"]
    assert order[0]["minimum_exclusions_to_change_original"] == 5
    for pair in (["A", "B"], ["B", "A"]):
        initial = call("review-minimum", "--pair", *pair)
        assert initial["decision"] == "unresolved"
        assert initial["next_item_id"] == "q01"
        result = call(
            "review-minimum", "--pair", *pair, "--labels", str(ROOT / "examples/decisions.csv")
        )
        assert result["decision"] == "reject"
        assert result["next_item_id"] is None
        assert result["minimum_proof_from_reviewed"]["size"] == 6
        assert result["minimum_proof_from_reviewed"]["exclude"] == []
    labels = tmp_path / "partial.csv"
    labels.write_text("item_id,exclude\n" + "".join(f"q{k:02},1\n" for k in range(1, 6)))
    report = review_minimum(SCORES, ["A", "B"], labels)
    assert report["decision"] == "retain"
    assert report["minimum_proof_from_reviewed"] == {
        "size": 5,
        "keep": [],
        "exclude": ["q01", "q02", "q03", "q04", "q05"],
    }
    assert review_minimum(SCORES, ["A", "C"], None)["decision"] == "retain"
    for records in (
        "bad,header",
        "item_id,exclude\nq01,2",
        "item_id,exclude\nz,1",
        "item_id,exclude\nq01,\nq01,1",
    ):
        labels.write_text(records)
        with pytest.raises(ValueError):
            review_minimum(SCORES, ["A", "B"], labels)
    with pytest.raises(ValueError):
        review_minimum(SCORES, ["A", "A"], None)
