"""Small-key oracle independent of polynomial grouping and odds optimizer."""

from fractions import Fraction
from itertools import product
from math import prod
import json
from pathlib import Path

import pytest
from reprocheck.cli import main
from reprocheck.conditional_gap import plan


def exhaustive(d, s, minimum, factor):
    levels = [v for v in range(d % 2, d + 1, 2) if v >= minimum]
    ranked = []
    for bitset in range(1 << len(levels)):
        accepted = {g for j, g in enumerate(levels) if bitset >> j & 1}
        counts = sum(abs(d - 2 * sum(y)) in accepted for y in product(range(2), repeat=d))
        worst = Fraction(1)
        for fixed in range(min(s, d - 1) + 1):
            n = d - fixed - 1
            for observed in product(range(2), repeat=fixed):
                for priors in product((1, 2), repeat=n):
                    table = [[0, 0], [0, 0]]
                    for key in product(range(2), repeat=n):
                        w = prod(p if x else 3 - p for x, p in zip(key, priors, strict=True))
                        for bit in (0, 1):
                            g = abs(2 * (sum(observed) + sum(key) + bit) - d)
                            table[g in accepted][bit] += w
                    for low, high in table:
                        if low == high:
                            continue
                        if min(low, high) == 0:
                            worst = None
                        elif worst is not None:
                            worst = max(worst, Fraction(max(low, high), min(low, high)))
        if worst is not None and worst <= factor:
            ranked.append((-counts, bitset, sorted(accepted), str(worst)))
    return min(ranked)


@pytest.mark.parametrize("d", range(8))
def test_all_masks(d):
    for s, minimum, factor in [
        (1, 2, Fraction(5, 4)),
        (0, 1, Fraction(2)),
        (2, 3, Fraction(3, 2)),
        (1, 2, Fraction(1)),
    ]:
        exact = exhaustive(d, s, minimum, factor)
        r = plan(d, s, minimum, factor)
        report = r.report("optimal")
        assert (
            -report["fair_keys"],
            r.choices["optimal"],
            report["gaps"],
            report["worst_odds_factor"],
        ) == exact
        for method in ["optimal", "modular", "parity", "silent"]:
            assert r.report(method)["admissible"]


def test_nonmonotone_and_context():
    assert plan(4).gaps("optimal") == [2]
    assert plan(4).report("optimal")["worst_odds_factor"] == "5/4"
    assert plan(4).report("direct")["worst_odds_factor"] == "4"
    assert plan(2).report("direct")["worst_odds_factor"] == "infinite"
    assert plan(2).gaps("optimal") == []
    assert plan(9).gaps("optimal") == [3, 7]
    for d in range(33):
        r = plan(d)
        a, b, c = [r.report(m) for m in ["optimal", "modular", "parity"]]
        assert a["fair_keys"] >= b["fair_keys"] >= c["fair_keys"]
        assert r.report("optimal")["admissible"]
        assert plan(d, 32).gaps("optimal") == []
    for args in ((33, 1, 2), (-1, 0, 2), (4, 33, 1), (4, -1, 2), (4, 1, 0), (4, 1, 33)):
        with pytest.raises(ValueError):
            plan(*args)


def test_joint_side_leak():
    models = ("0000", "1111", "1100", "0011")
    fibers = {}
    for key in product("01", repeat=4):
        a, b, c, d = [sum(x == y for x, y in zip(key, r, strict=True)) for r in models]
        fibers.setdefault((a == b, c == d), []).append("".join(key))
    assert fibers[False, True] == ["0000", "1111"]
    for j, t, i, v in product(range(2), range(2), range(4), "01"):
        group = [y for flags, keys in fibers.items() if flags[j] == t for y in keys if y[i] == v]
        assert all({k[u] for k in group} == set("01") for u in range(4) if u != i)


def test_public_command(tmp_path, capsys):
    folder = Path(__file__).resolve().parents[1] / "examples"
    cmd = ["order-gap", "--panel", str(folder / "gap.json")]
    out = tmp_path / "receipt.json"

    def ok(extra):
        assert main(cmd + extra) == 0
        return json.loads(capsys.readouterr().out)

    report = ok([])
    assert report["disagreements"] == 9
    receipt = ok(["--release", str(folder / "gap-key.json")])
    assert set(receipt) == {
        "schema",
        "panel_sha256",
        "known",
        "min_gap",
        "odds_factor",
        "certified",
    }
    assert receipt["certified"]
    out.write_text(json.dumps(receipt))
    assert ok(["--sha256", receipt["panel_sha256"], "--check", str(out)])["allowed"]
    for extra in (
        ["--factor", "1/2"],
        ["--factor", "1/0"],
        ["--factor", "0.3"],
        ["--known", "-1"],
        ["--min-gap", "0"],
        ["--sha256", "bad"],
        ["--known", "0", "--check", str(out)],
        ["--release", str(out)],
    ):
        assert main(cmd + extra) == 2
    for field, value in [("schema", "unknown"), ("certified", 1), ("known", True), ("odd", None)]:
        out.write_text(json.dumps({**receipt, field: value}))
        assert main(cmd + ["--check", str(out)]) == 2
    for content in ['{"labels":"00"}', '{"labels":"222222222222"}', "[" * 1300]:
        out.write_text(content)
        assert main(cmd + ["--release", str(out)]) == 2
    for content in [
        '{"rows":["02"],"models":["A","B"]}',
        '{"models":["A","A"],"rows":["01"]}',
        json.dumps(dict(rows=["01"] * 33, models=["A", "B"])),
        " " * 262145,
        "{}",
    ]:
        out.write_text(content)
        assert main(["order-gap", "--panel", str(out)]) == 2
