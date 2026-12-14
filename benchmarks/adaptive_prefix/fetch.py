"""Fetch only registered CSV members of the public HC2 univariate release."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import struct
import subprocess
import zlib


HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE / "protocol.json").read_bytes())
SPEC = PLAN["archive"]


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def request(url, size, start=None):
    cmd = [
        "curl",
        "-fsSL",
        "--max-time",
        "80",
        "--max-filesize",
        str(size),
        "--retry",
        "2",
        "--retry-delay",
        "2",
    ]
    if start is not None:
        cmd.extend(["--range", f"{start}-{start + size - 1}"])
    data = subprocess.check_output([*cmd, url])
    check(len(data) <= size, "oversized response")
    return data


def directory(folder):
    target = folder / "directory.raw"
    start = SPEC["directory_start"]
    raw = (
        target.read_bytes()
        if target.exists()
        else request(SPEC["url"], SPEC["total"] - start, start)
    )
    check(sha256(raw).hexdigest() == SPEC["directory_sha256"], "index changed")
    if not target.exists():
        target.write_bytes(raw)
    # This ZIP64 locator has zero disks. Use the pinned central directory directly.
    entries = {}
    i = 0
    while raw[i : i + 4] == b"PK\x01\x02":
        row = struct.unpack_from("<4s6H3I5H2I", raw, i)
        path = raw[i + 46 : i + 46 + row[10]].decode()
        check(path not in entries, "duplicate archive entry")
        entries[path] = (row[16], row[8], row[9], row[7])
        i += 46 + sum(row[10:13])
    check(i == 11900830 and len(entries) == 104735, "index parse failure")
    return entries


def member(folder, path, details, limit=100_000):
    offset, size, usize, crc = details
    name = path.split("/")
    dest = folder / (name[1] + "." + name[3] + ".csv")
    if dest.exists():
        raw = dest.read_bytes()
    else:
        check(0 < size < limit and usize <= 5_000_000, "unexpected CSV size")
        z = request(SPEC["url"], size + 30 + len(path) + 256, offset)
        header = struct.unpack_from("<4s5H3I2H", z)
        check(header[0] == b"PK\x03\x04" and header[3] == 8, "header or compression")
        check(z[30 : 30 + header[9]] == path.encode(), "unexpected path")
        start = 30 + header[9] + header[10]
        inflater = zlib.decompressobj(-15)
        raw = inflater.decompress(z[start : start + size], usize + 1)
        check(inflater.eof and not inflater.unused_data, "incomplete DEFLATE stream")
    check(len(raw) == usize and zlib.crc32(raw) == crc, path)
    if not dest.exists():
        dest.write_bytes(raw)
    return dest.name, sha256(raw).hexdigest()


def acquire(folder, create=False):
    folder.mkdir(exist_ok=True, parents=True)
    meta = folder / "datasets.csv"
    raw = meta.read_bytes() if meta.exists() else request(SPEC["metadata_url"], 500000)
    check(sha256(raw).hexdigest() == SPEC["metadata_sha256"], "UCR metadata drift")
    if not meta.exists():
        meta.write_bytes(raw)
    entries = directory(folder)
    paths = [
        f"FullUnivariateResults/{m}/Predictions/{task}/testFold0.csv"
        for m in PLAN["models"]
        for task in PLAN["tasks"]
    ]
    check(len(paths) == 152 and all(p in entries for p in paths), "missing source")
    with ThreadPoolExecutor(max_workers=3) as pool:
        pins = dict(pool.map(lambda p: member(folder, p, entries[p]), paths))
    lock = HERE / "inputs.json"
    if create:
        with lock.open("x") as f:
            f.write(json.dumps(pins, sort_keys=True, indent=2) + "\n")
    check(pins == json.loads(lock.read_bytes()), "prediction file drift")
    print("MATCH", len(pins), sha256(lock.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--create", action="store_true")
    opts = parser.parse_args()
    acquire(opts.folder, opts.create)
