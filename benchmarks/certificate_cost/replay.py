"""Check the compact study or reproduce all results from the pinned sources."""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def replay(raw, fetch):
    subprocess.run([sys.executable, "-B", "-I", "-S", ROOT / "verify_offline.py"], check=True)
    if fetch and not raw:
        raise ValueError("supply --raw for downloaded data")
    if not raw:
        return
    if fetch:
        subprocess.run(
            [sys.executable, "-B", ROOT / "acquire.py", "--raw", raw, "--fetch"], check=True
        )
    for task in ("evaluate", "diagnostics", "stress", "shared", "dual", "check_proof"):
        subprocess.run([sys.executable, "-B", ROOT / (task + ".py"), "--raw", raw], check=True)
    print("PASS completed full vision replay without rerunning the optimizer")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path)
    parser.add_argument("--fetch", action="store_true")
    replay(**vars(parser.parse_args()))
