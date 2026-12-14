"""Additional dual-observer route locked separately after the toy mismatch."""

from hashlib import sha256
from pathlib import Path
import argparse

from source import tables, encode, seal, check
from reprocheck.hit_ceiling import Ceiling
from reprocheck.stopping import channel


def dual(rows):
    audit = Ceiling(rows, channel(rows), both=True)
    plan = audit.optimize(1)
    digest = sha256(
        encode(
            [
                sorted(plan.route.items()),
                sorted(plan.groups.items()),
                [sorted(audit.bounds(plan, p).items()) for p in (1, 0)],
            ]
        )
    )
    return digest.hexdigest(), plan


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    views, truth = tables(args.folder)
    check(not truth, "answer access during supplement")
    seal("both", {n: dual(v)[0] for n, v in views.items()}, args.create)
