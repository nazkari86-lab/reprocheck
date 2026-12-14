"""Acquire pinned data files only. Never import upstream code."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "reassessment"))
from fetch import check_file, encode, require, SOURCES  # noqa: E402


def acquire(raw, plan="lineage", fetch=False):
    file_name = "lineage" if plan == "linkage" else plan
    sources = json.loads((ROOT / (file_name + ".json")).read_bytes())["sources"]
    if plan == "linkage":
        sources = {**SOURCES, **{k: v for k, v in sources.items() if k.startswith("selector_")}}
    if plan == "lineage":
        sources = {
            **{k: SOURCES[k] for k in ("predictions.npy", "oracle.npy", "overview.csv")},
            **sources,
        }
    raw.mkdir(parents=True, exist_ok=True)
    hashes = {}
    prior = {}
    for name, record in sources.items():
        path = raw / name
        if record["git_blob"] in prior:
            path = prior[record["git_blob"]]
            if not (raw / name).exists():
                (raw / name).write_bytes(path.read_bytes())
            path = raw / name
        if fetch and not path.exists():
            with TemporaryDirectory(dir=raw) as tmp:
                dest = Path(tmp) / name
                subprocess.run(
                    [
                        "curl",
                        "--proto",
                        "=https",
                        "--fail",
                        "--silent",
                        "--show-error",
                        "--location",
                        "--retry",
                        "2",
                        "--max-time",
                        "900",
                        "--output",
                        str(dest),
                        record["url"],
                    ],
                    check=True,
                )
                check_file(dest, record)
                dest.replace(path)
        hashes[name] = check_file(path, record)
        prior[record["git_blob"]] = path
        print("SOURCE", name, hashes[name], flush=True)
    return hashes


def result(name, data, create):
    path = ROOT / "results" / (name + ".json")
    blob = encode(data)
    if create and not path.exists():
        path.parent.mkdir(exist_ok=True)
        with path.open("xb") as f:
            f.write(blob)
    require(path.read_bytes() == blob, "result changed: " + name)
    print("MATCH", path.name, hashlib.sha256(blob).hexdigest(), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--plan", default="lineage")
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()
    acquire(args.raw, args.plan, args.fetch)
