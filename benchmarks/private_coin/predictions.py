"""Stage A. Acquire only task metadata and the two public prediction vectors."""

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / "protocol.json").read_bytes())
TASKS = PLAN["tasks"]
MODELS = PLAN["models"]
BASE = "https://tabrepo.s3.us-west-2.amazonaws.com/contexts/2023_11_14/model_predictions"
REPO = (
    "https://raw.githubusercontent.com/autogluon/tabarena/3785b6f7a7853d992627cf97908081d54d908bd3"
)


def need(test, why):
    if not test:
        raise ValueError(why)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return (json.dumps(obj, separators=(",", ":"), sort_keys=True) + "\n").encode()


def freeze(name, obj, record):
    raw = encode(obj)
    file = HERE / (name + ".json")
    if record:
        with file.open("xb") as f:
            f.write(raw)
    need(raw == file.read_bytes(), name + " drift")
    print("MATCH", name, sha(raw), flush=True)


def get(url, file, limit, byte_range=None):
    if file.is_file():
        need(file.stat().st_size <= limit, "cached size")
        return file.read_bytes()
    with TemporaryDirectory() as tmp:
        headers = Path(tmp) / "headers"
        cmd = [
            "curl",
            "-q",
            "--fail",
            "--silent",
            "--show-error",
            "--proto",
            "=https",
            "--connect-timeout",
            "12",
            "--max-time",
            "40",
            "--max-filesize",
            str(limit),
            "-D",
            str(headers),
        ]
        if byte_range is not None:
            a, b, total = byte_range
            cmd.extend(["--range", f"{a}-{b}"])
        data = subprocess.check_output([*cmd, url], timeout=45)
        need(0 < len(data) <= limit, "response size")
        if byte_range is not None:
            fields = {
                k.lower().strip(): v.strip()
                for line in headers.read_text().splitlines()
                if ":" in line
                for k, v in [line.split(":", 1)]
            }
            need(
                fields.get("content-range") == f"bytes {a}-{b}/{total}" and len(data) == b - a + 1,
                "wrong slice",
            )
            tag = fields.get("etag", "")
            need(re.fullmatch(r'"[A-Fa-f0-9-]{32,64}"', tag), "missing object tag")
            file.with_suffix(".etag").write_text(tag)
        with file.open("xb") as out:
            out.write(data)
        return data


def catalog(folder):
    need(PLAN["source"] == BASE and PLAN["repository"] == REPO, "location")
    files = []
    for path, expected in PLAN["catalog"].items():
        need(
            path
            in ["data/metadata/task_metadata_244.csv", "tabrepo/contexts/context_2023_08_21.py"],
            "catalog file",
        )
        raw = get(REPO + "/" + path, folder / Path(path).name, 150000)
        need(sha(raw) == expected, "catalog drift")
        files.append(raw.decode())
    data, source = files
    active = ast.literal_eval(
        next(
            k.value
            for k in ast.parse(source).body
            if isinstance(k, ast.Assign) and k.targets[0].id == "datasets"
        )
    )
    prior = json.loads((HERE.parent / "conditional_gap" / "protocol.json").read_bytes())
    skip = {s[0] for s in prior["tasks"].values()} | {"wind"}
    allowed = set(active) - skip
    selected = {
        r["name"]: [int(r["tid"]), int(r["did"]), int(float(r["NumberOfInstances"]))]
        for r in csv.DictReader(data.splitlines())
        if r["name"] in allowed
        and r["NumberOfClasses"] == "2.0"
        and 2900 <= float(r["NumberOfInstances"]) <= 50000
    }
    need(len(active) == 211 and len(selected) == 43 and selected == TASKS, "selection")
    need(all(re.fullmatch(r"[-a-zA-Z0-9_]+", k) for k in selected), "task slug")


def vector(data, dtype):
    code = {"float32": "<f", "float16": "<e"}[dtype]
    values = [x for (x,) in struct.iter_unpack(code, data)]
    need(all(0 <= x <= 1 for x in values), "invalid probability")
    return "".join("1" if x >= 0.5 else "0" for x in values)


def read_task(folder, name, fetch=False, fold=0, models=MODELS, offset=0):
    root = folder / name
    url = BASE + "/" + name + f"/{fold}/"
    if fetch:
        root.mkdir(exist_ok=True)
    file = root / "metadata.json"
    raw = get(url + "metadata.json", file, 200000) if fetch else file.read_bytes()
    meta = json.loads(raw)
    m, n = meta["pred_test_shape"]
    names = meta["models"]
    need(
        meta["dataset"] == name
        and meta["fold"] == fold
        and len(set(names)) == len(names) == m
        and 0 < n <= 50000,
        "task metadata",
    )
    missing = [model for model in models if model not in names]
    if missing:
        return dict(metadata=sha(raw), rows=n, missing=missing), []
    indices = [names.index(model) for model in models]
    width = {"float32": 4, "float16": 2}[meta["dtype"]] * n
    tags = []
    hashes = []
    vectors = []
    for j, i in enumerate(indices):
        file = root / f"model{j + offset}.bin"
        data = (
            get(url + "pred-test.dat", file, width, (width * i, width * (i + 1) - 1, width * m))
            if fetch
            else file.read_bytes()
        )
        need(len(data) == width, "wrong byte length")
        tags.append(file.with_suffix(".etag").read_text())
        hashes.append(sha(data))
        vectors.append(vector(data, meta["dtype"]))
    need(tags[0] == tags[1], "predictions object changed")
    info = dict(metadata=sha(raw), rows=n, indices=indices, object_tag=tags[0], vectors=hashes)
    return info, vectors


def collect(folder, record):
    folder.mkdir(exist_ok=True, parents=True)
    catalog(folder)

    def one(name):
        try:
            return name, read_task(folder, name, True)[0]
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            print("FAILED", name, str(exc)[:220], flush=True)
            return name, None

    with ThreadPoolExecutor(max_workers=4) as pool:
        result = dict(pool.map(one, sorted(TASKS)))
    need(all(result.values()), "incomplete retrieval, retain failed tasks and retry")
    absent = {name: v["missing"] for name, v in result.items() if "missing" in v}
    print("Tasks", len(result), "complete", len(result) - len(absent), "absent", sorted(absent))
    need(len(result) - len(absent) >= 35, "coverage criterion")
    freeze("inputs", result, record)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--record", action="store_true")
    args = ap.parse_args()
    collect(args.folder, args.record)
