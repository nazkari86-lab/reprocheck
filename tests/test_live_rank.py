import json
import random
from itertools import product
from pathlib import Path

import pytest

from reprocheck.batch_order import Panel
from reprocheck.cli import main
from reprocheck.live_rank import inspect, propose, review
from reprocheck.public_review import indices

ROOT = Path(__file__).resolve().parents[1] / "examples"
SOURCE = ROOT / "batches.csv"


def test_prospective(tmp_path, capsys):
    path = tmp_path / "known.csv"
    argv = ["order-review", "--scores", str(SOURCE), "--top", "2"]
    assert main(argv) == 0
    start = json.loads(capsys.readouterr().out)
    assert start["status"] == "needs_review" and start["certified_order"] is None
    assert start["alternative"]["ranking"] != start["if_all_unseen_kept"]
    pin = start["scores_sha256"]
    assert main([*argv, "--sha256", "0" * 64]) == 2
    path.write_text("item_id,exclude\np1,0\np2,1\np3,0\np4,1\np5,0\n")
    assert main([*argv, "--reviewed", str(path), "--sha256", pin]) == 0
    end = json.loads(capsys.readouterr().out)
    assert end["unseen"] == 2 and end["excluded"] == 2 and end["next_item"] is None
    assert end["certified_order"] == [["North"], ["West"]] and end["alternative"] is None
    for data in (
        "bad,header",
        "item_id,exclude\nx,0",
        "item_id,exclude\np1,1\np1,0",
        "item_id,exclude\np2,",
    ):
        path.write_text(data)
        with pytest.raises(ValueError):
            review(SOURCE, path, 2, pin)
    with pytest.raises(ValueError):
        review(SOURCE, None, 7, None)
    with pytest.raises(ValueError):
        inspect(Panel([1, 2], [], []), 2, 1, 0, 1)


def test_every_completion():
    rng = random.Random(2811)
    for n in range(1, 6):
        for _ in range(5):
            panel = Panel([rng.randrange(1 << n) for _ in range(4)], [], [])
            for decisions in product([-1, 0, 1], repeat=n):
                seen = sum(1 << i for i, x in enumerate(decisions) if x != -1)
                dropped = sum(1 << i for i, x in enumerate(decisions) if x == 1)
                rest = [m for m in range(1 << n) if m & seen == dropped]
                for k in range(1, 5):
                    state = inspect(panel, n, k, seen, dropped)
                    assert (not state.pending()) == all(
                        panel.ranking(m, k) == state.groups for m in rest
                    )
                    for q in state.claims:
                        a, b = panel.columns[q.a], panel.columns[q.b]
                        assert q.lower == min(
                            (a & ~m).bit_count() - (b & ~m).bit_count() for m in rest
                        )
                    for equal in (True, False):
                        gain = [0] * n
                        for q in state.pending():
                            assert panel.ranking(dropped | q.positive, k) != state.groups
                            for i in indices(q.positive):
                                gain[i] += (
                                    1 if equal else 1 + 1000 // (1 + q.provisional - q.threshold)
                                )
                        row = propose(state, equal)
                        assert row == (gain.index(max(gain)) if max(gain) else None)
                        if row is not None:
                            assert not (seen >> row) & 1
