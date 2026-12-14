"""Fetch pinned, public data files only. No executable or pickle content."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

HERE = Path(__file__).resolve().parent
SOURCES = json.loads((HERE / "protocol.json").read_bytes())["sources"]
LOCK = HERE / "sources.lock.json"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify(path, names=None, download=False):
    lock = json.loads(LOCK.read_bytes()) if LOCK.exists() else {}
    check(lock or download, "source lock absent")
    path.mkdir(exist_ok=True, parents=True)
    result = {}
    for name in names or SOURCES:
        target = path / name
        if download and not target.exists():
            with TemporaryDirectory(dir=path) as folder:
                candidate = Path(folder) / name
                subprocess.run(
                    [
                        "curl",
                        "-fsSL",
                        "--proto",
                        "=https",
                        "--max-time",
                        "80",
                        "--retry",
                        "2",
                        "--max-filesize",
                        "16000000",
                        "-o",
                        candidate,
                        SOURCES[name],
                    ],
                    check=True,
                )
                sha = digest(candidate.read_bytes())
                check(not lock or sha == lock[name], "unexpected checksum " + name)
                candidate.rename(target)
        sha = digest(target.read_bytes())
        check(not lock or sha == lock[name], "changed source " + name)
        result[name] = sha
        print("verified" if lock else "downloaded", name, target.stat().st_size, sha, flush=True)
    if not lock:
        (path / "candidate.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--download", action="store_true")
    options = ap.parse_args()
    verify(options.raw, download=options.download)
