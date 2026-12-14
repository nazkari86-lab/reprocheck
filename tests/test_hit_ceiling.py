"""All binary keys and arbitrary stopped child subsets, independent of the solver."""

from collections import defaultdict
from itertools import combinations, product
import json
from math import prod
from pathlib import Path
import random

import pytest

from reprocheck.cli import main
from reprocheck.hit_ceiling import Ceiling
from reprocheck.stopping import channel, pairs

EXAMPLE = Path(__file__).resolve().parents[1] / "examples"
COUNTER = ["0011"] * 3 + ["0110"] * 2 + ["0111"] * 2 + ["0101", "0100"]


def all_keys(rows):
    for key in product("01", repeat=len(rows)):
        scores = [
            sum(x == y for x, y in zip(col, key, strict=True)) for col in zip(*rows, strict=True)
        ]
        order = tuple(sum(a > b for a in scores) for b in scores)
        yield order, key, prod(row.count(x) + 1 for row, x in zip(rows, key, strict=True))


def maximum(rows, group, weighted=True):
    if not group:
        return 0
    options = []
    for i, row in enumerate(rows):
        weights = [sum(w if weighted else 1 for _, key, w in group if key[i] == x) for x in "01"]
        pre = [row.count(x) + 1 if weighted else 1 for x in "01"]
        choices = []
        for tie in [0, 1]:
            first = max(range(2), key=lambda x: (pre[x], x == tie))
            last = max(range(2), key=lambda x: (weights[x], x == tie))
            choices.append((str(first), str(last)))
        options.append(choices)
    return max(
        sum(
            max(int(x == b) - int(x == a) for a, b in choices)
            for x, choices in zip(key, options, strict=True)
        )
        for _, key, _ in group
    )


def test_union_is_not_closed():
    data = list(all_keys(COUNTER))
    audit = Ceiling(COUNTER, channel(COUNTER))
    for k, ranks, size, worst in [
        (2, (0, 0, 2, 2), 43, 9),
        (3, (0, 0, 3, 2), 15, 8),
        (3, (0, 0, 2, 3), 28, 7),
    ]:
        group = [x for x in data if tuple(min(a, k) for a in x[0]) == ranks]
        assert len(group) == size and maximum(COUNTER, group) == worst
        assert all(len(set(v)) == 2 for v in zip(*(x[1] for x in group), strict=True))
        orders = list({x[0] for x in group})
        assert audit.allowed(orders, 8, False) == (k == 3)
    route = audit.optimize(8).route
    assert route[(0, 0, 3, 2)][0] == route[(0, 0, 2, 3)][0] == 3


def oracle(rows, limit, half, both=False):
    data = list(all_keys(rows))
    m = len(rows[0])

    def good(group):
        if not group:
            return True
        w = sum(x[2] for x in group)
        for i, r in enumerate(rows):
            for b in "01":
                ok = [v for _, key, v in group if key[i] == b]
                if (
                    not ok
                    or half
                    and (4 * len(ok) < len(group) or 2 * (m + 2) * sum(ok) < (1 + r.count(b)) * w)
                ):
                    return False
        return maximum(rows, group) <= limit and (not both or maximum(rows, group, False) <= limit)

    def best(group, k):
        count = sum(min(u, v) < k for u, v in combinations(group[0][0], 2))
        if k == m - 1:
            return count * sum(x[2] for x in group) if good(group) else -1
        blocks = defaultdict(list)
        for x in group:
            blocks[tuple(min(j, k + 1) for j in x[0])].append(x)
        branches = list(blocks.values())
        values = [best(b, k + 1) for b in branches]
        optimum = -1
        for bits in product([True, False], repeat=len(branches)):
            sub = [v for v, b in zip(values, bits, strict=True) if b]
            if -1 in sub:
                continue
            stop = [x for b, g in zip(bits, branches, strict=True) if not b for x in g]
            if good(stop):
                optimum = max(optimum, sum(sub) + count * sum(x[2] for x in stop))
        return optimum

    audit = Ceiling(rows, channel(rows), both)
    solution = audit.optimize(limit, half)
    groups = defaultdict(list)
    for x in data:
        k, prefix = solution.route[x[0]]
        assert prefix == tuple(min(a, k) for a in x[0])
        groups[k, prefix].append(x)
    for p in [0, 1]:
        assert audit.bounds(solution, p) == {
            node: maximum(rows, g, p == 1) for node, g in groups.items()
        }
    assert all(good(g) for g in groups.values())
    assert sum(pairs(n) * sum(x[2] for x in g) for n, g in groups.items()) == best(data, 0)


