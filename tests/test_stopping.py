"""Exhaustive tiny-key oracle, including policy selection and subset optimality."""

import json
import random
from collections import defaultdict
from itertools import combinations, product
from math import prod
from pathlib import Path

import pytest

from reprocheck.cli import main
from reprocheck.stopping import channel, pairs, policies, pooled

HERE = Path(__file__).resolve().parents[1] / "examples"
PANEL = HERE / "stop.json"
KEY = HERE / "stop-key.json"


def test_same_printed_order_different_fiber():
    e = channel(json.loads(PANEL.read_bytes())["rows"])
    r = policies(e, False)
    order = (1, 2, 3, 0)
    node = (2, (1, 2, 2, 0))
    assert r["tree"].route[order] == r["local"].route[order] == node
    assert r["tree"].groups[node][0][0] == 13
    assert r["local"].groups[node][0][0] == 4
    assert r["local"].failed[node] == [0, 1, 2, 7]
    assert not r["tree"].failed[node] and pairs(node) == 5


def test_cli_only_emits_one_leaf(tmp_path, capsys):
    cmd = ["order-stop", "--panel", str(PANEL)]
    path = tmp_path / "receipt"

    def success(extra):
        assert main(cmd + extra) == 0
        return json.loads(capsys.readouterr().out)

    for extra in ([], ["--half"], ["--pool"], ["--pool", "--half"]):
        stats = success(extra)
        shown = success(extra + ["--release", str(KEY)])
        assert set(shown) == {"panel_sha256", "policy", "rule", "depth", "ranks"}
        assert stats["possible_orders"] == 34
        assert stats["policies"][shown["policy"]]["max_violating_rows"] == 0
        if not extra:
            assert shown["ranks"] == [1, 2, 2, 0] and shown["depth"] == 2
        path.write_text(json.dumps(shown))
        assert success(extra + ["--sha256", shown["panel_sha256"], "--check", str(path)])["allowed"]
        for bad in [
            dict(shown, ranks=[1, 2, 3, 0], depth=99),
            dict(shown, depth=True),
            dict(shown, rule="unknown"),
            dict(shown, extra=0),
        ]:
            path.write_text(json.dumps(bad))
            assert main(cmd + extra + ["--check", str(path)]) == 2
    for bad in ["{}", '{"labels":"12"}', '{"labels":[]}', "[" * 1300 + "]" * 1300]:
        path.write_text(bad)
        assert main(cmd + ["--release", str(path)]) == 2
    assert main(cmd + ["--sha256", "a" * 64]) == 2
    for bad in [
        {"rows": ["10"], "models": ["A", "A"]},
        {"models": ["A", "B"], "rows": ["01"], "labels": "1"},
    ]:
        path.write_text(json.dumps(bad))
        assert main(["order-stop", "--panel", str(path)]) == 2
    path.write_text(" " * 70000)
    assert main(["order-stop", "--panel", str(path)]) == 2
    for rows in [[], ["00"] * 65, ["111111"], ["2a"], ["00", "001"], [1]]:
        with pytest.raises(ValueError):
            channel(rows)
    with pytest.raises(ValueError):
        pooled(channel(["00000"]), True)


def oracle(rows, half):
    n, m = len(rows), len(rows[0])
    data = []
    for key in product("01", repeat=n):
        h = [sum(x == y for x, y in zip(v, key, strict=True)) for v in zip(*rows, strict=True)]
        order = tuple(sum(y > x for y in h) for x in h)
        weight = prod(1 + r.count(x) for r, x in zip(rows, key, strict=True))
        data.append((order, key, weight))

    def good(group):
        if not group:
            return True
        w = sum(row[2] for row in group)
        for i, r in enumerate(rows):
            for label in "01":
                sub = [v for _, k, v in group if k[i] == label]
                if (
                    not sub
                    or half
                    and (
                        4 * len(sub) < len(group)
                        or 2 * (m + 2) * sum(sub) < (r.count(label) + 1) * w
                    )
                ):
                    return False
        return True

    def utility(order, k):
        return sum(min(a, b) < k for a, b in combinations(order, 2))

    def best(group, k):
        if not good(group):
            return -1
        value = utility(group[0][0], k)
        if k == m - 1:
            return sum(x[2] for x in group) * value
        children = defaultdict(list)
        for x in group:
            children[tuple(min(k + 1, r) for r in x[0])].append(x)
        groups = list(children.values())
        sub = [best(g, k + 1) for g in groups]
        optimum = -1
        for descend in product([False, True], repeat=len(groups)):
            if any(d and v < 0 for d, v in zip(descend, sub, strict=True)):
                continue
            stop = [x for d, g in zip(descend, groups, strict=True) if not d for x in g]
            if good(stop):
                optimum = max(
                    optimum,
                    value * sum(x[2] for x in stop)
                    + sum(v for d, v in zip(descend, sub, strict=True) if d),
                )
        return optimum

    p = channel(rows)
    solution = pooled(p, half)
    base = policies(p, half)["tree"]
    groups = defaultdict(list)
    objective = 0
    for x in data:
        o = x[0]
        k, vis = solution.route[o]
        assert vis == tuple(min(k, v) for v in o)
        assert utility(o, k) >= pairs(base.route[o])
        groups[k, vis].append(x)
        objective += x[2] * utility(o, k)
    for node, entries in groups.items():
        assert good(entries)
        for j in (0, 1):
            weights = [y[2] if j else 1 for y in entries]
            joint = [
                sum(w for w, z in zip(weights, entries, strict=True) if z[1][i] == "1")
                for i in range(n)
            ]
            assert solution.groups[node][j] == (sum(weights), *joint)
    assert objective == best(data, 0)


@pytest.mark.parametrize("half", [False, True])
def test_optimum_all_child_subsets(half):
    rng = random.Random(4711)
    for m in [2, 3, 4]:
        for _ in range(16):
            rows = ["".join(rng.choices("01", k=m)) for _ in range(rng.randint(1, 6))]
            oracle(rows, half)
    oracle(json.loads(PANEL.read_bytes())["rows"], half)
    if not half:
        oracle(["00001", "01010", "10111", "10110"], half)
