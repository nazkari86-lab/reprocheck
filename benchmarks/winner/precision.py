"""Post-hoc diagnostic only. The archived losses and decisions stay fixed."""

import argparse
import json
import math
from pathlib import Path
from inputs import HERE, collect, save
from outcomes import answers


def run(folder, record):
    refs = json.loads((HERE / "alignment.json").read_bytes())
    output = {}
    for name, data in refs.items():
        vectors = []
        item = collect(folder / "public", name, vectors)
        labels, _ = answers(folder / "truth", name, item)
        losses = []
        for col in vectors:
            eps = 2**-23
            clipped = [[min(1 - eps, max(eps, x)) for x in row] for row in col]
            loss = -math.fsum(
                math.log(row[y] / sum(row)) for row, y in zip(clipped, labels, strict=True)
            ) / len(labels)
            losses.append(round(loss, 10))
        output[name] = losses
    for i in range(5):
        print(
            i,
            max(abs(refs[n][i][0] - refs[n][i][1]) for n in refs),
            max(abs(refs[n][i][0] - output[n][i]) for n in refs),
        )
    save("precision", output, record)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    run(args.folder, args.record)
