import json
from itertools import product
from pathlib import Path

import pytest

from reprocheck.cli import main
from reprocheck.paired import exact_p
from reprocheck.public_review import (
    PRICE,
    WEIGHTS,
    Panel,
    Public,
    _greedy,
    encode,
    load_public,
    publish,
    read_object,
    thresholds,
    verify_public,
)
from reprocheck.review_minimum import distance
from reprocheck.review_risk import mask


EX = Path(__file__).resolve().parents[1] / "examples"
SCORES, LABELS, HIDE = (EX / ("public-" + name) for name in ("scores.csv", "flags.csv", "hide.txt"))


def test_exact_frontiers_and_order():
    n = 100
    need, block = thresholds(n)
    for x in range(n + 1):
        for y in range(n + 1 - x):
            wins = x > y and 20 * exact_p(x, y) <= 1
            assert (x >= need[y]) == wins == (y < block[x])
    table = Panel.load((EX / "review.csv").read_bytes(), 3)
    measured = [distance(a.bit_count(), b.bit_count()) for a, b in table.sides]
    order = [
        (v if v is not None else 100, i, j) for (i, j), v in zip(table.pairs, measured, strict=True)
    ]
    assert order == sorted(order)
    assert Panel.load(b"item_id,a,b,c\nq,0,0,0\n", 2).pairs == [(0, 1), (0, 2)]


def test_all_partial_tables_with_three_comparisons():
    # Compare every one of 3^8 possible disclosures with every compatible
    # completion. Compute the exact optimum of each truth without thresholds.
    raw = "item_id,a,b,c\n" + "".join(f"q{i},1,0,{int(i >= 6)}\n" for i in range(8))
    panel = Panel.load(raw.encode(), 3)
    full = 255
    truth = []
    for flags in range(256):
        decision = []
        for a, b in panel.sides:
            x, y = (a & ~flags).bit_count(), (b & ~flags).bit_count()
            decision.append(20 * exact_p(x, y) <= 1)
        truth.append(tuple(decision))
    sufficient = []
    optimum = [9] * 256
    for state in product(range(3), repeat=8):
        keep = mask(i for i, v in enumerate(state) if v == 1)
        drop = mask(i for i, v in enumerate(state) if v == 2)
        free = full ^ keep ^ drop
        possible = []
        x = free
        while True:
            possible.append(x | drop)
            if not x:
                break
            x = (x - 1) & free
        if len({truth[i] for i in possible}) > 1:
            with pytest.raises(ValueError, match="insufficient"):
                Public.check(panel, keep, drop, "test")
            continue
        view = Public.check(panel, keep, drop, "test")
        assert tuple(map(bool, view.signs)) == truth[drop]
        for f in possible:
            optimum[f] = min(optimum[f], view.size)
        sufficient.append((view, possible))
    for view, possible in sufficient:
        terms = [
            [rank, side, c, d, j + 1]
            for rank, side, _ in view.demands()
            for j, (c, d) in enumerate(WEIGHTS)
        ]
        single, lower = view.bounds(terms)
        assert single <= lower <= min(optimum[i] for i in possible) <= view.size
    for flags in range(256):
        revealed = _greedy(panel, flags)
        view = Public.check(panel, revealed & ~flags, revealed & flags, "test")
        assert tuple(map(bool, view.signs)) == truth[flags]
        assert view.size >= optimum[flags]


def test_same_visible_facts_two_different_minima():
    table = Panel.load(SCORES.read_bytes(), 1)
    visible = Public.check(table, 255, 0, "test")
    assert visible.bounds([]) == (7, 7)
    assert visible.report([])["verified_minimum"] is None
    for ninth, cost in [(0, 8), (256, 7)]:
        whole = Public.check(table, 511 ^ ninth, ninth, "test")
        assert whole.bounds([]) == (cost, cost)
        chosen = _greedy(table, ninth)
        # Greedy may miss the best certificate for an exclusion.
        assert chosen.bit_count() >= cost
        proof = Public.check(table, 255 if not ninth else 63, ninth, "test")
        assert proof.size == cost and proof.signs == visible.signs
    with pytest.raises(ValueError):
        Public.check(table, 127, 0, "test")


