"""Try damaged evidence without relying on the digest, then check the installed command."""

import argparse
import json
import subprocess
from pathlib import Path

from read_proof import payload, verify, check


def damaged(files):
    def remove(data):
        return data[: data.rstrip().rfind(b"\n") + 1]

    for i in [1, 2]:
        changed = files.copy()
        changed[i] = remove(changed[i])
        yield "missing-" + str(i), changed
    changed = files.copy()
    lines = files[1].splitlines(keepends=True)
    lines[1], lines[2] = lines[2], lines[1]
    changed[1] = b"".join(lines)
    yield "sequence", changed
    changed = files.copy()
    changed[2] += files[2].splitlines(keepends=True)[1]
    yield "duplicate", changed
    changed = files.copy()
    changed[3] = files[3].replace(b"[", b"[-1,", 1)
    yield "price", changed
    changed = files.copy()
    changed[3] = json.dumps({"prices": [0] * len(json.loads(files[3])["prices"])}).encode()
    yield "zero prices", changed


def test(folder, cohort, app):
    files, pin = payload(folder, cohort)
    ok = verify(files)
    for label, changed in damaged(files):
        try:
            verify(changed)
        except ValueError:
            print("REJECT", cohort, label, flush=True)
        else:
            raise ValueError("accepted mutation " + label)
    print("PASS limited reader", cohort, pin, flush=True)
    if app is None:
        return
    cli = [app, "order-review", "--scores", folder / (cohort + ".csv"), "--top", "5"]

    def checked(tail):
        return json.loads(subprocess.check_output(cli + tail))

    start = checked([])
    check(start["next_item"] == files[1].decode().splitlines()[1].split(",")[0], "first request")
    for suffix in ("before", "steps", "proof", "labels"):
        row = checked(
            [
                "--reviewed",
                folder / (cohort + "-" + suffix + ".csv"),
                "--sha256",
                start["scores_sha256"],
            ]
        )
        if suffix == "before":
            before = ok["before_last"]
            check(row["status"] == "needs_review" and row["next_item"] == before["next"], "before")
            check(row["alternative"]["also_exclude"] == before["also_drop_ids"], "counterexample")
        else:
            check(row["status"] == "certified" and row["certified_order"] == ok["ranking"], "order")
            check(
                row["seen"]
                == {"steps": ok["reviewed"], "proof": ok["proof_rows"], "labels": 1000}[suffix],
                "price",
            )
    print("PASS installed CLI", cohort, ok["reviewed"], ok["proof_rows"], flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", type=Path, required=True)
    ap.add_argument("--app", type=Path)
    args = ap.parse_args()
    for cohort in ("initial", "later"):
        test(args.folder, cohort, args.app)
