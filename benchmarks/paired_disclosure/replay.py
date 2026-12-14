"""Recompute every study output into a temporary directory and compare bytes."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from fetch import ROOT, digest


def run(script, *args):
    subprocess.run([sys.executable, str(ROOT / script), *args], check=True)


def replay(hc2: Path, node: bool, raw: Path | None, fetch: bool):
    if not __debug__:
        raise SystemExit("Do not disable validation assertions")
    expected = ROOT / "results"
    if digest(hc2) != json.loads((ROOT / "hc2.lock.json").read_text())["archive_sha256"]:
        raise ValueError("HC2 archive digest differs")
    with tempfile.TemporaryDirectory() as out:
        target = Path(out)
        hc = ["--hc2", hc2]
        run("evaluate.py", "--output", target / "llm")
        run("evaluate.py", *hc, "--output", target / "hc2")
        run("sensitivity.py", *hc, "--output", target)
        extra = ["--node", target / "second_verifier.json"] if node else []
        run("roundtrip.py", *hc, "--output", target / "authentication.json", *extra)
        names = sorted(p.relative_to(expected) for p in expected.rglob("*.json"))
        if raw:
            run(
                "format_check.py",
                "--raw",
                raw,
                "--output",
                target / "format_check.json",
                *(["--fetch"] if fetch else []),
            )
        else:
            names.remove(Path("format_check.json"))
        if not node:
            names.remove(Path("second_verifier.json"))
        if sorted(p.relative_to(target) for p in target.rglob("*.json")) != names:
            raise ValueError("Unexpected result inventory")
        for name in names:
            if (target / name).read_bytes() != (expected / name).read_bytes():
                raise ValueError(f"Reproduction differs for {name}")
            print("MATCH", name, digest(target / name))
        for cohort in ("llm", "hc2"):
            metrics = json.loads((target / cohort / "summary.json").read_text())
            print(cohort, "gain >= 0.25:", metrics["0.05"]["gain"] >= 0.25)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--hc2", type=Path, required=True)
    parser.add_argument("--node", action="store_true", help="Also reproduce the Web Crypto checks")
    parser.add_argument("--raw", type=Path, help="Directory with gsm8k.parquet and lsat.parquet")
    parser.add_argument("--fetch", action="store_true", help="Fetch missing raw files into --raw")
    args = parser.parse_args()
    if args.fetch and not args.raw:
        parser.error("--fetch needs --raw")
    replay(args.hc2, args.node, args.raw, args.fetch)
