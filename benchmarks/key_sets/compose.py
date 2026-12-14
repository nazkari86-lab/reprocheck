"""Intersect public views that refer to the same replacement key vector."""

from itertools import combinations
from pathlib import Path
import argparse
import json

from reader import validate, check, sha, analyze

HERE = Path(__file__).resolve().parent


def refines(fine, coarse):
    # True if each fine block is contained in some coarse block.
    return all(any(set(b["items"]) <= set(c["items"]) for c in coarse) for b in fine)


def combine(views):
    coarse = next((blocks for blocks in views if all(refines(g, blocks) for g in views)), None)
    check(coarse is not None, "non-nested partitions")
    out = []
    for b in coarse:
        ids = b["items"]
        rules = []
        for partition in views:
            for other in partition:
                if other["items"][0] in ids:
                    rules.append(([ids.index(i) for i in other["items"]], other["options"]))
        retain = [
            option
            for option in b["options"]
            if all([option[j] for j in js] in allowed for js, allowed in rules)
        ]
        check(retain, "no shared key")
        out.append({"items": ids, "options": retain})
    return out


def inspect(source, methods):
    panel = json.loads((source / "panel.json").read_bytes())
    docs = {k: json.loads((source / (k + ".json")).read_bytes()) for k in methods}
    checks = [validate(panel, d, 5)["order"] for d in docs.values()]
    check(all(x == checks[0] for x in checks), "different rankings")
    result = {}
    for number in range(1, len(docs) + 1):
        for subset in combinations(sorted(docs), number):
            blocks = combine([docs[x]["blocks"] for x in subset])
            diag = analyze(blocks)
            result["+".join(subset)] = {"fixed": len(diag["fixed"]), "worlds": diag["worlds"]}
    return result


def run(folder):
    meta = json.loads((HERE / "one.json").read_bytes())
    result = {}
    n = 0
    for name, methods in meta.items():
        p = folder / name
        table = inspect(p, methods)
        # Compare to the reference only after computing intersections without it.
        refs = json.loads((p / "reference.json").read_bytes())["labels"]
        panel = json.loads((p / "panel.json").read_bytes())
        truth = {r[0]: v for r, v in zip(panel["rows"], refs, strict=True)}
        for method, diag in methods.items():
            doc = json.loads((p / (method + ".json")).read_bytes())
            check(analyze(doc["blocks"], truth) == diag, "changed evidence")
        cost = min(
            (len(k.split("+")) for k, v in table.items() if v["worlds"] == "1"), default=None
        )
        result[name] = {"intersections": table, "fewest": cost}
        print(
            name,
            table["joint+linked"],
            "fewest",
            cost,
            "pairs identifying all",
            sum(k.count("+") == 1 and v["worlds"] == "1" for k, v in table.items()),
        )
        n += len(table)
    check(n == 106, "coverage")
    print("PASS", n, "sets of publications")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--create", action="store_true")
    opts = parser.parse_args()
    path = HERE / "composition.json"
    data = (json.dumps(run(opts.folder), sort_keys=True, separators=(",", ":")) + "\n").encode()
    if opts.create:
        with path.open("xb") as f:
            f.write(data)
    check(data == path.read_bytes(), "changed intersections")
    print("MATCH composition", sha(data))
