"""Join by judge directory, category, baseline, then intersect UIDs."""

from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json
import argparse

HERE = Path(__file__).resolve().parent


def save(path, data):
    path.write_text(json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n")


def prepare(folder, out):
    inventory = json.loads((HERE / "catalog.json").read_bytes())
    groups = defaultdict(dict)
    sources = []
    for i, path in enumerate(inventory["files"]):
        name = path[:-6]
        judge, model = name.split("/")
        raw = (folder / f"{i}.json").read_bytes()
        table = json.loads(raw)
        assert table["path"] == path
        pin = inventory["pins"][path]
        assert all(table[k] == v for k, v in pin.items())
        flags = Counter()
        actual = set()
        for uid, category, baseline, origin, alias, pair, missing, status, key in table["rows"]:
            actual.add((origin, alias))
            if origin != judge:
                flags["judge"] += 1
            if alias != model:
                flags["model"] += 1
            flags[status] += 1
            flags["unmapped"] += sum(missing)
            group = groups[judge, category, baseline].setdefault(model, {})
            assert uid not in group
            assert len(pair) == 2 and set(pair) <= set("01234") and len(missing) == 2
            group[uid] = (pair, missing, key)
        sources.append(
            dict(
                file=path,
                **pin,
                reduced=sha256(raw).hexdigest(),
                names=sorted(actual),
                pairs=len(table["rows"]),
                flags=flags,
            )
        )
    panels = {}
    align = []
    for (judge, category, baseline), models in sorted(groups.items()):
        ss = [set(rows) for rows in models.values()]
        common = sorted(set.intersection(*ss))
        conflicts = sum(
            len({rows[u][2] for rows in models.values() if rows[u][2]}) > 1 for u in common
        )
        tag = judge + "/" + category + "/" + baseline
        meta = dict(
            id=tag,
            models=len(models),
            union=len(set.union(*ss)),
            intersection=len(common),
            conflicting_prompts=conflicts,
            eligible=len(common) > 0 and len(models) >= 5,
        )
        align.append(meta)
        print(meta)
        if not meta["eligible"]:
            continue
        first, second = [
            {m: "".join(row[u][0][side] for u in common) for m, row in models.items()}
            for side in range(2)
        ]
        missing = {m: sum(sum(row[u][1]) for u in common) for m, row in models.items()}
        slots = {
            m: [2 * i + s for i, u in enumerate(common) for s in (0, 1) if row[u][1][s]]
            for m, row in models.items()
        }
        panels[tag] = dict(first=first, second=second, uids=common, missing=missing, slots=slots)
    out.mkdir(exist_ok=True, parents=True)
    save(out / "sources.json", dict(files=sources, alignment=align))
    save(out / "v2.json", panels)
    print("MATCH raw SHA-256", len(sources), sum(s["pairs"] for s in sources), "pairs")
    print("Reduced v2", sha256((out / "v2.json").read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    a = parser.parse_args()
    prepare(a.folder, a.out)
