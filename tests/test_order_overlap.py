"""Compare all three set sizes and every one-item projection with enumeration."""

import json
import random
from itertools import product
from pathlib import Path

import pytest

from reprocheck import order_overlap
from reprocheck.cli import main

TOY = Path(__file__).resolve().parents[1] / "examples/two-orders.json"


def test_linked_example_and_bad_packets(tmp_path, capsys, monkeypatch):
    cmd = ["order-overlap", "--views", str(TOY)]
    assert main(cmd) == 0
    result = json.loads(capsys.readouterr().out)
    a, b, ab = [result["counts"][j] for j in ("A", "B", "AB")]
    assert a["keys"] == "2" and b["keys"] == "3" and ab["keys"] == "1"
    assert not a["forced"] and not b["forced"] and ab["forced"] == ["q1", "q2"]
    assert ab["larger_class_keys"] == ["1", "0"]
    assert main(cmd + ["--sha256", result["sha256"]]) == 0
    assert main(cmd + ["--sha256", "0" * 64]) == 2
    bad = tmp_path / "bad"
    for data in ("{", "[]", '{"A":1,"A":2}', "[" * 1600 + "]" * 1600):
        bad.write_text(data)
        assert main(cmd[:2] + [str(bad)]) == 2
    toy = json.loads(TOY.read_bytes())
    for packet in (
        dict(toy, classes=4),
        dict(toy, A=None),
        dict(toy, B=dict(toy["B"], top=True)),
        dict(toy, B=dict(toy["B"], fixed=[2])),
        dict(toy, B=dict(toy["B"], order=[[1, 1]])),
        dict(toy, reference=[1, 0]),
    ):
        with pytest.raises(ValueError):
            order_overlap.count_orders(packet)
    monkeypatch.setattr(order_overlap, "MAX_STATES", 3)
    with pytest.raises(ValueError, match="budget"):
        order_overlap.count_orders(toy)


def test_maximum_degeneracy_and_impossible_joint():
    toy = json.loads(TOY.read_bytes())
    toy["B"] = dict(toy["A"], order=[[0]])
    result = order_overlap.count_orders(toy)
    assert result["counts"]["AB"]["keys"] == "0"
    assert result["counts"]["AB"]["forced"] == []
    toy["rows"] = [[str(i), 1, [-1, 1, -1]] for i in range(256)]
    toy["A"] = toy["B"] = dict(fixed=[1, 2, 2], order=[[1, 2]], top=2)
    result = order_overlap.count_orders(toy)
    assert result["inert_rows"] == 256 and result["states"] == 1
    assert result["counts"]["AB"]["keys"] == str(1 << 256)
    assert result["counts"]["A"]["larger_class_keys"] == [str(1 << 255)] * 256


def test_exhaust_all_small_orders_and_supports():
    rng = random.Random(98121)
    for case in range(180):
        m, n = 2 + case % 5, 1 + case % 8
        rows = [
            [str(i), rng.randrange(3), [rng.randrange(-1, 3) for _ in range(m)]] for i in range(n)
        ]
        domains = [sorted({0, 1, 2} - {old}) for _, old, _ in rows]
        data: dict = dict(classes=3, rows=rows, models=list(map(str, range(m))))
        possible = {}
        for view in ("A", "B"):
            fixed = [rng.randrange(6) for _ in range(m)]
            k = rng.randint(1, m)

            def ordered(key):
                scores = [
                    fixed[j] + sum(x == row[2][j] for x, row in zip(key, rows, strict=True))
                    for j in range(m)
                ]
                threshold = sorted(scores, reverse=True)[k - 1]
                return [
                    [i for i, v in enumerate(scores) if v == s]
                    for s in sorted(set(scores), reverse=True)
                    if s >= threshold
                ]

            order = ordered([rng.choice(d) for d in domains])
            data[view] = dict(fixed=fixed, top=k, order=order)
            possible[view] = {key for key in product(*domains) if ordered(key) == order}
        possible["AB"] = possible["A"] & possible["B"]
        report = order_overlap.count_orders(data)
        for name, keys in possible.items():
            row = report["counts"][name]
            assert int(row["keys"]) == len(keys)
            assert row["larger_class_keys"] == [
                str(sum(t[i] == d[1] for t in keys)) for i, d in enumerate(domains)
            ]
            assert row["forced"] == [str(i) for i in range(n) if len({t[i] for t in keys}) == 1]
