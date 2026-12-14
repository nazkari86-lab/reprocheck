"""Bounded read-only download of registered OpenML run descriptions and ARFFs."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import argparse
import json
from pathlib import Path
import subprocess
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / "protocol.json").read_bytes())


def check(value, msg):
    if not value:
        raise ValueError(msg)


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode()


def pin(name, obj, create):
    file = HERE / (name + ".json")
    blob = encode(obj)
    if create:
        with file.open("xb") as fp:
            fp.write(blob)
    check(blob == file.read_bytes(), "drift: " + name)
    print("MATCH", name, sha256(blob).hexdigest(), flush=True)


def download(dest, url, limit):
    if dest.exists():
        return dest.read_bytes()
    raw = subprocess.check_output(
        [
            "curl",
            "-fsSL",
            "--proto",
            "=https",
            "--retry",
            "2",
            "--max-time",
            "55",
            "--max-filesize",
            str(limit),
            url,
        ]
    )
    check(0 < len(raw) <= limit, "invalid size")
    with dest.open("xb") as fp:
        fp.write(raw)
    return raw


def run(folder, create):
    folder.mkdir(parents=True, exist_ok=True)

    def one(job):
        task, i, r = job
        file = folder / str(r)
        meta = download(
            file.with_suffix(".json"), "https://www.openml.org/api/v1/json/run/" + str(r), 2_000_000
        )
        obj = json.loads(meta)["run"]
        name, setup, flow = PLAN["models"][i]
        check(
            [int(obj[k]) for k in ("run_id", "task_id", "setup_id", "flow_id")]
            == [r, int(task), setup, flow],
            "identity " + str(r),
        )
        links = [v for v in obj["output_data"]["file"] if v["name"] == "predictions"]
        check(len(links) == 1, "prediction count")
        url = links[0]["url"]
        parts = urlsplit(url)
        check(
            parts.scheme == "https"
            and parts.netloc in ("openml.org", "www.openml.org")
            and parts.path.startswith("/data/download/" + str(links[0]["file_id"]) + "/")
            and parts.path.endswith(".arff"),
            "source URL " + str(r),
        )
        raw = download(file.with_suffix(".arff"), url, 4_000_000)
        check(b"@data" in raw.lower(), "invalid ARFF")
        return str(r), dict(file=int(links[0]["file_id"]), sha256=sha256(raw).hexdigest())

    jobs = [(t, i, r) for t, (_, _, *runs) in PLAN["tasks"].items() for i, r in enumerate(runs)]
    with ThreadPoolExecutor(max_workers=3) as workers:
        result = dict(workers.map(one, jobs))
    check(len(result) == 40, "missing predictions")
    pin("inputs", result, create)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    run(args.folder, args.create)
