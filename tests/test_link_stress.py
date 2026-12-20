import hashlib
import json
import random
from itertools import combinations, permutations, product

import pytest

from reprocheck.cli import main
from reprocheck.link_bounds import verdict
from reprocheck.link_stress import stress_csv


def write_rows(path, blocks):
    lines = ["block,a,b,accepted"]
    for i, block in enumerate(blocks):
        for a, b, labels in block:
            encoded = "|".join(map(str, sorted(labels))) or "-"
            lines.append(f"{i},{a},{b},{encoded}")
    path.write_text("\n".join(lines) + "\n")


def oracle(blocks, k):
    options = []
    for block in blocks:
        perms = list(permutations(range(len(block))))
        a_hits = [sum(a in block[j][2] for (a, _, _), j in zip(block, p)) for p in perms]
        b_hits = [sum(b in block[j][2] for (_, b, _), j in zip(block, p)) for p in perms]
        shared = [a - b for a, b in zip(a_hits, b_hits)]
        independent = [a - b for a, b in product(a_hits, b_hits)]
        options.append((shared, independent))
    scores = []
    for size in range(k + 1):
        for damaged in combinations(range(len(blocks)), size):
            choices = [set(pair[int(i in damaged)]) for i, pair in enumerate(options)]
            scores.extend(map(sum, product(*choices)))
    return min(scores), max(scores)


def test_random_oracle(tmp_path):
    rng = random.Random(785)
    path = tmp_path / "rows.csv"
    for _ in range(35):
        blocks = [
            [
                (rng.randrange(3), rng.randrange(3), {j for j in range(3) if rng.randrange(2)})
                for _ in range(rng.randrange(1, 4))
            ]
            for _ in range(3)
        ]
        blocks[0][0][2].add(0)
        write_rows(path, blocks)
        result = stress_csv(path)
        expected = [oracle(blocks, k) for k in range(4)]
        assert result["curve"] == [
            {"k": k, "min_gap": lo, "max_gap": hi, "order": verdict(lo, hi)}
            for k, (lo, hi) in enumerate(expected)
        ]
        lo, hi = expected[0]
        loss = (
            next((k for k, (lower, _) in enumerate(expected) if lower <= 0), None)
            if lo > 0
            else next((k for k, (_, h) in enumerate(expected) if h >= 0), None)
            if hi < 0
            else 0
        )
        assert result["first_loss"] == loss
        if loss:
            assert len(result["critical_blocks"]) == loss


def test_loss_reversal_and_ties(tmp_path):
    path = tmp_path / "rows.csv"
    uncertain = [(0, 0, {0}), (1, 1, set())]
    lead = [(0, 1, {0})]
    write_rows(path, [lead, uncertain, uncertain])
    result = stress_csv(path)
    assert result["first_loss"] == 1
    assert result["critical_blocks"] == [2]
    assert result["curve"][2]["min_gap"] == -1
    write_rows(path, [[(b, a, labels) for a, b, labels in block] for block in [lead, uncertain]])
    assert stress_csv(path)["first_loss"] == 1
    write_rows(path, [lead])
    assert stress_csv(path)["first_loss"] is None
    write_rows(path, [uncertain])
    assert stress_csv(path)["first_loss"] == 0
    assert stress_csv(path)["critical_blocks"] == []


def test_cli(tmp_path, capsys):
    path = tmp_path / "rows.csv"
    write_rows(path, [[(0, 1, {0})]])
    assert main(["link-stress", "--rows", str(path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert (result["blocks"], result["rows"], result["retained"]) == (1, 1, 1)
    path.write_text("invalid")
    assert main(["link-stress", "--rows", str(path)]) == 2
    with pytest.raises(ValueError):
        stress_csv(path)
