"""Download only public MMLU data. Never execute code from the data sources."""

import argparse
import base64
import gzip
import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
CATALOG = json.loads((ROOT / "catalog.json").read_text())
SUBJECTS, MODELS = CATALOG["subjects"], CATALOG["models"]
KEYS = "https://huggingface.co/datasets/edinburgh-dawg/mmlu-redux-2.0/resolve/372ea425445d51e1ba1188c56e5e893f8138621f"
MMLU = "https://huggingface.co/datasets/cais/mmlu/resolve/c30699e8356da336a370243923dbaf21066bb9fe/all/test-00000-of-00001.parquet"
MMLU_SHA = "74a41822ce7d3def56e1682f958469c04642a5336a5ce912fa375fdb90fb25d7"
LOCK = ROOT / "sha256.json"


def sources(which):
    if which != "redux":
        yield "mmlu.parquet", MMLU, None
        for i, (version, model, digests) in enumerate(MODELS):
            for j, subject in enumerate(SUBJECTS):
                url = (
                    f"https://storage.googleapis.com/crfm-helm-public/mmlu/benchmark_output/runs/{version}/"
                    f"mmlu:subject={subject},method=multiple_choice_joint,model={model},"
                    f"eval_split=test,groups=mmlu_{subject}/"
                )
                for t, name in enumerate(("instances", "display_predictions")):
                    yield f"helm/{i:02}/{j:02}-{t}.json", url + name + ".json", digests[j][t]
    if which != "helm":
        for sub in SUBJECTS:
            yield f"redux/{sub}.arrow", f"{KEYS}/{sub}/data-00000-of-00001.arrow", None


def verify(raw, which="all"):
    lock = json.loads(LOCK.read_text())
    for name, _, _ in sources(which):
        if hashlib.sha256((raw / name).read_bytes()).hexdigest() != lock[name]:
            raise ValueError(f"Changed data {name}")


def fetch(raw, which, workers):
    local = threading.local()
    known = json.loads(LOCK.read_text()) if LOCK.exists() else {}
    known["mmlu.parquet"] = MMLU_SHA
    data = list(sources(which))

    def download(entry):
        name, url, md5 = entry
        dst = raw / name
        if dst.exists():
            block = dst.read_bytes()
        else:
            dst.parent.mkdir(exist_ok=True, parents=True)
            if not hasattr(local, "client"):
                local.client = httpx.Client(follow_redirects=True, timeout=45)
            for attempt in range(5):
                try:
                    with local.client.stream(
                        "GET", url, headers={"Accept-Encoding": "gzip"}
                    ) as response:
                        response.raise_for_status()
                        stored = b"".join(response.iter_raw())
                    if md5 and base64.b64encode(hashlib.md5(stored).digest()).decode() != md5:
                        raise ValueError(f"Storage digest mismatch for {name}")
                    block = gzip.decompress(stored) if stored[:2] == b"\x1f\x8b" else stored
                    break
                except httpx.HTTPError as exc:
                    if attempt == 4:
                        print(name, str(exc)[:140], flush=True)
                        return None
                    time.sleep(2**attempt)
        digest = hashlib.sha256(block).hexdigest()
        if name in known and digest != known[name]:
            raise ValueError(f"Wrong SHA-256 for {name}")
        if name.endswith(".json") and not isinstance(json.loads(block), list):
            raise ValueError(f"Unexpected response for {name}")
        if not dst.exists():
            dst.write_bytes(block)
        return name, digest

    result = {}
    with ThreadPoolExecutor(workers) as pool:
        for i, row in enumerate(pool.map(download, data), 1):
            if row:
                result[row[0]] = row[1]
            if i % 250 == 0 or i == len(data):
                print(i, len(data), "checked", len(result), flush=True)
    if len(result) != len(data):
        raise RuntimeError("Missing files. Existing downloads are retained.")
    if not LOCK.exists():
        (raw / f"hash-{which}.json").write_text(json.dumps(result, sort_keys=True) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--raw", type=Path, required=True)
    p.add_argument("--only", choices=["helm", "redux", "all"], default="all")
    p.add_argument("--workers", type=int, choices=range(1, 13), default=6)
    args = p.parse_args()
    fetch(args.raw, args.only, args.workers)
