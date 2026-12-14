"""Build the fixed digit panel. Test labels and human votes are never read."""

import argparse
import gzip
import json
import struct
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from fetch import HERE, check, digest, verify

SPECS = json.loads((HERE / "protocol.json").read_bytes())["digits"]
K = SPECS["neighbors"]
NAMES = [f"KNN-{b}x{b}-{kind}-{k}" for b in [2, 4] for kind in ["gray", "binary"] for k in K]


def idx(path, n, image):
    data = gzip.decompress(path.read_bytes())
    header = struct.pack(">IIII", 2051, n, 28, 28) if image else struct.pack(">II", 2049, n)
    check(
        data.startswith(header) and len(data) == len(header) + n * (784 if image else 1),
        "idx " + path.name,
    )
    x = np.frombuffer(data, np.uint8, offset=len(header))
    return x.reshape(n, 28, 28) if image else x


def features(images, block, binary):
    side = 28 // block
    sums = images.reshape(len(images), side, block, side, block).sum(axis=(2, 4), dtype=np.int32)
    x = sums.reshape(len(images), -1) // (block * block * 8)
    return (x >= 12 if binary else x).astype(np.float32)


def winners(y, neighbors):
    votes = np.bincount(y[neighbors], minlength=10)
    return votes.argmax()


def nearest(x, y, test):
    # Integer arithmetic in float32, including multiplication and accumulation.
    check(x.shape[1] * 31 * 31 * 2 < 2**24 and x.max() <= 31 and test.max() <= 31, "precision")
    train_norm = (x * x).sum(axis=1)
    ids = np.arange(len(x))
    output = np.empty((len(test), len(K)), dtype=np.uint8)
    checked = 0
    for start in range(0, len(test), 96):
        z = test[start : start + 96]
        dist = z @ x.T
        dist *= -2
        dist += train_norm
        dist += (z * z).sum(axis=1)[:, None]
        threshold = np.partition(dist, K[-1] - 1, axis=1)[:, K[-1] - 1]
        for q, d in enumerate(dist):
            pos = start + q
            valid = ids[d <= threshold[q]]
            near = valid[np.argsort(d[valid], kind="stable")[: K[-1]]]
            output[pos] = [winners(y, near[:k]) for k in K]
            if pos % 997 == 0:
                delta = x.astype(np.int32) - z[q].astype(np.int32)
                exact = (delta * delta).sum(axis=1, dtype=np.int32)
                slow = np.lexsort((ids, exact))[: K[-1]]
                check(np.array_equal(d, exact) and np.array_equal(near, slow), "distance/tie")
                checked += 1
    print("verified integer distance rows", checked, flush=True)
    return output


def compute(raw):
    names = [
        "train-images-idx3-ubyte.gz",
        "train-labels-idx1-ubyte.gz",
        "t10k-images-idx3-ubyte.gz",
    ]
    verify(raw, names)
    x = idx(raw / names[0], 60000, True)
    y = idx(raw / names[1], 60000, False)
    z = idx(raw / names[2], 10000, True)
    check(y.max() == 9 and y.min() == 0, "train labels")
    panels = []
    with threadpool_limits(limits=1, user_api="blas"):
        for block in [2, 4]:
            for binary in (False, True):
                panel = nearest(features(x, block, binary), y, features(z, block, binary))
                panels.append(panel)
                print(block, binary, digest(panel.tobytes()), flush=True)
    return np.column_stack(panels)


def load(path):
    data = path.read_bytes()
    expected = (HERE / "digits.sha256").read_text().split()[0]
    check(len(data) == 200000 and digest(data) == expected, "digit panel")
    return np.frombuffer(data, dtype=np.uint8).reshape(10000, 20)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    opts = ap.parse_args()
    check(not opts.out.exists(), "use a fresh prediction path")
    predictions = compute(opts.raw)
    with opts.out.open("xb") as f:
        f.write(predictions.tobytes())
    if (HERE / "digits.sha256").exists():
        load(opts.out)
    print("DIGITS", digest(opts.out.read_bytes()), flush=True)
