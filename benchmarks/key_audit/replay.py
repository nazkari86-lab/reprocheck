"""Run the frozen MMLU audit and check every result without editing it."""

import argparse
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(script, *args):
    subprocess.run([sys.executable, "-B", ROOT / script, *args], check=True)


def replay(raw, fetch):
    run("check_encoding.py")
    if fetch:
        run("acquire.py", "--raw", raw)
    with tempfile.TemporaryDirectory() as cache:
        for name in ("screen.py", "evaluate.py", "export_counts.py"):
            run(name, "--raw", raw, "--cache", cache)
    subprocess.run([sys.executable, "-I", "-S", ROOT / "verify_offline.py"], check=True)
    for name in ("summary", "random", "pairs", "counts", "stability"):
        result = ROOT / "results" / (name + ".json")
        print("MATCH", result.name, hashlib.sha256(result.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    replay(args.raw, args.fetch)
