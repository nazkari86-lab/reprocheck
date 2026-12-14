"""Every policy and every posterior is compared to direct tiny answer spaces."""

import json
import random
from fractions import Fraction
from itertools import product
from math import prod
from pathlib import Path

import pytest

from reprocheck import release_planner as plans
from reprocheck.cli import main

HERE = Path(__file__).resolve().parents[1]
TOY = HERE / "examples/release.json"


def test_cli_policy_limits(tmp_path, capsys):
    cmd = ["order-plan", "--tables", str(TOY)]
    assert main(cmd) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["recommended"] == [0, 0] and result["expected_only"] == [2, 2]
    assert result["options"][1]["votes"] == dict(extra="1/3", forced_probability="1/6")
    assert (
        main(cmd + ["--sha256", result["sha256"], "--max-forced", "2", "--max-extra-milli", "500"])
        == 0
    )
    more = json.loads(capsys.readouterr().out)
    assert more["max_expected_extra"] == "1/2"
    assert more["recommended"] != result["recommended"]
    for flags in (["--sha256", "f" * 64], ["--max-forced", "-1"], ["--max-extra-milli", "-1"]):
        assert main(cmd + flags) == 2
    bad = tmp_path / "extra"
    for text in ('{"fixed":[],"fixed":[]}', "[" * 1800 + "]" * 1800, "[]"):
        bad.write_text(text)
        assert main(cmd[:2] + [str(bad)]) == 2
    x = json.loads(TOY.read_bytes())
    for data in [
        dict(x, classes=4),
        dict(x, fixed=[[0, 0, 0]]),
        dict(x, order=[0, 1, 2]),
        dict(x, reference=[1, 0]),
    ]:
        with pytest.raises(ValueError):
            plans.build_channel(data)
    for cap in ["MAX_CELLS", "MAX_WORK", "MAX_OUTPUTS", "MAX_LAYER"]:
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(plans, cap, 0)
            with pytest.raises(ValueError):
                plans.build_channel(x)


def test_zero_signal_and_silent_release():
    x = json.loads(TOY.read_bytes())
    x["rows"] = [[str(i), 0, [1, 1, 1] if i % 2 else [-1, 0, -1]] for i in range(256)]
    x["fixed"] = [[0, 0, 0], [0, 0, 0]]
    c = plans.build_channel(x)
    out = plans.report(c, 0)
    assert out["recommended"] == [2, 2] and out["inert"] == 256
    assert all(r["outcomes"] == 1 and not r["max_forced"] for r in out["options"])
    row = next(iter(c.aggregate("votes", (1, 1)).values()))
    assert c.marginals("votes", row)[:2] == [Fraction(1, 2), Fraction(1, 5)]
    for cuts in [(True, 0), (-1, 0), (0, 3)]:
        with pytest.raises(ValueError):
            c.aggregate("votes", cuts)
    with pytest.raises(ValueError):
        plans._joint([0], [0], {0: 1}, (1, 2, 3), 1)


def test_equality_at_budget_and_tie_breaks():
    def row(a, b, risk, forced):
        return dict(
            cuts=[a, b],
            max_forced=forced,
            relations=5,
            votes=dict(extra=risk),
            uniform=dict(extra="1/5"),
        )

    options = [row(0, 1, "1/3", 0), row(2, 0, "2/5", 0), row(1, 0, "1/3", 0), row(2, 1, "1/4", 1)]
    assert plans.choose(options, Fraction(1, 3), 0) == [1, 0]
    assert plans.choose(options, Fraction(1, 3), 1) == [2, 1]
    with pytest.raises(ValueError):
        plans.choose(options, Fraction(1, 3) - Fraction(1, 10**50), 0)


def exhaustive(table):
    rows = table["rows"]
    domains = [sorted({0, 1, 2} - {t}) for _, t, _ in rows]
    totals = []
    for key in product(*domains):
        ranks = []
        for fixed in table["fixed"]:
            scores = [
                f + sum(row[2][j] == v for row, v in zip(rows, key, strict=True))
                for j, f in enumerate(fixed)
            ]
            ranks.append([sum(x > s for x in scores) for s in scores])
        weight = prod(1 + row[2].count(v) for row, v in zip(rows, key, strict=True))
        bits = [v == choices[1] for v, choices in zip(key, domains, strict=True)]
        totals.append((ranks, weight, bits))
    return totals


def test_exhaust_all_outputs():
    rng = random.Random(891119)
    for case in range(64):
        m, n = 2 + case % 4, 1 + case % 7
        table: dict = dict(
            classes=3,
            models=list(map(str, range(m))),
            fixed=[[rng.randrange(5) for _ in range(m)] for _ in range(2)],
            rows=[
                [str(i), rng.randrange(3), [rng.randrange(-1, 3) for _ in range(m)]]
                for i in range(n)
            ],
        )
        if case % 5 == 0:
            table["fixed"][1] = table["fixed"][0]
        totals = exhaustive(table)
        chan = plans.build_channel(table)
        options = plans.assess(chan)
        for prior in plans.PRIORS:
            gains = {}
            for option in options:
                a, b = option["cuts"]
                groups = {}
                for ranks, w, bits in totals:
                    weight = 1 if prior == "uniform" else w
                    event = (
                        tuple(i if i < a else a for i in ranks[0]),
                        tuple(i if i < b else b for i in ranks[1]),
                    )
                    r = groups.setdefault(event, [0] * (n + 1))
                    r[0] += weight
                    for i, high in enumerate(bits):
                        r[i + 1] += weight * high
                calc = chan.aggregate(prior, (a, b))
                assert calc.keys() == groups.keys() and len(calc) == option["outcomes"]
                den = sum(x[0] for x in groups.values())
                scale = sum(x[0] for x in calc.values())
                forced = {}
                credit = 0
                for event, row in groups.items():
                    mass = row[0]
                    assert mass * scale == calc[event][0] * den
                    assert chan.marginals(prior, calc[event]) == [
                        Fraction(v, mass) for v in row[1:]
                    ]
                    credit += sum(max(v, mass - v) for v in row[1:])
                    forced[event] = sum(v in (0, mass) for v in row[1:])
                gains[a, b] = Fraction(credit, den)
                assert gains[a, b] - gains[0, 0] == Fraction(option[prior]["extra"])
                assert Fraction(sum(groups[t][0] for t in groups if forced[t]), den) == Fraction(
                    option[prior]["forced_probability"]
                )
                assert max(forced.values()) == option["max_forced"]
                if wtn := option["witness"]:
                    assert forced[tuple(map(tuple, wtn))] == option["max_forced"] > 0
                if a:
                    assert gains[a, b] >= gains[a - 1, b]
                if b:
                    assert gains[a, b] >= gains[a, b - 1]
