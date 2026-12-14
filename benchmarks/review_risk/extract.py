"""Reconstruct the compact numerical fixture from the verified key audit inputs."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "key_audit"))
from acquire import MODELS, verify  # noqa: E402
from evaluate import ORDER, annotations, fingerprint, require  # noqa: E402


def build(raw, cache):
    verify(raw)
    lock = json.loads(ORDER.read_text())
    index = json.loads((cache / "index.json").read_text())
    data = np.load(cache / "screen.npz", allow_pickle=False)
    scores, targets, orders = (data[k] for k in ("scores", "targets", "orders"))
    require(fingerprint(index) == lock["index_sha256"], "index")
    require(np.array_equal(data["answer"], [r[0] for r in index]), "answers")
    require(hashlib.sha256(scores.tobytes()).hexdigest() == lock["score_sha256"], "scores")
    require([MODELS[i][1] for i in targets] == lock["targets"], "target order")
    require(fingerprint(orders[1].tolist()) == lock["orders_sha256"][1], "consensus")
    _, bad, broad, *_ = annotations(raw, index, data["answer"])
    return {
        "size": len(index),
        "columns": [
            hex(int.from_bytes(np.packbits(row, bitorder="little"), "little"))
            for row in scores[:, targets].T
        ],
        "consensus": orders[1].tolist(),
        "policies": {
            "wrong_groundtruth": np.flatnonzero(bad).tolist(),
            "all_issues": np.flatnonzero(broad).tolist(),
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()
    content = (json.dumps(build(args.raw, args.cache), separators=(",", ":")) + "\n").encode()
    path = ROOT / "fixture.json"
    if not path.exists():
        with path.open("xb") as f:
            f.write(content)
    require(path.read_bytes() == content, "fixture mismatch")
    print("MATCH", path.name, hashlib.sha256(content).hexdigest())
