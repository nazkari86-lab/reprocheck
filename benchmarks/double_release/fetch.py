"""Fetch pinned public files into a local cache. Never import upstream scripts."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / "protocol.json").read_bytes())


def fetch(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, pin in PLAN["sources"].items():
        path = folder / Path(name).name
        if path.exists():
            raw = path.read_bytes()
        else:
            url = (
                "https://raw.githubusercontent.com/jsbaan/calibration-on-disagreement-data/"
                + PLAN["revision"]
                + "/"
                + name
            )
            with urlopen(url, timeout=90) as response:
                raw = response.read(2_000_000)
        if sha256(raw).hexdigest() != pin:
            raise ValueError(f"Digest mismatch for {name}")
        if not path.exists():
            with path.open("xb") as f:
                f.write(raw)
        print("OK", name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    fetch(parser.parse_args().folder)
