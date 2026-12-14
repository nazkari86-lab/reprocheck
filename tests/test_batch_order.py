import json
import random
from itertools import combinations, product
from pathlib import Path

import pytest

from reprocheck.batch_order import Panel, assertions, build, cheapest, public_caps
from reprocheck.cli import main
from reprocheck.order_proof import lower_bounds, publish_order, scores, verify_order

ROOT = Path(__file__).resolve().parents[1] / "examples"
TABLE = ROOT / "batches.csv"
LABELS = ROOT / "batch-flags.csv"


def test_proof_and_supplement(tmp_path, capsys):
    plan = tmp_path / "plan"
    plan.write_text(json.dumps({"open": [0, 2], "weights": [[1, 1]]}))
    extra = tmp_path / "supplement"
    extra.write_text(json.dumps({"extra": [1], "weights": [[1, 2]]}))
    folder = tmp_path / "proof"
    opts = ["--scores", str(TABLE), "--folder", str(folder)]
    assert (
        main(
            [
                "order-share",
                *opts,
                "--labels",
                str(LABELS),
                "--policy",
                "drop",
                "--top",
                "2",
                "--proposal",
                str(plan),
                "--extra-plan",
                str(extra),
            ]
        )
        == 0
    )
    result = json.loads(capsys.readouterr().out)
    assert result["total_rows"] == 7 and result["cost"] == 5 and result["audit_rows"] == 2
    assert result["ranking"] == [["North"], ["West"]]
    pin = result["anchor_sha256"]
    assert main(["order-verify", *opts, "--sha256", pin, "--audit"]) == 0
    assert json.loads(capsys.readouterr().out) == result
    assert verify_order(TABLE, folder, pin)["total_rows"] == 5
    assert main(["order-verify", *opts, "--sha256", "0" * 64]) == 2
    proof = folder / "proof.json"
    original = proof.read_bytes()
    for field, value in [
        ("open", [0]),
        ("open", [2, 0]),
        ("weights", [[1, False]]),
        ("rows", {}),
        ("frontier", []),
        ("anything", 0),
    ]:
        proof.write_text(json.dumps({**json.loads(original), field: value}))
        assert main(["order-verify", *opts, "--sha256", pin]) == 2
    proof.write_bytes(original)
    other = folder / "audit.json"
    other.write_bytes(original)
    with pytest.raises(ValueError, match="supplement"):
        verify_order(TABLE, folder, pin, True)
    data = json.loads(original)
    data["rows"][0][1] ^= 1
    proof.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        verify_order(TABLE, folder, pin)
    proof.write_text("[" * 3000 + "]" * 3000)
    with pytest.raises(ValueError):
        verify_order(TABLE, folder, pin)


def test_greedy_and_zero(tmp_path):
    out = publish_order(TABLE, LABELS, 2, "test", tmp_path / "proof")
    assert out["minimum_certified"] and out["cost"] == 5
    same = tmp_path / "same"
    same.write_text("item_id,batch,x,y\na,B,1,1\nb,B,0,0\n")
    labels = tmp_path / "flags"
    labels.write_text("item_id,exclude\na,0\nb,1\n")
    result = publish_order(same, labels, 1, "test", tmp_path / "none")
    assert result["ranking"] == [["x", "y"]] and result["cost"] == 0
    with pytest.raises(ValueError):
        publish_order(same, labels, 3, "err", tmp_path / "k")
    labels.write_text("item_id,exclude\na,1\nb,1\n")
    with pytest.raises(ValueError, match="dropped"):
        publish_order(same, labels, 1, "err", tmp_path / "empty")
    with pytest.raises(ValueError):
        scores(labels)
    with pytest.raises(ValueError):
        assertions([[0], [1]], 2, 1)
    with pytest.raises(ValueError):
        assertions([[0, 0]], 2, 1)
    with pytest.raises(ValueError):
        cheapest([0], [1], 1)
    assert cheapest([0], [1], 0) == (0, set())


def test_unknown_flags_bruteforce():
    rng = random.Random(231)
    for _ in range(40):
        blocks = [[0, 1], [2, 3, 4], [5, 6, 7]]
        masks = [sum(1 << i for i in rows) for rows in blocks]
        p = Panel([rng.randrange(256) for _ in range(4)], masks, [1] * 3)
        options = [sum(1 << i for i in rows) for rows in product(*blocks)]
        actual = rng.choice(options)
        k = rng.randint(1, 4)
        order = p.ranking(actual, k)
        claims = assertions(order, 4, k)
        weights = [rng.randrange(1, 5) for _ in claims]
        full = set(range(3))
        truth = build(p, claims, actual, full)
        for size in range(4):
            for subset in combinations(range(3), size):
                chosen = set(subset)
                shared = sum(masks[b] for b in subset)
                view = build(p, claims, actual & shared, chosen)
                allowed = [x for x in options if x & shared == actual & shared]
                exact = all(p.ranking(x, k) == order for x in allowed)
                assert exact == view.valid(chosen)
                _, joint, loose = public_caps(view, weights)
                for b in full:
                    possible = [build(p, claims, x, full).gain for x in allowed]
                    values = [
                        sum(row[b] * w for row, w in zip(matrix, weights)) for matrix in possible
                    ]
                    assert max(values) == joint[b] <= loose[b]
                if exact:
                    low, relaxed, bound = lower_bounds(view, [weights])
                    best = min(
                        truth.cost(set(s))
                        for n in range(4)
                        for s in combinations(range(3), n)
                        if truth.valid(set(s))
                    )
                    assert low <= relaxed <= bound <= best <= truth.cost(chosen)
