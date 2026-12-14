"""Exhaust all partial assignments on small panels including cutoff ties."""

import json
import random
from itertools import combinations, product
from pathlib import Path

import pytest

from reprocheck.batch_order import rank
from reprocheck.cli import main
from reprocheck.key_radius import radius
from reprocheck.key_sets import Items

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
P = Items.parse(json.loads((EXAMPLES / "key-panel.json").read_bytes()))


def test_radius_example_and_pins(capsys, tmp_path):
    cmd = ["order-radius", "--top", "1", "--panel", str(EXAMPLES / "key-panel.json"), "--witness"]
    example = cmd + [str(EXAMPLES / "key-center.json")]
    assert main(example) == 0
    v = json.loads(capsys.readouterr().out)
    assert not v["exact"] and (v["lower"], v["upper"]) == (0, 1)
    assert v["order"] == [["North", "West"]] and v["obstruction"]["best_slack"] < 0
    assert main(example + ["--sha256", v["sha256"]]) == 0
    assert main(example + ["--sha256", v["sha256"], "--top", "2"]) == 2
    bad = tmp_path / "invalid"
    for data in ["[]", '{"center":[],"center":[]}', "[" * 1800 + "]" * 1800]:
        bad.write_text(data)
        assert main(cmd + [str(bad)]) == 2


@pytest.mark.parametrize("x", [[0, True], [2, 1], [-1, 0], [], [0], None, "01"])
def test_center_invalid(x):
    with pytest.raises(ValueError):
        radius(P, x, 1)


def test_all_small_projections():
    rng = random.Random(7744)
    for case in range(94):
        c = 2 + case % 3
        n = 1 + case % 5
        m = 2 + case % 4
        k = rng.randrange(1, m + 1)
        panel = Items.parse(
            dict(
                classes=c,
                models=list(map(str, range(m))),
                fixed=[rng.randrange(6) for _ in range(m)],
                rows=[
                    [str(i), rng.randrange(c), [rng.randrange(-1, c) for _ in range(m)]]
                    for i in range(n)
                ],
            )
        )
        choices = [[j for j in range(c) if j != v] for v in panel.old]
        center = [rng.choice(row) for row in choices]
        target = rank(panel.totals(center), k)
        output = radius(panel, center, k)
        worlds = [w for w in product(*choices) if rank(panel.totals(list(w)), k) == target]
        actual = n
        for size in range(n + 1):
            missed = False
            for ids in combinations(range(n), size):
                projected = {tuple(w[i] for i in ids) for w in worlds}
                if len(projected) < (c - 1) ** size:
                    missed = True
                    break
            if missed:
                actual = size - 1
                break
        assert output["lower"] <= actual <= output["upper"]
        if output["obstruction"]:
            obstruction = output["obstruction"]
            assert len(obstruction["assigned"]) == output["upper"] + 1
            assert all(any(w[int(i)] != v for i, v in obstruction["assigned"]) for w in worlds)
        else:
            assert output["upper"] == n
        if output["exact"]:
            assert actual == output["lower"]


def test_archived_top_five_bounds():
    path = EXAMPLES.parent / "benchmarks"
    records = json.loads((path / "sealed_rank/centers.json").read_bytes())
    sources = json.loads((path / "key_sets/panels.json").read_bytes())
    for key, row in records.items():
        p = Items.parse(sources[key]["panel"])
        v = radius(p, row["center"], 5)
        assert v["order"] == [[p.names[j] for j in tier] for tier in row["order"]]
        assert v["exact"] and v["lower"] == row["lower"] == row["upper"]
        if (w := row["obstruction"]) is not None:
            assert [[p.ids[i], value] for i, value in w["assigned"]] == v["obstruction"]["assigned"]
            assert w["best_slack"] == v["obstruction"]["best_slack"]
