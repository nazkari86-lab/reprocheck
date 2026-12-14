"""Verify all endpoints with rectangular assignment, no SciPy optimizer."""

import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from panels import HERE, PAIRS, options, panels, require


def bits(x, y):
    # A different encoding from the full square study. Bit position is the
    # prediction row, and identical target sets stay separate if exceptional.
    for k in range(0, 50000, 50):
        pred = x[k : k + 50]
        sets = y[k : k + 50]
        _, first, counts = np.unique(sets, axis=0, return_index=True, return_counts=True)
        lead = int(first[counts.argmax()])
        order = [lead] + [i for i in range(50) if i != lead]
        hit = sets[order][:, pred].transpose(2, 0, 1)
        words = np.packbits(hit, axis=2, bitorder="little")
        yield np.pad(words, ((0, 0), (0, 0), (0, 1))).view("<u8").astype("=u8").tobytes()


def run(args):
    x, y, digests = panels(args)
    saved = json.loads((HERE / "results/endpoints.json").read_bytes())
    require(
        saved["sha256"] == digests and list(map(tuple, saved["pairs"])) == PAIRS, "input identity"
    )
    with TemporaryDirectory() as scratch:
        exe = Path(scratch) / "crosscheck"
        subprocess.run(
            [
                os.environ.get("CXX", "c++"),
                "-std=c++17",
                "-Wall",
                "-Wextra",
                "-O3",
                str(HERE / "crosscheck.cpp"),
                "-o",
                str(exe),
            ],
            check=True,
        )
        raw = subprocess.check_output([str(exe)], input=b"".join(bits(x, y)))
    result = {}
    for line in raw.splitlines():
        a, b, lo, hi = map(int, line.split())
        require((a, b) not in result, "repeated pair")
        result[a, b] = [lo, hi]
    require(
        len(result) == len(PAIRS) and [result[p] for p in PAIRS] == saved["bounds"],
        "endpoint disagreement",
    )
    print("PASS", len(PAIRS), "intervals and", 2000 * len(PAIRS), "block optima")


if __name__ == "__main__":
    run(options().parse_args())
