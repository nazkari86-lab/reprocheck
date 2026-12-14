"""Whole-fold probability tables, guards, sampler grid and transcript boundaries."""

from fractions import Fraction as F
from itertools import product
import json
from math import lcm
from pathlib import Path

import pytest

from reprocheck.cli import main
from reprocheck.whole_test import SETTINGS, _profiles, whole_test


def test_all_profile_corners():
    for name, (m, q) in SETTINGS.items():
        for odd in (0, 1):
            item = _profiles()[name + "/" + str(odd)]
            assert (item["m"], item["q"]) == (m, q)
            rule = item["protected"]
            margin = item["margin"]
            # An all-tail offset is reachable for either parity. In the odd
            # case the preceding offset still touches the next smaller gap.
            assert F(margin["lower"]) <= F(margin["p"][-1]) <= F(margin["upper"])
            assert item["reference"]["direct"]["raw_upper"] == "1"
            p = list(map(F, rule["p"]))
            lo, hi = F(rule["lower"]), F(rule["upper"])
            assert len(p) == 9 and p[0] == 0 and min(p) >= 0 and max(p) <= 1
            assert 0 <= lo <= hi <= 1 and 4 * hi <= 5 * lo and 5 * hi - 4 * lo <= 1
            # Generate success counts by a Bernoulli walk on signed margins.
            for high in range(m + 1):
                probs = [1]
                for i in range(m):
                    a = q - 1 if i < high else 1
                    probs = [a * x + (q - a) * y for x, y in zip([0] + probs, probs + [0])]
                for r in range(-2 * m - 20 + odd, 21, 2):
                    chance = (
                        sum(z * p[min(8, abs(r + 2 * j) // 2)] for j, z in enumerate(probs)) / q**m
                    )
                    assert lo <= F(99, 100) * chance
                    assert F(99, 100) * chance + max(p) / 100 <= hi
            if name == "main":
                assert lo >= [F(3, 5), F(7, 20)][odd]


@pytest.mark.parametrize("setting", list(SETTINGS))
def test_draw_boundaries(tmp_path: Path, monkeypatch, setting):
    m, _ = SETTINGS[setting]
    label = tmp_path / "key"
    receipt = tmp_path / "out"
    for d in [m + 1, m + 2, m + 3, 41, 42]:
        rows = ["01"] * d + ["00", "11"]

        def run(release=None, check=None):
            return whole_test(["A", "B"], rows, "digest", setting, release, check)

        info = run()
        assert info["public_guard"] == (d < m + 2)
        p = list(map(F, info["probabilities"]))
        grid = lcm(*(x.denominator for x in p))
        response = {}
        for t in range(d + 1):
            g = abs(2 * t - d)
            label.write_text(json.dumps({"labels": "0" * t + "1" * (d - t) + "01"}))
            threshold = int(p[min(8, g // 2)] * grid)
            for v in {0, grid - 1, max(0, threshold - 1), min(grid - 1, threshold)}:
                draws = []

                def choose(n):
                    draws.append(n)
                    return v

                monkeypatch.setattr("reprocheck.whole_test.secrets.randbelow", choose)
                response = run(release=label)
                assert draws == [grid]
                assert set(response) == {
                    "certified",
                    "schema",
                    "profiles_sha256",
                    "setting",
                    "panel_sha256",
                }
                assert response["certified"] == (v < threshold)
                assert not response["certified"] or (g >= 2 and d >= m + 2)
        assert response
        receipt.write_text(json.dumps({**response, "certified": True}))
        if info["has_positive"]:
            assert run(check=receipt)["allowed"]
        else:
            with pytest.raises(ValueError, match="unreachable"):
                run(check=receipt)


def test_old_dependence_counterexample():
    data = _profiles()["example/0"]["protected"]
    p = list(map(F, data["p"]))
    for eps in [F(0), F(1, 324000000)]:

        def rate(first, policy):
            total = F(0)
            for x in product([0, 1], repeat=4):
                s = sum(x)
                w = F(2 ** (4 - s), 81) + 4 * eps * (-1) ** (first + s)
                total += w * policy[abs(3 - s - first)]
            return total

        def odds(policy):
            return (1 - rate(1, policy)) / (1 - rate(0, policy))

        assert (odds([0, 1, F(9, 23), 1]) > F(5, 4)) == (eps > 0)
        assert F(4, 5) <= odds(p) <= F(5, 4)


def test_whole_command(tmp_path: Path, capsys):
    panel = tmp_path / "panel"
    key = tmp_path / "key"
    msg = tmp_path / "msg"
    panel.write_text(json.dumps(dict(models=["a", "b"], rows=["10"] * 20000)))
    key.write_text(json.dumps(dict(labels="1" * 10001 + "0" * 9999)))
    cmd = ["order-gap", "--panel", str(panel), "--whole-test", "main"]

    def ok(args):
        assert main(cmd + args) == 0
        return json.loads(capsys.readouterr().out)

    assert ok([])["disagreements"] == 20000
    receipt = ok(["--release", str(key)])
    assert receipt["certified"]
    msg.write_text(json.dumps(receipt))
    assert ok(["--check", str(msg)])["allowed"]
    for args in (
        ["--known", "0"],
        ["--factor", "2"],
        ["--private-coin", "preserve"],
        ["--prior-denominator", "3"],
        ["--min-gap", "3"],
    ):
        assert main(cmd + args) == 2
        capsys.readouterr()
    for change in [
        dict(certified=1),
        dict(setting="smaller"),
        dict(draw=3),
        dict(profiles_sha256="0" * 64),
    ]:
        msg.write_text(json.dumps({**receipt, **change}))
        assert main(cmd + ["--check", str(msg)]) == 2
        capsys.readouterr()
    key.write_text('{"labels":"0"}')
    assert main(cmd + ["--release", str(key)]) == 2
    capsys.readouterr()
    assert main(cmd[:3]) == 2
    capsys.readouterr()
