"""Repeat the frozen study without modifying the recorded outputs."""

import argparse
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from acquire import ROOT, sha


def run(script, *args):
    subprocess.run([sys.executable, str(ROOT / script), *args], check=True)


def replay(raw, fetch):
    if not __debug__:
        raise ValueError("Enable validation assertions")
    if fetch:
        for name in ("acquire.py", "majority.py"):
            run(name, "--raw", raw)
    with TemporaryDirectory() as dest:
        out = Path(dest) / "results"
        for name in ("audit_sources.py", "joint.py"):
            run(name, "--raw", raw, "--output", out)
        run("review_order.py", "--results", out, "--write")
        expected = ROOT / "results"
        if sorted(p.name for p in out.glob("*.json")) != sorted(
            p.name for p in expected.glob("*.json")
        ):
            raise ValueError("Result inventory mismatch")
        for path in sorted(out.glob("*.json")):
            if path.read_bytes() != (expected / path.name).read_bytes():
                raise ValueError(f"Changed results in {path.name}")
            print("MATCH", path.name, sha(path), flush=True)
        grades = Path(dest) / "scores.csv"
        run("export_grades.py", "--raw", raw, "--csv", grades)
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-S",
                str(ROOT / "verify_joint.py"),
                "--csv",
                grades,
                "--results",
                out,
            ],
            check=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    replay(args.raw, args.fetch)
