"""Pre-outcome routing commitments for every panel."""

from hashlib import sha256
from pathlib import Path
import argparse

from source import HERE, tables, encode, seal, check
from reprocheck.hit_ceiling import Ceiling
from reprocheck.stopping import channel, policies, pooled


def decide(rows):
    events = channel(rows)
    audit = Ceiling(rows, events)
    old = policies(events, False)
    plans = {
        "silence": old["silence"],
        "full": old["full"],
        "pool": pooled(events, False),
        "fixed1": audit.fixed(1),
        "cap0": audit.optimize(0),
        "cap1": audit.optimize(1),
        "cap2": audit.optimize(2),
    }
    digest = sha256(encode(sorted(events.items())))
    for name, plan in plans.items():
        digest.update(
            encode(
                [
                    name,
                    sorted(plan.route.items()),
                    sorted(plan.groups.items()),
                    [sorted(audit.bounds(plan, p).items()) for p in (1, 0)],
                ]
            )
        )
    return digest.hexdigest(), audit, plans


def metadata(views):
    return dict(
        protocol=sha256((HERE / "protocol.json").read_bytes()).hexdigest(),
        inputs=sha256((HERE / "inputs.json").read_bytes()).hexdigest(),
        public=sha256(encode(views)).hexdigest(),
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    views, truth = tables(args.folder)
    check(not truth, "answer access during forecast")
    seal(
        "forecast",
        {**metadata(views), "panels": {n: decide(v)[0] for n, v in views.items()}},
        args.create,
    )
