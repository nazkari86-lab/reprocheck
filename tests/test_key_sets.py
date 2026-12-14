import json
import random
from itertools import product
from pathlib import Path

import pytest

from reprocheck.cli import main
from reprocheck.key_sets import Items, certify

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
PANEL = json.loads((EXAMPLES / "key-panel.json").read_bytes())
JOINT = json.loads((EXAMPLES / "key-joint.json").read_bytes())


def test_contract_and_pin(capsys, tmp_path):
    cli = ["order-keys", "--top", "1", "--panel", str(EXAMPLES / "key-panel.json"), "--options"]
    joint = [*cli, str(EXAMPLES / "key-joint.json")]
    assert main(joint) == 0
    ok = json.loads(capsys.readouterr().out)
    assert ok["status"] == "certified" and ok["order"] == [["North", "West"]]
    assert ok["possible_keys"] == "2" and ok["fixed_keys"] == {}
    assert main([*joint, "--sha256", ok["sha256"]]) == 0
    capsys.readouterr()
    sep = [*cli, str(EXAMPLES / "key-independent.json")]
    assert main([*sep, "--sha256", ok["sha256"]]) == 2
    assert main([*joint, "--top", "2", "--sha256", ok["sha256"]]) == 2
    assert main(sep) == 0
    bad = json.loads(capsys.readouterr().out)
    assert bad["status"] == "undetermined" and bad["possible_keys"] == "4"
    assert bad["counterexample"]["order"] != bad["counterexample"]["alternative"]
    for raw in ['{"blocks":[],"blocks":[]}', "[" * 1600 + "]" * 1600, '{"blocks":[[]]}']:
        path = tmp_path / "invalid.json"
        path.write_text(raw)
        assert main([*cli, str(path)]) == 2


@pytest.mark.parametrize(
    "fields",
    [
        {"classes": True},
        {"classes": 1},
        {"models": ["a", "a"]},
        {"models": ["a", " "]},
        {"rows": [["z", 0, [1, 2]], ["z", 0, [0, 0]]]},
        {"rows": [["i", False, [0, 0]]]},
        {"rows": [["i", 2, [3, -2]]]},
        {"rows": [["i", 2]]},
        {"rows": []},
        {"fixed": [1.0, 0]},
        {"fixed": [1, True]},
        {"extra": 7},
    ],
)
def test_input_checks(fields):
    with pytest.raises(ValueError):
        Items.parse(PANEL | fields)


@pytest.mark.parametrize(
    "obj",
    [
        {"blocks": [{"items": ["q2", "q2"], "options": [[1, 0]]}]},
        {"blocks": [{"items": ["q1"], "options": [[1]]}]},
        {"blocks": [{"items": ["q1", "q2"], "options": [[0, 1], [0, 1]]}]},
        {"blocks": [{"items": ["q1", "q2"], "options": [[1, 2]]}]},
        {"blocks": [{"items": ["q1", "q2"], "options": [[0, True]]}]},
        {"blocks": [{"items": ["q1", "q2"], "options": [[1]]}]},
        {"blocks": [{"items": ["q1", "q2"], "options": []}]},
        {"blocks": [{"items": ["q1", "q2"], "options": [[1, 0]], "extra": 0}]},
        {"blocks": [{"items": ["a", "q2"], "options": [[1, 0]]}]},
        {"blocks": None},
    ],
)
def test_invalid_blocks(obj):
    with pytest.raises(ValueError):
        certify(Items.parse(PANEL), obj, 1)


def test_exact_against_all_worlds():
    rnd = random.Random(8988)
    for case in range(120):
        n = 1 + case % 6
        m = 2 + case % 4
        c = 2 + case % 3
        names = [str(j) for j in range(m)]
        rows = [
            [f"row-{i}", rnd.randrange(c), [rnd.randrange(-1, c) for _ in names]] for i in range(n)
        ]
        fixed = [rnd.randrange(4) for _ in names]
        items = Items.parse(dict(classes=c, models=names, rows=rows, fixed=fixed))
        left = list(range(n))
        rnd.shuffle(left)
        blocks = []
        while left:
            ids = left[: rnd.randint(1, 3)]
            left = left[len(ids) :]
            options = [
                list(t) for t in product(*[[v for v in range(c) if v != rows[i][1]] for i in ids])
            ]
            blocks.append(
                {
                    "items": [rows[i][0] for i in ids],
                    "options": rnd.sample(options, rnd.randint(1, min(len(options), 4))),
                }
            )
        obj = {"blocks": blocks}
        worlds = {}
        for which in product(*[range(len(b["options"])) for b in blocks]):
            key = {}
            for b, v in zip(blocks, which, strict=True):
                key.update(dict(zip(b["items"], b["options"][v], strict=True)))
            scores = [a + sum(int(x[j] == key[i]) for i, _, x in rows) for j, a in enumerate(fixed)]
            worlds[which] = scores
        for k in range(1, m + 1):

            def prefix(s):
                cutoff = sorted(s, reverse=True)[k - 1]
                return [
                    [str(j) for j, v in enumerate(s) if v == z]
                    for z in sorted(set(s), reverse=True)
                    if z >= cutoff
                ]

            result = certify(items, obj, k)
            assert int(result["possible_keys"]) == len(worlds)
            observed = list(map(prefix, worlds.values()))
            assert (result["order"] == observed[0]) == (len(set(map(str, observed))) == 1)
            for claim in result["comparisons"]:
                a, b = int(claim["left"]), int(claim["right"])
                assert claim["minimum"] == min(s[a] - s[b] for s in worlds.values())
            if w := result["counterexample"]:
                assert prefix(worlds[tuple(w["first"])]) == w["order"] != w["alternative"]
                assert prefix(worlds[tuple(w["second"])]) == w["alternative"]
