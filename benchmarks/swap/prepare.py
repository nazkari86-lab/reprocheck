"""Match fixed judge files by UID. No textual prompts or model outputs are stored."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from hashlib import sha256

BASE = Path(__file__).resolve().parent
MAIN = "gpt-4-1106-preview"


def dump(path, obj):
    path.write_bytes((json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode())


def prepare(cache, dest, primary=False):
    names = json.loads((BASE / "catalog.json").read_bytes())["files"]
    metadata = []
    sets = defaultdict(dict)
    counts = Counter()
    for number, path in enumerate(names):
        judge, m = path[:-6].split("/")
        if primary and judge != MAIN:
            continue
        text = (cache / f"{number}.json").read_bytes()
        item = json.loads(text)
        assert item["path"] == path
        rows = item.pop("rows")
        assert all(len(c) == 2 and set(c) <= set("01234") for c in rows.values())
        if len(rows) == 500:
            counts[tuple(sorted(rows))] += 1
        assert m not in sets[judge]
        sets[judge][m] = rows
        metadata.append(dict(item, count=len(rows), reduced=sha256(text).hexdigest()))
    uids = counts.most_common()[0][0]
    assert counts[uids] > len(metadata) / 2
    all_data = {}
    for judge, models in sets.items():
        first, second, missing = {}, {}, {}
        full = []
        union = sorted(set().union(*models.values()))
        complete = sorted(m for m, table in models.items() if len(table) == 500)
        for m, row in sorted(models.items()):
            record = next(e for e in metadata if e["path"] == f"{judge}/{m}.jsonl")
            flags = record["flags"]
            record["included"] = sorted(row) == list(uids) and not flags.get("baseline", 0)
            if record["included"]:
                full.append(m)
            if flags.get("baseline", 0):
                continue
            record["extra_uids"] = len(set(row) - set(uids))
            missing[m] = 2 * (len(union) - len(row)) + sum(
                flags.get("missing" + str(i), 0) for i in range(2)
            )
            first[m], second[m] = ["".join(row.get(t, "22")[i] for t in union) for i in range(2)]
        print(judge, len(full), "of", len(models), "missing incl padding", sum(missing.values()))
        extra = dict(uids=union, first=first, second=second, complete=complete, missing=missing)

        def subset(ids, world):
            return [{m: "".join(models[m][t][i] for t in world) for m in ids} for i in range(2)]

        if union != list(uids):
            others = sorted(set(complete) - set(full))
            alt = sorted(models[others[0]])
            common = sorted(set(alt) & set(uids))
            assert (
                len(others) == 21
                and len(common) == 497
                and all(sorted(models[m]) == alt for m in others)
            )
            for key, ids, grid in [
                ("alternative", others, alt),
                ("intersection", complete, common),
            ]:
                x, y = subset(ids, grid)
                extra[key] = dict(uids=grid, first=x, second=y)
        x, y = subset(full, uids)
        all_data[judge] = dict(
            first=x,
            second=y,
            missing={m: missing[m] - 2 * (len(union) - len(uids)) for m in full},
            full=full,
            extra=extra,
        )
    dest.mkdir(exist_ok=True, parents=True)
    dump(dest / "data.json", dict(uids=uids, judges=all_data))
    dump(dest / "sources.json", metadata)
    for file in ["data.json", "sources.json"]:
        print(file, sha256((dest / file).read_bytes()).hexdigest())


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("cache", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("--primary", action="store_true")
    args = p.parse_args()
    prepare(args.cache, args.destination, args.primary)
