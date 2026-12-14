"""Hash every policy decision and conditional mass before scoring any keys."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from panels import HERE, canonical, check
from reprocheck.stopping import channel, policies

PUBLIC = "8648b1d1fbf9e51728d720fe1823190986dfa0883817ad8141d5bf312b23bf9e"


def audit(rows):
    events = channel(rows)
    output = {"".join(map(str, o)): [x[0][0], x[1][0]] for o, x in events.items()}
    digest = sha256(canonical(sorted(events.items())))
    results = []
    for half in (False, True):
        plans = policies(events, half)
        for name, plan in plans.items():
            digest.update(
                canonical(
                    [
                        name,
                        sorted(plan.route.items()),
                        sorted(plan.groups.items()),
                        sorted(plan.failed.items()),
                    ]
                )
            )
        for o in events:
            item = output["".join(map(str, o))]
            item.extend(plans[name].route[o][0] for name in ("fixed", "local", "tree"))
            local = plans["local"]
            item.append(len(local.failed[local.route[o]]))
        results.append(plans)
    return output, digest.hexdigest(), results


def stamp(public, extra=None):
    pin = sha256(public.read_bytes()).hexdigest()
    check(pin == PUBLIC, "public table drift")
    reference = {}
    hashes = {}
    for name, rows in sorted(json.loads(public.read_bytes()).items()):
        reference[name], hashes[name], _ = audit(rows)
    if extra:
        extra.write_bytes(canonical(reference))
    return canonical(
        {
            "public_sha256": pin,
            "inputs_sha256": sha256((HERE / "inputs.json").read_bytes()).hexdigest(),
            "protocol_sha256": sha256((HERE / "protocol.json").read_bytes()).hexdigest(),
            "comparison_sha256": sha256(canonical(reference)).hexdigest(),
            "panels": hashes,
        }
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("public", type=Path)
    ap.add_argument("--compare", type=Path)
    ap.add_argument("--create", action="store_true")
    args = ap.parse_args()
    data = stamp(args.public, args.compare)
    target = HERE / "forecast.json"
    if args.create:
        with target.open("xb") as f:
            f.write(data)
    check(target.read_bytes() == data, "forecast mismatch")
    print("MATCH", sha256(data).hexdigest())
