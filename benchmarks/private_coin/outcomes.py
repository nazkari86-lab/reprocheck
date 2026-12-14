"""Stage B. Fetch separate held-out labels only after the public forecast lock."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from fractions import Fraction
from io import BytesIO, StringIO
import json
from pathlib import Path
import argparse
from zipfile import ZipFile

from forecast import public, split
from predictions import HERE, BASE, MODELS, encode, freeze, get, need, sha

LOCK = "f39dd5a6ac572c1f5cd899ec798ee9cf30cfe9423d0f5ef63ba4dc159f42ad23"
POLICIES = ["modular", "deterministic", "preserve", "unrestricted", "direct", "draw"]


def answers(folder, name, n, fold=0, row_ids=None):
    archive = get(
        BASE + "/" + name + f"/{fold}/label-test.csv.zip", folder / (name + ".zip"), 500000
    )
    with ZipFile(BytesIO(archive)) as z:
        entries = z.infolist()
        need(len(entries) == 1 and entries[0].file_size < 1000000, "archive layout")
        content = z.read(entries[0])
    header, *rows = csv.reader(StringIO(content.decode("utf-8-sig")))
    need(
        len(header) == 2 and len(rows) == n and all(len(r) == 2 for r in rows), name + " row count"
    )
    indices, labels = zip(*rows, strict=True)
    need(len(set(indices)) == n and all(i.strip() for i in indices), name + " row IDs")
    if row_ids is not None:
        row_ids.update(indices)
    values = list(map(Fraction, labels))
    need(set(values) <= {Fraction(0), Fraction(1)}, name + " binary answers")
    return "".join(str(x) for x in values), dict(
        archive=sha(archive), csv=sha(content), indices=sha(encode(indices))
    )


def summarize(forecast, observed, lock=LOCK):
    tasks = {}
    counts = Counter()
    by_d = Counter()
    for name, item in forecast["tasks"].items():
        trial = observed[name]
        sums = Counter()
        panels = item["panels"]
        for (_, d, _, draw), (a, b) in zip(panels, trial["hits"], strict=True):
            g = abs(a - b)
            rule = forecast["rules"][d]
            by_d[d] += 1
            need(g <= d and (g - d) % 2 == 0, "gap")
            same = int(g in rule["deterministic"])
            selected = Fraction(rule["preserve"]["probabilities"][str(g)])
            free = Fraction(rule["unrestricted"]["probabilities"][str(g)])
            need(
                0 <= same <= selected <= int(g >= 2) and 0 <= free <= int(g >= 2),
                "truthfulness or dominance",
            )
            if draw is not None:
                actual = int(draw < int(rule["preserve"]["denominator"]) * selected)
                need(actual >= same, "removed incumbent positive")
                sums["draw"] += actual
            sums.update(
                dict(
                    n=1,
                    modular=int(g in rule["modular"]),
                    deterministic=same,
                    preserve=selected,
                    unrestricted=free,
                    direct=int(g >= 2),
                    unsafe=int(not rule["direct_legal"]),
                    extra_chances=int(selected > same),
                    free_loss=int(free < same),
                    disagreements=d,
                    first_hits=(d + a - b) // 2,
                    fair_preserve=Fraction(rule["preserve"]["fair_probability"]),
                    fair_unrestricted=Fraction(rule["unrestricted"]["fair_probability"]),
                )
            )
        counts.update(sums)
        tasks[name] = sums
    keys = [k for k in [*POLICIES, "fair_preserve", "fair_unrestricted"] if k in counts]
    macro = {k: sum(Fraction(x[k], x["n"]) for x in tasks.values()) / len(tasks) for k in keys}
    change = macro["preserve"] - macro["deterministic"]

    def stats(method):
        vals = [(s[method] - s["deterministic"]) / Fraction(s["n"]) for s in tasks.values()]
        return dict(
            improved=sum(v > 0 for v in vals),
            same=vals.count(0),
            worse=sum(v < 0 for v in vals),
            delta=str(macro[method] - macro["deterministic"]),
        )

    def clean(counter):
        return {k: str(x) if type(x) is Fraction else x for k, x in counter.items()}

    return dict(
        forecast=lock,
        tasks={k: clean(s) for k, s in tasks.items()},
        counts=clean(counts),
        by_d={str(d): n for d, n in by_d.items()},
        macro=clean(macro),
        differences={k: stats(k) for k in ("preserve", "unrestricted", "draw") if k in counts},
        target=change >= Fraction(1, 100),
    )


def main(pub, folder, record):
    raw = (HERE / "forecast.json").read_bytes()
    need(sha(raw) == LOCK, "forecast integrity")
    forecast = json.loads(raw)
    need(sha((HERE / "protocol.json").read_bytes()) == forecast["protocol"], "protocol integrity")
    views = dict(public(pub))
    need(sorted(views) == sorted(forecast["tasks"]), "task list")
    folder.mkdir(parents=True, exist_ok=True)

    def one(name):
        x, y = views[name]
        locked = forecast["tasks"][name]
        need([x, y] == [locked["first"], locked["second"]], "predictions")
        labels, source = answers(folder, name, len(x))
        hits = []
        for (indices, d), (size, expected, token, _) in zip(
            split(name, x, y), locked["panels"], strict=True
        ):
            need((size, expected) == (len(indices), d), "panel")
            panel = dict(models=MODELS, rows=[x[j] + y[j] for j in indices])
            need(sha(encode(panel)) == token, "order")
            hits.append([sum(pred[j] == labels[j] for j in indices) for pred in (x, y)])
        need(
            [sum(t) for t in zip(*hits, strict=True)]
            == [sum(a == b for a, b in zip(pred, labels, strict=True)) for pred in (x, y)],
            "full hit totals",
        )
        return name, dict(source=source, hits=hits)

    with ThreadPoolExecutor(max_workers=4) as pool:
        observed = dict(pool.map(one, sorted(views)))
    freeze("observed", observed, record)
    summary = summarize(forecast, observed)
    freeze("results", summary, record)
    print("COUNTS", {k: round(float(Fraction(x)), 5) for k, x in summary["counts"].items()})
    print("MACRO", {k: round(float(Fraction(x)), 7) for k, x in summary["macro"].items()})
    print(
        "DELTA",
        {
            k: [s["improved"], s["same"], s["worse"], round(float(Fraction(s["delta"])), 7)]
            for k, s in summary["differences"].items()
        },
        "TARGET",
        summary["target"],
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("public", type=Path)
    ap.add_argument("truth", type=Path)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    main(args.public, args.truth, args.record)