@pytest.mark.parametrize("half", [True, False])
def test_oracle(half):
    rng = random.Random(480)
    for m in (2, 3, 4):
        for j in range(18):
            rows = ["".join(rng.choices("01", k=m)) for _ in range(rng.randint(1, 7))]
            oracle(rows, j % 4, half, j % 3 == 0)
    oracle(["1111", "0000"], 0, half)
    oracle(json.loads((EXAMPLE / "stop.json").read_bytes())["rows"], 1, half)


def test_command(tmp_path, capsys):
    panel = EXAMPLE / "stop.json"
    cmd = ["order-stop", "--panel", str(panel), "--max-gain", "1"]

    def success(args):
        assert main(args) == 0
        return json.loads(capsys.readouterr().out)

    report = success(cmd)
    assert report["worst_extra_hits"]["pool"] == 7
    assert report["worst_extra_hits"]["capped"] == 1
    assert report["uniform_sensitivity"] == 8
    two = success(cmd + ["--also-uniform"])
    assert two["uniform_sensitivity"] <= 1 and two["worst_extra_hits"]["capped"] <= 1
    assert main(cmd[:-2] + ["--also-uniform"]) == 2
    assert max(x["worst_extra_hits"] for x in report["outputs"]) == 1
    receipt = success(cmd + ["--release", str(EXAMPLE / "stop-key.json")])
    assert set(receipt) == {
        "panel_sha256",
        "policy",
        "rule",
        "depth",
        "ranks",
        "max_gain",
        "observer",
    }
    check = tmp_path / "receipt.json"
    check.write_text(json.dumps(receipt))
    assert success(cmd + ["--check", str(check)])["allowed"]
    assert main(cmd + ["--also-uniform", "--check", str(check)]) == 2
    eq = cmd + ["--ties-only"]
    stats = success(eq)
    assert stats["pairs"] == [[0, 3], [1, 2]]
    report_eq = success(eq + ["--release", str(EXAMPLE / "stop-key.json")])
    assert "ranks" not in report_eq and "keys" not in report_eq and len(report_eq["equal"]) == 2
    check.write_text(json.dumps(report_eq))
    assert success(eq + ["--check", str(check)])["allowed"]
    for field, val in [("equal", [0, True]), ("pairs", []), ("ranks", [1, 2])]:
        check.write_text(json.dumps({**report_eq, field: val}))
        assert main(eq + ["--check", str(check)]) == 2
    assert main(eq + ["--pool"]) == 2
    assert main(cmd[:-2] + ["--ties-only"]) == 2
    assert main(eq + ["--release", str(check)]) == 2
    assert main(cmd[:-1] + ["2", "--check", str(check)]) == 2
    for field, v in [("observer", "uniform"), ("max_gain", True), ("depth", 99)]:
        check.write_text(json.dumps({**receipt, field: v}))
        assert main(cmd + ["--check", str(check)]) == 2
    for n in [-1, 33]:
        assert main(cmd[:-1] + [str(n)]) == 2
    for rows in [["00000"], ["0001"] * 33]:
        check.write_text(json.dumps({"models": [], "rows": rows}))
        assert main(["order-stop", "--panel", str(check), "--max-gain", "1"]) == 2


def test_sharp_margin_and_ties():
    for g in range(1, 8):
        rows = ["01"] * (g + 2)
        records = list(all_keys(rows))
        # Announce the side only at the specified absolute margin.
        for b in "01":
            group = [x for x in records if x[1].count(b) == 1]
            assert maximum(rows, group, False) == g + 1
        rest = [x for x in records if min(x[1].count("0"), x[1].count("1")) != 1]
        assert maximum(rows, rest, False) == 0


def test_fixed_questions():
    rng = random.Random(481)
    for _ in range(30):
        rows = ["".join(rng.choices("01", k=4)) for _ in range(rng.randint(1, 7))]
        items = list(all_keys(rows))
        candidates = [
            (a, b)
            for a, b in combinations(range(4), 2)
            if len({o[a] == o[b] for o, _, _ in items}) == 2
        ]
        valid = []
        for n in range(len(candidates) + 1):
            for subset in combinations(candidates, n):
                groups = defaultdict(list)
                for o, key, w in items:
                    groups[tuple(o[i] == o[j] for i, j in subset)].append((o, key, w))
                assert all(maximum(rows, x, False) == 0 for x in groups.values())
                if all(maximum(rows, x, True) <= 1 for x in groups.values()):
                    valid.append(subset)
        audit = Ceiling(rows, channel(rows), True)
        pairs_eq, _ = audit.questions(1)
        assert pairs_eq == min(valid, key=lambda q: (-len(q), q))
