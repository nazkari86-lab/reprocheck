"""Exploratory, post-outcome equality release on the same 940 panels."""

from itertools import combinations
from pathlib import Path
import argparse

from source import tables, seal, check
from reprocheck.stopping import channel
from reprocheck.hit_ceiling import Ceiling


def record(rows, truth):
    engine = Ceiling(rows, channel(rows), True)
    result = {}
    for k in (0, 1):
        questions, groups = engine.questions(k)
        public = []
        for vector, orders in sorted(groups.items()):
            mass = engine.group(orders)
            check(engine.worst(orders, mass, 0) == 0, "fair observer moved")
            public.append(["".join(map(str, vector)), mass[0][0], engine.worst(orders, mass)])
        result[str(k)] = [[list(q) for q in questions], public]
    hits = [sum(a == b for a, b in zip(col, truth, strict=True)) for col in zip(*rows, strict=True)]
    result["actual"] = "".join(str(int(a == b)) for a, b in combinations(hits, 2))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    views, truth = tables(args.folder, True)
    seal("questions", {n: record(v, truth[n]) for n, v in views.items()}, args.create)
