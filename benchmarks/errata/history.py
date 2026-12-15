"""Exploratory follow-up. Track exact, content-preserving key changes across releases."""

import argparse
from pathlib import Path
import pyarrow.parquet as pq
from assemble import f, save, SUBJECTS

PINS = {
    "014c8cf520218fc7f1ecec95c691a83ae5b8ba14": "b8c790c6cc613a4b71a413230db54bcf2e2053d876ffc4c4451c94908af9e1f5",
    "475d58ba0cc18a15fd5d4221f41919199e692331": "23e607af63e384127a344aa13efa207144215d951d914a572aed907b38879ba4",
    "b189ec765aa7ed75c8acfea42df31fdae71f97be": "0e24a191921c2f453518a537a8b2117bd137e7714d4ef1565e9ba06c1ecb9ad8",
}


def snapshot(folder, rev):
    path = folder / (rev + ".parquet")
    if not path.exists():
        raw = f.download(
            "https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro/resolve/"
            + rev
            + "/data/test-00000-of-00001.parquet",
            5000000,
        )
        f.need(f.sha(raw) == PINS[rev], "wrong upstream LFS digest")
        path.write_bytes(raw)
    f.need(f.sha(path.read_bytes()) == PINS[rev], "snapshot digest")
    rows = pq.read_table(path).to_pylist()
    table = {r["question_id"]: r for r in rows}
    f.need(len(rows) == len(table) == 12032, "upstream size")
    return table


def digest(x):
    return f.sha(f.encode([x["question"], *x["options"], *([None] * (10 - len(x["options"])))]))


def run(folder, data, record):
    import json
    from collect import HERE

    lock = json.loads((HERE / "files.json").read_bytes())["objects"]
    index = {}
    for name in SUBJECTS:
        tag = "en-0-" + name
        raw = f.read(data / (tag + ".gz"), 5000000)
        f.need(f.sha(raw) == lock[tag]["compact"], "trace")
        for row in json.loads(raw):
            k, j, src, key, letters, txt = row[:6]
            f.need(j not in index, "duplicate source")
            index[j] = [k, src, key, letters, txt]
    a, b, c = [snapshot(folder, rev) for rev in PINS]
    f.need(set(a) == set(b) == set(c), "ID drift")
    probe = [table[3983] for table in (a, b, c)]
    f.need(
        index[3983][4] == digest(probe[0]) == digest(probe[1])
        and len({row["question"] for row in probe}) == 1,
        "question identity",
    )
    check = [[row["answer"], row["answer_index"], len(row["options"])] for row in probe]
    f.need(check == [["C", 1, 7], ["C", 1, 7], ["C", 2, 6]], "index trace")
    # Never assign a later option by index alone if the source content changed.
    events = []
    for step, (left, right) in enumerate([(a, b), (b, c)]):
        counts = dict(same=0, edited=0, replaced=0, unavailable=0)
        for j, x in left.items():
            y = right[j]
            if not x["question"] or not y["question"]:
                counts["unavailable"] += 1
                continue
            if x["answer"] == y["answer"]:
                counts["same"] += 1
                continue
            if digest(x) != digest(y) or x["src"] != y["src"]:
                counts["edited"] += 1
                continue
            counts["replaced"] += 1
            f.need(
                digest(y) == digest(c[j]) and y["answer"] == c[j]["answer"], "third version changed"
            )
            event = dict(
                step=step, pro=j, old=x["answer"], new=y["answer"], text=digest(x), status="absent"
            )
            if j in index:
                k, src, key, letters, txt = index[j]
                event.update(id=str(k), current=key)
                if src != x["src"] or txt != digest(x):
                    event["status"] = "changed content"
                elif key == x["answer"] and y["answer"] in letters:
                    event["status"] = "old"
                elif key == y["answer"] and x["answer"] in letters:
                    event["status"] = "new"
                else:
                    event["status"] = "other"
            events.append(event)
        print(step, counts)
    print([(e["pro"], e["status"]) for e in events])
    save("history", dict(probes=check, pins=PINS, changes=events), record)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("data", type=Path)
    p.add_argument("--record", action="store_true")
    args = p.parse_args()
    run(args.folder, args.data, args.record)
