"""Fetch the separate, preselected majority-vote results with publisher LFS digests."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from acquire import ROOT, retrieve, sha


def files():
    spec = json.loads((ROOT / "majority.json").read_text())
    return {
        path.split("/")[0]: (
            {"dataset": spec["dataset"], "revision": spec["revision"], "path": path},
            checksum,
        )
        for path, checksum in spec["files"].items()
    }


def read_paths(raw):
    for key, (_, checksum) in files().items():
        path = raw / (key + ".parquet")
        if sha(path) != checksum:
            raise ValueError(f"changed file for {key}")
        yield key, path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    folder = parser.parse_args().raw
    folder.mkdir(parents=True, exist_ok=True)
    items = files()
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda k: retrieve(folder, k, items[k][0], {k: items[k][1]}), items))
    list(read_paths(folder))
