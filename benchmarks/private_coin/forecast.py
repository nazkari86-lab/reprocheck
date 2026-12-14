"""Freeze every decision map and simulation draw using public inputs only."""

from math import comb
from fractions import Fraction
from pathlib import Path
import argparse
import json
import secrets

from predictions import HERE, MODELS, encode, freeze, need, read_task, sha
from reprocheck.conditional_gap import plan
from reprocheck.private_coin import optimize

PUBLIC_DIGEST = "83359e90bc147cb1ede0252f11ea5ca0ba8076f773c1ad504d40a1307a41b399"


def split(name, x, y):
    def groups(ids):
        d = sum(x[i] != y[i] for i in ids)
        if d > 32:
            mid = len(ids) // 2
            yield from groups(ids[:mid])
            yield from groups(ids[mid:])
        else:
            yield ids, d

    order = sorted(range(len(x)), key=lambda i: (sha(f"rc51/{name}/{i}".encode()), i))
    for k in range(0, len(order), 64):
        yield from groups(order[k : k + 64])


def public(folder):
    raw = (HERE / "inputs.json").read_bytes()
    need(sha(raw) == PUBLIC_DIGEST, "input lock")
    for name, info in json.loads(raw).items():
        meta, vectors = read_task(folder, name)
        need(meta == info, "source metadata or probabilities changed")
        if vectors:
            yield name, vectors


def rule(d, prior=3):
    base = plan(d, prior=prior)
    need(base.weights == tuple(2 * comb(d, (d - g) // 2) for g in base.levels), "weight")
    return {
        "deterministic": base.gaps("optimal"),
        "modular": base.gaps("modular"),
        "direct_legal": base.report("direct")["admissible"],
        **{policy: optimize(d, policy, prior).report() for policy in ("preserve", "unrestricted")},
    }


def build(folder, record):
    rules = [rule(d) for d in range(33)]
    old = {} if record else json.loads((HERE / "forecast.json").read_bytes())["tasks"]
    tasks = {}
    for name, (x, y) in public(folder):
        panels = []
        for i, (ids, d) in enumerate(split(name, x, y)):
            channel = optimize(d, "preserve")
            draw = secrets.randbelow(channel.denominator) if record else old[name]["panels"][i][3]
            need(type(draw) is int and 0 <= draw < channel.denominator, "draw")
            p = dict(models=MODELS, rows=[x[j] + y[j] for j in ids])
            panels.append([len(ids), d, sha(encode(p)), draw])
        tasks[name] = dict(first=x, second=y, panels=panels)
    item = dict(
        tasks=tasks,
        rules=rules,
        inputs=PUBLIC_DIGEST,
        protocol=sha((HERE / "protocol.json").read_bytes()),
    )
    freeze("forecast", item, record)
    ds = [p[1] for r in tasks.values() for p in r["panels"]]
    total = sum(map(lambda v: len(v["first"]), tasks.values()))
    print("PUBLIC", len(tasks), total, len(ds), sum(ds), "disagreements", min(ds), max(ds))
    for policy in ["preserve", "unrestricted"]:
        utility = sum(
            (
                sum(
                    (Fraction(rules[p[1]][policy]["fair_probability"]) for p in r["panels"]),
                    Fraction(0),
                )
                / len(r["panels"])
                for r in tasks.values()
            ),
            Fraction(0),
        ) / len(tasks)
        print("FAIR", policy, float(utility))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    build(args.folder, args.record)
