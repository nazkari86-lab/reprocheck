"""Issue paired reports with temporary holder material or check public reports only."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

from reprocheck.batch_order import rank
from reprocheck.key_sets import Items
from reprocheck.order_overlap import count_orders
from reprocheck.public_review import encode, require

HERE = Path(__file__).resolve().parent
EXPECTED = json.loads((HERE / "results.json").read_bytes())


def call(app, *args, reject=False):
    proc = run(list(map(str, (app, *args))), capture_output=True, text=True)
    if reject:
        require(
            proc.returncode == 1 and proc.stderr.strip() == "REJECT unlinked commitments",
            "wrong rejection",
        )
    else:
        require(proc.returncode == 0, "native verifier failed " + proc.stderr[:140])
    return proc.stdout.strip()


def normalize(row):
    # Local classes 0/1 are lower/higher non-old. Replace all IDs and sort
    # solely by the public response pattern, never by the revised reference.
    items = []
    for (_, old, vs), y in zip(row["panel"]["rows"], row["reference"], strict=True):
        codes = sorted(set(range(3)) - {old}) + [old]
        items.append(([codes.index(v) for v in vs], codes.index(y)))
    items.sort(key=lambda pair: pair[0])
    public = {
        "classes": 3,
        "models": row["panel"]["models"],
        "rows": [[str(i), 2, p] for i, (p, _) in enumerate(items)],
    }
    return public, [t for _, t in items]


def issue(app, d, row, toy=False, canonical=True):
    d.mkdir(parents=True, exist_ok=False)
    panel, labels = normalize(row) if canonical else (row["panel"], row["reference"])
    m = len(panel["models"])
    paths = [d / (v + ".json") for v in "AB"]
    anchors = [d / (v + ".anchor") for v in "AB"]
    for name, p in zip("AB", paths, strict=True):
        t = row["tables"][name]
        x = dict(panel, fixed=t["fixed"])
        require(Items.parse(x).totals(labels) == t["updated"], "normalization changed totals")
        p.write_bytes(encode(x))
    with TemporaryDirectory() as tmp:
        ref, s, t = [Path(tmp) / n for n in ("ref", "s", "t")]
        ref.write_bytes(encode({"labels": labels}))
        pins = call(app, "enroll-pair", *paths, ref, anchors[0], s, anchors[1], t).split()
        require(pins == [sha256(a.read_bytes()).hexdigest() for a in anchors], "pins")
        (d / "pins.json").write_bytes(encode(dict(zip("AB", pins, strict=True))))
        for name, p, a, opening in zip("AB", paths, anchors, [s, t], strict=True):
            for k in [1] if toy else [1, m]:
                call(app, "issue", p, a, opening, k, "pruned", d / f"{name}-{k}.proof")
        if toy:
            ref.write_bytes(encode({"labels": [0, 0]}))
            other = Path(tmp) / "other"
            pin = call(app, "enroll", paths[1], ref, d / "other.anchor", other)
            call(app, "issue", paths[1], d / "other.anchor", other, 1, "pruned", d / "other.proof")
            (d / "other.pin").write_text(pin + "\n")


def verify(app, d, expected, k, counts=True):
    pins = json.loads((d / "pins.json").read_bytes())
    arguments = []
    for side in "AB":
        arguments.append(
            [d / f"{side}.json", d / f"{side}.anchor", pins[side], k, d / f"{side}-{k}.proof"]
        )
    results = json.loads(call(app, "verify-pair", *arguments[0], *arguments[1]))
    left, right = [json.loads(a[0].read_bytes()) for a in arguments]
    views = {key: left[key] for key in ("classes", "models", "rows")}
    for tag, table, entry in zip("AB", (left, right), results, strict=True):
        old = expected["tables"][tag]
        require(
            table["fixed"] == old["fixed"] and entry["groups"] == rank(old["updated"], k), "order"
        )
        views[tag] = dict(fixed=table["fixed"], order=entry["groups"], top=k)
    if counts:
        scores = count_orders(views)["counts"]
        for side in ("A", "B", "AB"):
            x = expected["cuts"][str(k)][side]
            require(
                scores[side]["keys"] == x["keys"] and len(scores[side]["forced"]) == x["forced"],
                "counts",
            )
    if d.name == "toy":
        other = [
            d / "B.json",
            d / "other.anchor",
            (d / "other.pin").read_text().strip(),
            1,
            d / "other.proof",
        ]
        alternate = json.loads(call(app, "verify", *other))
        require(alternate["groups"] == results[1]["groups"], "control winner")
        call(app, "verify-pair", *arguments[0], *other, reject=True)
    print(
        "ACCEPT", d.name, k, "proof bytes", sum(t["rank_proof_bytes"] for t in results), flush=True
    )


def toy_panel():
    view = json.loads((HERE.parents[1] / "examples/two-orders.json").read_bytes())
    panel = {key: view[key] for key in ("classes", "models", "rows")}
    tables = {}
    for name in "AB":
        x = view[name]
        scores = Items.parse(dict(panel, fixed=x["fixed"])).totals([1, 0])
        require(rank(scores, 1) == x["order"], "toy order")
        tables[name] = dict(fixed=x["fixed"], updated=scores)
    return dict(
        panel=panel,
        tables=tables,
        reference=[1, 0],
        cuts={
            "1": {
                "A": {"keys": "2", "forced": 0},
                "B": {"keys": "3", "forced": 0},
                "AB": {"keys": "1", "forced": 2},
            }
        },
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True, type=Path)
    ap.add_argument("--folder", required=True, type=Path)
    ap.add_argument("--create-from", type=Path)
    opt = ap.parse_args()
    app = opt.app.resolve()
    if opt.create_from:
        raw = opt.create_from.read_bytes()
        require(sha256(raw).hexdigest() == EXPECTED["panel_file_sha256"], "wrong input")
        opt.folder.mkdir(exist_ok=False, parents=True)
        for name, row in json.loads(raw).items():
            with TemporaryDirectory() as td:
                temp = Path(td) / name
                issue(app, temp, row, canonical=False)
                for k in (1, len(row["panel"]["models"])):
                    verify(app, temp, row, k, counts=False)
            issue(app, opt.folder / name, row)
        issue(app, opt.folder / "toy", toy_panel(), toy=True)
    for name, expected in EXPECTED["splits"].items():
        for cut in expected["cuts"]:
            verify(app, opt.folder / name, expected, int(cut))
    verify(app, opt.folder / "toy", toy_panel(), 1)
    print("PASS 8 real pairs, 1 teaching pair and 1 independently valid but unlinked control")