def test_cli_and_authentication(tmp_path, capsys):
    folder = tmp_path / "bundle"
    weights = tmp_path / "terms.json"
    common = ["--folder", str(folder), "--scores", str(SCORES)]
    assert (
        main(
            [
                "review-share",
                *common,
                "--policy",
                "test",
                "--top",
                "1",
                "--labels",
                str(LABELS),
                "--hide",
                str(HIDE),
            ]
        )
        == 0
    )
    receipt = json.loads(capsys.readouterr().out)
    pin = receipt["sha256"]
    assert receipt["revealed"] == 8
    weights.write_bytes(encode({"schema": PRICE, "pin": pin, "terms": [[0, 0, 1, 1, 100]]}))
    command = ["review-verify", *common, "--sha256", pin, "--weights", str(weights)]
    assert main(command) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["public_lower"] == 7 and result["revealed"] == 8
    assert result["pairs"] == [{"systems": ["A", "B"], "reject": True}]
    weights.write_bytes(encode({"schema": PRICE, "pin": "other", "terms": []}))
    with pytest.raises(ValueError, match="identity"):
        verify_public(SCORES, folder, pin, weights)
    with pytest.raises(ValueError, match="digest"):
        verify_public(SCORES, folder, "0" * 64)
    bad = tmp_path / "scores"
    bad.write_bytes(SCORES.read_bytes().replace(b"A,B", b"B,A"))
    with pytest.raises(ValueError, match="score table"):
        load_public(bad, folder, pin)
    path = folder / "proof.json"
    original = path.read_bytes()
    for key, value in [
        ("signs", [True]),
        ("signs", [0]),
        ("frontier", ["0" * 64]),
        ("pin", "alien"),
        ("rows", []),
        ("frontier", None),
    ]:
        data = json.loads(original)
        data[key] = value
        path.write_bytes(encode(data))
        with pytest.raises(ValueError):
            load_public(SCORES, folder, pin)
    data = json.loads(original)
    data["rows"][0][1] = 1
    path.write_bytes(encode(data))
    assert main(command[:-2]) == 2
    assert "trusted root" in capsys.readouterr().err


def test_reject_bad_proof_inputs(tmp_path):
    with pytest.raises(ValueError, match="duplicate JSON"):
        read_object(b'{"top": 1, "top": 2}', {"top"})
    with pytest.raises(ValueError, match="fields"):
        read_object(b"[]", set())
    for top in [0, 2, True]:
        with pytest.raises(ValueError):
            Panel.load(SCORES.read_bytes(), top)
    table = Panel.load(SCORES.read_bytes(), 1)
    view = Public.check(table, 255, 0, "test")
    for terms in [
        [[0, 1, 1, 1, 1]],
        [[0, 0, 1, 1, 1]] * 2,
        [[0, 0, 7, 5, 1]],
        [[0, 0, 1, 1, True]],
        [[0, 0, 1, 1, -1]],
        ["x"],
    ]:
        with pytest.raises(ValueError):
            view.bounds(terms)
    with pytest.raises(ValueError):
        Public.check(table, 1, 1, "test")
    bad = tmp_path / "bad"
    for ids in ["q9\nq9", "q99", "q1\nq2"]:
        bad.write_text(ids)
        with pytest.raises(ValueError):
            publish(SCORES, LABELS, 1, "test", tmp_path / "none", bad)
    bad.write_text("item_id,exclude\nq1,\n")
    with pytest.raises(ValueError):
        publish(SCORES, bad, 1, "test", tmp_path / "none")
    assert not (tmp_path / "none").exists()


def test_no_openings_needed(tmp_path):
    scores = tmp_path / "scores"
    scores.write_bytes(SCORES.read_bytes().replace(b"1,0\n", b"0,0\n"))
    folder = tmp_path / "empty"
    receipt = publish(scores, LABELS, 1, "test", folder)
    result = verify_public(scores, folder, receipt["sha256"])
    assert result["verified_minimum"] == result["revealed"] == 0
