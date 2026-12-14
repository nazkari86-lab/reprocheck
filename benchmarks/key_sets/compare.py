"""Compare public descriptions of the same panel without reading any reference."""

import argparse
import json
from pathlib import Path

from compose import combine
from reader import analyze, check, unique, validate


def load(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def counts(result):
    return {"fixed": len(result["fixed"]), "worlds": result["worlds"]}


def compare(panel, docs, top):
    check(len(docs) >= 2, "need at least two publications")
    summaries = [validate(panel, d, top) for d in docs]
    order = summaries[0]["order"]
    check(all(x["order"] == order for x in summaries), "different rankings")
    intersection = combine([d["blocks"] for d in docs])
    combined = counts(analyze(intersection))
    return {
        "top": top,
        "order": [[panel["models"][i] for i in g] for g in order],
        "edited": len(panel["rows"]),
        "separate": [counts(item) for item in summaries],
        "together": combined,
        "unique": combined["worlds"] == "1",
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", type=Path, required=True)
    ap.add_argument("--views", type=Path, nargs="+", required=True)
    ap.add_argument("--top", type=int, default=5)
    args = ap.parse_args()
    try:
        print(
            json.dumps(compare(load(args.panel), [load(p) for p in args.views], args.top), indent=2)
        )
    except (OSError, ValueError, RecursionError) as exc:
        raise SystemExit("REJECT " + str(exc)) from exc
