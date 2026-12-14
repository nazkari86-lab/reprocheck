"""Rebuild the HELM Lite × GSM8K-Platinum panel from public data files."""

import argparse
import base64
import gzip
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAT = json.loads((HERE / "catalog.json").read_bytes())
LOCK = HERE / "sources.lock.json"
ORIGIN = "https://storage.googleapis.com/crfm-helm-public/lite/benchmark_output/runs"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def specs():
    for name, (url, _) in CAT["inputs"].items():
        yield name, url, None
    for i, (release, model, questions, predictions) in enumerate(CAT["runs"]):
        for name, md5 in [("instances", questions), ("display_predictions", predictions)]:
            url = f"{ORIGIN}/v1.{release}.0/{model}/{name}.json"
            yield f"{i:02}-{name}.json", url, md5


def collect(folder, fetch):
    expected = json.loads(LOCK.read_bytes()) if LOCK.is_file() else {}
    for name, (_, sha) in CAT["inputs"].items():
        expected[name] = sha
    folder.mkdir(exist_ok=True, parents=True)

    def download(record):
        name, url, md5 = record
        path = folder / name
        if not path.exists() and fetch:
            import httpx

            for attempt in range(4):
                try:
                    with httpx.stream(
                        "GET",
                        url,
                        timeout=45,
                        follow_redirects=True,
                        headers={"Accept-Encoding": "gzip"},
                    ) as r:
                        r.raise_for_status()
                        data = b"".join(r.iter_raw())
                    break
                except httpx.HTTPError:
                    if attempt == 3:
                        raise
                    time.sleep(2**attempt)
            if md5:
                require(
                    base64.b64encode(hashlib.md5(data).digest()).decode() == md5,
                    "storage checksum " + name,
                )
            if data.startswith(b"\x1f\x8b"):
                data = gzip.decompress(data)
            if name in expected:
                require(hashlib.sha256(data).hexdigest() == expected[name], "source SHA " + name)
            with path.open("xb") as f:
                f.write(data)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if name in expected:
            require(digest == expected[name], "source SHA " + name)
        return name, digest

    result = {}
    with ThreadPoolExecutor(6) as workers:
        for n, (name, digest) in enumerate(workers.map(download, specs()), 1):
            result[name] = digest
            if n % 20 == 0:
                print("verified", n, flush=True)
    require(len(result) == 190, "catalog")
    if LOCK.exists():
        require(result == expected, "incomplete lock")
    elif fetch:
        (folder / "candidate-lock.json").write_text(
            json.dumps(result, indent=1, sort_keys=True) + "\n"
        )
    else:
        raise ValueError("missing source lock")
    print("PASS", len(result), "raw files")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()
    collect(args.raw, args.fetch)
