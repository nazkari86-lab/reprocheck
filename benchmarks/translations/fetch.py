"""Fetch only pinned JSON data. Cache compressed, verify Git blob or LFS identity."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
import subprocess
import time

HERE = Path(__file__).resolve().parent
PROTOCOL = HERE / "protocol.json"
SPEC = json.loads(PROTOCOL.read_bytes())
HUB = "https://huggingface.co"
REPO = "gililior/mmlu-prox-eval-predictions"
REV = "7ed529332cc75dfa3700ee35cbfb802d54f779a3"
MODELS = SPEC["models"]
LANGS = SPEC["languages"]
SUBJECTS = SPEC["subjects"]
KEYS = [(lang, i) for lang in LANGS for i in range(len(MODELS))]


def need(x, reason):
    if not x:
        raise ValueError(reason)


def sha(raw):
    return sha256(raw).hexdigest()


def encode(obj):
    return (json.dumps(obj, separators=(",", ":"), sort_keys=True) + "\n").encode()


def pin(name, obj, record):
    raw = encode(obj)
    f = HERE / (name + ".json")
    if record:
        with f.open("xb") as out:
            out.write(raw)
    need(f.read_bytes() == raw, "drift " + name)
    print("MATCH", name, sha(raw), flush=True)


def download(url, limit):
    for i in range(3):
        try:
            raw = subprocess.check_output(
                [
                    "curl",
                    "-q",
                    "-fsSL",
                    "--proto",
                    "=https",
                    "--max-redirs",
                    "5",
                    "--max-time",
                    "105",
                    "--connect-timeout",
                    "15",
                    "--max-filesize",
                    str(limit),
                    url,
                ],
                timeout=110,
            )
            need(0 < len(raw) <= limit, "response size")
            return raw
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
            if i == 2:
                raise
            time.sleep(1 + i)


def read(path, limit):
    with gzip.open(path, "rb") as f:
        raw = f.read(limit + 1)
    need(len(raw) <= limit, "decompressed size")
    return raw


def write(path, raw):
    with path.open("xb") as f:
        f.write(gzip.compress(raw, compresslevel=3, mtime=0))


def prefix(lang, i):
    return f"mmlu_prox_{lang}/{MODELS[i]}"


def list_files(key, folder, subjects):
    lang, i = key
    path = folder / f"{lang}-{i}.json.gz"
    base = prefix(lang, i)
    need(re.fullmatch(r"[a-z_]+/[a-zA-Z0-9_.-]+", base), "unsafe path")
    if path.exists():
        raw = read(path, 100000)
    else:
        raw = download(f"{HUB}/api/datasets/{REPO}/tree/{REV}/{base}", 100000)
        write(path, raw)
    items = json.loads(raw)
    result = {}
    for subject in [*subjects, "results"]:
        tag = "results_" if subject == "results" else f"samples_mmlu_prox_{lang}_{subject}_"
        matches = [x for x in items if x["path"].startswith(base + "/" + tag)]
        need(len(matches) == 1, "non-unique slot " + base + " " + subject)
        f = matches[0]
        need(
            f["type"] == "file"
            and re.fullmatch(r"[a-zA-Z0-9_./-]+", f["path"])
            and f["path"].count("/") == 2
            and ".." not in f["path"]
            and 0 < f["size"] <= 45000000,
            "invalid entry",
        )
        result[f"{lang}-{i}-{subject}"] = dict(
            path=f["path"], size=f["size"], oid=f["oid"], lfs=f.get("lfs", {}).get("oid")
        )
    return result


def verify(raw, meta):
    need(len(raw) == meta["size"], "source length")
    if meta["lfs"]:
        need(sha(raw) == meta["lfs"], "LFS digest")
    else:
        need(
            sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == meta["oid"],
            "Git blob",
        )
    return sha(raw)


def raw_file(folder, name, meta):
    path = folder / (name + ".json.gz")
    raw = read(path, meta["size"])
    need(verify(raw, meta) == meta["sha256"], "data digest")
    return raw


def design(transfer):
    if transfer:
        plan = HERE / "format_protocol.json"
        return "transfer_", plan, json.loads(plan.read_bytes())["new_subjects"]
    return "", PROTOCOL, SUBJECTS


def run(folder, record, transfer=False):
    suffix, plan, subjects = design(transfer)
    need(SPEC["source"] == REPO and SPEC["revision"] == REV, "archive")
    folder.mkdir(exist_ok=True, parents=True)

    def fetch(item):
        name, meta = item
        path = folder / (name + ".json.gz")
        raw = (
            read(path, meta["size"])
            if path.exists()
            else download(f"{HUB}/datasets/{REPO}/resolve/{REV}/" + meta["path"], meta["size"])
        )
        digest = verify(raw, meta)
        if not path.exists():
            write(path, raw)
        return name, dict(**meta, sha256=digest)

    with ThreadPoolExecutor(max_workers=4) as pool:
        files = {
            k: v
            for result in pool.map(lambda k: list_files(k, folder, subjects), KEYS)
            for k, v in result.items()
        }
        total = sum(x["size"] for x in files.values())
        print(len(files), "objects", total, "bytes", flush=True)
        need(len(files) == len(KEYS) * (1 + len(subjects)) and total <= 1300000000, "size budget")
        receipts = {}
        for j, (k, v) in enumerate(pool.map(fetch, files.items()), 1):
            receipts[k] = v
            if j % 10 == 0:
                print("verified", j, flush=True)
    pin(suffix + "files", dict(protocol=sha(plan.read_bytes()), objects=receipts), record)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--transfer", action="store_true")
    args = ap.parse_args()
    run(args.folder, args.record, args.transfer)
