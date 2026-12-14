"""Independent integer cross-checks and actual process-level proof verification."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from math import comb
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent / "key_sets"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def load(path):
    return json.loads(path.read_bytes())


def groups(hits, k):
    cutoff = sorted(hits, reverse=True)[k - 1]
    return [
        [j for j, v in enumerate(hits) if v == s]
        for s in sorted(set(hits), reverse=True)
        if s >= cutoff
    ]


def scores(p, key):
    rows = p["rows"]
    require(len(key) == len(rows), "length")
    require(
        all(
            type(v) is int and 0 <= v < p["classes"] and v != old
            for v, (_, old, _) in zip(key, rows, strict=True)
        ),
        "classes",
    )
    return [
        x + sum(row[2][j] == v for v, row in zip(key, rows, strict=True))
        for j, x in enumerate(p["fixed"])
    ]


def plan(p, tiers, direct):
    base = p["fixed"]
    claims = []
    for i, tier in enumerate(tiers):
        if i:
            claims.append([tiers[i - 1][0], tier[0], 1])
        for b in tier[1:]:
            claims.extend([[tier[0], b, 0], [b, tier[0], 0]])
    claims.extend([tiers[-1][0], j, 1] for j in sorted(set(range(len(base))).difference(*tiers)))
    if direct:
        return dict(required=len(claims), edges=claims, bits=32, universal=0, dominated=0)

    def components(edge):
        a, b, t = edge
        return [[base[a] - base[b] - t]] + [
            [int(x[a] == c) - int(x[b] == c) for c in range(p["classes"]) if c != old]
            for _, old, x in p["rows"]
        ]

    parts = list(map(components, claims))
    live = [i for i, e in enumerate(parts) if sum(map(min, e)) < 0]

    def difference(i, j):
        return sum(
            min(a - b for a, b in zip(x, y, strict=True))
            for x, y in zip(parts[i], parts[j], strict=True)
        )

    keep = [
        i
        for i in live
        if not any(
            j != i and difference(i, j) >= 0 and (j < i or difference(j, i) < 0) for j in live
        )
    ]
    require(all(any(difference(i, j) >= 0 for j in keep) for i in live), "missed claim")
    high = max((sum(map(max, parts[j])) for j in keep), default=-1)
    return dict(
        required=len(claims),
        edges=[claims[j] for j in keep],
        bits=0 if high < 0 else (8 if high < 256 else 16),
        universal=len(claims) - len(live),
        dominated=len(live) - len(keep),
    )


def check_radius(p, record):
    # Independent of the integer optimizer. Test all relevant ordered
    # comparisons, instead of relying on the smaller transitive set.
    center = record["center"]
    hits = scores(p, center)
    order = groups(hits, 5)
    require(order == record["order"], "center")
    n = len(center)
    r = record["lower"]
    require(0 <= r == record["upper"] <= n, "unclosed interval")
    valid = set()
    for tier in order:
        for a in tier:
            for b in range(len(hits)):
                if a == b or hits[a] < hits[b]:
                    continue
                t = int(hits[a] > hits[b])
                valid.add((a, b, t))
                loss = []
                for (_, old, vs), x in zip(p["rows"], center, strict=True):
                    y = int(vs[a] == x) - int(vs[b] == x)
                    loss.append(
                        max(
                            y - int(vs[a] == c) + int(vs[b] == c)
                            for c in range(p["classes"])
                            if c != old
                        )
                    )
                require(hits[a] - hits[b] - sum(sorted(loss, reverse=True)[:r]) >= t, "ball")
    obs = record["obstruction"]
    if r < n:
        a, b, t = obs["claim"]
        require((a, b, t) in valid, "obstruction direction")
        chosen = dict(obs["assigned"])
        require(
            len(chosen) == len(obs["assigned"]) == r + 1
            and all(type(i) is int and 0 <= i < n for i in chosen),
            "obstruction size",
        )
        best = p["fixed"][a] - p["fixed"][b] - t
        for i, (_, old, vs) in enumerate(p["rows"]):
            domain = set(range(p["classes"])) - {old}
            if i in chosen:
                require(chosen[i] in domain, "bad assignment")
                domain = {chosen[i]}
            best += max(int(vs[a] == c) - int(vs[b] == c) for c in domain)
        require(best == obs["best_slack"] < 0, "obstruction")
    else:
        require(obs is None, "extraneous obstruction")
    require(
        r >= 2
        and n * (p["classes"] - 1) == record["singles"]
        and comb(n, 2) * (p["classes"] - 1) ** 2 == record["pairs"],
        "coverage",
    )
    return len(valid)


def call(args, reject=False):
    proc = run(list(map(str, args)), check=False, capture_output=True, text=True)
    if reject:
        require(
            proc.returncode == 1 and proc.stderr.startswith("REJECT ") and not proc.stdout,
            "bad input accepted",
        )
        return None
    require(proc.returncode == 0, proc.stderr)
    return json.loads(proc.stdout)


def inspect(app, root, linked, cli):
    pins = load(root / "pins.json")
    raw = load(STUDY / "panels.json")
    centers = load(HERE / "centers.json")
    require(set(raw) == set(pins) == set(centers), "coverage")
    result = {}
    n = bad = checked = 0
    totals = Counter()
    for name, row in raw.items():
        path = root / name
        key = centers[name]
        f, a = path / "panel.json", path / "anchor.json"
        p = load(f)
        require(
            p == row["panel"] and f.read_bytes() == (linked / name / "panel.json").read_bytes(),
            "input",
        )
        require(sha256(a.read_bytes()).hexdigest() == pins[name], "pin")
        require(load(path / "center.json") == {"center": key["center"]}, "center")
        hits = scores(p, row["reference"])
        require(hits == row["hits"] and groups(hits, 5) == key["order"], "scores")
        comparisons = check_radius(p, key)
        radius = call(
            [cli, "order-radius", "--panel", f, "--witness", path / "center.json", "--top", "5"]
        )
        expected = [[p["models"][i] for i in g] for g in key["order"]]
        require(
            radius["exact"] and radius["lower"] == key["lower"] and radius["order"] == expected,
            "CLI radius",
        )
        summary = {
            "panel_bytes": f.stat().st_size,
            "anchor_bytes": a.stat().st_size,
            "linked_bytes": (linked / name / "linked.json").stat().st_size,
            "radius": radius["lower"],
            "checked_directions": comparisons,
            "radius_pin": radius["sha256"],
            "reports": {},
        }
        for k in (5, 1, 10):
            tiers = groups(hits, k)
            for mode in ["direct", "pruned"]:
                tag = f"{mode}-{k}"
                report = path / (tag + ".json")
                base = [app, "verify", f, a, pins[name], k]
                v = call([*base, report])
                require(
                    v["groups"] == tiers
                    and v["mode"] == mode
                    and v["pin"] == pins[name]
                    and v["top"] == k,
                    "statement",
                )
                expect = plan(p, tiers, mode == "direct")
                require(v["plan"] == expect, "comparison optimization")
                summary["reports"][tag] = dict(
                    required=expect["required"],
                    universal=expect["universal"],
                    dominated=expect["dominated"],
                    retained=len(expect["edges"]),
                    bits=expect["bits"],
                    proof_bytes=v["rank_proof_bytes"],
                    file_bytes=report.stat().st_size,
                )
                if k == 5:
                    totals[mode + "_bytes"] += v["rank_proof_bytes"]
                    totals[mode + "_claims"] += len(expect["edges"])
                n += 1
        with TemporaryDirectory() as temp:
            report = path / "pruned-5.json"
            mutate = Path(temp) / "altered.json"
            old = load(report)
            old["groups"][0], old["groups"][1] = old["groups"][1], old["groups"][0]
            mutate.write_text(json.dumps(old, separators=(",", ":")))
            args = [app, "verify", f, a, pins[name], 5]
            call([*args, mutate], True)
            call([*args[:4], "0" * 64, 5, report], True)
            call([*args[:-1], 1, report], True)
            mutate.write_bytes(f.read_bytes() + b" ")
            call([app, "verify", mutate, *args[3:], report], True)
            mutate.write_bytes(a.read_bytes() + b" ")
            call([app, "verify", f, mutate, *args[4:], report], True)
            bad += 5
        result[name] = summary
        checked += comparisons
        print(
            name,
            "radius",
            summary["radius"],
            "files",
            summary["panel_bytes"],
            summary["anchor_bytes"],
            summary["linked_bytes"],
            "pruned",
            summary["reports"]["pruned-5"]["file_bytes"],
            flush=True,
        )
    require((n, bad) == (36, 30), "checks")
    print("PASS", n, "proofs", bad, "rejects", checked, "directions", dict(totals))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for flag in ["app", "folder", "linked", "cli"]:
        parser.add_argument("--" + flag, type=Path, required=True)
    parser.add_argument("--create", action="store_true")
    opt = parser.parse_args()
    rows = inspect(opt.app.resolve(), opt.folder, opt.linked, opt.cli.resolve())
    expected = HERE / "results.json"
    data = (json.dumps(rows, indent=2, sort_keys=True) + "\n").encode()
    if opt.create:
        with expected.open("xb") as h:
            h.write(data)
    require(expected.read_bytes() == data, "different result")
    print("MATCH", sha256(data).hexdigest())
