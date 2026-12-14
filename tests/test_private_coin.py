"""Coverage, transcript discipline and all-context checks without a random seed."""

from fractions import Fraction
from itertools import product
from math import prod
from pathlib import Path
import json

import pytest

from reprocheck.cli import main
from reprocheck.conditional_gap import plan
from reprocheck.private_coin import optimize


def test_exact_bounds():
    for d in range(33):
        previous = Fraction(1)
        for q in (3, 6, 10):
            rule = plan(d, prior=q)
            keep = optimize(d, "preserve", q)
            free = optimize(d, "unrestricted", q)
            assert (
                0
                <= Fraction(rule.report("optimal")["fair_probability"])
                <= keep.fair
                <= free.fair
                <= previous
            )
            previous = free.fair
            for g in range(d % 2, d + 1, 2):
                assert int(g in rule.gaps("optimal")) <= keep.probabilities[g] <= int(g >= 2)
                assert 0 <= free.probabilities[g] <= int(g >= 2)
    assert optimize(6, "preserve").fair == Fraction(211, 368)
    assert optimize(6, "unrestricted").fair == Fraction(367, 592)
    assert optimize(6, "preserve").probabilities[4] == Fraction(9, 23)
    assert optimize(6, "unrestricted", 6).fair == 0
    assert plan(4, prior=6).report("direct")["worst_odds_factor"] == "10"
    with pytest.raises(ValueError):
        optimize(3, "test")
    with pytest.raises(ValueError):
        plan(3, prior=0)


@pytest.mark.parametrize("q", [3, 6, 10])
def test_endpoint_enumeration(q):
    # At most one other known bit. Count complete assignments directly,
    # holding the target at zero and one under identical facts.
    for d in range(1, 8):
        for mode in ["preserve", "unrestricted"]:
            rule = optimize(d, mode, q)
            for fixed in ([], [0], [1]):
                n = d - 1 - len(fixed)
                if n < 0:
                    continue
                for rates in product([1, q - 1], repeat=n):
                    a, b = Fraction(0), Fraction(0)
                    for bits in product([0, 1], repeat=n):
                        mass = prod(p if bit else q - p for p, bit in zip(rates, bits, strict=True))
                        g = 2 * (sum(bits) + sum(fixed)) - d
                        a += mass * rule.probabilities[abs(g)]
                        b += mass * rule.probabilities[abs(g + 2)]
                    for i, j in [(a, b), (b, a)]:
                        assert 4 * i <= 5 * j and 4 * (q**n - i) <= 5 * (q**n - j)


def test_sampler(monkeypatch):
    keep = optimize(6, "preserve")
    calls = []

    def fake(bound):
        calls.append(bound)
        return (len(calls) - 1) % bound

    monkeypatch.setattr("reprocheck.private_coin.secrets.randbelow", fake)
    for g, total in [(0, 0), (2, 23), (4, 9), (6, 23)]:
        assert sum(keep.sample(g) for _ in range(23)) == total
    assert calls == [23] * 92


def test_panel_command(tmp_path: Path, capsys, monkeypatch):
    path = tmp_path / "p.json"
    path.write_text(json.dumps(dict(models=["one", "two"], rows=["10"] * 6 + ["11"])))
    key = tmp_path / "k.json"
    key.write_text('{"labels":"0111111"}')
    result = tmp_path / "r.json"
    base = ["order-gap", "--panel", str(path)]
    keep = ["--private-coin", "preserve"]

    def ok(extra):
        assert main(base + extra) == 0
        return json.loads(capsys.readouterr().out)

    cert = ok(keep)
    assert cert["channel"]["probabilities"]["4"] == "9/23"
    for draw, flag in [(8, True), (9, False)]:
        monkeypatch.setattr("reprocheck.private_coin.secrets.randbelow", lambda n: draw)
        proof = ok([*keep, "--release", str(key)])
        assert set(proof) == {
            "panel_sha256",
            "schema",
            "known",
            "min_gap",
            "odds_factor",
            "policy",
            "certified",
        }
        assert proof["certified"] is flag
        result.write_text(json.dumps(proof))
        assert ok([*keep, "--check", str(result)])["allowed"]
    for bad in (
        [],
        ["--private-coin", "unrestricted"],
        [*keep, "--prior-denominator", "6"],
        [*keep, "--known", "2"],
    ):
        assert main(base + bad + ["--check", str(result)]) == 2
        capsys.readouterr()
    wide = ok([*keep, "--prior-denominator", "6", "--release", str(key)])
    assert wide["prior_denominator"] == 6 and not wide["certified"]
    result.write_text(json.dumps({**wide, "certified": True}))
    assert main(base + keep + ["--prior-denominator", "6", "--check", str(result)]) == 2
    capsys.readouterr()
    assert ok(["--prior-denominator", "10"])["schema"] == "reprocheck.gap.box.v1"
