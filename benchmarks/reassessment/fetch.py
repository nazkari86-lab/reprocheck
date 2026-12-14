"""Fetch data only. Validate pinned upstream blob IDs before using any file."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
SOURCES = json.loads((HERE / "protocol.json").read_bytes())["sources"]
SOURCES["overview.csv"] = json.loads((HERE / "encoding.json").read_bytes())["overview"]
RESULTS = HERE / "results"


def require(condition, why):
    if not condition:
        raise ValueError(why)


def encode(data):
    return (
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def check_file(path, record):
    buf = path.read_bytes()
    require(len(buf) == record["bytes"], "wrong size " + path.name)
    git = hashlib.sha1(b"blob " + str(len(buf)).encode() + b"\0" + buf, usedforsecurity=False)
    require(git.hexdigest() == record["git_blob"], "unexpected data " + path.name)
    return hashlib.sha256(buf).hexdigest()


def acquire(raw, *, fetch=False, revised=False, only=None):
    raw.mkdir(exist_ok=True, parents=True)
    sources = {}
    for name, record in SOURCES.items():
        if (name == "real.json") != revised or (only is not None and name not in only):
            continue
        path = raw / name
        if fetch and not path.exists():
            with TemporaryDirectory(dir=raw) as tmp:
                dest = Path(tmp) / name
                subprocess.run(
                    [
                        "curl",
                        "--fail",
                        "--silent",
                        "--show-error",
                        "--location",
                        "--proto",
                        "=https",
                        "--retry",
                        "2",
                        "--max-time",
                        "180",
                        "--output",
                        str(dest),
                        record["url"],
                    ],
                    check=True,
                )
                check_file(dest, record)
                dest.replace(path)
        sources[name] = check_file(path, record)
        print("SOURCE", name, sources[name], flush=True)
    return sources


def check_result(name, data, create):
    blob = encode(data)
    path = RESULTS / (name + ".json")
    if create and not path.exists():
        RESULTS.mkdir(exist_ok=True)
        with path.open("xb") as f:
            f.write(blob)
    require(path.read_bytes() == blob, "changed result " + name)
    print("MATCH", name, hashlib.sha256(blob).hexdigest(), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()
    acquire(args.raw, fetch=args.fetch)
