"""Compare with an unrestricted transcript search and small full vote cubes."""

from functools import cache
from itertools import product
import json
from pathlib import Path
from typing import Any

import pytest

from reprocheck import one_error as guard
from reprocheck.ballot_review import ballot_session, dialog, replay
from reprocheck.cli import main

EX = Path(__file__).resolve().parents[1] / "examples" / "errata.json"


def independent(labels, n):
    # Two sets of possible worlds, with either no lie or one lie already used.
    @cache
    def opt(clean, spent):
        if not clean or len({labels[v] for v in clean + spent}) == 1:
            return 0
        candidates = []
        for i in range(n):
            price = len(clean)
            for y in (0, 1):
                ok = tuple(v for v in clean if v >> i & 1 == y)
                lied = tuple(
                    sorted(
                        [v for v in spent if v >> i & 1 == y]
                        + [v for v in clean if v >> i & 1 != y]
                    )
                )
                if (ok, lied) == (clean, spent):
                    break
                price += opt(ok, lied)
            else:
                candidates.append(price)
        return min(candidates)

    return opt(tuple(range(1 << n)), ())


def test_independent():
    for shift in product((-2, -1, 1, 2), repeat=3):
        init = sum(1 for d in shift if d < 0) - 1
        labels = [
            guard.sign(init + sum(d for i, d in enumerate(shift) if v >> i & 1)) for v in range(8)
        ]
        b = guard.Block((("a",), ("b",), ("c",)), tuple((d,) for d in shift), (init,))
        assert guard._solve(b)["protected"] == independent(labels, 3)


def test_bit_oracles():
    panel = json.loads(EX.read_bytes())
    plan = guard.plan_one(panel)
    assert plan["protected"] == 11 and plan["plain"] == 6 and plan["fixed"] == 2
    for x, y in product([False, True], repeat=2):
        truth = {"q1": x, "q2": y}
        for error in range(-1, 5):
            transcript: list[list[Any]] = []
            while True:
                s = guard.one_session(
                    panel,
                    dict(
                        schema=guard.SCHEMA, panel_sha256=plan["panel_sha256"], replies=transcript
                    ),
                )
                if s["finished"]:
                    break
                k = s["next"]["id"]
                transcript.append([k, truth[k] ^ (len(transcript) == error)])
            assert all(len(r["tiers"]) == (1 if x and y else 2) for r in s["rankings"])
    assert guard.one_session(dict(panel, edits=[]))["finished"]


def test_full_ballot_cube():
    plan = guard.plan_one(json.loads(EX.read_bytes()))
    phases = set()
    for n in range(1, 6):
        for world in product([False, True], repeat=2 * n):
            ballots = {"q1": world[:n], "q2": world[n:]}
            tie = all(2 * sum(x) <= n for x in ballots.values())

            def execute(fault):
                gen = dialog(plan, n)
                count = 0
                try:
                    k, j, phase = next(gen)
                    while True:
                        phases.add(phase)
                        value = ballots[k][j - 1] ^ (count == fault)
                        count += 1
                        k, j, phase = gen.send(value)
                except StopIteration as done:
                    result = done.value
                assert count <= 4 * n + 1
                remaining, _ = guard.assess(plan["events"], result["values"])
                assert not remaining and all(result["values"].get(k, False) for k in ballots) == tie
                return count

            for i in range(execute(-1)):
                execute(i)
    assert phases == {"read", "margin", "repeat", "decide", "repair"}


def test_rejects(monkeypatch):
    panel = json.loads(EX.read_bytes())
    s = guard.one_session(panel)["session"]
    for rows in [None, [["q2", False]], [["q1", 1]], [["q1", False]] * 3]:
        with pytest.raises(ValueError):
            guard.one_session(panel, dict(s, replies=rows))
    with pytest.raises(ValueError):
        guard.one_session(panel, dict(s, extra=0))
    with pytest.raises(ValueError):
        guard.one_session(panel, decide=["q1", "maybe"])
    p = guard.plan_one(panel)
    for xs in [[["q1", True, False]], [["q1", 2, True]], [["q1", 1, 1]], [["q1", 1, True]] * 3]:
        with pytest.raises(ValueError):
            replay(p, 1, xs)
    for n in (True, 0, 102):
        with pytest.raises(ValueError):
            ballot_session(panel, n)
    a = ballot_session(panel, 3)
    for bad in [dict(ballots=2), dict(readings={}), dict(panel_sha256="x")]:
        with pytest.raises(ValueError):
            ballot_session(panel, 3, {**a["session"], **bad})
    for d in [["q1", "support"], ["q1:1", "keep"], ["q1:01", "oppose"]]:
        with pytest.raises(ValueError):
            ballot_session(panel, 3, decide=d)
    monkeypatch.setattr(guard, "MAX_STATES", 2)
    with pytest.raises(ValueError, match="state limit"):
        guard.plan_one(panel)


@pytest.mark.parametrize(
    "args,idx,action", [(["--one-error"], "q1", "keep"), (["--ballots", "3"], "q1:1", "support")]
)
def test_cli(args, idx, action, tmp_path, capsys):
    start = ["order-session", "--panel", str(EX), *args]
    log = tmp_path / "session.json"
    report = tmp_path / "report.json"
    assert main([*start, "--percent", "50"]) == 2
    assert main([*start, "--sha256", "bad"]) == 2
    assert main([*start, "--save", str(log), "--decide", idx, action]) == 0
    out = json.loads(capsys.readouterr().out)
    assert not out["finished"] and out["session"] == json.loads(log.read_bytes())
    report.write_text(json.dumps(out))
    resume = [*start, "--session", str(log), "--check", str(report)]
    assert main(resume) == 0
    assert json.loads(capsys.readouterr().out)["verified"]
    report.write_text(json.dumps(dict(out, finished=True)))
    assert main(resume) == 2
