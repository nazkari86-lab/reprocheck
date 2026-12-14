"""Project a locked screening run onto non-text pair counts for offline checking."""

import argparse
import json
from pathlib import Path

import numpy as np
from acquire import ROOT, verify
from evaluate import BUDGETS, annotations, paired, require
from screen import METHODS, ORDER, fingerprint


def project(raw, cache):
    verify(raw)
    frozen = json.loads(ORDER.read_text())
    index = json.loads((cache / "index.json").read_text())
    require(fingerprint(index) == frozen["index_sha256"], "index mismatch")
    data = np.load(cache / "screen.npz", allow_pickle=False)
    scores = data["scores"][:, data["targets"]]
    orders = data["orders"]
    require([fingerprint(r.tolist()) for r in orders] == frozen["orders_sha256"], "orders changed")
    _, bad, _, _ = annotations(raw, index, data["answer"])
    original = paired(scores)
    report = {}
    for name, order in zip(METHODS, orders[: len(METHODS)], strict=True):
        report[name] = []
        for percent in BUDGETS:
            n = (len(order) * percent + 99) // 100
            prefix = order[:n]
            hits = prefix[bad[prefix]]
            a, b = paired(scores[hits])
            x, y = paired(scores[prefix])
            report[name].append(
                {
                    "reviewed": n,
                    "hits": int(len(hits)),
                    "counts": np.column_stack(
                        (original[0] - a, original[1] - b, original[0] - x, original[1] - y)
                    ).tolist(),
                }
            )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    file = ROOT / "results" / "counts.json"
    text = json.dumps(project(args.raw, args.cache), sort_keys=True, separators=(",", ":")) + "\n"
    if args.write:
        with file.open("x") as stream:
            stream.write(text)
    else:
        require(file.read_text() == text, "offline counts changed")
    print("Checked shared counts")
