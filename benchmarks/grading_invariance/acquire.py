"""Read-only downloads of frozen grading data. Never import remote code."""

import argparse
import hashlib
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
LOCK = ROOT / "files.lock.json"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inputs():
    data = json.loads((ROOT / "inputs.json").read_text())
    spec = {"official": data["official"], "discovery": data["discovery"]}
    for row in data["leaderboard"]:
        name = row["dataset"].split("/details_")[1]
        if name in spec or Path(name).name != name:
            raise ValueError("Invalid dataset identifier")
        spec[name] = row
    return spec


def retrieve(directory, key, row, lock):
    output = directory / (key + ".parquet")
    if not output.exists():
        url = "https://huggingface.co/datasets/{}/resolve/{}/{}".format(
            row["dataset"], row["revision"], quote(row["path"])
        )
        tmp = output.with_suffix(".part")
        subprocess.run(
            [
                "curl",
                "-fsSL",
                "--max-time",
                "90",
                "--max-filesize",
                "75000000",
                "--retry",
                "2",
                url,
                "-o",
                str(tmp),
            ],
            check=True,
        )
        with tmp.open("rb") as file:
            if file.read(4) != b"PAR1":
                raise ValueError(f"unexpected payload for {key}")
        if lock and sha(tmp) != lock[key]:
            raise ValueError(f"unexpected download digest for {key}")
        tmp.replace(output)
    observed = sha(output)
    if lock and lock[key] != observed:
        raise ValueError(f"changed file for {key}")
    print(key, output.stat().st_size, flush=True)
    return key, observed


def verify(directory):
    lock = json.loads(LOCK.read_text())
    if lock.keys() != inputs().keys():
        raise ValueError("Unexpected file set")
    for name, value in lock.items():
        if sha(directory / (name + ".parquet")) != value:
            raise ValueError(f"Bad SHA-256 for {name}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--raw", type=Path, required=True)
    args = p.parse_args()
    args.raw.mkdir(parents=True, exist_ok=True)
    spec = inputs()
    known = json.loads(LOCK.read_text()) if LOCK.exists() else {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        done = dict(pool.map(lambda k: retrieve(args.raw, k, spec[k], known), spec))
    if not known:
        LOCK.write_text(json.dumps(done, sort_keys=True, indent=2) + "\n")
    verify(args.raw)


if __name__ == "__main__":
    main()
