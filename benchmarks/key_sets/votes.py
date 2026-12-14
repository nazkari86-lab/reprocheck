"""A public vote baseline on archived descriptions. Standard Python only."""

from argparse import ArgumentParser
from fractions import Fraction
import json
from pathlib import Path
from reader import check, fields, sha, unique

HERE = Path(__file__).resolve().parent
NAMES = ["human-4070", "human-5592", "cleanlab-4070", "cleanlab-5592", "mnist", "redux"]


def read(path):
    return json.loads(path.read_text(), object_pairs_hook=unique)


def blob(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def variants(folder):
    for name in NAMES:
        root = folder / name
        panel = read(root / "panel.json")
        baseline = {
            "blocks": [
                {"items": [i], "options": [[v] for v in range(panel["classes"]) if v != old]}
                for i, old, _ in panel["rows"]
            ]
        }
        yield name, "unrestricted", panel, baseline
        for method in ["open", "pairs", "linked", "joint"] + (
            ["extended"] if name == "redux" else []
        ):
            yield name, method, panel, read(root / (method + ".json"))


def propose(panel, doc):
    rows = fields(panel, doc)
    winners = []
    for b in doc["blocks"]:
        ids = b["items"]
        scored = []
        for opt in b["options"]:
            pairs = sorted(zip(ids, opt, strict=True))
            votes = sum(rows[i][1].count(v) for i, v in pairs)
            scored.append((votes, tuple(pairs)))
        best = max(x for x, _ in scored)
        winners.append(sorted(vec for score, vec in scored if score == best))
    return sorted(winners)


def reverse(doc):
    return {
        "blocks": [
            {"items": b["items"][::-1], "options": [v[::-1] for v in reversed(b["options"])]}
            for b in reversed(doc["blocks"])
        ]
    }


def commit(folder):
    proposals = {}
    for name, mode, panel, doc in variants(folder):
        prediction = propose(panel, doc)
        check(prediction == propose(panel, reverse(doc)), "order dependence")
        proposals.setdefault(name, {})[mode] = sha(blob(prediction))
    check(sum(map(len, proposals.values())) == 31, "cases")
    return proposals


def evaluate(panel, doc, reference):
    truth = {row[0]: v for row, v in zip(panel["rows"], reference["labels"], strict=True)}
    predicted = propose(panel, doc)
    lookup = {tuple(i for i, _ in vectors[0]): [dict(v) for v in vectors] for vectors in predicted}
    total = len(truth)
    fixed = retained = 0
    hits = chance = Fraction(0)
    full = uniform_full = Fraction(1)
    for b in doc["blocks"]:
        ids = b["items"]
        answers = [truth[i] for i in ids]
        opts = b["options"]
        check(answers in opts, "missing answer")
        winners = lookup[tuple(sorted(ids))]
        selected = [[d[i] for i in ids] for d in winners]
        # Recompute through indicator sums, without relying on the sorted ordering.
        by_id = {i: values for i, _, values in panel["rows"]}
        support = [
            sum(x == v for i, v in zip(ids, opt, strict=True) for x in by_id[i]) for opt in opts
        ]
        check(
            sorted(selected)
            == sorted(o for o, s in zip(opts, support, strict=True) if s == max(support)),
            "support",
        )
        fixed += sum(len(set(c)) == 1 for c in zip(*opts, strict=True))
        retained += answers in selected
        full *= Fraction(int(answers in selected), len(selected))
        uniform_full /= len(opts)
        for j, v in enumerate(answers):
            hits += Fraction(sum(o[j] == v for o in selected), len(selected))
            chance += Fraction(sum(o[j] == v for o in opts), len(opts))
    check(fixed <= hits <= total and fixed <= chance <= total, "range")
    return dict(
        items=total,
        fixed=fixed,
        expected_hits=str(hits),
        uniform_hits=str(chance),
        blocks=len(predicted),
        retained=retained,
        full=str(full),
        uniform_full=str(uniform_full),
    )


def save(path, obj, create):
    data = blob(obj)
    if create:
        with path.open("xb") as f:
            f.write(data)
    check(path.read_bytes() == data, "changed " + path.stem)
    print("MATCH", path.stem, sha(data))


if __name__ == "__main__":
    ap = ArgumentParser()
    ap.add_argument("--folder", type=Path, required=True)
    ap.add_argument("--create", action="store_true")
    ap.add_argument("--public-only", action="store_true")
    args = ap.parse_args()
    hashes = commit(args.folder)
    save(HERE / "proposals.json", hashes, args.create and args.public_only)
    if not args.public_only:
        data = {}
        for name, mode, panel, doc in variants(args.folder):
            check(sha(blob(propose(panel, doc))) == hashes[name][mode], "changed choices")
            result = evaluate(panel, doc, read(args.folder / name / "reference.json"))
            data.setdefault(name, {})[mode] = result
            print(
                name,
                mode,
                result["fixed"],
                result["expected_hits"],
                result["uniform_hits"],
                result["full"],
            )
        save(HERE / "votes.json", data, args.create)
