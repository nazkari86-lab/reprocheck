"""Exploratory lower bounds and minimum retained evidence. Standard library only."""

import argparse
from functools import cache
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = {
    "forecast": "f70ddef0515a3d0467d9c9361b05a14c7c200bec58021968feddf1b3a28f5644",
    "batches": "51e062fdbf15d0e5145d4b8df3403644cbaa5ac0e91b8a63920dbd075af5dc93",
    "observed": "e298e0421c44a6d30e76cf60a894cecc8bd830296d21bbe083abe3fe70b13133",
    "plans": "871dc998140acb638fb7d99cc177edf1c2c9cdb112a7832573d6523689830b59",
}


def need(x):
    if not x:
        raise ValueError("unexpected file, incomplete review or invalid certificate")


@cache
def read(k):
    raw = (HERE / (k + ".json")).read_bytes()
    need(sha256(raw).hexdigest() == PINS[k])
    return json.loads(raw)


def encode(x):
    return (json.dumps(x, sort_keys=True, separators=(",", ":")) + "\n").encode()


def sign(x):
    return int(x > 0) - int(x < 0)


def query(trees, answers):
    paid = []
    for tree in trees:
        i = len(tree) - 1
        while i:
            k, left, right = tree[i]
            need(k in answers and k not in paid)
            paid.append(k)
            i = right if answers[k] else left
    return paid


def shortest(ids, answers, outcomes, pools):
    # A partial certificate agrees with the target on a set of bits. It must
    # intersect the XOR difference to each assignment with a different output.
    n = len(ids)
    full = (1 << n) - 1
    need(len(outcomes) == full + 1)
    chosen = sum(1 << i for i, k in enumerate(ids) if answers.get(k, False))
    bad = [v ^ chosen for v, y in enumerate(outcomes) if y != outcomes[chosen]]
    has = bytearray(full + 1)
    for x in bad:
        has[x] = 1
    for i in range(n):
        t = 1 << i
        for x in range(1 << n):
            if x & t:
                has[x] |= has[x ^ t]
    output = {}
    for name, pool in pools.items():
        allowed = [i for i, k in enumerate(ids) if k in pool]
        mask = None
        for size in range(len(allowed) + 1):
            for seq in combinations(allowed, size):
                m = sum(1 << i for i in seq)
                if not has[full ^ m]:
                    mask = m
                    break
            if mask is not None:
                break
        if mask is None:
            raise ValueError("insufficient evidence")
        need(all(d & mask for d in bad))
        proof = []
        for i, k in enumerate(ids):
            if mask & (1 << i):
                need(any(d & mask == (1 << i) for d in bad))
                proof.append([k, bool(answers[k])])
        output[name] = proof
    return output


def compact(receipt, known=None):
    need(
        type(receipt) is dict and set(receipt) == {"panel_sha256", "policy", "percent", "decisions"}
    )
    p, mode, ds = receipt["percent"], receipt["policy"], receipt["decisions"]
    need(type(p) is int and p in (25, 50, 75) and mode in ("adaptive", "priority", "minimax"))
    plan = next(
        (
            v[str(p)]
            for v in read("plans").values()
            if v[str(p)]["panel_sha256"] == receipt["panel_sha256"]
        ),
        None,
    )
    need(plan and type(ds) is list and len(ds) <= plan["fixed"])
    need(
        all(
            type(r) is list and len(r) == 2 and type(r[0]) is str and type(r[1]) is bool for r in ds
        )
    )
    answers = dict(ds)
    need(query([c["trees"][mode] for c in plan["components"]], answers) == [k for k, v in ds])
    proof = []
    best = []
    for c in plan["components"]:
        ids = sorted(k for g in c["ids"] for k in g)
        events = [e for e in plan["events"] if set(e["shifts"]).intersection(ids)]
        outcomes = [
            tuple(
                sign(
                    e["gap"] + sum(e["shifts"].get(k, 0) for i, k in enumerate(ids) if v & (1 << i))
                )
                for e in events
            )
            for v in range(1 << len(ids))
        ]
        pools = {"retained": answers}
        if known is not None:
            need(all(known[k] == v for k, v in ds))
            pools["oracle"] = ids
        part = shortest(ids, answers if known is None else known, outcomes, pools)
        proof.extend(part["retained"])
        best.extend(part.get("oracle", []))
    out = dict(
        panel_sha256=plan["panel_sha256"],
        asked=len(ds),
        minimum_within_trace=len(proof),
        retained=proof,
        redundant=[k for k, v in ds if k not in dict(proof)],
    )
    if known is not None:
        out.update(minimum_if_known=len(best), oracle=best)
    return out


