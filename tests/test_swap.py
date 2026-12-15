from __future__ import annotations

import json
from fractions import Fraction
from itertools import product
from pathlib import Path
from typing import Any

import pytest

from reprocheck import swap
from reprocheck.cli import main


def toy() -> dict[str, Any]:
    return dict(first={"A": "441", "B": "334", "C": "000"}, uids=["p", "q", "r"], weight=3, top=1)


def test_every_small_completion() -> None:
    # Enumerate independent *paired* outcomes without the production bounds.
    def points(c: str) -> tuple[int, int]:
        return {"0": (0, 6), "1": (0, 2), "2": (1, 2), "3": (2, 2), "4": (6, 6)}[c]

    names = ["A", "B", "C"]
    for first in ("423", "222", "344", "014", "013"):
        table = {}
        for codes in product("01234", repeat=3):
            values = {}
            for m, f, c in zip(names, first, codes, strict=True):
                p, w = points(f)
                a, b = points(c)
                values[m] = Fraction(p + a, w + b)
            table[codes] = values
        for k in (1, 2, 3):

            def tiers(vals: dict[str, Fraction]) -> tuple[tuple[str, ...], ...]:
                cutoff = sorted(vals.values(), reverse=True)[k - 1]
                return tuple(
                    tuple(m for m in names if vals[m] == v)
                    for v in sorted(set(vals.values()), reverse=True)
                    if v >= cutoff
                )

            outputs = {key: tiers(val) for key, val in table.items()}
            panel = dict(first=dict(zip(names, first, strict=True)), uids=["q"], weight=3, top=k)
            for codes, expected in outputs.items():
                seen: dict[int, str] = {}

                def ask(m: str, i: int) -> str:
                    poss = {
                        t for seq, t in outputs.items() if all(seq[j] == c for j, c in seen.items())
                    }
                    assert len(poss) > 1 and i == 0 and names.index(m) not in seen
                    seen[names.index(m)] = codes[names.index(m)]
                    return seen[names.index(m)]

                r = swap.schedule(panel, "sided", ask)
                assert r["tiers"] == [list(t) for t in expected]
                assert all(
                    t == expected
                    for seq, t in outputs.items()
                    if all(seq[j] == c for j, c in seen.items())
                )


def test_swap_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    p = toy()
    path = tmp_path / "table"
    path.write_text(json.dumps(p))
    path2 = tmp_path / "reverse"
    path2.write_text(
        json.dumps(dict(panel_sha256=swap.validate(p), second=dict(A="000", B="444", C="000")))
    )
    save = tmp_path / "sparse"
    report = tmp_path / "report"
    call = ["order-swap", "--panel", str(path)]
    assert main(call) == 0
    q = json.loads(capsys.readouterr().out)["next"]
    assert main(call + ["--reply", q["model"], q["uid"], "0"]) == 0
    assert len(json.loads(capsys.readouterr().out)["session"]["replies"]) == 1
    assert main(call + ["--reverse", str(path2), "--save", str(save)]) == 0
    text = capsys.readouterr().out
    report.write_text(text)
    assert json.loads(text)["tiers"] == [["B"]]
    verify = call + ["--session", str(save), "--check", str(report)]
    assert main(verify) == 0
    assert json.loads(capsys.readouterr().out)["finished"]
    report.write_text(text.replace('"finished": true', '"finished": false'))
    assert main(verify) != 0


def test_swap_boundary_and_rejection() -> None:
    p = toy()
    digest = swap.validate(p)
    r = swap.audit(p, reverse=dict(panel_sha256=digest, second=dict(A="334", B="441", C="000")))
    assert r["tiers"] == [["A", "B"]] and r["reverse_calls"] == 6
    log = r["session"]
    assert swap.audit(p, session=log) == r
    assert swap.audit(p, session=dict(log, replies=log["replies"][:-1]))["tiers"] == []
    for reply in (["C", "q", "1"], ["A", "q", "9"], ["A", "q", True], []):
        with pytest.raises(ValueError):
            swap.audit(
                p,
                reply=[log["replies"][0][0], log["replies"][0][1], reply[2]]
                if len(reply) == 3 and reply[0] == "A"
                else reply,
            )
    extras: list[dict[str, Any]] = [
        dict(session=log, reply=["B", "q", "3"]),
        dict(session=dict(log, policy="loss")),
        dict(reverse={}),
        dict(policy="bad"),
    ]
    for extra in extras:
        with pytest.raises(ValueError):
            swap.audit(p, **extra)
    for bad in (
        dict(top=True),
        dict(weight=2),
        dict(first={"x": "3"}),
        dict(uids=["p", "p", "q"]),
        dict(uids=[None]),
    ):
        with pytest.raises(ValueError):
            swap.audit(dict(p, **bad))


def test_public_peer_tiebreak_and_other_policies() -> None:
    p = dict(first={"one": "33", "two": "00", "three": "43"}, weight=1, top=1, uids=["A", "B"])
    first = swap.audit(p, policy="peers")
    assert first["next"] == dict(model="one", uid="B")
    rev = dict(panel_sha256=swap.validate(p), second={"one": "33", "two": "44", "three": "11"})
    for policy in swap.POLICIES:
        outcome = swap.audit(p, policy, reverse=rev)
        assert outcome["tiers"] == [["one"]]
        assert swap.audit(p, policy, session=outcome["session"]) == outcome
