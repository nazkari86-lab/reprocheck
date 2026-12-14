"""Check complete, canonical coverage against an externally supplied roster digest.

No project packages are required by this reader. The Rust CLI checks each proof.
"""

from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import re
import subprocess


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(raw):
    return sha256(raw).hexdigest()


def rows(packets):
    lines = []
    previous = ""
    for p, a, pin, r in packets:
        need(all(type(x) is str for x in [p, a, pin, r]), "expected four strings")
        slot = json.loads(a)["slot"]
        need(
            re.fullmatch(r"[-a-zA-Z0-9._/]{1,128}", slot) and slot > previous,
            "invalid or unsorted slot",
        )
        need(digest(a.encode()) == pin, "enrollment hash")
        previous = slot
        lines.append(f"{slot} {pin}\n")
    need(lines, "empty roster")
    return "".join(lines).encode("ascii")


def run(binary, *args, reject=False):
    proc = subprocess.run([binary, *args], capture_output=True, check=False, timeout=20)
    if reject:
        need(
            proc.returncode == 1 and proc.stderr.startswith(b"REJECT ") and not proc.stdout,
            "expected explicit rejection",
        )
        return proc.stderr.decode().strip()
    need(proc.returncode == 0, proc.stderr.decode())
    return proc.stdout.decode().strip()


def verify_packet(binary, work, entry, reject=False):
    p, a, pin, r = entry
    files = [work / name for name in ("panel", "anchor", "report")]
    for path, content in zip(files, (p, a, r), strict=True):
        path.write_bytes(content.encode())
    result = run(binary, "gap-verify", files[0], files[1], pin, files[2], reject=reject)
    if reject:
        return result
    checked = json.loads(result)
    need(
        checked["pin"] == pin
        and checked["slot"] == json.loads(a)["slot"]
        and type(checked["certified"]) is bool,
        "wrong verifier output",
    )
    return checked


def read_packets(file):
    need(file.stat().st_size <= 16_000_000, "bundle size")
    packets = json.loads(file.read_bytes())
    need(
        type(packets) is list
        and 0 < len(packets) <= 1024
        and all(type(x) is list and len(x) == 4 for x in packets),
        "packet list",
    )
    return packets


def verify(binary, packets, expected):
    need(digest(rows(packets)) == expected, "roster mismatch")
    with TemporaryDirectory() as temp:
        return [verify_packet(binary, Path(temp), entry) for entry in packets]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("expected")
    args = parser.parse_args()
    reports = verify(args.binary.resolve(), read_packets(args.bundle), args.expected)
    count = sum(item["certified"] for item in reports)
    print("PASS", len(reports), "verified", count, "certified", len(reports) - count, "abstained")
