from __future__ import annotations

import csv
import json
from hashlib import sha256
from itertools import combinations, product
from math import comb
from pathlib import Path

import pytest

from reprocheck.cli import main
from reprocheck.paired import exact_p
from reprocheck.review_draw import check_review, draw_review
from reprocheck.review_risk import (
    MODES,
    Evidence,
    certify,
    endpoints,
    holm,
    mask,
    residual_cap,
    strength,
)


def test_inversion_is_exact_even_at_boundary():
    for size in range(17):
        for n in range(size + 1):
            for risk in (2, 20, 40, 240):
                for hits in range(n + 1):
                    possible = [
                        k
                        for k in range(hits, size - n + hits + 1)
                        if risk * sum(comb(k, i) * comb(size - k, n - i) for i in range(hits + 1))
                        > comb(size, n)
                    ]
                    assert residual_cap(size, n, hits, risk) == max(possible) - hits
    # A single remaining flagged row has probability exactly .05 of being missed.
    assert residual_cap(20, 19, 0, 20) == 0
    with pytest.raises(ValueError):
        residual_cap(5, 3, 4, 20)


def test_extrema_and_resorted_holm():
    family = 13
    brute = {
        (a, b): min(family, int(1 / (20 * exact_p(a, b)))) for a, b in product(range(15), repeat=2)
    }
    for (a, b), limit in brute.items():
        assert strength(a, b, family) == limit
        for left, right in product(range(a + 1), range(b + 1)):
            feasible = [brute[a - i, b - j] for i in range(left + 1) for j in range(right + 1)]
            assert endpoints(a, b, left, right, family) == (min(feasible), max(feasible))
    assert holm([1, 2, 4, 3]) == [True] * 4
    assert holm([1, 2, 4, 2]) == [False, False, True, False]


def test_one_shot_family_coverage_by_enumeration():
    # 10 discordant questions. Enumerate every possible review of a given size.
    table = Evidence.from_columns([1023, 0, 941, 12])
    for flags, n, joint in product((0, 63, 937, 1023, 1), (0, 4, 7, 10), (False, True)):
        truth = certify(table, 1023, 0, 1023, flags).outcomes
        misses = errors = 0
        for ids in combinations(range(10), n):
            draw = mask(ids)
            result = certify(table, 1023, 0, draw, flags & draw, joint=joint)
            remaining = flags & ~draw
            missed = remaining.bit_count() > result.residual or any(
                (side & remaining).bit_count() > cap
                for sides, caps in zip(table.sides, result.caps, strict=True)
                for side, cap in zip(sides, caps, strict=True)
            )
            wrong = any(
                v is not None and v != truth[mode][j]
                for mode in MODES
                for j, v in enumerate(result.outcomes[mode])
            )
            assert not wrong or missed
            errors += wrong
            misses += missed
        assert 20 * max(misses, errors) <= comb(10, n)
    with pytest.raises(ValueError):
        certify(table, 1022, 0, 0, 0)
    with pytest.raises(ValueError):
        certify(table, 1023, 0, 1, 2)


def test_frozen_cli(tmp_path, capsys):
    scores = Path(__file__).parents[1] / "examples/review.csv"
    priority = tmp_path / "fixed"
    priority.write_text("q01\nq02\n")
    folder = tmp_path / "audit"
    args = ["--scores", str(scores), "--folder", str(folder)]
    draw = [
        "review-draw",
        *args,
        "--budget",
        "8",
        "--policy",
        "bad key",
        "--priority",
        str(priority),
        "--method",
        "joint",
    ]
    assert main(draw) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert (receipt["eligible"], receipt["sample"]) == (12, 6)
    check = ["review-check", *args, "--sha256", receipt["plan_sha256"]]
    assert main(draw) == 2
    assert main(check) == 2
    review = folder / "review.csv"
    items = list(csv.reader(review.read_text().splitlines()))[1:]
    review.write_text("item_id,exclude\n" + "".join(f"{v},{int(v == 'q01')}\n" for v, _ in items))
    assert main(check) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["sample_hits"] == 0 and report["prefix_hits"] == 1
    assert report["pairs"][0]["current_discordance"] == [9, 0]
    # CDF(0) is 7/210 with three flags and 1/210 with four, risk 1/40.
    assert report["residual_cap"] == 3
    assert report["method"] == "joint"
    assert report["pairs"][0]["individual"] == 1
    assert main(check[:-1] + ["bad"]) == 2


def test_bad_inputs_and_changed_plan(tmp_path):
    folder = tmp_path / "audit"
    scores, fixed = tmp_path / "scores.csv", tmp_path / "fixed"
    for text in (
        "",
        "item_id,a,a\nx,1,0",
        "item_id,a,b\nx,0,?",
        "item_id,a,b\n=x,1,0",
        "item_id,a,b\nx,0,0\nx,1,0",
        "item_id,a,b\nx,1,1",
    ):
        scores.write_text(text)
        with pytest.raises(ValueError):
            draw_review(scores, 2, "test", folder, None, "global")
    scores.write_text("item_id,a,b\nx,1,0\ny,0,1\nz,0,0\n")
    fixed.write_text("z")
    with pytest.raises(ValueError):
        draw_review(scores, 2, "test", folder, fixed, "global")
    receipt = draw_review(scores, 2, "test", folder, None, "global")
    digest = str(receipt["plan_sha256"])
    review = folder / "review.csv"
    for text in (
        "",
        "item_id,exclude\nx,0\nx,1",
        "item_id,exclude\nx,0",
        "item_id,exclude\nz,0\nx,0",
    ):
        review.write_text(text)
        with pytest.raises(ValueError):
            check_review(scores, folder, digest)
    review.write_text("item_id,exclude\nx,0\ny,0")
    assert check_review(scores, folder, digest)["residual_cap"] == 0
    path = folder / "plan.json"
    plan = json.loads(path.read_bytes())
    for changes in (
        {"prefix": ["x"]},
        {"sample": []},
        {"sample": ["z"]},
        {"sample": ["x", "x"]},
        {"sample": ["a"]},
        {"method": "other"},
    ):
        path.write_text(json.dumps(plan | changes))
        with pytest.raises(ValueError):
            check_review(scores, folder, sha256(path.read_bytes()).hexdigest())
    path.write_text(json.dumps(plan))
    scores.write_text(scores.read_text() + "u,0,0\n")
    with pytest.raises(ValueError):
        check_review(scores, folder, sha256(path.read_bytes()).hexdigest())
