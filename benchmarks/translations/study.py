"""All registered comparisons and nested edit witnesses. No model inference."""

from itertools import combinations
import json

from reprocheck.translations import profiles, summarize, witness
from fetch import HERE, SUBJECTS, LANGS, MODELS, need, sha, pin

LOCK = "d16d9423c6182db147c1e92061104ee4495d053d68628ac3f8b9cd4dcd9a77df"


def views(panels):
    for k in [*SUBJECTS, "all"]:
        items = [r for s in SUBJECTS if k in (s, "all") for r in panels[s]["items"]]
        for missing in ["none", *LANGS]:
            cols = [i for i, language in enumerate(LANGS) if language != missing]
            langs = [LANGS[i] for i in cols]
            data = [[idx, y, [rows[i] for i in cols]] for idx, y, rows in items]
            yield k + "/" + missing, dict(models=MODELS, languages=langs, items=data)


def study(panel, full):
    langs, items = panel["languages"], panel["items"]
    n = len(items)
    cells = n * len(langs)
    hits = [sum(r[i] == y for _, y, rows in items for r in rows) for i in range(len(MODELS))]
    invalid = [sum(r[i] == "-" for _, _, rows in items for r in rows) for i in range(len(MODELS))]
    order = sorted(range(len(MODELS)), key=hits.__getitem__, reverse=True)
    top = [i for i in order if hits[i] == hits[order[0]]]
    tests = {}
    for i, j in combinations(range(len(MODELS)), 2):
        w, v = sorted((i, j), key=hits.__getitem__, reverse=True)
        m = hits[w] - hits[v]
        curve, flat = profiles(items, w, v)
        settings = []
        for pct in [0, 1, 2] if full else [1]:
            d = cells * pct // 100
            q = curve.radius(d)
            loose = flat.radius(d)
            naive = max(0, (m - 2 * d + 2 * len(langs) - 1) // (2 * len(langs)))
            quick = next((t for t, z in enumerate(curve.shortcut) if z <= d), None)
            need(
                q is not None
                and loose is not None
                and quick is not None
                and naive <= loose <= q
                and quick <= q,
                "nesting",
            )
            example = witness(items, langs, w, v, curve, q)
            need(
                len(example["shared"]) == q
                and len(example["local"]) == curve.local[q] <= d
                and example["margin_after"] <= 0,
                "bad witness",
            )
            row = dict(
                d=d,
                q=q,
                loose=loose,
                count=naive,
                shortcut=quick,
                survives=q > n // 100,
                example=example,
            )
            settings.append(row)
        tests[str(i) + str(j)] = dict(
            direction=[w, v],
            margin=m,
            curve=curve.local,
            flat=flat.local,
            dp=sorted(curve.extra),
            flat_dp=sorted(flat.extra),
            settings=settings,
        )
    report = summarize(panel, n // 100, cells // 100)
    if len(top) > 1:
        expected = 0
    else:
        expected = min(
            row["settings"][int(full)]["q"]
            for row in tests.values()
            if row["direction"][0] == top[0]
        )
    need(report["radius"] == expected and report["survives"] == (expected > n // 100), "overall")
    return dict(
        n=n,
        hits=hits,
        invalid=invalid,
        top=top,
        b=n // 100,
        radius=expected,
        d=cells // 100,
        panel=report["panel_sha256"],
        pairs=tests,
    )


def main(record):
    raw = (HERE / "panels.json").read_bytes()
    need(sha(raw) == LOCK, "unexpected data")
    results = {name: study(p, name.endswith("/none")) for name, p in views(json.loads(raw))}
    primary = [
        entry["settings"][1]
        for subj in SUBJECTS
        for entry in results[subj + "/none"]["pairs"].values()
    ]
    gain = sum(q["q"] > q["loose"] for q in primary)
    print(
        "Primary",
        gain,
        "of",
        len(primary),
        "target",
        gain >= 6,
        "sum radii",
        sum(x["q"] for x in primary),
        sum(x["loose"] for x in primary),
    )
    print(
        "Curves requiring Pareto DP",
        sum(bool(t["dp"]) for u in results.values() for t in u["pairs"].values()),
        sum(bool(t["flat_dp"]) for u in results.values() for t in u["pairs"].values()),
    )
    for k in [*SUBJECTS, "all"]:
        base = results[k + "/none"]
        print(
            k,
            "hits",
            base["hits"],
            "top",
            base["top"],
            "radii",
            [
                (key, [(x["q"], x["loose"]) for x in t["settings"]])
                for key, t in base["pairs"].items()
            ],
        )
        print(
            "Without",
            [
                (language, results[k + "/" + language]["top"])
                for language in LANGS
                if results[k + "/" + language]["top"] != base["top"]
            ],
        )
    pin("results", results, record)


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--record", action="store_true")
    main(ap.parse_args().record)
