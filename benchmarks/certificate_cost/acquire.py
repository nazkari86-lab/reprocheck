"""Fetch data files at frozen commits. No code or pickle deserialization."""

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOCK = ROOT / "sha256.json"
PLAN = json.loads((ROOT / "protocol.json").read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def acquire(raw, fetch, register=False):
    raw.mkdir(exist_ok=True, parents=True)
    known = json.loads(LOCK.read_text()) if LOCK.exists() else {}
    if not known and not register:
        raise ValueError("source manifest required")
    result = {}
    for name, url in PLAN["sources"].items():
        path = raw / name
        if fetch and not path.is_file():
            with tempfile.TemporaryDirectory(dir=raw) as tmp:
                candidate = Path(tmp) / name
                subprocess.run(
                    [
                        "curl",
                        "--fail",
                        "--silent",
                        "--show-error",
                        "--location",
                        "--proto",
                        "=https",
                        "--max-time",
                        "120",
                        "--max-filesize",
                        "64000000",
                        "--retry",
                        "2",
                        "--output",
                        str(candidate),
                        url,
                    ],
                    check=True,
                )
                if known and digest(candidate) != known[name]:
                    raise ValueError(f"changed download {name}")
                candidate.replace(path)
        result[name] = digest(path)
        if known and result[name] != known[name]:
            raise ValueError(f"changed source {name}")
        print("SHA256", name, result[name], flush=True)
    if not known and register:
        with LOCK.open("x") as handle:
            json.dump(result, handle, indent=2, sort_keys=True)
            handle.write("\n")
    elif result != known:
        raise ValueError("manifest mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--register", action="store_true")
    acquire(**vars(parser.parse_args()))