def certificate(k, j, rows):
    flags = read("observed")["flags"][k][j]
    row = read("forecast")[k][j]
    ids = list(map(str, range(len(rows))))
    answers = {t: bool(flags[i]) for i, t in enumerate(ids)}
    pools = {m: query(row[m], answers) for m in ("adaptive", "priority")}
    pools["oracle"] = ids
    values = []
    for v in range(1 << len(rows)):
        scores = [
            sum(x == "A" and not v & (1 << i) for i, x in enumerate(col))
            for col in zip(*rows, strict=True)
        ]
        values.append(tuple(sign(x - y) for x, y in combinations(scores, 2)))
    proof = shortest(ids, answers, values, pools)
    for m in ("adaptive", "priority"):
        need(len(proof["oracle"]) <= len(proof[m]) <= len(pools[m]))
    return proof


def experiment():
    cases = {}
    for name, group in read("plans").items():
        p = group["50"]
        for flag in (False, True):
            answers = {k: flag for c in p["components"] for g in c["ids"] for k in g}
            route = query([c["trees"]["adaptive"] for c in p["components"]], answers)
            ds = [[k, answers[k]] for k in route]
            proof = compact(
                dict(panel_sha256=p["panel_sha256"], policy="adaptive", percent=50, decisions=ds),
                answers,
            )
            cases[name + ("_apply" if flag else "_keep")] = proof
            print(
                name, flag, proof["asked"], proof["minimum_within_trace"], proof["minimum_if_known"]
            )
    cases2 = {
        k: [certificate(k, j, rows) for j, rows in enumerate(blocks)]
        for k, blocks in read("batches").items()
    }
    totals = {}
    for suffix in ("test", "dev"):
        cases3 = [c for k, group in cases2.items() if k.endswith("_" + suffix) for c in group]
        totals[suffix] = {
            m: sum(len(c[m]) for c in cases3) for m in ("adaptive", "priority", "oracle")
        }
        print(suffix, totals[suffix])
    return encode(dict(examples=cases, blocks=cases2, totals=totals))


def verify(obj):
    need(type(obj) is dict and set(obj) == {"panel_sha256", "retained"})
    plan = next(
        (g["50"] for g in read("plans").values() if g["50"]["panel_sha256"] == obj["panel_sha256"]),
        None,
    )
    rows = obj["retained"]
    need(plan and type(rows) is list and len(rows) <= plan["fixed"])
    need(
        all(
            type(r) is list and len(r) == 2 and type(r[0]) is str and type(r[1]) is bool
            for r in rows
        )
    )
    kept = dict(rows)
    need(len(kept) == len(rows) and set(kept) <= {k for e in plan["events"] for k in e["shifts"]})

    # Directly enumerate reachable values within each comparison. A proof
    # alone certifies sufficiency and irredundancy, not global minimality.
    def fixed(bits):
        result = []
        for e in plan["events"]:
            gaps = {e["gap"]}
            for k, delta in e["shifts"].items():
                if k in bits:
                    gaps = {x + bits[k] * delta for x in gaps}
                else:
                    gaps |= {x + delta for x in gaps}
            outcomes = set(map(sign, gaps))
            if len(outcomes) > 1:
                return None
            result.append(
                dict(
                    subject=e["subject"],
                    language=e["language"],
                    pair=e["pair"],
                    sign=outcomes.pop(),
                )
            )
        return result

    values = fixed(kept)
    need(values is not None)
    need(all(fixed({k: v for k, v in rows if k != omit}) is None for omit in kept))
    return dict(
        sufficient=True,
        irredundant=True,
        retained=len(rows),
        comparisons=plan["comparisons"],
        sensitive=values,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    opt = ap.add_mutually_exclusive_group()
    opt.add_argument("--session", type=Path)
    opt.add_argument("--record", action="store_true")
    opt.add_argument("--proof", type=Path)
    ap.add_argument("--save-proof", type=Path)
    args = ap.parse_args()
    if args.save_proof and not args.session:
        ap.error("--save-proof requires --session")
    if args.session or args.proof:
        with (args.session or args.proof).open("rb") as f:
            raw = f.read(128001)
        need(len(raw) <= 128000)
        receipt = json.loads(raw)
        need(encode(receipt).strip() == raw.strip())
        if args.proof:
            print(json.dumps(verify(receipt), indent=2))
        else:
            result = compact(receipt)
            proof = {k: result[k] for k in ("panel_sha256", "retained")}
            verify(proof)
            if args.save_proof:
                with args.save_proof.open("xb") as f:
                    f.write(encode(proof))
            print(json.dumps(result, indent=2))
    else:
        data = experiment()
        dest = HERE / "evidence.json"
        if args.record:
            with dest.open("xb") as f:
                f.write(data)
        need(data == dest.read_bytes())
        print("PASS minimum evidence", sha256(data).hexdigest())
