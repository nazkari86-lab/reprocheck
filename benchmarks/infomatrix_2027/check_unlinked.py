"""Require the precise status of the two archived sklearn datasets without prediction IDs."""

import json
import sys
from pathlib import Path

from reprocheck.version import __version__


def main(path: Path) -> None:
    report = json.loads(path.read_bytes())
    linkage = report["parameters"]["prediction_alignment"]
    if not (
        report["tool_version"] == __version__
        and report["status"] == "needs_review"
        and [finding["code"] for finding in report["findings"]]
        == ["prediction_alignment_inconclusive"]
        and linkage["status"] == "inconclusive"
        and linkage["issues"] == ["no_usable_shared_key"]
        and linkage["test_rows"] == linkage["prediction_rows"] > 0
        and report["claims"]
        and all(c["status"] == "verified" for c in report["claims"])
    ):
        raise SystemExit(f"Unexpected evidence or coverage in {path}")
    print(f"{path.name} · arithmetic verified, prediction linkage inconclusive")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
