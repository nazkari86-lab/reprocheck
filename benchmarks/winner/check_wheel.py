"""Cross-check the installed public API on benchmark keys and extremal synthetic keys."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from reprocheck.winner import inspect_winner
from outcomes import answers, panel
from inputs import PLAN, HERE, encode, groups, need
from preflight import caps


def run(raw, folder):
    forecast = json.loads((HERE / "forecast.json").read_bytes())["tasks"]
    sources = json.loads((HERE / "observed.json").read_bytes())["tasks"]
    benchmark = json.loads((HERE / "results.json").read_bytes())
    pp = folder / "panel.json"
    kk = folder / "key.json"
    count = 0
    envelope = 0
    for name, result in benchmark.items():
        key, src = answers(raw / "truth", name, forecast[name])
        need(src == sources[name]["source"], "labels")
        for panel_id, cols in PLAN["panels"].items():
            rows = panel(forecast[name], cols)
            models = [PLAN["models"][i].split("_")[0] for i in cols]
            for mode, b in [("hash", 1), ("stress", 1), ("hash", 0)]:
                ref = result[f"{panel_id}-{mode}-{b}"]
                public = dict(models=models, rows=rows, groups=groups(name, rows, mode == "stress"))
                pp.write_bytes(encode(public))
                kk.write_bytes(encode({"labels": key}))
                digest = sha256(pp.read_bytes()).hexdigest()
                test = inspect_winner(pp, b, digest, audit=kk)
                need(
                    test["leader"] == ref["leader"]
                    and test["hits"] == ref["hits"]
                    and test["probability"] == ref["exact"]
                    and test["blocks_to_lose"] == ref["radius"],
                    "real key",
                )
                count += 1
                limits = caps(public, b)
                for j, model in enumerate(models):
                    kk.write_bytes(encode(dict(labels=[r[j] for r in rows])))
                    extremum = inspect_winner(pp, b, digest, audit=kk)
                    need(
                        limits[model]["cap"] == extremum["probability"]
                        and limits[model]["max_radius"] == extremum["blocks_to_lose"],
                        "extremal key",
                    )
                    envelope += 1
    print("PASS", count, "observed audits and", envelope, "public ceilings")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("raw", type=Path)
    args = ap.parse_args()
    with TemporaryDirectory() as d:
        run(args.raw, Path(d))
