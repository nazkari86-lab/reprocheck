"""Retrieve only the pinned score matrices and the independent aggregate table."""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCES = ROOT / "sources"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    spec = json.loads((ROOT / "protocol.json").read_text())
    base = f"https://huggingface.co/datasets/{spec['source']}/resolve/{spec['revision']}"
    paths = [f"scores/{task}.parquet" for task in spec["benchmarks"]]
    paths.append("aggregate/model_scores.parquet")
    manifest = ROOT / "sources.lock.json"
    known = json.loads(manifest.read_text()) if manifest.exists() else {}
    observed = {}
    for name in paths:
        path = SOURCES / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            tmp = path.with_suffix(".part")
            subprocess.run(
                [
                    "curl",
                    "-fsSL",
                    "--retry",
                    "3",
                    "--max-time",
                    "50",
                    f"{base}/{name}",
                    "-o",
                    str(tmp),
                ],
                check=True,
            )
            if tmp.read_bytes()[:4] != b"PAR1" or (known and digest(tmp) != known[name]):
                raise ValueError(f"Unexpected payload for {name}")
            tmp.replace(path)
        observed[name] = digest(path)
        print(name, path.stat().st_size, flush=True)
    if known:
        if known != observed:
            raise ValueError("Score files differ from the source lock")
    else:
        manifest.write_text(json.dumps(observed, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
